package com.virtus.yenikapi.update

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.work.*
import com.virtus.yenikapi.BuildConfig
import com.virtus.yenikapi.MainActivity
import com.virtus.yenikapi.R
import com.virtus.yenikapi.core.Prefs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

data class Release(val version: String, val code: Int, val apk: String, val sha256: String, val size: Long, val notes: String)

sealed interface UpdateState {
    data object Idle : UpdateState
    data object Checking : UpdateState
    data object UpToDate : UpdateState
    data class Available(val r: Release) : UpdateState
    data class Downloading(val r: Release, val progress: Float) : UpdateState
    data class Installing(val r: Release) : UpdateState
    data class Failed(val msg: String) : UpdateState
}

/**
 * GitHub Releases üzerinden kendi kendini güncelleme.
 * latest.json -> sürüm kontrolü -> APK indirme -> SHA-256 + imza sertifikası doğrulama -> PackageInstaller.
 * Android 12+ ve uygulama önceki kurulumu kendisi yaptıysa onay istemeden kurulur; aksi halde sistem onayı istenir.
 */
object Updater {
    const val REPO = "lViRTuSl/YeniKapi"
    const val LATEST = "https://github.com/$REPO/releases/latest/download/latest.json"
    const val PAGE = "https://github.com/$REPO/releases/latest"
    private const val TAG = "Updater"
    private const val CH = "update"

    val state = MutableStateFlow<UpdateState>(UpdateState.Idle)

    suspend fun check(ctx: Context): Release? = withContext(Dispatchers.IO) {
        state.value = UpdateState.Checking
        try {
            val j = JSONObject(httpText(LATEST))
            val a = j.getJSONObject("android")
            val r = Release(j.getString("version"), a.getInt("versionCode"), a.getString("apk"), a.getString("sha256").lowercase(), a.optLong("size"), j.optString("notes"))
            Prefs.update { it.copy(lastUpdateCheck = System.currentTimeMillis()) }
            if (r.code > BuildConfig.VERSION_CODE) { state.value = UpdateState.Available(r); r }
            else { state.value = UpdateState.UpToDate; null }
        } catch (e: Exception) {
            Log.w(TAG, "check: $e")
            state.value = UpdateState.Failed("Güncelleme denetlenemedi: ${e.message ?: e.javaClass.simpleName}")
            null
        }
    }

    /** İndir, doğrula ve kur. Hata olursa durum Failed olur; asla yarım dosya kurulmaz. */
    suspend fun downloadAndInstall(ctx: Context, r: Release) = withContext(Dispatchers.IO) {
        val dir = File(ctx.cacheDir, "update").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
        val part = File(dir, "yenikapi.apk.part"); val apk = File(dir, "yenikapi-${r.version}.apk")
        try {
            state.value = UpdateState.Downloading(r, 0f)
            val md = MessageDigest.getInstance("SHA-256")
            val c = open(r.apk)
            val total = c.contentLengthLong.takeIf { it > 0 } ?: r.size
            c.inputStream.use { input ->
                part.outputStream().use { out ->
                    val buf = ByteArray(64 * 1024); var done = 0L; var last = 0L
                    while (true) {
                        val n = input.read(buf); if (n < 0) break
                        out.write(buf, 0, n); md.update(buf, 0, n); done += n
                        if (total > 0 && done - last > 256 * 1024) { last = done; state.value = UpdateState.Downloading(r, (done.toFloat() / total).coerceIn(0f, 1f)) }
                    }
                }
            }
            val hash = md.digest().joinToString("") { "%02x".format(it) }
            if (hash != r.sha256) error("Dosya doğrulanamadı (SHA-256 uyuşmuyor).")
            if (!part.renameTo(apk)) error("Dosya kaydedilemedi.")
            if (!sameSigner(ctx, apk)) error("İmza uyuşmuyor. Bu sürüm farklı anahtarla imzalanmış; uygulamayı kaldırıp GitHub'dan elle kurun.")
            if (!ctx.packageManager.canRequestPackageInstalls()) {
                state.value = UpdateState.Failed("Kurulum için \"Bilinmeyen uygulamaları yükleme\" izni gerekli.")
                return@withContext
            }
            state.value = UpdateState.Installing(r)
            install(ctx, apk)
        } catch (e: Exception) {
            Log.w(TAG, "download: $e")
            part.delete(); apk.delete()
            state.value = UpdateState.Failed(e.message ?: "İndirme başarısız.")
        }
    }

    private fun install(ctx: Context, apk: File) {
        val pi = ctx.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(ctx.packageName)
            setSize(apk.length())
            if (Build.VERSION.SDK_INT >= 31) setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
        }
        val id = pi.createSession(params)
        pi.openSession(id).use { s ->
            apk.inputStream().use { input -> s.openWrite("base.apk", 0, apk.length()).use { out -> input.copyTo(out); s.fsync(out) } }
            val cb = PendingIntent.getBroadcast(ctx, id, Intent(ctx, InstallReceiver::class.java),
                PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
            s.commit(cb.intentSender)
        }
    }

    @Suppress("DEPRECATION")
    private fun sameSigner(ctx: Context, apk: File): Boolean {
        val pm = ctx.packageManager
        fun certs(info: android.content.pm.PackageInfo?): Set<String> {
            info ?: return emptySet()
            val sigs = if (Build.VERSION.SDK_INT >= 28 && info.signingInfo != null) info.signingInfo!!.apkContentsSigners else info.signatures
            return sigs?.map { MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).joinToString("") { b -> "%02x".format(b) } }?.toSet() ?: emptySet()
        }
        val flags = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
        val mine = certs(pm.getPackageInfo(ctx.packageName, flags))
        var other = certs(pm.getPackageArchiveInfo(apk.path, flags))
        if (other.isEmpty()) other = certs(pm.getPackageArchiveInfo(apk.path, PackageManager.GET_SIGNATURES))
        val archive = pm.getPackageArchiveInfo(apk.path, 0)
        return archive?.packageName == ctx.packageName && mine.isNotEmpty() && mine == other
    }

    fun unknownSourcesIntent(ctx: Context) =
        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${ctx.packageName}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

    private fun open(url: String): HttpURLConnection {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 15_000; c.readTimeout = 30_000; c.instanceFollowRedirects = true
        c.setRequestProperty("User-Agent", "YeniKapi/${BuildConfig.VERSION_NAME}")
        c.setRequestProperty("Accept", "application/octet-stream, application/json")
        if (c.responseCode != 200) { c.disconnect(); error("HTTP ${c.responseCode}") }
        return c
    }

    private fun httpText(url: String) = open(url).let { c -> try { c.inputStream.bufferedReader().readText() } finally { c.disconnect() } }

    fun notifyAvailable(ctx: Context, r: Release) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH, "Güncellemeler", NotificationManager.IMPORTANCE_DEFAULT))
        val pi = PendingIntent.getActivity(ctx, 3, Intent(ctx, MainActivity::class.java).putExtra("update", true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE)
        runCatching {
            nm.notify(9, NotificationCompat.Builder(ctx, CH).setSmallIcon(R.drawable.ic_shield)
                .setContentTitle("YeniKapı ${r.version} hazır").setContentText("Yüklemek için dokun.")
                .setAutoCancel(true).setContentIntent(pi).build())
        }
    }

    fun notifyIntent(ctx: Context, title: String, text: String, intent: Intent) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH, "Güncellemeler", NotificationManager.IMPORTANCE_DEFAULT))
        val pi = PendingIntent.getActivity(ctx, 4, intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        runCatching { nm.notify(9, NotificationCompat.Builder(ctx, CH).setSmallIcon(R.drawable.ic_shield).setContentTitle(title).setContentText(text).setAutoCancel(true).setContentIntent(pi).build()) }
    }

    fun schedule(ctx: Context) {
        WorkManager.getInstance(ctx).enqueueUniquePeriodicWork(
            "update", ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequestBuilder<UpdateWorker>(12, TimeUnit.HOURS)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setInitialDelay(30, TimeUnit.MINUTES).build()
        )
    }

    /** Uygulama ön plandayken çağrılır; en fazla 6 saatte bir denetler. */
    suspend fun maybeCheck(ctx: Context) {
        if (System.currentTimeMillis() - Prefs.value.lastUpdateCheck < 6 * 3_600_000L) return
        check(ctx)
    }

    @Volatile var foreground = false
}

class UpdateWorker(ctx: Context, p: WorkerParameters) : CoroutineWorker(ctx, p) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        Prefs.init(c)
        val r = Updater.check(c) ?: return Result.success()
        if (Prefs.value.autoUpdate && c.packageManager.canRequestPackageInstalls()) Updater.downloadAndInstall(c, r)
        else Updater.notifyAvailable(c, r)
        return Result.success()
    }
}

/** PackageInstaller sonucu. Kullanıcı onayı gerekiyorsa ön plandaysa doğrudan, değilse bildirimle istenir. */
class InstallReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        when (val st = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = (if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java) else intent.getParcelableExtra(Intent.EXTRA_INTENT)) ?: return
                if (Updater.foreground) runCatching { ctx.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
                    .onFailure { Updater.notifyIntent(ctx, "Güncelleme hazır", "Kurulumu onaylamak için dokun.", confirm) }
                else Updater.notifyIntent(ctx, "Güncelleme hazır", "Kurulumu onaylamak için dokun.", confirm)
            }
            PackageInstaller.STATUS_SUCCESS -> Updater.state.value = UpdateState.UpToDate
            else -> {
                val msg = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)
                Updater.state.value = if (st == PackageInstaller.STATUS_FAILURE_ABORTED) UpdateState.Idle else UpdateState.Failed("Kurulum başarısız: ${msg ?: st}")
            }
        }
    }
}
