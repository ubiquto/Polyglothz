// MeloTTS (VITS) inference bridge, Japanese.
//
// sherpa-onnx has no Melo frontend in this build, but the model itself is a
// plain VITS graph whose inputs are only phoneme ids, tones and three noise
// scales. The text frontend (kanji -> katakana -> phonemes) lives in Kotlin,
// and the graph runs on the onnxruntime that sherpa already ships.
#include <jni.h>
#include <android/log.h>
#include <cstring>
#include <string>
#include <vector>

#include "ort/onnxruntime_c_api.h"

#define LOG_TAG "MeloTts"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

static const OrtApi* g_melo = nullptr;

namespace {

bool ensureApi() {
    if (g_melo != nullptr) return true;
    const OrtApiBase* base = OrtGetApiBase();
    if (base == nullptr) return false;
    // Walk down from the header version: the shipped runtime may be older.
    for (int v = ORT_API_VERSION; v >= 1; --v) {
        const OrtApi* api = base->GetApi(static_cast<uint32_t>(v));
        if (api != nullptr) {
            g_melo = api;
            LOGI("onnxruntime api v%d, runtime %s", v, base->GetVersionString());
            return true;
        }
    }
    LOGE("no compatible onnxruntime api");
    return false;
}

struct Handle {
    OrtEnv* env = nullptr;
    OrtSession* session = nullptr;
    OrtMemoryInfo* memInfo = nullptr;
};

std::string jstr(JNIEnv* jni, jstring s) {
    if (s == nullptr) return std::string();
    const char* p = jni->GetStringUTFChars(s, nullptr);
    std::string out(p == nullptr ? "" : p);
    if (p != nullptr) jni->ReleaseStringUTFChars(s, p);
    return out;
}

OrtValue* int64Tensor(Handle* h, const int64_t* data, size_t count, const int64_t* dims, size_t ndim) {
    OrtValue* v = nullptr;
    OrtStatus* st = g_melo->CreateTensorWithDataAsOrtValue(
            h->memInfo, const_cast<int64_t*>(data), count * sizeof(int64_t), dims, ndim,
            ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &v);
    if (st != nullptr) {
        LOGE("int64 tensor failed: %s", g_melo->GetErrorMessage(st));
        g_melo->ReleaseStatus(st);
        return nullptr;
    }
    return v;
}

OrtValue* floatTensor(Handle* h, float* data, size_t count, const int64_t* dims, size_t ndim) {
    OrtValue* v = nullptr;
    OrtStatus* st = g_melo->CreateTensorWithDataAsOrtValue(
            h->memInfo, data, count * sizeof(float), dims, ndim,
            ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &v);
    if (st != nullptr) {
        LOGE("float tensor failed: %s", g_melo->GetErrorMessage(st));
        g_melo->ReleaseStatus(st);
        return nullptr;
    }
    return v;
}

}  // namespace

extern "C" JNIEXPORT jlong JNICALL
Java_com_zzh_translator_tts_MeloTts_nativeCreate(JNIEnv* jni, jobject, jstring jModelPath) {
    if (!ensureApi()) return 0;
    auto* h = new Handle();
    std::string path = jstr(jni, jModelPath);

    if (g_melo->CreateEnv(ORT_LOGGING_LEVEL_WARNING, "melo", &h->env) != nullptr) {
        LOGE("CreateEnv failed");
        delete h;
        return 0;
    }
    OrtSessionOptions* opts = nullptr;
    if (g_melo->CreateSessionOptions(&opts) != nullptr) {
        LOGE("CreateSessionOptions failed");
        delete h;
        return 0;
    }
    g_melo->SetIntraOpNumThreads(opts, 2);
    g_melo->SetSessionGraphOptimizationLevel(opts, ORT_ENABLE_ALL);

    if (g_melo->CreateSession(h->env, path.c_str(), opts, &h->session) != nullptr) {
        LOGE("CreateSession failed for %s", path.c_str());
        g_melo->ReleaseSessionOptions(opts);
        delete h;
        return 0;
    }
    g_melo->ReleaseSessionOptions(opts);

    if (g_melo->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &h->memInfo) != nullptr) {
        LOGE("CreateCpuMemoryInfo failed");
        delete h;
        return 0;
    }
    LOGI("session ready: %s", path.c_str());
    return reinterpret_cast<jlong>(h);
}

extern "C" JNIEXPORT jfloatArray JNICALL
Java_com_zzh_translator_tts_MeloTts_nativeSynthesize(
        JNIEnv* jni, jobject, jlong ptr, jlongArray jIds, jfloat nosieScale, jfloat lengthScale) {
    auto* h = reinterpret_cast<Handle*>(ptr);
    if (h == nullptr || h->session == nullptr) return nullptr;

    const jsize n = jni->GetArrayLength(jIds);
    if (n < 3) return nullptr;

    std::vector<int64_t> ids(static_cast<size_t>(n));
    jni->GetLongArrayRegion(jIds, 0, n, reinterpret_cast<jlong*>(ids.data()));
    std::vector<int64_t> tones(static_cast<size_t>(n), 0);  // Japanese has no tones
    int64_t len = n;
    int64_t one = 0;          // sid
    int64_t oneDim[1] = {1};
    int64_t twoDim[2] = {1, n};
    float ns = nosieScale;
    float ls = lengthScale;
    float nsw = 0.8f;

    OrtValue* x = int64Tensor(h, ids.data(), ids.size(), twoDim, 2);
    OrtValue* xl = int64Tensor(h, &len, 1, oneDim, 1);
    OrtValue* tn = int64Tensor(h, tones.data(), tones.size(), twoDim, 2);
    OrtValue* sid = int64Tensor(h, &one, 1, oneDim, 1);
    OrtValue* nsv = floatTensor(h, &ns, 1, oneDim, 1);
    OrtValue* lsv = floatTensor(h, &ls, 1, oneDim, 1);
    OrtValue* nswv = floatTensor(h, &nsw, 1, oneDim, 1);

    const char* inNames[] = {"x", "x_lengths", "tones", "sid", "noise_scale", "length_scale", "noise_scale_w"};
    const OrtValue* inputs[] = {x, xl, tn, sid, nsv, lsv, nswv};
    const char* outNames[] = {"y"};
    OrtValue* out = nullptr;

    OrtStatus* status = nullptr;
    bool ok = x && xl && tn && sid && nsv && lsv && nswv;
    if (ok) {
        status = g_melo->Run(h->session, nullptr, inNames, inputs, 7, outNames, 1, &out);
    } else {
        LOGE("tensor creation failed");
    }
    for (OrtValue* v : {x, xl, tn, sid, nsv, lsv, nswv}) {
        if (v != nullptr) g_melo->ReleaseValue(v);
    }
    if (!ok) return nullptr;
    if (status != nullptr) {
        LOGE("Run failed: %s", g_melo->GetErrorMessage(status));
        g_melo->ReleaseStatus(status);
        return nullptr;
    }

    float* data = nullptr;
    if (g_melo->GetTensorMutableData(out, reinterpret_cast<void**>(&data)) != nullptr) {
        LOGE("GetTensorMutableData failed");
        g_melo->ReleaseValue(out);
        return nullptr;
    }
    OrtTensorTypeAndShapeInfo* info = nullptr;
    size_t count = 0;
    if (g_melo->GetTensorTypeAndShape(out, &info) == nullptr) {
        g_melo->GetTensorShapeElementCount(info, &count);
        g_melo->ReleaseTensorTypeAndShapeInfo(info);
    }
    if (count == 0) {
        g_melo->ReleaseValue(out);
        return nullptr;
    }

    // Raw envelope only: Speaker.playPcm normalises, so a fixed boost here
    // would just clip the peaks.
    jfloatArray result = jni->NewFloatArray(static_cast<jsize>(count));
    if (result != nullptr) {
        jni->SetFloatArrayRegion(result, 0, static_cast<jsize>(count), data);
    }
    g_melo->ReleaseValue(out);
    LOGI("synthesised %zu samples from %d ids", count, n);
    return result;
}

extern "C" JNIEXPORT void JNICALL
Java_com_zzh_translator_tts_MeloTts_nativeRelease(JNIEnv*, jobject, jlong ptr) {
    auto* h = reinterpret_cast<Handle*>(ptr);
    if (h == nullptr) return;
    if (h->memInfo != nullptr) g_melo->ReleaseMemoryInfo(h->memInfo);
    if (h->session != nullptr) g_melo->ReleaseSession(h->session);
    if (h->env != nullptr) g_melo->ReleaseEnv(h->env);
    delete h;
}
