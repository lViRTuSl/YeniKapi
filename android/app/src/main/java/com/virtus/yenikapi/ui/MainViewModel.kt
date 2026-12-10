package com.virtus.yenikapi.ui

import android.app.Application
import android.os.PowerManager
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.data.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class ScanState(val running: Boolean = false, val step: Int = 0, val total: Int = 0, val log: List<ProbeResult> = emptyList(), val result: String? = null, val finished: Boolean = false)

class MainViewModel(app: Application) : AndroidViewModel(app) {
    val repo = UsageRepo(app)
    val dao = AppDb.get(app).dao()
    val period = MutableStateFlow(Period.DAY)
    val usage = MutableStateFlow<List<AppUsage>>(emptyList())
    val today = MutableStateFlow(AppUsage(-1))
    val hasPerm = MutableStateFlow(repo.hasPermission())
    val batteryOk = MutableStateFlow(true)
    val scan = MutableStateFlow(ScanState())

    fun checkPerms() {
        val ctx = getApplication<Application>()
        hasPerm.value = repo.hasPermission()
        batteryOk.value = ctx.getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(ctx.packageName)
    }

    suspend fun refreshToday() = withContext(Dispatchers.IO) {
        if (!Prefs.value.usageStats || !repo.hasPermission()) return@withContext
        val (ds, de) = repo.range(Period.DAY)
        today.value = repo.summary(ds, de).values.fold(AppUsage(-1)) { a, b -> a + b }
    }

    suspend fun refreshList() = withContext(Dispatchers.IO) {
        val p = period.value
        if (p == Period.LIVE || !Prefs.value.usageStats || !repo.hasPermission()) return@withContext
        val (s, e) = repo.range(p)
        usage.value = repo.summary(s, e).values.filter { it.total > 0 }.sortedByDescending { it.total }
    }

    fun setPeriod(p: Period) { period.value = p; viewModelScope.launch { refreshList() } }

    suspend fun timeline(p: Period, uid: Int?) = withContext(Dispatchers.IO) { repo.timeline(p, uid) }
    suspend fun appTotal(p: Period, uid: Int): AppUsage = withContext(Dispatchers.IO) {
        val (s, e) = repo.range(p); repo.summary(s, e)[uid] ?: AppUsage(uid)
    }

    fun clearHistory() = viewModelScope.launch(Dispatchers.IO) { dao.clearEndpoints(); dao.clearHours() }

    /** SplitCord tarzı tarama. Motor açıksa geçici durdurulur, bitince yalnızca önceden açıksa geri açılır. */
    fun autoScan(all: Boolean) {
        if (scan.value.running) return
        viewModelScope.launch(Dispatchers.IO) {
            val ctx = getApplication<Application>()
            Engine.scanning = true
            scan.value = ScanState(running = true)
            val wasOn = Engine.isActive
            try {
                if (wasOn) {
                    VpnEngineService.pause(ctx)
                    repeat(60) { if (Engine.isActive || ByeDpi.isRunning) delay(100) }
                }
                val s = Prefs.value
                var found: String? = null
                if (all) {
                    val list = (Strategies.presets.map { it.args } + Strategies.scanCandidates).distinct().filter { it !in s.banned }
                    list.forEachIndexed { i, a ->
                        val r = Tester.probeArgs(s, a, listOf("discord.com"))
                        scan.value = scan.value.copy(step = i + 1, total = list.size, log = scan.value.log + r)
                    }
                    found = scan.value.log.filter { it.ok }.minByOrNull { it.ms }?.args
                } else {
                    found = Tester.autoScan(s) { i, n, r -> scan.value = scan.value.copy(step = i, total = n, log = scan.value.log + r) }
                }
                if (found != null) Prefs.update { it.copy(presetId = Strategies.AUTO, autoArgs = found, useCustom = false) }
                scan.value = scan.value.copy(running = false, result = found, finished = true)
            } catch (e: Throwable) {
                scan.value = scan.value.copy(running = false, finished = true)
            } finally {
                Engine.scanning = false
                if (wasOn) VpnEngineService.start(ctx)
            }
        }
    }

    fun banCurrent() {
        val cur = Strategies.desyncArgs(Prefs.value)
        Prefs.update { it.copy(banned = it.banned + cur, autoArgs = if (it.autoArgs == cur) "" else it.autoArgs) }
        autoScan(false)
    }
}
