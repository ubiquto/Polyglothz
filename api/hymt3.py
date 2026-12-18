"""Tencent Hunyuan-MT 3 (1.8B) backend.

Why a third engine: NLLB spreads 200 languages over one model and gets Uyghur
nouns wrong (kawap -> "cupcakes"). HY-MT1.5 got that word right but would not
stop generating. Hy-MT3 (released 2026-11) covers 102 languages including
Uyghur, ships a real chat template, and the model card claims 43% fewer
mistranslations and 74% fewer omissions/additions than HY-MT2.

It also supports terminology intervention, which is the practical fix for
domain words a general model keeps getting wrong: pass a glossary and the
prompt carries "X translates to Y" lines.

Enable with BACKEND=hymt3 in .env. NLLB stays the default.
"""
from __future__ import annotations

import re
from typing import Dict, Optional

try:
    from .lang_extra import load_extra_languages as _load_extra
except ImportError:  # top-level import (no package)
    from lang_extra import load_extra_languages as _load_extra

# NLLB code -> language name written into the prompt.
# The model card says: Chinese languages use their Chinese full name, everything
# else its English full name. The three pairs we actually measured (zh/en/ug)
# behave better with the Chinese name, so they are pinned that way.
LANG_NAMES = {
    "zho_Hans": "\u4e2d\u6587",
    "zho_Hant": "\u7e41\u4f53\u4e2d\u6587",
    "yue_Hant": "\u7ca4\u8bed",
    "uig_Arab": "\u7ef4\u543e\u5c14\u8bed",
    "bod_Tibt": "\u85cf\u8bed",
    "mon_Cyrl": "\u8499\u53e4\u8bed",
    "eng_Latn": "English",
    "jpn_Jpan": "Japanese",
    "kor_Hang": "Korean",
    "fra_Latn": "French",
    "deu_Latn": "German",
    "spa_Latn": "Spanish",
    "por_Latn": "Portuguese",
    "ita_Latn": "Italian",
    "rus_Cyrl": "Russian",
    "ukr_Cyrl": "Ukrainian",
    "ara_Arab": "Arabic",
    "pes_Arab": "Persian",
    "urd_Arab": "Urdu",
    "heb_Hebr": "Hebrew",
    "tur_Latn": "Turkish",
    "vie_Latn": "Vietnamese",
    "tha_Thai": "Thai",
    "ind_Latn": "Indonesian",
    "msa_Latn": "Malay",
    "fil_Latn": "Filipino",
    "hin_Deva": "Hindi",
    "ben_Beng": "Bengali",
    "tam_Taml": "Tamil",
    "tel_Telu": "Telugu",
    "mar_Deva": "Marathi",
    "guj_Gujr": "Gujarati",
    "khm_Khmr": "Khmer",
    "mya_Mymr": "Burmese",
    "pol_Latn": "Polish",
    "ces_Latn": "Czech",
    "nld_Latn": "Dutch",
    "ron_Latn": "Romanian",
    "hun_Latn": "Hungarian",
    "swe_Latn": "Swedish",
    "dan_Latn": "Danish",
    "nob_Latn": "Norwegian",
    "fin_Latn": "Finnish",
    "bul_Cyrl": "Bulgarian",
    "hrv_Latn": "Croatian",
    "srp_Cyrl": "Serbian",
    "slk_Latn": "Slovak",
    "slv_Latn": "Slovenian",
    "lit_Latn": "Lithuanian",
    "lav_Latn": "Latvian",
    "est_Latn": "Estonian",
    "kat_Geor": "Georgian",
    "hye_Armn": "Armenian",
    "bel_Cyrl": "Belarusian",
    "afr_Latn": "Afrikaans",
    "amh_Ethi": "Amharic",
    "swh_Latn": "Swahili",
    "som_Latn": "Somali",
    "pan_Guru": "Punjabi",
    "ory_Orya": "Odia",
    "asm_Beng": "Assamese",
    "npi_Deva": "Nepali",
    "sin_Sinh": "Sinhala",
    "als_Latn": "Albanian",
    "mkd_Cyrl": "Macedonian",
    "epo_Latn": "Esperanto",
    "jav_Latn": "Javanese",
    "sun_Latn": "Sundanese",
    "ceb_Latn": "Cebuano",
    "war_Latn": "Waray",
    "gle_Latn": "Irish",
    "cym_Latn": "Welsh",
    "gla_Latn": "Scottish Gaelic",
    "ltz_Latn": "Luxembourgish",
    "kaz_Cyrl": "Kazakh",
    "kir_Cyrl": "Kyrgyz",
    "uzn_Latn": "Uzbek",
    "azj_Latn": "Azerbaijani",
    "tgk_Cyrl": "Tajik",
    "tuk_Latn": "Turkmen",
    "ell_Grek": "Greek",
    "tir_Ethi": "Tigrinya",
    "lao_Laoo": "Lao",
}

# Merge volunteer-supplied languages (api/languages.extra.json) without editing
# this file; an entry there can also override a built-in display name.
LANG_NAMES.update(_load_extra())

TEMPLATE = (
    "Translate the following text into {target}. Note that you should only "
    "output the translated result without any additional explanation:\n\n{text}"
)

GLOSSARY_HEADER = "Reference the following translations:\n{hints}\n\n"
GLOSSARY_LINE = "`{src}` translates to `{tgt}`\n"

# Script each target language is written in, for the unambiguous ones only.
EXPECTED_SCRIPT = {
    "zho_Hans": "han",
    "zho_Hant": "han",
    "yue_Hant": "han",
    "uig_Arab": "arab",
    "ara_Arab": "arab",
    "pes_Arab": "arab",
    "urd_Arab": "arab",
    "rus_Cyrl": "cyrl",
    "ukr_Cyrl": "cyrl",
    "kaz_Cyrl": "cyrl",
    "mon_Cyrl": "cyrl",
    "bel_Cyrl": "cyrl",
    "bul_Cyrl": "cyrl",
    "srp_Cyrl": "cyrl",
    "kir_Cyrl": "cyrl",
    "tgk_Cyrl": "cyrl",
    "heb_Hebr": "hebr",
    "tha_Thai": "thai",
    "bod_Tibt": "tibt",
    "mya_Mymr": "mymr",
    "khm_Khmr": "khmr",
    "lao_Laoo": "laoo",
    "amh_Ethi": "ethi",
    "tir_Ethi": "ethi",
    "kat_Geor": "geor",
    "hye_Armn": "armn",
    "sin_Sinh": "sinh",
    "pan_Guru": "guru",
    "guj_Gujr": "gujr",
    "ben_Beng": "beng",
    "asm_Beng": "beng",
    "hin_Deva": "deva",
    "mar_Deva": "deva",
    "npi_Deva": "deva",
    "tam_Taml": "taml",
    "tel_Telu": "telu",
    "ory_Orya": "orya",
    "ell_Grek": "grek",
    "kor_Hang": "hang",
    "jpn_Jpan": "jpan",
}

_SCRIPT_RANGES = {
    "han": ((0x4E00, 0x9FFF), (0x3400, 0x4DBF)),
    "arab": ((0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFEFF)),
    "cyrl": ((0x0400, 0x04FF),),
    "hebr": ((0x0590, 0x05FF),),
    "thai": ((0x0E00, 0x0E7F),),
    "tibt": ((0x0F00, 0x0FFF),),
    "mymr": ((0x1000, 0x109F),),
    "khmr": ((0x1780, 0x17FF),),
    "laoo": ((0x0E80, 0x0EFF),),
    "ethi": ((0x1200, 0x137F),),
    "geor": ((0x10A0, 0x10FF),),
    "armn": ((0x0530, 0x058F),),
    "sinh": ((0x0D80, 0x0DFF),),
    "guru": ((0x0A00, 0x0A7F),),
    "gujr": ((0x0A80, 0x0AFF),),
    "beng": ((0x0980, 0x09FF),),
    "deva": ((0x0900, 0x097F),),
    "taml": ((0x0B80, 0x0BFF),),
    "telu": ((0x0C00, 0x0C7F),),
    "orya": ((0x0B00, 0x0B7F),),
    "grek": ((0x0370, 0x03FF),),
    "hang": ((0xAC00, 0xD7AF), (0x1100, 0x11FF)),
    "jpan": ((0x3040, 0x30FF), (0x4E00, 0x9FFF)),
}

# Split right after sentence punctuation, with no whitespace requirement: CJK
# and Arabic-script targets often run the next sentence on with no space.
_SENT_SPLIT = re.compile(r"(?<=[.!?\u3002\uff01\uff1f\u061f])")

# Scripts that do not put a space between sentences.
_NO_SPACE_TARGETS = {"zho_Hans", "zho_Hant", "yue_Hant", "jpn_Jpan", "tha_Thai", "lao_Laoo"}


def supports(nllb_code: str) -> bool:
    return nllb_code in LANG_NAMES


def _is_script(ch: str, script: str) -> bool:
    cp = ord(ch)
    for lo, hi in _SCRIPT_RANGES.get(script, ()):
        if lo <= cp <= hi:
            return True
    return False


def trim_to_target_script(text: str, tgt_code: str) -> str:
    """Keep only the leading run of sentences written in the target script.

    Belt and braces: Hy-MT3 is far less prone to talking past the translation
    than HY-MT1.5, but when it does happen the script mix makes it obvious.
    Latin targets are left alone - English drift cannot be told apart from
    English output.
    """
    script = EXPECTED_SCRIPT.get(tgt_code)
    if not script or not text:
        return text.strip()

    sentences = [s for s in _SENT_SPLIT.split(text) if s.strip()]
    if len(sentences) <= 1:
        return text.strip()

    kept = []
    for sentence in sentences:
        letters = [c for c in sentence if not c.isspace() and not c.isdigit()]
        if not letters:
            break
        hits = sum(1 for c in letters if _is_script(c, script))
        if hits / len(letters) < 0.6:
            break
        kept.append(sentence.strip())

    if not kept:
        return text.strip()
    sep = "" if tgt_code in _NO_SPACE_TARGETS else " "
    return sep.join(kept)


_LEAD_NOISE = re.compile(
    r"^\s*(?:translation|translated text|output|\u8bd1\u6587|\u7ffb\u8bd1(?:\u7ed3\u679c)?)\s*[:\uff1a]\s*",
    re.IGNORECASE,
)


def clean_output(text: str) -> str:
    """Strip the label some prompts make the model prepend, plus code fences."""
    out = text.strip()
    if out.startswith("```") and out.endswith("```"):
        out = out.strip("`").strip()
        if "\n" in out:
            first, rest = out.split("\n", 1)
            if len(first) < 20 and " " not in first.strip():
                out = rest.strip()
    out = _LEAD_NOISE.sub("", out)
    if len(out) > 2:
        for left, right in (('"', '"'), ("\u201c", "\u201d"), ("\u300c", "\u300d")):
            if out.startswith(left) and out.endswith(right):
                out = out[1:-1].strip()
                break
    return out.strip()


class Hymt3Backend:
    """Wrapper around tencent/Hy-MT3-1.8B, loaded once at startup."""

    # The router injects the glossary into the prompt for engines that ask for it.
    supports_glossary = True

    def __init__(self, model_path: str, device: str = "cuda"):
        self.model_path = model_path
        self.device = device
        self.tokenizer = None
        self.model = None

    def load(self) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_path, local_files_only=True, trust_remote_code=True
        )
        kwargs = {}
        if self.device == "cuda":
            kwargs["device_map"] = {"": 0}
            dtype = torch.bfloat16
        else:
            dtype = torch.float32
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_path,
            local_files_only=True,
            dtype=dtype,
            trust_remote_code=True,
            **kwargs,
        )
        if self.device != "cuda":
            self.model = self.model.to(self.device)
        self.model.eval()

    def _prompt(self, text: str, tgt_code: str, glossary: Optional[Dict[str, str]]) -> str:
        target = LANG_NAMES[tgt_code]
        body = TEMPLATE.format(target=target, text=text)
        if glossary:
            hints = "".join(
                GLOSSARY_LINE.format(src=k, tgt=v) for k, v in glossary.items() if k and v
            )
            body = GLOSSARY_HEADER.format(hints=hints) + body
        return body

    def translate(
        self,
        text: str,
        tgt_code: str,
        max_new_tokens: Optional[int] = None,
        max_input_tokens: int = 900,
        glossary: Optional[Dict[str, str]] = None,
    ) -> str:
        import torch

        if tgt_code not in LANG_NAMES:
            raise ValueError("Hy-MT3 does not cover %s" % tgt_code)

        prompt = self._prompt(text, tgt_code, glossary)
        messages = [{"role": "user", "content": prompt}]
        encoded = self.tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, return_tensors="pt",
            return_dict=True, truncation=True, max_length=max_input_tokens,
        )
        encoded = {k: v.to(self.model.device) for k, v in encoded.items()}
        src_len = int(encoded["input_ids"].shape[1])

        if max_new_tokens is None:
            # A translation rarely exceeds ~2x the source tokens; cap the tail.
            max_new_tokens = min(512, int(src_len * 2.0) + 32)

        eos_id = self.tokenizer.eos_token_id
        pad_id = self.tokenizer.pad_token_id or eos_id
        with torch.inference_mode():
            out = self.model.generate(
                **encoded,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                repetition_penalty=1.05,
                eos_token_id=eos_id,
                pad_token_id=pad_id,
            )
        new_tokens = out[0][src_len:]
        decoded = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
        return trim_to_target_script(clean_output(decoded), tgt_code)
