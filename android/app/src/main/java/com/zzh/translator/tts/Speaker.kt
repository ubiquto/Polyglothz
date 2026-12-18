package com.zzh.translator.tts

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.util.Log
import com.zzh.translator.audio.WavWriter
import java.io.File
import org.json.JSONArray

/**
 * Which voice pack serves which language.
 * Packs live under <externalFilesDir>/tts/<dir>/ with model.onnx + tokens.txt.
 */
object TtsVoices {

    private data class Pack(
        val dir: String,
        val sid: Int,
        val label: String,
        val engine: String = "vits"
    )

    /**
     * Piper voices bundled with the app. Every entry is a VITS model driven by
     * the shared espeak-ng frontend, so one directory of phoneme data covers
     * all of them.
     */
    private val builtinPacks = linkedMapOf(
        "zh" to Pack("piper_zh", 0, "中文"),
        "en" to Pack("piper_en", 0, "英语"),
        "ru" to Pack("piper_ru", 0, "俄语"),
        "ar" to Pack("piper_ar", 0, "阿拉伯语"),
        "fr" to Pack("piper_fr", 0, "法语"),
        "de" to Pack("piper_de", 0, "德语"),
        "es" to Pack("piper_es", 0, "西班牙语"),
        "pt" to Pack("piper_pt", 0, "葡萄牙语"),
        "it" to Pack("piper_it", 0, "意大利语"),
        "vi" to Pack("piper_vi", 0, "越南语"),
        "id" to Pack("piper_id", 0, "印尼语"),
        "tr" to Pack("piper_tr", 0, "土耳其语"),
        "pl" to Pack("piper_pl", 0, "波兰语"),
        "uk" to Pack("piper_uk", 0, "乌克兰语"),
        "cs" to Pack("piper_cs", 0, "捷克语"),
        "sv" to Pack("piper_sv", 0, "瑞典语"),
        "da" to Pack("piper_da", 0, "丹麦语"),
        "fi" to Pack("piper_fi", 0, "芬兰语"),
        "no" to Pack("piper_no", 0, "挪威语"),
        "el" to Pack("piper_el", 0, "希腊语"),
        "hu" to Pack("piper_hu", 0, "匈牙利语"),
        "ro" to Pack("piper_ro", 0, "罗马尼亚语"),
        "sk" to Pack("piper_sk", 0, "斯洛伐克语"),
        "sl" to Pack("piper_sl", 0, "斯洛文尼亚语"),
        "sr" to Pack("piper_sr", 0, "塞尔维亚语"),
        "ca" to Pack("piper_ca", 0, "加泰罗尼亚语"),
        "fa" to Pack("piper_fa", 0, "波斯语"),
        "hi" to Pack("piper_hi", 0, "印地语"),
        "ne" to Pack("piper_ne", 0, "尼泊尔语"),
        "ka" to Pack("piper_ka", 0, "格鲁吉亚语"),
        // kk_KZ/raya — the only female Kazakh voice in the Piper voice set, and
        // only published at x_low (16 kHz). The alternative, iseke, is male:
        // a swap here means swapping _piper_all/kk and re-pushing the pack.
        "kk" to Pack("piper_kk", 0, "哈萨克语"),
        "sw" to Pack("piper_sw", 0, "斯瓦希里语"),
        "is" to Pack("piper_is", 0, "冰岛语"),
        "lt" to Pack("piper_lt", 0, "立陶宛语"),
        "lv" to Pack("piper_lv", 0, "拉脱维亚语"),
        "cy" to Pack("piper_cy", 0, "威尔士语"),
        "lb" to Pack("piper_lb", 0, "卢森堡语"),
        "nl" to Pack("piper_nl", 0, "荷兰语"),
        "ko" to Pack("piper_ko", 0, "韩语"),
        "th" to Pack("piper_th", 0, "泰语"),
        // Japanese: Kokoro only reaches Japanese through the espeak frontend on
        // this engine build and reads it with a heavy accent, and the MeloTTS
        // attempt (melo_ja) shipped a 13k-entry lexicon that silently drops any
        // word it does not know, so long Japanese sentences came out as a
        // fraction of a second of audio. This is the regular Piper voice
        // trained on espeak ja phonemes, i.e. the exact same code path as every
        // other pack here.
        // Japanese: the Piper ja voice is an open_jtalk frontend that this
        // engine cannot drive, and espeak reads the script badly. MeloTTS is a
        // plain VITS graph, so its frontend lives in JaG2p and the graph runs
        // on onnxruntime.
        "ja" to Pack("melo_ja", 0, "日语", "melo"),
        // Uyghur has no Piper voice and espeak-ng cannot front it either, so
        // this is a Meta MMS character-level model run on onnxruntime (see
        // MmsTts). Single speaker, 16 kHz, 41-symbol alphabet.
        "ug" to Pack("mms_ug", 0, "维吾尔语", "mms"),
        // Cantonese: 22050 Hz VITS driven by a Jyutping lexicon, exported for
        // sherpa-onnx. It used to alias onto the Mandarin pack, which read
        // Cantonese text with Mandarin phonetics — audible but wrong, and the
        // whole point of picking 粤语 is that it should not sound like 普通话.
        "yue" to Pack("vits_yue", 0, "粤语", "vitslex")
    )

    private val aliases = mapOf(
        "zh-CN" to "zh", "zh-TW" to "zh", "cmn" to "zh",
        "en-US" to "en", "en-GB" to "en",
        "pt-BR" to "pt", "pt-PT" to "pt",
        "es-MX" to "es", "ar-SA" to "ar", "fa-IR" to "fa"
    )

    /** Maps any caller-supplied tag ("zh-CN", "en_US") onto a pack key. */
    private fun norm(code: String): String {
        val base = code.trim().replace('_', '-')
        aliases[base]?.let { return it }
        return base.substringBefore('-').lowercase()
    }

    /** Shared espeak-ng phoneme data: one copy serves every pack. */
    fun sharedDataDir(context: Context): File? {
        val d = File(File(context.getExternalFilesDir(null), "tts"), "espeak-ng-data")
        return if (d.isDirectory) d else null
    }

    private fun ttsRoot(context: Context): File = File(context.getExternalFilesDir(null), "tts")

    /**
     * Community/user voice packs, merged over the built-in table. Two ways in,
     * no recompile needed:
     *  1. files/tts/voices.json — explicit registration:
     *     [{"code":"bo","dir":"piper_bo","label":"藏语","engine":"vits","sid":0}, ...]
     *  2. drop a folder files/tts/piper_<code>/ (or mms_<code>/) holding
     *     model.onnx (+ tokens.txt for Piper) and it is auto-discovered.
     */
    @Volatile private var merged: Map<String, Pack> = builtinPacks
    @Volatile private var externalSignature: String? = null

    private fun signatureOf(context: Context): String {
        val root = ttsRoot(context)
        val json = File(root, "voices.json")
        val dirs = root.listFiles()?.filter { it.isDirectory }?.map { it.name }?.sorted()?.joinToString(",") ?: ""
        return "${json.lastModified()}|$dirs"
    }

    /** Re-reads voices.json + rescans the tts dir when either changed. */
    @Synchronized
    fun refresh(context: Context) {
        val sig = signatureOf(context)
        if (sig == externalSignature) return
        val root = ttsRoot(context)
        val extra = linkedMapOf<String, Pack>()

        val json = File(root, "voices.json")
        if (json.isFile) {
            runCatching {
                val arr = JSONArray(json.readText())
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    val code = o.optString("code").trim()
                    val dir = o.optString("dir").trim()
                    if (code.isEmpty() || dir.isEmpty()) continue
                    val label = o.optString("label").ifEmpty { code }
                    val engine = o.optString("engine").ifEmpty { "vits" }
                    extra[code] = Pack(dir, o.optInt("sid", 0), label, engine)
                }
            }.onFailure { Log.w("TtsVoices", "voices.json parse failed", it) }
        }

        root.listFiles()?.filter { it.isDirectory }?.forEach { d ->
            val name = d.name
            val isMms = name.startsWith("mms_")
            val code = when {
                name.startsWith("piper_") -> name.removePrefix("piper_")
                isMms -> name.removePrefix("mms_")
                else -> null
            } ?: return@forEach
            if (builtinPacks.containsKey(code) || extra.containsKey(code)) return@forEach
            val model = File(d, "model.onnx")
            if (!(model.exists() && model.length() > 1024 * 1024)) return@forEach
            extra[code] = Pack(name, 0, code, if (isMms) "mms" else "vits")
        }

        // Built-ins first, community packs override on key clash.
        merged = LinkedHashMap<String, Pack>(builtinPacks).apply { putAll(extra) }
        externalSignature = sig
    }

    fun packDir(context: Context, code: String): File? {
        refresh(context)
        val p = merged[norm(code)] ?: return null
        val dir = File(File(context.getExternalFilesDir(null), "tts"), p.dir)
        val model = File(dir, "model.onnx")
        val bigEnough = model.exists() && model.length() > 1024 * 1024
        // MMS and Melo packs carry their own frontend; only Piper needs a
        // tokens.txt next to the model.
        val needsTokens = p.engine != "mms" && p.engine != "melo"
        // A lexicon-driven VITS is unusable without its lexicon: every Han
        // character would be OOV and the clip comes out nearly silent.
        val needsLexicon = p.engine == "vitslex"
        val ready = if (needsTokens) {
            bigEnough && File(dir, "tokens.txt").exists() &&
                (!needsLexicon || (File(dir, "lexicon.txt").isFile && File(dir, "lexicon.txt").length() > 1024))
        } else bigEnough
        return if (ready) dir else null
    }

    fun sid(code: String): Int = merged[norm(code)]?.sid ?: 0

    fun engine(code: String): String = merged[norm(code)]?.engine ?: "vits"

    /** espeak language tag Kokoro expects for this pack. */
    fun kokoroLang(code: String): String = when (norm(code)) {
        "ja" -> "ja"
        "zh" -> "cmn"
        else -> norm(code)
    }

    fun label(code: String): String = merged[norm(code)]?.label ?: "无语音包"

    fun hasVoice(context: Context, code: String): Boolean = packDir(context, code) != null

    fun supportedCodes(context: Context): List<String> {
        refresh(context)
        return merged.keys.toList()
    }

    /** "<code>=<label>" for every pack that is actually installed. */
    fun installed(context: Context): List<String> =
        supportedCodes(context).mapNotNull { c ->
            packDir(context, c)?.let { "$c=${label(c)}" }
        }
}

/** Synthesises speech with sherpa-onnx VITS and plays it through AudioTrack. */
object Speaker {

    @Volatile private var engine: LocalTts? = null

    @Volatile private var engineKey: String? = null

    @Volatile private var track: AudioTrack? = null

    /** Which engine served the last utterance: "system", "vits" or "none". */
    @Volatile var lastEngine: String = "none"
        private set

    /** Text the recogniser heard in the last synthesised clip (debug only). */
    @Volatile var lastAsrBack: String = ""

    private val lock = Any()

    /** Raised by [stop] and polled by the playback loop. Releasing the track
     *  from another thread while AudioTrack.write is blocked only throws inside
     *  that call, so playback is told to bail out and clean up after itself. */
    @Volatile private var stopFlag = false

    fun stop() {
        stopFlag = true
        SystemTts.stop()
        synchronized(lock) {
            runCatching { track?.pause() }
            runCatching { track?.flush() }
        }
    }

    fun isReady(context: Context, code: String): Boolean =
        SystemTts.isAvailableFor(context, code) || TtsVoices.hasVoice(context, code)

    /** Blocks until the utterance has been played. */
    fun speak(context: Context, text: String, code: String, speed: Float = 1.0f): Boolean {
        val body = text.trim()
        if (body.isEmpty()) return false
        // A dedicated MMS/Melo pack wins over the platform engine. Android TTS
        // tends to accept every BCP-47 tag and then read an unknown script
        // with the default language model.
        TtsVoices.refresh(context)
        val own = TtsVoices.engine(code)
        if (own == "mms" || own == "melo" || own == "vitslex") {
            val ok = speakVits(context, foldForVoice(body, code), code, speed)
            lastEngine = if (ok) "vits" else "none"
            return ok
        }
        // The platform engine is clear and instant; the VITS pack is the fallback.
        if (SystemTts.speak(context, body, code)) {
            lastEngine = "system"
            return true
        }
        val vits = speakVits(context, foldForVoice(body, code), code, speed)
        lastEngine = if (vits) "vits" else "none"
        return vits
    }

    /**
     * Cantonese is displayed in traditional characters so it reads as Cantonese
     * at a glance, but the vits_yue pack is driven by a simplified-only Jyutping
     * lexicon: handed traditional text it drops every traditional-only character
     * and the listener hears missing words. Fold at the last moment, so the UI
     * keeps the traditional spelling and the audio stays complete.
     */
    private fun foldForVoice(body: String, code: String): String =
        if (TtsVoices.engine(code) == "vitslex") T2S.fold(body) else body

    /** Forces the bundled VITS pack, skipping the platform voice. */
    fun speakLocal(
        context: Context,
        text: String,
        code: String,
        speed: Float = 1.0f,
        sid: Int = -1,
        play: Boolean = true
    ): Boolean {
        val body = text.trim()
        if (body.isEmpty()) return false
        val ok = speakVits(context, foldForVoice(body, code), code, speed, sid, play)
        lastEngine = if (ok) "vits" else "none"
        return ok
    }

    private fun speakVits(
        context: Context,
        body: String,
        code: String,
        speed: Float,
        sidOverride: Int = -1,
        play: Boolean = true
    ): Boolean {
        // MMS packs have no Piper/espeak frontend at all; they are character
        // level and run on onnxruntime, so they never reach the code below.
        if (TtsVoices.engine(code) == "mms") return speakMms(context, body, code, play)
        if (TtsVoices.engine(code) == "melo") return speakMelo(context, body, code, speed, play)

        val dir = TtsVoices.packDir(context, code) ?: return false

        val parts = splitSentences(body)
        val useSid = if (sidOverride >= 0) sidOverride else TtsVoices.sid(code)

        // The bundled sherpa-onnx build folds every input down to its first
        // sentence, so split here and stitch the audio ourselves.
        val stitched: Pair<FloatArray, Int>? = synchronized(lock) {
            val key = dir.absolutePath
            if (engine == null || engineKey != key) {
                runCatching { engine?.release() }
                // A pack that fails to load must not escape as an exception:
                // it would abort this call and leave the caller with no audio
                // and no way to switch to a working language afterwards.
                engine = null
                engineKey = null
                val shared = TtsVoices.sharedDataDir(context)?.absolutePath ?: ""
                val created = runCatching {
                    if (TtsVoices.engine(code) == "kokoro") {
                        KokoroTts(
                            modelDir = dir.absolutePath,
                            lang = TtsVoices.kokoroLang(code),
                            dataDir = shared
                        )
                    } else {
                        VitsTts(
                            assets = null,
                            modelDir = dir.absolutePath,
                            numThreads = 2,
                            defaultSid = TtsVoices.sid(code),
                            dataDirOverride = shared
                        )
                    }
                }.onFailure { Log.e(TAG, "cannot load voice pack ${dir.name}: ${it.message}") }
                engine = created.getOrNull()
                if (engine == null) return false
                engineKey = key
            }
            val out = ArrayList<Float>(44100 * 4)
            var rate = 0
            for (p in parts) {
                val chunk = runCatching {
                    engine!!.synthesize(p, useSid, speed)
                }.getOrNull() ?: continue
                if (rate == 0) rate = chunk.sampleRate
                val cs = chunk.samples
                if (cs != null && cs.isNotEmpty()) {
                    for (v in cs) out.add(v)
                    if (rate > 0) repeat(rate / 12) { out.add(0f) }
                }
            }
            if (out.isEmpty() || rate == 0) null
            else FloatArray(out.size) { out[it] } to rate
        }
        if (stitched == null) {
            Log.w(TAG, "nothing synthesised for ${parts.size} sentence(s)")
            return false
        }

        val samples = stitched.first
        val sr = stitched.second
        if (samples.isEmpty()) return false

        // Diagnostic dump: lets us pull the exact audio the device synthesised.
        runCatching {
            val out = File(dir.parentFile ?: dir, "last_tts.wav")
            WavWriter.write(out, samples, sr)
            Log.i(TAG, "dumped ${out.absolutePath}")
        }

        // Round-trip check: run the freshly synthesised audio back through the
        // on-device recogniser. If it reads back the original text the synthesis
        // is fine and any complaint is about playback instead.
        // A voice sweep (play = false) still needs the read-back to tell which
        // speaker id is correct, but normal playback must not pay that cost.
        if (DEBUG_ASR_CHECK || !play) {
            // Whisper detects the language itself, so one recogniser can audit
            // every voice pack; Paraformer is the fallback for Chinese only.
            runCatching {
                // Pin the recogniser to the voice's own language: an auto-detected
                // 1-second clip of a low-resource language comes back as whatever
                // the detector guessed, which makes the read-back useless.
                val multi = com.zzh.translator.Models.asrMulti(context, code)
                val heard = if (multi != null) {
                    multi.transcribe(to16k(samples, sr), 16000)
                } else {
                    com.zzh.translator.Models.asrZh(context)
                        .transcribe(to16k(samples, sr), 16000)
                }
                Log.i(TAG, "ASR-BACK[$code]: $heard")
                lastAsrBack = heard
            }.onFailure { Log.w(TAG, "ASR check failed: ${it.message}") }
        }

        val pcm = ShortArray(samples.size)
        var peak = 0f
        for (i in samples.indices) {
            val a = kotlin.math.abs(samples[i])
            if (a > peak) peak = a
        }
        if (peak < 1e-4f) {
            Log.w(TAG, "synthesised audio is silent (peak=$peak)")
            return false
        }
        // A voice sweep only needs the recognition result, not playback.
        if (!play) return true
        // MeloTTS comes out around -16 dBFS; lift it so it is clearly audible
        // on a phone speaker without clipping.
        val gain = (0.95f / peak).coerceIn(1f, 12f)
        for (i in samples.indices) {
            val v = (samples[i] * gain).coerceIn(-1f, 1f)
            pcm[i] = (v * 32767f).toInt().toShort()
        }

        val minBuf = AudioTrack.getMinBufferSize(
            sr, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT
        )
        val bufBytes = if (minBuf > 0) minBuf * 2 else 64 * 1024

        stop()
        // stop() was only clearing the previous utterance here; the flag it
        // raised must not abort the clip that is about to start.
        stopFlag = false
        // Streaming mode: a static buffer of several hundred kB is rejected on
        // some devices, which made playback fail silently.
        val at = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(sr)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .build()
            )
            .setBufferSizeInBytes(bufBytes)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()

        if (at.state != AudioTrack.STATE_INITIALIZED) {
            Log.e(TAG, "AudioTrack not initialised (sr=$sr buf=$bufBytes)")
            runCatching { at.release() }
            return false
        }

        synchronized(lock) { track = at }
        at.setVolume(1.0f)
        at.play()

        var written = 0
        while (written < pcm.size) {
            if (stopFlag) break
            val n = runCatching { at.write(pcm, written, pcm.size - written) }.getOrDefault(-1)
            if (n <= 0) break
            written += n
        }
        Log.i(TAG, "played $written/${pcm.size} samples at $sr Hz (peak in ${"%.2f".format(peak)}, gain ${"%.1f".format(gain)})")

        // Sleep the length of the clip so callers stay blocked until it is
        // audible, but in slices so an abort does not have to wait it out.
        val ms = written.toLong() * 1000L / sr.toLong() + 400L
        var waited = 0L
        while (waited < ms && !stopFlag) {
            val step = (ms - waited).coerceAtMost(50L)
            runCatching { Thread.sleep(step) }
            waited += step
        }

        synchronized(lock) {
            runCatching { at.stop() }
            runCatching { at.release() }
            if (track === at) track = null
        }
        return true
    }

    /**
     * MMS path: character-level model on onnxruntime, one call per sentence.
     * Piper's gain/ASR staging below assumes a much quieter signal, so this
     * reuses only the AudioTrack playback.
     */
    private fun speakMms(context: Context, body: String, code: String, play: Boolean): Boolean {
        val sr = 16000
        val parts = splitSentences(body)
        val out = ArrayList<Float>(sr * 4)
        for (p in parts) {
            val chunk = runCatching { MmsTts.synthesize(context, code, p) }.getOrNull() ?: continue
            if (chunk.isEmpty()) continue
            for (v in chunk) out.add(v)
            repeat(sr / 12) { out.add(0f) }
        }
        if (out.isEmpty()) {
            Log.w(TAG, "mms produced no audio for $code")
            return false
        }
        val samples = FloatArray(out.size) { out[it] }
        runCatching {
            val dir = File(File(context.getExternalFilesDir(null), "tts"), "mms_$code")
            WavWriter.write(File(dir.parentFile ?: dir, "last_tts.wav"), samples, sr)
            Log.i(TAG, "mms dumped last_tts.wav ${samples.size} samples")
        }
        if (!play) return true
        return playPcm(samples, sr)
    }

    /**
     * MeloTTS path: 44.1 kHz VITS on onnxruntime. [JaG2p] turns kanji into
     * phonemes; here we only stitch sentences and hand PCM to shared playback.
     */
    private fun speakMelo(
        context: Context,
        body: String,
        code: String,
        speed: Float,
        play: Boolean
    ): Boolean {
        val sr = 44100
        val parts = splitSentences(body)
        val out = ArrayList<Float>(sr * 4)
        for (p in parts) {
            val chunk = runCatching { MeloTts.synthesize(context, p, speed) }.getOrNull() ?: continue
            if (chunk.isEmpty()) continue
            for (v in chunk) out.add(v)
            repeat(sr / 12) { out.add(0f) }
        }
        if (out.isEmpty()) {
            Log.w(TAG, "melo produced no audio for $code")
            return false
        }
        val samples = FloatArray(out.size) { out[it] }
        runCatching {
            val dir = File(File(context.getExternalFilesDir(null), "tts"), "melo_$code")
            WavWriter.write(File(dir.parentFile ?: dir, "last_tts.wav"), samples, sr)
            Log.i(TAG, "melo dumped last_tts.wav ${samples.size} samples")
        }
        if (!play) return true
        return playPcm(samples, sr)
    }

    /** Normalises and streams float PCM to AudioTrack, blocking until audible. */
    private fun playPcm(samples: FloatArray, sr: Int): Boolean {        var peak = 0f
        for (v in samples) {
            val a = kotlin.math.abs(v)
            if (a > peak) peak = a
        }
        if (peak < 1e-4f) {
            Log.w(TAG, "mms audio is silent (peak=$peak)")
            return false
        }
        val gain = (0.95f / peak).coerceIn(1f, 12f)
        val pcm = ShortArray(samples.size)
        for (i in samples.indices) {
            val v = (samples[i] * gain).coerceIn(-1f, 1f)
            pcm[i] = (v * 32767f).toInt().toShort()
        }
        val minBuf = AudioTrack.getMinBufferSize(
            sr, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT
        )
        val bufBytes = if (minBuf > 0) minBuf * 2 else 64 * 1024
        stop()
        stopFlag = false
        val at = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(sr)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .build()
            )
            .setBufferSizeInBytes(bufBytes)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()
        if (at.state != AudioTrack.STATE_INITIALIZED) {
            Log.e(TAG, "AudioTrack not initialised (mms sr=$sr)")
            runCatching { at.release() }
            return false
        }
        synchronized(lock) { track = at }
        at.setVolume(1.0f)
        at.play()
        var written = 0
        while (written < pcm.size) {
            if (stopFlag) break
            val n = runCatching { at.write(pcm, written, pcm.size - written) }.getOrDefault(-1)
            if (n <= 0) break
            written += n
        }
        Log.i(TAG, "mms played $written/${pcm.size} samples at $sr Hz (peak ${"%.2f".format(peak)})")
        val ms = written.toLong() * 1000L / sr.toLong() + 400L
        var waited = 0L
        while (waited < ms && !stopFlag) {
            val step = (ms - waited).coerceAtMost(50L)
            runCatching { Thread.sleep(step) }
            waited += step
        }
        synchronized(lock) {
            runCatching { at.stop() }
            runCatching { at.release() }
            if (track === at) track = null
        }
        return true
    }

    private const val TAG = "Speaker"

    /** Temporary switch: transcribe every synthesised clip to log the round trip. */
    // Debug only: every utterance is fed back through Whisper to verify the
    // synthesis. Loading that model costs seconds, so leaving this on makes
    // playback look like it is broken.
    private const val DEBUG_ASR_CHECK = false

    private fun to16k(x: FloatArray, sr: Int): FloatArray {
        if (sr == 16000 || x.isEmpty()) return x
        val n = (x.size.toLong() * 16000L / sr).toInt().coerceAtLeast(1)
        val out = FloatArray(n)
        for (i in 0 until n) {
            val pos = i.toDouble() * sr / 16000.0
            val i0 = pos.toInt().coerceIn(0, x.size - 1)
            val i1 = (i0 + 1).coerceAtMost(x.size - 1)
            val f = (pos - i0).toFloat()
            out[i] = x[i0] * (1 - f) + x[i1] * f
        }
        return out
    }

    /** Splits on sentence punctuation so each piece can go through the model. */
    private fun splitSentences(text: String): List<String> {
        val out = ArrayList<String>()
        val sb = StringBuilder()
        for (ch in text) {
            sb.append(ch)
            if (ch in "。！？!?；;\n") {
                val s = sb.toString().trim()
                if (s.isNotEmpty()) out.add(s)
                sb.setLength(0)
            }
            if (sb.length > 60) {
                val s = sb.toString().trim()
                if (s.isNotEmpty()) out.add(s)
                sb.setLength(0)
            }
        }
        val tail = sb.toString().trim()
        if (tail.isNotEmpty()) out.add(tail)
        return if (out.isEmpty()) listOf(text) else out
    }

    fun release() {
        synchronized(lock) {
            runCatching { engine?.release() }
            engine = null
            engineKey = null
        }
        stop()
    }
}
