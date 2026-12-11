package com.virtus.yenikapi.core

import android.net.TrafficStats
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map

sealed interface EngineStatus {
    data object Idle : EngineStatus
    data object Starting : EngineStatus
    data class Running(val since: Long, val presetName: String) : EngineStatus
    data class Error(val msg: String) : EngineStatus
}

data class Speed(val down: Long = 0, val up: Long = 0) // bayt/sn

data class LiveFlow(
    val key: Long, val uid: Int, val proto: Int, val remoteIp: String, val remotePort: Int,
    val host: String?, val rx: Long, val tx: Long, val first: Long, val last: Long, val speed: Long, val blocked: Boolean = false,
)

/** Uygulama genelinde paylaşılan durum. Ölçümler yalnızca birisi dinlerken çalışır (pil dostu). */
object Engine {
    val status = MutableStateFlow<EngineStatus>(EngineStatus.Idle)
    val speed = MutableStateFlow(Speed())
    val speedHistory = MutableStateFlow(List(60) { Speed() })
    val appSpeeds = MutableStateFlow<Map<Int, Speed>>(emptyMap())
    val appSession = MutableStateFlow<Map<Int, Speed>>(emptyMap())
    val flows = MutableStateFlow<List<LiveFlow>>(emptyList())
    @Volatile var scanning = false
    /** Otomatik strateji kontrolünün son sonucu (Ayarlar'da gösterilir). */
    val tuneInfo = MutableStateFlow("")
    /** Şu anki ağ: 1 Wi‑Fi/kablolu, 2 mobil, 0 bilinmiyor */
    val network = MutableStateFlow(0)

    val isRunning get() = status.value is EngineStatus.Running
    val isActive get() = status.value is EngineStatus.Running || status.value is EngineStatus.Starting

    /** Canlı izleme ekranlarından biri açık mı? */
    val liveWanted get() = appSpeeds.subscriptionCount.value > 0 || flows.subscriptionCount.value > 0 || appSession.subscriptionCount.value > 0

    /** Canlı izleme ekranı açılınca anında true olur (izleme döngüsünü uyandırır). */
    val liveSignal get() = kotlinx.coroutines.flow.combine(appSpeeds.subscriptionCount, flows.subscriptionCount, appSession.subscriptionCount) { a, b, c -> a + b + c > 0 }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    init {
        // Hız ölçer yalnızca hız akışını dinleyen varsa (açık ekran / canlı bildirim) çalışır.
        scope.launch {
            speed.subscriptionCount.map { it > 0 }.distinctUntilChanged().collectLatest { active ->
                if (!active) return@collectLatest
                var lastRx = -1L; var lastTx = -1L; var lastTun = false
                while (isActive) {
                    val st = if (isRunning) runCatching { TProxyService.TProxyGetStats() }.getOrNull() else null
                    val tun = st != null && st.size >= 4
                    val rx = if (tun) st!![3] else TrafficStats.getTotalRxBytes()
                    val tx = if (tun) st!![1] else TrafficStats.getTotalTxBytes()
                    if (lastRx >= 0 && tun == lastTun && rx >= lastRx && tx >= lastTx) {
                        val s = Speed(rx - lastRx, tx - lastTx)
                        speed.value = s
                        speedHistory.value = speedHistory.value.drop(1) + s
                    }
                    lastRx = rx; lastTx = tx; lastTun = tun
                    delay(1000)
                }
            }
        }
    }

    fun touch() {} // nesnenin init bloğunu tetiklemek için
}
