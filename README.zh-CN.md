<div align="center">

# Polyglothz

说一句 → 听成文字 → 翻译 → 用对方的语言念出来。全程不联网。

[English](README.md) · **简体中文**

</div>

---

## 🌍 项目愿景

> **致力于做一款高效实用的翻译软件，服务于不同语言使用者之间的「面对面交流」。**
>
> 当前为**第一版**。完整版的构想是：**实时定位**，检测用户所在地周边可能使用的语言，
> 通过语音识别与翻译，实现**按地理位置严谨区分的语言资源匹配**——不仅覆盖各地的通用语言，
> 也能识别**各地区的方言与特色语言**。
>
> 我们大力欢迎**志愿者自愿上传自己所在地的语言模型或音色包**，一起把这套语言库扩充下去。
> ➜ 想添加一种语言？见 **[添加语言 / 贡献音色指南](docs/contributing-languages.md)**。
> ➜ 想自己**训练**一个模型（TTS / 识别 / 翻译）？见 **[语言资源训练方案与接入方式](docs/adding-language-resources.zh.md)**。

---

## 用到的开源资源

本仓库的**应用代码**（`android/` 与 `api/`）是本项目自己的实现。让它真正能工作的，是下面这些
**第三方模型、音色与运行时**——版权归各自作者，遵循各自的许可，本项目未对其做任何再许可。

| 资源 | 用在哪 | 许可 |
|---|---|---|
| NLLB-200（600M / 1.3B） | 服务端翻译 | CC-BY-NC 4.0 |
| Hunyuan-MT / Hy-MT3 1.8B | 端侧与服务端翻译 | 见模型卡 |
| Whisper / faster-whisper | 多语语音识别 | MIT |
| MMS / XLS-R CTC | 维吾尔语等识别、部分语音合成 | CC-BY-NC 4.0 |
| Paraformer | 中文语音识别 | Apache-2.0 |
| Piper（含各语言 voice） | 语音合成 | MIT |
| MeloTTS | 日语、韩语语音合成 | MIT |
| 粤语 VITS | 粤语语音合成 | 见模型卡 |
| sherpa-onnx | 端侧 ASR 运行时 | Apache-2.0 |
| ONNX Runtime | 端侧推理 | MIT |
| llama.cpp | 端侧大模型推理 | MIT |
| espeak-ng data | 音素化与发音数据 | GPL-3.0 |

换模型、加音色、加语言的方法见
[`docs/adding-language-resources.zh.md`](docs/adding-language-resources.zh.md)。

---

## 仓库构成

| 目录 | 内容 | 说明 |
|---|---|---|
| `android/` | **主体**：Android 客户端 | Kotlin，ASR → MT → TTS 全在手机本地，llama.cpp + ONNX Runtime (ARM64) |
| `api/` | Python 参考服务 | FastAPI，方便在电脑上验证模型效果、批量试译 |
| `docs/` | 设计与贡献文档 | 部署、TTS/ASR 引擎说明、添加语言指南 |
| `dist/` | 本地构建产物 | APK、音色补充包、使用说明；已被 Git 忽略，不随仓库发布 |

安卓端与服务端**互不依赖**：App 在手机上完全离线运行；服务只是同一套模型的桌面参考实现。

---

## 快速开始

### 安卓 App（主要形态）

- 构建与安装：**[README.android.zh-CN.md](README.android.zh-CN.md)**
- 直接安装：**[Releases → v0.1.1-lite](https://github.com/ubiquto/Polyglothz/releases/tag/v0.1.1-lite)**
  —— 292 MiB，只有客户端与中文语音识别。翻译模型与音色包在首次打开时于 App 内导入（见发布说明）。
- 想一个包装全：自行构建全内置版，
  `gradle -p android assembleRelease -PbundleModels -PbundleVoices`
  （2.36 GB，含 Hy-MT3、Whisper、维语 CTC 与 7 套音色）。
- 想要更多语言的朗读：43 套音色用 [`scripts/`](scripts/) 里的脚本获取或生成，然后拷进
  `/sdcard/Android/data/com.zzh.translator/files/tts/` 并重启 App。

### Python 服务（桌面验证用）

```powershell
# 首次：拉取 CUDA wheel 与模型（需联网）
.\scripts\fetch_assets.ps1

# 之后每次启动
.\scripts\run.ps1          # -> http://127.0.0.1:8000/ui
```

离线部署细节见 [`docs/offline-deployment.md`](docs/offline-deployment.md)。

---

## API

所有请求带 `X-API-Key: <API_SECRET_KEY>` 头（在 `.env` 中设置）。

| 端点 | 作用 |
|---|---|
| `POST /translate` | 文本翻译，源语言可省略（自动检测） |
| `POST /translate-to/{language}` | 目标语言写在 URL 里的便捷版本 |
| `POST /detect-language` | 语种识别 |
| `GET /languages` | 当前支持的语言映射 |
| `POST /speak` | 文本转语音，返回 `audio/wav` |

```bash
curl -X POST http://127.0.0.1:8000/translate \
  -H "X-API-Key: $API_SECRET_KEY" \
  -H "Content-Type: application/json" \
  -d '{"text": "你好，很高兴认识你", "target_lang": "ug"}'
```

---

## 语言能力

| 环节 | 覆盖 | 实现 |
|---|---|---|
| **朗读 TTS** | 43 种（APK 内置 7 种，补充包补齐） | Piper / MMS / MeloTTS / 粤语 VITS |
| **识别 ASR** | 中文专用；英语等在 Whisper 训练集内的语言；维吾尔语专用 | Paraformer / Whisper small / XLS-R CTC |
| **翻译 MT** | 安卓端 Hy-MT3（1.8B）；服务端 NLLB-200（200+ 语言） | GGUF + llama.cpp / PyTorch |

想扩充某种语言，见 [`docs/adding-language-resources.zh.md`](docs/adding-language-resources.zh.md)。

---

## 参与贡献

- **加一种语言 / 上传音色包**：[`docs/contributing-languages.md`](docs/contributing-languages.md)
- **自己训练模型**：[中文](docs/adding-language-resources.zh.md) ·
  [English](docs/adding-language-resources.en.md)
- **问题与建议**：[Issues](https://github.com/ubiquto/Polyglothz/issues)

贡献规范与本地验证：[`CONTRIBUTING.md`](CONTRIBUTING.md)。

---

## License

本仓库的应用代码以 [MIT](LICENSE) 发布，版权归 ubiquto。

第三方模型、音色与运行时不适用本项目的 MIT 许可，各自按其原许可分发：其中 NLLB-200、MMS、XLS-R
等为 **CC-BY-NC 4.0**，仅限非商业使用；espeak-ng 数据为 GPL-3.0。若要把本项目用于商业产品，
请先替换掉这些非商业许可的模型。
