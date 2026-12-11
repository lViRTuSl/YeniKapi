package com.virtus.yenikapi.core

import java.io.InputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import kotlin.concurrent.thread

data class ProbeResult(val args: String, val ok: Boolean, val ms: Long, val detail: String)

/**
 * SplitCord-Turkey'deki "otomatik tarama"nın Android karşılığı:
 * her argüman setiyle byedpi'yi test portunda açar, discord.com/app'e SOCKS5 üzerinden gerçek TLS isteği atar.
 * Motor (VPN) kapalıyken çalıştırılmalıdır (byedpi tek örnek çalışır).
 */
object Tester {
    private val doh = Doh(Strategies.dohPool, false)

    fun probeArgs(s: Settings, desync: String, targets: List<String>): ProbeResult {
        val args = Strategies.buildArgs(s.copy(hostMode = HostMode.ALL), Strategies.TEST_PORT, desync)
        val exit = java.util.concurrent.atomic.AtomicInteger(Int.MIN_VALUE)
        val t = thread(name = "yk-test", isDaemon = true) { exit.set(ByeDpi.run(args)) }
        try {
            if (!waitPort(Strategies.TEST_PORT, 2000, exit)) return ProbeResult(desync, false, 0, if (exit.get() != Int.MIN_VALUE) "Geçersiz argüman (kod ${exit.get()})" else "Proxy açılmadı")
            var total = 0L
            for (h in targets) {
                val t0 = System.currentTimeMillis()
                val r = runCatching { httpsViaSocks(h) }
                if (r.isFailure) return ProbeResult(desync, false, 0, "$h: ${r.exceptionOrNull()?.javaClass?.simpleName}")
                total += System.currentTimeMillis() - t0
            }
            return ProbeResult(desync, true, total / targets.size.coerceAtLeast(1), "OK")
        } finally {
            ByeDpi.stop(); t.join(3000)
        }
    }

    /** İlk çalışan adayı döner; yasaklılar atlanır. */
    fun autoScan(s: Settings, onStep: (Int, Int, ProbeResult) -> Unit): String? {
        val list = Strategies.scanCandidates.filter { it !in s.banned }
        list.forEachIndexed { i, c ->
            val r = probeArgs(s, c, listOf("discord.com"))
            onStep(i + 1, list.size, r)
            if (r.ok) return c
        }
        return null
    }

    /** [port]'taki çalışan proxy üzerinden [n] istek; hepsi başarılıysa ortanca süre (ms), değilse null. */
    fun measure(port: Int, n: Int = 3, host: String = "discord.com"): Long? {
        val l = (0 until n).map {
            val t0 = System.nanoTime()
            runCatching { httpsViaSocks(host, port = port) }.getOrElse { return null }
            (System.nanoTime() - t0) / 1_000_000
        }.sorted()
        return l[l.size / 2]
    }

    /** Arka plan ayarı (ayrı süreçte): her aday test portunda açılır ve ölçülür. Canlı bağlantıya dokunmaz. */
    fun rank(s: Settings, cands: List<String>): List<Pair<String, Long?>> = cands.map { c ->
        val args = Strategies.buildArgs(s.copy(hostMode = HostMode.ALL), Strategies.TEST_PORT, c)
        val exit = java.util.concurrent.atomic.AtomicInteger(Int.MIN_VALUE)
        val t = thread(name = "yk-rank", isDaemon = true) { exit.set(ByeDpi.run(args)) }
        try { c to (if (waitPort(Strategies.TEST_PORT, 2000, exit)) measure(Strategies.TEST_PORT) else null) }
        finally { ByeDpi.stop(); t.join(3000) }
    }

    private fun waitPort(port: Int, timeout: Long, exit: java.util.concurrent.atomic.AtomicInteger): Boolean {
        val end = System.currentTimeMillis() + timeout
        while (System.currentTimeMillis() < end && exit.get() == Int.MIN_VALUE) {
            val ok = runCatching { Socket().use { it.connect(InetSocketAddress("127.0.0.1", port), 200) } }.isSuccess
            if (ok) return true
            Thread.sleep(80)
        }
        return false
    }

    private fun resolve(host: String): InetAddress {
        val q = buildQuery(host)
        val a = doh.query(q)?.let { firstA(it) }
        return a ?: InetAddress.getByName(host)
    }

    private fun httpsViaSocks(host: String, path: String = "/app", port: Int = Strategies.TEST_PORT): Int {
        val ip = resolve(host).address
        val s = Socket(); s.soTimeout = 6000
        s.connect(InetSocketAddress("127.0.0.1", port), 2000)
        val o = s.getOutputStream(); val i = s.getInputStream()
        o.write(byteArrayOf(5, 1, 0)); readN(i, 2)
        o.write(byteArrayOf(5, 1, 0, 1) + ip + byteArrayOf(1, 0xBB.toByte()))
        val rep = readN(i, 10); if (rep[1].toInt() != 0) error("SOCKS ${rep[1]}")
        val ssl = (SSLSocketFactory.getDefault() as SSLSocketFactory).createSocket(s, host, 443, true) as SSLSocket
        ssl.sslParameters = ssl.sslParameters.apply { serverNames = listOf(SNIHostName(host)) }
        ssl.use {
            it.startHandshake()
            it.outputStream.write("GET $path HTTP/1.1\r\nHost: $host\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n".toByteArray())
            val line = it.inputStream.bufferedReader().readLine() ?: error("yanıt yok")
            return line.split(" ").getOrNull(1)?.toIntOrNull() ?: error("geçersiz yanıt")
        }
    }

    private fun readN(i: InputStream, n: Int): ByteArray {
        val b = ByteArray(n); var r = 0
        while (r < n) { val k = i.read(b, r, n - r); if (k < 0) error("EOF"); r += k }
        return b
    }

    private fun buildQuery(host: String): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        out.write(byteArrayOf(0x12, 0x34, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0))
        host.split('.').forEach { out.write(it.length); out.write(it.toByteArray()) }
        out.write(byteArrayOf(0, 0, 1, 0, 1))
        return out.toByteArray()
    }

    private fun firstA(r: ByteArray): InetAddress? {
        fun u16(o: Int) = ((r[o].toInt() and 0xFF) shl 8) or (r[o + 1].toInt() and 0xFF)
        fun skipName(p0: Int): Int { var p = p0
            while (true) { val l = r[p].toInt() and 0xFF
                if (l == 0) return p + 1; if (l and 0xC0 == 0xC0) return p + 2; p += l + 1 } }
        var p = skipName(12) + 4
        repeat(u16(6)) {
            p = skipName(p); val type = u16(p); val len = u16(p + 8); p += 10
            if (type == 1 && len == 4) return InetAddress.getByAddress(r.copyOfRange(p, p + 4))
            p += len
        }
        return null
    }
}
