package com.zzh.translator.asr

import android.content.Context
import android.util.Log
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineOmnilingualAsrCtcModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig

/**
 * Meta Omnilingual ASR, 1600+ languages in a single CTC graph.
 *
 * It exists here for the one hole Whisper cannot fill: Uyghur. Whisper's
 * 99-language table has no Uyghur token at all, so every Uyghur utterance used
 * to come back as confident Korean or Japanese instead. This model is
 * multilingual by construction — no language has to be told to it — and its
 * vocabulary carries the Uyghur-specific Arabic letters (ڭ ۆ ۇ ۈ ې ە), so the
 * output is real Uyghur text rather than a phonetic guess in another script.
 */
class OmnilingualRecognizer(context: Context) {

    private val recognizer: OfflineRecognizer

    init {
        val modelConfig = OfflineModelConfig(
            omnilingual = OfflineOmnilingualAsrCtcModelConfig(
                model = OmniStore.model(context).absolutePath
            ),
            tokens = OmniStore.tokens(context).absolutePath,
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
        Log.i("AsrMulti", "Omnilingual ready, 1600+ languages")
    }

    fun transcribe(samples: FloatArray, sampleRate: Int): String {
        val stream = recognizer.createStream()
        try {
            stream.acceptWaveform(samples, sampleRate)
            recognizer.decode(stream)
            return clean(recognizer.getResult(stream).text)
        } finally {
            stream.release()
        }
    }

    /**
     * The CTC graph emits SentencePiece-style control tokens verbatim. On a
     * fragment it cannot place (too short, wrong language guessed) the result
     * can literally be "<unk>", which must never reach the translator or the UI.
     */
    private fun clean(raw: String): String {
        var s = raw
        for (tag in SPECIALS) s = s.replace(tag, "")
        return s.replace(MULTI_SPACE, " ").trim()
    }

    private companion object {
        val SPECIALS = arrayOf("<unk>", "<s>", "</s>", "<pad>", "<blank>", "<sil>")
        val MULTI_SPACE = Regex("\\s{2,}")
    }

    fun release() {
        recognizer.release()
    }
}
