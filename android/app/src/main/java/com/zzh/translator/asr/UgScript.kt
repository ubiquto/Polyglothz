package com.zzh.translator.asr

/**
 * Uyghur is written in two scripts and Omnilingual has a head for each —
 * uig_Arab (high resource) and uig_Cyril (medium). Told nothing about which one
 * to use, the CTC decoder picks per sentence, so a single sentence comes back as
 * "яхшиму сиз сизни көргинимдин خۇشالمەن": the same sounds, half Cyrillic, half
 * Arabic. That mismatch is why the output looks broken even when every phoneme
 * was heard correctly.
 *
 * The Soviet-era Uyghur alphabet was designed as a one-to-one mapping of the
 * Arabic one, so folding the Cyrillic letters back is lossless — no acoustic
 * decision is being overridden, only the spelling of it. Digits, punctuation
 * and anything already in Arabic script pass through untouched.
 *
 * The same model also reaches for Latin (ULY) on some utterances, sometimes
 * inside a Cyrillic sentence ("ман sesne"). Latin letters are therefore folded
 * too, but only once the string has proven to be a transliteration by containing
 * a Cyrillic letter — a genuinely Latin sentence is left alone.
 */
internal object UgScript {

    private val CYRILLIC: Map<Char, String> = buildMap {
        put('а', "ا"); put('ә', "ە"); put('б', "ب"); put('в', "ۋ")
        put('г', "گ"); put('ғ', "غ"); put('д', "د"); put('е', "ە")
        put('ё', "يو"); put('ж', "ژ"); put('з', "ز"); put('и', "ى")
        put('й', "ي"); put('к', "ك"); put('қ', "ق"); put('л', "ل")
        put('м', "م"); put('н', "ن"); put('ң', "ڭ"); put('о', "و")
        put('ө', "ۆ"); put('п', "پ"); put('р', "ر"); put('с', "س")
        put('т', "ت"); put('у', "ۇ"); put('ү', "ۈ"); put('ф', "ف")
        put('х', "خ"); put('һ', "ھ"); put('ц', "تس"); put('ч', "چ")
        put('ш', "ش"); put('щ', "ش"); put('ъ', ""); put('ы', "ى")
        put('ь', ""); put('э', "ە"); put('ю', "يۇ"); put('я', "يا")
        put('А', "ا"); put('Ә', "ە"); put('Б', "ب"); put('В', "ۋ")
        put('Г', "گ"); put('Ғ', "غ"); put('Д', "د"); put('Е', "ە")
        put('Ё', "يو"); put('Ж', "ژ"); put('З', "ز"); put('И', "ى")
        put('Й', "ي"); put('К', "ك"); put('Қ', "ق"); put('Л', "ل")
        put('М', "م"); put('Н', "ن"); put('Ң', "ڭ"); put('О', "و")
        put('Ө', "ۆ"); put('П', "پ"); put('Р', "ر"); put('С', "س")
        put('Т', "ت"); put('У', "ۇ"); put('Ү', "ۈ"); put('Ф', "ف")
        put('Х', "خ"); put('Һ', "ھ"); put('Ц', "تس"); put('Ч', "چ")
        put('Ш', "ش"); put('Щ', "ش"); put('Ъ', ""); put('Ы', "ى")
        put('Ь', ""); put('Э', "ە"); put('Ю', "يۇ"); put('Я', "يا")
        // Kazakh/other Cyrillic letters the model may also reach for
        put('і', "ى"); put('І', "ى"); put('ҳ', "ھ"); put('Ҳ', "ھ")
        put('җ', "ج"); put('Җ', "ج")
    }

    /** Uyghur Latin (ULY) -> Arabic, used only to repair mixed-script output. */
    private val LATIN: Map<Char, String> = buildMap {
        put('a', "ا"); put('e', "ە"); put('i', "ى"); put('o', "و")
        put('u', "ۇ"); put('é', "ې"); put('ö', "ۆ"); put('ü', "ۈ")
        put('b', "ب"); put('p', "پ"); put('t', "ت"); put('j', "ج")
        put('c', "چ"); put('x', "خ"); put('d', "د"); put('r', "ر")
        put('z', "ز"); put('s', "س"); put('f', "ف"); put('q', "ق")
        put('k', "ك"); put('g', "گ"); put('l', "ل"); put('m', "م")
        put('n', "ن"); put('h', "ھ"); put('w', "ۋ"); put('y', "ي")
        put('ñ', "ڭ"); put('ş', "ش"); put('ğ', "غ"); put('ç', "چ")
        put('A', "ا"); put('E', "ە"); put('I', "ى"); put('O', "و")
        put('U', "ۇ"); put('B', "ب"); put('P', "پ"); put('T', "ت")
        put('J', "ج"); put('C', "چ"); put('X', "خ"); put('D', "د")
        put('R', "ر"); put('Z', "ز"); put('S', "س"); put('F', "ف")
        put('Q', "ق"); put('K', "ك"); put('G', "گ"); put('L', "ل")
        put('M', "م"); put('N', "ن"); put('H', "ھ"); put('W', "ۋ")
        put('Y', "ي")
    }

    private fun isCyrillic(c: Char) = c in '\u0400'..'\u04FF'
    private fun isArabic(c: Char) = c in '\u0600'..'\u06FF'

    /**
     * Folds a Cyrillic (or mixed-script) transcription of Uyghur back into
     * Uyghur Arabic script.
     *
     * By default the Latin half is folded only once the string has proven to be
     * a transliteration by already containing Cyrillic or Arabic letters, so a
     * genuinely Latin sentence is returned unchanged and English is never
     * turned into Arabic gibberish. Callers that know the speaker is speaking
     * Uyghur (the live interpreter with that side pinned) pass [foldLatin] and
     * get the romanised (ULY) output folded too.
     */
    fun toArabic(s: String, foldLatin: Boolean = false): String {
        var transliterated = foldLatin
        if (!transliterated) {
            for (c in s) {
                if (isCyrillic(c) || isArabic(c)) {
                    transliterated = true
                    break
                }
            }
        }
        if (!transliterated) return s
        val sb = StringBuilder(s.length + 8)
        for (c in s) {
            val m = CYRILLIC[c] ?: LATIN[c]
            if (m == null) sb.append(c) else sb.append(m)
        }
        return sb.toString()
    }
}
