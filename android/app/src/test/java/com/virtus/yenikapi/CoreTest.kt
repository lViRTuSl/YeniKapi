package com.virtus.yenikapi

import com.virtus.yenikapi.core.*
import org.junit.Assert.*
import org.junit.Test

class CoreTest {
    private fun bytes(vararg v: Int) = ByteArray(v.size) { v[it].toByte() }

    private fun dnsResponse(): ByteArray {
        // discord.com A 162.159.128.233 TTL 300, sıkıştırılmış ad
        val q = bytes(7) + "discord".toByteArray() + bytes(3) + "com".toByteArray() + bytes(0, 0, 1, 0, 1)
        val a = bytes(0xC0, 12, 0, 1, 0, 1, 0, 0, 1, 0x2C, 0, 4, 162, 159, 128, 233)
        return bytes(0x12, 0x34, 0x81, 0x80, 0, 1, 0, 1, 0, 0, 0, 0) + q + a
    }

    private fun ipv4Udp(src: IntArray, dst: IntArray, sp: Int, dp: Int, pay: ByteArray): ByteArray {
        val p = ByteArray(28 + pay.size)
        p[0] = 0x45; p[2] = ((28 + pay.size) shr 8).toByte(); p[3] = (28 + pay.size).toByte(); p[8] = 64; p[9] = 17
        for (i in 0..3) { p[12 + i] = src[i].toByte(); p[16 + i] = dst[i].toByte() }
        p[20] = (sp shr 8).toByte(); p[21] = sp.toByte(); p[22] = (dp shr 8).toByte(); p[23] = dp.toByte()
        p[24] = ((8 + pay.size) shr 8).toByte(); p[25] = (8 + pay.size).toByte()
        System.arraycopy(pay, 0, p, 28, pay.size)
        return p
    }

    @Test fun dnsParse() {
        val r = dnsResponse(); val got = mutableListOf<Pair<String, String>>()
        Packets.parseDns(r, 0, r.size) { ip, n -> got += ip to n }
        assertEquals(listOf("162.159.128.233" to "discord.com"), got)
        assertEquals(300, Packets.minTtl(r))
    }

    @Test fun dnsParseGarbageNeverThrows() {
        val rnd = java.util.Random(1)
        repeat(5000) {
            val b = ByteArray(rnd.nextInt(80)).also { rnd.nextBytes(it) }
            Packets.parseDns(b, 0, b.size) { _, _ -> }
            Packets.minTtl(b)
            Packets.dnsPayload(b, 0, b.size)
        }
    }

    @Test fun replyPacketIsValid() {
        val query = bytes(0x12, 0x34, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0)
        val req = ipv4Udp(intArrayOf(10, 10, 10, 10), intArrayOf(10, 10, 10, 53), 50001, 53, query)
        val (o, e) = Packets.dnsPayload(req, 0, req.size)!!
        assertEquals(28, o); assertEquals(req.size, e)
        val ans = dnsResponse()
        val rep = Packets.buildReply(req, o - 8, ans)
        assertEquals(28 + ans.size, rep.size)
        assertEquals(0, Packets.checksum(rep, 0, 20, 0)) // IPv4 başlık sağlaması doğru
        // kaynak/hedef ters
        assertArrayEquals(bytes(10, 10, 10, 53), rep.copyOfRange(12, 16))
        assertArrayEquals(bytes(10, 10, 10, 10), rep.copyOfRange(16, 20))
        assertEquals(53, Packets.u16(rep, 20)); assertEquals(50001, Packets.u16(rep, 22))
        // UDP sağlaması (sözde başlıkla) doğrulanır
        var pseudo = 17L + (8 + ans.size); var i = 12
        while (i < 20) { pseudo += Packets.u16(rep, i); i += 2 }
        assertEquals(0, Packets.checksum(rep, 20, 8 + ans.size, pseudo))
    }

    @Test fun replyIpv6() {
        val pay = bytes(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)
        val req = ByteArray(48 + 12)
        req[0] = 0x60; req[6] = 17; req[8] = 0xfd.toByte(); req[24] = 0xfd.toByte(); req[39] = 0x53
        req[40] = 0xC3.toByte(); req[41] = 0x51; req[43] = 53
        val rep = Packets.buildReply(req, 40, pay)
        assertEquals(48 + pay.size, rep.size); assertEquals(0x53.toByte(), rep[23])
        var pseudo = 17L + 8 + pay.size; var i = 8
        while (i < 40) { pseudo += Packets.u16(rep, i); i += 2 }
        assertEquals(0, Packets.checksum(rep, 40, 8 + pay.size, pseudo))
    }

    @Test fun baseDomain() {
        assertEquals("discord.com", Fmt.baseDomain("cdn.gateway.discord.com"))
        assertEquals("example.com.tr", Fmt.baseDomain("www.example.com.tr"))
        assertEquals("bbc.co.uk", Fmt.baseDomain("news.bbc.co.uk"))
        assertEquals("discord.gg", Fmt.baseDomain("discord.gg"))
    }

    @Test fun argsBuilder() {
        assertEquals(listOf("--fake-data", ":a b", "-s1"), Strategies.tokenize("""--fake-data ":a b" -s1"""))
        val s = Settings(presetId = "alt6", hostMode = HostMode.LIST, hosts = "discord.com\n# yorum\n\nroblox.com")
        val a = Strategies.buildArgs(s)
        assertEquals(listOf("ciadpi", "-i", "127.0.0.1", "-p", "1080", "--hosts", ":discord.com roblox.com", "--split", "1+s", "--tlsrec", "1+s"), a)
        // otomatik ama tarama yoksa ilk ön ayar
        assertEquals(Strategies.presets.first().args, Strategies.desyncArgs(Settings(presetId = Strategies.AUTO, autoArgs = "")))
        assertEquals("-r 1+s", Strategies.desyncArgs(Settings(presetId = Strategies.AUTO, autoArgs = "-r 1+s")))
    }

    @Test fun dnsSelection() {
        assertNull(Strategies.plainDns(Settings(dns = "doh")))
        assertNotNull(Strategies.dohChain(Settings(dns = "doh")))
        assertEquals("77.88.8.8", Strategies.plainDns(Settings(dns = "preset", presetId = "tr_std")))
        assertEquals("1.1.1.1", Strategies.plainDns(Settings(dns = "1.1.1.1")))
        assertNull(Strategies.plainDns(Settings(dns = "system")))
        assertEquals("https://x/dns-query", Strategies.dohChain(Settings(dns = "doh-custom", dohUrl = "https://x/dns-query"))!!.first())
    }
}

class RoutesTest {
    private fun ip(s: String) = Routes.parse("$s/32")
    private fun covered(r: List<Routes.Cidr>, a: Routes.Cidr) = r.any { c ->
        val mask = if (c.len == 0) 0L else (0xFFFFFFFFL shl (32 - c.len)) and 0xFFFFFFFFL
        (a.addr and mask) == (c.addr and mask)
    }
    @Test fun lanExcluded() {
        val r = Routes.exclude(Routes.LAN)
        for (x in listOf("192.168.1.1", "10.0.0.5", "172.20.1.1", "169.254.3.3", "239.255.255.250", "255.255.255.255")) assertFalse(x, covered(r, ip(x)))
        for (x in listOf("8.8.8.8", "162.159.128.233", "198.18.0.53", "172.32.0.1", "11.0.0.1", "1.1.1.1", "223.255.255.254")) assertTrue(x, covered(r, ip(x)))
        assertTrue("rota sayısı ${r.size}", r.size in 1..40)
    }

    @Test fun speedTestHelpers() {
        assertEquals("https://h.nflxvideo.net/speedtest/range/0-100?c=tr&n=1", SpeedTest.fastRange("https://h.nflxvideo.net/speedtest?c=tr&n=1", 100))
        assertEquals("https://h/x/range/0-5", SpeedTest.fastRange("https://h/x", 5))
        assertEquals("YXNkZmFzZGxmbnNkYWZoYXNkZmhrYWxm", SpeedTest.fastToken("a=1,b={https:!0,token:\"YXNkZmFzZGxmbnNkYWZoYXNkZmhrYWxm\",urlCount:5}"))
        assertNull(SpeedTest.fastToken("nothing"))
        assertEquals("1.2.3.4" to "Türk Telekom", SpeedTest.ooklaClient("<settings><client ip=\"1.2.3.4\" lat=\"41\" isp=\"Türk Telekom\" /></settings>"))
        assertEquals(100.0, SpeedTest.mbps(12_500_000, 1000), 0.001)
    }

    @Test fun changelog() {
        val l = com.virtus.yenikapi.ui.changelogLines("# Y\n\n## 1.0.1\n- B\n\n## 1.0.0\n- A\n")
        assertEquals(listOf("Sürüm 1.0.1 — B", "Sürüm 1.0.0 — A"), l)
    }

    @Test fun whatsNewSince() {
        val md = "# Y\n\n## 0.6.0\n- C\n\n## 0.5.10\n- B\n\n## 0.5.2\n- A\n"
        assertEquals(listOf("0.6.0", "0.5.10"), WhatsNew.since(md, "0.5.2", "0.6.0").map { it.first })
        assertEquals(listOf("0.6.0"), WhatsNew.since(md, "", "0.6.0").map { it.first })
        assertEquals(listOf("0.5.10"), WhatsNew.since(md, "0.5.2", "0.5.10").map { it.first })
        assertTrue(WhatsNew.cmp("0.5.10", "0.5.9") > 0)
        val p = WhatsNew.since("## 1.0.0\n- Ortak\n- Windows: W\n- Android: telefon\n## 0.9.0\n- Windows: yalnız W\n", "0.8.0", "1.0.0")
        assertEquals(listOf("1.0.0" to listOf("Ortak", "Telefon")), p)
    }
}
