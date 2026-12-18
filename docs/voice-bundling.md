# 语音包内置（装好即用、永久离线）

## 结论

APK 现在自带全部 41 种本地语音包（约 2.5 GB 解压后），安装完成后首次启动会由
`VoiceInstaller` 自动解压到 `<externalFilesDir>/tts`，之后完全离线，不需要 adb
推送任何文件。重装或清数据后再次启动同样会自动恢复。

## 构建

```powershell
$env:JAVA_HOME='D:\Androidstudio\appl\jbr'
$g='C:\Users\周子航\.gradle\wrapper\dists\gradle-8.5-bin\5hry6tgzq0wontdz18qo6fdj9\gradle-8.5\bin\gradle.bat'
cmd /c "`"$g`" -p E:\AAAGithubsource\Translator\android assembleDebug --no-daemon -PbundleVoices"
```

不带 `-PbundleVoices` 时构建产物不含语音包（约 374 MB），适合日常改代码迭代，
避免每次 7 分钟打包和 2.8 GB 安装。

产物：`app/build/outputs/apk/debug/app-debug.apk`，2.83 GB（3,035,281,799 B）。

## 目录结构

`android/voice_assets/voices/` 是 assets srcDir，映射到 APK 内 `assets/voices/`，
解压目标是 `<externalFilesDir>/tts/<同名>`。

用 `make_voice_assets.ps1` 生成，全部靠 junction / 硬链接复用已有模型目录，不复制
数据：

- `voices/espeak-ng-data` → junction 到 `_piper_zh/espeak-ng-data`（所有 Piper 音色共享）
- `voices/piper_zh` → 目录，内部硬链接 `model.onnx` 和 `tokens.txt`
  （不整目录链接，否则 espeak 数据会在 APK 里重复一份）
- `voices/piper_<code>` → junction 到 `_piper_all/<code>`（37 个）
- `voices/piper_ja|ko|th` → junction 到 `_piper_new/<code>`

## 首启解压

`VoiceInstaller.ensure()`：递归列出 `assets/voices`，逐文件拷贝，目标已存在且长度
一致则跳过，全部处理完写 `voices_ready.flag`。进度通过 `TranslatorApp` 顶部的进度条
展示。

**关键坑**：`AssetManager.openFd()` 只对未压缩（stored）的 asset 有效。`model.onnx`
在 `noCompress` 列表里，但 `tokens.txt`、espeak 的 `.txt` 会被 deflate 压缩，对这些
文件调用 `openFd` 会抛异常。早期实现把长度探测和拷贝放在同一个 `runCatching` 里，
异常会直接把该文件判为失败并跳过——结果是模型解压了、词表没解压，表现为"有声音但
读不对字"。现在拆成两步：长度探测失败时不做跳过判断，直接走 `assets.open()` 流式拷贝。

## 实测记录（荣耀 90 Pro / REP-AN00）

| 项 | 结果 |
|---|---|
| APK 体积 | 2.83 GB，461 个 voices 条目，42 个包 |
| 安装耗时 | 139 秒（流式安装，USB 约 23 MB/s） |
| 安装前可用空间 | 4.7 GB，不足（峰值需约 5.7 GB） |
| 腾空间方式 | 删除手机端旧 `files/tts`（3.2 GB），可用升至 10 GB |
| 首启解压 | 完成，`files/tts` 2.5 GB，41 个目录 + marker |
| 字节校验 | `piper_ja/model.onnx` 76,753,970 B，与源文件一致 |
| 音色识别 | 朗读页显示"本地音色：41 种" |
| 朗读验证 | 日语示例句合成 353,696 B / 8.02 秒 @22050 Hz |

安装后手机可用空间约 4.4 GB。

## 日语：Piper 官方模型用不了（结论已订正）

日语必须内置：系统离线 TTS 实测只覆盖中英（日✗ 韩✗ 俄✗ 阿✗ 维✗ 哈✗）。

`ja_JP-hi_fi_captain-medium` **不能用**。它的 cfg 是
`"phoneme_type": "japanese"`、`"num_symbols": 256`，即 open_jtalk 音素体系；
而 sherpa-onnx 1.12.24 的 native 库里只有 `espeak / melo / kokoro / kitten`
四种前端，扫不到 `japanese` 字符串。此前按 espeak 路线写 metadata
（`has_espeak=1`）并生成 161 项 IPA 表，符号数与 id 跟模型全都错位，真机表现
就是"有声音但音节重复、念不对"。**这不是配置问题，改 metadata 修不好。**

已排除的替代：
- MMS 无日语（`facebook/mms-tts-jpn`、`-script_hiragana` 均 404，同批 `kor` 200）
- MeloTTS 官方 HF repo 只有 checkpoint + config，**不带 lexicon**；其日语前端是
  运行时 pyopenjtalk 生成，用 13,688 条的残表会让大量 OOV 直接丢音
- Kokoro 日语在本引擎上只能走 espeak 前端（sid=30 能读假名但口音重）
- 升级 sherpa 2.x 需 2–4 小时，且各镜像不可达

## 维吾尔语：MMS 字符级模型（已落地）

维语没有 Piper 音色，espeak 也 front 不了，所以走 Meta MMS：
`facebook/mms-tts-uig-script_arabic`（36.3 M 参数、16 kHz、单说话人、
`vocab.json` 直接是 41 个维吾尔阿拉伯字母、`add_blank=true`）。

它**不需要音素前端**：Kotlin 侧逐字符查表，每字符前后插 0 即可
（`MmsTts.textToIds`）。运行时复用 sherpa 自带的 `libonnxruntime.so`，
由 `mms_bridge.cpp` 走 JNI，不引入第二个 onnxruntime。

部署：`ug_mms.onnx`（114 MB）推到 `files/tts/mms_ug/model.onnx`，
`TtsVoices` 里 `"ug" to Pack("mms_ug", 0, "维吾尔语", "mms")`，
`Speaker.speak` 对 `engine == "mms"` 直接跳过系统 TTS。真机实测 4.92 秒
音频、合成约 0.9 秒（首次含约 2 秒 session 加载）。

**增益教训**：桥里曾内置 ×2.4 增益，模型原始峰值 0.42，乘完削顶到 1.0 产生
失真。现在桥输出原始波形，统一由 `Speaker.playPcm` 归一化到 0.95。

## 未纳入内置包

- `_kokoro`（361.8 MB）：日语已弃用，不打包
- `_melo_ja`（170.6 MB）：同上
- Whisper（357 MB）和翻译 GGUF（1.1 GB）：走设置页导入，不进 APK
