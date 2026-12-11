package com.virtus.yenikapi.core

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.VpnService
import android.os.ParcelFileDescriptor
import android.os.PowerManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.virtus.yenikapi.MainActivity
import com.virtus.yenikapi.R
import com.virtus.yenikapi.data.AppDb
import com.virtus.yenikapi.widget.Widgets
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File
import java.net.Inet6Address
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread

/**
 * YeniKapı motoru (root gerektirmez):
 * Uygulamalar -> TUN -> [relay.c: DoH/QUIC/izleme, gerekmiyorsa hiç yok] -> hev-socks5-tunnel -> byedpi -> İnternet
 * Kullanıcı kapatmadıkça çalışır: START_STICKY, açılışta başlatma, her zaman açık VPN ve bekçi görevi.
 */
class VpnEngineService : VpnService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex()
    private var tun: ParcelFileDescriptor? = null
    private var relayOn = false
    private var monitor: Monitor? = null
    private var proxyThread: Thread? = null
    private val proxyExit = AtomicInteger(Int.MIN_VALUE)
    private var notifJob: Job? = null
    private var screenOn = true
    private var appliedTunKey: Any? = null
    private var appliedArgs: List<String>? = null

    private val screenRx = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) { screenOn = i.action == Intent.ACTION_SCREEN_ON; updateNotifLoop() }
    }

    override fun onCreate() {
        super.onCreate()
        Prefs.init(this)
        screenOn = getSystemService(PowerManager::class.java).isInteractive
        registerReceiver(screenRx, IntentFilter().apply { addAction(Intent.ACTION_SCREEN_ON); addAction(Intent.ACTION_SCREEN_OFF) })
        // Ayar değişikliklerini otomatik uygula (debounce): yalnızca argüman değiştiyse byedpi sıcak değişim, aksi halde TUN yeniden kurulur.
        scope.launch {
            Prefs.flow.drop(1).debounce(700).collect { s ->
                if (!Engine.isRunning || Engine.scanning) return@collect
                if (s.tunKey != appliedTunKey) lock.withLock { stopLocked(); startLocked() }
                else {
                    if (Strategies.buildArgs(s) != appliedArgs) lock.withLock { swapProxy(s) }
                    applyFirewall(s)   // kural değişiklikleri bağlantı kopmadan anında uygulanır
                    postNotification()
                }
            }
        }
        scope.launch { Prefs.flow.map { it.liveNotif }.distinctUntilChanged().collect { updateNotifLoop() } }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // startForegroundService sonrası 5 sn kuralı: bildirim hemen gösterilir.
        if (intent?.action != ACTION_STOP && intent?.action != ACTION_PAUSE) postNotification(if (Engine.isRunning) null else "Bağlanıyor…")
        when (intent?.action) {
            ACTION_STOP -> scope.launch { Prefs.update { it.copy(wantRunning = false) }; lock.withLock { stopLocked() }; finish() }
            ACTION_PAUSE -> scope.launch { lock.withLock { stopLocked() }; finish() }
            else -> {
                // null intent = sistem yeniden başlattı (START_STICKY); VpnService arayüzü = her zaman açık VPN
                if (intent == null && !Prefs.value.wantRunning) { scope.launch { finish() }; return START_NOT_STICKY }
                Prefs.update { it.copy(wantRunning = true) }
                scope.launch { lock.withLock { if (!Engine.isRunning) startLocked() } }
            }
        }
        return START_STICKY
    }

    override fun onRevoke() {
        // Başka bir VPN devraldı veya kullanıcı sistemden kapattı: onunla savaşma.
        scope.launch {
            Prefs.update { it.copy(wantRunning = false) }
            lock.withLock { stopLocked() }
            notifyInfo("YeniKapı durdu", "Başka bir VPN etkinleştirildi veya VPN izni geri alındı.")
            finish()
        }
    }

    override fun onDestroy() {
        runCatching { unregisterReceiver(screenRx) }
        runBlocking { withTimeoutOrNull(4000) { lock.withLock { stopLocked() } } }
        scope.cancel()
        super.onDestroy()
    }

    private fun finish() {
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    // ---- Başlat / durdur ----
    private suspend fun startLocked() {
        val s = Prefs.value
        Engine.status.value = EngineStatus.Starting
        Widgets.refresh(this)
        try {
            startProxy(s)

            val v6 = when (s.ipv6Mode) { 1 -> true; 2 -> false; else -> hasGlobalIpv6() }
            val dohChain = Strategies.dohChain(s)
            val b = Builder().setSession("YeniKapı").setMtu(MTU).addAddress(VADDR, 32)
            if (s.bypassLan) Routes.exclude(Routes.LAN).forEach { b.addRoute(it.toString().substringBefore('/'), it.len) }
            else b.addRoute("0.0.0.0", 0)
            if (v6) b.addAddress("fd00:59:4b::10", 128).addRoute("::", 0)
            when {
                dohChain != null -> b.addDnsServer(VDNS)
                Strategies.plainDns(s) != null -> b.addDnsServer(Strategies.plainDns(s)!!)
            }
            b.setMetered(false)
            // Android Auto vb.: aracın (internetsiz) Wi‑Fi ağına doğrudan bağlanabilsinler; kuralı olanlar hariç tünel dışı
            val car = if (s.carBypass) { b.allowBypass(); Projection.PKGS - s.fwPkgs } else emptySet()
            when (s.splitMode) {
                SplitMode.ONLY -> {
                    val ok = (s.apps - car + s.fwPkgs).count { runCatching { b.addAllowedApplication(it) }.isSuccess }
                    if (ok == 0) error("Seçili uygulamalardan hiçbiri yüklü değil.")
                }
                SplitMode.EXCEPT -> { (s.apps - s.fwPkgs + car).forEach { runCatching { b.addDisallowedApplication(it) } }; b.addDisallowedApplication(packageName) }
                SplitMode.ALL -> { car.forEach { runCatching { b.addDisallowedApplication(it) } }; b.addDisallowedApplication(packageName) }
            }
            b.setConfigureIntent(PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
            val t = b.establish() ?: error("VPN izni yok. Uygulamayı açıp yeniden başlat.")
            tun = t

            // Hızlı yol: DoH/QUIC/izleme yoksa aktarım katmanı kurulmaz, TUN doğrudan tun2socks'a verilir.
            val flags = (if (dohChain != null) Relay.F_DOH else 0) or (if (s.blockQuic) Relay.F_QUIC else 0) or
                (if (s.monitor) Relay.F_TRACK else 0) or (if (s.fwActive) Relay.F_FW else 0)
            Relay.cm = getSystemService(ConnectivityManager::class.java)
            val hevFd: Int
            if (flags != 0) {
                val fds = Relay.nativeStart(t.fd, flags) ?: error("Aktarım katmanı başlatılamadı.")
                relayOn = true; relayActive = true
                hevFd = fds[0]
                monitor = Monitor(this, ParcelFileDescriptor.adoptFd(fds[1]), dohChain?.let { Doh(it, true) }, s.monitor).also { it.start() }
                watchNetwork()
                applyFirewall(s)
            } else hevFd = t.fd

            val cfg = File(filesDir, "hev.yml")
            cfg.writeText("tunnel:\n  mtu: $MTU\nmisc:\n  task-stack-size: 81920\nsocks5:\n  address: 127.0.0.1\n  port: ${Strategies.PORT}\n  udp: 'udp'\n")
            if (!TProxyService.TProxyStartService(cfg.absolutePath, hevFd)) error("tun2socks başlatılamadı.")

            appliedTunKey = s.tunKey
            Engine.status.value = EngineStatus.Running(System.currentTimeMillis(), Strategies.displayName(s))
            postNotification()
            updateNotifLoop()
            startTuneLoop()
            scope.launch { runCatching { AppDb.get(this@VpnEngineService).dao().let { it.purge(System.currentTimeMillis() - 31L * 86_400_000); it.purgeHours(System.currentTimeMillis() / 3_600_000 - 24 * 35) } } }
        } catch (e: Throwable) {
            Log.e(TAG, "start", e)
            stopLocked()
            Engine.status.value = EngineStatus.Error(e.message ?: e.toString())
            notifyInfo("YeniKapı başlatılamadı", e.message ?: "Bilinmeyen hata")
            finish()
        }
        Widgets.refresh(this)
    }

    private suspend fun startProxy(s: Settings) {
        val args = Strategies.buildArgs(s)
        proxyExit.set(Int.MIN_VALUE)
        proxyThread = thread(name = "byedpi", isDaemon = true) { proxyExit.set(ByeDpi.run(args)) }
        // Port açılana kadar bekle (en fazla 2 sn)
        repeat(40) {
            if (proxyExit.get() != Int.MIN_VALUE) error("byedpi başlatılamadı (kod ${proxyExit.get()}). Strateji argümanlarını kontrol et.")
            if (portOpen()) { appliedArgs = args; return }
            delay(50)
        }
        error("byedpi yanıt vermiyor.")
    }

    private suspend fun stopProxy() {
        runCatching { ByeDpi.stop() }
        withContext(Dispatchers.IO) { proxyThread?.join(3000) }
        proxyThread = null
    }

    /** Yalnızca strateji değiştiğinde: TUN'a dokunmadan byedpi yeniden başlatılır. */
    private suspend fun swapProxy(s: Settings) {
        stopProxy()
        try { startProxy(s) } catch (e: Throwable) {
            Engine.status.value = EngineStatus.Error(e.message ?: "byedpi hatası"); stopLocked(); finish(); return
        }
        Engine.status.value = EngineStatus.Running((Engine.status.value as? EngineStatus.Running)?.since ?: System.currentTimeMillis(), Strategies.displayName(s))
        postNotification(); Widgets.refresh(this)
    }

    private suspend fun stopLocked() {
        notifJob?.cancel(); notifJob = null
        tuneLoop?.cancel(); tuneLoop = null
        runCatching { TProxyService.TProxyStopService() }
        unwatchNetwork()
        if (relayOn) { relayActive = false; runCatching { Relay.nativeStop() }; relayOn = false }
        monitor?.stop(); monitor = null
        runCatching { tun?.close() }; tun = null
        stopProxy()
        appliedTunKey = null; appliedArgs = null
        if (Engine.status.value !is EngineStatus.Error) Engine.status.value = EngineStatus.Idle
        Engine.appSession.value = emptyMap()
        Widgets.refresh(this)
    }

    // ---- Otomatik strateji kontrolü ----
    private var tuneLoop: Job? = null
    private val tuneLock = Mutex()

    private fun startTuneLoop() {
        tuneLoop?.cancel()
        tuneLoop = scope.launch {
            delay(60_000)
            while (isActive) {
                val m = Prefs.value.autoTuneMin
                if (m > 0 && !getSystemService(PowerManager::class.java).isPowerSaveMode) tune(periodic = true)
                delay((if (m > 0) m else 30) * 60_000L)
            }
        }
    }

    /**
     * Canlı bağlantıya dokunmadan ölçer: mevcut strateji canlı proxy üzerinden, adaylar ayrı süreçteki test
     * proxy'sinde. En hızlı ve sorunsuz aday belirgin biçimde daha iyiyse (ya da mevcut çalışmıyorsa) uygulanır;
     * değişim yalnızca byedpi'yi yeniler (TUN açık kalır) ve mevcut çalışıyorsa trafik boşken yapılır.
     */
    private suspend fun tune(periodic: Boolean) {
        val s0 = Prefs.value
        if (s0.autoTuneMin == 0 || !Engine.isRunning || Engine.scanning || !tuneLock.tryLock()) return
        try {
            val live = withContext(Dispatchers.IO) { Tester.measure(Strategies.PORT, 2) }
            val cur = Strategies.desyncArgs(s0)
            val cands = (listOf(cur) + Strategies.scanCandidates.filter { it !in s0.banned }).distinct()
            val res = rankInProbe(cands) ?: return
            val curMs = res.firstOrNull { it.first == cur }?.second
            val best = res.filter { it.second != null }.minByOrNull { it.second!! }
            val t = java.text.SimpleDateFormat("HH:mm", java.util.Locale("tr")).format(java.util.Date())
            if (best == null) { Engine.tuneInfo.value = "Son kontrol $t: çalışan strateji bulunamadı"; return }
            val broken = live == null && curMs == null
            val faster = curMs != null && best.second!! <= curMs * 3 / 4 && curMs - best.second!! >= 80
            val managed = !s0.useCustom && s0.presetId == Strategies.AUTO
            Engine.tuneInfo.value = "Son kontrol $t: " + (live ?: curMs)?.let { "$it ms" }.orEmpty().ifEmpty { "mevcut strateji yanıt vermedi" }
            if (best.first == cur || (!broken && !faster)) return
            if (!managed) {
                if (broken) notifyInfo("Seçili strateji çalışmıyor", "Strateji \"Otomatik\" olursa çalışan en hızlı strateji kendiliğinden uygulanır.")
                return
            }
            if (!broken && !waitIdle()) return
            if (!Engine.isRunning || Prefs.value.autoArgs != s0.autoArgs || Prefs.value.presetId != Strategies.AUTO) return
            Prefs.update { it.copy(autoArgs = best.first) }   // ayar akışı byedpi'yi sıcak değiştirir
            Engine.tuneInfo.value = "Son kontrol $t: daha hızlı stratejiye geçildi (${curMs?.let { "$it → " }.orEmpty()}${best.second} ms)"
            Log.i(TAG, "otomatik ayar: $cur -> ${best.first} ($curMs -> ${best.second} ms, broken=$broken, periodic=$periodic)")
        } catch (e: CancellationException) { throw e
        } catch (e: Throwable) { Log.w(TAG, "otomatik ayar", e)
        } finally { tuneLock.unlock() }
    }

    private suspend fun rankInProbe(cands: List<String>): List<Pair<String, Long?>>? = withTimeoutOrNull(4 * 60_000L) {
        suspendCancellableCoroutine { k ->
            val rr = object : android.os.ResultReceiver(android.os.Handler(mainLooper)) {
                override fun onReceiveResult(code: Int, b: android.os.Bundle?) {
                    val c = b?.getStringArrayList(ProbeService.EXTRA_CANDS); val ms = b?.getLongArray(ProbeService.EXTRA_MS)
                    if (k.isActive) k.resumeWith(Result.success(if (c == null || ms == null) null else c.zip(ms.map { if (it < 0) null else it })))
                }
            }
            // ResultReceiver'ı süreçler arası güvenli taşımak için Parcel üzerinden sadeleştir
            val p = android.os.Parcel.obtain(); rr.writeToParcel(p, 0); p.setDataPosition(0)
            val plain = android.os.ResultReceiver.CREATOR.createFromParcel(p); p.recycle()
            runCatching {
                startService(Intent(this@VpnEngineService, ProbeService::class.java)
                    .putExtra(ProbeService.EXTRA_RR, plain).putStringArrayListExtra(ProbeService.EXTRA_CANDS, ArrayList(cands)))
            }.onFailure { if (k.isActive) k.resumeWith(Result.success(null)) }
        }
    }

    /** Ekran kapalıysa ya da 10 sn boyunca toplam trafik çok azsa "boş" sayılır; en fazla 15 dk beklenir. */
    private suspend fun waitIdle(): Boolean {
        repeat(90) {
            if (!screenOn) return true
            val a = android.net.TrafficStats.getTotalRxBytes() + android.net.TrafficStats.getTotalTxBytes()
            delay(10_000)
            val b = android.net.TrafficStats.getTotalRxBytes() + android.net.TrafficStats.getTotalTxBytes()
            if (b - a < 60_000) return true
            if (!Engine.isRunning) return false
        }
        return false
    }

    // ---- Güvenlik duvarı ----
    private var netCb: ConnectivityManager.NetworkCallback? = null

    private fun watchNetwork() {
        if (netCb != null) return
        val cm = getSystemService(ConnectivityManager::class.java)
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onCapabilitiesChanged(n: android.net.Network, c: android.net.NetworkCapabilities) {
                val t = when {
                    c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_WIFI) || c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_ETHERNET) -> 1
                    c.hasTransport(android.net.NetworkCapabilities.TRANSPORT_CELLULAR) -> 2
                    else -> 0
                }
                if (t != Engine.network.value) {
                    val changed = Engine.network.value != 0 || t != 0
                    Engine.network.value = t; applyFirewall(Prefs.value)
                    if (t != 0 && changed) scope.launch { delay(8_000); tune(periodic = false) }   // Wi‑Fi ↔ mobil geçişinden hemen sonra
                }
            }
            override fun onLost(n: android.net.Network) { Engine.network.value = 0 }
        }
        // Kendi uygulamamız VPN dışında olduğu için varsayılan ağ = gerçek (alttaki) ağ
        runCatching { cm.registerDefaultNetworkCallback(cb); netCb = cb }
    }

    private fun unwatchNetwork() {
        netCb?.let { runCatching { getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(it) } }
        netCb = null
    }

    @Synchronized
    private fun applyFirewall(s: Settings) {
        if (!relayOn) return
        val pm = packageManager
        fun uid(pkg: String) = if (pkg == "*") -1 else runCatching { pm.getApplicationInfo(pkg, 0).uid }.getOrNull()
        val net = Engine.network.value
        val blocked = if (!s.fwEnabled) IntArray(0) else s.fwApps.mapNotNull { (pkg, bits) ->
            val hit = when (net) { 1 -> bits and 1 != 0; 2 -> bits and 2 != 0; else -> bits != 0 }
            if (hit) uid(pkg) else null
        }.distinct().toIntArray()
        val hosts = if (!s.fwEnabled) emptyList() else s.fwHosts.mapNotNull { e ->
            val u = uid(e.substringBefore('|')) ?: return@mapNotNull null
            u to e.substringAfter('|').trim().lowercase()
        }.filter { it.second.isNotEmpty() }
        runCatching { Relay.nativeSetRules(blocked, hosts.map { it.first }.toIntArray(), hosts.map { it.second }.toTypedArray()) }
            .onFailure { Log.e(TAG, "fw", it) }
    }

    private fun portOpen() = runCatching { java.net.Socket().use { it.connect(java.net.InetSocketAddress("127.0.0.1", Strategies.PORT), 150) } }.isSuccess

    private fun hasGlobalIpv6(): Boolean = runCatching {
        val cm = getSystemService(ConnectivityManager::class.java)
        cm.getLinkProperties(cm.activeNetwork)?.linkAddresses?.any {
            val a = it.address; a is Inet6Address && !a.isLinkLocalAddress && !a.isSiteLocalAddress && !a.isLoopbackAddress && (a.address[0].toInt() and 0xFE) != 0xFC
        } == true
    }.getOrDefault(false)

    // ---- Bildirim ----
    private fun updateNotifLoop() {
        notifJob?.cancel(); notifJob = null
        if (Prefs.value.liveNotif && screenOn && Engine.isRunning)
            notifJob = scope.launch { Engine.speed.sample(3000).collect { postNotification() } }
        else postNotification()
    }

    private fun postNotification(text: String? = null) {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CH) == null)
            nm.createNotificationChannel(NotificationChannel(CH, "Motor durumu", NotificationManager.IMPORTANCE_LOW).apply { setShowBadge(false) })
        val s = Prefs.value
        val body = text ?: buildString {
            if (s.liveNotif && screenOn && Engine.isRunning) { val sp = Engine.speed.value; append("↓ ${Fmt.speed(sp.down)}  ↑ ${Fmt.speed(sp.up)}  •  ") }
            append(Strategies.displayName(s))
            if (s.dns.startsWith("doh")) append(" • DoH")
            if (s.splitMode != SplitMode.ALL) append(" • ${s.apps.size} uygulama")
        }
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n: Notification = NotificationCompat.Builder(this, CH)
            .setSmallIcon(R.drawable.ic_shield).setContentTitle(if (Engine.isRunning) "YeniKapı açık" else "YeniKapı")
            .setContentText(body).setOngoing(true).setOnlyAlertOnce(true).setSilent(true)
            .setPriority(NotificationCompat.PRIORITY_LOW).setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(open).build()
        val type = if (android.os.Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        runCatching { ServiceCompat.startForeground(this, 7, n, type) }
            .onFailure { Log.e(TAG, "foreground", it) }
    }

    private fun notifyInfo(title: String, text: String) {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_INFO, "Uyarılar", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(this, 2, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        runCatching {
            nm.notify(8, NotificationCompat.Builder(this, CH_INFO).setSmallIcon(R.drawable.ic_shield)
                .setContentTitle(title).setContentText(text).setAutoCancel(true).setContentIntent(open).build())
        }
    }

    companion object {
        /** Aktarım katmanı (relay) çalışıyor mu — hız testi duraklatması buna bağlı. */
        @Volatile var relayActive = false
        private const val TAG = "YeniKapi"
        const val MTU = 8500
        const val VADDR = "198.18.0.1"   // test ağı aralığı: LAN ile çakışmaz
        const val VDNS = "198.18.0.53"
        private const val CH = "engine"
        private const val CH_INFO = "info"
        const val ACTION_START = "start"
        const val ACTION_STOP = "stop"   // kullanıcı kapattı
        const val ACTION_PAUSE = "pause" // geçici (strateji taraması)

        /** VPN izni yoksa false döner. */
        fun start(ctx: Context): Boolean {
            if (prepare(ctx) != null) return false
            return runCatching { ContextCompat.startForegroundService(ctx, Intent(ctx, VpnEngineService::class.java).setAction(ACTION_START)) }
                .onFailure { Log.w(TAG, "start: $it") }.isSuccess
        }
        fun stop(ctx: Context) { Prefs.update { it.copy(wantRunning = false) }; send(ctx, ACTION_STOP) }
        fun pause(ctx: Context) = send(ctx, ACTION_PAUSE)
        private fun send(ctx: Context, a: String) { if (Engine.isActive) runCatching { ctx.startService(Intent(ctx, VpnEngineService::class.java).setAction(a)) } }

        /** Kullanıcı aç/kapa. VPN izni gerekiyorsa false döner. */
        fun toggle(ctx: Context): Boolean {
            if (Engine.isActive) { stop(ctx); return true }
            return start(ctx)
        }
    }
}
