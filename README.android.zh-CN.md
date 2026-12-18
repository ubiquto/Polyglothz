# Polyglothz — Android 客户端

`android/` 是本仓库的 Android 客户端：**全离线、端上运行**的语音翻译。
说话 → 语音识别 → 机器翻译 → 语音合成，全程不联网。

包名 `com.zzh.translator`，最低 Android 8.0（API 26），只在 **arm64-v8a** 上构建和验证。

[English](README.android.md) · **简体中文**

## 技术栈

| 环节 | 实现 |
|---|---|
| UI | Kotlin + Jetpack Compose（同传 / 翻译 / 朗读 / 设置 四页） |
| 语音识别 | sherpa-onnx 1.12.24 · Whisper-small int8（多语种）· XLS-R 维语微调 CTC（维吾尔语专用） |
| 机器翻译 | llama.cpp + GGUF（`hymt3-q4_k_m`，端上本地推理） |
| 语音合成 | sherpa-onnx VITS / Piper 多音色 + MMS 维语 |
| 推理后端 | ONNX Runtime 1.25（预编译 `libonnxruntime.so`） |

## 目录

```
android/
├─ app/src/main/java/com/zzh/translator/
│  ├─ MainActivity.kt          四个页面 + 设置页
│  ├─ asr/                     识别引擎、模型 Store、实时录音
│  ├─ translate/               翻译引擎、GGUF 模型管理、提示词约束
│  ├─ tts/                     合成引擎、音色安装
│  ├─ I18n.kt                  中英界面文案
│  └─ cpp/（上层）             CMake 桥接：llama_bridge / mms_bridge / melo_bridge
├─ app/src/main/cpp/           C++ JNI 桥接层
├─ app/src/main/jniLibs/arm64-v8a/
│                             libllama.so 等预编译库（已入库，见下方说明）
└─ app/build.gradle            打包开关：bundleModels / bundleVoices / voiceSet
```

## 构建

需要 JDK 17、Android SDK（含 NDK + CMake）、Gradle 8.5。

```bash
# Windows / PowerShell 示例
$env:JAVA_HOME = "<你的 JDK 17 路径>"        # 例如 Android Studio 自带的 jbr
gradle -p android assembleDebug
```

产物在 `android/app/build/outputs/apk/debug/app-debug.apk`。

> `jniLibs/arm64-v8a/*.so` 是**预编译**产物（llama.cpp + onnxruntime，共约 80 MB），
> `CMakeLists.txt` 以 `IMPORTED` 方式引用，仓库内不含 llama.cpp 源码。
> 因此这些 `.so` 必须随仓库一起保留，否则构建会在链接阶段失败。
> 单文件 `libllama.so` 约 51 MB，超过 GitHub 50 MB 提示线但低于 100 MB 硬限，可正常提交。

## 模型文件（不入库）

模型体积过大，不放进 Git。首次启动可从应用内置资源解压（`ModelBundle`），
或手动放到应用私有目录：

```
/sdcard/Android/data/com.zzh.translator/files/
├─ models/hymt3-q4_k_m.gguf                    翻译模型（约 1.06 GiB）
├─ asr/whisper/small-encoder.int8.onnx         多语种识别（约 112 MB）
├─ asr/whisper/small-decoder.int8.onnx         （约 262 MB）
├─ asr/whisper/small-tokens.txt
├─ asr/ug/ug_ctc.onnx                          维语 CTC（约 317 MB）
└─ asr/ug/tokens.txt
```

首次启动需要约 5 GB 空闲存储。

## 已知限制

- 仅 arm64-v8a，x86 模拟器无法运行。
- release 构建目前复用 debug 签名，仅供侧载；上架需自备 keystore。
- 维吾尔语识别为字符级 CTC，口音较重时准确率明显下降；界面会给出原始识别结果供人工核对。
- 首次加载翻译模型需数秒预热。

## 授权

应用代码以 MIT 发布，版权归 ubiquto。第三方模型、音色与运行时各自保留原许可，
清单见 [README.zh-CN.md](README.zh-CN.md) 的资源表。
