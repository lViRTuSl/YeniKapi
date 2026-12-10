package com.virtus.yenikapi.core

import java.util.Locale

object Fmt {
    fun bytes(b: Long): String {
        val v = b.toDouble()
        return when {
            v < 1024 -> "${b} B"
            v < 1024 * 1024 -> String.format(Locale("tr"), "%.1f KB", v / 1024)
            v < 1024.0 * 1024 * 1024 -> String.format(Locale("tr"), "%.1f MB", v / 1048576)
            else -> String.format(Locale("tr"), "%.2f GB", v / 1073741824)
        }
    }
    fun speed(bps: Long) = bytes(bps) + "/s"
    private val sld = setOf("com", "net", "org", "gov", "edu", "co", "ac", "bel", "k12", "gen", "av", "bbs", "biz", "info", "tv", "web", "pol", "tsk", "dr")
    /** sub.example.com.tr -> example.com.tr ; a.b.example.com -> example.com */
    fun baseDomain(h: String): String {
        val p = h.trim('.').lowercase().split('.')
        if (p.size <= 2) return p.joinToString(".")
        val take = if (p.last().length == 2 && p[p.size - 2] in sld) 3 else 2
        return p.takeLast(take).joinToString(".")
    }
    fun proto(p: Int) = when (p) { 6 -> "TCP"; 17 -> "UDP"; else -> "IP$p" }
}
