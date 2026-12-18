package com.zzh.translator.translate

import android.content.Context
import android.net.Uri
import java.io.File

/**
 * Where the translation GGUF lives. It is far too big for the APK, so it is
 * either imported by the user or downloaded once into app-private storage.
 */
object ModelStore {

    const val FILE_NAME = "hymt3-q4_k_m.gguf"
    private const val MIN_BYTES = 500L * 1024 * 1024

    fun dir(context: Context): File {
        val d = File(context.getExternalFilesDir(null), "models")
        if (!d.isDirectory) d.mkdirs()
        return d
    }

    fun file(context: Context): File = File(dir(context), FILE_NAME)

    fun isReady(context: Context): Boolean {
        val f = file(context)
        return f.isFile && f.length() >= MIN_BYTES
    }

    fun sizeMb(context: Context): Long = file(context).length() / (1024 * 1024)

    /**
     * Copies a user-picked GGUF into private storage. Returns null on success or
     * an error message.
     */
    fun import(context: Context, uri: Uri, onProgress: (Int) -> Unit = {}): String? {
        val dest = file(context)
        val tmp = File(dest.parentFile, dest.name + ".part")
        runCatching {
            context.contentResolver.openInputStream(uri)?.use { input ->
                val total = runCatching { context.contentResolver.openAssetFileDescriptor(uri, "r")?.length ?: -1L }
                    .getOrDefault(-1L)
                tmp.outputStream().use { output ->
                    val buf = ByteArray(1 shl 20)
                    var copied = 0L
                    var lastPct = -1
                    while (true) {
                        val n = input.read(buf)
                        if (n <= 0) break
                        output.write(buf, 0, n)
                        copied += n
                        if (total > 0) {
                            val pct = (copied * 100 / total).toInt()
                            if (pct != lastPct) {
                                lastPct = pct
                                onProgress(pct)
                            }
                        }
                    }
                }
            } ?: return "无法读取所选文件"
        }.onFailure { e ->
            tmp.delete()
            return "导入失败：" + (e.message ?: e.javaClass.simpleName)
        }
        if (tmp.length() < MIN_BYTES) {
            tmp.delete()
            return "文件太小，不像是 Hy-MT3 的 GGUF"
        }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) {
            tmp.delete()
            return "重命名失败，存储空间可能不足"
        }
        onProgress(100)
        return null
    }
}
