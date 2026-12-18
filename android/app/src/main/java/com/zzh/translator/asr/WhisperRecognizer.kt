package com.zzh.translator.asr

import android.content.Context
import android.util.Log
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.k2fsa.sherpa.onnx.OfflineWhisperModelConfig

/**
 * Multilingual ASR via sherpa-onnx Whisper.
 *
 * [language] pins the decoder to one language. Empty means "detect it", which
 * is only right for a file of unknown origin: Whisper's detector works on
 * 30 s windows, so on a 1-3 s utterance it very often guesses wrong and returns
 * that wrong language's phonetics instead — Japanese speech comes back as
 * "soft sticky teeth", Korean as romanised gibberish. Face-to-face talk knows
 * which side is speaking, so it always passes an explicit code.
 *
 * ("auto" is rejected by the native layer; "" is the value it understands.)
 */
class WhisperRecognizer(context: Context, val hint: String = "") {

    private val recognizer: OfflineRecognizer

    init {
        val modelConfig = OfflineModelConfig(
            whisper = OfflineWhisperModelConfig(
                encoder = AsrStore.encoder(context).absolutePath,
                decoder = AsrStore.decoder(context).absolutePath,
                language = hint,
                task = "transcribe",
                tailPaddings = -1
            ),
            tokens = AsrStore.tokens(context).absolutePath,
            numThreads = 4,
            debug = false,
            provider = "cpu"
        )
        val config = OfflineRecognizerConfig(
            featConfig = FeatureConfig(sampleRate = 16000, featureDim = 80, dither = 0.0f),
            modelConfig = modelConfig,
            decodingMethod = "greedy_search"
        )
        recognizer = OfflineRecognizer(config = config)
        Log.i("AsrMulti", "Whisper ready, language=" + (if (hint.isEmpty()) "auto" else hint))
    }

    /** Language Whisper last guessed, exposed for the UI only. */
    @Volatile
    var lastLang: String = ""
        private set

    fun transcribe(samples: FloatArray, sampleRate: Int): String {
        val stream = recognizer.createStream()
        try {
            stream.acceptWaveform(samples, sampleRate)
            recognizer.decode(stream)
            val result = recognizer.getResult(stream)
            lastLang = runCatching { result.lang }.getOrDefault("").orEmpty()
            return result.text.trim()
        } finally {
            stream.release()
        }
    }

    fun release() {
        recognizer.release()
    }
}
