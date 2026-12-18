package com.zzh.translator.asr

import android.content.Context
import android.util.Log
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineOmnilingualAsrCtcModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.zzh.translator.audio.WavReader
import java.io.File

/**
 * Uyghur recogniser backed by the language-specific XLS-R CTC head.
 *
 * Why it goes through sherpa's "omnilingual" slot rather than the ONNX Runtime
 * Java API: this app already ships sherpa-onnx, and sherpa's bundled
 * libonnxruntime.so exports `OrtGetApiBase` with a symbol version
 * (`VERS_1.17.1`) while the ORT Java bindings link against the unversioned
 * symbol. Android's linker matches versions exactly, so the two cannot share
 * one libonnxruntime.so — and sherpa's own natives reject a substitute build.
 * Loading through sherpa keeps one runtime and one native stack.
 *
 * The graph must present the waveform as `x` and logits as `logits`, which is
 * why it is exported that way; the output vocabulary holds 34 Uyghur Arabic
 * letters only, so the model physically cannot answer in Korean or Cyrillic.
 */
class UyghurCtcRecognizer(context: Context) {

    private val recognizer: OfflineRecognizer

    init {
        val modelConfig = OfflineModelConfig(
            omnilingual = OfflineOmnilingualAsrCtcModelConfig(
                model = UgStore.model(context).absolutePath
            ),
            tokens = UgStore.tokens(context).absolutePath,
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
        Log.i("AsrMulti", "Uyghur CTC ready")
        probeFiles(context)
    }

    /**
     * Run any `ug_probe*.wav` sitting in the app's external files dir through
     * the same path the microphone uses, and log the result. Lets a recorded
     * clip be checked on the device itself, with no UI and no guessing about
     * what the microphone actually captured.
     */
    private fun probeFiles(context: Context) {
        val dir = context.getExternalFilesDir(null) ?: return
        val todo = dir.listFiles { f ->
            f.isFile && f.name.startsWith("ug_probe") && f.name.endsWith(".wav") &&
                !f.name.contains(".probed")
        } ?: return
        if (todo.isEmpty()) return
        Thread {
            for (f in todo) {
                val t0 = System.currentTimeMillis()
                val out = runCatching {
                    val pcm = WavReader.read(f)
                    val text = transcribe(pcm.samples, pcm.sampleRate)
                    "${pcm.samples.size / pcm.sampleRate.toFloat()}s -> $text"
                }.getOrElse { "ERR " + it.message }
                val ms = System.currentTimeMillis() - t0
                Log.i("AsrMulti", "probe ${f.name} ${ms}ms $out")
                f.renameTo(File(dir, f.name.replace(".wav", ".probed.wav")))
            }
        }.apply { isDaemon = true }.start()
    }

    fun transcribe(samples: FloatArray, sampleRate: Int): String {
        if (samples.isEmpty()) return ""
        val stream = recognizer.createStream()
        try {
            stream.acceptWaveform(samples, sampleRate)
            recognizer.decode(stream)
            val raw = recognizer.getResult(stream).text
            return clean(raw)
        } finally {
            stream.release()
        }
    }

    /**
     * Id 0 is the word delimiter in this tokeniser and prints as `|`; the rest
     * of the control tokens should never be emitted but are stripped anyway.
     */
    private fun clean(raw: String): String {
        var s = raw
        for (tag in SPECIALS) s = s.replace(tag, "")
        s = s.replace('|', ' ')
        return s.replace(MULTI_SPACE, " ").trim()
    }

    fun release() {
        runCatching { recognizer.release() }
    }

    private companion object {
        val SPECIALS = arrayOf("<unk>", "<s>", "</s>", "<pad>", "<blank>", "<sil>")
        val MULTI_SPACE = Regex("\\s{2,}")
    }
}
