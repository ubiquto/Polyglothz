package com.zzh.translator.translate

/**
 * Writing-system detection, kept free of any engine so callers can ask
 * "is this line written in the language of that voice?" without pulling the
 * 1.1 GB translation model into memory just to answer a yes/no question.
 */
object ScriptFit {

    /** Dominant writing system of [text]: kana, hangul, han, arab, cyrl, latn. */
    fun of(text: String): String? {
        var cjk = 0
        var kana = 0
        var hangul = 0
        var arab = 0
        var cyrl = 0
        var latin = 0
        for (ch in text) {
            val c = ch.code
            when {
                c in 0x3040..0x30FF -> kana++
                c in 0xAC00..0xD7AF || c in 0x1100..0x11FF -> hangul++
                c in 0x4E00..0x9FFF || c in 0x3400..0x4DBF -> cjk++
                c in 0x0600..0x06FF || c in 0x0750..0x077F || c in 0xFB50..0xFEFF -> arab++
                c in 0x0400..0x04FF -> cyrl++
                c in 'a'.code..'z'.code || c in 'A'.code..'Z'.code -> latin++
                else -> {}
            }
        }
        val total = cjk + kana + hangul + arab + cyrl + latin
        if (total == 0) return null
        // Chinese never contains kana, but kanji-heavy Japanese does. A single
        // kana is conclusive, so it is tested before the dominant-script vote —
        // otherwise a sentence like "今日はいい天気" lands on "han" whenever the
        // kanji outnumber the kana.
        if (kana > 0) return "kana"
        val best = listOf(
            "hangul" to hangul,
            "han" to cjk,
            "arab" to arab,
            "cyrl" to cyrl,
            "latn" to latin
        ).maxByOrNull { it.second } ?: return null
        if (best.second.toDouble() / total < 0.2) return null
        return best.first
    }

    /** Writing system a target language is normally written in. */
    fun targetOf(code: String): String? = when (code) {
        "zh", "zh_tw", "yue" -> "han"
        "ja" -> "kana"
        "ko" -> "hangul"
        "ar", "fa", "ur", "ug" -> "arab"
        "ru", "uk", "kk", "ky", "mn", "sr", "bg", "be", "mk", "tg" -> "cyrl"
        "en", "fr", "de", "es", "pt", "it", "nl", "pl", "cs", "sk", "sv", "da",
        "no", "fi", "ro", "hu", "hr", "sl", "lt", "lv", "et", "tr", "az", "uz",
        "id", "ms", "fil", "vi", "sw", "so", "af", "sq", "eo", "jv", "su", "ceb",
        "ga", "cy", "lb", "tk" -> "latn"
        else -> null
    }

    /** True when [text] is already written in [code]'s script. Unknown either
     *  way answers true, so nothing gets translated on a guess. */
    fun matches(text: String, code: String): Boolean {
        val tgt = targetOf(code) ?: return true
        val src = of(text.trim()) ?: return true
        return src == tgt
    }
}
