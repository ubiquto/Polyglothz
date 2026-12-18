package com.zzh.translator.tts

import android.content.Context
import java.io.File

/**
 * MMS voice (Meta Massively Multilingual Speech) running on the onnxruntime
 * copy that sherpa-onnx already ships, through [mms_bridge].
 *
 * These models are character level: no espeak, no lexicon, no phoneme frontend.
 * The whole text pipeline is a 41-entry alphabet plus the blank interleaving
 * that VitsTokenizer performs, which is what makes a language with no Piper
 * voice possible at all.
 */
object MmsTts {

    private const val TAG = "MmsTts"

    /** Uyghur Arabic-script alphabet, taken from the model's vocab.json. */
    private val VOCAB: Map<Char, Int> = hashMapOf(
        ' ' to 40, '-' to 31, '0' to 34, '1' to 35, '2' to 36, '4' to 39,
        '5' to 38, '6' to 37,
        'ا' to 2, 'ە' to 3, 'ل' to 4, 'ن' to 5, 'ر' to 6, 'ۇ' to 7,
        'د' to 8, 'ئ' to 9, 'ت' to 10, 'ق' to 11, 'م' to 12, 'ي' to 13,
        'ب' to 14, 'س' to 15, 'ك' to 16, 'ش' to 17, 'ڭ' to 18, 'غ' to 19,
        'پ' to 20, 'ې' to 21, 'ز' to 22, 'ۈ' to 23, 'و' to 24, 'ھ' to 25,
        'چ' to 26, 'گ' to 27, 'خ' to 28, 'ۋ' to 29, 'ۆ' to 30, 'ج' to 32,
        'ف' to 33, 'ى' to 0
    )

    private val handles = HashMap<String, Long>()
    private val lock = Any()

    private val bridgeLoaded: Boolean = runCatching {
        System.loadLibrary("mms_bridge")
        true
    }.getOrDefault(false)

    private external fun nativeCreate(modelPath: String): Long
    private external fun nativeSynthesize(handle: Long, ids: LongArray): FloatArray?
    private external fun nativeRelease(handle: Long)

    private fun modelOf(context: Context, code: String): File =
        File(File(File(context.getExternalFilesDir(null), "tts"), "mms_" + code), "model.onnx")

    fun isAvailable(context: Context, code: String): Boolean =
        bridgeLoaded && modelOf(context, code).let { it.isFile && it.length() > 1024 * 1024 }

    /**
     * VitsTokenizer with add_blank=true emits 0, id, 0, id, ..., 0. Characters
     * outside the alphabet (Arabic punctuation, Latin, CJK) become a space so
     * the model still gets a natural pause instead of a dropped syllable.
     */
    fun textToIds(text: String): LongArray {
        val out = ArrayList<Long>(text.length * 2 + 2)
        out.add(0L)
        for (ch in text) {
            val id: Int? = VOCAB[ch] ?: if (ch.isWhitespace() || !ch.isLetter()) VOCAB[' '] else null
            if (id == null) continue
            out.add(id.toLong())
            out.add(0L)
        }
        return out.toLongArray()
    }

    /** Returns mono float PCM, or null when the pack is missing or inference fails. */
    fun synthesize(context: Context, code: String, text: String): FloatArray? {
        if (!bridgeLoaded) return null
        val model = modelOf(context, code)
        if (!model.isFile) return null
        synchronized(lock) {
            val key = model.absolutePath
            val handle = handles[key] ?: nativeCreate(key).also { handles[key] = it }
            if (handle == 0L) return null
            val ids = textToIds(text)
            if (ids.size < 8) return null
            return runCatching { nativeSynthesize(handle, ids) }.getOrNull()?.takeIf { it.isNotEmpty() }
        }
    }

    fun release() {
        synchronized(lock) {
            handles.forEach { (_, h) -> runCatching { nativeRelease(h) } }
            handles.clear()
        }
    }
}
