package com.virtus.yenikapi.core

import android.app.Service
import android.content.Intent
import android.os.Bundle
import android.os.IBinder
import android.os.ResultReceiver
import kotlin.concurrent.thread

/**
 * Ayrı süreçte (":probe") çalışır: kendi byedpi örneğiyle aday stratejileri test portunda ölçer.
 * Canlı tünele ve ana süreçteki byedpi'ye hiç dokunmaz; uygulamanın kendi trafiği VPN dışındadır.
 */
class ProbeService : Service() {
    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        @Suppress("DEPRECATION") val rr = i?.getParcelableExtra<ResultReceiver>(EXTRA_RR)
        val cands = i?.getStringArrayListExtra(EXTRA_CANDS).orEmpty()
        if (rr == null || cands.isEmpty()) { stopSelf(); return START_NOT_STICKY }
        thread(name = "yk-probe") {
            val res = runCatching { Tester.rank(Prefs.value, cands) }.getOrElse { cands.map { it to null } }
            rr.send(0, Bundle().apply {
                putStringArrayList(EXTRA_CANDS, ArrayList(res.map { it.first }))
                putLongArray(EXTRA_MS, res.map { it.second ?: -1L }.toLongArray())
            })
            stopSelf()
            android.os.Process.killProcess(android.os.Process.myPid())   // belleği hemen geri ver
        }
        return START_NOT_STICKY
    }

    companion object {
        const val EXTRA_RR = "rr"; const val EXTRA_CANDS = "c"; const val EXTRA_MS = "ms"
    }
}
