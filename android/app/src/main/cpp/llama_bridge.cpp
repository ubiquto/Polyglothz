#include <jni.h>
#include <android/log.h>
#include <string>
#include <vector>
#include <cstring>

#include "llama.h"

#define LOG_TAG "LlamaBridge"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

struct BridgeState {
    llama_model * model = nullptr;
    llama_context * ctx = nullptr;
    const llama_vocab * vocab = nullptr;
    llama_sampler * smpl = nullptr;
    int n_past = 0;
    // Chat role markers resolved by id: passing them as text makes the model
    // treat them as ordinary words and it starts answering its own questions.
    llama_token id_bos = -1;
    llama_token id_user = -1;
    llama_token id_assistant = -1;
};

/** Finds a special token by its literal spelling, e.g. "<|hy_User|>". */
static llama_token find_special(const llama_vocab * vocab, const char * want) {
    llama_token probe[8];
    int k = llama_tokenize(vocab, want, (int32_t) strlen(want), probe, 8, false, true);
    if (k == 1) return probe[0];

    const int32_t n = llama_vocab_n_tokens(vocab);
    const size_t wlen = strlen(want);
    char buf[128];
    for (int32_t i = 0; i < n; i++) {
        int np = llama_token_to_piece(vocab, i, buf, sizeof(buf), 0, true);
        if (np > 0 && (size_t) np == wlen && memcmp(buf, want, wlen) == 0) {
            return i;
        }
    }
    return -1;
}

static void log_cb(enum ggml_log_level level, const char * text, void * user_data) {
    (void) user_data;
    // Everything below ERROR is per-tensor noise; it drowns our own logs and
    // floods logcat while the model loads.
    if (level >= GGML_LOG_LEVEL_ERROR) {
        LOGE("%s", text);
    }
}

static std::string jstr(JNIEnv * env, jstring s) {
    if (!s) return std::string();
    const char * raw = env->GetStringUTFChars(s, nullptr);
    std::string out(raw == nullptr ? "" : raw);
    if (raw) env->ReleaseStringUTFChars(s, raw);
    return out;
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_zzh_translator_translate_LlamaNative_nativeLoad(
        JNIEnv * env, jclass, jstring model_path, jint n_threads) {
    llama_log_set(log_cb, nullptr);
    llama_backend_init();

    BridgeState * st = new BridgeState();
    std::string path = jstr(env, model_path);

    llama_model_params mp = llama_model_default_params();
    mp.n_gpu_layers = 0;
    st->model = llama_model_load_from_file(path.c_str(), mp);
    if (st->model == nullptr) {
        LOGE("model load failed: %s", path.c_str());
        delete st;
        return 0;
    }

    llama_context_params cp = llama_context_default_params();
    cp.n_ctx = 1024;
    cp.n_batch = 512;
    cp.n_ubatch = 512;
    cp.n_threads = n_threads;
    cp.n_threads_batch = n_threads;
    st->ctx = llama_init_from_model(st->model, cp);
    if (st->ctx == nullptr) {
        LOGE("context init failed");
        llama_model_free(st->model);
        delete st;
        return 0;
    }
    st->vocab = llama_model_get_vocab(st->model);

    st->id_bos = find_special(st->vocab, "<\uff5chy_begin\u2581of\u2581sentence\uff5c>");
    if (st->id_bos < 0) st->id_bos = llama_vocab_bos(st->vocab);
    st->id_user = find_special(st->vocab, "<\uff5chy_User\uff5c>");
    st->id_assistant = find_special(st->vocab, "<\uff5chy_Assistant\uff5c>");
    LOGI("special tokens: bos=%d user=%d assistant=%d",
         st->id_bos, st->id_user, st->id_assistant);
    if (st->id_user < 0 || st->id_assistant < 0) {
        const int32_t vn = llama_vocab_n_tokens(st->vocab);
        char tb[128];
        int shown = 0;
        for (int32_t i = 0; i < vn && shown < 10; i++) {
            int np = llama_token_to_piece(st->vocab, i, tb, sizeof(tb), 0, true);
            if (np > 6 && memchr(tb, 'h', np) != nullptr && memchr(tb, 'y', np) != nullptr) {
                LOGI("tok %d = %.*s", i, np, tb);
                shown++;
            }
        }
    }

    auto sparams = llama_sampler_chain_default_params();
    sparams.no_perf = true;
    st->smpl = llama_sampler_chain_init(sparams);
    llama_sampler_chain_add(st->smpl, llama_sampler_init_penalties(
            llama_vocab_n_tokens(st->vocab), 64, 1.10f, 0.0f, 0.0f));
    llama_sampler_chain_add(st->smpl, llama_sampler_init_greedy());
    st->n_past = 0;

    LOGI("model loaded, n_ctx=%u", cp.n_ctx);
    return reinterpret_cast<jlong>(st);
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_zzh_translator_translate_LlamaNative_nativeTranslate(
        JNIEnv * env, jclass, jlong handle, jstring prompt, jint max_tokens) {
    BridgeState * st = reinterpret_cast<BridgeState *>(handle);
    if (st == nullptr || st->ctx == nullptr) return env->NewStringUTF("");

    std::string text = jstr(env, prompt);

    // fresh state for every request
    llama_memory_clear(llama_get_memory(st->ctx), true);
    llama_sampler_reset(st->smpl);
    st->n_past = 0;

    std::vector<llama_token> tokens(text.size() + 64);
    int n = llama_tokenize(st->vocab, text.c_str(), (int32_t) text.size(),
                           tokens.data(), (int32_t) tokens.size(), false, true);
    if (n < 0) {
        tokens.resize(-n);
        n = llama_tokenize(st->vocab, text.c_str(), (int32_t) text.size(),
                           tokens.data(), (int32_t) tokens.size(), false, true);
    }
    if (n <= 0) {
        LOGE("tokenize failed");
        return env->NewStringUTF("");
    }
    tokens.resize(n);

    // Wrap the instruction in the model's chat frame using token ids.
    std::vector<llama_token> framed;
    framed.reserve(tokens.size() + 3);
    framed.push_back(st->id_bos >= 0 ? st->id_bos : llama_vocab_bos(st->vocab));
    if (st->id_user >= 0) framed.push_back(st->id_user);
    framed.insert(framed.end(), tokens.begin(), tokens.end());
    if (st->id_assistant >= 0) framed.push_back(st->id_assistant);
    tokens.swap(framed);
    n = (int) tokens.size();

    // prompt pass
    struct llama_batch_ext * batch = llama_batch_ext_init(st->ctx);
    for (int i = 0; i < n; i++) {
        int idx = llama_batch_ext_add_token(batch, 0, tokens[i]);
        if (idx < 0) break;
        llama_pos pos = i;
        llama_batch_ext_set_pos(batch, idx, &pos);
        llama_batch_ext_set_output_logits(batch, idx, i == n - 1);
    }
    int rc = llama_process(st->ctx, LLAMA_PROCESS_TYPE_DECODE, batch);
    llama_batch_ext_free(batch);
    if (rc != 0) {
        LOGE("prompt decode failed rc=%d", rc);
        return env->NewStringUTF("");
    }
    st->n_past = n;

    std::string out;
    char piece[256];

    // Source length lets us stop a runaway generation early.
    size_t src_len = text.size();
    size_t sep = text.rfind("\n\n");
    if (sep != std::string::npos) src_len = text.size() - sep - 2;
    const size_t hard_cap = src_len * 6 + 150;

    for (int i = 0; i < max_tokens; i++) {
        llama_token id = llama_sampler_sample(st->smpl, st->ctx, -1);
        // Stop on EOS and on any role marker: the model must not start
        // writing the next turn of the conversation.
        if (llama_vocab_is_eog(st->vocab, id)) break;
        if (id == st->id_user || id == st->id_assistant || id == st->id_bos) break;
        llama_sampler_accept(st->smpl, id);

        int np = llama_token_to_piece(st->vocab, id, piece, sizeof(piece), 0, false);
        if (np > 0) out.append(piece, np);

        // Bail out when the model starts looping or rambling.
        if (i > 8) {
            if (out.size() > hard_cap) break;
            if ((i % 6) == 5 && out.size() > 140) {
                const size_t L = 60;
                std::string tail = out.substr(out.size() - L);
                size_t pos = out.rfind(tail, out.size() - L - 1);
                if (pos != std::string::npos && pos + 2 * L >= out.size()) break;
            }
        }

        struct llama_batch_ext * b2 = llama_batch_ext_init(st->ctx);
        int idx = llama_batch_ext_add_token(b2, 0, id);
        llama_pos pos = st->n_past;
        llama_batch_ext_set_pos(b2, idx, &pos);
        llama_batch_ext_set_output_logits(b2, idx, true);
        int rc2 = llama_process(st->ctx, LLAMA_PROCESS_TYPE_DECODE, b2);
        llama_batch_ext_free(b2);
        if (rc2 != 0) {
            LOGE("step decode failed rc=%d", rc2);
            break;
        }
        st->n_past++;
    }

    return env->NewStringUTF(out.c_str());
}

extern "C" JNIEXPORT void JNICALL
Java_com_zzh_translator_translate_LlamaNative_nativeFree(
        JNIEnv *, jclass, jlong handle) {
    BridgeState * st = reinterpret_cast<BridgeState *>(handle);
    if (st == nullptr) return;
    if (st->smpl) llama_sampler_free(st->smpl);
    if (st->ctx) llama_free(st->ctx);
    if (st->model) llama_model_free(st->model);
    delete st;
}
