package com.zzh.translator.asr

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.zzh.translator.Models
import com.zzh.translator.audio.AudioCapture
import com.zzh.translator.audio.WavWriter
import com.zzh.translator.translate.Langs
import java.io.File
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/**
 * Glue between microphone, VAD segmenter and the offline recognizer.
 * Recognition runs on a single background thread so capture never blocks.
 */
class LiveEngine(context: Context) {

    private val appContext = context.applicationContext
    private val main = Handler(Looper.getMainLooper())
    private val worker: ExecutorService =
        Executors.newSingleThreadExecutor { r -> Thread(r, "asr-worker") }

    private var capture: AudioCapture? = null
    private var transcriber: LiveTranscriber? = null

    @Volatile
    var onStatus: ((String) -> Unit)? = null

    @Volatile
    var onUtterance: ((String) -> Unit)? = null

    /** Path of the last utterance saved to disk, for diagnosis. */
    @Volatile
    var lastWavPath: String? = null

    val isRunning: Boolean get() = capture?.isRunning == true

    /** True while a decode is queued or running, so stop() can wait for it. */
    @Volatile
    private var busy = false

    /**
     * Fragments shorter than [HOLD_CHARS] are held back and glued to the next
     * fragment: a lone "outside" sent to the MT model makes it hallucinate a
     * whole paragraph. Held text is released after [HOLD_MS] of silence.
     */
    private var pending: String = ""

    private val pendingLock = Any()

    private var flushToken = 0

    private fun solidLen(s: String): Int =
        s.count { !it.isWhitespace() && it !in "，。！？、；：,.!?;:\"'\u201c\u201d\u2018\u2019" }

    private fun emit(text: String) {
        val body = text.trim()
        if (body.isEmpty()) return
        if (solidLen(body) < HOLD_CHARS) {
            synchronized(pendingLock) {
                pending = if (pending.isEmpty()) body else pending + body
                flushToken++
                val token = flushToken
                main.postDelayed({ flushIfIdle(token) }, HOLD_MS)
            }
            return
        }
        val merged = synchronized(pendingLock) {
            val m = if (pending.isEmpty()) body else pending + body
            pending = ""
            flushToken++
            m
        }
        onUtterance?.invoke(merged)
    }

    private fun flushIfIdle(token: Int) {
        val ready = synchronized(pendingLock) {
            if (token != flushToken || pending.isEmpty()) {
                null
            } else {
                val v = pending
                pending = ""
                v
            }
        }
        if (ready != null) onUtterance?.invoke(ready)
    }

    private fun drainPending(): String = synchronized(pendingLock) {
        val v = pending
        pending = ""
        flushToken++
        v
    }

    // --- Uyghur fragment accumulator -----------------------------------------
    // The Omnilingual CTC has to decide which of its 9812 characters fits, and
    // it decides from the audio it is given. Measured on the same Uyghur sample:
    // 0.5 s -> "有", 0.6 s -> "요", 0.7 s -> garbage, 1.1 s -> correct Uyghur.
    // Fragments are therefore glued together until they reach UG_MIN_SAMPLES.
    private var ugBuf = FloatArray(0)
    private var ugFill = 0
    private var ugToken = 0

    @Volatile
    private var activeTranscribe: ((FloatArray) -> String)? = null

    /** Whether the active recogniser is the Uyghur Omnilingual model. */
    @Volatile
    private var omniActive = false

    @Synchronized
    private fun ugCollect(seg: FloatArray): FloatArray? {
        if (ugFill + seg.size > ugBuf.size) {
            val grown = FloatArray(maxOf(ugFill + seg.size, 32000))
            if (ugFill > 0) System.arraycopy(ugBuf, 0, grown, 0, ugFill)
            ugBuf = grown
        }
        System.arraycopy(seg, 0, ugBuf, ugFill, seg.size)
        ugFill += seg.size
        if (ugFill >= UG_MIN_SAMPLES) {
            ugToken++
            return ugTakeLocked()
        }
        // The speaker may simply have stopped. Waiting for the next sentence
        // glued two unrelated utterances together and produced nonsense, so
        // whatever is buffered is recognised once the pause gets long enough.
        val token = ++ugToken
        main.postDelayed({ ugFlushIfIdle(token) }, UG_IDLE_MS)
        return null
    }

    /**
     * The speaker stopped: recognise whatever is buffered instead of leaving it
     * for a sentence that may never come. Previously this path decoded on its
     * own, without touching the status line and without the gain/pad that the
     * normal path applies — which is why the screen could sit on "正在听…"
     * after a complete sentence had already been captured.
     */
    private fun ugFlushIfIdle(token: Int) {
        val rest = synchronized(this) {
            if (token != ugToken || ugFill < UG_MIN_TAIL) null else ugTakeLocked()
        } ?: return
        recognize(rest)
    }

    /** Takes whatever is buffered, however short — used when capture stops. */
    @Synchronized
    private fun ugTake(): FloatArray? {
        ugToken++
        return if (ugFill == 0) null else ugTakeLocked()
    }

    private fun ugTakeLocked(): FloatArray {
        val out = FloatArray(ugFill)
        System.arraycopy(ugBuf, 0, out, 0, ugFill)
        ugFill = 0
        return out
    }

    /**
     * True when the text is plausibly Uyghur: at least 60 % of its letters are
     * Arabic or Cyrillic. Hangul / Han / Kana means the model picked the wrong
     * language outright, and translating that produces confident nonsense.
     */
    private fun looksUyghur(s: String): Boolean {
        var script = 0
        var letters = 0
        for (ch in s) {
            if (!ch.isLetter()) continue
            letters++
            if (ch in '\u0600'..'\u06FF' || ch in '\u0400'..'\u04FF') script++
        }
        // A two-letter scrap ("لن") is a fragment, not a sentence.
        return letters >= 3 && script > 0 && script * 5 >= letters * 3
    }

    /**
     * The one funnel every finished segment goes through: normalise, save for
     * diagnosis, decode, report, emit. Keeping it single means the status line
     * can never be left describing a stage that already finished.
     */
    private fun recognize(raw: FloatArray) {
        if (raw.size < 5600) return

        // Linear gain up to a comfortable level. It changes no phonetics, it
        // just stops the recogniser being fed a signal far below the level it
        // was trained on. Capture runs on UNPROCESSED, which has no AGC.
        var peak = 0f
        var energy = 0.0
        for (v in raw) {
            energy += v.toDouble() * v
            val a = kotlin.math.abs(v)
            if (a > peak) peak = a
        }
        val rms = kotlin.math.sqrt(energy / raw.size)
        if (rms < 0.0006) return

        val samples = FloatArray(raw.size)
        System.arraycopy(raw, 0, samples, 0, raw.size)
        if (peak > 0.0005f && peak < 0.5f) {
            val g = 0.7f / peak
            for (i in samples.indices) samples[i] = samples[i] * g
        }

        post { onStatus?.invoke("识别中…") }

        busy = true
        worker.execute {
            try {
                val saved = try {
                    val dir = File(
                        appContext.getExternalFilesDir(null) ?: appContext.filesDir,
                        "utt"
                    )
                    if (!dir.exists()) dir.mkdirs()
                    val f = File(dir, "last.wav")
                    WavWriter.write(f, samples, 16000)
                    f.absolutePath
                } catch (e: Exception) {
                    null
                }
                if (saved != null) lastWavPath = saved

                // A short lead-in of silence. Measured on the same real
                // utterance, decoding straight from the first speech sample
                // gave "مn ssن s كم" while 0.4 s of silence in front gave
                // "ман сесне яхш крман": the encoder's first frames are not
                // warm enough to hand a usable character to.
                val padded = FloatArray(samples.size + LEAD_SILENCE)
                System.arraycopy(samples, 0, padded, LEAD_SILENCE, samples.size)

                val text = try {
                    activeTranscribe?.invoke(padded) ?: ""
                } catch (e: Exception) {
                    "识别失败：" + (e.message ?: e.javaClass.simpleName)
                }
                Log.i("AsrMulti", "decoded chars=" + text.length + " text=" + text)

                if (omniActive && text.isEmpty()) {
                    post {
                        if (isRunning) onStatus?.invoke("没听清，请再说一次") else onStatus?.invoke("已停止")
                    }
                    main.postDelayed({
                        post { if (isRunning) onStatus?.invoke("正在听…") }
                    }, 2400)
                } else {
                    post {
                        if (text.isNotEmpty()) emit(text)
                        if (isRunning) onStatus?.invoke("正在听…") else onStatus?.invoke("已停止")
                    }
                }
            } finally {
                busy = false
            }
        }
    }

    fun start(lang: String = "zh"): Boolean {
        if (isRunning) return true

        // Chinese keeps the small, fast Paraformer; every other language goes
        // through Whisper pinned to that language. Whisper is never left to
        // detect on its own here: on a one-second utterance it guesses wrong
        // often enough that Japanese comes back as English words.
        val base = lang.trim().lowercase().replace('_', '-').substringBefore('-')
        val hint = whisperHint(base)
        // Uyghur is the exception: Whisper has no head for it, so it goes to a
        // CTC model instead of being refused.
        val omni = base == "ug"
        if (hint == null && !omni) {
            post {
                onStatus?.invoke(
                    Langs.display(lang) + " 的语音识别暂不支持（识别引擎没有这个语种），" +
                        "请用文字翻译，或让这一侧的人说中文/英语"
                )
            }
            return false
        }

        val transcribe: ((FloatArray) -> String) = if (base == "zh") {
            val zh = try {
                Models.asrZh(appContext)
            } catch (e: Exception) {
                post { onStatus?.invoke("识别模型加载失败：" + (e.message ?: e.javaClass.simpleName)) }
                return false
            }
            val fn: (FloatArray) -> String = { samples -> zh.transcribe(samples, 16000).trim() }
            fn
        } else if (base == "ug") {
            // Uyghur gets a language-specific head. The cross-lingual model was
            // the reason this side kept producing Korean, Cyrillic and two-letter
            // scraps: with 9812 characters to choose from and no language input
            // it had to guess the script from the audio alone.
            val ug = try {
                Models.asrUg(appContext)
            } catch (e: Exception) {
                post {
                    onStatus?.invoke(
                        "维吾尔语识别模型加载失败：" + (e.message ?: e.javaClass.simpleName)
                    )
                }
                return false
            }
            if (ug != null) {
                val fn: (FloatArray) -> String = { samples -> ug.transcribe(samples, 16000).trim() }
                fn
            } else {
                // Fall back to Omnilingual if it happens to be installed, so an
                // existing setup keeps working until the new graph is pushed.
                val rec = try {
                    Models.asrOmni(appContext)
                } catch (e: Exception) {
                    null
                }
                if (rec == null) {
                    post {
                        onStatus?.invoke(
                            "维吾尔语识别需要专用模型（约 317 MB），" +
                                "请到设置页导入 ug_ctc.onnx 与 tokens.txt"
                        )
                    }
                    return false
                }
                // Omnilingual alternates between uig_Cyril, uig_Arab and ULY
                // per sentence; UgScript folds all three into Uyghur Arabic so
                // the MT model gets one consistent script.
                val fn: (FloatArray) -> String = { samples ->
                    val t = UgScript.toArabic(rec.transcribe(samples, 16000), foldLatin = true)
                    if (looksUyghur(t)) t.trim() else ""
                }
                fn
            }
        } else {
            val multi = try {
                Models.asrMulti(appContext, hint!!)
            } catch (e: Exception) {
                null
            }
            if (multi == null) {
                post {
                    onStatus?.invoke(
                        if (AsrStore.isReady(appContext)) "多语言识别模型加载失败"
                        else "其他语言语音识别需要先导入 Whisper 模型（设置页）"
                    )
                }
                return false
            }
            val fn: (FloatArray) -> String = { samples -> multi.transcribe(samples, 16000).trim() }
            fn
        }

        activeTranscribe = transcribe
        omniActive = omni
        synchronized(this) {
            ugFill = 0
            ugToken++
        }

        val seg = try {
            LiveTranscriber(
                appContext,
                onSpeechStart = { post { onStatus?.invoke("正在说话…") } },
                onUtterance = { raw ->
                    if (omni) {
                        // Uyghur needs enough audio before the model will
                        // commit to a script; short fragments are glued to the
                        // next one, and the tail is released on a pause.
                        val merged = ugCollect(raw)
                        if (merged != null) recognize(merged)
                    } else {
                        recognize(raw)
                    }
                }
            )
        } catch (e: Exception) {
            post { onStatus?.invoke("VAD 初始化失败：" + (e.message ?: e.javaClass.simpleName)) }
            return false
        }

        transcriber = seg

        val cap = AudioCapture(sampleRate = 16000, onBlock = { seg.accept(it) })
        cap.onSilent = {
            post { if (isRunning) onStatus?.invoke("麦克风收不到声音，请退出其他录音应用后重试") }
        }
        if (!cap.start()) {
            seg.release()
            transcriber = null
            post { onStatus?.invoke("无法打开麦克风，请检查权限或是否被其他应用占用") }
            return false
        }

        capture = cap
        post { onStatus?.invoke("正在听…") }
        return true
    }

    fun stop() {
        val cap = capture
        capture = null
        cap?.stop()

        val seg = transcriber
        transcriber = null

        // Nothing was being captured, but a decode may still be in flight: let
        // it finish and report rather than cutting the last sentence off.
        if (seg == null) {
            val leftover = drainPending()
            if (leftover.isNotEmpty()) onUtterance?.invoke(leftover)
            post { onStatus?.invoke("已停止") }
            return
        }

        post { onStatus?.invoke("正在收尾…") }
        worker.execute {
            try {
                seg.flush()
            } catch (e: Exception) {
                // ignore
            }
            // flush() pushes the tail through onUtterance, which may have left
            // a sub-threshold Uyghur fragment buffered: recognise it rather
            // than losing the last words.
            val rest = ugTake()
            if (rest != null && rest.size >= 4000) {
                // Runs the full pipeline, so the last sentence still gets
                // translated even though the button has been released.
                recognize(rest)
            }
            seg.release()
            val leftover = drainPending()
            if (leftover.isNotEmpty()) onUtterance?.invoke(leftover)
            // "已停止" is posted by recognize() once its decode returns, so the
            // status line never claims to be done while text is still coming.
            if (!busy) post { onStatus?.invoke("已停止") }
        }
    }

    private fun post(block: () -> Unit) {
        main.post(block)
    }

    /**
     * Whisper language code for a UI language tag, or null when the recogniser
     * has no such language at all. Whisper ships 99 languages: Uyghur is
     * genuinely absent and is served by Omnilingual instead (see start()).
     */
    private fun whisperHint(base: String): String? = when (base) {
        "yue" -> "yue"
        "fil" -> "tl"
        "ug" -> null
        else -> base
    }

    private companion object {
        const val HOLD_CHARS = 5
        const val HOLD_MS = 1100L

        /**
         * 0.75 s @16 kHz before a Uyghur fragment is decoded. The dedicated head
         * commits to a script immediately — it only knows 34 Uyghur letters — so
         * the old 2 s wait is no longer needed to stop it guessing Korean; it is
         * only here so that a cough or a door does not become a translation.
         */
        const val UG_MIN_SAMPLES = 12000

        /** Shortest tail worth recognising when the speaker stops early. */
        const val UG_MIN_TAIL = 8000

        /** How long to wait for more speech before flushing what is buffered. */
        const val UG_IDLE_MS = 1200L

        /** 0.4 s of digital silence prepended before decoding. */
        const val LEAD_SILENCE = 6400
    }
}
