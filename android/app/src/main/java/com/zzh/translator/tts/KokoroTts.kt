package com.zzh.translator.tts

import com.k2fsa.sherpa.onnx.GeneratedAudio
import com.k2fsa.sherpa.onnx.OfflineTts
import com.k2fsa.sherpa.onnx.OfflineTtsConfig
import com.k2fsa.sherpa.onnx.OfflineTtsKokoroModelConfig
import com.k2fsa.sherpa.onnx.OfflineTtsModelConfig
import java.io.File

/**
 * Kokoro multi-language voices. Kokoro covers languages Piper has no voice for
 * (Japanese in particular) and needs the espeak-ng frontend for non-Han text.
 *
 * Directory layout inside [modelDir]:
 *   model.onnx
 *   voices.bin
 *   tokens.txt
 */
class KokoroTts(
    modelDir: String,
    lang: String,
    dataDir: String,
    numThreads: Int = 2
) : LocalTts {

    private val tts: OfflineTts

    init {
        val dir = File(modelDir).absolutePath
        val kokoro = OfflineTtsKokoroModelConfig(
            model = "$dir/model.onnx",
            voices = "$dir/voices.bin",
            tokens = "$dir/tokens.txt",
            dataDir = dataDir,
            lexicon = "",
            lang = lang,
            dictDir = "",
            lengthScale = 1.0f
        )
        val modelConfig = OfflineTtsModelConfig(
            kokoro = kokoro,
            numThreads = numThreads,
            debug = false,
            provider = "cpu"
        )
        val config = OfflineTtsConfig(
            model = modelConfig,
            ruleFsts = "",
            ruleFars = "",
            maxNumSentences = 100,
            silenceScale = 0.2f
        )
        tts = OfflineTts(null, config)
    }

    override fun sampleRate(): Int = tts.sampleRate()

    override fun synthesize(text: String, sid: Int, speed: Float): GeneratedAudio =
        tts.generate(text, sid, speed)

    override fun release() {
        tts.release()
    }
}
