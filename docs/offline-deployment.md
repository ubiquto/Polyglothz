# 离线部署与语音扩展说明

本目录是在 `israfeelmasum/ai-nllb-translator` 基础上改造后的本地版本，目标是：
**断网可用、本地 GPU 推理、长文不被截断、语音识别接口已留好（依赖未装，装上即可用）。**

安装位置：`E:\AAAGithubsource\Translator`

---

## 1. 这套东西现在是什么

| 项 | 值 |
|---|---|
| 服务 | FastAPI + uvicorn，端口 8000 |
| 翻译模型 | 默认 `tencent/Hy-MT3-1.8B`，本地快照 `models\Hy-MT3-1.8B`（3.34 GB）；备用 `facebook/nllb-200-distilled-1.3B` / `600M` |
| 推理后端 | PyTorch 2.6.0+cu124 + transformers 5.20 + RTX 4060 Laptop 8 GB（bf16，模型加载约 20 秒） |
| Python | 项目内 `.venv`（3.10） |
| 语种 | Hy-MT3 覆盖 102 种（含维吾尔语、藏语、蒙古语）；NLLB 备用有 109 个具名映射，**任意→任意直接翻，不经英语中转** |
| 术语表 | `models\glossary.json`，按目标语言分组，注入 Hy-MT3 提示词 |
| 语音 | `api/asr.py` + `/transcribe`、`/transcribe-translate` 已写好；未装依赖时返回 503 并提示安装命令 |
| 许可 | 代码 MIT；Hy-MT3 权重 Apache-2.0；NLLB 权重 CC-BY-NC 4.0（**商用需避开**） |

---

## 2. 启动与调用

```powershell
cd E:\AAAGithubsource\Translator
.\scripts\run.ps1                  # 默认 127.0.0.1:8000
.\scripts\run.ps1 -Port 8080 -Reload
```

打开 **<http://127.0.0.1:8000/ui>** 就是自带的翻译界面：左边输入、右边译文，支持 Ctrl+Enter 翻译、交换语言、一键复制、字数上限提示。第一次用点右上角 🔑 把密钥贴进去（只存在浏览器 localStorage，不上传）。宽屏是左右双栏，窄屏自动上下堆叠，右上角 `EN` 可以切换界面语言。

<http://127.0.0.1:8000/docs> 是 Swagger，用来调试接口；`/health` 不需要密钥，能立刻告诉你模型是否加载、用的哪张卡、语音是否可用。

调用（密钥在 `.env` 的 `API_SECRET_KEY`）：

```powershell
$key = (Select-String -Path .env -Pattern '^API_SECRET_KEY=').Line -replace '^API_SECRET_KEY=',''

Invoke-RestMethod -Uri http://127.0.0.1:8000/translate -Method Post `
  -Headers @{ 'X-API-Key' = $key } -ContentType 'application/json' `
  -Body '{"text":"伊犁师范大学的毕业设计答辩在六月。","target_lang":"english"}'
```

目标语言可以写名字（`english` / `japanese`）也可以写 ISO 码（`en` / `ja` / `zh`）。`zh` 默认给简体。NLLB 码本身也认，例如维吾尔语的三种写法 `uyghur`、`ug`、`uig_Arab` 等价（大小写不敏感）。

### 语言覆盖

模型是 NLLB-200，权重层面支持 200 种语言；本项目把其中 **109 种**做成了可读的名字映射（`api/langs.py` 的 `NAME_TO_CODE`），网页下拉默认列 20 种常用语言，配上密钥后自动扩成完整的 109 项。

其中包含一些容易被漏掉的语种，例如 **维吾尔语（`uig_Arab`）**、藏语（`bod_Tibt`）、哈萨克语、乌兹别克语、南非荷兰语等。维吾尔语实测四向可用：

| 方向 | 输入 | 输出 |
| --- | --- | --- |
| 中→维 | 今天天气很好，我们下午去河边走走。 | بۈگۈن ھاۋا ياخشى، چۈشتىن كېيىن دەريا بويىغا يۈرۈشكە بارىمىز. |
| 中→维 | 伊犁师范大学的毕业设计答辩安排在六月。 | ئىيۇن ئوقۇتقۇچىلار ئۇنىۋېرسىتېتىنىڭ پۈتتۈرۈلۈش لايىھەسىنىڭ جاۋابى 6-ئايدا تەييارلىنىدۇ. |
| 维→中 | ياخشىمۇسىز | 你好吗? |
| 英→维 | The meeting starts at nine tomorrow morning. | يىغىن ئەتە ئەتىگەندە سائەت توققۇزدا باشلىنىدۇ. |

维吾尔文用的也是阿拉伯字母，所以顺带做了两件事：`uig_Arab` 已加入 `RTL_LANGUAGES`（生成参数按 RTL 调），网页译文框在目标语言为 RTL 时会自动右对齐。

自检脚本（服务起好后再跑）：

```powershell
.\.venv\Scripts\python.exe scripts\api_smoke.py          # 14 项端点检查
.\.venv\Scripts\python.exe scripts\smoke_test.py         # 只测模型本身，不需要起服务
```

---

## 3. 离线是怎么保证的

四道闸，缺一不可：

1. **本地快照优先**：`MODEL_PATH` 指向 `models\nllb-200-distilled-600M`，目录里有权重就直接从磁盘加载。
2. **`local_files_only=True`**：模型加载时禁止访问 Hub。
3. **`HF_HUB_OFFLINE=1` / `TRANSFORMERS_OFFLINE=1`**：由 `scripts\run.ps1` 自动设置，任何缺失文件都会**抛错而不是偷偷下载**。
4. **`OFFLINE=1`**：本地没有权重时直接给出明确报错和修复命令。

**实测**：把 `HF_ENDPOINT` 指到一个死端口（`http://127.0.0.1:9`）后启动，`/translate` 依然 200 正常返回，`scripts\api_smoke.py` 14 项全过 —— 说明运行期没有任何网络依赖。

首次准备（只需联网一次，已经做完，重装时可复用）：

```powershell
.\scripts\fetch_assets.ps1
```

`fetch_assets.ps1` 会做两件事：从 `download.pytorch.org` 拉 CUDA 版 torch 轮子（断点续传，存到 `.wheels\`），从 `hf-mirror.com` 拉 NLLB 快照（存到 `models\`）。已完成的文件自动跳过。

> `.wheels\torch-2.6.0+cu124-cp310-cp310-win_amd64.whl` 占 2.4 GB，留着可以离线重装 torch；不需要就删掉，不影响服务运行。

---

## 4. 相对原项目改了什么

| 原项目的问题 | 现在的做法 |
|---|---|
| `MODEL_NAME` 写死在代码里，README 说的 env 不生效 | 全部走 `api/config.py` + `.env`（模型、设备、切块、上限、CORS） |
| 长文本被静默截断（输入 1024 token / 输出 400 token） | `api/chunking.py` 按句子切块，逐块翻译再拼回；超 `MAX_INPUT_CHARS` 返回 **413** |
| `async def` 里同步跑 `generate`，并发即串行 | 推理放进 `run_in_threadpool`，事件循环不再被堵死 |
| 超限报错被端点兜底 `except` 吞成 500 | 先 `except HTTPException: raise`，状态码原样透给客户端 |
| 缺 `.env` 时用 `your-secret-key-here-change-in-production` 启动 | 密钥缺失或等于占位符时**拒绝启动**；比对改成 `hmac.compare_digest` |
| 无效密钥会把前 10 位打进日志 | 只记录"有一次无效尝试" |
| `CORS` 写死 `allow_origins=["*"]` + `allow_credentials=True` | 由 `CORS_ORIGINS` 控制 |
| compose 里缓存卷挂在一个只跑 `tail -f /dev/null` 的空转容器上，api 容器反而没缓存 | 删掉空转服务，`./models` 只读挂进 api |
| `gpus: all` 只给了空转容器，真正推理的 api 容器退回 CPU | `gpus: all` 移到 api 服务上 |
| `requirements.txt` 里有 `fasttext`（代码从未 import，Windows 上要编译） | 移出运行时依赖 |
| 每次生成都刷一条 `max_new_tokens` 与 `max_length` 冲突警告 | 加载后把 `generation_config.max_length` 置空，只由 `max_new_tokens` 控制 |
| 没有健康检查 | `/health` 免密钥，返回设备、模型来源、离线标志、语音可用性 |

改动后的端点清单：原有 `/`、`/languages`、`/translate`、`/translate-to/{lang}`、`/detect-language`、`/detect-language-iso`、Google v2/v3 兼容层全部保留，新增 `/health`、`/transcribe`、`/transcribe-translate`。

---

## 5. 已知限制（别指望它做到的事）

- **语言识别仍是字符集启发式**：`api/langid.py` 的 `detect` 靠 Unicode 码点 + 变音符计数。实测中文、日文、阿拉伯文都能判对，但**没有变音符的法语/西班牙语会被判成英语**（`Bonjour, je m'appelle Pierre...` → `eng_Latn`）。阿拉伯字母被阿拉伯语、波斯语、乌尔都语、维吾尔语共用，这里只用维吾尔语特有字母（`ۇ ۈ ۆ ې ە ۋ ڭ`）占比 ≥5% 来把它从 `ara_Arab` 里分出来，所以纯波斯语和乌尔都语仍会被报成 `ara_Arab`（翻译本身走显式指定源语言，不受影响）。要真正解决，把这个函数换成 `lingua-py` 或 fastText `lid.176` —— 只是换一个函数体，替换成本很低。
- **翻译质量是 1.8B 翻译模型的水平**：维吾尔语↔中英的常见句已经可用，但**词表外的专名、方言词、口语缩写仍会错**（例如"食堂"→تۇزاق），靠 `models\glossary.json` 逐条补。中→维方向对长句的从句关系也会走样。想更好见 7.6 的升级路径。
- **单进程**：uvicorn 默认单 worker，GPU 上并发请求会排队。
- **Google SDK 只是形状兼容**：官方 SDK 发 `Authorization: Bearer`，这里要 `X-API-Key`，真接 SDK 得改拦截器。
- **没有容器化**：服务按 Windows 本地部署写的（`scripts\run.ps1`、`Translator.bat`、`start-service.vbs`），仓库不带 Docker 配置。要搬到 Linux，装好 CUDA 驱动和 `api/requirements.txt` 后直接 `uvicorn main:app` 即可，但这条路没验证过。

---

## 6. 语音识别：接口已经在代码里，只差装依赖

### 6.1 现状

- `api/asr.py`：懒加载 `faster-whisper` 的 `WhisperModel`，暴露 `transcribe(bytes) -> {text, segments, language, duration}`。
  模型默认从 `models\faster-whisper-small` 读本地快照，可用 `ASR_MODEL_PATH` 改；计算精度 `ASR_COMPUTE_TYPE`（GPU 默认 `float16`，CPU 默认 `int8`）。
- `api/routes_speech.py`：`POST /transcribe`（音频→文字）、`POST /transcribe-translate`（音频→直接给译文，内部复用 `engines.translate` 的分句翻译）。
- 依赖没装时，这两个端点返回 **503** 和安装命令，文本翻译完全不受影响（已实测）。
- `/health` 里能看到 `asr_available` / `asr_model_on_disk`。

### 6.2 要真正用起来，三步

```powershell
# 1. 装依赖（约 300 MB）
.\.venv\Scripts\python.exe -m pip install -r api\requirements-asr.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 2. 下一次模型（推荐 small；4060 上 medium 也行，large-v3 延迟明显）
.\.venv\Scripts\python.exe -c "from faster_whisper import download_model; download_model('small', output_dir='models/faster-whisper-small')"
# 拉不动就加镜像：$env:HF_ENDPOINT='https://hf-mirror.com'

# 3. 确认系统里有 ffmpeg（音频解码要用）
winget install Gyan.FFmpeg
```

然后重启服务，`/health` 的 `asr_available` 变 true 即可：

```powershell
curl.exe -X POST "http://127.0.0.1:8000/transcribe-translate?target_lang=english" `
  -H "X-API-Key: $key" -F "file=@D:\audio\test.wav"
```

### 6.3 为什么这样设计

语音链路 = 音频解码 → VAD 切句 → 识别 → 分段翻译 →（可选）TTS。
其中只有"识别"缺模型；**分段翻译已经存在**（`api/chunking.py` 的 `split_sentences`），所以 `/transcribe-translate` 直接把识别结果丢给 `engines.translate_nllb`，不用重写一套。

`asr.transcribe` 里已经开了 `vad_filter=True`（silero-vad），长音频不会被硬切坏时间戳。

### 6.4 别踩的坑

- **SeamlessM4T** 能做"语音进、语音出"，但权重是 **CC-BY-NC 4.0，不可商用**；`faster-whisper` 才是 MIT。
- 长音频不要整段喂 Whisper，先过 VAD，否则时间戳和断句都会乱。
- Whisper 输出的标点质量一般，译前最好做一次轻量标点/大小写规整。
- 第一次调用要加载 ASR 模型（几百 MB 到 1.5 GB），首请求会慢几秒到十几秒。

---

## 7. 翻译质量实测与模型选择

这一节是实测记录，不是宣传。结论先说：**默认引擎已换成腾讯 Hy-MT3-1.8B，维吾尔语→英语/中文的痛点句现在能译对；NLLB 保留为备用。**

### 7.1 现在跑的是哪个模型

`.env` 里的 `BACKEND` 决定加载哪个引擎（三选一，不同时驻留显存）：

```
BACKEND=hymt3
HYMT3_MODEL_PATH=models\Hy-MT3-1.8B
```

| BACKEND | 模型 | 显存 | 语种 | 适用 |
| --- | --- | --- | --- | --- |
| `hymt3`（默认） | tencent/Hy-MT3-1.8B | 3.4 GB | 102 | 维/藏/蒙 ↔ 中英最好，支持术语表 |
| `hymt` | tencent/HY-MT1.5-1.8B | 3.8 GB | 37 | 旧版，中文→维语不稳，仅留作对照 |
| `nllb` | facebook/nllb-200-distilled-1.3B | 2.7 GB | 109 具名 | 语种最多，维语词汇弱 |

NLLB 那两行由 `MODEL_NAME` / `MODEL_PATH` 控制，删掉就回落到 `models\nllb-200-distilled-600M`。

### 7.2 同一句维吾尔语的四轮对比

输入（维吾尔语）：`بۈگۈن مەن بىر قاچا قورۇلغان گۆرۈچ ئۆگىرىسى ۋە بەش تال كاۋاپ يېدىم.`
正确译文：Today I ate a bowl of fried rice noodles and five **kebabs**.

| 引擎 | 输出 | 判断 |
| --- | --- | --- |
| NLLB 600M | Today I ate a **basket of rice** and five **tablespoons of brownies**. | 名词全错 |
| NLLB 1.3B | Today I ate a **bowl of fried dumplings** and five **cupcakes**. | 量词对了，`كاۋاپ` 还是错 |
| HY-MT 1.5 1.8B | Today, I ate one pot of cooked lamb meat and **five pieces of kebab**. | 烤串对了，炒米粉错了，还会重复输出 |
| **Hy-MT3 1.8B（现默认）** | **Today I ate a bowl of fried rice noodles and five kebabs.** | ✅ 全对（`كاۋاپ`→kebab、`قورۇلغان گۆرۈچ ئۆگىرىسى`→fried rice noodles 由 `models/glossary.json` 的术语表锁定） |

不开术语表时 Hy-MT3 给的是 `Today I ate a bowl of cooked kebabs and five skewers.`——`kebab` 这个大类已经认出来了，只是把炒米粉误当烤肉、量词丢了。也就是说：**模型把我们原来最致命的词素救回来了，剩下的是可以用术语表补齐的细节。**

### 7.3 各方向的实际水平（Hy-MT3 1.8B）

| 方向 | 输入 | 输出 | 结果 |
| --- | --- | --- | --- |
| 维→英 | 上面那句 | Today I ate a bowl of fried rice noodles and five kebabs. | ✅ |
| 维→中 | 上面那句 | 今天我吃了一碗炒米粉和五个烤肉。 | ✅ |
| 维→英 | ياخشىمۇسىز | How are you? | ✅ 0.23 秒 |
| 中→英 | 今天中午我在食堂吃了一碗炒米粉和五串烤肉，味道很不错。 | This noon, I had a bowl of stir-fried rice noodles and five skewers of kebab in the cafeteria—the taste was really good. | ✅ |
| 英→中 | Today I ate a bowl of fried rice noodles and five kebabs. | 今天我吃了一碗炒米粉和五个烤肉串。 | ✅ |
| 中→维 | 同上中文句 | بۈگۈن تۇزاقتا مەن ئاشخانىدا بىر قاچاق قورۇلغان گۆرۈچ ئۆگىرىسى ۋە بەش تال كاۋاپ يەپتىمەن، تەمى بەك ياخشى. | ⚠️ 术语都对，但"食堂"被译成 تۇزاق（陷阱），句子细节有瑕疵 |

单句 0.6–4.5 秒（CPU 上会慢 10 倍以上）。**不再出现 HY-MT1.5 那种"译完继续自言自语"的跑飞**——MT3 会正常出 EOS。

### 7.4 试过但没用的办法

- **加大 beam**（num_beams=4/5）：输出和贪心一模一样，说明不是搜索问题。
- **换精度**（fp32 / bf16）：结果完全一致，不是数值问题。
- **中转翻译**（维吾尔语→中文→英语）：`كاۋاپ` 在第一步就被译成"饼干"，第二步只会把错误放大。
- **多候选回译重排**（beam=8 取 8 个译文，各自英→维回译，用 chrF 选与原句最像的）：8 个候选里 `كاۋاپ` **一次都没出现**（全是 cupcakes / cakes / cookies / brownies），说明 NLLB 内部把 `كاۋاپ` 和蛋糕类绑死了，重排救不回来。这一条顺带证明：不是解码策略问题，是词表级知识错误——所以最后换了引擎，而不是继续调 NLLB 的参数。
- **HY-MT1.5 1.8B**：短句更准，但中文→维吾尔语会整段跑飞、输出不停机，不能当默认。

### 7.5 术语表（Hy-MT3 专属能力）

`models/glossary.json` 里的词条会被拼进提示词，走的是 Hy-MT3 官方支持的术语干预通道。**必须按目标语言分组**：

```json
{
  "eng_Latn": { "كاۋاپ": "kebab" },
  "zho_Hans": { "كاۋاپ": "烤肉" }
}
```

扁平写法 `{"كاۋاپ": "kebab"}` 仍然兼容，但只会注入到英文目标。早前不分组的版本曾让中文译文里混进英文（`今天我吃了一碗fried rice noodles`），所以现在按方向隔离。文件缺失或 JSON 坏了就是"没有术语表"，不会影响启动。

**注入是按块过滤的。** 长文本会先切句，每一块只把"真正出现在这一块里的词条"拼进提示词，而不是把整份表都塞进去。这一条是踩出来的：早期全量注入时，随手加 12 条月份词就让普通句子退化——"会议定在六月十五日"的"六月"直接变成乱码 `يۈنەر`，把注意力稀释掉了。改成按块过滤后同一句稳定输出 `يىغىن ئىيۇن 15-كۈنى بېكىتىلدى.`。

当前表里锁定了这几类高频错（中/英 → 维方向为主）：

| 类型 | 例子 |
|---|---|
| 专名 | 伊犁师范大学 → `ئىلى نورمال ئۇنىۋېرسىتېتى`（模型原来一律译成"伊犁科学技术大学"） |
| 学术术语 | 毕业设计答辩 → `پۈتتۈرۈش لايىھەسىنى قوغداش`（原来用 `رەددىيە`，接近"驳回"） |
| 月份 | 中英 12 个月各一条（六月 → `ئىيۇن`；原来整句里会退化成 `ئىيۇل` 七月，英文 June 会退化成 `ئاۋغۇست` 八月） |
| 饮食词 | كاۋاپ → kebab、قورۇلغان گۆرۈچ ئۆگىرىسى → fried rice noodles |

术语表里维语写法的权威性由使用者把关：校名、答辩这类说法若校内另有固定译名，直接替换 JSON 里的值重启即可。

### 7.6 还能往哪走

已经落地的是"换更对的引擎 + 术语干预"。再想提升：

1. **扩术语表**：这是低成本、确定有效的路——把常错的专名、菜名、地名一条条加进 `models/glossary.json`，改完重启即生效。
2. **上 Hy-MT3-7B**：官方提供了 FP8 版（约 7 GB），8 GB 显存跑不动全量，只能 4bit 量化，单句预计 3–8 秒。
3. **上 Hy-MT3-30B-A3B**：质量最好，但需要 24 GB 以上显存，本机不可能离线跑。
4. **在线翻译 API**：最准，但和"完全离线"冲突。

维吾尔语是低资源语言，8 GB 消费级显卡 + 纯离线的组合，Hy-MT3-1.8B 目前是性价比拐点。

## 8. 本机文件地图

```
E:\AAAGithubsource\Translator\
├─ .env                      密钥 + BACKEND + 离线开关（已生成随机密钥）
├─ .venv\                    Python 3.10 虚拟环境（torch cu124 + transformers 5.20）
├─ .wheels\                  torch CUDA 轮子 + 临时文件（可删）
├─ api\
│  ├─ main.py                应用组装：CORS、静态页、挂载三条路由
│  ├─ routes_core.py         翻译 / 语言检测 / 语言表 / 健康检查
│  ├─ routes_speech.py       语音识别 / 识别后直译 / 朗读
│  ├─ routes_google.py       Google v2 与 v3 兼容层
│  ├─ engines.py             三个翻译后端的加载与调度、分块翻译
│  ├─ langs.py               语言名与语言码互转（NLLB / ISO）
│  ├─ langid.py              字符集语种检测
│  ├─ schemas.py             请求与响应体
│  ├─ security.py            接口密钥校验
│  ├─ config.py              环境变量集中配置 + 术语表读取
│  ├─ hymt3.py               Hy-MT3-1.8B 后端（默认）
│  ├─ hymt.py                HY-MT1.5-1.8B 后端（备用对照）
│  ├─ chunking.py            分句切块（三个引擎共用）
│  ├─ asr.py                 语音识别适配层（懒加载）
│  ├─ requirements.txt       文本依赖
│  └─ requirements-asr.txt   语音依赖（可选）
├─ models\
│  ├─ Hy-MT3-1.8B\           当前默认翻译模型（3.4 GB）
│  ├─ faster-whisper-large-v3\ 语音识别（3.1 GB）
│  ├─ nllb-200-distilled-1.3B\  备用（5.1 GB）
│  ├─ nllb-200-distilled-600M\  备用（2.3 GB）
│  ├─ HY-MT1.5-1.8B\         旧混元（3.8 GB，可删）
│  └─ glossary.json          术语表（按目标语言分组）
├─ test_zh.wav / test_zh.webm 语音自检素材（SAPI 合成 + ffmpeg 转 opus）
├─ asr_check.py              语音端到端自检（写完 asr_check.txt）
├─ Translator.bat            双击入口：没启动就静默启动，就绪后打开界面
├─ scripts\
│  ├─ run.ps1                前台启动（调试用，关窗口即停）
│  ├─ start-service.vbs      无窗口后台启动（日常用这个或 Translator.bat）
│  ├─ stop-service.bat       停止（按端口 8000 精确定位）
│  ├─ stop-service.ps1       上面的实际逻辑
│  ├─ fetch_assets.ps1       一次性下载 torch 轮子 + 模型
│  ├─ prefetch_model.py      snapshot_download 方式拉模型
│  ├─ smoke_test.py          模型级自检
│  └─ api_smoke.py           端点级自检（14 项，含真实语音识别）
└─ docs\offline-deployment.md 本文件
```

## 9. 语音识别（可选，已装好）

网页左下角有 **🎤 语音**（浏览器录音）和 **音频**（上传文件）两个按钮。识别结果会直接填进源文本框，并自动翻译。

### 9.1 用了什么

| 项 | 值 |
|---|---|
| 引擎 | faster-whisper 1.2.1（CTranslate2 后端，MIT） |
| 模型 | `models\faster-whisper-large-v3`（3.1 GB） |
| 设备 | CUDA，`int8_float16`（约 1.6 GB 显存，和翻译模型共存于 8 GB 卡） |
| 依赖 | `faster-whisper`（会带上 ctranslate2 / av / onnxruntime） |
| 外部程序 | 仅 ffmpeg 需要，且 faster-whisper 1.x 自带 PyAV 解码，实测未调用外部 ffmpeg |

### 9.2 端点

| 方法 | 路径 | 输入 | 说明 |
|---|---|---|---|
| POST | `/transcribe` | multipart `file` + 可选 `?language=` | 只识别，返回 `text` / `language` / `segments` / `duration` / `device` |
| POST | `/transcribe-translate` | 同上 + `?target_lang=&source_lang=` | 识别后接同一套翻译链路，一次拿译文 |
| GET | `/health` | — | `asr_available` / `asr_model` / `asr_model_on_disk` / `asr_model_loaded` |

`language` 接受 UI 值（`chinese_simplified`、`uyghur`）、ISO 码（`zh`、`ug`）或 NLLB 码（`uig_Arab`），内部统一映射到 Whisper 的码；**认不出来的值一律当作自动检测**，因为强制成错误的语言比猜更糟。

### 9.3 实测

素材：Windows SAPI（Huihui）合成的 8.9 秒中文，内容“这是一段语音识别的测试。伊犁师范大学的毕业设计答辩安排在六月。”

| 场景 | 结果 |
|---|---|
| `/transcribe` 识别 | `这是一段语音识别的测试。伊犁师范大学的毕业设计答辩安排在6月。`（8.9 s 音频，CUDA 约 1.4 s） |
| 识别 → 英文 | `This is a speech recognition test. The graduation project defense at Ili Normal University is scheduled for June.` |
| 识别 → 维吾尔语 | `بۇ ئاۋازنى تونۇش سىناقىدۇر. ئىلى نورمال ئۇنىۋېرسىتېتىنىڭ پۈتتۈرۈش لايىھەسىنى قوغداشى ئىيۇندا ئورۇنلاشتۇرۇلغان.` |
| 浏览器录音格式（webm/opus） | 同样正确——这是网页 🎤 按钮真正上传的容器 |
| 损坏文件 | 返回 422 并说明支持的容器，不再报 500 |

注意这里暴露过一个真问题：**语音识别输出的是阿拉伯数字月份（`6月`），而术语表当时只登记了汉字“六月”**，于是维语译文又退化成“七月”。补了 1–12 月的数字写法后修正；同时把术语匹配改成“长键优先、避免子串覆盖”，否则 `1月` 会把 `11月` 吃掉。

### 9.4 已知限制

1. **维吾尔语识别精度有限**。Whisper large-v3 是唯一支持 `ug` 的开源档位，但训练数据极少，长句容易漏词、混入阿拉伯语词形。中文、英文识别质量明显更好。要真正提升维语语音，需要专门的维语 ASR（如基于 wav2vec2 的社区模型），那是另一个量级的工程。
2. **长音频会慢**。CUDA 下约 1 秒音频对 0.15 秒处理；10 分钟录音约需 1.5 分钟，且全程占着显存。
3. **首次调用要加载模型**（约 6–10 秒），之后常驻。若 CUDA 加载失败（cuDNN 版本不匹配是常见原因），会自动退回 CPU `int8`，能跑但慢 5–10 倍。
4. 麦克风需要浏览器授权；`http://127.0.0.1` 属于安全上下文，可以直接录音，换成局域网 IP 的 http 就不行，需要 https 或 localhost。

## 10. 启动、停止与"退出后还在不在"

### 10.1 三种启动方式

| 入口 | 行为 | 适用 |
|---|---|---|
| `Translator.bat`（项目根） | 检测 8000 端口：没起就调 `start-service.vbs` 静默启动，轮询到 `/health` 通再打开 `/ui/`，最多等 120 秒 | 日常双击 |
| `scripts\start-service.vbs` | 只启动，`WScript.Run` 窗口样式 0，完全脱离控制台 | 想先在后台跑着 |
| `scripts\run.ps1` | 前台运行，日志直接打在窗口里 | 调试、看启动报错 |

冷启动到 `/health` 返回 `ok` 约 40–45 秒（3.4 GB 翻译模型载入显存）；热重启用时更短。

### 10.2 关掉什么会导致不可用

| 关掉 | 服务 | 之后能否打开 `/ui/` |
|---|---|---|
| 浏览器标签 / 窗口 | 继续跑 | 能。重新访问 `http://127.0.0.1:8000/ui/`，密钥在 localStorage 里还在 |
| 豆包 / 对话窗口 | 继续跑 | 能。uvicorn 是独立进程 |
| `run.ps1` 那个黑窗口 | **停** | 不能。前台模式下窗口就是服务的宿主 |
| 重启 / 关机 | **停** | 不能，需要重新双击 `Translator.bat` |

当前配置**没有**开机自启（按使用者要求维持现状），需要时手动双击一次。若以后想改：把 `Translator.bat` 的快捷方式丢进 `shell:startup` 即可，删掉就是关闭。

### 10.3 停止

`scripts\stop-service.bat`。

这里有一个踩过的坑，务必不要退回去：**不能用“命令行里含 `uvicorn`”来匹配进程**。VoiceStudio 等本机工具同样是 `python -m uvicorn` 起的，会被一并结束；而且 venv 里的 `python.exe` 只是个启动器，真正占着 8000 端口的是它拉起的基础解释器进程，那条命令行里**不含项目路径**，按路径匹配反而漏杀。

现在的做法是两条线索取并集、且只停这些：
1. 监听 8000 端口的进程（`Get-NetTCPConnection -LocalPort 8000 -State Listen`）；
2. 命令行里明确含 `AAAGithubsource*Translator` 的 python 进程。

实测只结束本项目两个 pid，其他软件不受影响。


