"""Language identifiers used across the service.

Two vocabularies meet here:

* NLLB codes — ``eng_Latn``, ``uig_Arab`` — what the translation models speak.
* ISO-639 codes — ``en``, ``zh-TW`` — what Google's API and most clients send.

Both directions are resolved here so no other module has to know the tables.
The data itself is the public NLLB-200 language list; only the lookup logic and
its ordering rules live in this file.
"""

from typing import Dict, Optional

# --- name -> NLLB code ------------------------------------------------------
# Ordered as published; the order matters nowhere except in /languages output.
NAME_TO_CODE: Dict[str, str] = {
    "acehnese": "ace_Latn",
    "afrikaans": "afr_Latn",
    "akan": "aka_Latn",
    "albanian": "sqi_Latn",
    "amharic": "amh_Ethi",
    "arabic": "ara_Arab",
    "armenian": "hye_Armn",
    "assamese": "asm_Beng",
    "asturian": "ast_Latn",
    "awadhi": "awa_Deva",
    "azerbaijani": "azj_Latn",
    "bambara": "bam_Latn",
    "basque": "eus_Latn",
    "belarusian": "bel_Cyrl",
    "bengali": "ben_Beng",
    "bhojpuri": "bho_Deva",
    "bosnian": "bos_Latn",
    "bulgarian": "bul_Cyrl",
    "burmese": "mya_Mymr",
    "catalan": "cat_Latn",
    "cebuano": "ceb_Latn",
    "central_kurdish": "ckb_Arab",
    "chinese_simplified": "zho_Hans",
    "chinese_traditional": "zho_Hant",
    "croatian": "hrv_Latn",
    "czech": "ces_Latn",
    "danish": "dan_Latn",
    "dutch": "nld_Latn",
    "dyula": "dyu_Latn",
    "english": "eng_Latn",
    "esperanto": "epo_Latn",
    "estonian": "est_Latn",
    "ewe": "ewe_Latn",
    "filipino": "fil_Latn",
    "finnish": "fin_Latn",
    "french": "fra_Latn",
    "fulah": "ful_Latn",
    "galician": "glg_Latn",
    "georgian": "kat_Geor",
    "german": "deu_Latn",
    "greek": "ell_Grek",
    "guarani": "grn_Latn",
    "gujarati": "guj_Gujr",
    "haitian_creole": "hat_Latn",
    "hausa": "hau_Latn",
    "hebrew": "heb_Hebr",
    "hindi": "hin_Deva",
    "hungarian": "hun_Latn",
    "icelandic": "isl_Latn",
    "igbo": "ibo_Latn",
    "indonesian": "ind_Latn",
    "irish": "gle_Latn",
    "italian": "ita_Latn",
    "japanese": "jpn_Jpan",
    "javanese": "jav_Latn",
    "kannada": "kan_Knda",
    "kazakh": "kaz_Cyrl",
    "khmer": "khm_Khmr",
    "korean": "kor_Hang",
    "lao": "lao_Laoo",
    "latvian": "lav_Latn",
    "lithuanian": "lit_Latn",
    "luxembourgish": "ltz_Latn",
    "macedonian": "mkd_Cyrl",
    "maithili": "mai_Deva",
    "malagasy": "mlg_Latn",
    "malay": "msa_Latn",
    "malayalam": "mal_Mlym",
    "maltese": "mlt_Latn",
    "manipuri": "mni_Beng",
    "marathi": "mar_Deva",
    "mongolian": "mon_Cyrl",
    "nepali": "npi_Deva",
    "northern_sotho": "nso_Latn",
    "norwegian": "nob_Latn",
    "nyanja": "nya_Latn",
    "oriya": "ory_Orya",
    "oromo": "orm_Latn",
    "pashto": "pbt_Arab",
    "persian": "pes_Arab",
    "polish": "pol_Latn",
    "portuguese": "por_Latn",
    "punjabi": "pan_Guru",
    "romanian": "ron_Latn",
    "russian": "rus_Cyrl",
    "scottish_gaelic": "gla_Latn",
    "serbian": "srp_Cyrl",
    "shona": "sna_Latn",
    "sindhi": "snd_Arab",
    "sinhala": "sin_Sinh",
    "slovak": "slk_Latn",
    "slovenian": "slv_Latn",
    "somali": "som_Latn",
    "spanish": "spa_Latn",
    "swahili": "swh_Latn",
    "swedish": "swe_Latn",
    "tamil": "tam_Taml",
    "telugu": "tel_Telu",
    "thai": "tha_Thai",
    "turkish": "tur_Latn",
    "ukrainian": "ukr_Cyrl",
    "urdu": "urd_Arab",
    "uyghur": "uig_Arab",
    "uzbek": "uzn_Latn",
    "vietnamese": "vie_Latn",
    "welsh": "cym_Latn",
    "wolof": "wol_Latn",
    "yoruba": "yor_Latn",
    "zulu": "zul_Latn",
}

# --- ISO-639 -> NLLB --------------------------------------------------------
ISO_TO_CODE: Dict[str, str] = {
    "af": "afr_Latn", "sq": "sqi_Latn", "am": "amh_Ethi", "ar": "ara_Arab",
    "hy": "hye_Armn", "as": "asm_Beng", "az": "azj_Latn", "eu": "eus_Latn",
    "be": "bel_Cyrl", "bn": "ben_Beng", "bs": "bos_Latn", "bg": "bul_Cyrl",
    "my": "mya_Mymr", "ca": "cat_Latn", "ceb": "ceb_Latn",
    "zh": "zho_Hans", "zh-CN": "zho_Hans", "zh-TW": "zho_Hant",
    "hr": "hrv_Latn", "cs": "ces_Latn", "da": "dan_Latn", "nl": "nld_Latn",
    "en": "eng_Latn", "eo": "epo_Latn", "et": "est_Latn", "fil": "fil_Latn",
    "fi": "fin_Latn", "fr": "fra_Latn", "gl": "glg_Latn", "ka": "kat_Geor",
    "de": "deu_Latn", "el": "ell_Grek", "gu": "guj_Gujr", "ht": "hat_Latn",
    "ha": "hau_Latn", "he": "heb_Hebr", "iw": "heb_Hebr", "hi": "hin_Deva",
    "hu": "hun_Latn", "is": "isl_Latn", "ig": "ibo_Latn", "id": "ind_Latn",
    "ga": "gle_Latn", "it": "ita_Latn", "ja": "jpn_Jpan", "jv": "jav_Latn",
    "kn": "kan_Knda", "kk": "kaz_Cyrl", "km": "khm_Khmr", "ko": "kor_Hang",
    "lo": "lao_Laoo", "lv": "lav_Latn", "lt": "lit_Latn", "lb": "ltz_Latn",
    "mk": "mkd_Cyrl", "mg": "mlg_Latn", "ms": "msa_Latn", "ml": "mal_Mlym",
    "mt": "mlt_Latn", "mr": "mar_Deva", "mn": "mon_Cyrl", "ne": "npi_Deva",
    "no": "nob_Latn", "or": "ory_Orya", "ps": "pbt_Arab", "fa": "pes_Arab",
    "pl": "pol_Latn", "pt": "por_Latn", "pa": "pan_Guru", "ro": "ron_Latn",
    "ru": "rus_Cyrl", "gd": "gla_Latn", "sr": "srp_Cyrl", "sn": "sna_Latn",
    "sd": "snd_Arab", "si": "sin_Sinh", "sk": "slk_Latn", "sl": "slv_Latn",
    "so": "som_Latn", "es": "spa_Latn", "sw": "swh_Latn", "sv": "swe_Latn",
    "ta": "tam_Taml", "te": "tel_Telu", "th": "tha_Thai", "tr": "tur_Latn",
    "uk": "ukr_Cyrl", "ur": "urd_Arab", "ug": "uig_Arab", "uz": "uzn_Latn",
    "vi": "vie_Latn", "cy": "cym_Latn", "yi": "heb_Hebr", "yo": "yor_Latn",
    "zu": "zul_Latn",
}

# One NLLB code can back several ISO tags (``he``, ``iw`` and ``yi`` all mean
# Hebrew; ``zh`` and ``zh-CN`` both mean Simplified Chinese). Building the reverse
# map last-wins mirrors how clients have always seen it resolved, so keep that.
CODE_TO_ISO: Dict[str, str] = {code: tag for tag, code in ISO_TO_CODE.items()}
CODE_TO_ISO["zho_Hans"] = "zh"

# --- scripts ----------------------------------------------------------------
RTL_CODES = frozenset({
    "ara_Arab", "heb_Hebr", "urd_Arab", "pes_Arab",
    "snd_Arab", "pbt_Arab", "ckb_Arab", "uig_Arab",
})

# Default language for a dominant script, used when nothing sharper applies.
SCRIPT_TO_CODE: Dict[str, str] = {
    "Latin": "eng_Latn",
    "Devanagari": "hin_Deva",
    "Bengali": "ben_Beng",
    "Arabic": "ara_Arab",
    "Cyrillic": "rus_Cyrl",
    "Han": "zho_Hans",
    "Kana": "jpn_Jpan",
    "Hangul": "kor_Hang",
    "Thai": "tha_Thai",
    "Greek": "ell_Grek",
    "Hebrew": "heb_Hebr",
    "Tamil": "tam_Taml",
    "Telugu": "tel_Telu",
    "Kannada": "kan_Knda",
    "Malayalam": "mal_Mlym",
    "Gujarati": "guj_Gujr",
    "Gurmukhi": "pan_Guru",
    "Georgian": "kat_Geor",
    "Armenian": "hye_Armn",
    "Sinhala": "sin_Sinh",
    "Khmer": "khm_Khmr",
    "Lao": "lao_Laoo",
    "Myanmar": "mya_Mymr",
    "Ethiopic": "amh_Ethi",
    "Oriya": "ory_Orya",
}

# Diacritics that separate Latin-script languages that share an alphabet.
# (code, characters, share-of-latin-chars threshold)
LATIN_HINTS = (
    ("spa_Latn", "áéíóúüñ¿¡", 0.02),
    ("fra_Latn", "àâçéèêëîïôùûü", 0.02),
    ("deu_Latn", "äöüß", 0.02),
    ("ita_Latn", "àèéìíîòóùú", 0.02),
    ("por_Latn", "áàâãçéêíóôõú", 0.02),
    ("tur_Latn", "ğıöüşç", 0.02),
    ("nld_Latn", "àáèéêëïíìîóôöòúü", 0.02),
    ("ron_Latn", "ăâîșț", 0.02),
    ("pol_Latn", "ąćęłńóśźż", 0.02),
    ("ces_Latn", "áčďéěíňóřšťúůýž", 0.02),
    ("vie_Latn", "ăâáàạảãđéèẻẽẹêếềểễệôốồổỗộơớờởỡợưứừửữự", 0.02),
)

# Letters that belong to the Uyghur Arabic alphabet but not to Arabic proper.
# Escapes on purpose: these code points survive editing badly.
UYGHUR_MARKERS = frozenset("\u06c7\u06c8\u06c6\u06d0\u06d5\u06cb\u06ad")

DEFAULT_CODE = "eng_Latn"


def to_code(value: Optional[str]) -> str:
    """Resolve a language *name*, ISO tag or NLLB code to an NLLB code.

    Order: exact lowercase name, ISO tag, then a case-insensitive sweep over the
    NLLB codes (they are mixed case, so a plain dict hit would miss ``UIG_ARAB``).
    Anything unrecognised becomes English, matching the historical behaviour the
    clients already rely on.
    """
    raw = (value or "").strip()
    if not raw:
        return DEFAULT_CODE
    lowered = raw.lower()
    if lowered in NAME_TO_CODE:
        return NAME_TO_CODE[lowered]
    if lowered in ISO_TO_CODE:
        return ISO_TO_CODE[lowered]
    for code in NAME_TO_CODE.values():
        if code.lower() == lowered:
            return code
    return DEFAULT_CODE


def iso_to_code(tag: Optional[str]) -> str:
    """ISO-639 tag -> NLLB code. Unknown tags become English."""
    return ISO_TO_CODE.get((tag or "").strip(), DEFAULT_CODE)


def code_to_iso(code: Optional[str]) -> str:
    """NLLB code -> ISO-639 tag for the Google-shaped responses."""
    return CODE_TO_ISO.get((code or "").strip(), "en")
