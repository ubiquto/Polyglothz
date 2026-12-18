# 添加语言 / 贡献音色指南

本指南写给想为 Polyglothz 扩充语言能力的志愿者与进阶用户：无论是上传自己制作的
**音色包**（让某种语言能被朗读）、**识别模型**（让某种语言能被听懂），还是**翻译支持**
（让某种语言能被互译），这里都有对应的入口。

我们的目标是把"加一种语言"做成**尽量不改源码、不用重新编译**的事。目前三个环节的
开放程度不同，先看总览，再按你手头的资源类型跳到对应章节。

> **本文只讲"怎么装"。** 如果你手上还没有模型、想自己从语料**训练**一个，
> 请看 **[语言资源训练方案与接入方式](adding-language-resources.zh.md)**
> （English: [Training Recipes and Integration](adding-language-resources.en.md)），
> 里面按 TTS / ASR / MT 三条路线给了数据集要求、训练命令、导出方式和评测线。

---

## 一、总览：三个环节，三种资源

| 环节 | 资源类型 | 安卓端（App） | 网页端（FastAPI 服务） |
|---|---|---|---|
| **语音合成 TTS**（朗读） | 音色包 `model.onnx` + `tokens.txt` | ✅ **零代码**：放文件即可（本指南第二节） | ⚙️ 经 `api/tts` 扩展（第四节） |
| **机器翻译 MT**（互译） | NLLB 语言代码映射 | 由内置 GGUF 模型能力决定 | ✅ **零代码**：加一行 JSON（第三节） |
| **语音识别 ASR**（听懂） | 识别模型（Whisper / CTC） | ⚙️ 需放置模型 + 注册（第五节） | ⚙️ 经 `api/asr*` 扩展（第五节） |

> 一句话：**给语言加"声音"最容易**（TTS 音色包，放文件就行）；
> 加"翻译"只要模型本身支持，注册一行即可；加"识别"门槛最高，需要专门的识别模型。

---

## 二、安卓端：添加一种可朗读的语言（TTS 音色包）

App 的朗读页语言列表**不是写死的**，而是运行时扫描"磁盘上有哪些音色包"动态生成的。
因此给一种语言配上音色，它就会出现。

### 2.1 音色包的标准格式

一个音色包就是一个文件夹，里面至少包含：

```
piper_<语言代码>/
├─ model.onnx      ← 必需，VITS/Piper 模型，必须 > 1 MB
└─ tokens.txt      ← Piper 必需（符号表）
```

- **目录名**：`piper_<语言代码>`（如 `piper_bo` 表示藏语），或 `mms_<语言代码>`（Meta MMS 模型）。
- **模型格式**：Piper / VITS 的 ONNX 模型，采样率任意（引擎会处理）。
- **共享音素前端**：Piper 音色依赖 `files/tts/espeak-ng-data/`（APK 已内置一份，通常无需操心）。
- **特殊引擎**：日语 MeloTTS（`melo_ja`）、粤语 VITS+粤拼（`vits_yue`）、维吾尔语 MMS（`mms_ug`）
  走专用路径，目录结构略有不同，见 `android/app/.../tts/Speaker.kt` 的注释。

### 2.2 放置位置

把音色包文件夹放进 App 的私有目录：

```
/sdcard/Android/data/com.zzh.translator/files/tts/piper_<语言代码>/
```

放好后手机里应是这样：

```
files/tts/piper_bo/model.onnx
files/tts/piper_bo/tokens.txt
```

> 拷贝方法见随 APK 附带的 `voice-pack/README.txt`（USB 直连或 `adb push` 两种）。

### 2.3 注册方式（二选一，都不用改代码）

**方式 A · 目录自动发现（最简单，零配置）**

只要目录名是 `piper_<代码>` 且里面有可用的 `model.onnx`，App 会自动把它注册成一种语言，
显示名就用语言代码。重启 App 即可在朗读页看到。

适合：快速试用、个人自用。

**方式 B · `voices.json` 显式注册（可自定义显示名与引擎）**

在 `files/tts/` 下新建一个 `voices.json`，写入一条注册信息：

```json
[
  {"code": "bo", "dir": "piper_bo", "label": "藏语", "engine": "vits", "sid": 0},
  {"code": "mn", "dir": "piper_mn", "label": "蒙古语", "engine": "vits"}
]
```

字段说明：

| 字段 | 必填 | 含义 |
|---|---|---|
| `code` | 是 | 语言代码（BCP-47 简码，如 `bo`、`mn`），App 内部用它识别语言 |
| `dir` | 是 | 音色包目录名（`tts/` 下的那一层） |
| `label` | 否 | 界面显示名（如"藏语"），缺省用 `code` |
| `engine` | 否 | 引擎类型：`vits`（默认，Piper）/ `mms` / `melo` / `vitslex` |
| `sid` | 否 | 多音色模型的说话人编号，默认 0 |

`voices.json` 的注册会**覆盖**同代码的内置条目，所以也可以用它给内置语言换音色、改显示名。
目录或 JSON 有更新时，App 下次启动（或重新进入朗读页）会自动重新加载。

适合：想给语言起中文名、指定特殊引擎、或替换内置音色。

### 2.4 验证

1. 完全退出 App（从最近任务划掉），重新打开。
2. 进「朗读」页，点开语言选择器。
3. 新语言应出现在列表里；输入一句话点「朗读」，能出声即成功。

> 若没出现：检查目录层级是否为 `tts/piper_<代码>/model.onnx`（不要多套一层），
> `model.onnx` 是否完整（> 1 MB），Piper 是否带上了 `tokens.txt`。

---

## 三、网页端：添加一种可翻译的语言（MT）

网页端（`api/` 的 FastAPI 服务）的翻译语言由 `api/hymt3.py`、`api/hymt.py` 里的
`LANG_NAMES` 表（NLLB 语言代码 → 显示名）决定。这张表现在支持**外部扩展**，不用改源码。

### 3.1 操作步骤

1. 把 `api/languages.extra.example.json` 复制为 `api/languages.extra.json`：

   ```powershell
   cd api
   copy languages.extra.example.json languages.extra.json
   ```

2. 编辑 `languages.extra.json`，只保留你要的语言，键是 NLLB 代码，值是显示名：

   ```json
   {
     "bod_Tibt": "藏语",
     "mon_Cyrl": "Mongolian",
     "hau_Latn": "Hausa"
   }
   ```

3. 重启服务（`.\scripts\run.ps1`）。新语言随即生效，`GET /languages` 与翻译接口都会认它。

也可以用环境变量 `EXTRA_LANGUAGES` 指向别的路径（比如集中管理的语言表）。

### 3.2 重要前提：模型得真的支持这门语言

`languages.extra.json` 只是**注册语言名**，告诉模型"请翻译成 X 语"。模型本身必须学过这门
语言才能翻：

- **NLLB-200**（默认后端）：覆盖 200+ 语言，绝大多数注册即能用。
- **Hy-MT3**（`BACKEND=hymt3`）：覆盖 102 种语言。
- **Hy-MT1.5**（`BACKEND=hymt`）：覆盖约 37 种。

超出模型能力的语言，即使注册了也翻不出来（会退化为原文或乱译）。所以给网页端加语言前，
先确认所用后端支持它。

---

## 四、网页端：语音合成（TTS）扩展点

网页端的语音相关代码在 `api/tts.py`、`api/tts_*.py`、`api/voice_worker.py`、`api/melo_engine.py`。
这些是按模型逐个接入的，新增一种 TTS 音色通常意味着：

1. 把模型文件放到 `models/`（或 `.env` 指定的路径）。
2. 在对应 `tts_*.py` 里仿照现有引擎写一个加载 + 合成函数。
3. 在 `api/main.py` 的路由里挂上新的音色标识。

这一环目前**没有零代码入口**（不像翻译的 `languages.extra.json`）。如果你做了某个语言的
网页端 TTS 接入，非常欢迎直接提 PR（见第六节），我们会把它合并进主分支。

---

## 五、语音识别（ASR）扩展点

识别是门槛最高的一环，因为它需要**专门的声学模型**，不是配置能解决的。

**安卓端**（`android/app/.../asr/`）：
- 多语种走 **Whisper small int8**（sherpa-onnx），语言受 Whisper 训练集限制（不含维吾尔语）。
- 维吾尔语走**专用 XLS-R CTC 微调模型**（`asr/ug/ug_ctc.onnx` + `tokens.txt`）。
- 加一门新识别语言 = 准备该语言的 sherpa-onnx 兼容识别模型，放到 `files/asr/<代码>/`，
  并在识别引擎里注册。目前这一步需要改代码，尚无零代码入口。

**网页端**（`api/asr.py`、`api/asr_dolphin.py`、`api/asr_mms.py`）：
- 目前 Dolphin 引擎只注册支持中文（`SUPPORTED_LANGUAGES = {"zh", ...}`）。
- 加语言需要扩展对应引擎的支持集合并接入模型。

> 如果你训练了某地方言/少数民族语言的识别模型（尤其是 Whisper 覆盖不到的），
> 这是最有价值的贡献。请直接开 Issue 说明模型格式与来源，我们会协助接入（第六节）。

---

## 六、向仓库贡献你的语言资源

模型与音色包**体积大，不进 Git**。所以贡献分两部分：**注册信息进仓库，模型文件外挂**。

### 6.1 贡献流程

1. **先开 Issue**：在 [Issues](https://github.com/ubiquto/Polyglothz/issues) 说明你要加的语言、
   资源类型（TTS/MT/ASR）、模型来源与授权。我们会确认模型兼容性并给出接入建议。
2. **准备模型文件**：上传到 HuggingFace、网盘或 Release 附件，拿到可下载链接。
3. **提 PR**，内容包括（按资源类型）：
   - **TTS 音色**：一段 `voices.json` 注册片段 + 模型下载链接 + 目录结构说明；
     或直接给出 `piper_<代码>/` 目录的打包文件（放 Release）。
   - **网页端翻译**：向 `api/languages.extra.example.json` 增加你的语言条目（作为示例）。
   - **ASR/网页端 TTS**：接入代码 + 模型链接。
4. **审核与合并**：我们验证模型能正常加载、发音/翻译合理后合并，并在音色补充包
   （`dist/voice-pack`）里收录该语言。

### 6.2 规范要求

- **命名**：目录统一 `piper_<语言代码>` / `mms_<语言代码>`，语言代码用 BCP-47 简码
  （藏语 `bo`、蒙古语 `mn`、彝语 `ii`、壮语 `za` 等）。
- **格式**：TTS 用 sherpa-onnx 兼容的 VITS/Piper ONNX；识别用 sherpa-onnx 兼容模型。
- **授权**：模型必须允许再分发（MIT / CC-BY / Apache 等），并在 PR 里注明来源与许可证。
- **质量**：附一段示例音频或译文，方便审核听感/效果。

### 6.3 我们优先欢迎的语言

通用语言之外，尤其需要**方言与特色语言**：各地方言（粤语、闽南语、客家话、吴语等）、
少数民族语言（维吾尔语、藏语、蒙古语、哈萨克语、彝语、壮语等）。
这正是项目"按地区严谨区分语言资源"愿景的核心。

---

## 七、参考

- NLLB-200 语言代码表：<https://github.com/facebookresearch/flores/blob/main/flores200/README.md>
- Piper 音色库：<https://github.com/rhasspy/piper/blob/master/VOICES.md>
- sherpa-onnx 模型：<https://k2-fsa.github.io/sherpa/onnx/>
- 安卓端音色注册实现：`android/app/src/main/java/com/zzh/translator/tts/Speaker.kt`
- 网页端语言映射实现：`api/hymt3.py`、`api/hymt.py`、`api/lang_extra.py`

---

> 这份指南本身也欢迎改进。如果某一步不够清楚，开 Issue 或直接 PR 修改 `docs/contributing-languages.md`。
