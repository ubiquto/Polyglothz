# 为一门语言补齐能力：训练方案与接入方式

面向想把某种语言（尤其是方言、少数民族语言）加进 Polyglothz 的志愿者。
本文回答两个问题：**这门语言的模型怎么来**，以及**拿到模型之后怎么装进 App 或网页端**。

如果你只想"装一个现成的音色包"，不用看训练部分，直接读
[`contributing-languages.md`](contributing-languages.md) 或随包附带的 `voice-pack/README.txt`。
本文讲的是**自己造一个**。

---

## 一、先确定你缺的是哪一环

App 的一次完整面对面交流经过三个环节，缺哪一环决定你要训什么：

| 环节 | 作用 | 当前状态 | 训练难度 |
|---|---|---|---|
| **TTS 朗读** | 把译文念出来 | 43 套音色（Piper / MMS / MeloTTS / 粤语 VITS） | ★☆☆ 最容易，几十小时数据即可 |
| **ASR 识别** | 把说的话变成文字 | 中文专用 Paraformer；其余走 Whisper small；维语专用 CTC | ★★☆ 中等，10 小时音频起 |
| **MT 翻译** | 把文字换一种语言 | 安卓端 Hy-MT3 1.8B（1080 MB GGUF），网页端 NLLB / Hy-MT | ★★★ 最难，需要句对语料 |

**建议的贡献顺序是 TTS → ASR → MT。** 一门语言即使还不能被听懂、被翻译，只要有了音色包，
用户就能靠打字 + 朗读完成交流，收益立刻可见；而 ASR 和 MT 的数据门槛高一个数量级。

---

## 二、通用准备（三条路都要做）

### 2.1 语料从哪来

按可用性排序：

1. **公开语料**：Common Voice、OpenSLR、Bible.is、各大学的方言库。先查授权。
2. **已有模型的再训练**：拿 `facebook/mms-tts-*`、`whisper-small` 之类的基座继续微调，
   数据量需求可以降到几百句。
3. **自己录**：最自由，也最费时。一个人 1 小时能录 300～500 句。

### 2.2 录音规范（最容易被忽视，也最影响成品）

| 项目 | 要求 | 说明 |
|---|---|---|
| 采样率 | TTS 用 **22050 Hz**；ASR 用 **16000 Hz** | 与目标模型训练配置一致，事后重采样会引入失真 |
| 声道 | 单声道 | 立体声要先混单 |
| 位深 | 16-bit PCM WAV | 不要用 mp3/m4a 再解码，压缩伪影会被学进去 |
| 单条时长 | 3～15 秒 | 太短学不到韵律，太长显存吃紧 |
| 信噪比 | ≥ 30 dB | 手机在安静房间录通常够；不要有回声、键盘声、音乐 |
| 语速 | 自然，不要刻意放慢 | 模型会复刻你的"播音腔" |
| 转写 | 逐字准确，保留标点 | TTS 的标点决定停顿；ASR 的错字会直接变成错误率 |

**必须留出评测集。** 训练/验证按 9:1 切分，评测集不参与训练，否则你无法判断效果。

### 2.3 授权

模型要能被再分发。可用：MIT、Apache-2.0、CC-BY、CC-BY-SA、CC0。
不可用：版权影视/有声书片段、"仅供研究"条款、来源不明的网络音频。
在 PR 里写明语料名称、许可证、条数、总时长。

### 2.4 一条容易被忽略的原则

**先跑通，再调好。** 用 100 句训一个能出声的模型（可能很难听），确认整条链路能通到手机上，
再回头加数据。反过来做，往往在数据上耗掉几周才发现导出环节不通。

---

## 三、路线 A：让它能朗读（TTS）

### A0 · 零训练：先找现成的

动手之前务必确认没人做过。按顺序查：

1. **Piper 音色库**：<https://github.com/rhasspy/piper/blob/master/VOICES.md>（60+ 语言）
2. **MMS-TTS**：<https://huggingface.co/facebook/mms-tts>（1100+ 语言，按"语言-文字"分模型）
3. **sherpa-onnx 预训练**：<https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html>
4. **HuggingFace 搜索** `<语言> tts onnx`

找到 Piper 或 VITS 的 ONNX，直接跳到本文 **第六节** 的接入表，不需要训练。
只有三者都没有你的语言时，才往下走。

### A1 · 微调 Piper（推荐，成功率最高）

Piper 就是 VITS，前端用 espeak-ng 把文字转成音素。**训出来的模型就是 App 要的
`model.onnx` + `tokens.txt`**，格式零转换，是三条路里最短的一条。

**前置检查（关键）**：espeak-ng 必须认识这门语言。

```bash
espeak-ng --voices=tts | grep -i "<语言名>"
# 或直接试合成
espeak-ng -v <语言码> -w test.wav "测试一句话"
```

如果 espeak-ng 不支持（维吾尔语、藏语、蒙古语传统蒙文都属于这一类），
Piper 路线走不通，跳到 **A2**。

**硬件**：6 GB 显存的显卡可训单人模型；纯 CPU 也能跑，但 2000 轮要一两天。
RTX 4060 Laptop（8 GB）足够。

**数据量经验值**：

| 数据量 | 预期效果 |
|---|---|
| 30 分钟～1 小时 | 能听懂、音色像，韵律平淡 |
| 2～5 小时 | 可用，接近 Piper 官方 medium 质量 |
| 10 小时以上 | 接近 high 质量，值得发布 |

**步骤 1 · 整理成 LJSpeech 格式**

```
dataset/
├─ metadata.csv        # 每行：文件名|原文|规范化文本
└─ wavs/
   ├─ 0001.wav
   └─ ...
```

`metadata.csv` 示例（`|` 分隔，不要用逗号）：

```
0001|ياخشىمۇسىز|ياخشىمۇسىز
0002|مەن مەكتەپكە بارىمەن|مەن مەكتەپكە بارىمەن
```

第三列是给模型读的规范化文本（数字转成读法、缩写展开）。暂时不会做就原样复制第二列。

**步骤 2 · 预处理（生成音素）**

```bash
pip install piper-tts
python -m piper_train.preprocess \
  --input-dir ./dataset \
  --output-dir ./training \
  --language <espeak语言码> \
  --dataset-format ljspeech \
  --sample-rate 22050 \
  --single-speaker
```

产物：`training/dataset.jsonl` + `training/config.json`。
打开 `config.json` 确认 `phoneme_id_map` 里有内容——空的说明 espeak 不认识这门语言，立刻回 A2。

**步骤 3 · 训练**

```bash
python -m piper_train \
  --dataset-dir ./training \
  --accelerator gpu --devices 1 \
  --batch-size 16 \
  --max_epochs 2000 \
  --checkpoint-epochs 200 \
  --precision 16-mixed
```

显存不够就把 `--batch-size` 降到 8 或 4。中途想看效果，用 `--checkpoint-epochs` 存的
中间权重随时导出试听，不必等 2000 轮跑完。

**步骤 4 · 导出 ONNX 并生成 tokens.txt**

```bash
python -m piper_train.export_onnx \
  ./training/lightning_logs/version_0/checkpoints/epoch=1999-step=xxxxx.ckpt \
  ./piper_xx/model.onnx
```

导出只给 `.onnx` 和 `.onnx.json`，而 **App 需要 `tokens.txt`**。用下面这段脚本从
`config.json` 的 `phoneme_id_map` 生成（放在 `piper_xx/` 同目录执行）：

```python
import json

cfg = json.load(open("./training/config.json", encoding="utf-8"))
id_map = cfg["phoneme_id_map"]
with open("./piper_xx/tokens.txt", "w", encoding="utf-8") as f:
    for symbol, ids in id_map.items():
        f.write(f"{symbol} {ids[0]}\n")
print("tokens:", len(id_map))
```

`sherpa-onnx` 读的就是这种"符号 + 空格 + id"的格式，一行一个。

**步骤 5 · 试听验证**

```bash
pip install sherpa-onnx
python - <<'PY'
import sherpa_onnx, soundfile as sf
tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
    model=sherpa_onnx.OfflineTtsModelConfig(
        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
            model="./piper_xx/model.onnx",
            tokens="./piper_xx/tokens.txt",
            data_dir="./piper_xx/espeak-ng-data",   # 从任一 Piper 包里拷
        )),
    rule_fsts=""))
audio = tts.generate("测试一句话", sid=0, speed=1.0)
sf.write("out.wav", audio.samples, audio.sample_rate)
PY
```

能出声、能听懂，就进入第六节接入。

### A2 · 字符级 VITS（espeak 不支持的语言）

维吾尔语、藏语、蒙古语这类语言，Piper 的音素前端用不了，只能用**字符级**模型：
模型直接吃字符 id，不需要音素转换。Meta 的 MMS-TTS 就是这种结构。

**基座**：`facebook/mms-tts-<语言>-script_<文字>`（注意带文字后缀，
如 `mms-tts-uig-script_arabic`；不带后缀的 `mms-tts-uig` 是 404）。

**微调**：用 HuggingFace `transformers` 的 `VitsModel` 直接训，或 fairseq 的 MMS recipe。
数据格式同上（LJSpeech），采样率按基座 `config.json` 的 `sampling_rate`
（MMS 通常是 16000）。

**导出**：

```python
from optimum.onnxruntime import ORTModelForTextToWaveform
m = ORTModelForTextToWaveform.from_pretrained("./mms-finetuned", export=True)
m.save_pretrained("./mms_xx")
# 产物：model.onnx（+ config.json / vocab.json）
```

**接入的现实限制（请务必读）**：

App 的 MMS 引擎（`tts/MmsTts.kt`）目前把**维吾尔语的 41 字符表硬编码在代码里**：

```kotlin
private val VOCAB: Map<Char, Int> = hashMapOf('ا' to 2, 'ە' to 3, ...)
```

也就是说，放一个藏语的 `mms_bo/model.onnx` 进去，App 会拿**维语字符表**去查藏文字符，
全部落到空格，输出是一段空白音。**这条路线目前必须改代码**：
把 `VOCAB` 改成从同目录的 `vocab.json` 读取。

这是提 PR 的合适切入点——改动很小，收益是"任何字符级语言都能零改代码接入"。
在 PR 里附上你的 `vocab.json` 和一段试听音频即可。

### A3 · 词典驱动 VITS（汉语族方言）

粤语用的是 `vitslex` 引擎：模型吃的是**粤拼**，不是汉字，所以必须配一个
汉字→拼音的词典。

目录结构与其它包不同，需要四个文件：

```
vits_yue/
├─ model.onnx      ← 必需，> 1 MB
├─ tokens.txt      ← 必需（音素表）
├─ lexicon.txt     ← 必需，> 1 KB（汉字→拼音，一行一条）
└─ rule.fst        ← 可选（数字、英文的规则转换）
```

`lexicon.txt` 格式：

```
你 nei5
好 hou2
唔 m4
```

App 的 `T2S.kt` 会把繁体折成简体再查词典，所以词典里收简体字即可。
缺词会被静默跳过——长句里大量 OOV 会导致输出只有零点几秒，这是最容易踩的坑，
务必用长句测。

同类方言（闽南语、客家话、吴语）可以照这个结构做，前提是能找到
"汉字→方言拼音"的词典和对应的 VITS 模型。

---

## 四、路线 B：让它能听懂（ASR）

### B1 · 微调 Whisper（覆盖面最大，且能零改代码替换）

App 的多语种识别走 sherpa-onnx 的 Whisper，文件是固定三件套：

```
files/asr/whisper/small-encoder.int8.onnx
files/asr/whisper/small-decoder.int8.onnx
files/asr/whisper/small-tokens.txt
```

**关键结论：只要你的模型导出成这三个名字，替换进去就生效，不用改一行代码。**
语言码由 UI 传给识别器（`WhisperRecognizer` 只是把 hint 透传给 sherpa-onnx），
所以模型支持什么语言，App 就能识别什么语言。

**但有体积门槛**（`asr/AsrStore.kt`）：

```kotlin
private const val MIN_ENCODER = 80L * 1024 * 1024    // 80 MB
private const val MIN_DECODER = 200L * 1024 * 1024   // 200 MB
```

小于这个值的会被判定"未就绪"而拒绝加载。**所以 tiny / base 不行，从 small 起步。**
（small 实测：encoder 107 MB + decoder 250 MB。）

**数据量经验值**：

| 数据量 | 预期 |
|---|---|
| 1 小时 | 只能轻微适配口音，识别率提升有限 |
| 10 小时 | 明显改善，方言可辨 |
| 50 小时以上 | 可替代通用模型，达到可用产品级 |

纯新语言（Whisper 完全没学过）比"方言口音适配"难得多，建议 50 小时起，
且必须从 `small` 或更大起训，不能从 tiny 起。

**微调**（以 transformers 为例，LoRA 可把显存降到 8 GB 以内）：

```python
from transformers import WhisperForConditionalGeneration, WhisperProcessor
# 数据：Dataset({audio: 16kHz array, text: 转写})
# 训练：Seq2SeqTrainer，metric 用 CER/WER
# 注意：language 和 task 要固定在目标语言，不让模型自己猜
```

具体脚本推荐 <https://github.com/huggingface/blog/blob/main/fine-tune-whisper.md>
或 `whisper-finetune` 项目，两者都支持 LoRA。

**导出 ONNX**（官方脚本，产出正好是 App 要的格式）：

```bash
git clone https://github.com/k2-fsa/sherpa-onnx
cd sherpa-onnx/scripts/whisper
pip install torch openai-whisper onnxruntime onnx librosa soundfile
python3 ./export-onnx.py --model ./whisper-finetuned --output-dir ./whisper-onnx
```

**int8 量化**（体积减到约 1/4，精度损失通常 <1%）：

```python
from onnxruntime.quantization import quantize_dynamic, QuantType
quantize_dynamic("./whisper-onnx/encoder.onnx", "./encoder.int8.onnx",
                 weight_type=QuantType.INT8)
quantize_dynamic("./whisper-onnx/decoder.onnx", "./decoder.int8.onnx",
                 weight_type=QuantType.INT8)
```

**落到 App**：重命名为 `small-encoder.int8.onnx` / `small-decoder.int8.onnx` /
`small-tokens.txt`，推进 `files/asr/whisper/`，重启 App。

也可以直接在 App 里「设置 → 模型管理 → 导入」选中这三个文件，它会按文件名自动归位
（`AsrStore.import()` 靠 `encoder` / `decoder` / `tokens.txt` 关键字匹配）。

### B2 · 训一个专用 CTC 小模型（维语那条路）

当 Whisper 完全不适合某语言（比如维语，Whisper 训练集里几乎没有），
App 用的是专用 CTC：`asr/ug/ug_ctc.onnx`（302 MB int8）+ `tokens.txt`，
基座是 XLS-R 类的多语自监督模型。

**什么时候选这条路**：

- 目标语言 Whisper 完全不支持
- 你想要更小的模型（CTC 可以做到 100～300 MB，Whisper small 是 360 MB）
- 你有 20 小时以上的转写语料

**做法概要**：

1. 基座选 `facebook/wav2vec2-xls-r-300m` 或 `utter-project/Omnilingual-ASR`（1600 语言）
2. 在 HF `transformers` 用 `Wav2Vec2ForCTC` 微调，字符级词表（把该语言所有字符列成 `vocab.json`）
3. 导出 ONNX，量化 int8
4. 放 `files/asr/<语言码>/`，但**需要改代码注册**——`LiveEngine` 目前只对 `ug` 走专用识别器

这一步改动比 TTS 大，建议先开 Issue 说明模型结构，我们协助接入。
参考实现：`asr/OmnilingualRecognizer.kt`、`asr/UyghurCtcRecognizer.kt`。

### B3 · 怎么判断"训好了"

用留出的评测集算 **CER**（字符错误率，中文/维语等按字符算）或 **WER**（按词算）：

```python
# CER = (替换 + 删除 + 插入) / 参考总字符数
import jiwer
print(jiwer.cer(references, hypotheses))
```

参考线（真人录音、安静环境）：

| CER | 评价 |
|---|---|
| < 5% | 优秀，可直接发布 |
| 5～15% | 可用，长句偶尔出错 |
| 15～30% | 勉强，适合短指令 |
| > 30% | 不可用，回去加数据或换基座 |

注意：手机麦克风 + 嘈杂环境的实际 CER 通常比评测集高 5～10 个百分点，留余量。

---

## 五、路线 C：让它能互译（MT）

**先说结论：这一环最不值得自己从零训。** 通用翻译模型已经覆盖 100～200 种语言，
大多数"缺翻译"的情况其实是"没注册"，不是"模型不会"。

### C1 · 网页端：先确认是不是只需要注册

网页端（`api/`）默认后端 NLLB-200 覆盖 200+ 语言。加一门语言通常只要在
`api/languages.extra.json` 里加一行：

```json
{ "bod_Tibt": "藏语", "mon_Cyrl": "Mongolian" }
```

重启服务，`GET /languages` 就有了。详见 `contributing-languages.md` 第三节。
**先试这一步**，翻不出来再考虑训练。

### C2 · 网页端微调 NLLB（领域适配）

适用于"通用模型能翻，但专业领域翻得差"（医疗、法律、本地谚语）。

- 数据：**5 000～50 000 句对**，双语对齐，领域内
- 方法：LoRA 微调 `facebook/nllb-200-distilled-600M`，单卡 8 GB 可行
- 导出：`optimum` 转 ONNX，或 `ctranslate2` 转 int8
- 评测：BLEU / chrF++ / COMET，至少看两个

单语料 5 000 句对以下，通常不如直接调 prompt 或换更大的后端。

### C3 · 安卓端：微调 Hy-MT3 1.8B（最难，谨慎评估）

安卓端的翻译是一个 GGUF 模型：

```
files/models/hymt3-q4_k_m.gguf     ← 1080 MB，Hy-MT3 1.8B 的 Q4_K_M 量化
```

要让它多会一门语言，唯一路径是**微调 → 合并 → 转 GGUF → 替换这个文件**。

**流程**（腾讯官方提供 LLaMA-Factory 配置，见 `Hy-MT2/train/README.md`）：

1. **数据**：1 万～5 万句对起步，格式为指令微调（`{"instruction": "把下面的...翻译成...", "input": ..., "output": ...}`）
2. **QLoRA 微调**：官方配置 `hy_dense_1_8b_lora_sft.yaml`，8 GB 显存可跑 1.8B 的 QLoRA
3. **合并权重**：`llama-factory` 的 export 把 LoRA 合回基座
4. **转 GGUF**：
   ```bash
   python llama.cpp/convert_hf_to_gguf.py ./merged --outfile hymt3-f16.gguf
   ./llama.cpp/llama-quantize hymt3-f16.gguf hymt3-q4_k_m.gguf Q4_K_M
   ```
5. **替换**：推到 `files/models/hymt3-q4_k_m.gguf`，或重打包 APK 时替换 `android/_bundle/models/` 里的同名文件

**必须知道的三个代价**：

- **体积**：Q4_K_M 后仍约 1.0～1.1 GB。APK 已经 2.36 GB，再大就逼近 ZIP32 的 4 GB 上限。
- **掉点**：低资源语言微调容易"学会新语言、忘掉旧语言"（灾难性遗忘）。必须用原模型的
  评测集回测其它语言，确认没退化。
- **重打包**：改内置模型意味着所有人重新下 2.36 GB。更现实的做法是做成"可替换模型包"，
  这需要 App 侧支持导入（当前 `ModelStore` 只认固定文件名和路径）。

所以 C3 建议只在有明确需求（比如某地官方语言）且能拿到万级句对时做，
并且**先开 Issue 讨论**，避免训完发现装不进去。

---

## 六、接入方式速查

拿到模型后照这张表放。**路径都是手机上的 App 私有目录**，
根为 `/sdcard/Android/data/com.zzh.translator/files/`。

| 你做的资源 | 放哪 | 文件名（必须一致） | 改代码？ | 生效方式 |
|---|---|---|---|---|
| Piper 音色（音素级） | `tts/piper_<码>/` | `model.onnx` + `tokens.txt` | 否 | 重启 App |
| 字符级 VITS（MMS 式） | `tts/mms_<码>/` | `model.onnx`（字符表需改代码） | **是** | 重编译 |
| 词典驱动 VITS（粤语式） | `tts/<任意名>/` | `model.onnx` + `tokens.txt` + `lexicon.txt` | 否，但要在 `voices.json` 指定 `"engine":"vitslex"` | 重启 App |
| MeloTTS 音色 | `tts/melo_<码>/` | `model.onnx` + `tokens.txt` | 否（`voices.json` 写 `"engine":"melo"`） | 重启 App |
| Whisper 识别 | `asr/whisper/` | `small-encoder.int8.onnx` + `small-decoder.int8.onnx` + `small-tokens.txt` | **否（直接替换）** | 重启 App |
| CTC 专用识别 | `asr/<码>/` | `model.onnx` + `tokens.txt` | **是**（注册识别器） | 重编译 |
| 翻译（网页端） | `api/languages.extra.json` | JSON，NLLB 码 → 显示名 | 否 | 重启服务 |
| 翻译模型（安卓端） | `models/` | `hymt3-q4_k_m.gguf` | 否（但需重打包分发） | 重启 App |

**`voices.json` 的可选注册**（放在 `files/tts/` 下，用来起中文名或指定引擎）：

```json
[
  {"code": "bo", "dir": "piper_bo", "label": "藏语", "engine": "vits", "sid": 0},
  {"code": "yue", "dir": "vits_yue_custom", "label": "粤语（新音色）", "engine": "vitslex"}
]
```

目录自动发现的规则：`tts/piper_<码>` 或 `tts/mms_<码>`，里面 `model.onnx` 必须
**大于 1 MB**（`TtsVoices.packDir()` 的硬性判断），Piper 还必须带 `tokens.txt`。

---

## 七、验证清单

交付前逐条过一遍，任何一条不过都不要提交。

### TTS

- [ ] 短句（5 字）能出声，不是噪声、不是空白
- [ ] 长句（30 字以上）能完整读完，不是只有开头零点几秒
- [ ] 数字、标点、英文混排不会崩（`2025年3月`、`OK`）
- [ ] 连续 10 句都正常（个别句子崩说明字符覆盖有洞）
- [ ] 用 Word Error Rate 反查：把你合成的音频送回 ASR，识别结果与原文比对，
      CER < 15% 说明发音可懂（只需相对值，不必精确）
- [ ] 至少两人试听，确认"听起来像这门语言"，不是"像隔壁语言"

### ASR

- [ ] 留出集 CER < 15%
- [ ] 手机实录（不是从评测集直接喂）也能识别
- [ ] 安静环境与嘈杂环境各测 20 句
- [ ] 空音频/纯噪声不会输出幻觉文本

### MT

- [ ] 双向都测（A→B 和 B→A）
- [ ] 往返一致性：A→B→A 的语义不应偏移（你之前遇到的
      "Can you hear me" → 维语 → "are you listening to me" 就是典型的往返漂移）
- [ ] 至少 100 句人工抽检，错误率可接受
- [ ] 原模型已覆盖的语言回测，确认没有退化（微调后必做）

### 端到端

- [ ] 真机：说一句 → 识别 → 翻译 → 朗读，全链路一次通过
- [ ] 连续对话 5 轮不出错
- [ ] 断网状态下全部功能正常（这是本项目的底线）

---

## 八、常见坑

**1. espeak 不支持你的语言，但你还是训了 Piper**
`config.json` 的 `phoneme_id_map` 会是空的或只有几个符号，训出来的模型只会发"啊"。
先跑 `espeak-ng -v <码> -w t.wav "test"` 验证。

**2. 采样率不对**
用 48 kHz 数据训 22.05 kHz 模型，模型学到的是"慢放"的语音。
预处理时一定显式 `--sample-rate 22050`，让它重采样，不要相信源文件。

**3. 目录多套了一层**
`tts/piper_bo/piper_bo/model.onnx` 是错的，必须是 `tts/piper_bo/model.onnx`。

**4. `model.onnx` 小于 1 MB**
`TtsVoices.packDir()` 会直接判定无效并静默跳过，界面上什么都不会出现。
导出的模型通常 50～150 MB，如果你的是几百 KB，说明导出失败或只导了配置。

**5. 忘记 `tokens.txt`**
Piper 包只有 `model.onnx` 时会被判未就绪。用 A1 步骤 4 的脚本从 `config.json` 生成。

**6. Whisper 模型太小被拒**
encoder < 80 MB 或 decoder < 200 MB 会被 `AsrStore.isReady()` 判为未就绪。
tiny/base 不满足，从 small 起。

**7. `voices.json` 语法错**
App 会静默吞掉解析异常（只写 log），表现是"文件明明在，语言没出现"。
用 `python -m json.tool voices.json` 校验，注意最后一项不能有逗号。

**8. 粤语词典 OOV**
`lexicon.txt` 缺词会被跳过，长句输出变成零点几秒。用长句测，别用"你好"测。

**9. 以为放了文件就生效**
App 启动时扫描一次并缓存签名（文件 mtime + 目录列表）。
必须**完全退出**（从最近任务划掉）再打开，仅返回桌面不算。

---

## 九、参考资料

**TTS**

- Piper 训练文档：<https://github.com/rhasspy/piper/blob/master/TRAINING.md>
- Piper 音色库：<https://github.com/rhasspy/piper/blob/master/VOICES.md>
- MMS-TTS 模型族：<https://huggingface.co/facebook/mms-tts>
- sherpa-onnx VITS 导出：<https://k2-fsa.github.io/sherpa/onnx/tts/>
- icefall VITS recipe（从零训）：<https://k2-fsa.github.io/icefall/recipes/TTS/ljspeech/vits.html>

**ASR**

- Whisper 微调：<https://github.com/huggingface/blog/blob/main/fine-tune-whisper.md>
- sherpa-onnx Whisper 导出：<https://k2-fsa.github.io/sherpa/onnx/pretrained_models/whisper/export-onnx.html>
- Omnilingual ASR（多语 CTC）：<https://github.com/facebookresearch/omnilingual-asr>
- XLS-R 微调：<https://huggingface.co/docs/transformers/model_doc/xls_r>

**MT**

- NLLB-200 语言码表：<https://github.com/facebookresearch/flores/blob/main/flores200/README.md>
- Hy-MT 官方训练配置：<https://github.com/Tencent-Hunyuan/Hy-MT2/tree/main/train>
- llama.cpp GGUF 量化：<https://github.com/ggerganov/llama.cpp>

**本项目内相关实现**

- 音色注册：`android/app/src/main/java/com/zzh/translator/tts/Speaker.kt`
- MMS 字符表（硬编码处）：`android/app/src/main/java/com/zzh/translator/tts/MmsTts.kt`
- Whisper 接入与体积门槛：`android/app/src/main/java/com/zzh/translator/asr/AsrStore.kt`
- 识别路由：`android/app/src/main/java/com/zzh/translator/asr/LiveEngine.kt`
- 网页端语言映射：`api/lang_extra.py`、`api/hymt3.py`
- 模型落位：`android/app/src/main/java/com/zzh/translator/translate/ModelBundle.kt`

---

有问题先开 [Issue](https://github.com/ubiquto/Polyglothz/issues)，附上：语言、资源类型、
数据量、许可证、你走到哪一步卡住。我们会尽量给到具体的接入建议。
