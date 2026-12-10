package com.virtus.yenikapi.data

import android.app.AppOpsManager
import android.app.usage.NetworkStats
import android.app.usage.NetworkStatsManager
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.graphics.Bitmap
import android.graphics.drawable.Drawable
import android.net.ConnectivityManager
import android.os.Process
import android.provider.Settings
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.core.graphics.drawable.toBitmap
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.TemporalAdjusters
import java.util.concurrent.ConcurrentHashMap

data class AppUsage(val uid: Int, val rxWifi: Long = 0, val txWifi: Long = 0, val rxMob: Long = 0, val txMob: Long = 0) {
    val rx get() = rxWifi + rxMob
    val tx get() = txWifi + txMob
    val total get() = rx + tx
    operator fun plus(o: AppUsage) = AppUsage(uid, rxWifi + o.rxWifi, txWifi + o.txWifi, rxMob + o.rxMob, txMob + o.txMob)
}

data class Bin(val start: Long, val label: String, val rx: Long, val tx: Long)

enum class Period(val title: String) { LIVE("Anlık"), HOUR("Saatlik"), DAY("Günlük"), WEEK("Haftalık"), MONTH("Aylık") }

/** Android NetworkStatsManager üzerinden uygulama bazlı veri kullanımı (Wi‑Fi + mobil). */
class UsageRepo(private val ctx: Context) {
    private val nsm = ctx.getSystemService(NetworkStatsManager::class.java)
    private val zone = ZoneId.systemDefault()

    fun hasPermission(): Boolean {
        val ops = ctx.getSystemService(AppOpsManager::class.java)
        return ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), ctx.packageName) == AppOpsManager.MODE_ALLOWED
    }

    fun permissionIntent() = Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

    /** Liste aralığı: saat=son 60 dk, gün=bugün, hafta=bu hafta, ay=bu ay */
    fun range(p: Period): Pair<Long, Long> {
        val now = System.currentTimeMillis()
        val today = LocalDate.now(zone)
        fun ms(d: LocalDate) = d.atStartOfDay(zone).toInstant().toEpochMilli()
        val start: Long = when (p) {
            Period.LIVE, Period.HOUR -> now - 3_600_000
            Period.DAY -> ms(today)
            Period.WEEK -> ms(today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY)))
            Period.MONTH -> ms(today.withDayOfMonth(1))
        }
        return start to now
    }

    fun summary(start: Long, end: Long): Map<Int, AppUsage> {
        val map = HashMap<Int, AppUsage>()
        if (!hasPermission()) return map
        for (type in intArrayOf(ConnectivityManager.TYPE_WIFI, ConnectivityManager.TYPE_MOBILE)) {
            val st = runCatching { nsm.querySummary(type, null, start, end) }.getOrNull() ?: continue
            val b = NetworkStats.Bucket()
            while (st.hasNextBucket()) {
                st.getNextBucket(b)
                val add = if (type == ConnectivityManager.TYPE_WIFI) AppUsage(b.uid, b.rxBytes, b.txBytes) else AppUsage(b.uid, 0, 0, b.rxBytes, b.txBytes)
                map[b.uid] = (map[b.uid] ?: AppUsage(b.uid)) + add
            }
            st.close()
        }
        return map
    }

    /** Grafik kutuları; uid=null ise tüm cihaz. Sistem kovaları (genelde 1-2 sa) kutulara orantılı dağıtılır. */
    fun timeline(p: Period, uid: Int?): List<Bin> {
        val bins = binsFor(p)
        if (bins.isEmpty() || !hasPermission()) return bins.map { Bin(it.first, it.second, 0, 0) }
        val rx = LongArray(bins.size); val tx = LongArray(bins.size)
        val start = bins.first().first; val end = System.currentTimeMillis()
        val edges = bins.map { it.first } + end
        for (type in intArrayOf(ConnectivityManager.TYPE_WIFI, ConnectivityManager.TYPE_MOBILE)) {
            val st = runCatching {
                if (uid != null) nsm.queryDetailsForUid(type, null, start, end, uid) else nsm.queryDetails(type, null, start, end)
            }.getOrNull() ?: continue
            val b = NetworkStats.Bucket()
            while (st.hasNextBucket()) {
                st.getNextBucket(b)
                val bs = b.startTimeStamp; val be = maxOf(b.endTimeStamp, bs + 1); val dur = (be - bs).toDouble()
                for (i in bins.indices) {
                    val ov = minOf(be, edges[i + 1]) - maxOf(bs, edges[i])
                    if (ov > 0) { rx[i] += (b.rxBytes * ov / dur).toLong(); tx[i] += (b.txBytes * ov / dur).toLong() }
                }
            }
            st.close()
        }
        return bins.mapIndexed { i, (s, l) -> Bin(s, l, rx[i], tx[i]) }
    }

    private fun binsFor(p: Period): List<Pair<Long, String>> {
        val now = java.time.ZonedDateTime.now(zone)
        fun ms(z: java.time.ZonedDateTime) = z.toInstant().toEpochMilli()
        return when (p) {
            Period.LIVE, Period.HOUR -> { val h0 = now.withMinute(0).withSecond(0).withNano(0)
                (23 downTo 0).map { val z = h0.minusHours(it.toLong()); ms(z) to "%02d".format(z.hour) } }
            Period.DAY -> (13 downTo 0).map { val d = now.toLocalDate().minusDays(it.toLong()); ms(d.atStartOfDay(zone)) to "${d.dayOfMonth}" }
            Period.WEEK -> { val w = now.toLocalDate().with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY))
                (7 downTo 0).map { val d = w.minusWeeks(it.toLong()); ms(d.atStartOfDay(zone)) to "${d.dayOfMonth}/${d.monthValue}" } }
            Period.MONTH -> { val m = now.toLocalDate().withDayOfMonth(1)
                (5 downTo 0).map { val d = m.minusMonths(it.toLong()); ms(d.atStartOfDay(zone)) to TR_MONTHS[d.monthValue - 1] } }
        }
    }

    companion object { val TR_MONTHS = listOf("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara") }
}

data class AppMeta(val uid: Int, val label: String, val pkg: String?, val system: Boolean)

/** UID -> uygulama adı / simgesi önbelleği. */
object Apps {
    private val meta = ConcurrentHashMap<Int, AppMeta>()
    private val icons = android.util.LruCache<String, ImageBitmap>(80) // ~3 MB üst sınır
    fun trim() { icons.evictAll() }

    fun meta(ctx: Context, uid: Int): AppMeta = meta.getOrPut(uid) {
        when (uid) {
            -1, -2 -> AppMeta(uid, "Bilinmeyen", null, true)
            -4 -> AppMeta(uid, "Kaldırılan uygulamalar", null, true)
            -5 -> AppMeta(uid, "Erişim noktası (tethering)", null, true)
            0 -> AppMeta(uid, "Kök (root)", null, true)
            1000 -> AppMeta(uid, "Android Sistemi", "android", true)
            1051 -> AppMeta(uid, "DNS (netd)", null, true)
            else -> {
                val pm = ctx.packageManager
                val pkgs = pm.getPackagesForUid(uid)
                val pkg = pkgs?.firstOrNull()
                val ai = pkg?.let { runCatching { pm.getApplicationInfo(it, 0) }.getOrNull() }
                val label = ai?.loadLabel(pm)?.toString() ?: pkg ?: "UID $uid"
                AppMeta(uid, if ((pkgs?.size ?: 0) > 1) "$label (+${pkgs!!.size - 1})" else label, pkg,
                    ai == null || (ai.flags and ApplicationInfo.FLAG_SYSTEM) != 0)
            }
        }
    }

    fun icon(ctx: Context, pkg: String?): ImageBitmap? {
        pkg ?: return null
        icons.get(pkg)?.let { return it }
        val d: Drawable = runCatching { ctx.packageManager.getApplicationIcon(pkg) }.getOrNull() ?: return null
        return d.toBitmap(96, 96, Bitmap.Config.ARGB_8888).asImageBitmap().also { icons.put(pkg, it) }
    }

    data class Installed(val pkg: String, val label: String, val system: Boolean)
    fun installed(ctx: Context): List<Installed> {
        val pm = ctx.packageManager
        return pm.getInstalledApplications(0).filter { it.packageName != ctx.packageName }
            .map { Installed(it.packageName, it.loadLabel(pm).toString(), (it.flags and ApplicationInfo.FLAG_SYSTEM) != 0) }
            .sortedBy { it.label.lowercase() }
    }
}
