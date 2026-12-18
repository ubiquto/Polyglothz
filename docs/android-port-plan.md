# Android 移植施工方案

目标设备：荣耀 90 Pro 一类（Snapdragon 8+ Gen1，12 GB RAM，Adreno 730，Android 13/14，arm64-v8a）。

## 0. 环境现状（实测）

| 项 | 现状 |
| --- | --- |
| Android Studio | 已安装，`D:\Androidstudio\appl`（build AI-253.30387.90.2532.14935130） |
| JDK | `D:\Androidstudio\appl\jbr`，OpenJDK 21.0.9 |
| Android SDK | `D:\Androidstudio\sdk`，platforms android-33 / 34 / 36.1，build-tools 30.0.3 / 36.0.0 / 36.1.0 |
| Gradle | 8.5（`~/.gradle/wrapper/dists/gradle-8.5-bin`） |
| NDK / CMake | 缺失，正在下载 android-ndk-r27c-windows.zip（745 MB） |
| 网络 | 直连可用（dl.google.com、maven central、xdcobra maven、codeload.github.com 均 200）；curl 的 TLS 校验异常，改用 Invoke-WebRequest |

## 0.1 已落地

- 工程：`E:\AAAGithubsource\Translator\android`，AGP 8.3.2 + Kotlin 1.9.22 + Compose BOM 2024.02.02，compileSdk 34，minSdk 26，abiFilters arm64-v8a。
- 依赖：`com.xdcobra.sherpa:sherpa-onnx:1.12.24`（AAR 39.9 MB，Kotlin API，含 onnxruntime 1.24.2-qnn）。
- 代码：`MainActivity.kt`（四 Tab）、`audio/WavReader.kt`、`asr/DolphinRecognizer.kt`、`tts/VitsTts.kt`。
- 资产：`assets/dolphin/`（Dolphin int8 98.9 MB + tokens）。
- 产物：`app\build\outputs\apk\debug\app-debug.apk`，139.12 MB，`assembleDebug` 通过。

## 0.2 实测发现（推翻原方案的部分）

1. **sherpa-onnx 1.12.24 不含 Supertonic**。AAR 里的 TTS 配置只有 Vits / Matcha / Kokoro / Kitten / Pocket。"日语用 Supertonic-3 挑 10 个音色"在 Android 端当前不可行，需改用 VITS 系列（MMS 或 Piper 的 ja 模型）。
2. **桌面端 TTS 资产不能直接复用**。`models/mms-tts-*` 是 transformers 格式（config.json + model.safetensors + vocab.json），`models/piper-*` 是 Piper 原生格式（.onnx + .onnx.json）。sherpa-onnx 需要 `model.onnx + tokens.txt`，Piper 还需 `espeak-ng-data/`。Android 端必须下载 sherpa 官方转换包（`vits-piper-*.tar.bz2` / `vits-mms-*.tar.bz2`）。
3. **APK 体积**。单个 Dolphin 就让 APK 到 139 MB。Hy-MT3 GGUF（1.1 GB）不能打包进 APK，必须"运行时下载 + 外部存储"。


## 1. 架构分层

```
app/src/main/java/com/zzh/translator/
├─ ui/            Compose 界面：翻译 / 语音 / 朗读 / 设置 四个 Tab
├─ domain/        用例：translate()、transcribe()、speak()、语言表
├─ mt/            Hy-MT3 GGUF 推理（llama.cpp JNI）
├─ asr/           sherpa-onnx OfflineRecognizer 封装（Dolphin / Whisper / MMS）
├─ tts/           sherpa-onnx OfflineTts 封装（Piper / MMS / Supertonic）
└─ data/          模型下载器、术语表、偏好设置（DataStore）
```

对应桌面端的模块映射：

| 桌面端 | Android 端 | 保真度 |
| --- | --- | --- |
| `api/translate` + Hy-MT3 bf16 | llama.cpp + GGUF Q4_K_M | 质量 97%，速度 15% |
| `api/tts.py` resolve() 五引擎 | sherpa-onnx OfflineTts + sid/speaker 映射表 | Piper/MMS 100% |
| `api/asr.py` Dolphin | sherpa-onnx OfflineRecognizer（同一 ONNX） | 100% |
| `api/asr.py` Whisper large-v3 | Whisper small/base int8（sherpa-onnx 格式） | 75% |
| `api/asr.py` MMS-1B 维语 | 同权重直跑（慢）或降级 Whisper small | 60–70% |
| `models/glossary.json` | assets 原样复用 | 100% |
| RVC / Seed-VC 音色克隆 | 不做 | 0% |

## 2. 模型资产处理清单

### 2.1 需要转换

| 资产 | 处理 | 输出 |
| --- | --- | --- |
| `models/Hy-MT3-1.8B`（bf16，3.4 GB） | llama.cpp `convert_hf_to_gguf.py` → `llama-quantize Q4_K_M` | `hymt3-1.8b-q4_k_m.gguf` 约 1.1 GB |
| 同上（备选高保真） | Q5_K_M | 约 1.3 GB，质量再高 0.5–1%，速度略降 |
| `models/faster-whisper-large-v3` | 不转换，换模型 | 下载 sherpa-onnx 的 whisper small int8（约 250 MB） |

转换注意：
- Hy-MT3 若是 ChatML 类模板，需要在 GGUF metadata 里写入 chat template，否则 llama.cpp 输出会跑偏。
- 中文/多语分词器可能是 SentencePiece，转换脚本要确认 `tokenizer.model` 存在；GGUF 会内嵌。
- 量化后用桌面端 run 一遍 `docs/testset` 里的句子，和 bf16 输出做人工对比再定 Q4/Q5。

### 2.2 直接复用（同一批 ONNX，拷贝即可）

- 中文 ASR：`models/sherpa-dolphin-base`
- 维吾尔语 ASR：`models/mms-1b-all` + `uig-script_arabic` adapter（3.7 GB，体积和速度是主要问题）
- 哈萨克语 TTS：`models/piper-kk`（`kk_KZ-issai-high.onnx`，默认 `TTS_PIPER_KK_SPEAKER=3` = Raya 女声）
- 中/英及其它 Piper：`models/piper-*`（22.05 kHz）
- 40 种 MMS-TTS：`models/mms-*`（16 kHz，维语男声即此路）
- 术语表：`models/glossary.json`

### 2.3 韩日朗读的替换方案

| 语言 | 桌面现状 | Android 方案 | 音色 |
| --- | --- | --- | --- |
| 韩语 | MeloTTS `models/melo-ko`（44.1 kHz，sid 0） | `vits-mimic3-ko_KO-kss_low`（16 kHz） | 女声，KSS 韩国专业女配音员，本土口音 |
| 日语 | MeloTTS `models/melo-ja`（44.1 kHz） | `sherpa-onnx-supertonic-3-tts-int8`（24 kHz，10 speakers，31 语言） | 10 个 sid 男女混，需试听后固定 |

Supertonic-3 额外收益：一个模型覆盖 31 种语言，可作为 Piper/MMS 之外的兜底，减少 APK 依赖数量。

## 3. 依赖与版本（装完 SDK 后按实际锁定）

- AGP 8.7.x，Kotlin 2.0.x，Compose BOM 2024.10.x，Gradle 8.9
- minSdk 26，targetSdk 35，abiFilters 仅 `arm64-v8a`
- NDK 27.x + CMake 3.22.1
- llama.cpp：以源码 submodule 形式放进 `app/src/main/cpp/llama.cpp`，用 `externalNativeBuild` 编译 `libllama.so` + JNI 包装
- sherpa-onnx：优先用 Maven 发布的 Android AAR；发布源不稳定时改为本地 `libs/sherpa-onnx.aar`（版本需与模型格式匹配）

## 4. 构建顺序（每步都要能跑通再进下一步）

1. 空 Compose 工程跑出 APK，安装到手机确认可启动。
2. 接 sherpa-onnx AAR，跑通中文 Dolphin 识别（用一段固定 wav，比对桌面端输出）。
3. 接 Piper TTS，跑通哈萨克语 Raya 女声（对比桌面 `http_kk_live.wav` 是否同一音色）。
4. 接 llama.cpp JNI，加载 Q4 GGUF，跑通一次中→英翻译，记录 prefill/decode 速度。
5. 接 `glossary.json` 与分句逻辑，和桌面端同一句做输出一致性对比。
6. 补 Whisper small 多语识别、MMS 维语、Supertonic 韩日。
7. 做模型下载器（首启内置 5 种：中英翻译、中文 ASR、kk TTS、zh/en TTS；其余按需下载）。

## 5. 验收标准

- 同一句中文翻译，桌面端与 Android 端输出语义一致，术语表命中一致。
- 中文语音识别结果与桌面端逐字一致率 ≥ 95%。
- 哈萨克语朗读与桌面端 `/speak` 输出为同一说话人（样本用 `scripts\tts_http_sample.py` 现场生成）。
- 满电连续使用 30 分钟不 OOM、不烫到降频卡死。
- 冷启动到可翻译 ≤ 8 秒（模型常驻内存，1.8B Q4 约占 1.4 GB）。

## 6. 已知风险

1. **llama.cpp 在 8+ Gen1 上的速度**：1.8B Q4 预计 8–15 token/s，长句（40+ token）要 4–6 秒。需要用 `n_threads=4`、`n_batch` 调优，必要时降 Q4_0 换速度。
2. **内存**：翻译 1.4 GB + Whisper small 0.4 GB + TTS 0.3 GB + 运行时，常驻约 2.5 GB；12 GB 机器可接受，但要避免同时加载 large 模型。
3. **MMS-1B 维语**：3.7 GB 权重加载在手机上要 10 秒以上，且推理慢。第一版可先不上，用 Whisper small 兜底，后续单独做"维语增强包"按需下载。
4. **许可**：Supertonic-3 是 BigScience OpenRAIL-M，商用有限制；个人使用无碍。
