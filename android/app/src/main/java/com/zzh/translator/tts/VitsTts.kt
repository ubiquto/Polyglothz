package com.zzh.translator.tts

import android.content.res.AssetManager
import com.k2fsa.sherpa.onnx.GeneratedAudio
import com.k2fsa.sherpa.onnx.OfflineTts
import com.k2fsa.sherpa.onnx.OfflineTtsConfig
import com.k2fsa.sherpa.onnx.OfflineTtsModelConfig
import com.k2fsa.sherpa.onnx.OfflineTtsVitsModelConfig
import java.io.File

/**
 * sherpa-onnx VITS wrapper that can load a voice either from assets or from
 * an absolute directory on external storage (runtime downloaded voices).
 *
 * Directory layout inside [modelDir]:
 *   model.onnx
 *   tokens.txt
 *   espeak-ng-data/     (piper voices only)
 *   lexicon.txt         (optional)
 */
class VitsTts(
    assets: AssetManager?,
    modelDir: String,
    numThreads: Int = 2,
    defaultSid: Int = 0,
    inAssets: Boolean = false,
    dataDirOverride: String = ""
) : LocalTts {

    private val tts: OfflineTts
    val speakerId: Int = defaultSid

    init {
        val dir = if (inAssets) modelDir else absoluteDir(modelDir)
        // MeloTTS converts Chinese through lexicon.txt (one line per character,
        // e.g. "\u4f60 n i 3 3"). Leaving it empty makes every Han character OOV,
        // which yields a fraction of a second of near-silence.
        val lexPath = join(dir, "lexicon.txt")
        val lex = if (File(lexPath).isFile && File(lexPath).length() > 1024) lexPath else ""
        // Every Piper voice needs the espeak-ng-data frontend, but it is
        // language independent (one dictionary set covers all languages), so a
        // single shared copy serves all packs and saves ~19 MB per language.
        // A pack that ships its own lexicon must NOT see espeak: on the older
        // bundled sherpa build an espeak data dir takes precedence over the
        // lexicon, so Cantonese came out as Mandarin-espeak gibberish.
        val localData = join(dir, "espeak-ng-data")
        val dataDir = if (File(localData).isDirectory) localData
        else if (lex.isNotEmpty()) ""
        else if (dataDirOverride.isNotEmpty() && File(dataDirOverride).isDirectory) dataDirOverride
        else localData
        val dictPath = join(dir, "dict")
        val rulePath = join(dir, "rule.fst")
        val vits = OfflineTtsVitsModelConfig(
            model = join(dir, "model.onnx"),
            lexicon = lex,
            tokens = join(dir, "tokens.txt"),
            dataDir = dataDir,
            dictDir = if (hasJiebaLexicon(dictPath)) dictPath else ""
        )
        val modelConfig = OfflineTtsModelConfig(
            vits = vits,
            numThreads = numThreads,
            debug = false,
            provider = "cpu"
        )
        // maxNumSentences defaults to 1, which silently truncates anything past
        // the first sentence.
        val config = OfflineTtsConfig(
            model = modelConfig,
            ruleFsts = if (File(rulePath).isFile && File(rulePath).length() > 1024) rulePath else "",
            ruleFars = "",
            maxNumSentences = 100,
            silenceScale = 0.2f
        )
        tts = if (inAssets && assets != null) OfflineTts(assets, config) else OfflineTts(null, config)
    }

    private fun absoluteDir(path: String): String = File(path).absolutePath

    /** sherpa-onnx wants openfst-style jieba lexicons, not the plain utf8 ones. */
    private fun hasJiebaLexicon(dictPath: String): Boolean =
        File(dictPath, "jieba.dict.lexicon").isFile

    private fun join(base: String, name: String): String =
        base.trimEnd('/') + "/" + name

    override fun sampleRate(): Int = tts.sampleRate()

    fun numSpeakers(): Int = tts.numSpeakers()

    override fun synthesize(text: String, sid: Int, speed: Float): GeneratedAudio =
        tts.generate(text, sid, speed)

    fun synthesizeToFile(text: String, outPath: String, sid: Int = speakerId, speed: Float = 1.0f): Boolean =
        tts.generate(text, sid, speed).save(outPath)

    override fun release() {
        tts.release()
    }
}
