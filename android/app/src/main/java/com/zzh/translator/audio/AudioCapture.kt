package com.zzh.translator.audio

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.util.Log
import kotlin.concurrent.thread

/**
 * Microphone capture: 16 kHz mono PCM16, delivered as float blocks on a worker thread.
 *
 * The audio source matters far more than it looks. VOICE_RECOGNITION (the usual
 * choice for ASR) hands the stream to the platform's voice pipeline, which turns
 * on noise suppression and AGC tuned for Mandarin/English. On Honor/Huawei that
 * suppression eats fricatives: a real Uyghur "ياخشىمۇسىز" came back as the
 * Japanese "薬クシムせす" because the /χ/ and /z/ had been filtered away — while
 * the same model transcribed a clean TTS copy of the sentence perfectly.
 * UNPROCESSED bypasses the DSP entirely; MIC is the next best fallback.
 */
class AudioCapture(
    private val sampleRate: Int = 16000,
    private val blockMillis: Int = 100,
    private val onBlock: (FloatArray) -> Unit
) {
    private var record: AudioRecord? = null
    private var worker: Thread? = null

    @Volatile
    private var running = false

    val isRunning: Boolean get() = running

    /** Which audio source actually opened, for the diagnostics page. */
    @Volatile
    var openedSource: String = "-"
        private set

    /**
     * Called once when the microphone stops delivering usable data: either the
     * read failed (another app grabbed it) or the HAL returned nothing but
     * digital zero for several seconds. Both leave the UI showing "正在听…"
     * while nothing at all is being heard, which is indistinguishable from the
     * user being ignored.
     */
    @Volatile
    var onSilent: (() -> Unit)? = null

    private val sources = intArrayOf(
        MediaRecorder.AudioSource.UNPROCESSED,
        MediaRecorder.AudioSource.MIC,
        MediaRecorder.AudioSource.VOICE_RECOGNITION
    )

    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        if (running) return true

        val minBuf = AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        )
        if (minBuf <= 0) return false

        val blockSamples = sampleRate / 1000 * blockMillis
        val bufBytes = maxOf(minBuf * 2, blockSamples * 2 * 4)

        var rec: AudioRecord? = null
        for (src in sources) {
            val r = try {
                AudioRecord(
                    src,
                    sampleRate,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    bufBytes
                )
            } catch (e: Exception) {
                null
            }
            if (r != null && r.state == AudioRecord.STATE_INITIALIZED) {
                rec = r
                openedSource = when (src) {
                    MediaRecorder.AudioSource.UNPROCESSED -> "原始（无降噪）"
                    MediaRecorder.AudioSource.MIC -> "麦克风（系统默认）"
                    else -> "语音识别（带降噪）"
                }
                Log.i("AsrMulti", "opening microphone source=$src -> $openedSource")
                lastSource = openedSource
                break
            }
            r?.release()
        }
        if (rec == null) return false

        record = rec
        running = true
        rec.startRecording()

        worker = thread(name = "mic-capture") {
            val shorts = ShortArray(blockSamples)
            var deadBlocks = 0
            while (running) {
                val n = rec.read(shorts, 0, shorts.size)
                if (n > 0) {
                    var peak = 0
                    val f = FloatArray(n)
                    for (i in 0 until n) {
                        val s = shorts[i].toInt()
                        if (s > peak) peak = s
                        if (-s > peak) peak = -s
                        f[i] = shorts[i] / 32768.0f
                    }
                    if (peak <= 1) {
                        deadBlocks++
                        if (deadBlocks == DEAD_LIMIT) {
                            Log.w("AsrMulti", "microphone delivering pure silence for "
                                    + (deadBlocks * blockMillis) + " ms")
                            onSilent?.invoke()
                        }
                    } else if (deadBlocks > 0) {
                        deadBlocks = 0
                    }
                    try {
                        onBlock(f)
                    } catch (e: Exception) {
                        // keep the capture loop alive even if a downstream stage throws
                    }
                } else if (n < 0) {
                    Log.w("AsrMulti", "microphone read failed: $n")
                    running = false
                    onSilent?.invoke()
                    break
                }
            }
        }
        return true
    }

    fun stop() {
        running = false
        val w = worker
        worker = null
        if (w != null) {
            try {
                w.join(600)
            } catch (e: InterruptedException) {
                Thread.currentThread().interrupt()
            }
        }
        val rec = record
        record = null
        if (rec != null) {
            try {
                rec.stop()
            } catch (e: IllegalStateException) {
                // already stopped
            }
            rec.release()
        }
    }

    companion object {
        /** Audio source used by the most recent capture, for the diagnostics page. */
        @Volatile
        var lastSource: String = "尚未录音"
            private set

        /** 100 ms blocks of pure zero before the stream is declared dead. */
        private const val DEAD_LIMIT = 30
    }
}
