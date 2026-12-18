package com.zzh.translator.asr

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File

/**
 * Omnilingual ASR (Meta, 1600+ languages) in its CTC form, used for the
 * languages Whisper has no head for at all — Uyghur being the one this app
 * actually needs. Both the 300M and the 1B graph are accepted; the 1B one is
 * what ships, because Uyghur is a high-resource entry in that model and the
 * extra parameters are what make its Arabic-script output usable.
 *
 * The graph is ~1 GB, so it is never embedded in the APK: it lives beside the
 * Whisper files and is either pushed once or imported from a file picker.
 */
object OmniStore {

    const val MODEL = "model.int8.onnx"
    const val TOKENS = "tokens.txt"

    /** The 300M build is 348 MB and already usable, so anything smaller is a
     *  truncated copy rather than a model. */
    private const val MIN_MODEL = 300L * 1024 * 1024
    private const val MIN_TOKENS = 10_000L

    fun dir(context: Context): File {
        val d = File(File(context.getExternalFilesDir(null), "asr"), "omni")
        if (!d.isDirectory) d.mkdirs()
        return d
    }

    fun model(context: Context): File = File(dir(context), MODEL)
    fun tokens(context: Context): File = File(dir(context), TOKENS)

    fun isReady(context: Context): Boolean {
        val m = model(context)
        val t = tokens(context)
        return m.isFile && m.length() >= MIN_MODEL && t.isFile && t.length() >= MIN_TOKENS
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
            return "保存 " + dest.name + " 失败，存储空间可能不足（需要约 1 GB）"
        }
        return null
    }

    /** Accepts the model and its tokens in any order, matched by file name. */
    fun import(context: Context, uris: List<Uri>, onProgress: (Int) -> Unit = {}): String? {
        if (uris.isEmpty()) return "没有选择文件"
        var done = 0
        for (uri in uris) {
            val name = displayName(context, uri) ?: continue
            val lower = name.lowercase()
            val dest = when {
                lower.endsWith(".onnx") -> model(context)
                lower.endsWith("tokens.txt") -> tokens(context)
                else -> continue
            }
            val err = copyTo(context, uri, dest, onProgress)
            if (err != null) return err
            done++
        }
        if (done == 0) return "没有找到 .onnx 与 tokens.txt"
        return if (isReady(context)) null else "文件不完整：需要 model.int8.onnx 与 tokens.txt"
    }
}
