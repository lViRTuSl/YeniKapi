package com.virtus.yenikapi.core

import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL
import java.util.UUID
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.abs

enum class SpeedProvider(val title: String) { SPEEDTEST("Speedtest"), FAST("Fast.com") }

data class SpeedResult(
    val provider: SpeedProvider, val downMbps: Double, val upMbps: Double, val pingMs: Int, val jitterMs: Int,
    val server: String, val isp: String, val ip: String, val downBytes: Long, val upBytes: Long,
    /** true = diğer uygulamalar durduruldu, false = durdurulamadı (Kalkan kapalı / hızlı yol), null = istenmedi */
    val paused: Boolean, val at: Long = System.currentTimeMillis(),
)

sealed interface SpeedState {
    data object Idle : SpeedState
    data class Running(val phase: String, val mbps: Double, val progress: Float) : SpeedState
    data class Done(val r: SpeedResult) : SpeedState
    data class Failed(val msg: String) : SpeedState
}

/** Speedtest (Ookla sunucuları) ve Fast.com (Netflix) ile hız testi. Uygulamanın kendi trafiği VPN dışındadır. */
object SpeedTest {
    private const val UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
    private const val PHASE_MS = 10_000L
    private const val WARMUP_MS = 1_500L

    private val _state = MutableStateFlow<SpeedState>(SpeedState.Idle)
    val state: StateFlow<SpeedState> = _state
    private var job: Job? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    val running get() = _state.value is SpeedState.Running

    fun start(p: SpeedProvider) {
        if (job?.isActive == true) return
        _state.value = SpeedState.Running("Hazırlanıyor", 0.0, 0f)
        job = scope.launch {
            val paused = pauseOthers(true)
            try {
                _state.value = SpeedState.Done(run(p, paused))
            } catch (e: CancellationException) {
                _state.value = SpeedState.Idle
            } catch (e: Exception) {
                _state.value = SpeedState.Failed(e.message?.takeIf { it.isNotBlank() } ?: "Bağlantı hatası")
            } finally {
                if (paused) pauseOthers(false)
            }
        }
    }

    fun cancel() { job?.cancel() }
    internal fun setForTest(s: SpeedState) { _state.value = s }
    fun reset() { if (!running) _state.value = SpeedState.Idle }

    private fun pauseOthers(on: Boolean): Boolean =
        if (on && !(Engine.isRunning && VpnEngineService.relayActive)) false
        else runCatching { Relay.nativeSetPaused(on) }.isSuccess

    // ---- Ortak ölçüm ----
    private class Target(val host: String, val port: Int, val down: (Int) -> String, val up: (Int) -> String)

    private suspend fun run(p: SpeedProvider, paused: Boolean): SpeedResult = coroutineScope {
        val info = when (p) { SpeedProvider.SPEEDTEST -> ookla(); SpeedProvider.FAST -> fast() }
        _state.value = SpeedState.Running("Gecikme", 0.0, 0.05f)
        val (ping, jitter) = latency(info.targets.first().host, info.targets.first().port)
        val (down, db) = measure("İndirme", 0.1f, info.targets, 6) { t, i, counter, stop -> download(t.down(i), counter, stop) }
        val (up, ub) = measure("Yükleme", 0.55f, info.targets, 4) { t, i, counter, stop -> upload(t.up(i), counter, stop) }
        SpeedResult(p, down, up, ping, jitter, info.server, info.isp, info.ip, db, ub, paused)
    }

    private class Info(val targets: List<Target>, val server: String, val isp: String, val ip: String)

    /** [base] ilerleme başlangıcı; her aşama %45. Isınma süresi hariç ortalama Mbps döner. */
    private suspend fun measure(name: String, base: Float, targets: List<Target>, n: Int,
                                worker: (Target, Int, AtomicLong, () -> Boolean) -> Unit): Pair<Double, Long> = coroutineScope {
        val counter = AtomicLong()
        val t0 = System.nanoTime()
        fun ms() = (System.nanoTime() - t0) / 1_000_000
        val ctx = coroutineContext
        val stop = { ms() >= PHASE_MS || !ctx.isActive }
        val jobs = (0 until n).map { i ->
            launch(Dispatchers.IO) {
                var k = 0
                while (!stop() && isActive) {
                    runCatching { worker(targets[(i + k) % targets.size], i * 100 + k, counter, stop) }
                    k++
                    if (k > 50) break
                }
            }
        }
        var warmBytes = -1L
        while (!stop()) {
            delay(200)
            val el = ms()
            if (warmBytes < 0 && el >= WARMUP_MS) warmBytes = counter.get()
            val live = if (warmBytes >= 0 && el > WARMUP_MS) mbps(counter.get() - warmBytes, el - WARMUP_MS) else mbps(counter.get(), el)
            _state.value = SpeedState.Running(name, live, base + 0.45f * (el.toFloat() / PHASE_MS).coerceAtMost(1f))
        }
        jobs.forEach { it.cancel() }
        val total = counter.get()
        val res = if (warmBytes >= 0) mbps(total - warmBytes, ms() - WARMUP_MS) else mbps(total, ms())
        if (total < 64 * 1024) error("$name ölçülemedi: sunucuya ulaşılamadı.")
        res to total
    }

    internal fun mbps(bytes: Long, ms: Long): Double = if (ms <= 0) 0.0 else bytes * 8.0 / ms / 1000.0

    private fun open(url: String, method: String = "GET"): HttpURLConnection =
        (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = method; connectTimeout = 5000; readTimeout = 5000; useCaches = false
            setRequestProperty("User-Agent", UA); setRequestProperty("Cache-Control", "no-cache")
        }

    private fun download(url: String, counter: AtomicLong, stop: () -> Boolean) {
        val c = open(url)
        try {
            if (c.responseCode !in 200..299) error("HTTP ${c.responseCode}")
            c.inputStream.use { ins ->
                val buf = ByteArray(64 * 1024)
                while (!stop()) { val r = ins.read(buf); if (r < 0) break; counter.addAndGet(r.toLong()) }
            }
        } finally { c.disconnect() }
    }

    private val junk = ByteArray(256 * 1024).also { java.util.Random(7).nextBytes(it) }

    private fun upload(url: String, counter: AtomicLong, stop: () -> Boolean) {
        val size = 25 * 1024 * 1024
        val c = open(url, "POST")
        try {
            c.doOutput = true
            c.setFixedLengthStreamingMode(size)
            c.setRequestProperty("Content-Type", "application/octet-stream")
            c.outputStream.use { out ->
                var sent = 0
                while (sent < size && !stop()) {
                    val n = minOf(junk.size, size - sent)
                    out.write(junk, 0, n); sent += n; counter.addAndGet(n.toLong())
                }
                if (stop()) return  // süre doldu: bağlantı kesilir
            }
            c.responseCode
        } finally { c.disconnect() }
    }

    /** TCP bağlantı süresi ile gecikme (ms) ve titreşim (ms). */
    private fun latency(host: String, port: Int): Pair<Int, Int> {
        val l = (0 until 6).mapNotNull {
            runCatching {
                val t = System.nanoTime()
                Socket().use { s -> s.connect(InetSocketAddress(host, port), 3000) }
                (System.nanoTime() - t) / 1e6
            }.getOrNull()
        }.drop(1).ifEmpty { return 0 to 0 }
        val jit = if (l.size > 1) l.zipWithNext { a, b -> abs(a - b) }.average() else 0.0
        return l.min().toInt() to jit.toInt()
    }

    private fun get(url: String): String {
        val c = open(url)
        try {
            if (c.responseCode !in 200..299) error("HTTP ${c.responseCode}: $url")
            return c.inputStream.use(InputStream::readBytes).decodeToString()
        } finally { c.disconnect() }
    }

    // ---- Speedtest (Ookla) ----
    private fun ookla(): Info {
        _state.value = SpeedState.Running("Sunucu aranıyor", 0.0, 0.02f)
        val arr = JSONArray(get("https://www.speedtest.net/api/js/servers?engine=js&https_functional=true&limit=10"))
        val servers = ooklaServers(arr)
        if (servers.isEmpty()) error("Speedtest sunucusu bulunamadı.")
        // En düşük bağlantı süresine sahip ilk 3 sunucu
        val ranked = servers.take(6).map { s -> s to (runCatching {
            val t = System.nanoTime(); Socket().use { it.connect(InetSocketAddress(s.first, s.second), 1500) }; System.nanoTime() - t
        }.getOrNull() ?: Long.MAX_VALUE) }.filter { it.second != Long.MAX_VALUE }.sortedBy { it.second }.map { it.first }
        if (ranked.isEmpty()) error("Speedtest sunucularına ulaşılamadı.")
        val best = ranked.first()
        val targets = listOf(best).map { (h, p, _) ->
            Target(h, p, { _ -> "https://$h:$p/download?nocache=${UUID.randomUUID()}&size=25000000" },
                { _ -> "https://$h:$p/upload?nocache=${UUID.randomUUID()}" })
        }
        val (ip, isp) = runCatching { ooklaClient(get("https://www.speedtest.net/speedtest-config.php")) }.getOrDefault("" to "")
        return Info(targets, best.third, isp, ip)
    }

    /** (host, port, "Sponsor — Şehir") */
    internal fun ooklaServers(arr: JSONArray): List<Triple<String, Int, String>> = (0 until arr.length()).mapNotNull { i ->
        val o = arr.optJSONObject(i) ?: return@mapNotNull null
        val hp = o.optString("host").ifEmpty { return@mapNotNull null }
        val host = hp.substringBeforeLast(':', hp); val port = hp.substringAfterLast(':', "8080").toIntOrNull() ?: 8080
        Triple(host, port, listOf(o.optString("sponsor"), o.optString("name")).filter { it.isNotBlank() }.joinToString(" — "))
    }

    internal fun ooklaClient(xml: String): Pair<String, String> {
        val tag = Regex("<client [^>]*>").find(xml)?.value ?: return "" to ""
        fun attr(n: String) = Regex("""\b$n="([^"]*)"""").find(tag)?.groupValues?.get(1).orEmpty()
        return attr("ip") to attr("isp")
    }

    // ---- Fast.com (Netflix) ----
    private fun fast(): Info {
        _state.value = SpeedState.Running("Sunucu aranıyor", 0.0, 0.02f)
        val page = get("https://fast.com/")
        val js = Regex("""src="(/app-[^"]+\.js)"""").find(page)?.groupValues?.get(1) ?: error("Fast.com yanıtı anlaşılamadı.")
        val token = fastToken(get("https://fast.com$js")) ?: error("Fast.com anahtarı alınamadı.")
        val o = JSONObject(get("https://api.fast.com/netflix/speedtest/v2?https=true&token=$token&urlCount=5"))
        val urls = (0 until (o.optJSONArray("targets")?.length() ?: 0)).mapNotNull { o.getJSONArray("targets").optJSONObject(it) }
        if (urls.isEmpty()) error("Fast.com sunucusu bulunamadı.")
        val targets = urls.map { t ->
            val u = URL(t.getString("url"))
            Target(u.host, if (u.port > 0) u.port else 443, { _ -> fastRange(t.getString("url"), 26_214_400) },
                { _ -> fastRange(t.getString("url"), 26_214_400) })
        }
        val loc = urls.first().optJSONObject("location")
        val c = o.optJSONObject("client")
        val server = "Netflix" + (loc?.let { " — " + listOf(it.optString("city"), it.optString("country")).filter(String::isNotBlank).joinToString(", ") } ?: "")
        return Info(targets, server, c?.optString("isp").orEmpty(), c?.optString("ip").orEmpty())
    }

    internal fun fastToken(js: String): String? = Regex("""token:"([A-Za-z]+)"""").find(js)?.groupValues?.get(1)

    /** https://h/speedtest?x=1 -> https://h/speedtest/range/0-N?x=1 */
    internal fun fastRange(url: String, n: Int): String {
        val q = url.indexOf('?')
        return if (q < 0) "$url/range/0-$n" else url.substring(0, q) + "/range/0-$n" + url.substring(q)
    }
}
