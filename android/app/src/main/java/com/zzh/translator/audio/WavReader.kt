package com.zzh.translator.audio

import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Minimal PCM WAV reader: supports 16-bit and 32-bit float, mono or stereo.
 * Stereo is downmixed to mono. No resampling is performed.
 */
object WavReader {

    class Pcm(val samples: FloatArray, val sampleRate: Int)

    fun read(file: File): Pcm {
        val bytes = file.readBytes()
        require(bytes.size > 44) { "file too small" }
        val buf = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)

        var sampleRate = 16000
        var channels = 1
        var bits = 16
        var audioFormat = 1
        var dataOffset = -1
        var dataLen = 0

        var pos = 12
        while (pos + 8 <= bytes.size) {
            val id = String(bytes, pos, 4, Charsets.US_ASCII)
            val size = buf.getInt(pos + 4)
            if (id == "fmt " && pos + 8 + 16 <= bytes.size) {
                audioFormat = buf.getShort(pos + 8).toInt() and 0xFFFF
                channels = buf.getShort(pos + 10).toInt() and 0xFFFF
                sampleRate = buf.getInt(pos + 12)
                bits = buf.getShort(pos + 22).toInt() and 0xFFFF
            } else if (id == "data") {
                dataOffset = pos + 8
                dataLen = size
                break
            }
            if (size < 0) break
            pos += 8 + size + (size and 1)
        }
        require(dataOffset > 0 && dataLen > 0) { "no data chunk" }
        val end = minOf(dataOffset + dataLen, bytes.size)

        val samples: FloatArray = if (audioFormat == 3 && bits == 32) {
            val n = (end - dataOffset) / 4
            val raw = FloatArray(n)
            var i = 0
            var p = dataOffset
            while (i < n) {
                raw[i] = buf.getFloat(p)
                p += 4
                i++
            }
            raw
        } else {
            require(bits == 16) { "unsupported bits: $bits" }
            val n = (end - dataOffset) / 2
            val raw = FloatArray(n)
            var i = 0
            var p = dataOffset
            while (i < n) {
                raw[i] = buf.getShort(p) / 32768.0f
                p += 2
                i++
            }
            raw
        }

        if (channels <= 1) return Pcm(samples, sampleRate)

        val frames = samples.size / channels
        val mono = FloatArray(frames)
        for (f in 0 until frames) {
            var sum = 0.0f
            for (c in 0 until channels) sum += samples[f * channels + c]
            mono[f] = sum / channels
        }
        return Pcm(mono, sampleRate)
    }
}
