# 参与贡献 · Contributing

这个项目的两条主线：

- **`android/`** — 主体。装在手机上的离线语音翻译 App，模型与音色都打包在本地。
- **`api/`** — 桌面参考实现。同一套模型在电脑上跑，方便试模型、批量试译、对比音色。

两边互不依赖，改哪边都不用顾另一边。

---

## 四个最容易帮上忙的方向

| 你想做的事 | 从哪开始 |
|---|---|
| **加一种语言 / 上传自己录的音色包** | [docs/contributing-languages.md](docs/contributing-languages.md) |
| **自己训练 TTS / ASR / 翻译模型** | [中文](docs/adding-language-resources.zh.md) · [English](docs/adding-language-resources.en.md) |
| **报一个能复现的问题** | [Bug report](https://github.com/ubiquto/Polyglothz/issues/new?template=bug_report.yml) |
| **提一个新能力** | [Feature request](https://github.com/ubiquto/Polyglothz/issues/new?template=feature_request.yml) |

音色包和语言包不需要改代码：目录按 `piper_<语言码>` / `mms_<语言码>` 命名放进
App 的 `files/tts/` 下，重启就会出现在下拉框里。所以**没有 Kotlin 经验也能贡献语言**。

---

## 提代码

1. Fork 后开分支：

   ```bash
   git checkout -b feat/short-description
   ```

2. 一个 PR 只做一件事。行为变了就顺手改文档，别让文档和代码对不上。

3. **本地验证**

   Android（需要 JDK 17 + Android SDK）：

   ```powershell
   $env:JAVA_HOME='<你的 jbr 路径>'
   & '<gradle>\bin\gradle.bat' -p android assembleDebug
   ```

   装到真机后至少走一遍：同传页说一句 → 翻译页输入一句 → 朗读页换一个音色 → 设置页能改东西。

   服务端：

   ```powershell
   .\scripts\run.ps1          # -> http://127.0.0.1:8000/ui
   ```

   ```bash
   curl -X POST http://127.0.0.1:8000/translate \
     -H "X-API-Key: $API_SECRET_KEY" \
     -H "Content-Type: application/json" \
     -d '{"text":"你好，很高兴认识你","target_lang":"uyghur"}'
   ```

   端点级自检：`python scripts/api_smoke.py`。

4. 提交信息写清做了什么：

   ```
   feat: 朗读页支持自定义音色目录
   fix: 维语长句在 400 字符切块后丢句尾
   docs: 补充 Piper 音色包的命名规则
   ```

---

## 约定

- **Python**：类型标注写全，新代码每行不超过 100 字符，注释说"为什么"而不是"是什么"。
- **Kotlin**：跟随现有结构（`asr/`、`translate/`、`tts/`、`audio/`），新增引擎做成接口实现，不要写进 `MainActivity`。
- **音频相关**：以真机听感为准。频谱图和 MOS 分数只作参考，别拿指标压过耳朵。
- **不要提交**：模型权重（`models/`）、音色包、`.env`、APK（`dist/`）——`.gitignore` 已挡住，别用 `-f` 强推。

---

## 许可

提交即表示同意你的贡献以 [MIT](LICENSE) 发布。

注意：仓库里分发的第三方模型有各自的许可（NLLB、MMS、XLS-R 是 CC-BY-NC 4.0，仅限非商业），
详见 [README 的资源表](README.zh-CN.md#用到的开源资源)。贡献代码不改变这些条款。
