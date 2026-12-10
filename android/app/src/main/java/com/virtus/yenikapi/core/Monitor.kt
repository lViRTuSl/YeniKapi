package com.virtus.yenikapi.core

import android.content.Context
import android.net.ConnectivityManager
import android.os.ParcelFileDescriptor
import android.system.Os
import android.util.Log
import com.virtus.yenikapi.data.AppDb
import com.virtus.yenikapi.data.EndpointStat
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.first
import java.net.InetAddress
import java.net.InetSocketAddress
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.LinkedBlockingQueue
import kotlin.concurrent.thread

/**
 * C aktarım katmanının Kotlin tarafı:
 *  - DoH: C'den gelen DNS sorgularını çözer, yanıt paketini geri yollar
 *  - İzleme: akış özetlerini okur, UID eşler, canlı hızları ve veritabanı kayıtlarını üretir.
 * Ekranda canlı görünüm yokken saniyelik iş yapılmaz; yalnızca dakikada bir özet yazılır.
 */
class Monitor(private val ctx: Context, private val side: ParcelFileDescriptor, private val doh: Doh?, private val track: Boolean) {
    private class Info(val ip: String, val lip: InetAddress, val rip: InetAddress, val lport: Int, val rport: Int, val proto: Int, val first: Long) {
        @Volatile var uid = -2
        var rx = 0L; var tx = 0L; var last = 0L; var sni: String? = null
        var tickRx = 0L; var tickTx = 0L; var dbRx = 0L; var dbTx = 0L; var counted = false
    }

    private val infos = HashMap<Long, Info>()
    private val dnsMap = ConcurrentHashMap<String, String>()
    private val cm = ctx.getSystemService(ConnectivityManager::class.java)
    private val uidExec = Executors.newSingleThreadExecutor()
    private val dnsExec = ThreadPoolExecutor(1, 4, 30, TimeUnit.SECONDS, LinkedBlockingQueue(256), ThreadPoolExecutor.DiscardOldestPolicy())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val buf: ByteBuffer? = if (track) ByteBuffer.allocateDirect(2048 * Relay.REC_SIZE).order(ByteOrder.nativeOrder()) else null
    @Volatile private var alive = true
    private var reader: Thread? = null

    fun start() {
        reader = thread(name = "yk-side", isDaemon = true) {
            val b = ByteArray(65536)
            try {
                while (alive) {
                    val n = Os.read(side.fileDescriptor, b, 0, b.size)
                    if (n <= 0) break
                    when (b[0].toInt()) {
                        1 -> doh?.let { d -> val pkt = b.copyOfRange(1, n); dnsExec.execute { answer(d, pkt) } }
                        2 -> Packets.dnsPayload(b, 1, n)?.let { (o, e) -> learn(b, o, e) }
                    }
                }
            } catch (e: Exception) { if (alive) Log.w(TAG, "side: $e") }
        }
        if (track) scope.launch { loop() }
    }

    /** Relay durdurulduktan sonra çağrılır. */
    fun stop() {
        alive = false
        scope.cancel()
        if (track) runCatching { synchronized(infos) { tick(System.currentTimeMillis(), true, 1) } }
        runCatching { side.close() }
        reader?.join(500)
        uidExec.shutdownNow(); dnsExec.shutdownNow()
        Engine.appSpeeds.value = emptyMap(); Engine.flows.value = emptyList()
    }

    // ---- DoH ----
    private fun answer(d: Doh, pkt: ByteArray) {
        val (o, e) = Packets.dnsPayload(pkt, 0, pkt.size) ?: return
        val ans = d.query(pkt.copyOfRange(o, e)) ?: return
        if (track) learn(ans, 0, ans.size)
        val out = Packets.buildReply(pkt, o - 8, ans)
        if (alive) runCatching { Os.write(side.fileDescriptor, out, 0, out.size) }
    }

    private fun learn(b: ByteArray, off: Int, end: Int) {
        Packets.parseDns(b, off, end) { ip, name -> dnsMap[ip] = name }
        if (dnsMap.size > 8000) dnsMap.clear()
    }

    // ---- İzleme ----
    private suspend fun loop() {
        var lastTick = System.currentTimeMillis()
        var lastDb = lastTick
        while (currentCoroutineContext().isActive) {
            if (Engine.liveWanted) delay(1000)
            else withTimeoutOrNull(15_000) { Engine.liveSignal.first { it } }
            val now = System.currentTimeMillis()
            val flushDb = now - lastDb >= 60_000
            synchronized(infos) { tick(now, flushDb, ((now - lastTick).coerceAtLeast(1) + 500) / 1000) }
            lastTick = now
            if (flushDb) lastDb = now
        }
    }

    private fun tick(now: Long, flushDb: Boolean, secs: Long) {
        val bb = buf ?: return
        bb.clear()
        val n = Relay.nativeSnapshot(bb)
        val live = Engine.liveWanted
        val speeds = HashMap<Int, Speed>()
        val session = HashMap(Engine.appSession.value)
        val liveList = if (live) ArrayList<LiveFlow>(n) else null
        val seen = HashSet<Long>(n * 2)
        val dead = ArrayList<Long>()
        val host = ByteArray(96)
        for (i in 0 until n) {
            val o = i * Relay.REC_SIZE
            val key = bb.getLong(o)
            seen += key
            var info = infos[key]
            if (info == null) {
                val v6 = bb.get(o + 41).toInt() != 0
                val alen = if (v6) 16 else 4
                val lip = ByteArray(alen).also { a -> for (k in 0 until alen) a[k] = bb.get(o + 48 + k) }
                val rip = ByteArray(alen).also { a -> for (k in 0 until alen) a[k] = bb.get(o + 64 + k) }
                val ripA = InetAddress.getByAddress(rip)
                info = Info(ripA.hostAddress ?: "", InetAddress.getByAddress(lip), ripA,
                    bb.getShort(o + 44).toInt() and 0xFFFF, bb.getShort(o + 46).toInt() and 0xFFFF,
                    bb.get(o + 40).toInt() and 0xFF, bb.getLong(o + 24))
                infos[key] = info
                val cu = bb.getInt(o + 176)   // C katmanının çözdüğü UID
                if (cu != -2) info.uid = cu
                else { val inf = info
                    uidExec.execute { inf.uid = runCatching { cm.getConnectionOwnerUid(inf.proto, InetSocketAddress(inf.lip, inf.lport), InetSocketAddress(inf.rip, inf.rport)) }.getOrDefault(-1) } }
            }
            info.rx = bb.getLong(o + 8); info.tx = bb.getLong(o + 16); info.last = bb.getLong(o + 32)
            if (info.sni == null && bb.get(o + 80).toInt() != 0) {
                var len = 0; while (len < 95 && bb.get(o + 80 + len).toInt() != 0) { host[len] = bb.get(o + 80 + len); len++ }
                info.sni = String(host, 0, len, Charsets.US_ASCII)
            }
            val drx = info.rx - info.tickRx; val dtx = info.tx - info.tickTx
            info.tickRx = info.rx; info.tickTx = info.tx
            if (drx + dtx > 0) {
                val s = speeds[info.uid] ?: Speed(); speeds[info.uid] = Speed(s.down + drx / secs, s.up + dtx / secs)
                val t = session[info.uid] ?: Speed(); session[info.uid] = Speed(t.down + drx, t.up + dtx)
            }
            if (bb.get(o + 42).toInt() != 0) dead += key
            else liveList?.add(LiveFlow(key, info.uid, info.proto, info.ip, info.rport, info.sni ?: dnsMap[info.ip], info.rx, info.tx, info.first, info.last, (drx + dtx) / secs, bb.get(o + 43).toInt() != 0))
        }
        Engine.appSession.value = session
        Engine.appSpeeds.value = if (live) speeds else emptyMap()
        if (liveList != null) Engine.flows.value = liveList.sortedWith(compareByDescending<LiveFlow> { it.speed }.thenByDescending { it.last }).take(300)

        val gone = infos.keys.filter { it !in seen } + dead
        if (flushDb || gone.isNotEmpty()) writeDb(if (flushDb) infos.keys.toList() else gone)
        gone.forEach { infos.remove(it) }
    }

    private fun writeDb(keys: List<Long>) {
        val dao = AppDb.get(ctx).dao()
        val day = java.time.LocalDate.now().toEpochDay()
        val rows = ArrayList<EndpointStat>()
        for (k in keys) {
            val f = infos[k] ?: continue
            if (f.uid == -2) continue
            val drx = f.rx - f.dbRx; val dtx = f.tx - f.dbTx
            if (drx + dtx <= 0 && f.counted) continue
            rows += EndpointStat(day, f.uid, f.ip, f.rport, f.proto, f.sni ?: dnsMap[f.ip], drx, dtx, if (f.counted) 0 else 1, f.first, f.last)
            f.dbRx = f.rx; f.dbTx = f.tx; f.counted = true
        }
        if (rows.isNotEmpty()) runCatching { dao.addAll(rows) }.onFailure { Log.w(TAG, "db: $it") }
    }

    companion object { private const val TAG = "Monitor" }
}
