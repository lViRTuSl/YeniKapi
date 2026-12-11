package com.virtus.yenikapi.core

import android.content.Context
import com.virtus.yenikapi.BuildConfig

/** Güncellemeden sonraki ilk açılışta yenilikleri bir kez gösterir. */
object WhatsNew {
    private const val KEY = "seenVersion"

    /** Yalnızca bu platformu ilgilendiren maddeler: "Windows:" atlanır, "Android:" öneki kaldırılır. */
    internal fun forPlatform(item: String): String? = when {
        item.startsWith("Windows:") -> null
        item.startsWith("Android:") -> item.removePrefix("Android:").trim().replaceFirstChar { it.uppercase() }
        else -> item
    }

    internal fun cmp(a: String, b: String): Int {
        val x = a.split('.').map { it.toIntOrNull() ?: 0 }; val y = b.split('.').map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(x.size, y.size)) { val d = x.getOrElse(i) { 0 } - y.getOrElse(i) { 0 }; if (d != 0) return d }
        return 0
    }

    /** [last] < sürüm <= [current] olan girdiler (en yeni önce). [last] boşsa yalnızca [current]. */
    internal fun since(md: String, last: String, current: String): List<Pair<String, List<String>>> {
        val out = mutableListOf<Pair<String, MutableList<String>>>()
        for (line in md.lines()) {
            val l = line.trim()
            if (l.startsWith("## ")) out += l.removePrefix("## ").trim().removePrefix("v") to mutableListOf()
            else if (l.startsWith("- ") && out.isNotEmpty()) forPlatform(l.removePrefix("- ").trim())?.let { out.last().second += it }
        }
        return out.filter { (v, items) ->
            items.isNotEmpty() && cmp(v, current) <= 0 && (if (last.isBlank()) cmp(v, current) == 0 else cmp(v, last) > 0)
        }
    }

    fun pending(ctx: Context): List<Pair<String, List<String>>> {
        val sp = ctx.getSharedPreferences("yenikapi", Context.MODE_PRIVATE)
        val cur = BuildConfig.VERSION_NAME
        val last = sp.getString(KEY, null)
        if (last == null) {
            // Yeni kurulum: gösterme. Eski sürümden (bu özellik yokken) güncelleme: yalnızca bu sürümü göster.
            val pi = runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0) }.getOrNull()
            if (pi == null || pi.firstInstallTime == pi.lastUpdateTime) { markSeen(ctx); return emptyList() }
        }
        if (last != null && cmp(last, cur) >= 0) return emptyList()
        val md = runCatching { ctx.assets.open("CHANGELOG.md").use { it.readBytes().decodeToString() } }.getOrDefault("")
        return since(md, last.orEmpty(), cur).also { if (it.isEmpty()) markSeen(ctx) }
    }

    fun markSeen(ctx: Context) {
        ctx.getSharedPreferences("yenikapi", Context.MODE_PRIVATE).edit().putString(KEY, BuildConfig.VERSION_NAME).apply()
    }
}
