package com.zzh.translator

import android.content.Context
import com.zzh.translator.asr.AsrStore
import com.zzh.translator.asr.OmniStore
import com.zzh.translator.asr.OmnilingualRecognizer
import com.zzh.translator.asr.ParaformerRecognizer
import com.zzh.translator.asr.UgStore
import com.zzh.translator.asr.UyghurCtcRecognizer
import com.zzh.translator.asr.WhisperRecognizer
import com.zzh.translator.translate.ModelStore
import com.zzh.translator.translate.TranslateEngine

/**
 * Keeps heavy native models alive across recompositions and screens.
 */
object Models {

    @Volatile
    private var asrZhInstance: ParaformerRecognizer? = null

    @Volatile
    private var mtInstance: TranslateEngine? = null

    fun asrZh(context: Context): ParaformerRecognizer {
        asrZhInstance?.let { return it }
        synchronized(this) {
            asrZhInstance?.let { return it }
            val created = ParaformerRecognizer(context.applicationContext)
            asrZhInstance = created
            return created
        }
    }

    /**
     * Multilingual recogniser, keyed by the language it is pinned to. Returns
     * null until the Whisper graphs have been imported, so callers can surface
     * the import path instead of failing deep inside JNI.
     *
     * Two live instances are kept at most: the pinned one the talk screen is
     * using, plus the auto-detecting one that "recognise a picked file" needs
     * for audio of unknown origin. Building a third evicts the least recently
     * used — by then the talk screen has already switched away from it.
     */
    private val asrMultiCache =
        object : LinkedHashMap<String, WhisperRecognizer>(4, 0.75f, true) {
            override fun removeEldestEntry(
                eldest: MutableMap.MutableEntry<String, WhisperRecognizer>?
            ): Boolean {
                val over = size > 2
                if (over) eldest?.value?.let { runCatching { it.release() } }
                return over
            }
        }

    fun asrMulti(context: Context, language: String = ""): WhisperRecognizer? {
        synchronized(this) {
            asrMultiCache[language]?.let { return it }
            if (!AsrStore.isReady(context)) return null
            val created = WhisperRecognizer(context.applicationContext, language)
            asrMultiCache[language] = created
            return created
        }
    }

    /**
     * Uyghur-specific CTC head (XLS-R 300M fine-tuned on Uyghur). This is what
     * actually reads Uyghur now: it can only emit Uyghur letters, so it cannot
     * fall back to Korean or Cyrillic the way the cross-lingual graph did, and
     * at 317 MB int8 it is also four times faster.
     *
     * Returns null when the graph has not been imported, so the caller can
     * fall back to Omnilingual or point at the import screen.
     */
    @Volatile
    private var asrUgInstance: UyghurCtcRecognizer? = null

    fun asrUg(context: Context): UyghurCtcRecognizer? {
        asrUgInstance?.let { return it }
        synchronized(this) {
            asrUgInstance?.let { return it }
            if (!UgStore.isReady(context)) return null
            val created = UyghurCtcRecognizer(context.applicationContext)
            asrUgInstance = created
            return created
        }
    }

    /**
     * Omnilingual recogniser, for languages Whisper has no head for (Uyghur).
     * Returns null until the ~1 GB graph is in place, so the caller can point
     * at the import path instead of failing inside JNI.
     */
    @Volatile
    private var asrOmniInstance: OmnilingualRecognizer? = null

    fun asrOmni(context: Context): OmnilingualRecognizer? {
        asrOmniInstance?.let { return it }
        synchronized(this) {
            asrOmniInstance?.let { return it }
            if (!OmniStore.isReady(context)) return null
            val created = OmnilingualRecognizer(context.applicationContext)
            asrOmniInstance = created
            return created
        }
    }

    /**
     * Loads the translation model once. Returns null when the GGUF has not been
     * imported yet, so the UI can offer the import path instead.
     */
    fun translate(context: Context): TranslateEngine? {
        mtInstance?.let { if (it.isLoaded) return it }
        if (!ModelStore.isReady(context)) return null
        synchronized(this) {
            mtInstance?.let { if (it.isLoaded) return it }
            val created = TranslateEngine(ModelStore.file(context).absolutePath, 6)
            return if (created.load()) {
                mtInstance = created
                created
            } else {
                created.close()
                null
            }
        }
    }
}
