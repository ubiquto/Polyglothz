"""Model lifecycle and the translation dispatch.

One process serves one engine. ``BACKEND`` selects it at boot:

* ``nllb``  — sequence-to-sequence, the default, 100+ languages
* ``hymt``  — decoder-only Hunyuan-MT, stronger on Chinese minority languages
* ``hymt3`` — decoder-only Hy-MT3, best quality, accepts a glossary

Whatever loads is stored on ``app.state`` and reused for every request. Long
input is split on sentence boundaries before it reaches a model, because both
architecture families truncate silently once the prompt outgrows the window.
"""

import logging
from typing import Any, Dict, List, Optional

import torch
from fastapi import HTTPException
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
from transformers import __version__ as TRANSFORMERS_VERSION

try:  # package import
    from . import chunking, hymt, hymt3
    from .config import (
        BACKEND,
        CHUNK_CHARS,
        DEVICE,
        HAS_LOCAL_WEIGHTS,
        HYMT_HAS_WEIGHTS,
        HYMT_MODEL_PATH,
        HYMT3_HAS_WEIGHTS,
        HYMT3_MODEL_PATH,
        MAX_INPUT_CHARS,
        MODEL_ID,
        MODEL_PATH,
        OFFLINE,
        load_glossary,
    )
except ImportError:  # script import from inside api/
    import chunking  # type: ignore
    import hymt  # type: ignore
    import hymt3  # type: ignore
    from config import (  # type: ignore
        BACKEND,
        CHUNK_CHARS,
        DEVICE,
        HAS_LOCAL_WEIGHTS,
        HYMT_HAS_WEIGHTS,
        HYMT_MODEL_PATH,
        HYMT3_HAS_WEIGHTS,
        HYMT3_MODEL_PATH,
        MAX_INPUT_CHARS,
        MODEL_ID,
        MODEL_PATH,
        OFFLINE,
        load_glossary,
    )

logger = logging.getLogger(__name__)

# Loaded once: the file is small, and re-reading it per request would put disk
# I/O in the translation path.
GLOSSARY: Dict[str, Dict[str, str]] = load_glossary()

# Scripts that put no space between sentences; chunks are joined bare.
TIGHT_SCRIPTS = frozenset({"zho_Hans", "zho_Hant", "jpn_Jpan", "kor_Hang", "yue_Hant"})

GPU_BATCH_SIZE = 8
CPU_BATCH_SIZE = 1

DEFAULT_MAX_NEW_TOKENS = 400
RTL_MAX_NEW_TOKENS = 600
RTL_NUM_BEAMS = 5
RTL_NO_REPEAT_NGRAM = 2


def pick_device() -> tuple:
    """Resolve ``DEVICE`` into ``(torch device string, index)``.

    ``cuda`` is a hard requirement when asked for: falling back to CPU silently
    would hide a broken driver install behind a 50x slowdown.
    """
    if DEVICE == "cpu":
        return "cpu", -1
    if DEVICE == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError(
                "DEVICE=cuda but torch.cuda.is_available() is False. Install a CUDA "
                "build of torch or set DEVICE=cpu."
            )
        return "cuda", 0
    if torch.cuda.is_available():
        return "cuda", 0
    return "cpu", -1


def load_engines(state: Any) -> None:
    """Populate ``state`` with whichever engine ``BACKEND`` names.

    Called once from the application lifespan. Raises on a configuration that
    cannot work (missing weights, CUDA demanded but absent) so the process fails
    at boot instead of answering 500 to every request.
    """
    device, device_index = pick_device()
    dtype = torch.float16 if device == "cuda" else torch.float32

    if device == "cuda":
        logger.info("GPU detected: %s", torch.cuda.get_device_name(device_index))
    else:
        logger.info("No usable GPU, running on CPU (a few seconds per sentence).")

    state.tokenizer = None
    state.model = None
    state.hymt = None
    state.hymt3 = None

    if BACKEND == "hymt3":
        if not HYMT3_HAS_WEIGHTS:
            raise RuntimeError(
                f"BACKEND=hymt3 but no Hy-MT3 weights were found in {HYMT3_MODEL_PATH}. "
                "Download tencent/Hy-MT3-1.8B into that directory, or set BACKEND=nllb "
                "(or BACKEND=hymt)."
            )
        logger.info("BACKEND=hymt3: loading Hy-MT3 from %s", HYMT3_MODEL_PATH)
        engine3 = hymt3.Hymt3Backend(str(HYMT3_MODEL_PATH), device)
        engine3.load()
        state.hymt3 = engine3
        state.model_source = str(HYMT3_MODEL_PATH)
        logger.info("Hy-MT3 ready on %s", device)
    elif BACKEND == "hymt":
        if not HYMT_HAS_WEIGHTS:
            raise RuntimeError(
                f"BACKEND=hymt but no Hunyuan-MT weights were found in {HYMT_MODEL_PATH}. "
                "Download tencent/HY-MT1.5-1.8B into that directory, or set BACKEND=nllb."
            )
        logger.info("BACKEND=hymt: loading Hunyuan-MT from %s", HYMT_MODEL_PATH)
        engine = hymt.HymtBackend(str(HYMT_MODEL_PATH), device)
        engine.load()
        state.hymt = engine
        state.model_source = str(HYMT_MODEL_PATH)
        logger.info("Hunyuan-MT ready on %s", device)
    else:
        if OFFLINE and not HAS_LOCAL_WEIGHTS:
            raise RuntimeError(
                f"OFFLINE=1 but no model weights were found in {MODEL_PATH}. "
                r"Run .\.venv\Scripts\python.exe scripts\prefetch_model.py first, "
                r"or start with OFFLINE=0."
            )

        source = str(MODEL_PATH) if HAS_LOCAL_WEIGHTS else MODEL_ID
        logger.info(
            "Loading NLLB from %s (offline=%s, local_files_only=%s)",
            source, OFFLINE, OFFLINE,
        )
        tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=OFFLINE)
        # transformers 4.56 renamed torch_dtype to dtype; support both so the same
        # checkout runs on old and new releases without a deprecation warning.
        version = tuple(int(p) for p in TRANSFORMERS_VERSION.split(".")[:2])
        dtype_kwarg = "dtype" if version >= (4, 56) else "torch_dtype"
        model = AutoModelForSeq2SeqLM.from_pretrained(
            source, local_files_only=OFFLINE, **{dtype_kwarg: dtype}
        )
        model = model.to(device)
        model.eval()
        # The checkpoint's generation config pins max_length=200. Output length is
        # driven by max_new_tokens here, so clear the stale cap — keeping both
        # makes transformers warn on every generate() call.
        model.generation_config.max_length = None

        state.tokenizer = tokenizer
        state.model = model
        state.model_source = source
        logger.info("NLLB ready on %s", device)

    state.device = device
    state.dtype = dtype
    state.device_index = device_index


def ready(state: Any) -> bool:
    """True once any engine has finished loading.

    In the Hunyuan backends ``tokenizer``/``model`` stay ``None`` by design, so
    the readiness check cannot be "the NLLB pair is present".
    """
    if getattr(state, "hymt", None) is not None:
        return True
    if getattr(state, "hymt3", None) is not None:
        return True
    return (
        getattr(state, "tokenizer", None) is not None
        and getattr(state, "model", None) is not None
    )


def generation_params(is_rtl: bool, on_gpu: bool) -> Dict[str, Any]:
    """Decoding settings for one request.

    Right-to-left targets get a larger budget and beam search: the script packs
    more meaning per token, and greedy decoding drops clitics on Uyghur and Urdu.
    """
    params: Dict[str, Any] = {"max_new_tokens": DEFAULT_MAX_NEW_TOKENS}
    if is_rtl:
        params["max_new_tokens"] = RTL_MAX_NEW_TOKENS
        params["num_beams"] = RTL_NUM_BEAMS
        params["no_repeat_ngram_size"] = RTL_NO_REPEAT_NGRAM
    params["batch_size"] = GPU_BATCH_SIZE if on_gpu else CPU_BATCH_SIZE
    return params


def _check_length(text: str) -> None:
    if MAX_INPUT_CHARS > 0 and len(text) > MAX_INPUT_CHARS:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Input is {len(text)} characters, limit is {MAX_INPUT_CHARS}. "
                "Split it client-side or raise MAX_INPUT_CHARS."
            ),
        )


def _join(parts: List[str], tgt_lang: str) -> str:
    separator = "" if tgt_lang in TIGHT_SCRIPTS else " "
    return separator.join(p for p in parts if p)


def translate_nllb(
    tokenizer: Any,
    model: Any,
    text: str,
    src_lang: str,
    tgt_lang: str,
    device: str = "cpu",
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    num_beams: Optional[int] = None,
    no_repeat_ngram_size: Optional[int] = None,
) -> str:
    """Translate with NLLB, one sentence chunk at a time.

    NLLB translates sentence by sentence and its decoder stops at a fixed budget,
    so handing it a paragraph used to lose the tail without any error. Chunking
    first and rejoining in order keeps long input complete.
    """
    _check_length(text)

    chunks = chunking.split_sentences(text, max_chars=CHUNK_CHARS) or [text]

    tokenizer.src_lang = src_lang
    gen_kwargs: Dict[str, Any] = {
        "forced_bos_token_id": tokenizer.convert_tokens_to_ids(tgt_lang),
        "max_new_tokens": max_new_tokens,
    }
    if num_beams is not None:
        gen_kwargs["num_beams"] = num_beams
    if no_repeat_ngram_size is not None:
        gen_kwargs["no_repeat_ngram_size"] = no_repeat_ngram_size

    parts: List[str] = []
    with torch.inference_mode():
        for chunk in chunks:
            inputs = tokenizer(chunk, return_tensors="pt")
            if device == "cuda":
                inputs = {k: v.to(device) for k, v in inputs.items()}
            outputs = model.generate(**inputs, **gen_kwargs)
            decoded = tokenizer.batch_decode(outputs, skip_special_tokens=True)[0]
            parts.append(decoded.strip())
    return _join(parts, tgt_lang).strip()


def translate_hunyuan(
    engine: Any,
    text: str,
    tgt_lang: str,
    max_new_tokens: Optional[int],
    glossary: Optional[Dict[str, Dict[str, str]]] = None,
) -> str:
    """Translate with a decoder-only Hunyuan engine, chunk by chunk.

    Same split and length guard as the NLLB path: one over-long prompt is cut at
    the token budget and the remainder disappears.
    """
    _check_length(text)

    chunks = chunking.split_sentences(text, max_chars=CHUNK_CHARS) or [text]
    terms = (glossary if glossary is not None else GLOSSARY).get(tgt_lang) or {}
    use_glossary = bool(terms) and getattr(engine, "supports_glossary", False)

    parts: List[str] = []
    for chunk in chunks:
        kwargs: Dict[str, Any] = {"max_new_tokens": max_new_tokens}
        if use_glossary:
            # Send only the terms this chunk actually contains. Passing the whole
            # glossary corrupts ordinary output once unrelated lines ride along.
            # Longest source term first, so "11月" is not shadowed by "1月".
            hits: Dict[str, str] = {}
            for key in sorted(terms, key=len, reverse=True):
                if key in chunk and not any(key in taken for taken in hits):
                    hits[key] = terms[key]
            if hits:
                kwargs["glossary"] = hits
        piece = engine.translate(chunk, tgt_lang, **kwargs)
        if piece and piece.strip():
            parts.append(piece.strip())
    return _join(parts, tgt_lang)


def translate(
    state: Any,
    tokenizer: Any,
    model: Any,
    text: str,
    src_lang: str,
    tgt_lang: str,
    device: str = "cpu",
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    num_beams: Optional[int] = None,
    no_repeat_ngram_size: Optional[int] = None,
) -> str:
    """Send one translation to whichever engine this process loaded.

    Order matches the boot priority: Hy-MT3, then Hunyuan-MT, then NLLB. A loaded
    Hunyuan engine rejects targets outside its set rather than quietly dropping to
    a different quality level.
    """
    engine3 = getattr(state, "hymt3", None)
    if engine3 is not None:
        if not hymt3.supports(tgt_lang):
            raise HTTPException(
                status_code=400,
                detail=(
                    "The Hy-MT3 engine does not cover %s. Start with BACKEND=nllb "
                    "to translate into that language." % tgt_lang
                ),
            )
        return translate_hunyuan(engine3, text, tgt_lang, max_new_tokens)

    engine = getattr(state, "hymt", None)
    if engine is not None:
        if not hymt.supports(tgt_lang):
            raise HTTPException(
                status_code=400,
                detail=(
                    "The Hunyuan-MT engine does not cover %s. Start with BACKEND=nllb "
                    "to translate into that language." % tgt_lang
                ),
            )
        return translate_hunyuan(engine, text, tgt_lang, max_new_tokens)

    if tokenizer is None or model is None:
        raise HTTPException(status_code=503, detail="No translation engine is loaded.")

    return translate_nllb(
        tokenizer, model, text, src_lang, tgt_lang, device,
        max_new_tokens, num_beams, no_repeat_ngram_size,
    )
