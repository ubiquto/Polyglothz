# Polyglothz — Android client

`android/` is the Android client in this repository: **fully offline, on-device** speech translation.
Speak → speech recognition → machine translation → speech synthesis, with nothing leaving the phone.

Package name `com.zzh.translator`, minimum Android 8.0 (API 26), built and verified on **arm64-v8a** only.

**English** · [简体中文](README.android.zh-CN.md)

## Stack

| Stage | Implementation |
|---|---|
| UI | Kotlin + Jetpack Compose (interpretation / translate / speak / settings) |
| Speech recognition | sherpa-onnx 1.12.24 · Whisper-small int8 (multilingual) · XLS-R Uyghur CTC fine-tune |
| Machine translation | llama.cpp + GGUF (`hymt3-q4_k_m`, on-device inference) |
| Speech synthesis | sherpa-onnx VITS / Piper multi-voice + MMS Uyghur |
| Inference runtime | ONNX Runtime 1.25 (prebuilt `libonnxruntime.so`) |

## Layout

```
android/
├─ app/src/main/java/com/zzh/translator/
│  ├─ MainActivity.kt          four screens plus settings
│  ├─ asr/                     recognition engines, model store, live recording
│  ├─ translate/               translation engine, GGUF model management, prompt constraints
│  ├─ tts/                     synthesis engines, voice installation
│  ├─ I18n.kt                  Chinese/English UI strings
│  └─ cpp/ (upper layer)       CMake bridges: llama_bridge / mms_bridge / melo_bridge
├─ app/src/main/cpp/           C++ JNI bridge layer
├─ app/src/main/jniLibs/arm64-v8a/
│                             prebuilt libs such as libllama.so (tracked, see below)
└─ app/build.gradle            packaging switches: bundleModels / bundleVoices / voiceSet
```

## Build

Requires JDK 17, the Android SDK (with NDK and CMake) and Gradle 8.5.

```bash
# Windows / PowerShell
$env:JAVA_HOME = "<your JDK 17 path>"        # e.g. the jbr bundled with Android Studio
gradle -p android assembleDebug
```

The APK lands in `android/app/build/outputs/apk/debug/app-debug.apk`.

> `jniLibs/arm64-v8a/*.so` are **prebuilt** (llama.cpp and onnxruntime, about 80 MB in total) and are
> referenced from `CMakeLists.txt` as `IMPORTED` targets; the llama.cpp sources are not vendored here.
> These `.so` files therefore have to stay in the repository or the build fails at link time.
> `libllama.so` alone is about 51 MB — past GitHub's 50 MB warning, under its 100 MB hard limit.

## Model files (not tracked)

Models are far too large for Git. On first launch they can be unpacked from bundled assets
(`ModelBundle`), or placed manually into the app's private directory:

```
/sdcard/Android/data/com.zzh.translator/files/
├─ models/hymt3-q4_k_m.gguf                    translation model (~1.06 GiB)
├─ asr/whisper/small-encoder.int8.onnx         multilingual ASR (~112 MB)
├─ asr/whisper/small-decoder.int8.onnx         (~262 MB)
├─ asr/whisper/small-tokens.txt
├─ asr/ug/ug_ctc.onnx                          Uyghur CTC (~317 MB)
└─ asr/ug/tokens.txt
```

First launch needs about 5 GB of free storage.

## Known limits

- arm64-v8a only; x86 emulators cannot run it.
- Release builds currently reuse the debug signature and are for sideloading only; publishing needs your own keystore.
- Uyghur recognition is character-level CTC and degrades noticeably with heavy accents; the UI shows the raw transcript so a human can check it.
- The translation model takes a few seconds to warm up on first load.

## License

Application code is released under MIT, copyright ubiquto. Third-party models, voices and runtimes keep
their own licenses — see the asset table in [README.md](README.md).
