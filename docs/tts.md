# Offline text-to-speech

**73 of the app's 109 languages can be spoken with no network access**, through
four backends behind the same `/speak` endpoint.

## Coverage

| Language | Engine | Weights | Output | First request |
| --- | --- | --- | --- | --- |
| Uyghur (Arabic script) | MMS-TTS `uig-script_arabic` (VITS) | 138 MB | 16 kHz mono | ~18 s (load), then ~1 s |
| Uyghur (female attempt, disabled) | Coqui VITS +10 st, `scripts\coqui_ug_worker.py` | 998 MB | 22.05 kHz mono | off by default, see below |
| Kazakh (Cyrillic) | **Piper / ISSAI KazakhTTS2** (6 speakers, espeak-ng phonemes; speaker 3 Raya is the female default) | 122 MB | 22.05 kHz mono | ~2 s (load), then ~0.6 s |
| Kazakh (legacy fallback) | MMS-TTS `kaz` (VITS) | 138 MB | 16 kHz mono | ~15 s (load), then ~1 s |
| Chinese (Simplified) | **Piper `zh_CN-huayan-medium`** (espeak-ng phonemes) | 60 MB | 22.05 kHz mono | ~1 s, then ~0.4 s |
| English | **Piper `en_US-lessac-high`** | 109 MB | 22.05 kHz mono | ~1.5 s, then ~0.5 s |
| Chinese / English (fallback) | Windows SAPI, `Huihui` / `Zira` | OS built-in | 22.05 kHz mono | none |
| **28 more Piper languages** | Piper, one ONNX per language | 27-109 MB each | 22.05 kHz mono | ~1-2 s (load) |
| **40 more MMS languages** | MMS-TTS per language (VITS) | 138 MB each | 16 kHz mono | ~15 s (load), then ~1 s |
| **Korean** | **MeloTTS Korean** (`models\melo-ko` + `models\bert-kor`) | 198 MB + 454 MB | 44.1 kHz mono | ~10 s (load), then ~1 s |
| Korean (legacy fallback) | MMS-TTS `kor` + uroman | 138 MB | 16 kHz mono | ~15 s (load), then ~1 s |
| **Japanese** | **MeloTTS Japanese** (`models\melo-ja` + `models\bert-ja`) | 198 MB + 427 MB | 44.1 kHz mono | ~12 s (load), then ~1 s |
| Any installed Windows voice | SAPI, picked by culture at runtime | OS built-in | 22.05 kHz mono | none |

Voices load lazily: the first request for a language pays the load cost, every
later request is fast. They stay resident until the service stops.

### What is installed right now

```
Piper 31: ar ca cs cy da de el en es fa fi fr hi hy is it kk lt lv ne nl no
          pt sl sv te uk ur vi zh
MMS   40: ak as bg bm bn ceb ee ff fil gu ha he ht hu id km kn ky lo mai mg ml
          mn mr ms my om or pa pl ro ru sn so sq sw ta th tr yo
MeloTTS 2: ko (Korean), ja (Japanese) - 44.1 kHz, female speakers
Windows 2: en (Zira), zh (Huihui) - both already covered by Piper, kept as fallback
```

(`ug` is back on the MMS folder: the Coqui female attempt failed the ear test and
sits disabled behind `TTS_UG_ENGINE=mms`. Coverage reads 73/109: 31 Piper +
40 MMS + 2 MeloTTS. Kazakh now defaults to Piper speaker 3, Raya, measured at
231.8 Hz — set `TTS_PIPER_KK_SPEAKER=1` for the previous male Iseke voice.)

(`scripts\tts_coverage_now.py` prints the authoritative list plus every language
with no voice; it writes `docs\tts-coverage.json`.)

### Still missing (36)

Amharic, Uzbek, Slovak, Serbian, Croatian, Bosnian,
Macedonian, Belarusian, Georgian, Estonian, Basque, Afrikaans, Azerbaijani,
Acehnese, Asturian, Awadhi, Bhojpuri, Central Kurdish, Dyula, Esperanto,
Galician, Guarani, Igbo, Irish, Javanese, Luxembourgish, Maltese, Manipuri,
Northern Sotho, Nyanja, Pashto, Scottish Gaelic, Sindhi, Sinhala, Wolof, Zulu.

Three separate reasons:

1. **The mirror does not carry the file.** GitHub and the HuggingFace CDN are
   unreachable here; the gitcode LFS mirror is the only working large-file
   channel, and it simply has no blob for those voices (`fetch_piper_voice.py`
   gets a 404, `retry_piper_exhaustive.py` tried every candidate). Bosnian,
   Croatian, Serbian, Slovak, Macedonian, Belarusian, Georgian, Estonian, Basque,
   Afrikaans, Azerbaijani, Luxembourgish, Sinhala and Pashto are all supported by
   Piper, but their blobs were never mirrored.
2. **No open voice exists.** Uzbek has no Piper voice and the mirror carries no
   `mms-tts-uzb` repository. Japanese had the same shape of problem and is now
   solved through MeloTTS (PyPI sdist + local weights + local BERT), so other
   MeloTTS languages could be added the same way if a checkpoint exists.
3. **The MMS build needs romanisation.** `mms-tts-kor` and `mms-tts-amh` were
   trained on uroman output; feeding raw Hangul or Ethiopic yields an empty token
   sequence (`is_uroman: true` in `tokenizer_config.json`). Korean was tried both
   ways and still sounded accented, which is why it moved to MeloTTS; the MMS
   Korean folder stays on disk only as a last-resort fallback.
   Amharic still needs the Ethiopic table, so `mms_ready()` refuses it.

Japanese used to depend on the Windows speech pack, which never installed here
(DISM stalled on all three networks). It now goes through MeloTTS like Korean:
`models\melo-ja` holds the checkpoint, `models\bert-ja` the Tohoku BERT its
front-end embeds, and `api\melo_engine.py` patches `transformers.from_pretrained`
so nothing reaches out. `fugashi` + `unidic_lite` provide the MeCab tokenizer.

## Adding a language without touching code

`PIPER_VOICES` in `api/tts.py` registers kk / zh / en explicitly, but
`_piper_spec()` falls back to `models/piper-<code>` for any other language, and
`resolve()` returns `("piper", code)` whenever `piper_ready(code)` is true. So the
whole procedure for a new language is:

```powershell
.\.venv\Scripts\python.exe scripts\fetch_piper_voice.py de/de_DE/thorsten/high models\piper-de
# restart the service; German now speaks offline
```

When Piper has no voice for a language, drop an MMS-TTS checkout into
`models\mms-tts-<three-letter-code>\` instead. `MMS_ISO` maps the ISO code to the
MMS one, `_model_dir("mms-<code>")` resolves the folder, and `resolve()` falls
back to `("mms", "mms-<code>")`:

```powershell
.\.venv\Scripts\python.exe scripts\fetch_mms_voice.py rus models\mms-tts-rus
# restart the service; Russian now speaks offline
```

`scripts\fetch_all_piper.py` and `scripts\fetch_all_mms.py` do this in bulk; the
MMS one skips any language Piper already covers, because Piper sounds better and
costs less disk.

`scripts\fetch_piper_voice.py` handles the awkward part of this network: GitHub
and the HuggingFace CDN are unreachable, so it reads the LFS oid/size from the
HF tree API, asks the gitcode mirror for a signed link, then downloads the ONNX
in 8 MB ranged chunks (a single 60 MB stream dies part-way through on this
connection). The `.onnx.json` comes from `raw/main`, which is small enough to
fetch directly. `scripts\fetch_mms_voice.py` does the same for MMS, where the
small tokenizer files come from `raw/main` and the 138 MB `model.safetensors`
comes through the mirror's LFS batch endpoint.

`scripts\tts_coverage.py` lists what Piper could offer: 64 languages, one voice
each, 4.5 GB for the lot, 60-110 MB apiece. The A/B samples used to pick these
voices are not committed; `scripts\tts_multilang_check.py` regenerates them into
`docs\voice-tuning\multilang\` on demand.

## Why Piper for Chinese and English now

The SAPI voices were the last Windows-only part of the chain: no weights to ship,
no way to run on Android, and quality fixed by whatever the OS installed. Piper
gives the same offline guarantee as Kazakh, keeps the pitch fixed (no per-language
fudge), and the ONNX files are the same format sherpa-onnx consumes on Android.

Measured on one sentence each through `/speak` (22.05 kHz, `engine=piper`):

| Language | Voice | Duration | Bytes |
| --- | --- | --- | --- |
| zh | `piper-zh-s0` (huayan medium) | 3.42 s | 163,032 |
| en | `piper-en-s0` (lessac high) | 3.19 s | 133,336 |

Both are female. Swapping to a male voice is one download into the same folder
(`zh_CN-chaowen-medium` / `en_US-ryan-high`), plus deleting the previous `.onnx`
and `.onnx.json` — the preferred file name in `PIPER_VOICES` wins when several
voices share a folder. SAPI stays wired as the fallback so a missing file can
never leave the UI silent.

## Why Piper for Kazakh now

MMS-TTS is 16 kHz VITS trained on read speech: it has no content above 8 kHz and
piles energy below 300 Hz. Pushed through the RVC timbre clone that becomes the
"muffled, raspy" artefact — spectral gating did not move the HNR at all, so the
rasp is model distortion, not additive noise.

The replacement is `kk_KZ-issai-high` from the Piper voice collection: one
122 MB ONNX holding six speakers trained on the ISSAI Kazakh corpus, phonemised
by espeak-ng (`piper-tts`, installed into the project venv, no system espeak
needed). Averaged over five sentences, before and after the timbre clone:

| Metric | MMS source | Piper source |
| --- | --- | --- |
| Sample rate | 16 kHz (nothing above 8 kHz) | 22.05 kHz |
| 7-11 kHz content, raw | 0.0% | 1.5% |
| 0-300 Hz share after clone | 53.7% | 54.9% |
| HNR after clone | 0.425 | 0.336 |
| 1-4 kHz after clone | 18.9% | 18.8% |

The gain is bandwidth and a slightly tamer low end. HNR is *lower* for Piper,
which is expected: it phonates with more breath, so the autocorrelation peak is
weaker. HNR is therefore not a proxy for "cleaner" here — the ear decides, and
`scripts\tts_compare_sources.py` rebuilds the five sentence pairs into
`docs\voice-tuning\source-compare\` whenever they are needed again.

Uyghur stays on MMS. Two female routes were built and both were rejected on the
ear; see below.

## Why the Uyghur female attempts were rejected

The MMS `uig-script_arabic` voice measures a 120 Hz median F0 — a male speaker.
Two ways of getting a female voice were tried and neither shipped:

1. **`anke01/qwen3-tts-uyghur`** (Qwen3-TTS 0.6B fine-tune, 1.69 GB + 651 MB
   speech tokenizer): downloaded and wired up, but the output is noise — spectral
   flatness 0.47-0.65 against ~0.06 for real speech, clipped at full scale
   throughout, and a long sentence runs to the token cap without emitting EOS.
   The model card reports final loss ~4.5, so the checkpoint never converged.
2. **Coqui VITS lifted ten semitones** (`neurlang/coqui-vits-uqspeech-uyghur`,
   998 MB, phonemised through the 271 MB `goruut` binary): numerically female at
   204-218 Hz, but it does not sound like a person. Rejected.

Both paths stay in the tree for a later retry — `scripts\coqui_ug_worker.py`,
the `coqui` branch in `api\tts.py`, `models\coqui-ug\` and `.venv-coqui`. The
shipped setting is `TTS_UG_ENGINE=mms`, and the start block for that worker is
commented out in `scripts\start-service.vbs`.

A usable Uyghur female voice needs a checkpoint trained on real Uyghur female
speech; pitch shifting a male model is not a substitute.

## Why MMS-TTS for Uyghur

Meta publishes MMS-TTS per language *and per script*, so the Uyghur model is
`facebook/mms-tts-uig-script_arabic` — not `mms-tts-uig`, which returns 404.
Kazakh keeps `facebook/mms-tts-kaz` as the fallback source; it speaks Cyrillic,
which is what the UI already shows (`Қазақша · Kazakh`). Both are VITS models, so
one code path covers both.

The `is_uroman: false` flag in the tokenizer config matters: Uyghur is fed to
the model as Arabic-script characters directly, with no romanisation library to
install.

The community fine-tune `ixxan/mms-tts-uig-script_arabic-UQSpeech` was tested
and **rejected**. Round-tripping its own output through the MMS ASR gives
CER 32.3% and 16.1% on two sentences, against 0.0% and 6.5% for the upstream
model — it is audibly worse at the same size. Evidence in
`_tts_roundtrip.txt`.

## Why SAPI is only a fallback now

SAPI was the original Chinese/English engine: zero download, and Chinese Windows
already ships a usable Mandarin voice. It has two costs that matter for this
project — it only exists on Windows, so the Android client would have no voice at
all, and the quality is whatever the machine happens to have installed.

Both languages now run on Piper and SAPI is reached only when
`models\piper-zh` / `models\piper-en` are incomplete, so `resolve()` can never
leave the UI silent after a file gets deleted.

## API

```
POST /speak
X-API-Key: <API_SECRET_KEY>
Content-Type: application/json

{"text": "ياخشىمۇسىز", "language": "ug"}
```

The body of a 200 response is `audio/wav`, so a browser can play it from an
object URL. Useful headers:

| Header | Meaning |
| --- | --- |
| `X-TTS-Engine` | `piper`, `mms` or `sapi`; `+rvc` when the timbre clone ran |
| `X-TTS-Voice` | concrete voice name (`piper-kk-s1`, `user-clone`, ...) |
| `X-TTS-Language` | normalised language |
| `X-TTS-Duration` | seconds of audio |
| `X-TTS-Clone-Ok` | `1` / `0`, whether the clone actually ran |
| `X-TTS-Clone-Skipped` | language code when the clone was skipped for lack of a trained timbre |
| `X-Characters` | characters synthesised |

Accepted language values: `ug`, `uig`, `uyghur`, `uighur`, `ug-cn`; `kk`, `kaz`,
`kazakh`, `kk-kz`; `zh`, `zh-cn`, `cmn`, `chinese`; `en`, `eng`, `english`.

Errors: `422` unknown language, `503` engine not ready or weights missing,
`400` empty text.

## In the browser UI

Open `http://127.0.0.1:8000/ui/`, translate something, then press **🔊 朗读** in
the output card. The button asks `/speak` for the current target language, so a
Chinese→Uyghur translation is read aloud in Uyghur automatically.

## Configuration

`.env`:

```
TTS_UIG_DIR=models\mms-tts-uig
TTS_KAZ_DIR=models\mms-tts-kaz
TTS_DEVICE=auto
TTS_PIPER_ZH_DIR=models\piper-zh
TTS_PIPER_EN_DIR=models\piper-en

# Kazakh source: auto (Piper when models\piper-kk is complete) | piper | mms
TTS_KAZ_ENGINE=auto
TTS_PIPER_KK_DIR=models\piper-kk
TTS_PIPER_KK_SPEAKER=1
# unset = per-speaker default (0:-1, 1:+3, 2/3/4:-8, 5:-6)
# TTS_CLONE_PITCH_KK_PIPER=3

# Any language with no entry above is looked up as models\piper-<code>;
# TTS_PIPER_<CODE>_DIR / TTS_PIPER_<CODE>_SPEAKER override folder and speaker.
```

`TTS_DEVICE` accepts `auto`, `cuda` or `cpu`. `auto` prefers the GPU; a VITS
model adds roughly 200 MB of VRAM, which fits next to Hy-MT3 on an 8 GB card. If
the GPU is full it silently falls back to CPU rather than failing. Piper always
runs on CPU through onnxruntime, so the Kazakh voice costs no VRAM at all.

## Verification

```powershell
cd E:\AAAGithubsource\Translator
.\.venv\Scripts\python.exe .\tts_smoke.py      # module level, 4 languages
.\.venv\Scripts\python.exe .\tts_api_check.py  # over HTTP, 7 checks

# all four languages, which engine answered
.\.venv\Scripts\python.exe .\scripts\tts_multilang_check.py   # direct api.tts
.\.venv\Scripts\python.exe .\scripts\tts_speak_lang_check.py  # live /speak
.\.venv\Scripts\python.exe .\scripts\tts_clone_lang_check.py  # kk/ug in your timbre

# Kazakh source checks
.\.venv\Scripts\python.exe .\scripts\tts_piper_probe.py     # all 6 speakers, raw
.\.venv\Scripts\python.exe .\scripts\tts_piper_ab.py piper  # raw + cloned + metrics
.\.venv\Scripts\python.exe .\scripts\tts_piper_smoke.py     # in-process api.tts check
.\.venv\Scripts\python.exe .\scripts\tts_piper_api_check.py # live /speak headers
```

Expected: `RESULT: 7/7 checks passed` in `tts_api_check.txt`; the Piper checks
print `engine=piper+rvc ... clone_ok=1`.

## Known limits

- **Uyghur reads in a flat male tone.** MMS is single-speaker and clear enough to
  understand, not pleasant enough for a product demo. Both female attempts
  (Qwen3-TTS fine-tune, Coqui +10 st) were rejected — see above. Kazakh is no
  longer in this bucket: Piper brought six speakers, and speaker 3 (Raya) is a
  female voice the ear accepted.
- **Numbers and abbreviations are read as written.** Write `2025` as a word if the
  voice should say it naturally; the models have no text normaliser.
- **Chinese and English now ship their own voices** (Piper huayan / lessac). They
  no longer depend on which SAPI pack is installed; SAPI only answers when the
  Piper folder is incomplete.
- **Piper phonemisation needs espeak-ng**, shipped inside the `piper-tts` wheel;
  the espeak-ng-data copy under `models\piper-kk` is not required at runtime.
- **73 of the app's 109 languages speak, 36 do not.** Piper 31 + MMS 40 +
  MeloTTS ko/ja. The gap is mostly a download problem, not a code problem:
  the gitcode mirror has no blob for Uzbek, Slovak, Serbian,
  Croatian, Bosnian, Macedonian, Belarusian, Georgian, Estonian, Basque,
  Afrikaans, Azerbaijani and about twenty smaller ones. Re-running
  `scripts\fetch_all_piper.py` / `fetch_all_mms.py` after the mirror catches up
  needs no code change.
- **The MMS languages are 16 kHz and flat.** They make a language *speakable*,
  not *pleasant*; expect a clear step down from a Piper voice in the same family.
- **Korean works through a local romaniser; Amharic is still refused.** Both MMS
  checkpoints were trained on uroman output (`is_uroman: true`). Korean is covered
  by `api/hangul.py`; raw Hangul never reaches the model. Amharic would need the
  Ethiopic transliteration table, so `mms_ready()` returns False rather than a 500.
- **zh / en are single-voice, female.** Swapping to a male voice is a download
  plus deleting the previous `.onnx` / `.onnx.json` in the same folder.
- **Android can reuse every Piper voice.** Each one is a single ONNX plus espeak
  data, which is exactly what sherpa-onnx consumes; the Uyghur MMS model can be
  exported the same way. The SAPI path is the only Windows-only piece left, and
  it is now a fallback.

## 沙哑溯源与克隆引擎对比（2026-12-15）

用户反馈"换上 Piper 源之后仍然沙哑"。分三步把成因定位到克隆环节：

1. **源不沙。** `scripts/tts_rasp_diag.py` 量同一句话：Piper 原声 1–2k 谱平坦度
   0.592、静音段 SNR 40.3 dB。
2. **克隆变沙。** 同一段音频经 8011 克隆后 1–2k 平坦度升到 0.661（更接近噪声）、
   SNR 反降。训练素材 `voicestudio-Kaz.wav` 自己是 0.535，说明模型并没有忠实
   复刻，而是在编码-解码里长出了粗糙。
3. **旋钮拧不动。** `scripts/tts_rvc_sweep.py` 扫 index_rate 0/0.3/0.5 ×
   protect 0.33/0.5 × EQ 开/关共六组，1–2k 平坦度全落在 0.653–0.670；
   `scripts/tts_rvc_pitch_test.py` 扫 −2…+6 半音，同样只在 0.631–0.690 之间。
   结论：沙哑是 200 轮 40k 模型在 24kHz 素材上训练后的声码器底色，不是参数
   没调对，也不是 EQ 能补救的。

### 新增能力：`/convert` 支持按请求覆盖参数

`api/voice_worker.py` 的 `/convert` 现在除 `src`/`dst`/`pitch`/`f0` 外还接受：

| 字段 | 含义 | 默认 |
| --- | --- | --- |
| `index` | 检索率，越低越少引入源噪声 | `VOICE_INDEX_RATE`=0.30 |
| `protect` | 清辅音/气声保护，越高越保留源细节 | `VOICE_PROTECT`=0.33 |
| `eq` | 1/0 是否套 EQ 链 | `VOICE_EQ`=1 |
| `rms` | 响度包络混合 | `VOICE_RMS_MIX`=0 |

不传即沿用 env 默认，因此老调用方无需改动。

### 备选引擎：Seed-VC（零样本，离线）—— 2026-12-15 起为默认

`VOICE_ENGINE=seedvc`（`.env`）时，worker 加载的是 `api/seedvc_engine.py`，
它把上游 `inference.py` 的模型常驻在 8011 里，每次 `/convert` 只跑推理。
上游脚本本身是一次性执行完就退出，直接调用每次都要重新加载 1.8 GB 权重，
所以这里重写成了常驻封装；`inference.py` 保持原样未改。

`third_party/seed-vc-main` 可直接跑，权重与 HF 缓存都在本地
（`checkpoints/DiT_seed_v2_uvit_whisper_small_wavenet_bigvgan_pruned.pth`、
`hf_cache/models--nvidia--bigvgan_v2_22khz_80band_256x`、
`hf_cache/models--openai--whisper-small`）：

```powershell
cd E:\AAAGithubsource\Translator\third_party\seed-vc-main
$env:HF_HUB_OFFLINE=1; $env:TRANSFORMERS_OFFLINE=1; $env:TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1
E:\VioceStudio\rvc\venv\Scripts\python.exe inference.py `
  --source <任意一段待变声的录音>.wav `
  --target ..\..\docs\voice-tuning\seedvc\ref_user.wav `
  --output ..\..\docs\voice-tuning\ab\seedvc `
  --checkpoint checkpoints\DiT_seed_v2_uvit_whisper_small_wavenet_bigvgan_pruned.pth `
  --config configs\presets\config_dit_mel_seed_uvit_whisper_small_wavenet.yml `
  --fp16 True
```

注意三点：必须用 RVC 的 venv（`hydra`/`omegaconf`/`librosa`/`torchaudio` 齐），
必须 `HF_HUB_OFFLINE=1` 走本地缓存，输出是 **float32 WAV（format 3）**，
`wave` 模块读不了，要先转 PCM16 再进 `scripts/normalize_audio.py`。
RTF 约 0.94（4.2 s 音频 2 s 出片），显存约 2.5 GB，与常驻 RVC worker
（约 4.7 GB）不能共存，需先停服务。

同一句话（9.18 s、48 kHz、−18 dBFS RMS）三方对比，低值更干净：

| 做法 | 1–2k 平坦度 | 2–4k | 4–8k | 静音段 SNR |
| --- | ---: | ---: | ---: | ---: |
| Piper 原声（未克隆） | 0.730 | 0.640 | 0.512 | 39.9 dB |
| RVC 克隆（当前默认） | 0.713 | 0.530 | 0.271 | 44.5 dB |
| Seed-VC 克隆 | **0.663** | 0.537 | 0.293 | 43.2 dB |

Seed-VC 在 1–2k 明显低于 RVC，且不需要训练；代价是 22.05 kHz 上限、
每次转换要走 30 步扩散（长句约 10 s），以及显存无法与 RVC 并存。

接线后的实测（`/speak` 真实链路，`voice="clone"`）：

| 请求 | 引擎头 | 克隆耗时 | 输出 | 1–2k 平坦度 |
| --- | --- | ---: | --- | ---: |
| 哈语短句 3.08 s | `piper+seedvc` | 6.7 s | 48 kHz | 0.643 |
| 哈语长句 9.81 s | `piper+seedvc` | 3.3 s | 48 kHz | 0.660 |
| 维语短句 3.60 s | `mms+seedvc` | 2.5 s | 48 kHz | 0.692 |
| 中文（应回退） | `sapi` | — | 22.05 kHz | clone_skipped=zh |

与换引擎前同一句的 0.713 相比，1–2k 降了一档。注意 `/convert` 的 `pitch`
在 seedvc 分支被有意忽略：零样本转换照搬源音高，硬移调只会把共振峰拉歪。

两个引擎共享 8011 端口但互斥（RVC 约 4.7 GB、Seed-VC 约 2.5 GB，8 GB 卡放不下），
切换方式是改 `.env` 的 `VOICE_ENGINE` 后重启，不是热切换。冷启动 RVC 约 20 s、
Seed-VC 约 50 s。`voice_worker.py` 现在会自己读 `.env`（`_load_dotenv`）——
之前它只认进程环境，导致所有 `VOICE_*` 设置都没生效。

