package com.zzh.translator.asr

import android.content.Context
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineParaformerModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig

/**
 * Chinese ASR via sherpa-onnx Paraformer (int8, 16 kHz).
 * Model files live in assets/paraformer/.
 *
 * Replaced Dolphin CTC, which duplicated syllables on some sound sequences
 * (verified on device and reproduced offline with the same audio).
 */
class ParaformerRecognizer(context: Context) {

    private val recognizer: OfflineRecognizer

    init {
        val modelConfig = OfflineModelConfig(
            paraformer = OfflineParaformerModelConfig(model = "paraformer/model.int8.onnx"),
            tokens = "paraformer/tokens.txt",
            numThreads = 4,
            debug = false,
            provider = "cpu"
        )
        val config = OfflineRecognizerConfig(
            featConfig = FeatureConfig(sampleRate = 16000, featureDim = 80, dither = 0.0f),
            modelConfig = modelConfig,
            decodingMethod = "greedy_search"
        )
        recognizer = OfflineRecognizer(context.assets, config)
    }

    fun transcribe(samples: FloatArray, sampleRate: Int): String {
        val stream = recognizer.createStream()
        try {
            stream.acceptWaveform(samples, sampleRate)
            recognizer.decode(stream)
            return recognizer.getResult(stream).text
        } finally {
            stream.release()
        }
    }

    fun release() {
        recognizer.release()
    }
}
