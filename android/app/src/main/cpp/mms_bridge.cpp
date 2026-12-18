// MMS-VITS inference bridge.
//
// sherpa-onnx does not support the MMS model family, but its AAR already ships
// libonnxruntime.so, so the Uyghur voice reuses that runtime through the stable
// ONNX Runtime C API instead of adding a second copy of the runtime.
#include <jni.h>
#include <android/log.h>
#include <cstring>
#include <string>
#include <vector>

#include "ort/onnxruntime_c_api.h"

#define LOG_TAG "MmsTts"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

static const OrtApi* g_ort = nullptr;

namespace {

bool ensureApi() {
    if (g_ort != nullptr) return true;
    const OrtApiBase* base = OrtGetApiBase();
    if (base == nullptr) return false;
    // The header version can be older than the shipped runtime; GetApi only
    // accepts versions the runtime knows, so walk down until one answers.
    for (int v = ORT_API_VERSION; v >= 1; --v) {
        const OrtApi* api = base->GetApi(static_cast<uint32_t>(v));
        if (api != nullptr) {
            g_ort = api;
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

}  // namespace

extern "C" JNIEXPORT jlong JNICALL
Java_com_zzh_translator_tts_MmsTts_nativeCreate(JNIEnv* jni, jobject, jstring jModelPath) {
    if (!ensureApi()) return 0;
    auto* h = new Handle();
    std::string path = jstr(jni, jModelPath);

    if (g_ort->CreateEnv(ORT_LOGGING_LEVEL_WARNING, "mms", &h->env) != nullptr) {
        LOGE("CreateEnv failed");
        delete h;
        return 0;
    }
    OrtSessionOptions* opts = nullptr;
    if (g_ort->CreateSessionOptions(&opts) != nullptr) {
        LOGE("CreateSessionOptions failed");
        delete h;
        return 0;
    }
    g_ort->SetIntraOpNumThreads(opts, 2);
    g_ort->SetSessionGraphOptimizationLevel(opts, ORT_ENABLE_ALL);

    if (g_ort->CreateSession(h->env, path.c_str(), opts, &h->session) != nullptr) {
        LOGE("CreateSession failed for %s", path.c_str());
        g_ort->ReleaseSessionOptions(opts);
        delete h;
        return 0;
    }
    g_ort->ReleaseSessionOptions(opts);

    if (g_ort->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &h->memInfo) != nullptr) {
        LOGE("CreateCpuMemoryInfo failed");
        delete h;
        return 0;
    }
    LOGI("session ready: %s", path.c_str());
    return reinterpret_cast<jlong>(h);
}

extern "C" JNIEXPORT jfloatArray JNICALL
Java_com_zzh_translator_tts_MmsTts_nativeSynthesize(
        JNIEnv* jni, jobject, jlong ptr, jlongArray jIds) {
    auto* h = reinterpret_cast<Handle*>(ptr);
    if (h == nullptr || h->session == nullptr) return nullptr;

    const jsize n = jni->GetArrayLength(jIds);
    if (n <= 0) return nullptr;
    std::vector<int64_t> ids(static_cast<size_t>(n));
    jni->GetLongArrayRegion(jIds, 0, n, reinterpret_cast<jlong*>(ids.data()));
    std::vector<int64_t> mask(static_cast<size_t>(n), 1);

    const int64_t dims[2] = {1, n};
    OrtValue* idsTensor = nullptr;
    OrtValue* maskTensor = nullptr;
    if (g_ort->CreateTensorWithDataAsOrtValue(
                h->memInfo, ids.data(), ids.size() * sizeof(int64_t), dims, 2,
                ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &idsTensor) != nullptr) {
        LOGE("ids tensor failed");
        return nullptr;
    }
    if (g_ort->CreateTensorWithDataAsOrtValue(
                h->memInfo, mask.data(), mask.size() * sizeof(int64_t), dims, 2,
                ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &maskTensor) != nullptr) {
        LOGE("mask tensor failed");
        g_ort->ReleaseValue(idsTensor);
        return nullptr;
    }

    const char* inNames[] = {"input_ids", "attention_mask"};
    const OrtValue* inputs[] = {idsTensor, maskTensor};
    const char* outNames[] = {"waveform"};
    OrtValue* out = nullptr;
    OrtStatus* status = g_ort->Run(h->session, nullptr, inNames, inputs, 2, outNames, 1, &out);
    g_ort->ReleaseValue(idsTensor);
    g_ort->ReleaseValue(maskTensor);
    if (status != nullptr) {
        LOGE("Run failed: %s", g_ort->GetErrorMessage(status));
        g_ort->ReleaseStatus(status);
        return nullptr;
    }

    float* data = nullptr;
    if (g_ort->GetTensorMutableData(out, reinterpret_cast<void**>(&data)) != nullptr) {
        LOGE("GetTensorMutableData failed");
        g_ort->ReleaseValue(out);
        return nullptr;
    }
    OrtTensorTypeAndShapeInfo* info = nullptr;
    size_t count = 0;
    if (g_ort->GetTensorTypeAndShape(out, &info) == nullptr) {
        g_ort->GetTensorShapeElementCount(info, &count);
        g_ort->ReleaseTensorTypeAndShapeInfo(info);
    }
    if (count == 0) {
        g_ort->ReleaseValue(out);
        return nullptr;
    }

    // No gain here: the MMS decoder peaks around 0.46 and any fixed boost
    // clipped the waveform at 1.0 (audible as distortion). Speaker.playPcm
    // already normalises to 0.95, so hand it the raw envelope.
    const float gain = 1.0f;
    jfloatArray result = jni->NewFloatArray(static_cast<jsize>(count));
    if (result != nullptr) {
        std::vector<float> scaled(count);
        for (size_t i = 0; i < count; ++i) {
            float v = data[i] * gain;
            if (v > 1.0f) v = 1.0f;
            if (v < -1.0f) v = -1.0f;
            scaled[i] = v;
        }
        jni->SetFloatArrayRegion(result, 0, static_cast<jsize>(count), scaled.data());
    }
    g_ort->ReleaseValue(out);
    return result;
}

extern "C" JNIEXPORT void JNICALL
Java_com_zzh_translator_tts_MmsTts_nativeRelease(JNIEnv*, jobject, jlong ptr) {
    auto* h = reinterpret_cast<Handle*>(ptr);
    if (h == nullptr) return;
    if (h->memInfo != nullptr) g_ort->ReleaseMemoryInfo(h->memInfo);
    if (h->session != nullptr) g_ort->ReleaseSession(h->session);
    if (h->env != nullptr) g_ort->ReleaseEnv(h->env);
    delete h;
}
