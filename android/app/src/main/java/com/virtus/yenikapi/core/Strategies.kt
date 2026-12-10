package com.virtus.yenikapi.core

/**
 * GoodbyeDPI-Turkey (Windows -5/-9/--set-ttl) yöntemlerinin byedpi karşılıkları.
 * Eşleme GoodbyeDPI-Turkey/macos ve SplitWire-Turkey ByeDPI kurulumundan alınmıştır.
 */
data class Preset(val id: String, val name: String, val desc: String, val args: String, val dns: String?)

object Strategies {
    const val PORT = 1080
    const val TEST_PORT = 10801

    val presets = listOf(
        Preset("tr_std", "Standart", "GoodbyeDPI-Turkey varsayılanı (-5 --set-ttl 5)", "--split 1+s --disorder 3+s --tlsrec 3+s --mod-http h,d", "77.88.8.8"),
        Preset("splitwire", "SplitWire ByeDPI", "SplitWire-Turkey ByeDPI hizmet ayarı", "--split 1 --disorder 3+s --mod-http h,d --auto torst --tlsrec 1+s", null),
        Preset("alt1", "Alternatif 1 (Superonline)", "--set-ttl 3 karşılığı", "--disorder 3+s --tlsrec 3+s", null),
        Preset("alt2", "Alternatif 2", "-5 karşılığı, TTL yok", "--split 1+s --disorder 3+s --mod-http h,d", null),
        Preset("alt3", "Alternatif 3", "--set-ttl 3 + Yandex DNS", "--disorder 1+s --tlsrec 1+s", "77.88.8.8"),
        Preset("alt4", "Alternatif 4", "-5 + Yandex DNS", "--split 1+s --disorder 3+s --mod-http h,d", "77.88.8.8"),
        Preset("alt5", "Alternatif 5", "-9 + Yandex DNS", "--split 1+s --tlsrec 1+s --mod-http h,d", "77.88.8.8"),
        Preset("alt6", "Alternatif 6", "-9 karşılığı", "--split 1+s --tlsrec 1+s", null),
        Preset("fake", "Sahte paket + TTL", "Aktif DPI için sahte paket (--set-ttl benzeri)", "--fake -1 --ttl 8 --tlsrec 1+s", null),
        Preset("oob", "OOB", "Bant dışı veri ile bölme", "--oob 1 --tlsrec 1+s", null),
        Preset("sc_voice", "SplitCord + Ses (UDP)", "SplitCord adayı + sesli kanal için udp-fake", "--proto udp --udp-fake 3 --auto none --proto tls,http --tlsrec 2+sm --oob -9+n --disorder -5+he --auto none", null),
    )

    /** SplitCord-Turkey otomatik tarama adayları (kısa liste, sırayla denenir). */
    val scanCandidates = listOf(
        "-r 1+s",
        "-s1 -At -d2 -f-1 -r1+s -An",
        "--split 1+s --disorder 2 --auto=torst",
        "--disorder 1 --auto=torst --tlsrec 1+s",
        "--fake -1 --ttl 8",
        "--split 1 --disorder 3+s --mod-http=h,d --auto=torst --tlsrec 1+s",
        "-s1 -d1 -At -r1+s -An",
        "-s1 -At -d2 -r1+s -An",
        "--split 1+s --disorder 3+s --tlsrec 3+s --mod-http h,d",
        "--disorder 3+s --tlsrec 3+s",
        "--split 1+s --tlsrec 1+s",
        "--tlsrec 2+sm --oob -9+n --disorder -5+he --auto none",
        "--fake -5+s --fake-sni apple.com --auto none",
        "--disorder -1+s --auto none",
        "--split -2+nm --tlsrec -3+n --split -3+he --auto none",
        "--oob 7+hm --auto none",
        "--disorder 10+ne --mod-http d,r --auto none",
    )
    const val PROBE_URL = "https://discord.com/app"

    val defaultHosts = listOf(
        "discord.gg", "discord.com", "discordapp.com", "discordapp.net", "discord.media", "discordcdn.com",
        "roblox.com", "rbxcdn.com", "rbxinfra.net", "rbxtrk.com", "arkoselabs.com", "wattpad.com"
    )

    fun byId(id: String) = presets.firstOrNull { it.id == id } ?: presets.first()

    fun tokenize(s: String): List<String> =
        Regex("""[^\s"']+|"([^"]*)"|'([^']*)'""").findAll(s.trim()).map { m ->
            m.groups[1]?.value ?: m.groups[2]?.value ?: m.value
        }.toList()

    fun desyncArgs(s: Settings): String = when {
        s.useCustom && s.customArgs.isNotBlank() -> s.customArgs
        s.presetId == AUTO && s.autoArgs.isNotBlank() -> s.autoArgs
        else -> byId(s.presetId).args
    }

    fun displayName(s: Settings): String = when {
        s.useCustom && s.customArgs.isNotBlank() -> "Özel"
        s.presetId == AUTO -> "Otomatik"
        else -> byId(s.presetId).name
    }
    const val AUTO = "auto"

    fun buildArgs(s: Settings, port: Int = PORT, desync: String = desyncArgs(s)): List<String> {
        val a = mutableListOf("ciadpi", "-i", "127.0.0.1", "-p", port.toString())
        if (s.hostMode == HostMode.LIST) {
            val hosts = s.hosts.lines().map { it.trim() }.filter { it.isNotEmpty() && !it.startsWith("#") }
            if (hosts.isNotEmpty()) a += listOf("--hosts", ":" + hosts.joinToString(" "))
        }
        a += tokenize(desync)
        return a
    }

    /** Düz DNS sunucusu (tünel üzerinden). DoH/sistem modunda null. */
    fun plainDns(s: Settings): String? = when {
        s.dns == "preset" -> byId(s.presetId).dns ?: "77.88.8.8"
        s.dns.startsWith("doh") || s.dns == "system" || s.dns.isBlank() -> null
        else -> s.dns
    }

    /** DoH sağlayıcı zinciri (SplitCord-Turkey varsayılan havuzu). */
    val dohPool = listOf(
        "https://dns.google/dns-query", "https://cloudflare-dns.com/dns-query",
        "https://doh.opendns.com/dns-query", "https://unfiltered.adguard-dns.com/dns-query",
        "https://dns.quad9.net/dns-query",
    )
    fun dohChain(s: Settings): List<String>? = when (s.dns) {
        "doh" -> dohPool
        "doh-custom" -> listOf(s.dohUrl) + dohPool
        else -> null
    }

    val dnsOptions = listOf(
        "doh" to "Şifreli DNS (DoH, otomatik)", "doh-custom" to "Şifreli DNS (özel URL)",
        "preset" to "Ön ayara göre", "77.88.8.8" to "Yandex", "1.1.1.1" to "Cloudflare",
        "8.8.8.8" to "Google", "94.140.14.14" to "AdGuard", "system" to "Sistem DNS"
    )

    /** SplitWire'daki gibi varsayılan tünellenen uygulamalar (Discord, Roblox, tarayıcılar). */
    val defaultApps = setOf(
        "com.discord", "com.roblox.client", "com.android.chrome", "org.mozilla.firefox",
        "com.opera.browser", "com.opera.gx", "com.brave.browser", "com.vivaldi.browser",
        "com.microsoft.emmx", "com.sec.android.app.sbrowser", "com.wattpad"
    )
}
