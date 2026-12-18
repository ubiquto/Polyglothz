package com.zzh.translator.tts

import android.content.Context
import android.util.Log
import java.io.File

/**
 * MeloTTS Japanese voice. The ONNX graph is a plain VITS: phoneme ids, tones,
 * speaker id and three noise scales in, 44.1 kHz waveform out. The text
 * frontend lives in [JaG2p], so the engine never needs a Melo frontend.
 */
object MeloTts {

    private const val TAG = "MeloTts"

    private val handles = HashMap<String, Long>()
    private val lock = Any()

    private val loaded: Boolean = runCatching {
        System.loadLibrary("melo_bridge")
        true
    }.getOrDefault(false)

    private external fun nativeCreate(modelPath: String): Long
    private external fun nativeSynthesize(
        handle: Long,
        ids: LongArray,
        noiseScale: Float,
        lengthScale: Float
    ): FloatArray?
    private external fun nativeRelease(handle: Long)

    private fun modelOf(context: Context): File =
        File(File(File(context.getExternalFilesDir(null), "tts"), "melo_ja"), "model.onnx")

    fun isAvailable(context: Context): Boolean =
        loaded && modelOf(context).let { it.isFile && it.length() > 10 * 1024 * 1024 }

    /**
     * Symbols to ids, framed with the pad symbol and interleaved with 0:
     * the model was trained with add_blank=1, so every phoneme gets a gap on
     * both sides.
     */
    fun toIds(phones: List<String>): LongArray {
        val framed = ArrayList<String>(phones.size + 2)
        framed.add("_")
        framed.addAll(phones)
        framed.add("_")
        val out = ArrayList<Long>(framed.size * 2 + 1)
        out.add(0L)
        for (p in framed) {
            val id = JaTables.SYMBOL_ID[p] ?: continue
            out.add(id.toLong())
            out.add(0L)
        }
        return out.toLongArray()
    }

    /** Returns 44100 Hz mono float PCM, or null when the pack or the text fails. */
    fun synthesize(context: Context, text: String, speed: Float = 1.0f): FloatArray? {
        if (!loaded) return null
        val model = modelOf(context)
        if (!model.isFile) return null
        val phones = JaG2p.phones(text)
        if (phones.isEmpty()) {
            Log.w(TAG, "no phonemes for: $text")
            return null
        }
        val ids = toIds(phones)
        if (ids.size < 8) {
            Log.w(TAG, "too few ids (${ids.size}) for: $text")
            return null
        }
        synchronized(lock) {
            val key = model.absolutePath
            val handle = handles[key] ?: nativeCreate(key).also { handles[key] = it }
            if (handle == 0L) return null
            // length_scale above 1 stretches the waveform, i.e. slows speech.
            val ls = 1.0f / speed.coerceIn(0.5f, 2.0f)
            return runCatching { nativeSynthesize(handle, ids, 0.667f, ls) }
                .onFailure { Log.e(TAG, "synthesis failed: ${it.message}") }
                .getOrNull()
                ?.takeIf { it.isNotEmpty() }
        }
    }

    fun release() {
        synchronized(lock) {
            handles.forEach { (_, h) -> runCatching { nativeRelease(h) } }
            handles.clear()
        }
    }
}
