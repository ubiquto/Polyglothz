# Adding a Language to Polyglothz: Training Recipes and Integration

For volunteers who want to bring a language — especially a dialect or a minority
language — into Polyglothz. This document answers two questions: **where the model
comes from**, and **how to get it into the app or the web service** once you have it.

If all you want is to install a ready-made voice pack, you do not need the training
sections. Read [`contributing-languages.md`](contributing-languages.md) or the
`voice-pack/README.txt` shipped with the release. This document is about
**building one yourself**.

---

## 1. First, work out which link is missing

One conversation in the app passes through three stages. Which one you train
depends entirely on where the gap is.

| Stage | What it does | Current state | Difficulty |
|---|---|---|---|
| **TTS (speech)** | Speaks the translation | 43 voice packs (Piper / MMS / MeloTTS / Cantonese VITS) | ★☆☆ Easiest — tens of hours of audio is enough |
| **ASR (hearing)** | Turns speech into text | Dedicated Paraformer for Chinese; Whisper small for the rest; dedicated CTC for Uyghur | ★★☆ Moderate — from 10 hours of audio |
| **MT (translation)** | Converts between languages | Android: Hy-MT3 1.8B (1080 MB GGUF); web: NLLB / Hy-MT | ★★★ Hardest — needs parallel sentences |

**Contribute in the order TTS → ASR → MT.** A language with a voice pack but no
recogniser or translator is already usable: the user can type, translate, and hear
the result. The data threshold for ASR and MT is an order of magnitude higher.

---

## 2. Preparations common to all three routes

### 2.1 Where the corpus comes from

In rough order of availability:

1. **Public corpora** — Common Voice, OpenSLR, Bible.is, university dialect archives.
   Check the licence first.
2. **Fine-tuning an existing model** — start from `facebook/mms-tts-*`, `whisper-small`,
   or similar. This cuts the data requirement to a few hundred utterances.
3. **Record it yourself** — maximum freedom, maximum effort. One speaker produces
   roughly 300–500 utterances per hour.

### 2.2 Recording rules

These are the most commonly skipped step and the one that decides the final quality.

| Item | Requirement | Why |
|---|---|---|
| Sample rate | **22050 Hz** for TTS, **16000 Hz** for ASR | Must match the target model's training config; resampling afterwards adds artefacts |
| Channels | Mono | Downmix before training, not after |
| Bit depth | 16-bit PCM WAV | Do not decode from mp3/m4a — the codec artefacts get learned |
| Utterance length | 3–15 s | Shorter lacks prosody, longer exhausts VRAM |
| SNR | ≥ 30 dB | A phone in a quiet room is fine; no reverb, keyboard, or music |
| Delivery | Natural pace | The model copies your "announcer voice" if you slow down artificially |
| Transcription | Character-accurate, keep punctuation | Punctuation drives TTS pauses; ASR typos become error rate directly |

**Always hold out an evaluation set.** Split 9:1 and never train on the held-out part,
or you will have no way to tell whether it improved.

### 2.3 Licensing

The model must be redistributable. Acceptable: MIT, Apache-2.0, CC-BY, CC-BY-SA, CC0.
Not acceptable: copyrighted film or audiobook clips, "research only" terms, audio of
unknown provenance. State the corpus name, licence, utterance count, and total
duration in your PR.

### 2.4 One principle worth internalising

**Get it working before you make it good.** Train something with 100 utterances — it
will sound bad — and push it all the way to the phone. Then add data. Doing it the
other way round usually means discovering an export problem weeks later.

---

## 3. Route A — making it speakable (TTS)

### A0 · Zero training: look for an existing model first

Before writing any code, make sure nobody has done it. Check, in order:

1. **Piper voice library** — <https://github.com/rhasspy/piper/blob/master/VOICES.md> (60+ languages)
2. **MMS-TTS** — <https://huggingface.co/facebook/mms-tts> (1100+ languages, split per language *and* script)
3. **sherpa-onnx pretrained** — <https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html>
4. **HuggingFace search** for `<language> tts onnx`

If you find a Piper or VITS ONNX model, skip straight to the integration table in
**section 6**. Only continue below if none of the three covers your language.

### A1 · Fine-tune Piper (recommended, highest success rate)

Piper *is* VITS with an espeak-ng phoneme front end. **The model you train is exactly
the `model.onnx` + `tokens.txt` pair the app consumes** — no format conversion at all.
This is the shortest of the three routes.

**Prerequisite check (critical):** espeak-ng must know the language.

```bash
espeak-ng --voices=tts | grep -i "<language>"
# or just try to synthesise
espeak-ng -v <code> -w test.wav "test sentence"
```

If espeak-ng does not support it — Uyghur, Tibetan, and traditional Mongolian all
fall in this group — the Piper route is closed. Go to **A2**.

**Hardware:** a 6 GB GPU handles a single-speaker model. CPU works but takes a day or
two for 2000 epochs. An RTX 4060 Laptop (8 GB) is plenty.

**How much data:**

| Data | Expected result |
|---|---|
| 30 min – 1 h | Understandable, recognisable timbre, flat prosody |
| 2–5 h | Usable, roughly Piper `medium` quality |
| 10 h+ | Close to `high` quality, worth publishing |

**Step 1 · Arrange as LJSpeech**

```
dataset/
├─ metadata.csv        # filename|raw text|normalised text
└─ wavs/
   ├─ 0001.wav
   └─ ...
```

`metadata.csv` uses `|` as separator, not commas:

```
0001|Can you hear me?|Can you hear me?
0002|I am going to school.|I am going to school.
```

The third column is the text the model reads: numbers spelled out, abbreviations
expanded. If you have not built a normaliser yet, copy column two.

**Step 2 · Preprocess (generate phonemes)**

```bash
pip install piper-tts
python -m piper_train.preprocess \
  --input-dir ./dataset \
  --output-dir ./training \
  --language <espeak code> \
  --dataset-format ljspeech \
  --sample-rate 22050 \
  --single-speaker
```

Output: `training/dataset.jsonl` and `training/config.json`. Open `config.json` and
confirm `phoneme_id_map` is populated. If it is empty or near-empty, espeak does not
know the language — stop and go to A2.

**Step 3 · Train**

```bash
python -m piper_train \
  --dataset-dir ./training \
  --accelerator gpu --devices 1 \
  --batch-size 16 \
  --max_epochs 2000 \
  --checkpoint-epochs 200 \
  --precision 16-mixed
```

Drop `--batch-size` to 8 or 4 if you run out of VRAM. The intermediate checkpoints
written every 200 epochs can be exported and listened to immediately, so you do not
have to wait for 2000 epochs to know whether it is working.

**Step 4 · Export ONNX and build tokens.txt**

```bash
python -m piper_train.export_onnx \
  ./training/lightning_logs/version_0/checkpoints/epoch=1999-step=xxxxx.ckpt \
  ./piper_xx/model.onnx
```

The export gives you `.onnx` and `.onnx.json`, but **the app needs `tokens.txt`.**
Generate it from `phoneme_id_map` with this script (run it inside `piper_xx/`):

```python
import json

cfg = json.load(open("./training/config.json", encoding="utf-8"))
id_map = cfg["phoneme_id_map"]
with open("./piper_xx/tokens.txt", "w", encoding="utf-8") as f:
    for symbol, ids in id_map.items():
        f.write(f"{symbol} {ids[0]}\n")
print("tokens:", len(id_map))
```

That "symbol, space, id" layout, one per line, is what sherpa-onnx expects.

**Step 5 · Listen before you ship**

```bash
pip install sherpa-onnx
python - <<'PY'
import sherpa_onnx, soundfile as sf
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
    model=sherpa_onnx.OfflineTtsModelConfig(
        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
            model="./piper_xx/model.onnx",
            tokens="./piper_xx/tokens.txt",
            data_dir="./piper_xx/espeak-ng-data",   # copy from any Piper pack
        )),
    rule_fsts=""))
audio = tts.generate("test sentence", sid=0, speed=1.0)
sf.write("out.wav", audio.samples, audio.sample_rate)
PY
```

If it produces audible, intelligible speech, go to integration in section 6.

### A2 · Character-level VITS (languages espeak cannot front)

Languages like Uyghur, Tibetan, and traditional Mongolian cannot use Piper's phoneme
front end. They need a **character-level** model: the model maps character ids
directly, with no phoneme step. Meta's MMS-TTS has exactly this shape.

**Base model**: `facebook/mms-tts-<lang>-script_<script>` — note the script suffix,
e.g. `mms-tts-uig-script_arabic`. The bare `mms-tts-uig` is a 404.

**Fine-tuning**: train a HuggingFace `transformers` `VitsModel` directly, or use the
fairseq MMS recipe. Same LJSpeech layout as above; the sample rate comes from the base
model's `config.json` (`sampling_rate`), which for MMS is usually 16000.

**Export**:

```python
from optimum.onnxruntime import ORTModelForTextToWaveform
m = ORTModelForTextToWaveform.from_pretrained("./mms-finetuned", export=True)
m.save_pretrained("./mms_xx")
# produces model.onnx (+ config.json / vocab.json)
```

**A real limitation you must know about**

The app's MMS engine (`tts/MmsTts.kt`) currently has the **41-character Uyghur
alphabet hard-coded**:

```kotlin
private val VOCAB: Map<Char, Int> = hashMapOf('ا' to 2, 'ە' to 3, ...)
```

Drop a Tibetan `mms_bo/model.onnx` in place and the app will look up Tibetan
characters in the *Uyghur* table, miss every one, fall back to space, and emit
silence. **This route currently requires a code change**: read `VOCAB` from a
`vocab.json` sitting next to the model instead of hard-coding it.

That is a good place for a pull request — a small change that turns "any
character-level language" into a zero-code integration. Include your `vocab.json` and
a sample WAV.

### A3 · Lexicon-driven VITS (Sinitic dialects)

Cantonese uses the `vitslex` engine: the model consumes **Jyutping**, not Han
characters, so it needs a character-to-reading dictionary. The pack has four files:

```
vits_yue/
├─ model.onnx      ← required, > 1 MB
├─ tokens.txt      ← required (phoneme table)
├─ lexicon.txt     ← required, > 1 KB (Han → romanisation, one entry per line)
└─ rule.fst        ← optional (number and Latin-script rules)
```

`lexicon.txt` format:

```
你 nei5
好 hou2
唔 m4
```

`T2S.kt` folds traditional forms to simplified before lookup, so simplified entries
suffice. Unknown words are **silently skipped** — a long sentence with many OOV
tokens collapses to a fraction of a second of audio. This is the easiest trap in the
whole document: test with long sentences, not with "hello".

Other Sinitic dialects (Hokkien, Hakka, Wu) can follow the same layout provided you
can obtain both the dictionary and a matching VITS model.

---

## 4. Route B — making it understandable (ASR)

### B1 · Fine-tune Whisper (widest coverage, and a zero-code swap)

Multilingual recognition goes through sherpa-onnx Whisper, with three fixed filenames:

```
files/asr/whisper/small-encoder.int8.onnx
files/asr/whisper/small-decoder.int8.onnx
files/asr/whisper/small-tokens.txt
```

**Key point: export your model under these three names and it just works — no code
changes.** The language tag travels from the UI straight to sherpa-onnx
(`WhisperRecognizer` merely forwards it as a hint), so whatever the model knows, the
app can recognise.

**But there is a size gate** (`asr/AsrStore.kt`):

```kotlin
private const val MIN_ENCODER = 80L * 1024 * 1024    // 80 MB
private const val MIN_DECODER = 200L * 1024 * 1024   // 200 MB
```

Anything smaller is judged "not ready" and refused. **So tiny and base are out; start
at small.** (Measured for small: encoder 107 MB, decoder 250 MB.)

**How much data:**

| Data | Expected |
|---|---|
| 1 h | Accent adaptation only, marginal gain |
| 10 h | Clear improvement, dialects become legible |
| 50 h+ | Can replace the general model, product-grade |

A genuinely new language (one Whisper never saw) is much harder than accent
adaptation: budget 50 h+ and start from `small` or larger, never from tiny.

**Fine-tuning** (transformers shown; LoRA brings this under 8 GB):

```python
from transformers import WhisperForConditionalGeneration, WhisperProcessor
# Data: Dataset({audio: 16 kHz array, text: transcript})
# Train: Seq2SeqTrainer, CER/WER as the metric
# Important: pin language and task to the target language instead of letting the model guess
```

Working scripts:
<https://github.com/huggingface/blog/blob/main/fine-tune-whisper.md> or the
`whisper-finetune` project — both support LoRA.

**Export to ONNX** (official script, output matches the app's layout exactly):

```bash
git clone https://github.com/k2-fsa/sherpa-onnx
cd sherpa-onnx/scripts/whisper
pip install torch openai-whisper onnxruntime onnx librosa soundfile
python3 ./export-onnx.py --model ./whisper-finetuned --output-dir ./whisper-onnx
```

**int8 quantisation** (about a quarter of the size, typically <1% accuracy loss):

```python
from onnxruntime.quantization import quantize_dynamic, QuantType
quantize_dynamic("./whisper-onnx/encoder.onnx", "./encoder.int8.onnx",
                 weight_type=QuantType.INT8)
quantize_dynamic("./whisper-onnx/decoder.onnx", "./decoder.int8.onnx",
                 weight_type=QuantType.INT8)
```

**Installing into the app**: rename to `small-encoder.int8.onnx`,
`small-decoder.int8.onnx`, `small-tokens.txt`, push to `files/asr/whisper/`, restart.
You can also pick the three files in **Settings → Model management → Import**; it
matches on the `encoder` / `decoder` / `tokens.txt` keywords and files them itself.

### B2 · Train a dedicated CTC model (the Uyghur path)

When Whisper is fundamentally unsuited — Uyghur is barely present in its training set
— the app uses a dedicated CTC model: `asr/ug/ug_ctc.onnx` (302 MB int8) plus
`tokens.txt`, based on an XLS-R-class multilingual self-supervised model.

**When to choose this:**

- Whisper does not support the language at all
- You want a smaller model (CTC can be 100–300 MB vs Whisper small's 360 MB)
- You have 20 h+ of transcribed audio

**Outline:**

1. Base on `facebook/wav2vec2-xls-r-300m` or `utter-project/Omnilingual-ASR` (1600 languages)
2. Fine-tune `Wav2Vec2ForCTC` in transformers with a character-level vocabulary
   (`vocab.json` listing every character of the language)
3. Export ONNX, quantise to int8
4. Place under `files/asr/<code>/` — **but this requires a code change**, because
   `LiveEngine` currently routes only `ug` to a dedicated recogniser

This is a larger change than TTS. Open an Issue describing the model architecture and
we will help wire it in. Reference implementations: `asr/OmnilingualRecognizer.kt`,
`asr/UyghurCtcRecognizer.kt`.

### B3 · Judging whether it is good enough

Compute **CER** (character error rate, for Chinese/Uyghur and similar) or **WER**
(word-based) on the held-out set:

```python
# CER = (substitutions + deletions + insertions) / reference characters
import jiwer
print(jiwer.cer(references, hypotheses))
```

Reference bands, clean studio recordings:

| CER | Verdict |
|---|---|
| < 5% | Excellent, ship it |
| 5–15% | Usable, occasional long-sentence errors |
| 15–30% | Marginal, short commands only |
| > 30% | Unusable — more data or a different base |

Real phone-microphone CER in a noisy room typically runs 5–10 points above the
evaluation set. Leave headroom.

---

## 5. Route C — making it translatable (MT)

**Short version: this is the stage least worth training from scratch.** General
models already cover 100–200 languages; most "missing translation" cases are actually
"not registered", not "the model cannot".

### C1 · Web service: check whether registration is all you need

The web service (`api/`) defaults to NLLB-200, covering 200+ languages. Adding one is
usually a single line in `api/languages.extra.json`:

```json
{ "bod_Tibt": "Tibetan", "mon_Cyrl": "Mongolian" }
```

Restart the service and `GET /languages` includes it. Details in section 3 of
`contributing-languages.md`. **Try this first**; only consider training if the output
is genuinely bad.

### C2 · Fine-tune NLLB on the web side (domain adaptation)

Appropriate when the general model translates but does badly in a specialised domain
(medical, legal, local idiom).

- Data: **5,000–50,000 sentence pairs**, aligned, in-domain
- Method: LoRA on `facebook/nllb-200-distilled-600M`; fits in 8 GB
- Export: `optimum` to ONNX, or `ctranslate2` to int8
- Metrics: BLEU / chrF++ / COMET — look at two, never one

Below roughly 5,000 pairs, prompt tuning or a larger backend usually beats training.

### C3 · Android: fine-tune Hy-MT3 1.8B (hardest; evaluate before committing)

The Android translator is a single GGUF file:

```
files/models/hymt3-q4_k_m.gguf     ← 1080 MB, Hy-MT3 1.8B at Q4_K_M
```

Teaching it a new language means **fine-tune → merge → convert to GGUF → replace that
file**.

**Pipeline** (Tencent ships LLaMA-Factory configs; see `Hy-MT2/train/README.md`):

1. **Data** — 10,000–50,000 pairs, instruction format
   (`{"instruction": "Translate ... into ...", "input": ..., "output": ...}`)
2. **QLoRA** — official config `hy_dense_1_8b_lora_sft.yaml`; 1.8B fits in 8 GB
3. **Merge** the adapter back into the base with llama-factory's export step
4. **Convert to GGUF**:
   ```bash
   python llama.cpp/convert_hf_to_gguf.py ./merged --outfile hymt3-f16.gguf
   ./llama.cpp/llama-quantize hymt3-f16.gguf hymt3-q4_k_m.gguf Q4_K_M
   ```
5. **Install**: push to `files/models/hymt3-q4_k_m.gguf`, or replace the same-named
   file under `android/_bundle/models/` when rebuilding the APK

**Three costs you must accept:**

- **Size** — still about 1.0–1.1 GB at Q4_K_M. The APK is already 2.36 GB and the
  ZIP32 ceiling is 4 GB.
- **Regression** — low-resource fine-tuning readily trades away old languages
  (catastrophic forgetting). Re-benchmark the languages the base model already handled.
- **Repackaging** — a bundled model change means every user downloads 2.36 GB again.
  The realistic option is a user-importable model pack, which needs app-side support
  (`ModelStore` currently accepts one fixed filename at a fixed path).

So treat C3 as something to do only with a concrete need, a ten-thousand-pair corpus,
and **an Issue opened first** — so you do not train something that cannot be installed.

---

## 6. Integration cheat sheet

Once you have the model, place it as follows. All paths are inside the app's private
directory, rooted at `/sdcard/Android/data/com.zzh.translator/files/`.

| Resource | Location | Filenames (must match) | Code change? | Takes effect |
|---|---|---|---|---|
| Piper voice (phoneme) | `tts/piper_<code>/` | `model.onnx` + `tokens.txt` | No | Restart app |
| Character-level VITS (MMS-style) | `tts/mms_<code>/` | `model.onnx` (char table needs code) | **Yes** | Rebuild |
| Lexicon VITS (Cantonese-style) | `tts/<any name>/` | `model.onnx` + `tokens.txt` + `lexicon.txt` | No, but set `"engine":"vitslex"` in `voices.json` | Restart app |
| MeloTTS voice | `tts/melo_<code>/` | `model.onnx` + `tokens.txt` | No (`"engine":"melo"`) | Restart app |
| Whisper ASR | `asr/whisper/` | `small-encoder.int8.onnx` + `small-decoder.int8.onnx` + `small-tokens.txt` | **No — direct swap** | Restart app |
| CTC ASR | `asr/<code>/` | `model.onnx` + `tokens.txt` | **Yes** (register recogniser) | Rebuild |
| Translation (web) | `api/languages.extra.json` | JSON, NLLB code → display name | No | Restart service |
| Translation model (Android) | `models/` | `hymt3-q4_k_m.gguf` | No, but needs redistribution | Restart app |

**Optional `voices.json` registration** (place in `files/tts/`) — use it to give a
language a nice display name or to select a special engine:

```json
[
  {"code": "bo", "dir": "piper_bo", "label": "Tibetan", "engine": "vits", "sid": 0},
  {"code": "yue", "dir": "vits_yue_custom", "label": "Cantonese (new voice)", "engine": "vitslex"}
]
```

Auto-discovery rules: the directory must be `tts/piper_<code>` or `tts/mms_<code>`,
and `model.onnx` must be **larger than 1 MB** (a hard check in
`TtsVoices.packDir()`). Piper packs additionally require `tokens.txt`.

---

## 7. Verification checklist

Run through this before submitting. If any item fails, do not ship.

### TTS

- [ ] A short phrase (5 characters) produces audio — not noise, not silence
- [ ] A long sentence (30+ characters) finishes completely, not a fraction of a second
- [ ] Numbers, punctuation, and mixed Latin script do not break it (`2025-03`, `OK`)
- [ ] Ten consecutive sentences all work (isolated failures mean gaps in character coverage)
- [ ] Round-trip probe: feed the synthesised audio back into ASR and compare with the
      source text; CER under 15% means the pronunciation is intelligible
- [ ] At least two people listen and confirm it sounds like *this* language, not a neighbour

### ASR

- [ ] CER on the held-out set under 15%
- [ ] Works on recordings made with a phone, not just the clean evaluation set
- [ ] 20 sentences each in quiet and noisy conditions
- [ ] Silence or pure noise does not produce hallucinated text

### MT

- [ ] Both directions tested (A→B and B→A)
- [ ] Round-trip stability: A→B→A should not drift in meaning. The
      "Can you hear me" → Uyghur → "are you listening to me" drift is the classic symptom
- [ ] 100 sentences hand-checked
- [ ] Languages the base model already covered are re-benchmarked (mandatory after fine-tuning)

### End to end

- [ ] On a real phone: speak → recognise → translate → speak, one pass
- [ ] Five consecutive conversational turns without failure
- [ ] Everything works with the network off (this is the project's baseline promise)

---

## 8. Common traps

**1. espeak does not support your language, but you trained Piper anyway**
`phoneme_id_map` in `config.json` will be empty or near-empty, and the model will only
produce "aaah". Verify with `espeak-ng -v <code> -w t.wav "test"` first.

**2. Wrong sample rate**
Training a 22.05 kHz model on 48 kHz data teaches it to speak in slow motion. Always
pass `--sample-rate 22050` explicitly and let the preprocessor resample; never trust
the source files.

**3. One directory level too deep**
`tts/piper_bo/piper_bo/model.onnx` is wrong. It must be `tts/piper_bo/model.onnx`.

**4. `model.onnx` under 1 MB**
`TtsVoices.packDir()` rejects it silently and nothing appears in the UI. Real exports
land at 50–150 MB; a few hundred kilobytes means the export failed or wrote only config.

**5. Forgetting `tokens.txt`**
A Piper pack with only `model.onnx` is treated as not ready. Generate it with the
script in step A1-4.

**6. Whisper model too small**
encoder under 80 MB or decoder under 200 MB fails `AsrStore.isReady()`. tiny and base
do not qualify; start at small.

**7. Malformed `voices.json`**
The app swallows the parse error (log only), so the symptom is "the file is there but
the language never appears". Validate with `python -m json.tool voices.json` and check
for a trailing comma.

**8. Cantonese lexicon OOV**
Missing `lexicon.txt` entries are skipped, collapsing long sentences to a fraction of
a second. Test with a long sentence, not with "hello".

**9. Assuming a file drop is enough**
The app scans once at startup and caches a signature (file mtime plus directory list).
You must **fully exit** (swipe it off the recents list) and relaunch; returning to the
home screen is not enough.

---

## 9. References

**TTS**

- Piper training: <https://github.com/rhasspy/piper/blob/master/TRAINING.md>
- Piper voice library: <https://github.com/rhasspy/piper/blob/master/VOICES.md>
- MMS-TTS model family: <https://huggingface.co/facebook/mms-tts>
- sherpa-onnx VITS export: <https://k2-fsa.github.io/sherpa/onnx/tts/>
- icefall VITS recipe (train from scratch): <https://k2-fsa.github.io/icefall/recipes/TTS/ljspeech/vits.html>

**ASR**

- Whisper fine-tuning: <https://github.com/huggingface/blog/blob/main/fine-tune-whisper.md>
- sherpa-onnx Whisper export: <https://k2-fsa.github.io/sherpa/onnx/pretrained_models/whisper/export-onnx.html>
- Omnilingual ASR (multilingual CTC): <https://github.com/facebookresearch/omnilingual-asr>
- XLS-R fine-tuning: <https://huggingface.co/docs/transformers/model_doc/xls_r>

**MT**

- NLLB-200 language codes: <https://github.com/facebookresearch/flores/blob/main/flores200/README.md>
- Hy-MT official training configs: <https://github.com/Tencent-Hunyuan/Hy-MT2/tree/main/train>
- llama.cpp GGUF quantisation: <https://github.com/ggerganov/llama.cpp>

**Relevant code in this repository**

- Voice registration: `android/app/src/main/java/com/zzh/translator/tts/Speaker.kt`
- Hard-coded MMS alphabet: `android/app/src/main/java/com/zzh/translator/tts/MmsTts.kt`
- Whisper integration and size gate: `android/app/src/main/java/com/zzh/translator/asr/AsrStore.kt`
- Recognition routing: `android/app/src/main/java/com/zzh/translator/asr/LiveEngine.kt`
- Web language mapping: `api/lang_extra.py`, `api/hymt3.py`
- Model placement: `android/app/src/main/java/com/zzh/translator/translate/ModelBundle.kt`

---

Open an [Issue](https://github.com/ubiquto/Polyglothz/issues) first if anything is
unclear. Include the language, resource type, data volume, licence, and where you got
stuck. We will give you concrete integration advice.
