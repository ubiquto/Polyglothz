# -*- coding: utf-8 -*-
"""Resident zero-shot voice conversion (Seed-VC v1) for the offline translator.

Why this exists next to the RVC engine: the RVC model was trained for 200 epochs
on 24 kHz synthetic material and its decoder adds a steady roughness around
1-2 kHz that no index/protect/EQ setting removes (measured: spectral flatness
0.653-0.690 across a full parameter sweep, versus 0.535 in the training
material). Seed-VC transfers timbre from a 20 s reference without training and
lands at 0.663 on the same sentence, so it is the fallback that actually
sounds clean.

The upstream script (third_party/seed-vc-main/inference.py) loads the models,
converts one file and exits. This module keeps the models resident and exposes
convert(src, dst) so the HTTP worker can stay warm.

Requires the RVC virtualenv (torch, torchaudio, librosa, hydra, omegaconf) and
runs fully offline: the DiT checkpoint, BigVGAN and whisper-small are all on
disk under third_party/seed-vc-main/checkpoints.
"""
import io
import os
import sys
import wave

STATE = {
    "model": None,
    "semantic_fn": None,
    "vocoder_fn": None,
    "campplus_model": None,
    "mel_fn": None,
    "mel_fn_args": None,
    "device": None,
    "fp16": True,
    "ref": None,
    "steps": 30,
    "cfg_rate": 0.7,
    "sr": 22050,
}

SR = 22050
HOP = 256
OVERLAP_FRAMES = 16


def log(msg):
    sys.stderr.write("[seedvc] %s\n" % msg)
    sys.stderr.flush()


def load(root, ref, checkpoint, config, steps=30, cfg_rate=0.7, fp16=True):
    """Load the DiT/BigVGAN/CAMPPlus stack once and keep it in memory."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise RuntimeError("Seed-VC root not found: %s" % root)

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"

    previous = os.getcwd()
    os.chdir(root)
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        import inference as upstream

        class Args(object):
            pass

        args = Args()
        args.checkpoint = os.path.join(root, checkpoint)
        args.config = os.path.join(root, config)
        args.f0_condition = False
        args.auto_f0_adjust = False
        args.semi_tone_shift = 0
        args.fp16 = bool(fp16)

        (
            model,
            semantic_fn,
            _f0_fn,
            vocoder_fn,
            campplus_model,
            mel_fn,
            mel_fn_args,
        ) = upstream.load_models(args)
    finally:
        os.chdir(previous)

    import torch

    STATE.update(
        model=model,
        semantic_fn=semantic_fn,
        vocoder_fn=vocoder_fn,
        campplus_model=campplus_model,
        mel_fn=mel_fn,
        mel_fn_args=mel_fn_args,
        device=str(upstream.device),
        fp16=bool(fp16),
        ref=os.path.abspath(ref),
        steps=int(steps),
        cfg_rate=float(cfg_rate),
        sr=int(mel_fn_args["sampling_rate"]),
    )
    log(
        "ready device=%s sr=%d ref=%s steps=%d"
        % (STATE["device"], STATE["sr"], os.path.basename(STATE["ref"]), STATE["steps"])
    )
    return STATE


def _semantic_chunked(semantic_fn, waves_16k):
    """Whisper encoder handles 30 s per forward; longer input gets overlapped."""
    import torch

    if waves_16k.size(-1) <= 16000 * 30:
        return semantic_fn(waves_16k)

    overlapping_time = 5
    pieces = []
    buffer = None
    traversed = 0
    while traversed < waves_16k.size(-1):
        if buffer is None:
            chunk = waves_16k[:, traversed:traversed + 16000 * 30]
        else:
            chunk = torch.cat(
                [buffer, waves_16k[:, traversed:traversed + 16000 * (30 - overlapping_time)]],
                dim=-1,
            )
        part = semantic_fn(chunk)
        if traversed == 0:
            pieces.append(part)
        else:
            pieces.append(part[:, 50 * overlapping_time:])
        buffer = chunk[:, -16000 * overlapping_time:]
        if traversed == 0:
            traversed += 30 * 16000
        else:
            traversed += chunk.size(-1) - 16000 * overlapping_time
    return torch.cat(pieces, dim=1)


def _crossfade(chunk1, chunk2, overlap):
    import numpy as np

    fade_out = np.cos(np.linspace(0, np.pi / 2, overlap)) ** 2
    fade_in = np.cos(np.linspace(np.pi / 2, 0, overlap)) ** 2
    if len(chunk2) < overlap:
        chunk2[:overlap] = (
            chunk2[:overlap] * fade_in[:len(chunk2)] + (chunk1[-overlap:] * fade_out)[:len(chunk2)]
        )
    else:
        chunk2[:overlap] = chunk2[:overlap] * fade_in + chunk1[-overlap:] * fade_out
    return chunk2


def convert(src, dst):
    """Convert one wav file to the reference timbre; returns elapsed ms."""
    import time

    import librosa
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio

    if STATE["model"] is None:
        raise RuntimeError("Seed-VC is not loaded yet")

    started = time.time()
    device = torch.device(STATE["device"])
    sr = STATE["sr"]
    hop = HOP
    overlap_wave = OVERLAP_FRAMES * hop
    max_context_window = sr // hop * 30

    source_audio = librosa.load(src, sr=sr)[0]
    ref_audio = librosa.load(STATE["ref"], sr=sr)[0]

    with torch.no_grad():
        src_t = torch.tensor(source_audio).unsqueeze(0).float().to(device)
        ref_t = torch.tensor(ref_audio[: sr * 25]).unsqueeze(0).float().to(device)

        src_16k = torchaudio.functional.resample(src_t, sr, 16000)
        S_alt = _semantic_chunked(STATE["semantic_fn"], src_16k)

        ref_16k = torchaudio.functional.resample(ref_t, sr, 16000)
        S_ori = STATE["semantic_fn"](ref_16k)

        mel = STATE["mel_fn"](src_t.to(device).float())
        mel2 = STATE["mel_fn"](ref_t.to(device).float())

        target_lengths = torch.LongTensor([int(mel.size(2))]).to(mel.device)
        target2_lengths = torch.LongTensor([mel2.size(2)]).to(mel2.device)

        feat2 = torchaudio.compliance.kaldi.fbank(
            ref_16k, num_mel_bins=80, dither=0, sample_frequency=16000
        )
        feat2 = feat2 - feat2.mean(dim=0, keepdim=True)
        style2 = STATE["campplus_model"](feat2.unsqueeze(0))

        cond = STATE["model"].length_regulator(
            S_alt, ylens=target_lengths, n_quantizers=3, f0=None
        )[0]
        prompt_condition = STATE["model"].length_regulator(
            S_ori, ylens=target2_lengths, n_quantizers=3, f0=None
        )[0]

        max_source_window = max_context_window - mel2.size(2)
        processed = 0
        pieces = []
        previous_chunk = None
        while processed < cond.size(1):
            chunk_cond = cond[:, processed:processed + max_source_window]
            is_last = processed + max_source_window >= cond.size(1)
            cat_condition = torch.cat([prompt_condition, chunk_cond], dim=1)
            with torch.autocast(
                device_type=device.type, dtype=torch.float16 if STATE["fp16"] else torch.float32
            ):
                vc_target = STATE["model"].cfm.inference(
                    cat_condition,
                    torch.LongTensor([cat_condition.size(1)]).to(mel2.device),
                    mel2,
                    style2,
                    None,
                    STATE["steps"],
                    inference_cfg_rate=STATE["cfg_rate"],
                )
                vc_target = vc_target[:, :, mel2.size(-1):]
            vc_wave = STATE["vocoder_fn"](vc_target.float()).squeeze()
            vc_wave = vc_wave[None, :]

            if previous_chunk is None:
                if is_last:
                    pieces.append(vc_wave[0].cpu().numpy())
                    break
                pieces.append(vc_wave[0, :-overlap_wave].cpu().numpy())
                previous_chunk = vc_wave[0, -overlap_wave:]
                processed += vc_target.size(2) - OVERLAP_FRAMES
            elif is_last:
                pieces.append(
                    _crossfade(previous_chunk.cpu().numpy(), vc_wave[0].cpu().numpy(), overlap_wave)
                )
                processed += vc_target.size(2) - OVERLAP_FRAMES
                break
            else:
                pieces.append(
                    _crossfade(
                        previous_chunk.cpu().numpy(), vc_wave[0, :-overlap_wave].cpu().numpy(), overlap_wave
                    )
                )
                previous_chunk = vc_wave[0, -overlap_wave:]
                processed += vc_target.size(2) - OVERLAP_FRAMES

        wave_out = np.concatenate(pieces).astype(np.float32)

    sf.write(dst, wave_out, sr, subtype="PCM_16")
    return int((time.time() - started) * 1000)


def pcm_to_wav_bytes(samples, sample_rate):
    """Kept for symmetry with api.tts; not used by the HTTP path."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(samples.astype("int16").tobytes())
    return buf.getvalue()
