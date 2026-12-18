<div align="center">

# Polyglothz

Speak → transcribe → translate → speak the reply in their language. Fully offline.

**English** · [简体中文](README.zh-CN.md)

</div>

---

## 🌍 What this is

> **A fast, practical translator for face-to-face conversation between people who do not share a language.**
>
> This is **v1**. The full vision is **real-time location awareness**: detect the languages likely
> spoken around the user and translate speech accordingly, with language resources matched rigorously
> to place — covering not only each region's common language but also its **dialects and local vernaculars**.
>
> **Volunteers are warmly welcome to upload language models or voice packs for their own regions**, so the
> language library grows from the people who actually speak these languages.
> ➜ Want to add a language? See **[Adding a language / contributing a voice](docs/contributing-languages.md)**.
> ➜ Want to **train** a model yourself (TTS / ASR / MT)? See **[Training recipes and integration](docs/adding-language-resources.en.md)**.

---

## Open-source assets

The **application code** here (`android/` and `api/`) is this project's own implementation. What makes it
actually work are the third-party **models, voices and runtimes** below — each owned and licensed by its
authors, not relicensed by this project.

| Asset | Used for | License |
|---|---|---|
| NLLB-200 (600M / 1.3B) | Server-side translation | CC-BY-NC 4.0 |
| Hunyuan-MT / Hy-MT3 1.8B | On-device and server translation | see model card |
| Whisper / faster-whisper | Multilingual speech recognition | MIT |
| MMS / XLS-R CTC | Uyghur recognition, some speech synthesis | CC-BY-NC 4.0 |
| Paraformer | Chinese speech recognition | Apache-2.0 |
| Piper (with per-language voices) | Speech synthesis | MIT |
| MeloTTS | Japanese and Korean speech synthesis | MIT |
| Cantonese VITS | Cantonese speech synthesis | see model card |
| sherpa-onnx | On-device ASR runtime | Apache-2.0 |
| ONNX Runtime | On-device inference | MIT |
| llama.cpp | On-device LLM inference | MIT |
| espeak-ng data | Phonemisation and pronunciation data | GPL-3.0 |

How to swap models, add voices or add a language:
[`docs/adding-language-resources.en.md`](docs/adding-language-resources.en.md).

---

## Repository layout

| Path | Contents | Notes |
|---|---|---|
| `android/` | **The main deliverable**: Android client | Kotlin; ASR → MT → TTS all on the phone, llama.cpp + ONNX Runtime (ARM64) |
| `api/` | Python reference service | FastAPI; for trying models on a desktop and batch-testing translations |
| `docs/` | Design and contribution docs | Deployment, TTS/ASR engine notes, adding-a-language guide |
| `dist/` | Local build output | APK, voice pack, quick-start text; ignored by Git and never published as-is |

The Android app and the Python service are **independent**: the app runs entirely offline on the phone,
while the service is a desktop reference implementation of the same models.

---

## Quick start

### Android app (the main form)

- Build and install: **[README.android.md](README.android.md)**
- Ready-made APK: **[Releases → v0.1.1-lite](https://github.com/ubiquto/Polyglothz/releases/tag/v0.1.1-lite)**
  — 292 MiB, client plus Chinese speech recognition only. Translation models and
  voices are imported inside the app on first run (see the release notes).
- Want everything inside one file instead: build the bundled variant yourself,
  `gradle -p android assembleRelease -PbundleModels -PbundleVoices`
  (2.36 GB: Hy-MT3, Whisper, Uyghur CTC, 7 voices).
- Want more reading voices: 43 packs are fetched or produced with the scripts in
  [`scripts/`](scripts/), then copied into
  `/sdcard/Android/data/com.zzh.translator/files/tts/` before restarting the app.

### Python service (desktop, for verification)

```powershell
# First time: fetch CUDA wheels and models (needs network)
.\scripts\fetch_assets.ps1

# Every time after that
.\scripts\run.ps1          # -> http://127.0.0.1:8000/ui
```

Offline deployment details: [`docs/offline-deployment.md`](docs/offline-deployment.md).

---

## API

Every request carries `X-API-Key: <API_SECRET_KEY>` (set it in `.env`).

| Endpoint | Purpose |
|---|---|
| `POST /translate` | Text translation; source language optional (auto-detected) |
| `POST /translate-to/{language}` | Same, with the target language in the URL |
| `POST /detect-language` | Language identification |
| `GET /languages` | Supported language map |
| `POST /speak` | Text to speech, returns `audio/wav` |

```bash
curl -X POST http://127.0.0.1:8000/translate \
  -H "X-API-Key: $API_SECRET_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text": "你好，很高兴认识你", "target_lang": "ug"}'
```

---

## Language coverage

| Stage | Coverage | Engine |
|---|---|---|
| **TTS** | 43 languages (7 inside the APK, the rest via the voice pack) | Piper / MMS / MeloTTS / Cantonese VITS |
| **ASR** | Chinese (dedicated); anything inside Whisper's training set; Uyghur (dedicated) | Paraformer / Whisper small / XLS-R CTC |
| **MT** | Hy-MT3 1.8B on Android; NLLB-200 (200+ languages) on the server | GGUF + llama.cpp / PyTorch |

To extend a language, see [`docs/adding-language-resources.en.md`](docs/adding-language-resources.en.md).

---

## Contributing

- **Add a language / upload a voice pack**: [`docs/contributing-languages.md`](docs/contributing-languages.md)
- **Train a model yourself**: [English](docs/adding-language-resources.en.md) ·
  [中文](docs/adding-language-resources.zh.md)
- **Bugs and requests**: [Issues](https://github.com/ubiquto/Polyglothz/issues)

Contribution rules and local checks: [`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## License

Application code in this repository is released under [MIT](LICENSE), copyright ubiquto.

Third-party models, voices and runtimes are **not** covered by that MIT license and ship under their own
terms: NLLB-200, MMS and XLS-R are **CC-BY-NC 4.0**, non-commercial only; espeak-ng data is GPL-3.0.
If you want to use this project commercially, replace those non-commercial models first.
