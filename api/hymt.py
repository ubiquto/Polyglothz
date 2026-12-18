"""Hunyuan-MT 1.5 (1.8B) backend.

Why a second engine: NLLB is a 200-language encoder-decoder that spreads its
capacity thin. On Uyghur it gets nouns wrong (كاۋاپ -> "cupcakes"). Hunyuan-MT
was trained with five Chinese minority languages in the mix and gets those
short sentences right, so it is offered as an alternative engine for the
language pairs it actually covers.

Trade-offs, measured on this machine:
  - Uyghur -> English/ZH: clearly better than NLLB on short sentences.
  - Long sentences with proper nouns: both engines fail, Hunyuan sometimes
    runs on past the translation (no EOS). We cap the output length to blunt
    that, and trim to the target script when the script is unambiguous.
  - Covers 37 languages. NLLB covers 109 named ones.

Enable with BACKEND=hymt in .env; NLLB stays the default.
"""
from __future__ import annotations

import re
from typing import Optional

try:
    from .lang_extra import load_extra_languages as _load_extra
except ImportError:  # top-level import (no package)
    from lang_extra import load_extra_languages as _load_extra

# NLLB code -> language name used in the prompt. Hunyuan's own card lists
# English names, but the Chinese names behave better for zh/en/ug in practice,
# so those three are pinned and the rest follow the card.
LANG_NAMES = {
    "zho_Hans": "中文",
    "zho_Hant": "繁体中文",
    "eng_Latn": "英语",
    "uig_Arab": "维吾尔语",
    "bod_Tibt": "Tibetan",
    "kaz_Cyrl": "Kazakh",
    "mon_Cyrl": "Mongolian",
    "yue_Hant": "Cantonese",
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
}

# Merge volunteer-supplied languages (api/languages.extra.json) without editing
# this file; an entry there can also override a built-in display name.
LANG_NAMES.update(_load_extra())

TEMPLATE = "Translate the following segment into %s, without additional explanation.\n\n%s"

# Script each target language is written in, used only for the unambiguous ones.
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
    "heb_Hebr": "hebr",
    "tha_Thai": "thai",
}

_SENT_SPLIT = re.compile(r"(?<=[.!?\u3002\uff01\uff1f\u061f])\s+")


def supports(nllb_code: str) -> bool:
    return nllb_code in LANG_NAMES


def _is_script(ch: str, script: str) -> bool:
    cp = ord(ch)
    if script == "han":
        return 0x4E00 <= cp <= 0x9FFF
    if script == "arab":
        return 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0xFB50 <= cp <= 0xFEFF
    if script == "cyrl":
        return 0x0400 <= cp <= 0x04FF
    if script == "hebr":
        return 0x0590 <= cp <= 0x05FF
    if script == "thai":
        return 0x0E00 <= cp <= 0x0E7F
    return False


def trim_to_target_script(text: str, tgt_code: str) -> str:
    """Drop trailing text that is not in the target script.

    The 1.8B model sometimes keeps generating after the translation. When the
    target script is distinctive (Chinese, Arabic-script, Cyrillic, ...) we can
    keep only the leading run of sentences that belong to it. Latin targets are
    left alone: English drift is indistinguishable from English output.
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

    return " ".join(kept) if kept else text.strip()


class HymtBackend:
    """Lazy-free wrapper: the caller builds it once at startup."""

    # No glossary/terminology injection in this prompt template.
    supports_glossary = False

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
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        kwargs = {}
        if self.device == "cuda":
            kwargs["device_map"] = {"": 0}
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_path,
            local_files_only=True,
            torch_dtype=dtype,
            trust_remote_code=True,
            **kwargs,
        )
        if self.device != "cuda":
            self.model = self.model.to(self.device)
        self.model.eval()

    def translate(
        self,
        text: str,
        tgt_code: str,
        max_new_tokens: Optional[int] = None,
        max_input_tokens: int = 900,
    ) -> str:
        import torch

        target_name = LANG_NAMES.get(tgt_code)
        if target_name is None:
            raise ValueError("Hunyuan-MT does not cover %s" % tgt_code)

        prompt = TEMPLATE % (target_name, text)
        ids = self.tokenizer(prompt, return_tensors="pt", truncation=True,
                             max_length=max_input_tokens)
        ids = {k: v.to(self.model.device) for k, v in ids.items()}

        # Cap the budget: without a limit the model likes to keep talking after
        # the translation is finished.
        if max_new_tokens is None:
            max_new_tokens = min(512, int(ids["input_ids"].shape[1] * 2) + 24)

        with torch.inference_mode():
            out = self.model.generate(
                **ids,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                repetition_penalty=1.15,
                eos_token_id=self.tokenizer.eos_token_id,
                pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
            )
        new_tokens = out[0][ids["input_ids"].shape[1]:]
        text_out = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
        return trim_to_target_script(text_out, tgt_code)
