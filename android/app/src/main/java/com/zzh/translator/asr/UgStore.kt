package com.zzh.translator.asr

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File

/**
 * Uyghur CTC model on disk.
 *
 * This is the language-specific wav2vec2 head fine-tuned on Uyghur
 * (XLS-R 300M, Common Voice), not the cross-lingual Omnilingual graph. It is
 * kept as its own store because the two have nothing in common but the CTC
 * shape: different input name, different vocabulary, different blank id, and a
 * third of the size.
 *
 * The int8 graph is ~317 MB, so — like Whisper and Omnilingual — it is never
 * embedded in the APK; it is pushed once or imported from the file picker.
 */
object UgStore {

    const val MODEL = "ug_ctc.onnx"
    const val VOCAB = "tokens.txt"

    /** int8 is 317 MB; anything under 200 MB is a truncated transfer. */
    private const val MIN_MODEL = 200L * 1024 * 1024
    private const val MIN_VOCAB = 100L

    fun dir(context: Context): File {
        val d = File(File(context.getExternalFilesDir(null), "asr"), "ug")
        if (!d.isDirectory) d.mkdirs()
        return d
    }

    fun model(context: Context): File = File(dir(context), MODEL)
    fun tokens(context: Context): File = File(dir(context), VOCAB)

    fun isReady(context: Context): Boolean {
        val m = model(context)
        val v = tokens(context)
        return m.isFile && m.length() >= MIN_MODEL && v.isFile && v.length() >= MIN_VOCAB
    }

    fun totalMb(context: Context): Long =
        (model(context).length() + tokens(context).length()) / (1024 * 1024)

    private fun displayName(context: Context, uri: Uri): String? {
        var name: String? = null
        runCatching {
            context.contentResolver.query(uri, null, null, null, null)?.use { c ->
                val idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (idx >= 0 && c.moveToFirst()) name = c.getString(idx)
            }
        }
        return name ?: uri.lastPathSegment?.substringAfterLast('/')
    }

    private fun copyTo(context: Context, uri: Uri, dest: File, onProgress: (Int) -> Unit): String? {
        val tmp = File(dest.parentFile, dest.name + ".part")
        val ok = runCatching {
            val total = runCatching {
                context.contentResolver.openAssetFileDescriptor(uri, "r")?.length ?: -1L
            }.getOrDefault(-1L)
            context.contentResolver.openInputStream(uri)?.use { input ->
                tmp.outputStream().use { output ->
                    val buf = ByteArray(1 shl 20)
                    var copied = 0L
                    var last = -1
                    while (true) {
                        val n = input.read(buf)
                        if (n <= 0) break
                        output.write(buf, 0, n)
                        copied += n
                        if (total > 0) {
                            val pct = (copied * 100 / total).toInt()
                            if (pct != last) {
                                last = pct
                                onProgress(pct)
                            }
                        }
                    }
                }
            } != null
        }.getOrElse { false }
        if (!ok) {
            tmp.delete()
            return "读取 " + dest.name + " 失败"
        }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) {
            tmp.delete()
            return "保存 " + dest.name + " 失败，存储空间可能不足（需要约 320 MB）"
        }
        return null
    }

    /** Accepts the graph and its table in any order, matched by file name. */
    fun import(context: Context, uris: List<Uri>, onProgress: (Int) -> Unit = {}): String? {
        if (uris.isEmpty()) return "没有选择文件"
        var done = 0
        for (uri in uris) {
            val name = displayName(context, uri) ?: continue
            val lower = name.lowercase()
            val dest = when {
                lower.endsWith(".onnx") -> model(context)
                lower.endsWith("tokens.txt") || lower.endsWith("vocab.txt") -> tokens(context)
                else -> continue
            }
            val err = copyTo(context, uri, dest, onProgress)
            if (err != null) return err
            done++
        }
        if (done == 0) return "没有找到 .onnx 与 tokens.txt"
        return if (isReady(context)) null else "文件不完整：需要 ug_ctc.onnx 与 tokens.txt"
    }
}
