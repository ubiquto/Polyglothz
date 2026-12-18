# 本地翻译器 · 使用说明

一个完全离线运行的翻译器：翻译、语音识别、语音合成、音色克隆全部在本机完成，文本和音频不出网。

适用机器：Windows 10/11 + NVIDIA 显卡（本项目在 RTX 4060 Laptop 8 GB / 16 GB 内存上调试通过）。

---

## 1. 三步开始用

1. 双击项目根目录的 **`Translator.bat`**
2. 等黑窗口提示 `Service is up`，浏览器会自动打开 `http://127.0.0.1:8000/ui/`
3. 第一次打开如果弹出"请输入 API 密钥"，把 `.env` 文件里 `API_SECRET_KEY=` 后面那串字符粘进去，点保存

之后每次使用，等 30–60 秒（模型要读进显卡）就能直接翻译。

> 密钥只存在浏览器本地，填一次就够。换浏览器或清理缓存后需要再填。

---

## 2. 界面怎么用

### 2.1 翻译

| 操作 | 说明 |
|---|---|
| 左侧输入框 | 输入或粘贴要翻译的文字，上限 5000 字 |
| 左侧顶部下拉 | 源语言。选「Auto-detect」自动判断语种 |
| 右侧顶部下拉 | 目标语言，共 109 种，括号外是本地语言名，`·` 后是英文名 |
| 中间 ↓↑ 按钮 | 一键对调源语言和目标语言 |
| 「翻译」按钮 | 开始翻译，`Ctrl + Enter` 同效 |
| 底部耗时 | 例如 `2369 ms`，是这一次的实际推理时间 |

输出框是只读的，可以选中复制，也可以点「复制」直接进剪贴板。

### 2.2 语音输入（说话 → 文字）

输入框右上角有两个字：

- **🎤 语音**：点开开始录音，说完再点一次结束，自动识别并填入输入框
- **音频**：上传一个音频文件（wav / mp3 / m4a / webm 等）代替录音

识别完按「翻译」走正常流程。也可以直接点「翻译」旁边的组合用法：识别 → 自动翻译。

支持的识别语种见第 3 节。**维吾尔语识别第一次使用要加载 3.86 GB 模型，约 40 秒**，之后每句 1–3 秒。

### 2.3 朗读（文字 → 声音）

右下角三个按钮：

| 按钮 | 作用 |
|---|---|
| **🎙 我的声音** | 默认开启并高亮。朗读时先把文字合成标准音，再实时换成你自己训练的音色 |
| **🔊 朗读** | 播放。文字会按句切分，逐句合成 |
| **复制** | 复制译文 |

- 点一下「🎙 我的声音」可以切成「🎙 原声」，再点切回来，选择会被浏览器记住
- 音高是预设好的：维吾尔语的女声由独立进程直接抬 +10 半音（见 2.6），哈萨克语 +3 半音（换成 Piper 男声后重新定的），中英文 0 半音
- 如果语音服务没启动，会**自动降级成原声**并提示，不会报错卡住
- **中文和英语已经不再依赖 Windows 的系统朗读**，改用离线 Piper 音色（22.05 kHz），所以手机上也能用。系统朗读只在 Piper 文件缺失时才作为兜底

### 2.4 音色与音质怎么调

「我的声音」这条链是：**离线合成标准音 → 换成你的音色**。两次都是合成，会叠加失真，所以音质上限由源头决定。

**哈萨克语已经换了源头**：原来的 MMS 合成音只有 16 kHz，能量大量堆在 300 Hz 以下，配上音色克隆就是"沙哑发闷"的底子，光靠调 EQ 救不回来。现在哈萨克语改用 **Piper（ISSAI KazakhTTS2，122 MB 单个 ONNX，6 个说话人）**，原生 22.05 kHz，音素化用 espeak-ng。**默认说话人是 3 号 Raya（女声，实测 231.8 Hz）**——`TTS_PIPER_KK_SPEAKER` 可换：`1` 是原来的 Iseke 男声（138.6 Hz），`2/4/5` 也都是女声候选。**维吾尔语女声试过两条路都没过验收，仍是 MMS 男声**，过程见下面的 2.6。

五句哈萨克语平均（同一套克隆参数）：

| 指标 | 旧 · MMS 源 | 新 · Piper 源 |
|---|---|---|
| 采样率 / 带宽 | 16 kHz（8 kHz 以上没有内容） | **22.05 kHz** |
| 0–300 Hz 低频堆积（克隆后） | 53.7% | 54.9% |
| 7–11 kHz 高频（克隆前） | **0.0%** | **1.5%** |
| 谐波噪声比（克隆后） | 0.425 | 0.336 |
| 1–4 kHz 可懂度区（克隆后） | 18.9% | 18.8% |

改观主要在两头：**带宽从 16 kHz 提到 22.05 kHz**（旧源高频是真的没有，不是被压掉），低频堆积略减。谐波噪声比反而更低——Piper 的发声带气声、周期性没那么强，这是真人声的正常特征，不是"更脏"。所以**这一项别当唯一标准，最后以你耳朵为准**。想听同一句话换源前后的差别，跑 `scripts\tts_piper_ab.py` 现场生成对比样本。

哈萨克语换源后可调旋钮（都在 `.env`）：

| 变量 | 默认 | 作用 |
|---|---|---|
| `TTS_KAZ_ENGINE` | `auto` | `piper` 强制用新源，`mms` 退回旧源（想 A/B 对比时用） |
| `TTS_PIPER_KK_SPEAKER` | `1` | 说话人编号 0–5，见下表 |
| `TTS_CLONE_PITCH_KK_PIPER` | 自动 | 换源后要移调的半音数。留空时按说话人自动取（0→-1，1→+3，2/3/4→-8，5→-6），手动填写会覆盖 |

Piper 模型里的六个说话人（`TTS_PIPER_KK_SPEAKER` 填左边的号）：

| 编号 | 原语料名 | 性别 | 基频 | 备注 |
|---|---|---|---|---|
| 0 | KazakhTTS2_M2 | 男 | ~134 Hz | 偏低沉 |
| **1** | **KazakhTTS_M1_Iseke** | **男** | **~110 Hz** | **默认，需 +3 半音** |
| 2 | KazakhTTS2_F3 | 女 | ~206 Hz | 需 -8 半音，跨度大 |
| 3 | KazakhTTS_F1_Raya | 女 | ~210 Hz | 需 -8 半音 |
| 4 | KazakhTTS2_F1 | 女 | ~206 Hz | 需 -8 半音 |
| 5 | KazakhTTS2_F2 | 女 | ~179 Hz | 需 -6 半音 |

音色克隆（RVC）那一段的旋钮全在 `api\voice_worker.py` 顶部的环境变量里：

| 变量 | 默认 | 作用 |
|---|---|---|
| `VOICE_INDEX_RATE` | `0.30` | 检索特征混合比例。调高更像原音色但颗粒感变重，调低更干净但音色偏淡 |
| `VOICE_PROTECT` | `0.33` | 保护清辅音的程度。调高保留更多源噪声（更沙），调低更平滑但可能糊 |
| `VOICE_EQ` | `1` | 校正 EQ 总开关，设 `0` 关掉 |
| `VOICE_EQ_RUMBLE_HZ` | `100` | 低频轰鸣切除点 |
| `VOICE_EQ_BODY_DB` | `-6` | 120–380 Hz 厚度衰减。**觉得闷就调更负（-8），觉得太薄就调到 -3** |
| `VOICE_EQ_LOWMID_DB` | `-3.5` | 400–900 Hz 空腔感衰减 |
| `VOICE_EQ_PRESENCE_DB` | `10` | 1.8–4.2 kHz 人声清晰度提升。觉得发尖降到 6–8 |
| `VOICE_EQ_AIR_DB` | `3.5` | 4.5–8 kHz 空气感提升 |
| `VOICE_EQ_LOWPASS_HZ` | `12000` | 高频上限。模型在 12 kHz 以上是"编"出来的 |
| `VOICE_F0_METHOD` | `rmvpe` | 音高提取算法，可改 `pm`（实测两者差别不大） |

试听样本不随仓库分发（体积大、且随时可重建）。想听同一句话换源前后的差别，
跑 `scripts\tts_piper_ab.py` 现场生成到 `docs\voice-tuning\`，再对比 `v4\kk.wav`（旧，MMS+克隆）
与 `piper-final\kk.wav`（新，Piper+克隆）。

改完变量要重启服务才生效：先跑 `scripts\stop-service.bat`，再双击 `Translator.bat`。

### 2.5 克隆引擎：RVC 还是 Seed-VC

这条链上真正决定"沙不沙"的不是 AR 合成音，而是最后那步换音色。2026-12-15 起默认换成 **Seed-VC（零样本，不用训练）**，RVC 那套仍然留在盘上，随时能切回。

**为什么换**：同一句话量三项，1–2 kHz 谱平坦度越低越干净（人耳对这段的粗糙最敏感）。

| 对象 | 1–2 kHz 平坦度 | 说明 |
|---|---|---|
| 你的训练素材 `voicestudio-Kaz.wav` | 0.535 | 素材本身不沙 |
| Piper 原声（未克隆） | 0.592 | 源也不沙 |
| RVC 克隆后 | 0.66–0.71 | 比它学的东西还粗糙 |
| Seed-VC 克隆后 | 0.64–0.66 | 明显回落到素材附近 |

RVC 那 0.66–0.71 不是参数没调对：`index_rate` 0/0.3/0.5 × `protect` 0.33/0.5 × EQ 开/关六组扫下来全在 0.653–0.670；再扫 −2…+6 半音，全在 0.631–0.690。这就是 200 轮 40k 模型在 24 kHz 素材上训练后的声码器底色，EQ 只能放大或掩盖，治不了。

**两者怎么选**：

| | RVC（`VOICE_ENGINE=rvc`） | Seed-VC（`VOICE_ENGINE=seedvc`，默认） |
|---|---|---|
| 音色来源 | 你 31 分钟素材训出来的 `user_ugkk.pth` | 20 秒参考音 `docs\voice-tuning\seedvc\ref_user.wav` |
| 干净度 | 1–2 kHz 0.66–0.71，偏沙 | 0.64–0.66 |
| 输出上限 | 48 kHz | **22.05 kHz**（高频空气感少一些） |
| 单句耗时 | 0.5–9 s | 2.5–7 s（9 秒长句约 3.3 s） |
| 显存 | 约 4.7 GB | 约 2.5 GB |
| 冷启动 | 约 20 s | **约 50 s** |
| 换音色要重训？ | 要（10–15 分钟录音 + 训练） | **不用**，换 20 秒参考音就行 |

**怎么切**（改 `.env` 后必须重启，两个引擎不能同时常驻，8 GB 显卡放不下）：

```ini
VOICE_ENGINE=seedvc          # 换成 rvc 即回到旧引擎
VOICE_EQ=0                   # rvc 时建议改回 1，那是给 RVC 声码器配的补偿 EQ
VOICE_SEEDVC_REF=docs\voice-tuning\seedvc\ref_user.wav
VOICE_SEEDVC_STEPS=30        # 20 更快但辅音略糙，50 更慢收益很小
```

改完先 `scripts\stop-service.bat`，再双击 `Translator.bat`。

**两个要记住的差别**：

- `TTS_CLONE_PITCH_KK_PIPER`（移调）对 Seed-VC **无效**。它照搬源音频的音高曲线，只换音色；所以现在哈语是你声音的音色 + Piper 那条 110 Hz 的语调。想改音高只能用 Piper 换说话人（`TTS_PIPER_KK_SPEAKER`）。
- 参考音质量直接决定结果。现在这段是 24 kHz 的 VoiceStudio 合成音，如果你觉得"像但还差点"，换一段真声 20 秒（手机安静环境录、一个麦克风、正常语速念满 20 秒）替换 `ref_user.wav` 即可，**不用重训**。

### 2.6 维吾尔语女声（已搁置，现在仍是男声）

维吾尔语现在**仍是 MMS 男声**（中位基频 120 Hz）。女声试过两条路，都没过验收：

1. **`anke01/qwen3-tts-uyghur`**（Qwen3-TTS 0.6B 微调，1.69 GB + 651 MB 语音分词器）：权重和依赖都装齐了，但输出是噪声——谱平坦度 0.47–0.65（正常语音约 0.06）、全程削顶、长句跑满 token 仍不出结束符，模型卡自报 Loss ~4.5。模型本身没训出来，换精度、换参数都救不回。
2. **Coqui VITS +10 半音**（把 120 Hz 男声抬到 204–218 Hz）：数值上是女声了，但**听感不像人声**，已否决。

**当前状态**：`.env` 里 `TTS_UG_ENGINE=mms`，`scripts\start-service.vbs` 里的 coqui 启动块已注释掉，服务启动不会再拉起那个进程。代码都留着（`scripts\coqui_ug_worker.py`、`api\tts.py` 的 `coqui` 分支、`models\coqui-ug\`、`.venv-coqui`），以后要重试只要把 `.env` 改回 `auto` 并取消注释即可。

**结论**：维语女声要真正可用，得有一个**用真实维语女声数据训练的模型**，不是靠变调凑。这件事留到你后期补录音/找素材时再做。

### 2.7 其它

- **清空**：一键清掉输入、输出、提示
- 右上角徽章：`CUDA` 表示在用显卡，`离线运行` 表示离线模式生效，`密钥已设置` 表示密钥就绪
- 右上角 `EN / 中`：切换界面语言

---

## 3. 各语言能力对照

四种能力覆盖范围不一样，用之前先对一下：

| 语言 | 翻译 | 语音识别 | 朗读 | 我的声音 |
|---|---|---|---|---|
| 维吾尔语 | ✅ | ✅（MMS-1B，纯 CPU） | ✅（MMS，男声） | ✅ |
| 哈萨克语 | ✅ | ✅（Whisper） | ✅（Piper-ISSAI，默认 Raya 女声） | ✅（+3 半音） |
| 中文 | ✅ | ✅（Dolphin，最快） | ✅（Piper huayan，女声，22.05 kHz） | ❌ 自动用原声 |
| 英语 | ✅ | ✅（Whisper） | ✅（Piper lessac-high，女声，22.05 kHz） | ❌ 自动用原声 |
| 韩语 | ✅ | ✅（Whisper） | ✅（MeloTTS，44.1 kHz，女声） | ❌ 自动用原声 |
| 日语 | ✅ | ✅（Whisper） | ✅（MeloTTS，44.1 kHz，女声） | ❌ 自动用原声 |
| 其余 103 种 | ✅ | ✅（Whisper，99 种码） | **其中 69 种已装好**，共 73/109 | ❌ |

说明：

- **翻译**共 109 种语言可选，主力模型 Hy-MT3-1.8B 实际支持其中 74 种，中/英/维/哈表现最好；`/languages` 接口会返回 `unsupported` 列表，列出另外 35 种模型覆盖不到的语言
- **Whisper 语言码表里没有 `ug`**，所以维吾尔语识别必须走 MMS，这也是它慢的原因
- **朗读现在是五引擎，全部离线**：Piper 31 种（音质最好、22.05 kHz）+ MMS 40 种（16 kHz，音色平但能听）+ MeloTTS 韩语/日语（原生文字输入，44.1 kHz，女声）+ Windows 系统语音（系统装了几种就用几种），合并覆盖 **73/109**。Piper 和 MMS 都不依赖 Windows，手机端可以复用同一套 ONNX/safetensors
- **哈萨克语默认女声**：Piper 第 3 号说话人 Raya（231.8 Hz），`TTS_PIPER_KK_SPEAKER=1` 可切回 Iseke 男声。维吾尔语的女声尝试见 2.6，目前仍是男声
- **Windows 系统语音是自动的兜底**：只要在「设置 → 时间和语言 → 语音」里装过某种语言的语音包，`/speak` 就会自动认出来并用它朗读，不需要改代码。现在本机只有中文和英文两种系统语音（`/health` 的 `sapi_languages` 能看到）
- **韩语已经换成 MeloTTS**：MMS 韩语模型是拿 uroman 拉丁转写训练的，无论怎么转写都带着口音，已否决。现在 `ko` 走 MeloTTS（`models\melo-ko` 权重 + `models\bert-kor` 前端模型），直接读韩文、44.1 kHz、女声，`/health` 的 `melo_languages` 能看到。想换说话人：`TTS_MELO_KO_SPEAKER=1..5`（1–5 也都是女声，214–240 Hz）
- **加一种语言的朗读，不需要改代码**：
  - 有 Piper 音色：把 ONNX 放进 `models\piper-<语言码>\`，重启即生效
    ```powershell
    .\.venv\Scripts\python.exe scripts\fetch_piper_voice.py ru/ru_RU/denis/medium models\piper-ru
    ```
  - Piper 没有的语种：放进 `models\mms-tts-<三字码>\`（`model.safetensors` + `config.json` + `vocab.json`），一条命令下载并完成：
    ```powershell
    .\.venv\Scripts\python.exe scripts\fetch_mms_voice.py rus models\mms-tts-rus
    ```
  - 批量补齐：`scripts\fetch_all_piper.py`（Piper 全量）、`scripts\fetch_all_mms.py`（MMS 全量，自动跳过已有 Piper 的语种）
- **还能加什么、缺什么，一条命令看**：`scripts\tts_coverage_now.py` 直接问 `/speak` 同一套逻辑，输出「语言 → 引擎」并写 `docs\tts-coverage.json`
- **目前完全没有离线语音的 36 种**（`scripts\tts_coverage_now.py` 会实时列出）：乌兹别克语、斯洛伐克语、塞尔维亚语、克罗地亚语、波斯尼亚语、马其顿语、白俄罗斯语、格鲁吉亚语、爱沙尼亚语、巴斯克语、南非荷兰语、阿塞拜疆语、亚齐语、阿斯图里亚斯语、阿瓦德语、博杰普尔语、中库尔德语、迪尤拉语、世界语、加利西亚语、瓜拉尼语、伊博语、爱尔兰语、爪哇语、卢森堡语、马耳他语、曼尼普尔语、北索托语、尼扬贾语、普什图语、苏格兰盖尔语、信德语、僧伽罗语、沃洛夫语、祖鲁语、阿姆哈拉语。原因分三类：① 镜像（唯一可用的大文件通道）里没有这些音色文件；② Piper 根本没收录该语种（乌兹别克语）；③ 阿姆哈拉语的 MMS 版要求先把文字转写成拉丁字母，本机做不到
- **日语已经可用**：Piper 没有日语、镜像也没有 `mms-tts-jpn`，Windows 语音包在三个网络下都装不下来。现在和韩语同一套 MeloTTS 方案（`models\melo-ja` + `models\bert-ja`），直接读假名/汉字、44.1 kHz、女声，`/health` 的 `melo_languages` 里能看到 `ja`。想换说话人：`TTS_MELO_JA_SPEAKER=0..5`
- **「我的声音」只覆盖维吾尔语和哈萨克语**。你的音色模型只用这两种语言的素材训练（共 31 分钟），让它念中文或英语时没有对应音素，输出会变成电流般的嘶哑噪声，所以中英文会自动退回 Piper 原声，界面上会明确提示。要突破这个限制，得补 10–15 分钟的中英文素材重训一个多语模型

---

## 4. 服务管理

### 4.1 启动

| 方式 | 做什么 |
|---|---|
| 双击 `Translator.bat` | 检查服务 → 没起就启动 → 打开界面（日常推荐） |
| 双击 `scripts\start-service.vbs` | 只启动服务，不开浏览器。无窗口，后台常驻 |
| 命令行 `.\scripts\run.ps1` | 前台启动翻译服务，报错会直接打屏（排查问题用） |

`start-service.vbs` 会同时拉起两个进程：

1. **翻译服务**（端口 8000）：翻译、识别、朗读
2. **语音服务**（端口 8011）：音色克隆，约 20 秒加载完成

### 4.2 停止

双击 `scripts\stop-service.bat`。

它会精确停掉两件事：占用 8000 端口的进程，以及命令行里带本项目路径的 Python 进程（语音服务因此在内）。不会误伤其它软件的 uvicorn。

### 4.3 确认是否正常

浏览器打开 `http://127.0.0.1:8000/health`，重点看几个字段：

```json
{
  "status": "ok",
  "model_loaded": true,
  "device": "cuda",
  "backend": "hymt3",
  "tts_available": true,
  "asr_available": true,
  "voice_clone": true,          // true = 音色服务就绪
  "voice_clone_url": "http://127.0.0.1:8011"
}
```

- `voice_clone: false` → 语音服务没起来，朗读会退回原声
- `model_loaded: false` → 模型还在加载，等 30 秒再刷

只想知道音色服务状态，可以单独看 `http://127.0.0.1:8011/health`。

### 4.4 端口

| 端口 | 服务 |
|---|---|
| 8000 | 翻译主服务（网页 / API） |
| 8011 | 音色服务（仅本机可见） |

两个端口都只绑定 `127.0.0.1`，局域网内其它设备访问不到。

---

## 5. 命令行 / API 用法

密钥在 `.env` 的 `API_SECRET_KEY`，下面的示例用 `$KEY` 占位。

### 5.1 翻译

```powershell
$KEY = "你的密钥"
curl.exe -s -X POST "http://127.0.0.1:8000/translate" `
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" `
  --data-binary "@body.json"
```

`body.json`（**必须存成 UTF-8 无 BOM**，中文才不会乱码）：

```json
{"text":"我今天吃了一碗抓饭和五个烤包子。","target_lang":"ug"}
```

返回：

```json
{"translated_text":"بۈگۈن مەن بىر قاچا پولۇ ۋە بەش سامسا يېدىم.","target_lang":"ug"}
```

指定源语言可以省掉自动检测的时间，加 `"source_lang":"zh"`。

### 5.2 朗读（含音色克隆）

```powershell
curl.exe -s -o out.wav -X POST "http://127.0.0.1:8000/speak" `
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" `
  --data-binary "@speak.json"
```

```json
{"text":"بۈگۈن مەن بىر قاچا پولۇ ۋە بەش سامسا يېدىم.","language":"ug","voice":"clone"}
```

- `voice` 填 `clone` 用你的音色，留空或删掉用原声
- `voice=clone` 只对 `ug` / `kk` 生效；填 `zh` / `en` 时会返回 Piper 原声，并在响应头标记跳过原因。**维语原声是 MMS 男声（16 kHz），哈萨克语原声是 Piper Raya 女声（22.05 kHz）**
- 直接拿 `.wav` 保存：`ug` / `kk` 带克隆时是 48 kHz / 24 bit；`zh` / `en` 和一切原声是 Piper 的 22.05 kHz（系统朗读兜底时也是 22.05 kHz）；维语原声是 MMS 的 16 kHz

响应头里有诊断信息：

| 头 | 含义 |
|---|---|
| `X-TTS-Engine` | `piper+seedvc` / `mms+seedvc` 表示走了音色转换（`+seedvc` 会随引擎变成 `+rvc`）；`piper` / `mms` 是原声 |
| `X-TTS-Voice` | `user-clone` 表示用的你的音色；SAPI 名字表示原声 |
| `X-TTS-Clone-Ok` | `1` 换声成功，`0` 用了原声 |
| `X-TTS-Clone-Skipped` | 有值（如 `en`）表示该语言没有你的音色模型，主动跳过了 |
| `X-TTS-Duration` | 音频时长（秒） |
| `X-TTS-Clone-Ms` | 换声耗时（毫秒） |

### 5.3 语音识别

```powershell
curl.exe -s -X POST "http://127.0.0.1:8000/transcribe" `
  -H "X-API-Key: $KEY" `
  -F "file=@E:\audio\test.wav" -F "language=ug"
```

`language` 可留空让引擎自动判断（维吾尔语必须显式写 `ug`）。

---

## 6. 性能与资源占用

在 RTX 4060 Laptop（8 GB 显存）/ 16 GB 内存 / i7-12650H 上实测：

| 项目 | 数值 |
|---|---|
| 翻译一句话 | 1.7–3.0 秒 |
| 朗读一句话（原声） | 1.5–3.5 秒（首次含模型加载） |
| 朗读一句话（我的声音，RVC） | 在原声基础上 +0.5–6 秒 |
| 朗读一句话（我的声音，Seed-VC） | 在原声基础上 +2.5–7 秒 |
| 中文识别 | 约 1 秒/10 秒音频 |
| 维吾尔语识别 | 1–3 秒/句（首次加载 40 秒） |
| 翻译服务内存 / 显存 | 约 0.6 GB / 3.3 GB |
| 音色服务内存 / 显存（Seed-VC） | 约 2.0 GB / 约 2.5 GB |
| 音色服务内存 / 显存（RVC） | 约 2.0 GB / 约 4.7 GB |

显存吃紧时（例如同时开了游戏或其它 AI 工具），建议点一下「🎙 我的声音」切成原声，把这部分让出来。**RVC 和 Seed-VC 不能同时挂载**，切换靠 `.env` 的 `VOICE_ENGINE` + 重启；Seed-VC 冷启动约 50 秒，比 RVC 慢一倍。

---

## 7. 术语表：专有名词翻错怎么办

翻译模型对新疆本地食物、地名、校名这类词常常瞎编。解决办法是加词条，位置：

```
models/glossary.json
```

结构是「目标语言 → {中文原词: 目标语言写法}」：

```json
{
  "uig_Arab": {
    "抓饭": "پولۇ",
    "烤包子": "سامسا",
    "拌面": "لەڭمەن"
  },
  "zho_Hans": {
    "پولۇ": "抓饭"
  }
}
```

- `uig_Arab` = 译成维吾尔语时生效，`zho_Hans` = 译成中文，`eng_Latn` = 译成英语
- 词条是**注入到提示词**里让模型参考，不是硬替换，所以长句仍然可能走样
- **改完必须重启服务**（`stop-service.bat` → `Translator.bat`）才生效
- 文件顶部已有 47 条维语词条，可以先照着加

---

## 8. 常见问题

**Q：浏览器打不开 8000 端口 / 提示无法连接**
服务没起来或还在加载。先看 `http://127.0.0.1:8000/health`，不通就重跑 `Translator.bat`；一直不通看项目根目录的 `server.err.log`。

**Q：朗读出来是机器音，不是我的声音**
`http://127.0.0.1:8011/health` 里 `ready` 是不是 `false`。是的话说明音色服务没起——重跑 `scripts\start-voice.vbs`，等 20 秒。也可能是界面上「🎙 我的声音」被切成「原声」了。

**Q：报错 `CUDA out of memory`**
显存不够。关掉占显存的程序，或把「我的声音」切成原声；也可以在 `.env` 里把 `DEVICE=cuda` 改成 `DEVICE=cpu`（会慢很多，但能跑）。

**Q：录音没反应 / 拿不到麦克风**
浏览器要麦克风权限。用 `http://127.0.0.1` 访问是允许的，别用 `file://` 打开页面。也可以在输入框点「音频」直接上传文件绕过麦克风。

**Q：识别出来是乱码或语种判断错**
维吾尔语必须显式选 `ug`，别依赖自动判断（Whisper 语言表里没有维语）。中文短句自动判断偶尔会猜成别的语言。

**Q：改完 `.env` 或术语表没效果**
两者都只在服务启动时读一次。必须重启服务。

**Q：磁盘占用怎么这么大**
模型是离线前提，必须落盘：翻译模型 3.35 GB、维语识别 3.86 GB、Whisper 约 3 GB、音色模型 53 MB。删掉哪个对应能力就没了。

---

## 9. 文件位置速查

| 想改什么 | 去哪 |
|---|---|
| 端口、模型、设备、引擎开关 | `.env` |
| 密钥 | `.env` 的 `API_SECRET_KEY` |
| 专有名词翻译 | `models/glossary.json` |
| 界面文字 / 按钮 | `api/static/index.html` |
| 翻译接口 | `api/main.py` |
| 朗读逻辑 | `api/tts.py` |
| 哈萨克语音源（Piper） | `models\piper-kk\`（`kk_KZ-issai-high.onnx` + `.onnx.json`），开关在 `.env` 的 `TTS_KAZ_ENGINE` / `TTS_PIPER_KK_SPEAKER` |
| 中文语音源（Piper） | `models\piper-zh\`（`zh_CN-huayan-medium.onnx`，60 MB，女声） |
| 英语语音源（Piper） | `models\piper-en\`（`en_US-lessac-high.onnx`，109 MB，女声） |
| 再加一种语言的声音 | `scripts\fetch_piper_voice.py <lang/REGION/name/quality> models\piper-<code>`，放好后重启即可，不用改代码 |
| 其它 Piper 音色目录 | `models\piper-<语言码>\`，当前 30 种（de/fr/es/it/pt/nl/sv/da/fi/el/ru? 等，以 `docs\voice-manifest.json` 为准） |
| MMS 音色目录 | `models\mms-tts-<三字码>\`，当前 40 种（rus/pol/tur/tha/vie/kor? …），清单见 `docs\voice-manifest-mms.json` |
| 单个 MMS 音色下载 | `scripts\fetch_mms_voice.py <三字码> models\mms-tts-<三字码>`（HF 目录取 oid → 镜像 LFS → 8 MB 分段） |
| 批量下载 | `scripts\fetch_all_piper.py`（Piper，可 `--jobs`）、`scripts\fetch_all_mms.py`（MMS，自动跳过已有 Piper 的语种） |
| 实测覆盖统计 | `scripts\tts_coverage_now.py` → `docs\tts-coverage.json`（语言 → 引擎，逐条问 `/speak` 的同一逻辑） |
| 看有哪些声音可选 | `scripts\tts_coverage.py`（读 `%TEMP%\tr_voices.json`，列出 64 种语言的最佳 Piper 音色与体积） |
| 镜像里到底有没有 | `scripts\probe_mms_voices.py`、`probe_mms_voices2.py`（探仓库是否存在）、`scripts\retry_piper_exhaustive.py`（把某语言的全部 Piper 候选逐个试一遍） |
| 多语言朗读自检 | `scripts\tts_multilang_check.py`（直接调模块）、`scripts\tts_speak_lang_check.py`（中英维哈走 `/speak`）、`scripts\tts_new_langs_check.py`（新增语种走 `/speak`） |
| 音色服务 | `api/voice_worker.py`（两个引擎的分发器） |
| 维吾尔语女声服务（已搁置） | `scripts/coqui_ug_worker.py`（`models\coqui-ug` + `+10` 半音；`TTS_UG_ENGINE=mms` 时不起作用） |
| Seed-VC 引擎封装 | `api/seedvc_engine.py`（常驻加载，参考音 `docs\voice-tuning\seedvc\ref_user.wav`） |
| Seed-VC 权重（离线） | `third_party\seed-vc-main\checkpoints\`（DiT 420 MB + BigVGAN 428 MB + whisper-small 922 MB） |
| 引擎切换 | `.env` 的 `VOICE_ENGINE`（`seedvc` 默认 / `rvc` 旧引擎），改完要重启 |
| 沙哑诊断脚本 | `scripts\tts_rasp_diag.py`（谱平坦度/抖动/静音段 SNR）、`scripts\tts_rvc_sweep.py`（RVC 参数六组扫描）、`scripts\tts_rvc_pitch_test.py`（移调扫描） |
| 启动 / 停止 | `Translator.bat`、`scripts\start-service.vbs`、`scripts\stop-service.bat` |
| 训练好的音色 | `E:\VioceStudio\rvc\Retrieval-based-Voice-Conversion-WebUI\assets\weights\user_ugkk.pth` |
| 训练流水线脚本 | `E:\VioceStudio\rvc\run_user_train_only.ps1`、`run_user_resume.ps1` |
| 朗读稿（补录音用） | `docs\voice-script-ug-plain.txt`、`docs\voice-script-kk-plain.txt` |
| 音色效果试听样本 | 不随仓库分发，用 `scripts\tts_piper_ab.py` / `scripts\tts_compare_sources.py` 现场生成到 `docs\voice-tuning\` |
| 换源 A/B 脚本 | `scripts\tts_piper_ab.py`（渲染全部说话人 + 克隆 + 指标）、`scripts\tts_piper_probe.py`（只出原声）、`scripts\tts_piper_smoke.py`（直接调模块自检） |

---

## 10. 已知限制

1. **中文 → 维吾尔语的长句仍然会出错。** 1.8B 模型在这个方向偏弱，术语表只能救具体名词，救不了句法。短句（一句一个意思）明显更可靠。
2. **维吾尔语识别走 CPU**，因为 MMS-1B 的显卡路径在这套环境里跑不起来（fp16 精度问题）。所以它比中文识别慢。
3. **Seed-VC 的天花板是 22.05 kHz**（RVC 是 48 kHz）。换来的是干净：RVC 那条链的 1–2 kHz 粗糙度是声码器底色，参数扫描六组都改不动，才换成 Seed-VC。想两头都要，只能等你录 10–15 分钟真声重训 RVC。
4. **「我的声音」念中文或英语会失效。** 训练素材只有维吾尔语和哈萨克语，模型没见过中文/英语的音素，硬转出来就是电流般的嘶哑噪声。现在的做法是这两种语言自动退回 Piper 原声并提示，而不是给你一段噪声。
5. **维吾尔语仍是男声。** 女声试过 Qwen3-TTS 微调（模型损坏，输出噪声）和 Coqui VITS +10 半音（数值是女声但听感不像人声），都没过验收，已在 2.6 记录。要真女声只能等一个用维语女声数据训练过的模型。
6. **Piper 哈萨克语的音素化依赖 espeak-ng**，随 `piper-tts` 一起装在项目虚拟环境里，不依赖系统安装。`models\piper-kk\` 里缺任一文件时，`TTS_KAZ_ENGINE=auto` 会自动退回 MMS，不会报错。
7. **Piper 的韵律跟 MMS 不一样。** 换了源头，"念台词的人"变了，句子的停顿、语速、重音会跟着新音源走；音色仍是你的，但说话习惯会有能听出来的差别。音高也重新标定过（+3 半音），原来的 0 半音是相对 MMS 定的。
8. **音色只有一个人**。哈语和维语共用一个模型，所以两种语言是同一个嗓子，但发音习惯来自各自的合成素材。
9. **没有联网能力**。`OFFLINE=1` 时会强制本地权重，缺文件直接报错而不是偷偷下载。
10. **仅本机可用**。两个服务都绑 `127.0.0.1`，手机或其它电脑访问不到；要多端使用需要另外改绑定地址并处理跨域。
11. **朗读覆盖 73/109，不是全部。** Piper 31 种 + MMS 40 种 + MeloTTS 2 种（韩语、日语）+ Windows 系统语音（本机只有中英）。还差的 36 种里有乌兹别克语、斯洛伐克语、塞尔维亚语这类你可能想用的。缺的原因是下载通道：GitHub 和 HuggingFace 的 CDN 在这台机器上不通，唯一可用的大文件通道是 gitcode 镜像，而镜像里恰好没有这些模型文件（`fetch_piper_voice.py` 对它们全部返回 404，已用 `retry_piper_exhaustive.py` 逐个候选试过）。镜像补齐或换到能直连 HF 的网络后，重跑两个 `fetch_all_*` 脚本即可自动接上，不需要改代码。
12. **MMS 那 40 种是 16 kHz**，音色比 Piper 平，也比不过你的克隆嗓音。它是"有声音可用"的兜底，不是同等音质。觉得哪句难听，随时可以换回 Piper 的同类语种或自建模型。
13. **韩语、日语走 MeloTTS**，直接吃原文（韩文/日文假名汉字），44.1 kHz 女声。想让某个语种「看起来没问题但听着别扭」的情况避免复发，优先在 `/health` 看 `engine` 字段：`melo` 才是原生模型，`mms` 只是兜底。
14. **MeloTTS 两套模型各占约 0.65 GB 磁盘、加载后各约 1.2 GB 显存**。8 GB 卡同时加载韩语+日语+Seed-VC 会紧张，服务已按需懒加载（先请求哪种才加载哪种）。
15. **中文/英语现在只有女声**。装的是 huayan（女）和 lessac（女）。想要男声就下载 `zh/zh_CN/chaowen/medium` 或 `en/en_US/ryan/high` 到同一个文件夹，**并删掉原来的 .onnx 和 .onnx.json**（同一文件夹里同时存在两个时，会优先用 huayan / lessac），再重启服务。
