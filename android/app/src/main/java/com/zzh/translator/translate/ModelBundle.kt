package com.zzh.translator.translate

import android.content.Context
import com.zzh.translator.asr.AsrStore
import com.zzh.translator.asr.UgStore
import java.io.File

/**
 * Models shipped inside the APK, for the "hand one file to someone and it just
 * works" build.
 *
 * The consumers (ModelStore, AsrStore, UgStore) only ever look at fixed paths
 * under getExternalFilesDir, so this class does the one thing that makes a
 * bundled build behave exactly like a hand-imported one: copy each asset to the
 * place its store expects, once, on first launch.
 *
 * Copying is idempotent — a destination whose size already matches the asset is
 * skipped, so a later code-only upgrade re-stats six files and exits.
 */
object ModelBundle {

    private const val ROOT = "models"

    private class Item(val asset: String, val dest: (Context) -> File)

    private fun items(): List<Item> = listOf(
        Item("$ROOT/hymt3-q4_k_m.gguf") { ModelStore.file(it) },
        Item("$ROOT/small-encoder.int8.onnx") { AsrStore.encoder(it) },
        Item("$ROOT/small-decoder.int8.onnx") { AsrStore.decoder(it) },
        Item("$ROOT/small-tokens.txt") { AsrStore.tokens(it) },
        Item("$ROOT/ug_ctc.onnx") { UgStore.model(it) },
        Item("$ROOT/tokens.txt") { UgStore.tokens(it) }
    )

    /** True only for builds that actually carry models; the lite one does not. */
    fun hasBundled(context: Context): Boolean =
        runCatching { context.assets.list(ROOT)?.isNotEmpty() == true }.getOrDefault(false)

    /** True when every model set is usable, wherever it originally came from. */
    fun isReady(context: Context): Boolean =
        ModelStore.isReady(context) && AsrStore.isReady(context) && UgStore.isReady(context)

    /**
     * Copies whatever is missing. Returns the number of files written, so a
     * caller can tell "nothing to do" from "partially copied".
     */
    fun ensure(context: Context, onProgress: (Int) -> Unit = {}): Int {
        val list = items()
        val sizes = list.map {
            runCatching { context.assets.openFd(it.asset).length }.getOrDefault(-1L)
        }
        val total = sizes.filter { it > 0 }.sum()
        var done = 0L
        var written = 0
        var lastPct = -1

        for ((i, item) in list.withIndex()) {
            val want = sizes[i]
            val dest = item.dest(context)
            if (want > 0 && dest.isFile && dest.length() == want) {
                done += want
                continue
            }
            dest.parentFile?.mkdirs()
            val tmp = File(dest.parentFile, dest.name + ".part")
            runCatching {
                context.assets.open(item.asset).use { input ->
                    tmp.outputStream().use { output ->
                        val buf = ByteArray(1 shl 20)
                        while (true) {
                            val n = input.read(buf)
                            if (n <= 0) break
                            output.write(buf, 0, n)
                            done += n
                            if (total > 0) {
                                val pct = (done * 100 / total).toInt()
                                if (pct != lastPct) {
                                    lastPct = pct
                                    onProgress(pct)
                                }
                            }
                        }
                    }
                }
            }.onFailure {
                tmp.delete()
                return written
            }
            if (dest.exists()) dest.delete()
            if (!tmp.renameTo(dest)) {
                tmp.delete()
                return written
            }
            written++
        }
        onProgress(100)
        return written
    }
}
