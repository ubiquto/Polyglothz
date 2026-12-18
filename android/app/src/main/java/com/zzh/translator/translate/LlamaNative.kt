package com.zzh.translator.translate

/**
 * Thin JNI surface over llama.cpp. One handle per loaded model.
 */
object LlamaNative {

    init {
        System.loadLibrary("ggml-base")
        System.loadLibrary("ggml")
        System.loadLibrary("ggml-cpu")
        System.loadLibrary("llama")
        System.loadLibrary("llama_bridge")
    }

    external fun nativeLoad(modelPath: String, nThreads: Int): Long

    external fun nativeTranslate(handle: Long, prompt: String, maxTokens: Int): String

    external fun nativeFree(handle: Long)
}
