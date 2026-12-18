# 语音识别：为什么之前会"听错语言"

## 症状（用户实测截图，2026-12-17）

| 现象 | 真正原因 |
| --- | --- |
| 源语言选"维吾尔语"，识别出韩文 `안녕하세요` / 日文 `心せいず` | **Whisper 官方 99 语种里没有 kk（哈萨克）、ug（维吾尔）、bo（藏语）**。旧代码给 Whisper 传 `language=""`，即每句自动判语种；它只能在自己会的语言里挑一个最像的写出来。 |
| `English → English` 时，日语被识别成 `South Decated` / `soft sticky teeth` | 同上：1–3 秒的短音频上，Whisper 的语言判别极不稳，日语常被判成英语，于是按英语音近词硬拼。 |
| 中文侧说韩语，出现"反那种玩了反那种玩那种玩…" | 中文侧走的是 **Paraformer（纯中文单语模型）**，不属于中文的音频会被硬解成中文音近字。 |
| `괜찮아` → `괜찮아`、`Senemo` → `Senemo`（原文=译文） | 识别这步是对的，是翻译引擎对小语种短句没把握，走了"原样输出"分支。 |

结论：主要矛盾不是发音，而是**识别器不知道要听什么语言**。

## 改动

- `WhisperRecognizer(context, hint)`：把语言钉死，不再自动检测。
- `Models.asrMulti(context, language)`：按语言缓存，最多保留 2 个实例
  （钉死的那一个 + "识别外来音频文件"用的自动检测那一个），超出按 LRU 释放。
- `LiveEngine.start(lang)`：从上一次选中的语言推出 hint 传下去；`yue → zh`（粤语按中文解）、
  `fil → tl`（菲律宾语按 Tagalog 解）。
- `kk / ug / bo`：`whisperHint()` 返回 null，直接提示"该语言语音识别不支持"，
  不再输出看似合理的假结果。
- 日志：`adb logcat -s AsrMulti` 可见 `Whisper ready, language=ja`。

## 代价与已知限制

- 切换说话侧的语言时，第一次会重建 375 MB 识别图（约 2–5 秒）；同一语言连续说话不会重建。
- Whisper small int8 对小语种、方言、专有名词仍会出错，安静环境 + 正常语速效果最好。
- kk / ug / bo 目前**没有**可用的纯离线 ASR 模型（sherpa-onnx 未提供），属能力边界，不是 bug。
