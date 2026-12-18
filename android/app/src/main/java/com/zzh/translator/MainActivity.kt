package com.zzh.translator

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.InsertDriveFile
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.Translate
import androidx.compose.material.icons.filled.VolumeUp
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.window.Dialog
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.zzh.translator.asr.AsrStore
import com.zzh.translator.asr.OmniStore
import com.zzh.translator.asr.UgStore
import com.zzh.translator.asr.UgScript
import com.zzh.translator.asr.LiveEngine
import com.zzh.translator.audio.AudioCapture
import com.zzh.translator.audio.WavReader
import com.zzh.translator.translate.Langs
import com.zzh.translator.translate.ModelBundle
import com.zzh.translator.translate.ModelStore
import com.zzh.translator.translate.ScriptFit
import com.zzh.translator.tts.Speaker
import com.zzh.translator.tts.SystemTts
import com.zzh.translator.tts.TtsVoices
import com.zzh.translator.tts.VoiceInstaller
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

private val mtLock = Any()

/** Language name for the interface: Latin script when the UI is English, the
 *  Chinese name otherwise, so "中文" never sits inside an English screen. */
private fun langLabel(code: String): String =
    if (I18n.lang == I18n.EN) Langs.option(code) else Langs.display(code)

/** Row label inside the pickers. The list is ordered A-Z by Latin name, so the
 *  Latin name leads; a Chinese interface gets a Chinese note after it, which is
 *  what makes 粤语 findable where "Cantonese" sorts. */
private fun menuLabel(code: String): String {
    val latin = Langs.option(code)
    if (I18n.lang == I18n.EN) return latin
    val zh = Langs.zhName(code) ?: return latin
    return if (zh == latin) latin else latin + "  " + zh
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Read the interface language before the first frame so the UI never
        // flashes Chinese on an English phone.
        I18n.load(this)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme()) {
                TranslatorApp()
            }
        }
    }
}

private enum class Tab(private val zh: String) {
    Talk("同传"),
    Translate("翻译"),
    Speak("朗读"),
    Settings("设置");

    fun label(): String = t(zh)
}

@Composable
private fun TranslatorApp() {
    var tab by remember { mutableStateOf(Tab.Talk) }
    val tabStates = rememberSaveableStateHolder()
    val context = LocalContext.current
    var unpackPct by remember { mutableStateOf(-1) }
    var unpackText by remember { mutableStateOf("") }

    // The APK carries every voice pack; unpack them once in the background so
    // the first launch ends with a fully offline app.
    LaunchedEffect(Unit) {
        if (VoiceInstaller.hasBundled(context) && !VoiceInstaller.isReady(context)) {
            unpackText = t("正在解压内置语音包 %d%%", 0)
            unpackPct = 0
            withContext(Dispatchers.IO) {
                VoiceInstaller.ensure(context) { p ->
                    unpackPct = p
                    unpackText = t("正在解压内置语音包 %d%%", p)
                }
            }
            unpackPct = -1
            unpackText = ""
        }
        // A bundled build also carries the four model sets. Copying them to the
        // paths the stores read is what makes "send one APK" enough — no import
        // step, no file picker, nothing for the recipient to get wrong.
        if (ModelBundle.hasBundled(context) && !ModelBundle.isReady(context)) {
            unpackText = t("正在释放内置模型 %d%%（约 1.7 GB，只需一次）", 0)
            unpackPct = 0
            withContext(Dispatchers.IO) {
                ModelBundle.ensure(context) { p ->
                    unpackPct = p
                    unpackText = t("正在释放内置模型 %d%%（约 1.7 GB，只需一次）", p)
                }
            }
            unpackPct = -1
            unpackText = ""
        }
    }

    Scaffold(
        bottomBar = {
            NavigationBar {
                Tab.values().forEach { item ->
                    NavigationBarItem(
                        selected = tab == item,
                        onClick = { tab = item },
                        icon = { Icon(iconFor(item), contentDescription = item.label()) },
                        label = { Text(item.label(), fontSize = 11.sp) }
                    )
                }
            }
        }
    ) { inner ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(inner)
        ) {
            if (unpackPct >= 0) {
                Card(modifier = Modifier.fillMaxWidth().padding(12.dp)) {
                    Column(modifier = Modifier.padding(12.dp)) {
                        Text(unpackText, fontSize = 12.sp)
                        Spacer(Modifier.height(6.dp))
                        LinearProgressIndicator(
                            progress = unpackPct / 100f,
                            modifier = Modifier.fillMaxWidth()
                        )
                    }
                }
            }
            when (tab) {
                // Each tab keeps its own state across switches. Without the
                // holder a plain `when` tears the screen down on every switch,
                // so a chosen target language silently fell back to English and
                // the picker looked like it had lost the language.
                Tab.Translate -> tabStates.SaveableStateProvider("translate") {
                    TranslateScreen()
                }

                Tab.Talk -> tabStates.SaveableStateProvider("talk") { TalkScreen() }
                Tab.Speak -> tabStates.SaveableStateProvider("speak") { SpeakScreen() }
                Tab.Settings -> tabStates.SaveableStateProvider("settings") { SettingsScreen() }
            }
        }
    }
}

private fun iconFor(tab: Tab) = when (tab) {
    Tab.Translate -> Icons.Filled.Translate
    Tab.Talk -> Icons.Filled.Mic
    Tab.Speak -> Icons.Filled.VolumeUp
    Tab.Settings -> Icons.Filled.Settings
}

/** One spoken turn. [who] is 0 for language A, 1 for language B. */
private data class Turn(
    val who: Int,
    val original: String,
    val translated: String = "",
    val pending: Boolean = false
)

@Composable
private fun TalkScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var langA by remember { mutableStateOf("zh") }
    var langB by remember { mutableStateOf("en") }
    var menuA by remember { mutableStateOf(false) }
    var menuB by remember { mutableStateOf(false) }

    // -1 = idle, 0 = listening for A, 1 = listening for B
    var listeningSide by remember { mutableStateOf(-1) }
    // Which side the microphone was last opened for. Releasing the button must
    // not throw away the sentence that was still being recognised at that
    // moment: the tail is flushed after stop() and has to be attributed to the
    // person who just spoke, not dropped because listeningSide went back to -1.
    var lastSide by remember { mutableStateOf(-1) }
    var autoSpeak by remember { mutableStateOf(true) }
    var fileBusy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf(t("选一边说话，说完会自动翻译并朗读")) }

    val turns = remember { mutableStateListOf<Turn>() }
    val engine = remember { LiveEngine(context) }
    val listState = rememberLazyListState()

    var starting by remember { mutableStateOf(false) }

    fun otherOf(side: Int) = if (side == 0) langB else langA

    // The Omnilingual graph for Uyghur is ~1 GB and takes seconds to map, so
    // recognition is started on a worker thread. Doing it inline freezes the
    // window long enough that Android starts flashing "not responding".
    fun startListening(side: Int) {
        if (starting) return
        starting = true
        lastSide = side
        scope.launch {
            status = t("正在准备识别…")
            val code = if (side == 0) langA else langB
            val ok = withContext(Dispatchers.IO) { engine.start(code) }
            listeningSide = if (ok) side else -1
            starting = false
        }
    }

    fun speakOut(text: String, code: String) {
        if (!Speaker.isReady(context, code)) return
        scope.launch { withContext(Dispatchers.IO) { Speaker.speak(context, text, code) } }
    }

    fun runTurn(index: Int) {
        val side = turns[index].who
        val source = turns[index].original
        val target = otherOf(side)
        scope.launch {
            val out = withContext(Dispatchers.IO) {
                synchronized(mtLock) {
                    runCatching {
                        val mt = Models.translate(context) ?: return@runCatching ""
                        mt.translate(source, target)
                    }.getOrDefault("")
                }
            }
            turns[index] = turns[index].copy(
                translated = out.ifBlank { t("（翻译失败）") },
                pending = false
            )
            if (autoSpeak && out.isNotBlank() && Speaker.isReady(context, target)) {
                // Mute the mic while the phone speaks, otherwise the transcriber
                // hears the synthesized voice and loops.
                val resumeSide = listeningSide
                if (resumeSide >= 0) {
                    listeningSide = -1
                    engine.stop()
                }
                status = t("正在朗读译文…")
                withContext(Dispatchers.IO) { Speaker.speak(context, out, target) }
                if (resumeSide >= 0) {
                    delay(250)
                    startListening(resumeSide)
                }
            }
            status = if (listeningSide >= 0) t("正在听…") else t("已停止")
        }
    }

    engine.onStatus = { status = it }
    engine.onUtterance = { text ->
        // After the stop button, listeningSide is already -1 but the engine is
        // still flushing what was said: keep the turn, translate it, and only
        // then settle on "已停止".
        val side = if (listeningSide >= 0) listeningSide else lastSide
        if (side >= 0) {
            turns.add(Turn(side, text, pending = true))
            status = t("正在翻译…")
            runTurn(turns.size - 1)
        }
    }

    val requestMic = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            startListening(0)
        } else {
            status = t("没有麦克风权限，无法拾音")
        }
    }

    val pickFile = rememberLauncherForActivityResult(
        ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        fileBusy = true
        status = t("识别所选文件…")
        scope.launch {
            val text = withContext(Dispatchers.IO) {
                runCatching {
                    val file = copyToCache(context, uri)
                    val pcm = WavReader.read(file)
                    // Uyghur has no Whisper head, so when either side is set to
                    // it the Omnilingual graph is the only recogniser that can
                    // produce Uyghur text at all.
                    val wantsUg = langA.startsWith("ug") || langB.startsWith("ug")
                    val omni = if (wantsUg) Models.asrOmni(context) else null
                    // Otherwise a picked file can be in any language, so prefer
                    // Whisper: it detects the language itself. Paraformer is the
                    // fallback while the Whisper graphs have not been imported.
                    val multi = Models.asrMulti(context)
                    val recognized = if (omni != null) {
                        UgScript.toArabic(omni.transcribe(pcm.samples, pcm.sampleRate))
                    } else if (multi != null) {
                        multi.transcribe(pcm.samples, pcm.sampleRate)
                    } else {
                        Models.asrZh(context).transcribe(pcm.samples, pcm.sampleRate)
                    }
                    recognized.trim()
                }.getOrElse { e ->
                    t("文件识别失败：%s", e.message ?: e.javaClass.simpleName)
                }
            }
            turns.add(Turn(0, text, pending = true))
            status = t("正在翻译…")
            runTurn(turns.size - 1)
            fileBusy = false
        }
    }

    LaunchedEffect(turns.size) {
        if (turns.isNotEmpty()) listState.animateScrollToItem(turns.size - 1)
    }

    DisposableEffect(Unit) {
        onDispose {
            engine.stop()
            Speaker.stop()
        }
    }

    fun toggleSide(side: Int) {
        if (listeningSide == side) {
            listeningSide = -1
            // The engine keeps translating what it already heard, so the label
            // says so instead of a flat "paused" that reads as "your sentence
            // was thrown away".
            status = t("正在收尾，最后一句仍在翻译…")
            engine.stop()
            return
        }
        engine.stop()
        val granted = context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (!granted) {
            requestMic.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        listeningSide = side
        startListening(side)
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            // The English title is much wider than the Chinese one and used to
            // collide with the controls on the right, so it takes the slack and
            // truncates instead of pushing them out of the row.
            Text(
                t("面对面同传"),
                fontSize = 17.sp,
                fontWeight = FontWeight.SemiBold,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f)
            )
            Spacer(Modifier.width(8.dp))
            Text(
                if (autoSpeak) t("朗读开") else t("朗读关"),
                fontSize = 12.sp,
                color = if (autoSpeak) MaterialTheme.colorScheme.primary
                else MaterialTheme.colorScheme.outline,
                modifier = Modifier.clickable { autoSpeak = !autoSpeak }
            )
            Spacer(Modifier.width(10.dp))
            Text(
                t("清空"),
                fontSize = 12.sp,
                color = MaterialTheme.colorScheme.outline,
                modifier = Modifier.clickable {
                    turns.clear()
                    status = t("已清空")
                }
            )
            IconButton(
                onClick = { if (!fileBusy) pickFile.launch("audio/*") },
                enabled = !fileBusy
            ) {
                Icon(Icons.Filled.InsertDriveFile, contentDescription = t("从文件识别"))
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center
        ) {
            Box {
                LangChip(langLabel(langA), onClick = { menuA = true })
                DropdownMenu(expanded = menuA, onDismissRequest = { menuA = false }) {
                    // Ordering stays A-Z by Latin name (UI_ORDER), but the row
                    // itself is written in the interface language: a Chinese UI
                    // has to offer 粤语, not only "Cantonese", or it reads as a
                    // missing language.
                    Langs.UI_ORDER.forEach { (code, _) ->
                        DropdownMenuItem(
                            text = { Text(menuLabel(code), fontSize = 14.sp) },
                            onClick = {
                                langA = code
                                menuA = false
                            }
                        )
                    }
                }
            }
            Text("  ⇄  ", fontSize = 14.sp)
            Box {
                LangChip(langLabel(langB), onClick = { menuB = true })
                DropdownMenu(expanded = menuB, onDismissRequest = { menuB = false }) {
                    // Ordering stays A-Z by Latin name (UI_ORDER), but the row
                    // itself is written in the interface language: a Chinese UI
                    // has to offer 粤语, not only "Cantonese", or it reads as a
                    // missing language.
                    Langs.UI_ORDER.forEach { (code, _) ->
                        DropdownMenuItem(
                            text = { Text(menuLabel(code), fontSize = 14.sp) },
                            onClick = {
                                langB = code
                                menuB = false
                            }
                        )
                    }
                }
            }
        }

        Text(status, fontSize = 12.sp, color = MaterialTheme.colorScheme.outline)

        if (turns.isEmpty()) {
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    t("手机放桌上：\n点下面的按钮，说一句话\n译文会自动念给对方听"),
                    fontSize = 13.sp,
                    color = MaterialTheme.colorScheme.outline
                )
            }
        } else {
            LazyColumn(
                state = listState,
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                itemsIndexed(turns) { index, turn ->
                    TurnCard(
                        turn = turn,
                        langA = langA,
                        langB = langB,
                        onSpeak = {
                            val code = if (turn.who == 0) langB else langA
                            speakOut(turn.translated, code)
                        }
                    )
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            SideButton(
                modifier = Modifier.weight(1f),
                label = langLabel(langA),
                active = listeningSide == 0,
                onClick = { toggleSide(0) }
            )
            SideButton(
                modifier = Modifier.weight(1f),
                label = langLabel(langB),
                active = listeningSide == 1,
                onClick = { toggleSide(1) }
            )
        }
    }
}

@Composable
private fun SideButton(
    modifier: Modifier,
    label: String,
    active: Boolean,
    onClick: () -> Unit
) {
    Button(
        onClick = onClick,
        modifier = modifier.height(64.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = if (active) MaterialTheme.colorScheme.error
            else MaterialTheme.colorScheme.primary
        )
    ) {
        Icon(
            imageVector = if (active) Icons.Filled.Stop else Icons.Filled.Mic,
            contentDescription = null
        )
        Spacer(Modifier.width(6.dp))
        // English labels ("Speak Chinese") are longer than the Chinese ones, so
        // keep this on one line and let it shrink instead of wrapping.
        Text(
            if (active) t("停止") else t("说 %s", label),
            fontSize = 14.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
private fun TurnCard(
    turn: Turn,
    langA: String,
    langB: String,
    onSpeak: () -> Unit
) {
    val fromA = turn.who == 0
    val mine = if (fromA) Color(0xFFEDE7F6) else Color(0xFFE8F5E9)
    val srcName = if (fromA) langLabel(langA) else langLabel(langB)
    val dstName = if (fromA) langLabel(langB) else langLabel(langA)
    val context = LocalContext.current
    var copied by remember(turn.translated) { mutableStateOf(false) }

    // "已复制" is a transient confirmation, not a permanent state of the card.
    LaunchedEffect(copied) {
        if (copied) {
            delay(1600)
            copied = false
        }
    }

    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = mine),
        shape = RoundedCornerShape(14.dp)
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    modifier = Modifier
                        .width(4.dp)
                        .height(14.dp)
                        .background(if (fromA) Color(0xFF6750A4) else Color(0xFF2E7D32))
                )
                Spacer(Modifier.width(8.dp))
                Text(srcName, fontSize = 11.sp, color = MaterialTheme.colorScheme.outline)
                Spacer(Modifier.weight(1f))
                Text(dstName + " ▸", fontSize = 11.sp, color = MaterialTheme.colorScheme.outline)
            }
            Spacer(Modifier.height(6.dp))
            Text(turn.original, fontSize = 16.sp)
            Spacer(Modifier.height(8.dp))
            if (turn.pending) {
                Text(t("翻译中…"), fontSize = 13.sp, color = MaterialTheme.colorScheme.outline)
            } else {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        turn.translated,
                        fontSize = 16.sp,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        if (copied) t("已复制") else t("复制"),
                        fontSize = 12.sp,
                        color = if (copied) MaterialTheme.colorScheme.outline
                        else MaterialTheme.colorScheme.primary,
                        modifier = Modifier
                            .clickable {
                                if (turn.translated.isBlank()) return@clickable
                                val cm = context.getSystemService(Context.CLIPBOARD_SERVICE)
                                    as android.content.ClipboardManager
                                cm.setPrimaryClip(
                                    android.content.ClipData.newPlainText(
                                        "译文", turn.translated
                                    )
                                )
                                copied = true
                            }
                            .padding(start = 10.dp, top = 4.dp, bottom = 4.dp)
                    )
                    Text(
                        "▶",
                        fontSize = 14.sp,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier
                            .clickable { onSpeak() }
                            .padding(start = 10.dp)
                    )
                }
            }
        }
    }
}

private fun copyToCache(context: Context, uri: Uri): File {
    val out = File(context.cacheDir, "picker_input")
    context.contentResolver.openInputStream(uri)?.use { input ->
        out.outputStream().use { output -> input.copyTo(output) }
    }
    return out
}

@Composable
private fun TranslateScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    // saveable: the chosen pair and the text must survive a tab switch.
    var input by rememberSaveable { mutableStateOf("") }
    var output by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var srcCode by rememberSaveable { mutableStateOf("auto") }
    var targetCode by rememberSaveable { mutableStateOf("en") }
    var menuSrc by remember { mutableStateOf(false) }
    var menuTgt by remember { mutableStateOf(false) }
    var readNote by remember { mutableStateOf("") }
    // Timing belongs beside the translation, never inside it: anything appended
    // to [output] is also read aloud and copied to the clipboard.
    var elapsed by remember { mutableStateOf("") }

    val srcLabel = if (srcCode == "auto") t("自动检测") else langLabel(srcCode)

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(t("文字翻译"), fontSize = 20.sp, fontWeight = FontWeight.SemiBold)

        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Box {
                LangChip(srcLabel, onClick = { menuSrc = true })
                DropdownMenu(expanded = menuSrc, onDismissRequest = { menuSrc = false }) {
                    DropdownMenuItem(
                        text = { Text(t("自动检测"), fontSize = 14.sp) },
                        onClick = {
                            srcCode = "auto"
                            menuSrc = false
                        }
                    )
                    // Ordering stays A-Z by Latin name (UI_ORDER), but the row
                    // itself is written in the interface language: a Chinese UI
                    // has to offer 粤语, not only "Cantonese", or it reads as a
                    // missing language.
                    Langs.UI_ORDER.forEach { (code, _) ->
                        DropdownMenuItem(
                            text = { Text(menuLabel(code), fontSize = 14.sp) },
                            onClick = {
                                srcCode = code
                                menuSrc = false
                            }
                        )
                    }
                }
            }
            Text("→", fontSize = 14.sp)
            Box {
                LangChip(langLabel(targetCode), onClick = { menuTgt = true })
                DropdownMenu(expanded = menuTgt, onDismissRequest = { menuTgt = false }) {
                    // Ordering stays A-Z by Latin name (UI_ORDER), but the row
                    // itself is written in the interface language: a Chinese UI
                    // has to offer 粤语, not only "Cantonese", or it reads as a
                    // missing language.
                    Langs.UI_ORDER.forEach { (code, _) ->
                        DropdownMenuItem(
                            text = { Text(menuLabel(code), fontSize = 14.sp) },
                            onClick = {
                                targetCode = code
                                menuTgt = false
                            }
                        )
                    }
                }
            }
        }

        OutlinedTextField(
            value = input,
            onValueChange = { input = it },
            modifier = Modifier
                .fillMaxWidth()
                .height(130.dp),
            label = { Text(t("原文")) },
            placeholder = { Text(t("输入要翻译的文本")) }
        )

        Button(
            onClick = {
                if (input.isBlank() || busy) return@Button
                busy = true
                output = ""
                elapsed = ""
                scope.launch {
                    val text = input
                    val target = targetCode
                    val src = srcCode
                    val result = withContext(Dispatchers.IO) {
                        synchronized(mtLock) {
                            runCatching {
                                val mt = Models.translate(context)
                                    ?: return@runCatching (t("翻译模型尚未导入，请到「设置」导入 GGUF") to "")
                                val t0 = System.currentTimeMillis()
                                val body = mt.translate(text, target, srcHint = src, minChars = 1)
                                val dt = System.currentTimeMillis() - t0
                                // Second value is the side note shown under the
                                // "译文" label — kept out of [body] so the read
                                // aloud and copy actions never pick it up.
                                when {
                                    body.isBlank() -> t("翻译返回空结果") to ""
                                    body.trim() == text.trim() ->
                                        body to t(
                                            "与原文相同：该文本已是%s，切换「目标语言」再试",
                                            langLabel(target)
                                        )
                                    else -> body to t("耗时 %d ms", dt)
                                }
                            }.getOrElse { e ->
                                t("翻译失败：%s", e.message ?: e.javaClass.simpleName) to ""
                            }
                        }
                    }
                    output = result.first
                    elapsed = result.second
                    busy = false
                }
            },
            enabled = input.isNotBlank() && !busy,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(if (busy) t("翻译中…") else t("翻译"))
        }

        if (output.isNotBlank()) {
            Card {
                Column(modifier = Modifier.padding(14.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(t("译文"), fontSize = 12.sp, color = MaterialTheme.colorScheme.outline)
                        Spacer(Modifier.weight(1f))
                        Text(
                            t("复制"),
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.clickable {
                                if (output.isNotBlank()) {
                                    val cm = context.getSystemService(Context.CLIPBOARD_SERVICE)
                                        as android.content.ClipboardManager
                                    cm.setPrimaryClip(
                                        android.content.ClipData.newPlainText("译文", output)
                                    )
                                    readNote = t("已复制译文")
                                }
                            }
                        )
                        Spacer(Modifier.width(16.dp))
                        Text(
                            t("▶ 读"),
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.clickable {
                                val body = output
                                if (body.isBlank()) return@clickable
                                // Staying silent when nothing can speak is what
                                // made this look broken; say so up front.
                                if (!Speaker.isReady(context, targetCode)) {
                                    readNote = t(
                                        "这个语言没有可用音色：系统语音不支持 %s，本地也没有对应语音包",
                                        langLabel(targetCode)
                                    )
                                    return@clickable
                                }
                                readNote = t("朗读中…")
                                scope.launch {
                                    val ok = withContext(Dispatchers.IO) {
                                        Speaker.speak(context, body, targetCode)
                                    }
                                    readNote = if (ok) {
                                        t("已朗读（%s）", TtsVoices.label(targetCode))
                                    } else {
                                        t("朗读失败：%s 没能合成音频", TtsVoices.label(targetCode))
                                    }
                                }
                            }
                        )
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(output, fontSize = 16.sp)
                    // Timing and hints sit under the translation, never inside
                    // it: [output] is what gets read aloud and copied.
                    val notes = listOf(elapsed, readNote).filter { it.isNotEmpty() }
                    if (notes.isNotEmpty()) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            notes.joinToString("  ·  "),
                            fontSize = 11.sp,
                            color = MaterialTheme.colorScheme.outline
                        )
                    }
                }
            }
        }

        if (!ModelStore.isReady(context)) {
            Text(
                t("未检测到翻译模型（需要 %s，约 1.1 GB）", ModelStore.FILE_NAME),
                fontSize = 12.sp,
                color = MaterialTheme.colorScheme.outline
            )
        }
    }
}

@Composable
private fun LangChip(text: String, onClick: (() -> Unit)? = null) {
    val modifier = if (onClick != null) Modifier.clickable { onClick() } else Modifier
    Card(modifier = modifier) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(text, fontSize = 12.sp)
            if (onClick != null) {
                Spacer(Modifier.width(4.dp))
                Text("▾", fontSize = 10.sp, color = MaterialTheme.colorScheme.outline)
            }
        }
    }
}

/** Default audition line per language, so the sample matches the chosen voice. */
/** One fixed line per bundled voice: "hello, very glad to meet you". Keeping a
 *  single meaning lets the same sentence be compared across voices, and each
 *  entry is written in the language the voice actually speaks — auditioning a
 *  Japanese voice with Chinese text only produces noise. */
private val TTS_SAMPLES = mapOf(
    "zh" to "你好，很高兴见到你",
    // Cantonese: written in traditional characters so it is visually distinct
    // from Mandarin (the voice itself folds back to simplified before synthesis,
    // since its Jyutping lexicon is simplified-only).
    "yue" to "你好，好高興見到你",
    "en" to "Hello, very glad to meet you",
    "ja" to "こんにちは、お会いできてうれしいです",
    "ko" to "안녕하세요, 만나서 반갑습니다",
    "ru" to "Здравствуйте, очень рад вас видеть",
    "ar" to "مرحباً، سعيد جداً بلقائك",
    "fa" to "سلام، بسیار خوشحالم از آشنایی با شما",
    "fr" to "Bonjour, très heureux de vous rencontrer",
    "de" to "Hallo, sehr erfreut, dich kennenzulernen",
    "es" to "Hola, muy contento de conocerte",
    "pt" to "Olá, muito prazer em conhecer você",
    "it" to "Ciao, molto piacere di conoscerti",
    "ca" to "Hola, molt content de conèixer-te",
    "vi" to "Xin chào, rất vui được gặp bạn",
    "id" to "Halo, sangat senang bertemu denganmu",
    "th" to "สวัสดีค่ะ ยินดีที่ได้รู้จัก",
    "tr" to "Merhaba, tanıştığımıza çok memnun oldum",
    "nl" to "Hallo, heel blij je te ontmoeten",
    "lb" to "Moien, ganz schéin dech ze gesinn",
    "pl" to "Cześć, bardzo miło cię poznać",
    "cs" to "Ahoj, velmi rád tě poznávám",
    "sk" to "Ahoj, veľmi ma teší",
    "sl" to "Živjo, zelo vesel sem, da sem te spoznal",
    "sr" to "Здраво, веома ми је драго",
    "uk" to "Вітаю, дуже радий вас бачити",
    "sv" to "Hej, mycket trevligt att träffas",
    "da" to "Hej, meget rart at møde dig",
    "no" to "Hei, veldig hyggelig å møte deg",
    "fi" to "Hei, erittäin hauska tavata",
    "is" to "Halló, mjög gaman að hitta þig",
    "lt" to "Labas, labai malonu susipažinti",
    "lv" to "Sveiki, ļoti patīkami iepazīties",
    "cy" to "Helo, braf iawn cwrdd â chi",
    "el" to "Γεια σου, πολύ χαίρομαι που σε γνωρίζω",
    "hu" to "Szia, nagyon örvendek, hogy megismerhetlek",
    "ro" to "Bună, foarte încântat de cunoștință",
    "hi" to "नमस्ते, आपसे मिलकर बहुत खुशी हुई",
    "ne" to "नमस्ते, तपाईंलाई भेटेर धेरै खुसी लाग्यो",
    "ka" to "გამარჯობა, ძალიან მიხარია თქვენი გაცნობა",
    "kk" to "Сәлем, сізбен танысқаныма қуаныштымын",
    "sw" to "Habari, nimefurahi sana kukutana nawe",
    // Uyghur is a MMS character-level pack, so the sample must be in the Arabic
    // script the alphabet covers; Chinese text would reduce to blanks.
    "ug" to "ياخشىمۇسىز، سىزنى كۆرگىنىمدىن خۇشالمەن"
)

@Composable
private fun SpeakScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val zhSample = TTS_SAMPLES.getValue("zh")
    var text by remember { mutableStateOf(zhSample) }
    // Tracks the last line we filled in ourselves, so switching languages can
    // swap the sample without ever overwriting something the user typed.
    var sampleFor by remember { mutableStateOf(zhSample) }
    var note by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var code by remember { mutableStateOf("zh") }
    var installed by remember { mutableStateOf(emptyList<String>()) }
    var menuOpen by remember { mutableStateOf(false) }

    LaunchedEffect(code) {
        val s = TTS_SAMPLES[code]
        if (s != null && text == sampleFor) {
            text = s
            sampleFor = s
        }
    }

    // Which languages the phone's offline engine covers decides whether a
    // language needs a bundled voice pack; the installed list is what the
    // picker can actually audition.
    LaunchedEffect(Unit) {
        installed = withContext(Dispatchers.IO) {
            TtsVoices.supportedCodes(context).filter { TtsVoices.hasVoice(context, it) }
        }
    }

    fun run(forceLocal: Boolean) {
        if (busy || text.isBlank()) return
        val target = code
        val body0 = text.trim()
        busy = true
        // A voice carries its own phoneme set: reading Chinese with a Japanese
        // voice yields gibberish rather than accented speech. The script check
        // is pure string logic, so it is free, and only a real mismatch pulls
        // in the translation model.
        val needMt = !ScriptFit.matches(body0, target)
        note = if (needMt) t("文本不是%s，正在自动转译…", langLabel(target)) else t("朗读中…")
        scope.launch {
            var body = body0
            var translated = false
            val ok = withContext(Dispatchers.IO) {
                if (needMt) {
                    val mt = Models.translate(context)
                    if (mt != null) {
                        val t = synchronized(mtLock) { mt.translate(body0, target, minChars = 1) }
                        if (t.isNotBlank() && t.trim() != body0) {
                            body = t
                            translated = true
                        }
                    }
                }
                if (forceLocal) Speaker.speakLocal(context, body, target)
                else Speaker.speak(context, body, target)
            }
            busy = false
            note = when {
                !ok -> t("这个语言还没有可用音色")
                translated -> t(
                    "已自动译为%s：%s\n播放完毕（%s）",
                    langLabel(target),
                    body,
                    TtsVoices.label(target)
                )
                Speaker.lastEngine == "system" -> t("播放完毕（手机系统语音）")
                else -> t("播放完毕（本地音色 %s）", TtsVoices.label(target))
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(t("朗读"), fontSize = 20.sp, fontWeight = FontWeight.SemiBold)

        Text(t("选择语言"), fontSize = 13.sp, color = MaterialTheme.colorScheme.outline)
        // Alphabetical by display name, so the list keeps a predictable A-Z
        // order instead of the order the packs happen to be bundled in.
        val choices = remember(installed) { installed.sortedBy { Langs.option(it).lowercase() } }
        Box {
            LangChip(
                // The voice label used to carry "女声/男声"; now it normally just
                // repeats the language name, so drop the duplicate half.
                langLabel(code).let { d ->
                    val l = TtsVoices.label(code)
                    if (l == d) d else d + " · " + l
                },
                onClick = { menuOpen = true }
            )
            DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                for (c in choices) {
                    DropdownMenuItem(
                        text = {
                            Text(
                                Langs.option(c) + "  (" + c + ")  " + TtsVoices.label(c),
                                fontSize = 13.sp
                            )
                        },
                        onClick = {
                            code = c
                            menuOpen = false
                        }
                    )
                }
            }
        }

        OutlinedTextField(
            value = text,
            onValueChange = { text = it },
            modifier = Modifier
                .fillMaxWidth()
                .height(120.dp),
            label = { Text(t("试听文本")) }
        )

        Button(
            onClick = { run(false) },
            enabled = !busy,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(if (busy) t("朗读中…") else t("朗读"))
        }

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(
                onClick = { run(true) },
                enabled = !busy,
                modifier = Modifier.weight(1f)
            ) {
                Text(t("强制本地音色"), fontSize = 13.sp)
            }
            // Aborting has to reach into the playback loop: AudioTrack.write
            // blocks, so Speaker raises a flag the loop polls instead of
            // releasing the track from here.
            OutlinedButton(
                onClick = {
                    Speaker.stop()
                    busy = false
                    note = t("已中止朗读")
                },
                enabled = busy,
                modifier = Modifier.weight(1f)
            ) {
                Text(t("中止"), fontSize = 13.sp)
            }
        }

        if (note.isNotEmpty()) {
            Text(note, fontSize = 12.sp, color = MaterialTheme.colorScheme.outline)
        }
    }
}

/** One line of the model list: what it is, whether it is installed, and the
 *  single action that changes that. Kept flat on purpose — a dialog would hide
 *  the import progress bar behind another layer while a 300 MB copy runs. */
@Composable
private fun ModelRow(
    title: String,
    status: String,
    action: String,
    enabled: Boolean,
    onAction: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 14.dp, end = 8.dp, top = 10.dp, bottom = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(title, fontSize = 14.sp)
            Spacer(Modifier.height(2.dp))
            Text(status, fontSize = 11.5.sp, color = MaterialTheme.colorScheme.outline)
        }
        Spacer(Modifier.width(8.dp))
        OutlinedButton(
            onClick = onAction,
            enabled = enabled,
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 4.dp)
        ) {
            Text(action, fontSize = 12.5.sp)
        }
    }
}

@Composable
private fun SettingsScreen() {
    var showDiag by remember { mutableStateOf(false) }
    if (showDiag) {
        DiagnosticsScreen(onBack = { showDiag = false })
        return
    }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var ready by remember { mutableStateOf(ModelStore.isReady(context)) }
    var asrReady by remember { mutableStateOf(AsrStore.isReady(context)) }
    var omniReady by remember { mutableStateOf(OmniStore.isReady(context)) }
    var ugReady by remember { mutableStateOf(UgStore.isReady(context)) }
    var progress by remember { mutableStateOf(-1) }
    var note by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var showAbout by remember { mutableStateOf(false) }
    var showModels by remember { mutableStateOf(false) }

    val pickAsr = rememberLauncherForActivityResult(
        ActivityResultContracts.GetMultipleContents()
    ) { uris: List<Uri> ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        progress = 0
        note = t("正在导入识别模型…")
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                AsrStore.import(context, uris) { pct ->
                    scope.launch(Dispatchers.Main) { progress = pct }
                }
            }
            progress = -1
            asrReady = AsrStore.isReady(context)
            note = err ?: t("识别模型导入完成，共 %s MB", AsrStore.totalMb(context))
        }
    }

    val pickOmni = rememberLauncherForActivityResult(
        ActivityResultContracts.GetMultipleContents()
    ) { uris: List<Uri> ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        progress = 0
        note = t("正在导入维吾尔语识别模型…")
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                OmniStore.import(context, uris) { pct ->
                    scope.launch(Dispatchers.Main) { progress = pct }
                }
            }
            progress = -1
            omniReady = OmniStore.isReady(context)
            note = err ?: t("维吾尔语识别模型导入完成，共 %s MB", OmniStore.totalMb(context))
        }
    }

    val pickUg = rememberLauncherForActivityResult(
        ActivityResultContracts.GetMultipleContents()
    ) { uris: List<Uri> ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        progress = 0
        note = t("正在导入维吾尔语识别模型…")
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                UgStore.import(context, uris) { pct ->
                    scope.launch(Dispatchers.Main) { progress = pct }
                }
            }
            progress = -1
            ugReady = UgStore.isReady(context)
            note = err ?: t("维吾尔语识别模型导入完成，共 %s MB", UgStore.totalMb(context))
        }
    }

    val pickModel = rememberLauncherForActivityResult(
        ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        progress = 0
        note = t("正在导入模型…")
        scope.launch {
            val err = withContext(Dispatchers.IO) {
                ModelStore.import(context, uri) { pct ->
                    scope.launch(Dispatchers.Main) { progress = pct }
                }
            }
            progress = -1
            if (err == null) {
                ready = true
                note = t("导入完成，共 %s MB", ModelStore.sizeMb(context))
            } else {
                note = err
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(t("设置"), fontSize = 20.sp, fontWeight = FontWeight.SemiBold)

        // Interface language: two explicit choices only. An untouched install
        // still starts out following the phone (I18n.AUTO), the option is just
        // no longer offered as a button.
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp)) {
                Text(t("界面语言"), fontSize = 14.sp)
                Spacer(Modifier.height(8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(
                        I18n.ZH to "中文",
                        I18n.EN to "English"
                    ).forEach { (value, label) ->
                        val selected = I18n.mode == value
                        val body: @Composable () -> Unit = { Text(t(label), fontSize = 12.sp) }
                        if (selected) {
                            Button(onClick = { I18n.setMode(context, value) }) { body() }
                        } else {
                            OutlinedButton(onClick = { I18n.setMode(context, value) }) { body() }
                        }
                    }
                }
            }
        }

        // Every page used to carry its own grey status strip. They are all
        // reference material, not controls, so they live one level down.
        Card(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { showDiag = true }
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(t("设备与模型信息"), fontSize = 14.sp)
                Spacer(Modifier.weight(1f))
                Text("›", fontSize = 18.sp, color = MaterialTheme.colorScheme.outline)
            }
        }

        // Importing a model is a one-off maintenance job, not something a normal
        // session touches. Four full-width buttons pushed the only item a real
        // user ever wants — 点点我 — below the fold, so they fold into one row.
        // Omni is a fallback nobody needs when the dedicated Uyghur model is
        // present, so it does not count towards "ready" — a 3-of-4 badge on a
        // working install reads like something is missing.
        val modelCount = listOf(ready, asrReady, ugReady).count { it }
        Card(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { showModels = !showModels }
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(t("模型管理"), fontSize = 14.sp)
                    Text(
                        t("%d / 3 个必需模型已就绪", modelCount),
                        fontSize = 11.5.sp,
                        color = MaterialTheme.colorScheme.outline
                    )
                }
                Text(
                    if (showModels) "▴" else "▾",
                    fontSize = 18.sp,
                    color = MaterialTheme.colorScheme.outline
                )
            }
        }

        if (showModels) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column {
                    if (progress >= 0) {
                        Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                            LinearProgressIndicator(
                                progress = progress / 100f,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Spacer(Modifier.height(6.dp))
                            Text(t("导入进度 %d%%", progress), fontSize = 12.sp)
                        }
                    }

                    if (note.isNotEmpty()) {
                        Text(
                            note,
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.outline,
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
                        )
                    }

                    ModelRow(
                        title = t("翻译模型（GGUF）"),
                        status = if (ready) t("已就绪 · %s MB", ModelStore.sizeMb(context))
                        else t("未导入，无法翻译"),
                        action = t("导入"),
                        enabled = progress < 0
                    ) { pickModel.launch("*/*") }

                    HorizontalDivider()

                    ModelRow(
                        title = t("多语言识别（Whisper）"),
                        status = if (asrReady) t("已就绪 · %s MB", AsrStore.totalMb(context))
                        else t("未导入"),
                        action = t("导入"),
                        enabled = progress < 0
                    ) { pickAsr.launch("*/*") }

                    HorizontalDivider()

                    ModelRow(
                        title = t("维吾尔语识别（CTC）"),
                        status = if (ugReady) t("已就绪 · %s MB", UgStore.totalMb(context))
                        else t("未导入，维语将回退到通用模型"),
                        action = t("导入"),
                        enabled = progress < 0
                    ) { pickUg.launch("*/*") }

                    HorizontalDivider()

                    ModelRow(
                        title = t("通用回退识别（Omni 1B）"),
                        status = if (omniReady) t("已就绪 · %s MB", OmniStore.totalMb(context))
                        else t("可选，仅在专用模型缺失时使用"),
                        action = t("导入"),
                        enabled = progress < 0
                    ) { pickOmni.launch("*/*") }

                    HorizontalDivider()

                    ModelRow(
                        title = t("加载翻译模型到内存"),
                        status = t("首次翻译会自动加载，这里可手动预热"),
                        action = if (loading) t("加载中…") else t("加载"),
                        enabled = ready && !loading
                    ) {
                        if (!loading) {
                            loading = true
                            note = t("正在加载翻译模型到内存…")
                            scope.launch {
                                val ok = withContext(Dispatchers.IO) {
                                    synchronized(mtLock) { Models.translate(context) != null }
                                }
                                loading = false
                                note = if (ok) t("翻译模型已加载，可以开始翻译")
                                else t("加载失败，请确认 GGUF 完整")
                            }
                        }
                    }
                }
            }
        }

        // The app's purpose and its one rule, behind a deliberately playful
        // button: a gradient pill that breathes a soft shadow at rest and
        // shrinks under the finger, so the only non-technical item on this page
        // is also the one that invites a tap.
        val press = remember { MutableInteractionSource() }
        val pressed by press.collectIsPressedAsState()
        val scale by animateFloatAsState(if (pressed) 0.955f else 1f, label = "aboutScale")
        val breathe = rememberInfiniteTransition(label = "aboutBreathe")
        val glow by breathe.animateFloat(
            initialValue = 0.25f,
            targetValue = 1f,
            animationSpec = infiniteRepeatable(
                animation = tween(1800, easing = LinearEasing),
                repeatMode = RepeatMode.Reverse
            ),
            label = "aboutGlow"
        )
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .graphicsLayer {
                    scaleX = scale
                    scaleY = scale
                }
                .shadow(
                    elevation = (2f + 12f * glow).dp,
                    shape = RoundedCornerShape(26.dp),
                    clip = false
                )
                .clip(RoundedCornerShape(26.dp))
                .background(
                    Brush.horizontalGradient(
                        listOf(
                            Color(0xFF4C6EF5),
                            Color(0xFF3AA6D8),
                            Color(0xFF12A594)
                        )
                    )
                )
                .clickable(interactionSource = press, indication = null) { showAbout = true }
                .padding(vertical = 17.dp),
            contentAlignment = Alignment.Center
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("👋", fontSize = 19.sp)
                Spacer(Modifier.width(10.dp))
                Text(
                    t("点点我"),
                    color = MaterialTheme.colorScheme.onPrimary,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 1.5.sp
                )
            }
        }
    }

    if (showAbout) {
        Dialog(onDismissRequest = { showAbout = false }) {
            Card(
                shape = RoundedCornerShape(24.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column {
                    // Gradient header: the only decorative surface in the app,
                    // reserved for the one screen that is about the project
                    // itself rather than about models and files.
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(
                                Brush.horizontalGradient(
                                    listOf(Color(0xFF4C6EF5), Color(0xFF12A594))
                                )
                            )
                            .padding(horizontal = 20.dp, vertical = 18.dp)
                    ) {
                        Column {
                            Text(
                                "Polyglothz",
                                color = MaterialTheme.colorScheme.onPrimary,
                                fontSize = 20.sp,
                                fontWeight = FontWeight.Bold
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                t("让不同语言的人，直接说话"),
                                color = MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.92f),
                                fontSize = 13.sp
                            )
                        }
                    }

                    Column(
                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Text(
                            t("这款软件致力于尽可能让不同语言的人能够沟通交流，完全免费，禁止倒卖！"),
                            fontSize = 14.sp,
                            lineHeight = 21.sp
                        )
                        Text(
                            t("有任何问题，欢迎沟通交流 :)"),
                            fontSize = 14.sp,
                            lineHeight = 21.sp
                        )

                        HorizontalDivider()

                        Text(
                            t("联系作者 →"),
                            fontSize = 12.sp,
                            color = MaterialTheme.colorScheme.outline
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(0.dp)) {
                            ContactRow("e-mail", "adhoctome@gmail.com")
                            ContactRow("", "2441105684@qq.com")
                            ContactRow("WeChat", "adhocto_o")
                        }

                        Spacer(Modifier.height(2.dp))
                        Button(
                            onClick = { showAbout = false },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(t("知道了"))
                        }
                    }
                }
            }
        }
    }
}

/** One contact line: tapping the row copies the value, which is what people
 *  actually do with an address shown on a phone. */
@Composable
private fun ContactRow(label: String, value: String) {
    val context = LocalContext.current
    var copied by remember { mutableStateOf(false) }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .clickable {
                val cm = context.getSystemService(Context.CLIPBOARD_SERVICE)
                    as android.content.ClipboardManager
                cm.setPrimaryClip(android.content.ClipData.newPlainText(label, value))
                copied = true
            }
            .padding(horizontal = 10.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        if (label.isNotEmpty()) {
            Text(label, fontSize = 12.sp, color = MaterialTheme.colorScheme.outline)
            Spacer(Modifier.width(10.dp))
        }
        Text(
            value,
            fontSize = 14.sp,
            fontFamily = FontFamily.Monospace,
            modifier = Modifier.weight(1f)
        )
        Text(
            if (copied) t("已复制") else t("复制"),
            fontSize = 11.sp,
            color = MaterialTheme.colorScheme.primary
        )
    }
}

/** Everything the working pages used to print in a grey status strip, gathered
 *  in one place so those pages stay free of reference noise. */
@Composable
private fun DiagnosticsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val ready by remember { mutableStateOf(ModelStore.isReady(context)) }
    val asrReady by remember { mutableStateOf(AsrStore.isReady(context)) }
    val omniReady by remember { mutableStateOf(OmniStore.isReady(context)) }
    val ugReadyDiag by remember { mutableStateOf(UgStore.isReady(context)) }
    val scope = rememberCoroutineScope()
    var ugBusy by remember { mutableStateOf(false) }
    var ugResult by remember { mutableStateOf("") }
    var installedVoices by remember { mutableStateOf(0) }
    var sysTable by remember { mutableStateOf(t("检测中…")) }

    LaunchedEffect(Unit) {
        installedVoices = withContext(Dispatchers.IO) {
            TtsVoices.supportedCodes(context).count { TtsVoices.hasVoice(context, it) }
        }
        sysTable = withContext(Dispatchers.IO) {
            listOf(
                "zh" to "中", "en" to "英", "ja" to "日", "ko" to "韩",
                "ru" to "俄", "ar" to "阿", "vi" to "越", "th" to "泰",
                "ug" to "维", "kk" to "哈"
            ).joinToString(" ") { (c, l) ->
                "$l" + if (SystemTts.isAvailableFor(context, c)) "✓" else "✗"
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text(
            t("‹ 返回"),
            fontSize = 14.sp,
            color = MaterialTheme.colorScheme.primary,
            modifier = Modifier.clickable { onBack() }
        )
        Text(t("设备与模型信息"), fontSize = 20.sp, fontWeight = FontWeight.SemiBold)

        PlaceholderCard(t("识别：中文 Paraformer（已内置 216.8 MB）+ Silero VAD 自动断句"))
        PlaceholderCard(
            if (asrReady) t("多语言识别：Whisper small int8 已就绪 · %s MB", AsrStore.totalMb(context))
            else t("多语言识别：未导入（英文等语言需要 Whisper，约 375 MB）")
        )
        PlaceholderCard(
            if (ugReadyDiag) t("维吾尔语识别：CTC 专用模型已就绪 · %s MB", UgStore.totalMb(context))
            else t("维吾尔语识别：未导入（CTC 专用模型，约 302 MB）")
        )
        PlaceholderCard(
            if (omniReady) t("通用回退识别：Omni 1B int8 已就绪 · %s MB", OmniStore.totalMb(context))
            else t("通用回退识别：未导入（Omni 1B，约 1 GB，可选）")
        )
        PlaceholderCard(t("麦克风：%s", t(AudioCapture.lastSource)))
        if (omniReady) {
            // A self-check that needs no native speaker: the bundled clip is a
            // Uyghur sentence ("hello, nice to meet you") synthesised on this
            // phone, so the same audio and the same model can be compared here
            // and on a desktop.
            Button(
                onClick = {
                    if (ugBusy) return@Button
                    ugBusy = true
                    ugResult = t("识别中（首次要加载约 1 GB 模型，请等几秒）…")
                    scope.launch {
                        val out = withContext(Dispatchers.IO) {
                            runCatching {
                                val bytes = context.assets.open("ug_sample.wav")
                                    .use { it.readBytes() }
                                val path = File(context.cacheDir, "ug_sample.wav")
                                path.writeBytes(bytes)
                                val pcm = WavReader.read(path)
                                val rec = Models.asrOmni(context)
                                    ?: return@runCatching "模型未加载"
                                val raw = rec.transcribe(pcm.samples, pcm.sampleRate).trim()
                                val folded = UgScript.toArabic(raw).trim()
                                if (raw == folded) folded else folded + "\n（原始：" + raw + "）"
                            }.getOrElse { e ->
                                "失败：" + (e.message ?: e.javaClass.simpleName)
                            }
                        }
                        ugResult = out
                        ugBusy = false
                    }
                },
                enabled = !ugBusy,
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(if (ugBusy) t("识别中…") else t("测试维吾尔语识别（内置示例）"))
            }
            if (ugResult.isNotEmpty()) {
                PlaceholderCard(ugResult)
            }
        }
        PlaceholderCard(
            if (ready) t("翻译：Hy-MT3-1.8B Q4_K_M 已就绪 · %s MB", ModelStore.sizeMb(context))
            else t("翻译：未导入模型（需要约 1.1 GB 的 GGUF）")
        )
        PlaceholderCard(t("手机系统语音：%s", sysTable))
        PlaceholderCard(
            t("本地音色：已就绪 %s 种，系统语音不支持的语言由这些包顶上", installedVoices)
        )
    }
}

@Composable
private fun PlaceholderCard(text: String) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Text(
            text,
            modifier = Modifier.padding(14.dp),
            fontSize = 13.sp
        )
    }
}
