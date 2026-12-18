package com.zzh.translator.asr

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File

/**
 * Whisper (sherpa-onnx) speech recognition, used for every language the
 * Chinese-only Paraformer model cannot handle.
 *
 * The two ONNX graphs are far too large to embed, so they live beside the
 * translation model in app-private storage and are imported once.
 */
object AsrStore {

    const val ENCODER = "small-encoder.int8.onnx"
    const val DECODER = "small-decoder.int8.onnx"
    const val TOKENS = "small-tokens.txt"

    private const val MIN_ENCODER = 80L * 1024 * 1024
    private const val MIN_DECODER = 200L * 1024 * 1024

    fun dir(context: Context): File {
        val d = File(File(context.getExternalFilesDir(null), "asr"), "whisper")
        if (!d.isDirectory) d.mkdirs()
        return d
    }

    fun encoder(context: Context): File = File(dir(context), ENCODER)
    fun decoder(context: Context): File = File(dir(context), DECODER)
    fun tokens(context: Context): File = File(dir(context), TOKENS)

    fun isReady(context: Context): Boolean {
        val e = encoder(context)
        val d = decoder(context)
        return e.isFile && e.length() >= MIN_ENCODER &&
            d.isFile && d.length() >= MIN_DECODER &&
            tokens(context).isFile
    }

    fun totalMb(context: Context): Long =
        (encoder(context).length() + decoder(context).length()) / (1024 * 1024)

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
        runCatching {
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
            } ?: return "无法读取 " + dest.name
        }.onFailure { e ->
            tmp.delete()
            return "复制 " + dest.name + " 失败：" + (e.message ?: e.javaClass.simpleName)
        }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) {
            tmp.delete()
            return "保存 " + dest.name + " 失败，存储空间可能不足"
        }
        return null
    }

    /**
     * Copies the picked Whisper graphs into private storage. Files are matched
     * by name, so the user can select the whole folder's worth in one go.
     * Returns null on success, otherwise a human-readable error.
     */
    fun import(context: Context, uris: List<Uri>, onProgress: (Int) -> Unit = {}): String? {
        if (uris.isEmpty()) return "没有选择文件"
        var done = 0
        for (uri in uris) {
            val name = displayName(context, uri) ?: continue
            val lower = name.lowercase()
            val dest = when {
                lower.contains("encoder") && lower.endsWith(".onnx") -> encoder(context)
                lower.contains("decoder") && lower.endsWith(".onnx") -> decoder(context)
                lower.endsWith("tokens.txt") -> tokens(context)
                else -> continue
            }
            val err = copyTo(context, uri, dest, onProgress)
            if (err != null) return err
            done++
        }
        if (done == 0) return "没有找到 encoder / decoder / tokens 三类文件"
        return if (isReady(context)) null else "文件不完整，还需要 encoder、decoder 与 tokens.txt"
    }
}
