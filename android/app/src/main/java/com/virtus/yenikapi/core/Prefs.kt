package com.virtus.yenikapi.core

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

enum class HostMode { ALL, LIST }
enum class SplitMode { ALL, ONLY, EXCEPT }

data class Settings(
    val presetId: String = Strategies.AUTO,
    val autoArgs: String = "",
    val banned: Set<String> = emptySet(),
    val useCustom: Boolean = false,
    val customArgs: String = "",
    val hostMode: HostMode = HostMode.ALL,
    val hosts: String = Strategies.defaultHosts.joinToString("\n"),
    val splitMode: SplitMode = SplitMode.ALL,
    val apps: Set<String> = Strategies.defaultApps,
    val dns: String = "doh",
    val dohUrl: String = "https://dns.google/dns-query",
    val blockQuic: Boolean = true,
    val ipv6Mode: Int = 0,
    val autoTuneMin: Int = 60,      // otomatik strateji kontrolü aralığı (dk); 0 = kapalı
    val carBypass: Boolean = true,  // Android Auto ve benzeri yansıtma uygulamaları tünel dışı + bağlanabilir
    val bypassLan: Boolean = true,  // yerel ağ (192.168.x, 10.x vb.) tünel dışı          // 0 otomatik, 1 açık, 2 kapalı
    val usageStats: Boolean = true, // veri sayacı (NetworkStats, çalışırken ek yük yok)
    val monitor: Boolean = true,    // uygulama/bağlantı izleme (paket başlığı okuma)
    val liveNotif: Boolean = false, // bildirimde canlı hız (ekran açıkken)
    val autostart: Boolean = true,
    val wantRunning: Boolean = false, // kullanıcı açtıysa sistem kapatsa da yeniden başlatılır
    val theme: Int = 0,
    val autoUpdate: Boolean = true,
    val fwEnabled: Boolean = true,
    val fwApps: Map<String, Int> = emptyMap(),   // paket -> bit 1: Wi‑Fi engelli, bit 2: mobil engelli
    val fwHosts: Set<String> = emptySet(),       // "paket|hedef" ya da "*|hedef" (hedef: alan adı veya IP)
    val lastUpdateCheck: Long = 0,
) {
    /** Değişince TUN yeniden kurulmalı. */
    val fwActive get() = fwEnabled && (fwApps.values.any { it != 0 } || fwHosts.isNotEmpty())
    /** Bölünmüş tünelde kuralı olan uygulamalar da tünele alınır (engellenebilmeleri için). */
    val fwPkgs get() = if (fwEnabled) fwApps.filterValues { it != 0 }.keys + fwHosts.map { it.substringBefore('|') }.filter { it != "*" } else emptySet()
    val tunKey get() = listOf(splitMode, apps, dns, dohUrl, blockQuic, ipv6Mode, monitor, bypassLan, carBypass, fwActive, if (splitMode == SplitMode.ALL) null else fwPkgs)
}

object Prefs {
    private lateinit var sp: SharedPreferences
    private val _flow = MutableStateFlow(Settings())
    val flow: StateFlow<Settings> get() = _flow
    val value: Settings get() = _flow.value

    @Synchronized
    fun init(ctx: Context) {
        if (::sp.isInitialized) return
        sp = ctx.applicationContext.getSharedPreferences("yenikapi", Context.MODE_PRIVATE)
        _flow.value = read()
    }

    private fun read(): Settings {
        val d = Settings()
        fun str(k: String, v: String) = sp.getString(k, v) ?: v
        return Settings(
            presetId = str("preset", d.presetId), autoArgs = str("autoArgs", d.autoArgs),
            banned = sp.getStringSet("banned", d.banned)?.toSet() ?: d.banned,
            useCustom = sp.getBoolean("useCustom", d.useCustom), customArgs = str("customArgs", d.customArgs),
            hostMode = runCatching { HostMode.valueOf(str("hostMode", d.hostMode.name)) }.getOrDefault(d.hostMode),
            hosts = str("hosts", d.hosts),
            splitMode = runCatching { SplitMode.valueOf(str("splitMode", d.splitMode.name)) }.getOrDefault(d.splitMode),
            apps = sp.getStringSet("apps", d.apps)?.toSet() ?: d.apps,
            dns = str("dns", d.dns), dohUrl = str("dohUrl", d.dohUrl),
            blockQuic = sp.getBoolean("blockQuic", d.blockQuic), bypassLan = sp.getBoolean("bypassLan", d.bypassLan), carBypass = sp.getBoolean("carBypass", d.carBypass), autoTuneMin = sp.getInt("autoTuneMin", d.autoTuneMin), ipv6Mode = sp.getInt("ipv6Mode", d.ipv6Mode),
            usageStats = sp.getBoolean("usageStats", d.usageStats), monitor = sp.getBoolean("monitor", d.monitor),
            liveNotif = sp.getBoolean("liveNotif", d.liveNotif), autostart = sp.getBoolean("autostart", d.autostart),
            wantRunning = sp.getBoolean("wantRunning", d.wantRunning), theme = sp.getInt("theme", d.theme),
            autoUpdate = sp.getBoolean("autoUpdate", d.autoUpdate),
            fwEnabled = sp.getBoolean("fwEnabled", d.fwEnabled),
            fwApps = (sp.getStringSet("fwApps", emptySet()) ?: emptySet()).mapNotNull { e ->
                e.substringBeforeLast(':', "").takeIf { it.isNotEmpty() }?.let { it to (e.substringAfterLast(':').toIntOrNull() ?: 0) } }.toMap(),
            fwHosts = sp.getStringSet("fwHosts", d.fwHosts)?.toSet() ?: d.fwHosts, lastUpdateCheck = sp.getLong("lastUpdateCheck", d.lastUpdateCheck),
        )
    }

    @Synchronized
    fun update(block: (Settings) -> Settings) {
        val s = block(_flow.value)
        if (s == _flow.value) return
        sp.edit()
            .putString("preset", s.presetId).putString("autoArgs", s.autoArgs).putStringSet("banned", HashSet(s.banned))
            .putBoolean("useCustom", s.useCustom).putString("customArgs", s.customArgs)
            .putString("hostMode", s.hostMode.name).putString("hosts", s.hosts).putString("splitMode", s.splitMode.name)
            .putStringSet("apps", HashSet(s.apps)).putString("dns", s.dns).putString("dohUrl", s.dohUrl)
            .putBoolean("blockQuic", s.blockQuic).putBoolean("bypassLan", s.bypassLan).putBoolean("carBypass", s.carBypass).putInt("autoTuneMin", s.autoTuneMin).putInt("ipv6Mode", s.ipv6Mode)
            .putBoolean("usageStats", s.usageStats).putBoolean("monitor", s.monitor).putBoolean("liveNotif", s.liveNotif)
            .putBoolean("autostart", s.autostart).putBoolean("wantRunning", s.wantRunning).putInt("theme", s.theme)
            .putBoolean("autoUpdate", s.autoUpdate).putBoolean("fwEnabled", s.fwEnabled)
            .putStringSet("fwApps", s.fwApps.filterValues { it != 0 }.map { "${it.key}:${it.value}" }.toHashSet())
            .putStringSet("fwHosts", HashSet(s.fwHosts)).putLong("lastUpdateCheck", s.lastUpdateCheck)
            .apply()
        _flow.value = s
    }
}
