package com.zzh.translator.tts

import com.k2fsa.sherpa.onnx.GeneratedAudio

/** Common surface for the bundled synthesisers (Piper VITS, Kokoro). */
interface LocalTts {
    fun sampleRate(): Int
    fun synthesize(text: String, sid: Int = 0, speed: Float = 1.0f): GeneratedAudio
    fun release()
}
