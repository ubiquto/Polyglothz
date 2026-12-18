package com.zzh.translator

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale

/**
 * The interface language. The Compose UI was written with Chinese literals, so
 * the Chinese text doubles as the lookup key: every visible string is wrapped
 * in [t] and the map below only has to carry the English version. A missing
 * entry falls back to the Chinese text rather than showing a key, which keeps
 * an untranslated corner usable instead of broken.
 *
 * [lang] is a Compose state, so a screen that calls [t] subscribes to it and
 * redraws the moment the user switches language.
 */
object I18n {

    const val AUTO = "auto"
    const val ZH = "zh"
    const val EN = "en"

    private const val PREFS = "ui"
    private const val KEY = "lang"

    var lang by mutableStateOf(ZH)
        private set

    /** The raw setting: "auto", "zh" or "en". */
    var mode by mutableStateOf(AUTO)
        private set

    fun load(context: Context) {
        mode = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, AUTO) ?: AUTO
        lang = resolve(context, mode)
    }

    fun setMode(context: Context, value: String) {
        mode = value
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, value).apply()
        lang = resolve(context, value)
    }

    private fun resolve(context: Context, value: String): String = when (value) {
        ZH -> ZH
        EN -> EN
        else -> {
            val system = (context.resources.configuration.locales[0] ?: Locale.getDefault())
                .language
            if (system.startsWith("zh")) ZH else EN
        }
    }

    fun t(zh: String, vararg args: Any): String {
        val raw = if (lang == ZH) zh else EN_MAP[zh] ?: zh
        return if (args.isEmpty()) raw else String.format(raw, *args)
    }

    private val EN_MAP: Map<String, String> = mapOf(
        // bottom navigation
        "同传" to "Interpreter",
        "翻译" to "Translate",
        "朗读" to "Speech",
        "设置" to "Settings",

        // app shell
        "正在解压内置语音包 %d%%" to "Unpacking built-in voices… %d%%",

        // interpreter
        "选一边说话，说完会自动翻译并朗读" to "Pick a side and speak; it is translated and read back automatically",
        "（翻译失败）" to "(translation failed)",
        "正在朗读译文…" to "Reading the translation…",
        "正在听…" to "Listening…",
        "没听清，请再说一次" to "Didn't catch that — please say it again",
        "麦克风：%s" to "Microphone: %s",
        "尚未录音" to "not recording yet",
        "原始（无降噪）" to "raw (no noise suppression)",
        "麦克风（系统默认）" to "microphone (system default)",
        "语音识别（带降噪）" to "voice recognition (with noise suppression)",
        "已暂停，点下面按钮继续" to "Paused — tap a button below to resume",
        "正在翻译…" to "Translating…",
        "没有麦克风权限，无法拾音" to "No microphone permission — cannot record",
        "识别所选文件…" to "Recognising the chosen file…",
        "文件识别失败：%s" to "Could not recognise the file: %s",
        "已暂停" to "Paused",
        "正在收尾，最后一句仍在翻译…" to "Finishing — the last sentence is still being translated…",
        "麦克风收不到声音，请退出其他录音应用后重试" to
            "The microphone is returning silence — close any other recording app and try again",
        "已清空" to "Cleared",
        "面对面同传" to "Live interpreting",
        "朗读开" to "Voice on",
        "朗读关" to "Voice off",
        "清空" to "Clear",
        "从文件识别" to "Recognise from file",
        "手机放桌上：\n点下面的按钮，说一句话\n译文会自动念给对方听" to
            "Put the phone on the table:\ntap a button below and say one sentence —\nthe translation is read out to the other side",
        "停止" to "Stop",
        "说 %s" to "Speak %s",
        "翻译中…" to "Translating…",

        // text translation
        "文字翻译" to "Text translation",
        "自动检测" to "Auto-detect",
        "原文" to "Source",
        "输入要翻译的文本" to "Text to translate",
        "译文" to "Translation",
        "复制" to "Copy",
        "▶ 读" to "▶ Read",
        "已复制译文" to "Translation copied",
        "朗读中…" to "Reading…",
        "已朗读（%s）" to "Read aloud (%s)",
        "朗读失败：%s" to "Playback failed: %s",
        "朗读失败：%s 没能合成音频" to "Playback failed: %s could not synthesise audio",
        "这个语言没有可用音色：系统语音不支持 %s，本地也没有对应语音包" to
            "No voice for this language: system TTS does not support %s and there is no bundled voice pack",
        "未检测到翻译模型（需要 %s，约 1.1 GB）" to "No translation model (needs %s, about 1.1 GB)",
        "翻译模型尚未导入，请到「设置」导入 GGUF" to "Translation model not imported — import the GGUF under Settings",
        "翻译返回空结果" to "The engine returned nothing",
        "与原文相同：该文本已是%s，切换「目标语言」再试" to
            "Identical to the source: the text is already %s — pick another target language",
        "耗时 %d ms" to "Took %d ms",
        "翻译失败：%s" to "Translation failed: %s",

        // speech page
        "选择语言" to "Language",
        "试听文本" to "Sample text",
        "强制本地音色" to "Force bundled voice",
        "中止" to "Stop",
        "已中止朗读" to "Playback stopped",
        "文本不是%s，正在自动转译…" to "The text is not %s — translating it first…",
        "这个语言还没有可用音色" to "This language has no usable voice yet",
        "已自动译为%s：%s\n播放完毕（%s）" to "Auto-translated to %s: %s\nFinished (%s)",
        "播放完毕（手机系统语音）" to "Finished (system TTS)",
        "播放完毕（本地音色 %s）" to "Finished (bundled voice: %s)",

        // settings
        "设备与模型信息" to "Device and model info",
        "关于本应用" to "About this app",
        "知道了" to "Got it",
        "点点我" to "Tap me",
        "让不同语言的人，直接说话" to "So people speaking any language can just talk",
        "这款软件致力于尽可能让不同语言的人能够沟通交流，完全免费，禁止倒卖！" to
            "This app exists so that people speaking different languages can understand each other. " +
            "It is completely free — reselling it is prohibited.",
        "有任何问题，欢迎沟通交流 :)" to "Any question or suggestion? I would love to hear from you :)",
        "联系作者 →" to "Contact the author →",
        "已复制" to "Copied",
        "导入进度 %d%%" to "Import %d%%",
        "正在解压内置语音包 %d%%" to "Unpacking bundled voices %d%%",
        "正在释放内置模型 %d%%（约 1.7 GB，只需一次）" to
            "Unpacking bundled models %d%% (about 1.7 GB, one time only)",
        "模型管理" to "Models",
        "%d / 4 个模型已就绪" to "%d / 4 models ready",
        "%d / 3 个必需模型已就绪" to "%d / 3 required models ready",
        "翻译模型（GGUF）" to "Translation model (GGUF)",
        "多语言识别（Whisper）" to "Multilingual ASR (Whisper)",
        "维吾尔语识别（CTC）" to "Uyghur ASR (CTC)",
        "通用回退识别（Omni 1B）" to "Generic fallback ASR (Omni 1B)",
        "加载翻译模型到内存" to "Load translation model into RAM",
        "首次翻译会自动加载，这里可手动预热" to
            "Loads on the first translation; preload it here",
        "已就绪 · %s MB" to "Ready · %s MB",
        "未导入" to "Not installed",
        "未导入，无法翻译" to "Not installed — translation unavailable",
        "未导入，维语将回退到通用模型" to
            "Not installed — Uyghur falls back to the generic model",
        "可选，仅在专用模型缺失时使用" to
            "Optional — only used when a dedicated model is missing",
        "导入" to "Import",
        "加载" to "Load",
        "导入翻译模型（GGUF）" to "Import translation model (GGUF)",
        "重新导入多语言识别模型" to "Re-import multilingual ASR model",
        "导入多语言识别模型（Whisper）" to "Import multilingual ASR model (Whisper)",
        "正在加载翻译模型到内存…" to "Loading the translation model…",
        "翻译模型已加载，可以开始翻译" to "Model loaded — ready to translate",
        "加载失败，请确认 GGUF 完整" to "Load failed — check that the GGUF is complete",
        "加载中…" to "Loading…",
        "加载翻译模型" to "Load translation model",
        "正在导入识别模型…" to "Importing the ASR model…",
        "识别模型导入完成，共 %s MB" to "ASR model imported — %s MB total",
        "正在导入维吾尔语识别模型…" to "Importing the Uyghur ASR model…",
        "正在准备识别…" to "Preparing the recogniser…",
        "维吾尔语识别模型导入完成，共 %s MB" to "Uyghur ASR model imported — %s MB total",
        "重新导入维吾尔语识别模型（Omni 1B）" to "Re-import Uyghur ASR model (Omni 1B)",
        "导入维吾尔语识别模型（Omni 1B · 约 1 GB）" to
            "Import Uyghur ASR model (Omni 1B · about 1 GB)",
        "正在导入模型…" to "Importing the model…",
        "导入完成，共 %s MB" to "Imported — %s MB total",
        "界面语言" to "App language",
        "跟着系统" to "Follow system",
        "中文" to "中文",

        // diagnostics
        "‹ 返回" to "‹ Back",
        "识别：中文 Paraformer（已内置 216.8 MB）+ Silero VAD 自动断句" to
            "ASR: Chinese Paraformer (bundled, 216.8 MB) + Silero VAD segmentation",
        "多语言识别：Whisper small int8 已就绪 · %s MB" to "Multilingual ASR: Whisper small int8 ready · %s MB",
        "多语言识别：未导入（英文等语言需要 Whisper，约 375 MB）" to
            "Multilingual ASR: not imported (English and others need Whisper, about 375 MB)",
        "维吾尔语识别：CTC 专用模型已就绪 · %s MB" to
            "Uyghur ASR: dedicated CTC model ready · %s MB",
        "维吾尔语识别：未导入（CTC 专用模型，约 302 MB）" to
            "Uyghur ASR: not imported (dedicated CTC model, about 302 MB)",
        "通用回退识别：Omni 1B int8 已就绪 · %s MB" to
            "Generic fallback ASR: Omni 1B int8 ready · %s MB",
        "通用回退识别：未导入（Omni 1B，约 1 GB，可选）" to
            "Generic fallback ASR: not imported (Omni 1B, about 1 GB, optional)",
        "维吾尔语识别：Omni 1B int8 已就绪 · %s MB" to "Uyghur ASR: Omni 1B int8 ready · %s MB",
        "维吾尔语识别：未导入（Omni 1B，约 1 GB）" to
            "Uyghur ASR: not imported (Omni 1B, about 1 GB)",
        "测试维吾尔语识别（内置示例）" to "Test Uyghur ASR (built-in sample)",
        "识别中（首次要加载约 1 GB 模型，请等几秒）…" to
            "Recognising — the 1 GB model loads on first use, give it a few seconds…",
        "翻译：Hy-MT3-1.8B Q4_K_M 已就绪 · %s MB" to "Translation: Hy-MT3-1.8B Q4_K_M ready · %s MB",
        "翻译：未导入模型（需要约 1.1 GB 的 GGUF）" to "Translation: no model (needs about 1.1 GB GGUF)",
        "手机系统语音：%s" to "System TTS: %s",
        "本地音色：已就绪 %s 种，系统语音不支持的语言由这些包顶上" to
            "Bundled voices: %s ready — they cover the languages system TTS lacks",
        "检测中…" to "checking…"
    )
}

/** Shorthand so screens read `t("...")` instead of `I18n.t("...")`. */
internal fun t(zh: String, vararg args: Any): String = I18n.t(zh, *args)
