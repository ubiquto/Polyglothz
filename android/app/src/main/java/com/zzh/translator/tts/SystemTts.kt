package com.zzh.translator.tts

import android.content.Context
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Thin blocking wrapper over the platform TextToSpeech engine.
 *
 * The bundled sherpa-onnx MeloTTS frontend produces garbled audio on this
 * device, so the system voice carries playback until that is sorted out. Phones
 * ship an offline Mandarin voice, which is both faster and clearly intelligible.
 */
object SystemTts {

    private const val TAG = "SystemTts"

    @Volatile
    private var engine: TextToSpeech? = null

    @Volatile
    private var initialized = false

    fun localeFor(code: String): Locale? = when (code) {
        "zh" -> Locale.SIMPLIFIED_CHINESE
        "zh_tw" -> Locale.TRADITIONAL_CHINESE
        "yue" -> Locale.forLanguageTag("zh-HK")
        "en" -> Locale.US
        "ja" -> Locale.JAPAN
        "ko" -> Locale.KOREA
        "fr" -> Locale.FRANCE
        "de" -> Locale.GERMANY
        "es" -> Locale.forLanguageTag("es-ES")
        "pt" -> Locale.forLanguageTag("pt-PT")
        "it" -> Locale.ITALY
        "ru" -> Locale.forLanguageTag("ru-RU")
        "ar" -> Locale.forLanguageTag("ar-SA")
        "hi" -> Locale.forLanguageTag("hi-IN")
        "th" -> Locale.forLanguageTag("th-TH")
        "vi" -> Locale.forLanguageTag("vi-VN")
        "id" -> Locale.forLanguageTag("id-ID")
        "ms" -> Locale.forLanguageTag("ms-MY")
        "tr" -> Locale.forLanguageTag("tr-TR")
        "nl" -> Locale.forLanguageTag("nl-NL")
        "pl" -> Locale.forLanguageTag("pl-PL")
        "uk" -> Locale.forLanguageTag("uk-UA")
        "fa" -> Locale.forLanguageTag("fa-IR")
        "ur" -> Locale.forLanguageTag("ur-PK")
        "he" -> Locale.forLanguageTag("he-IL")
        "kk" -> Locale.forLanguageTag("kk-KZ")
        "ug" -> Locale.forLanguageTag("ug-CN")
        else -> null
    }

    private fun ensure(context: Context): Boolean {
        if (initialized && engine != null) return true
        synchronized(this) {
            if (initialized && engine != null) return true
            val app = context.applicationContext
            val latch = CountDownLatch(1)
            var ok = false
            val created = TextToSpeech(app) { status ->
                ok = status == TextToSpeech.SUCCESS
                latch.countDown()
            }
            if (!latch.await(10, TimeUnit.SECONDS)) {
                Log.w(TAG, "engine init timed out")
                runCatching { created.shutdown() }
                return false
            }
            if (!ok) {
                Log.w(TAG, "engine init failed")
                runCatching { created.shutdown() }
                return false
            }
            engine = created
            initialized = true
            Log.i(TAG, "engine ready, default=" + created.defaultEngine)
            return true
        }
    }

    fun isAvailableFor(context: Context, code: String): Boolean {
        if (!ensure(context)) return false
        val e = engine ?: return false
        val locale = localeFor(code) ?: return false
        val res = e.isLanguageAvailable(locale)
        return res == TextToSpeech.LANG_AVAILABLE ||
            res == TextToSpeech.LANG_COUNTRY_AVAILABLE ||
            res == TextToSpeech.LANG_COUNTRY_VAR_AVAILABLE
    }

    /** Speaks [text] and blocks until the engine reports completion. */
    fun speak(context: Context, text: String, code: String): Boolean {
        val body = text.trim()
        if (body.isEmpty()) return false
        if (!ensure(context)) return false
        val e = engine ?: return false
        val locale = localeFor(code) ?: return false

        val res = e.setLanguage(locale)
        if (res == TextToSpeech.LANG_MISSING_DATA || res == TextToSpeech.LANG_NOT_SUPPORTED) {
            Log.w(TAG, "no voice for $code ($res)")
            return false
        }

        val done = CountDownLatch(1)
        e.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) {}

            override fun onDone(utteranceId: String?) {
                done.countDown()
            }

            override fun onError(utteranceId: String?) {
                Log.w(TAG, "utterance error $utteranceId")
                done.countDown()
            }

            override fun onError(utteranceId: String?, errorCode: Int) {
                Log.w(TAG, "utterance error $utteranceId code=$errorCode")
                done.countDown()
            }
        })

        val id = "utt-" + System.nanoTime()
        val queued = e.speak(body, TextToSpeech.QUEUE_FLUSH, null, id)
        if (queued != TextToSpeech.SUCCESS) {
            Log.w(TAG, "speak() refused")
            return false
        }
        val finished = done.await(60, TimeUnit.SECONDS)
        if (!finished) {
            Log.w(TAG, "playback timed out")
            runCatching { e.stop() }
        }
        return true
    }

    fun stop() {
        runCatching { engine?.stop() }
    }

    fun release() {
        runCatching { engine?.shutdown() }
        engine = null
        initialized = false
    }
}
