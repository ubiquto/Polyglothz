"""MeloTTS voices, loaded entirely from local weights.

The PyPI sdist is the only way to get MeloTTS on this machine (GitHub and the
HuggingFace wheels are unreachable), so its inference code lives in
third_party/melotts-src and is put on sys.path here. Four shims make it run
offline:

* ``MeCab`` -- mecab-python3 installs itself as ``mecab``, while the vendored
  Japanese front-end imports ``MeCab`` at module level. Aliasing the module lets
  the package import.
* ``melo.text.cleaner`` -- the stock cleaner imports every language front-end at
  import time, and both Japanese and English reach for network resources there.
  We register a cleaner that only imports the language actually being spoken.
* ``load_or_download_*`` -- the stock loader calls cached_path() on an S3 URL.
  Both are pointed at the per-language folder under models/.
* ``transformers`` from_pretrained -- each voice embeds a BERT for prosody. Those
  are vendored under models/ and every from_pretrained() call is redirected.

Supported packs: ko (MeloTTS Korean), ja (MeloTTS Japanese).
"""
import os
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MELO_SRC = os.path.join(ROOT, "third_party", "melotts-src", "melotts-0.1.1")

# g2pkk loads nltk's cmudict for the English words inside Korean sentences.
# The corpus is generated locally (scripts/make_nltk_cmudict.py) and pointed at
# here, so no download is attempted and a refused connection cannot break TTS.
NLTK_DATA = os.path.join(ROOT, "nltk_data")
os.environ.setdefault("NLTK_DATA", NLTK_DATA)

PACKS = {
    "ko": {
        "dir": os.path.join(ROOT, "models", "melo-ko"),
        "bert": os.path.join(ROOT, "models", "bert-kor"),
        "melo_language": "KR",
        "bert_id": "kykim/bert-kor-base",
        "needs": ["checkpoint.pth", "config.json"],
        "bert_needs": ["pytorch_model.bin", "vocab.txt"],
    },
    "ja": {
        "dir": os.path.join(ROOT, "models", "melo-ja"),
        "bert": os.path.join(ROOT, "models", "bert-ja"),
        "melo_language": "JP",
        "bert_id": "tohoku-nlp/bert-base-japanese-v3",
        "needs": ["checkpoint.pth", "config.json"],
        "bert_needs": ["pytorch_model.bin", "vocab.txt"],
    },
}

BERT_IDS = {pack["bert_id"]: pack["bert"] for pack in PACKS.values()}

_lock = threading.Lock()
_engines = {}
_patched = False


def available(language: str = "ko") -> bool:
    pack = PACKS.get(language)
    if not pack:
        return False
    for name in pack["needs"]:
        if not os.path.isfile(os.path.join(pack["dir"], name)):
            return False
    for name in pack["bert_needs"]:
        if not os.path.isfile(os.path.join(pack["bert"], name)):
            return False
    return True


def languages() -> list:
    return [code for code in PACKS if available(code)]


def _patch_transformers():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    import transformers

    def redirect(original):
        def wrapper(pretrained_model_name_or_path, *args, **kwargs):
            target = BERT_IDS.get(str(pretrained_model_name_or_path))
            if target and os.path.isdir(target):
                pretrained_model_name_or_path = target
            return original(pretrained_model_name_or_path, *args, **kwargs)

        return wrapper

    for name in ("AutoTokenizer", "AutoModelForMaskedLM", "AutoModel"):
        holder = getattr(transformers, name, None)
        if holder is None:
            continue
        holder.from_pretrained = redirect(holder.from_pretrained)


def _install_cleaner():
    """A cleaner that imports only the front-end for the language being spoken."""
    import types

    import melo.text as melo_text

    if "melo.text.cleaner" in sys.modules:
        return

    modules = {"KR": "korean", "JP": "japanese"}

    def front_end(language):
        name = modules.get(language)
        if name is None:
            raise NotImplementedError("MeloTTS pack for '%s' is not installed" % language)
        module = getattr(melo_text, name, None)
        if module is None:
            import importlib

            module = importlib.import_module("melo.text." + name)
        return module

    def clean_text(text, language):
        module = front_end(language)
        norm_text = module.text_normalize(text)
        phones, tones, word2ph = module.g2p(norm_text)
        return norm_text, phones, tones, word2ph

    def clean_text_bert(text, language, device=None):
        import copy

        norm_text, phones, tones, word2ph = clean_text(text, language)
        word2ph_bak = copy.deepcopy(word2ph)
        for index in range(len(word2ph)):
            word2ph[index] = word2ph[index] * 2
        word2ph[0] += 1
        bert = front_end(language).get_bert_feature(norm_text, word2ph, device=device)
        return norm_text, phones, tones, word2ph_bak, bert

    def text_to_sequence(text, language):
        norm_text, phones, tones, word2ph = clean_text(text, language)
        return melo_text.cleaned_text_to_sequence(phones, tones, language)

    module = types.ModuleType("melo.text.cleaner")
    module.clean_text = clean_text
    module.clean_text_bert = clean_text_bert
    module.text_to_sequence = text_to_sequence
    sys.modules["melo.text.cleaner"] = module
    melo_text.cleaner = module


def _patch_all():
    global _patched
    if _patched:
        return
    if MELO_SRC not in sys.path:
        sys.path.insert(0, MELO_SRC)
    # japanese.get_bert_feature() imports "text" as a top-level package, which is
    # how upstream runs it; make that resolve next to the package too.
    internal = os.path.join(MELO_SRC, "melo")
    if internal not in sys.path:
        sys.path.append(internal)

    try:
        import mecab

        sys.modules.setdefault("MeCab", mecab)
    except Exception:
        pass

    _patch_transformers()
    _install_cleaner()

    import melo.api as melo_api
    from melo import utils as melo_utils

    def config_path(locale):
        for pack in PACKS.values():
            if pack["melo_language"] == str(locale).split("_")[0].upper():
                return os.path.join(pack["dir"], "config.json")
        raise KeyError(locale)

    def checkpoint_path(locale):
        for pack in PACKS.values():
            if pack["melo_language"] == str(locale).split("_")[0].upper():
                return os.path.join(pack["dir"], "checkpoint.pth")
        raise KeyError(locale)

    melo_api.load_or_download_config = lambda locale: melo_utils.get_hparams_from_file(
        config_path(locale)
    )

    def load_model(locale, device):
        import torch

        return torch.load(checkpoint_path(locale), map_location=device)

    melo_api.load_or_download_model = load_model

    # The stock dispatcher imports every language's BERT module before it looks
    # at the language code, and the English one wants an nltk corpus download.
    def dispatch_bert(norm_text, word2ph, language, device):
        module = getattr(
            __import__("melo.text", fromlist=["korean"]),
            {"KR": "korean", "JP": "japanese"}[language],
        )
        return module.get_bert_feature(norm_text, word2ph, device=device)

    melo_utils.get_bert = dispatch_bert
    _patched = True


def engine(language: str = "ko"):
    _patch_all()
    import melo.api as melo_api

    with _lock:
        if language not in _engines:
            pack = PACKS[language]
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
            _engines[language] = melo_api.TTS(
                language=pack["melo_language"], device=device
            )
        return _engines[language]


def speaker_count(language: str = "ko") -> int:
    return int(engine(language).hps.data.n_speakers)


def device_name(language: str = "ko") -> str:
    return str(getattr(engine(language), "device", "cpu"))


def sample_rate(language: str = "ko") -> int:
    return int(engine(language).hps.data.sampling_rate)


def synthesize(
    text: str, out_path: str, speaker: int = 0, speed: float = 1.0, language: str = "ko"
) -> str:
    tts = engine(language)
    tts.tts_to_file(
        text,
        speaker_id=speaker,
        output_path=out_path,
        speed=speed,
        quiet=True,
    )
    return out_path
