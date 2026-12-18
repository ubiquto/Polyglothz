package com.zzh.translator.tts

import android.util.Log
import com.atilika.kuromoji.ipadic.Tokenizer
import java.text.Normalizer

/**
 * Japanese G2P for the MeloTTS model.
 *
 * MeloTTS itself runs pykakasi (kanji -> katakana) and then a pure table
 * conversion (katakana -> phonemes). kuromoji + ipadic replaces pykakasi here
 * and additionally exposes part of speech, which lets the particles は/へ/を be
 * read as wa/e/o instead of their dictionary readings.
 */
object JaG2p {

    private const val TAG = "JaG2p"

    private val PUNCT = ",.!?'…-"

    @Volatile private var tokenizer: Tokenizer? = null

    private fun tk(): Tokenizer? {
        tokenizer?.let { return it }
        synchronized(this) {
            tokenizer?.let { return it }
            val t = runCatching { Tokenizer() }
                .onFailure { Log.e(TAG, "kuromoji init failed: ${it.message}") }
                .getOrNull()
            tokenizer = t
            return t
        }
    }

    /** True when the text holds kana or kanji, i.e. a Japanese pass makes sense. */
    fun looksJapanese(text: String): Boolean =
        text.any { it in '\u3040'..'\u30FF' || it in '\u4E00'..'\u9FFF' }

    /** Phoneme sequence the model expects, without the leading/trailing pad. */
    fun phones(text: String): List<String> {
        val t = tk() ?: return emptyList()
        val norm = norm(text)
        if (norm.isEmpty()) return emptyList()
        val sb = StringBuilder(norm.length * 2)
        for (tok in t.tokenize(norm)) {
            val surface = tok.surface ?: ""
            val pos = tok.partOfSpeechLevel1
            val reading = tok.reading
            when {
                // Particles are read by sound, not by their dictionary reading.
                pos == "助詞" && surface == "は" -> sb.append("ワ")
                pos == "助詞" && surface == "へ" -> sb.append("エ")
                pos == "助詞" && surface == "を" -> sb.append("ヲ")
                !reading.isNullOrEmpty() && reading != "*" -> sb.append(reading)
                surface.all { it in '\u30A0'..'\u30FF' } -> sb.append(surface)
                surface.all { it in '\u3041'..'\u3096' } -> sb.append(kata(surface))
                surface.all { it in PUNCT } -> sb.append(surface)
                else -> Unit
            }
        }
        return kata2phoneme(sb.toString())
    }

    /** Hiragana to katakana; U+30F4 etc. keep their offsets. */
    private fun kata(s: String): String {
        val out = StringBuilder(s.length)
        for (ch in s) out.append(if (ch in '\u3041'..'\u3096') ch + 0x60 else ch)
        return out.toString()
    }

    /**
     * Katakana to phonemes, two-character rules first. Unknown characters are
     * kept only when the model's symbol table knows them (punctuation).
     */
    fun kata2phoneme(text: String): List<String> {
        val res = ArrayList<String>(text.length * 2)
        var i = 0
        while (i < text.length) {
            if (i + 1 < text.length) {
                val two = JaTables.RULE2[text.substring(i, i + 2)]
                if (two != null) {
                    res.addAll(two)
                    i += 2
                    continue
                }
            }
            val one = JaTables.RULE1[text[i].toString()]
            if (one != null) {
                res.addAll(one)
                i += 1
                continue
            }
            val ch = text[i].toString()
            if (JaTables.SYMBOL_ID.containsKey(ch)) res.add(ch)
            i += 1
        }
        return res
    }

    private val NUM_RX = Regex("[0-9]+")

    private fun norm(text: String): String {
        var s = Normalizer.normalize(text, Normalizer.Form.NFKC)
        s = NUM_RX.replace(s) { m -> numToJa(m.value) }
        s = s.replace("：", ",").replace("；", ",").replace("，", ",")
            .replace("。", ".").replace("！", "!").replace("？", "?")
            .replace("、", ",").replace("・", ",").replace("\n", ".")
        val out = StringBuilder(s.length)
        for (ch in s) {
            val keep = ch in '\u3040'..'\u30FF' || ch in '\u4E00'..'\u9FFF' ||
                ch in '\u3400'..'\u4DBF' || ch in PUNCT || ch == ' '
            if (keep) out.append(ch)
        }
        return out.toString()
    }

    private val D = arrayOf("ゼロ", "イチ", "ニ", "サン", "ヨン", "ゴ", "ロク", "ナナ", "ハチ", "キュウ")
    private val UNITS = arrayOf("", "マン", "オク", "チョウ")

    /**
     * Digits to Japanese readings. Rendaku (三百 -> サンビャク) is not modelled:
     * a plain reading is still intelligible and this keeps the table small.
     */
    fun numToJa(digits: String): String {
        val n = digits.toLongOrNull() ?: return digits
        if (n == 0L) return D[0]
        val sb = StringBuilder()
        var v = n
        var u = 0
        while (v > 0 && u < UNITS.size) {
            val part = (v % 10000).toInt()
            if (part > 0) sb.insert(0, part4(part) + UNITS[u])
            v /= 10000
            u++
        }
        return sb.toString()
    }

    private fun part4(n: Int): String {
        val sb = StringBuilder(8)
        val sen = n / 1000
        val hyaku = (n % 1000) / 100
        val ju = (n % 100) / 10
        val ichi = n % 10
        if (sen > 0) sb.append(if (sen == 1) "" else D[sen]).append("セン")
        if (hyaku > 0) sb.append(if (hyaku == 1) "" else D[hyaku]).append("ヒャク")
        if (ju > 0) sb.append(if (ju == 1) "" else D[ju]).append("ジュウ")
        if (ichi > 0) sb.append(D[ichi])
        return sb.toString()
    }
}
