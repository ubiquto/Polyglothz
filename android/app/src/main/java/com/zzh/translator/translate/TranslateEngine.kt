package com.zzh.translator.translate

import java.io.File

/**
 * Target language table. Names are written exactly the way the Hy-MT3 prompt
 * expects them: Chinese languages by their Chinese name, everything else by its
 * English full name.
 */
object Langs {

    val NAMES: LinkedHashMap<String, String> = linkedMapOf(
        "zh" to "\u4e2d\u6587",
        "zh_tw" to "\u7e41\u4f53\u4e2d\u6587",
        "yue" to "\u7ca4\u8bed",
        "ug" to "\u7ef4\u543e\u5c14\u8bed",
        "bo" to "\u85cf\u8bed",
        "mn" to "\u8499\u53e4\u8bed",
        "en" to "English",
        "ja" to "Japanese",
        "ko" to "Korean",
        "fr" to "French",
        "de" to "German",
        "es" to "Spanish",
        "pt" to "Portuguese",
        "it" to "Italian",
        "ru" to "Russian",
        "uk" to "Ukrainian",
        "ar" to "Arabic",
        "fa" to "Persian",
        "ur" to "Urdu",
        "he" to "Hebrew",
        "tr" to "Turkish",
        "vi" to "Vietnamese",
        "th" to "Thai",
        "id" to "Indonesian",
        "ms" to "Malay",
        "fil" to "Filipino",
        "hi" to "Hindi",
        "bn" to "Bengali",
        "ta" to "Tamil",
        "te" to "Telugu",
        "mr" to "Marathi",
        "gu" to "Gujarati",
        "km" to "Khmer",
        "my" to "Burmese",
        "pl" to "Polish",
        "cs" to "Czech",
        "nl" to "Dutch",
        "ro" to "Romanian",
        "hu" to "Hungarian",
        "sv" to "Swedish",
        "da" to "Danish",
        "no" to "Norwegian",
        "fi" to "Finnish",
        "bg" to "Bulgarian",
        "hr" to "Croatian",
        "sr" to "Serbian",
        "sk" to "Slovak",
        "sl" to "Slovenian",
        "lt" to "Lithuanian",
        "lv" to "Latvian",
        "et" to "Estonian",
        "ka" to "Georgian",
        "hy" to "Armenian",
        "be" to "Belarusian",
        "af" to "Afrikaans",
        "am" to "Amharic",
        "sw" to "Swahili",
        "so" to "Somali",
        "pa" to "Punjabi",
        "or" to "Odia",
        "as" to "Assamese",
        "ne" to "Nepali",
        "si" to "Sinhala",
        "sq" to "Albanian",
        "mk" to "Macedonian",
        "eo" to "Esperanto",
        "jv" to "Javanese",
        "su" to "Sundanese",
        "ceb" to "Cebuano",
        "ga" to "Irish",
        "cy" to "Welsh",
        "lb" to "Luxembourgish",
        "kk" to "Kazakh",
        "ky" to "Kyrgyz",
        "uz" to "Uzbek",
        "az" to "Azerbaijani",
        "tg" to "Tajik",
        "tk" to "Turkmen",
        "el" to "Greek",
        "lo" to "Lao"
    )

    fun name(code: String): String = NAMES[code] ?: NAMES.getValue("en")

    /**
     * Latin name for every entry, used inside the language pickers only. [NAMES]
     * is bound to the Hy-MT3 prompt and has to keep the exact wording the model
     * was trained on, so the pickers walk [LATIN] instead: one A-Z run, and the
     * Chinese languages are findable where their English name belongs.
     */
    private val LATIN: Map<String, String> = NAMES.keys.associateWith { code ->
        when (code) {
            "zh" -> "Chinese"
            "zh_tw" -> "Chinese (Traditional)"
            "yue" -> "Cantonese"
            "ug" -> "Uyghur"
            "bo" -> "Tibetan"
            "mn" -> "Mongolian"
            else -> NAMES.getValue(code)
        }
    }

    /**
     * Voice packs exist for a few tags the translation table has no entry for.
     * Without these the pickers used to fall back to NAMES["en"] and print a
     * second, identical "English" row.
     */
    private val EXTRA_LATIN = mapOf("ca" to "Catalan", "is" to "Icelandic")
    private val EXTRA_ZH = mapOf("ca" to "\u52a0\u6cf0\u7f57\u5c3c\u4e9a\u8bed", "is" to "\u51b0\u5c9b\u8bed")

    fun option(code: String): String = LATIN[code] ?: EXTRA_LATIN[code] ?: code

    /**
     * Label for the rest of the UI. Keeps the Chinese wording the interface is
     * written in, except Uyghur which is shown as "Uyghur" by request.
     */
    fun display(code: String): String = when (code) {
        "ug" -> "Uyghur"
        else -> ZH[code] ?: EXTRA_ZH[code] ?: name(code)
    }

    /**
     * Chinese note printed after the Latin name inside the pickers. [NAMES] is
     * the prompt table and gives only a handful of Chinese languages a Chinese
     * name, so an English-looking menu left Chinese users hunting for "粤语"
     * inside "Cantonese". Every tag the pickers can show has an entry here.
     */
    private val ZH: Map<String, String> = mapOf(
        "zh" to "中文",
        "zh_tw" to "繁体中文",
        "yue" to "粤语",
        "ug" to "维吾尔语",
        "bo" to "藏语",
        "mn" to "蒙古语",
        "en" to "英语",
        "ja" to "日语",
        "ko" to "韩语",
        "fr" to "法语",
        "de" to "德语",
        "es" to "西班牙语",
        "pt" to "葡萄牙语",
        "it" to "意大利语",
        "ru" to "俄语",
        "uk" to "乌克兰语",
        "ar" to "阿拉伯语",
        "fa" to "波斯语",
        "ur" to "乌尔都语",
        "he" to "希伯来语",
        "tr" to "土耳其语",
        "vi" to "越南语",
        "th" to "泰语",
        "id" to "印尼语",
        "ms" to "马来语",
        "fil" to "菲律宾语",
        "hi" to "印地语",
        "bn" to "孟加拉语",
        "ta" to "泰米尔语",
        "te" to "泰卢固语",
        "mr" to "马拉地语",
        "gu" to "古吉拉特语",
        "km" to "高棉语",
        "my" to "缅甸语",
        "pl" to "波兰语",
        "cs" to "捷克语",
        "nl" to "荷兰语",
        "ro" to "罗马尼亚语",
        "hu" to "匈牙利语",
        "sv" to "瑞典语",
        "da" to "丹麦语",
        "no" to "挪威语",
        "fi" to "芬兰语",
        "bg" to "保加利亚语",
        "hr" to "克罗地亚语",
        "sr" to "塞尔维亚语",
        "sk" to "斯洛伐克语",
        "sl" to "斯洛文尼亚语",
        "lt" to "立陶宛语",
        "lv" to "拉脱维亚语",
        "et" to "爱沙尼亚语",
        "ka" to "格鲁吉亚语",
        "hy" to "亚美尼亚语",
        "be" to "白俄罗斯语",
        "af" to "南非荷兰语",
        "am" to "阿姆哈拉语",
        "sw" to "斯瓦希里语",
        "so" to "索马里语",
        "pa" to "旁遮普语",
        "or" to "奥里亚语",
        "as" to "阿萨姆语",
        "ne" to "尼泊尔语",
        "si" to "僧伽罗语",
        "sq" to "阿尔巴尼亚语",
        "mk" to "马其顿语",
        "eo" to "世界语",
        "jv" to "爪哇语",
        "su" to "巽他语",
        "ceb" to "宿务语",
        "ga" to "爱尔兰语",
        "cy" to "威尔士语",
        "lb" to "卢森堡语",
        "kk" to "哈萨克语",
        "ky" to "吉尔吉斯语",
        "uz" to "乌兹别克语",
        "az" to "阿塞拜疆语",
        "tg" to "塔吉克语",
        "tk" to "土库曼语",
        "el" to "希腊语",
        "lo" to "老挝语",
        "ca" to "加泰罗尼亚语",
        "is" to "冰岛语"
    )

    /** Chinese note for [code], or null when the tag has no Chinese name. */
    fun zhName(code: String): String? = ZH[code]

    /**
     * The translation pickers. Deliberately built from [NAMES] alone: a tag the
     * prompt table does not know would be translated as English.
     */
    val UI_ORDER: List<Pair<String, String>> by lazy {
        NAMES.keys.map { it to option(it) }.sortedBy { it.second.lowercase() }
    }
}

/**
 * llama.cpp backend for Hy-MT3 translated through a GGUF file on device.
 */
class TranslateEngine(
    private val modelPath: String,
    private val threads: Int = 4
) {

    @Volatile
    private var handle: Long = 0L

    val isLoaded: Boolean get() = handle != 0L

    fun load(): Boolean {
        if (handle != 0L) return true
        val f = File(modelPath)
        if (!f.isFile || f.length() < 100L * 1024 * 1024) return false
        handle = LlamaNative.nativeLoad(modelPath, threads)
        return handle != 0L
    }

    /** True when [text] is not already written in [targetCode]'s script, i.e.
     *  reading it out with that language's voice needs a translation first.
     *  Unknown scripts return false so nothing is translated on a guess. */
    fun needsTranslation(text: String, targetCode: String): Boolean =
        !ScriptFit.matches(text, targetCode)

    fun translate(
        text: String,
        targetCode: String,
        maxTokens: Int = 0,
        srcHint: String = "auto",
        /** Fragments below this length are handed back untouched to avoid the
         *  live mic feeding VAD shrapnel into the model. A manual translate
         *  button has no such noise, so it passes 1. */
        minChars: Int = MIN_TRANSLATE_CHARS
    ): String {
        if (handle == 0L) return ""
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return ""

        val tgtScript = ScriptFit.targetOf(targetCode)

        // The caller pinned the source language. Trust it over script guessing.
        if (srcHint != "auto") {
            if (srcHint == targetCode) return trimmed
        } else {
            // Same-language input makes the model continue the text instead of
            // translating it, so short-circuit instead of burning seconds.
            val srcScript = ScriptFit.of(trimmed)
            if (srcScript != null && srcScript == tgtScript && targetCode != "zh_tw") {
                return trimmed
            }
        }

        // A fragment like "\u5916\u9762" has no context: the model answers with an
        // invented paragraph. Hand the fragment back untouched instead.
        if (solidLen(trimmed) < minChars) return trimmed

        val budget = if (maxTokens > 0) maxTokens else (trimmed.length * 3 + 48).coerceIn(64, 220)
        val body = buildPrompt(trimmed, targetCode, 900)
        if (body.isEmpty()) return ""
        val raw = LlamaNative.nativeTranslate(handle, body, budget)
        val out = cutTail(clean(raw), trimmed.length)
        return stripForeign(out, tgtScript)
    }

    private fun solidLen(s: String): Int =
        s.count { !it.isWhitespace() && it !in "\u3002\uff0c\u3001\uff1b\uff1a\uff01\uff1f,.!?;:\"'\u201c\u201d\u2018\u2019" }

    /** Drops lines that stayed in Chinese when a Latin-script target was asked for. */
    private fun stripForeign(out: String, tgt: String?): String {
        if (tgt != "latn" || out.isEmpty()) return out
        val lines = out.split('\n')
        val kept = lines.filter { line ->
            val letters = line.count { it.isLetter() }
            val cjk = line.count {
                it.code in 0x4E00..0x9FFF || it.code in 0x3040..0x30FF || it.code in 0xAC00..0xD7AF
            }
            letters == 0 || cjk.toDouble() / letters < 0.3
        }
        val joined = kept.joinToString("\n").trim()
        return if (joined.isEmpty()) out else joined
    }

    fun close() {
        val h = handle
        handle = 0L
        if (h != 0L) LlamaNative.nativeFree(h)
    }

    private fun buildPrompt(text: String, targetCode: String, maxInput: Int): String {
        val trimmed = text.trim()
        if (trimmed.isEmpty()) return ""
        val clipped = if (trimmed.length > maxInput) trimmed.substring(0, maxInput) else trimmed
        val target = Langs.name(targetCode)
        // The role markers (<|hy_User|> / <|hy_Assistant|>) are appended natively
        // as token ids; writing them here would make them plain text.
        return "Translate the following segment into " + target +
            ", without additional explanation. Stay close to the literal meaning " +
            "of the original wording; do not paraphrase, soften or reinterpret it.\n\n" + clipped
    }

    private fun clean(raw: String): String {
        var out = raw.trim()
        if (out.startsWith("```") && out.endsWith("```")) {
            out = out.trim('`').trim()
            val nl = out.indexOf('\n')
            if (nl > 0 && nl < 20) out = out.substring(nl + 1).trim()
        }
        for (prefix in arrayOf("Translation:", "Translated text:", "Output:", "\u8bd1\u6587:", "\u7ffb\u8bd1:")) {
            if (out.startsWith(prefix)) out = out.removePrefix(prefix).trim()
        }
        for (pair in arrayOf("\"" to "\"", "\u201c" to "\u201d", "\u300c" to "\u300d")) {
            if (out.length > 2 && out.startsWith(pair.first) && out.endsWith(pair.second)) {
                out = out.substring(1, out.length - 1).trim()
                break
            }
        }
        return out
    }

    /** Drops the runaway tail the model produces when it keeps talking. */
    private fun cutTail(out: String, srcLen: Int): String {
        if (out.isEmpty()) return out
        val parts = out.split(SENT_SPLIT).map { it.trim() }.filter { it.isNotEmpty() }
        if (parts.size > 1) {
            val kept = ArrayList<String>(parts.size)
            for (p in parts) {
                if (kept.isNotEmpty() && kept.last() == p) break
                kept.add(p)
            }
            if (kept.size < parts.size) {
                return kept.joinToString(if (srcLen > 0 && isCjk(parts[0])) "" else " ")
            }
        }
        val cap = (srcLen * 6 + 120).coerceAtLeast(160)
        if (out.length <= cap) return out
        val head = out.substring(0, cap)
        val lastStop = head.indexOfLast { it in ".!?\u3002\uff01\uff1f" }
        return if (lastStop > cap / 2) head.substring(0, lastStop + 1).trim() else head.trim()
    }

    private fun isCjk(s: String): Boolean {
        val c = s.firstOrNull() ?: return false
        return c.code in 0x4E00..0x9FFF || c.code in 0x3040..0x30FF || c.code in 0xAC00..0xD7AF
    }

    private fun detectScript(text: String): String? {
        var cjk = 0
        var kana = 0
        var hangul = 0
        var arab = 0
        var cyrl = 0
        var latin = 0
        var other = 0
        for (ch in text) {
            val c = ch.code
            when {
                c in 0x3040..0x30FF -> kana++
                c in 0xAC00..0xD7AF || c in 0x1100..0x11FF -> hangul++
                c in 0x4E00..0x9FFF || c in 0x3400..0x4DBF -> cjk++
                c in 0x0600..0x06FF || c in 0x0750..0x077F || c in 0xFB50..0xFEFF -> arab++
                c in 0x0400..0x04FF -> cyrl++
                c in 'a'.code..'z'.code || c in 'A'.code..'Z'.code -> latin++
                c in 0x0E00..0x0E7F -> other++
                else -> {}
            }
        }
        val total = cjk + kana + hangul + arab + cyrl + latin
        if (total == 0) return null
        // Chinese never contains kana, but kanji-heavy Japanese does. Dropping
        // straight to the dominant-script vote would classify a sentence like
        // "\u4eca\u65e5\u306f\u3044\u3044\u5929\u6c17" as Chinese whenever the kanji outnumber
        // the kana, and the same-script short-circuit would then hand Japanese
        // back untranslated. A single kana is conclusive, so test it first.
        if (kana > 0) return "kana"
        val best = listOf(
            "kana" to kana, "hangul" to hangul, "han" to cjk,
            "arab" to arab, "cyrl" to cyrl, "latn" to latin
        ).maxByOrNull { it.second } ?: return null
        if (best.second.toDouble() / total < 0.2) return null
        return best.first
    }

    private fun targetScript(code: String): String? = when (code) {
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

    private companion object {
        const val MIN_TRANSLATE_CHARS = 4
        val SENT_SPLIT = Regex("[^.!?\u3002\uff01\uff1f\u061f]*[.!?\u3002\uff01\uff1f\u061f]+\\s*|[^.!?\u3002\uff01\uff1f\u061f]+$")
    }
}
