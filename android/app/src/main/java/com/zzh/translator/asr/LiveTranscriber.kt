package com.zzh.translator.asr

import android.content.Context
import com.k2fsa.sherpa.onnx.SileroVadModelConfig
import com.k2fsa.sherpa.onnx.TenVadModelConfig
import com.k2fsa.sherpa.onnx.Vad
import com.k2fsa.sherpa.onnx.VadModelConfig

/**
 * Streaming segmenter: feeds 512-sample windows into Silero VAD and hands every
 * finished utterance (FloatArray @ 16 kHz) to the caller.
 *
 * The VAD already pads the start of a speech segment internally, so no extra
 * pre-roll is prepended here: doing that duplicated the syllables at the
 * segment boundary (verified on a real device).
 */
class LiveTranscriber(
    context: Context,
    private val onSpeechStart: () -> Unit,
    private val onUtterance: (FloatArray) -> Unit
) {
    private val vad: Vad = Vad(
        context.assets,
        VadModelConfig(
            sileroVadModelConfig = SileroVadModelConfig(
                model = "vad/silero_vad.onnx",
                // 0.45 was tuned for AGC-processed audio. Capture now runs on
                // UNPROCESSED, where a quiet syllable easily dips under it and
                // the VAD then cuts the sentence in half. Uyghur fragments are
                // glued back together downstream, so erring towards "speech"
                // costs nothing but a little text.
                threshold = 0.32f,
                // A 0.3 s minimum used to hand the recogniser fragments like
                // "약시믄": too little audio for the multilingual model to even
                // pick the right script. The silence gap is long enough that a
                // short pause inside one sentence no longer splits it, which is
                // what kept breaking "ياخشىمۇسىز" into pieces.
                minSilenceDuration = 0.75f,
                minSpeechDuration = 0.30f,
                windowSize = 512,
                maxSpeechDuration = 20.0f
            ),
            tenVadModelConfig = TenVadModelConfig(),
            sampleRate = SAMPLE_RATE,
            numThreads = 1,
            provider = "cpu",
            debug = false
        )
    )

    private val window = FloatArray(WINDOW)
    private var filled = 0
    private var lastSpeech = false

    fun accept(samples: FloatArray) {
        var i = 0
        while (i < samples.size) {
            val n = minOf(WINDOW - filled, samples.size - i)
            System.arraycopy(samples, i, window, filled, n)
            filled += n
            i += n
            if (filled == WINDOW) {
                vad.acceptWaveform(window)
                filled = 0
                val speech = vad.isSpeechDetected()
                if (speech && !lastSpeech) {
                    try {
                        onSpeechStart()
                    } catch (e: Exception) {
                        // ignore UI side failures
                    }
                }
                lastSpeech = speech
                drain()
            }
        }
    }

    private fun drain() {
        while (!vad.empty()) {
            val seg = vad.front()
            vad.pop()
            val body = seg.samples
            if (body.isEmpty()) continue
            try {
                onUtterance(body)
            } catch (e: Exception) {
                // ignore downstream failures, keep segmenting
            }
        }
    }

    fun flush() {
        vad.flush()
        drain()
    }

    fun reset() {
        vad.clear()
        filled = 0
        lastSpeech = false
    }

    fun release() {
        vad.release()
    }

    private companion object {
        const val SAMPLE_RATE = 16000
        const val WINDOW = 512
    }
}
