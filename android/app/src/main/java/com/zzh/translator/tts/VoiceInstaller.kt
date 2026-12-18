package com.zzh.translator.tts

import android.content.Context
import android.util.Log
import java.io.File
import java.io.FileOutputStream

/**
 * Ships every voice pack inside the APK and unpacks them to the app's external
 * files dir on first launch, so the app is usable offline the moment it is
 * installed. The unpack is idempotent: a marker file records completion, and
 * packs that are already present at the right size are left alone.
 */
object VoiceInstaller {

    private const val TAG = "VoiceInstaller"
    private const val ASSET_ROOT = "voices"
    private const val MARKER = "voices_ready.flag"

    private fun ttsRoot(context: Context): File =
        File(context.getExternalFilesDir(null), "tts")

    fun isReady(context: Context): Boolean = File(ttsRoot(context), MARKER).isFile

    /** True when the APK actually carries bundled voices. */
    fun hasBundled(context: Context): Boolean = runCatching {
        context.assets.list(ASSET_ROOT)?.isNotEmpty() == true
    }.getOrDefault(false)

    /**
     * Copies everything under assets/voices into <externalFilesDir>/tts.
     * [onProgress] receives 0..100 based on the number of files handled.
     */
    fun ensure(context: Context, onProgress: (Int) -> Unit = {}) {
        if (isReady(context)) return
        if (!hasBundled(context)) {
            Log.i(TAG, "no bundled voices in this build")
            return
        }
        val root = ttsRoot(context)
        root.mkdirs()

        val files = ArrayList<String>()
        collect(context, ASSET_ROOT, files)
        if (files.isEmpty()) return
        Log.i(TAG, "unpacking ${files.size} files into ${root.absolutePath}")

        var done = 0
        var copied = 0
        for (rel in files) {
            val target = File(root, rel.removePrefix("$ASSET_ROOT/"))
            // openFd only works for stored (uncompressed) assets; anything
            // deflated by the packager throws here, and previously that aborted
            // the whole copy for text files such as tokens.txt.
            val knownLen = runCatching { context.assets.openFd(rel).use { it.length } }.getOrNull()
            if (knownLen != null && target.isFile && target.length() == knownLen) {
                done++
                if (done % 8 == 0 || done == files.size) onProgress(done * 100 / files.size)
                continue
            }
            val ok = runCatching {
                target.parentFile?.mkdirs()
                context.assets.open(rel).use { input ->
                    FileOutputStream(target).use { output -> input.copyTo(output, 1 shl 16) }
                }
                true
            }.getOrElse {
                Log.w(TAG, "copy failed $rel: ${it.message}")
                false
            }
            if (ok) copied++
            done++
            if (done % 8 == 0 || done == files.size) {
                onProgress(done * 100 / files.size)
            }
        }
        File(root, MARKER).writeText("ok")
        Log.i(TAG, "voice unpack complete, $copied file(s) copied, ${files.size} seen")
    }

    private fun collect(context: Context, path: String, out: MutableList<String>) {
        val children = runCatching { context.assets.list(path) }.getOrNull() ?: return
        if (children.isEmpty()) {
            out.add(path)
            return
        }
        for (c in children) collect(context, "$path/$c", out)
    }
}
