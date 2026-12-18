# 语音识别引擎说明（三引擎路由）

本项目的语音识别不是一个模型包打天下，而是按语言路由到三个引擎。全部离线，全部在本机跑通。

## 一、三引擎对照

| 引擎 | 模型 | 体积 | 语言 | 设备 | 实测速度 | 说明 |
|---|---|---|---|---|---|---|
| `dolphin` | Dolphin CTC base int8 | 99 MB | 中文 | CPU | RTF 0.02（8.9 s 音频 0.7 s） | 中文首选，带标点，比 large-v3 快约 24 倍 |
| `whisper` | faster-whisper large-v3 | 3.09 GB | 99 种（**不含维语**） | GPU | RTF ≈0.8 | 唯一能自动判定语言的引擎，负责英文、哈萨克语和兜底 |
| `mms` | Meta MMS-1B-all + `uig-script_arabic` | 3.86 GB | 维吾尔语 | CPU | RTF 0.55–0.70 | 维语唯一可用方案，懒加载，不占显存 |

## 二、路由规则

`api/asr.py` 的 `_pick_engine()` 按下面的顺序决定用谁：

1. 请求语言是维吾尔语（`ug` / `uig` / `uyghur` / `ug-cn` 等）且 MMS 权重在盘上 → `mms`
2. `ASR_ENGINE` 被显式设成 `whisper` / `dolphin` / `mms` → 就用它，不再自动判断
3. 请求语言明确是中文（`zh` / `zh-cn` / `cmn` 等）且 Dolphin 可用 → `dolphin`
4. 其余情况 → `whisper`

第 2 条存在的意义是让排障可复现：怀疑路由选错时把 `ASR_ENGINE` 钉死，就能区分"模型不行"和"路由选错"。

## 三、环境变量

```ini
ASR_ENGINE=auto              # auto | whisper | dolphin | mms
DOLPHIN_MODEL_DIR=models\sherpa-dolphin-base
DOLPHIN_THREADS=4
MMS_MODEL_DIR=models\mms-1b-all
MMS_LANG=uig-script_arabic
MMS_THREADS=8
ASR_MODEL_PATH=models\faster-whisper-large-v3
ASR_COMPUTE_TYPE=int8_float16
```

改动这些值后必须重启服务才生效（模型常驻内存/显存）。

## 四、维语模型的来历与限制

Whisper 官方 99 种语言里没有维吾尔语，`faster-whisper` 传 `ug` 会直接抛 `not a valid language code`。项目早期把它当"支持"处理，实际会被静默降级成自动检测，产出一段看似正常、内容完全错误的文本。现在改为：

- MMS 可用 → 走 MMS
- MMS 不可用 → 返回 422 并说明原因，不再猜测

MMS 的已知限制：

- **只覆盖维吾尔语（阿拉伯字母）**，别把中文或英文送进去。
- **对歌声无效**。本机测试所用的公开维语数据集（`anke01/uyghur-speech-data`）经能量分析确认多为演唱音频，MMS 对纯音乐段输出乱码字符；对演唱段虽能成句，但无法逐字核对准确率。
- **朗读语音的实测准确率：CER 4.25%**。见下节第六节，30 条 Common Voice 样本、2355 个参考字符、100 处编辑错误。结论是"可以直接用"，但专名与正字法需人工校对。
- 首次请求需加载约 9 秒、约占 4 GB 内存。若同时并发多个维语请求，第二个请求会被拒绝并提示"模型仍在加载"。

## 六、维语准确率验收（CER 实测）

测试集：`anke01/uyghur-common-voice-tts`（CC0，Mozilla Common Voice 清洗派生，43,054 条）。
抽样口径：从 `val.jsonl` / `train.jsonl` 中**只取音频在仓库里真实存在**的条目（该数据集 5,197 个 wav），等距抽取 30 条，覆盖 4.9–11.6 秒。

评分方式：

- 参考文本与识别结果都做归一化：Unicode NFC、去掉 ZWNJ/ZWJ/方向符、标点与符号类字符（`P*`/`S*`/`C*`）转空格、合并空白。因此**标点不计分**。
- 距离用字符级 Levenshtein，CER = 编辑距离 / 参考字符数（总计口径，不是各条平均）。

结果：

| 指标 | 数值 |
| --- | --- |
| 样本数 | 30 |
| 参考字符总数 | 2,355 |
| 编辑错误总数 | 100 |
| **CER** | **4.25%** |
| 单条最好 / 最差 | 0.0% / 13.4% |
| 单条中位数 / 简单均值 | 4.1% / 4.29% |
| 单条 CER ≤ 5% 的占比 | 21 / 30（70%） |
| 单条 CER ≤ 2% 的占比 | 6 / 30（20%） |
| 推理耗时 | 198 秒总计，含首次加载 28 秒；稳态 RTF ≈0.74（CPU） |

错误集中在三类，都属于"可读但需校对"，不破坏语义：

1. **元音字母混淆**：`كۈل`→`كۆل`、`ئېلىمىز`→`ئىلىمىز`、`يېزا`→`يىزا`。
2. **ڭ / ن 与 ق / ك 收尾**：`شىنجاڭ`→`شىنجان`、`ئورۇن`→`ئورۇڭ`、`مەھسۇلات`→`مەھسئۇرات`。
3. **专名与分词**：`قاشتېشى`→`قاش تېشى`、`ئامېرىكىلىق`→`ئامارىكىلىق`。人名地名是主要风险点。

复跑方式：

```powershell
cd E:\AAAGithubsource\Translator
.\.venv\Scripts\python.exe .\ug_cer_eval.py
# 明细与汇总写入 ug_cer_eval.txt
```

脚本自身会处理"数据集里哪些 wav 真实存在"，不需要预先手工筛。想换样本规模只改脚本里的 `TARGET`。

未覆盖的空白：以上全部是**朗读语料**。自由口语、方言口音、电话窄带音频、多人对话的 CER 会高于 4.25%，本机尚无对应带标注测试集。

## 五、怎么验证

服务启动后（`scripts\run.ps1` 或 `scripts\start-service.vbs`）：

```powershell
# 看当前引擎与能力
curl.exe -s http://127.0.0.1:8000/health

# 中文 -> dolphin
# 维语 -> mms
# 英文 -> whisper
```

项目根目录保留了几份实测脚本，可直接复跑：

| 脚本 | 作用 |
|---|---|
| `asr_engine_check.py` | 四路路由检查（zh 指定 / zh 自动 / en / ug） |
| `asr_ug_e2e.py` | 维语端到端：识别 + 识别后翻译 |
| `asr_mms_cpu_bench.py` | MMS 在 CPU 上的 RTF |
| `asr_omni_bench.py` | Omnilingual 多语种对照（已证伪，留作证据） |
| `asr_ug_whisper_test.py` | 社区维语小模型（已证伪，留作证据） |

## 六、为什么不用其它方案

| 方案 | 结论 |
|---|---|
| Whisper large-v3 直接跑维语 | 语言码不存在，不可行 |
| Omnilingual 300M int8（1600 语种） | 中文错字多、维语输出乱码；词表 9812 个纯字符无语言标记，模型未在维语收敛 |
| Dolphin 跑维语/英文 | 该导出锁死中文，非中文输出空串 |
| whisper-small-uyghur（社区微调） | 输出拉丁转写并无限重复 `yagh` |
| SenseVoice-Small | 中英日韩粤，语种表里没有维语 |

结论：目前这台机器能下载到的开源模型里，MMS-1B-all 的 uig adapter 是唯一条能产出连贯维吾尔语的路径。
