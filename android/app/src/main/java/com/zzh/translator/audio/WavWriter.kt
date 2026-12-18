package com.zzh.translator.audio

import java.io.File
import java.io.FileOutputStream

/**
 * Minimal 16-bit mono PCM WAV writer, used to keep the last recognized utterance
 * on disk so that segmentation problems can be inspected afterwards.
 */
object WavWriter {

    fun write(file: File, samples: FloatArray, sampleRate: Int) {
        val dataLen = samples.size * 2
        val out = FileOutputStream(file)
        try {
            val header = ByteArray(44)
            putAscii(header, 0, "RIFF")
            putInt(header, 4, 36 + dataLen)
            putAscii(header, 8, "WAVE")
            putAscii(header, 12, "fmt ")
            putInt(header, 16, 16)
            putShort(header, 20, 1)
            putShort(header, 22, 1)
            putInt(header, 24, sampleRate)
            putInt(header, 28, sampleRate * 2)
            putShort(header, 32, 2)
            putShort(header, 34, 16)
            putAscii(header, 36, "data")
            putInt(header, 40, dataLen)
            out.write(header)

            val chunk = ByteArray(4096)
            var i = 0
            while (i < samples.size) {
                var n = 0
                while (i < samples.size && n + 2 <= chunk.size) {
                    var v = (samples[i] * 32767.0f).toInt()
                    if (v > 32767) v = 32767
                    if (v < -32768) v = -32768
                    chunk[n] = (v and 0xFF).toByte()
                    chunk[n + 1] = ((v shr 8) and 0xFF).toByte()
                    n += 2
                    i++
                }
                out.write(chunk, 0, n)
            }
        } finally {
            out.close()
        }
    }

    private fun putAscii(b: ByteArray, off: Int, s: String) {
        for (i in s.indices) b[off + i] = s[i].code.toByte()
    }

    private fun putInt(b: ByteArray, off: Int, v: Int) {
        b[off] = (v and 0xFF).toByte()
        b[off + 1] = ((v shr 8) and 0xFF).toByte()
        b[off + 2] = ((v shr 16) and 0xFF).toByte()
        b[off + 3] = ((v shr 24) and 0xFF).toByte()
    }

    private fun putShort(b: ByteArray, off: Int, v: Int) {
        b[off] = (v and 0xFF).toByte()
        b[off + 1] = ((v shr 8) and 0xFF).toByte()
    }
}
