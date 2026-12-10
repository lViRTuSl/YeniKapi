package com.virtus.yenikapi.widget

import android.appwidget.AppWidgetManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.service.quicksettings.TileService
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.*
import androidx.glance.action.ActionParameters
import androidx.glance.action.clickable
import androidx.glance.appwidget.*
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.action.actionStartActivity
import androidx.glance.layout.*
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import androidx.work.*
import com.virtus.yenikapi.MainActivity
import com.virtus.yenikapi.R
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.data.Apps
import com.virtus.yenikapi.data.Period
import com.virtus.yenikapi.data.UsageRepo
import kotlinx.coroutines.*
import java.util.concurrent.TimeUnit

private val BG = Color(0xFF111827)
private val ON = Color(0xFF2DD4BF)
private val OFF = Color(0xFF6B7280)
private val TXT = Color(0xFFF9FAFB)
private val SUB = Color(0xFF9CA3AF)

object Widgets {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private var job: Job? = null

    /** Durum değişince widget ve kutucuğu günceller (art arda çağrılar birleştirilir). */
    fun refresh(ctx: Context) {
        val app = ctx.applicationContext
        job?.cancel()
        job = scope.launch {
            delay(300)
            runCatching { TileService.requestListeningState(app, ComponentName(app, QuickTile::class.java)) }
            if (hasAny(app)) runCatching { ToggleWidget().updateAll(app); StatusWidget().updateAll(app) }
        }
    }

    private fun hasAny(ctx: Context): Boolean {
        val m = AppWidgetManager.getInstance(ctx)
        return listOf(ToggleWidgetReceiver::class.java, StatusWidgetReceiver::class.java)
            .any { m.getAppWidgetIds(ComponentName(ctx, it)).isNotEmpty() }
    }

    /** 15 dk'da bir bekçi: kullanıcı açık bıraktıysa ve sistem kapattıysa motoru geri getirir, widget'ı tazeler. */
    fun schedule(ctx: Context) {
        WorkManager.getInstance(ctx).enqueueUniquePeriodicWork(
            "watchdog", ExistingPeriodicWorkPolicy.UPDATE,
            PeriodicWorkRequestBuilder<WatchdogWorker>(15, TimeUnit.MINUTES).build()
        )
    }
}

class WatchdogWorker(ctx: Context, p: WorkerParameters) : CoroutineWorker(ctx, p) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        Prefs.init(c)
        if (Prefs.value.wantRunning && !Engine.isActive && !Engine.scanning) VpnEngineService.start(c)
        runCatching { StatusWidget().updateAll(c) }
        return Result.success()
    }
}

class ToggleAction : ActionCallback {
    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        Prefs.init(context)
        if (Engine.scanning) return
        if (!VpnEngineService.toggle(context)) {
            context.startActivity(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("connect", true))
        }
    }
}

/** Küçük widget: tek dokunuşla aç/kapat. */
class ToggleWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val on = Engine.isRunning
        provideContent {
            Column(
                GlanceModifier.fillMaxSize().cornerRadius(24.dp).background(BG).clickable(actionRunCallback<ToggleAction>()).padding(8.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Box(GlanceModifier.size(44.dp).cornerRadius(22.dp).background(if (on) ON else OFF), contentAlignment = Alignment.Center) {
                    Image(ImageProvider(R.drawable.ic_power), "Aç/Kapat", GlanceModifier.size(24.dp))
                }
                Spacer(GlanceModifier.height(6.dp))
                Text(if (on) "Açık" else "Kapalı", maxLines = 1, style = TextStyle(color = ColorProvider(TXT), fontSize = 12.sp, fontWeight = FontWeight.Medium))
            }
        }
    }
}

/** Geniş widget: durum, bugünkü kullanım, en çok kullanan uygulamalar. */
class StatusWidget : GlanceAppWidget() {
    override val sizeMode = SizeMode.Exact
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        Prefs.init(context)
        val on = Engine.isRunning
        val repo = UsageRepo(context)
        val (s, e) = repo.range(Period.DAY)
        val counter = Prefs.value.usageStats
        val sum = if (counter) runCatching { repo.summary(s, e) }.getOrDefault(emptyMap()) else emptyMap()
        val rx = sum.values.sumOf { it.rx }; val tx = sum.values.sumOf { it.tx }
        val top = sum.values.filter { it.uid >= 0 }.sortedByDescending { it.total }.take(3)
            .map { Apps.meta(context, it.uid).label to Fmt.bytes(it.total) }
        val strategy = Strategies.displayName(Prefs.value)
        val perm = counter && repo.hasPermission()
        provideContent {
            Column(GlanceModifier.fillMaxSize().cornerRadius(24.dp).background(BG).padding(14.dp)
                .clickable(actionStartActivity<MainActivity>())) {
                Row(GlanceModifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Image(ImageProvider(R.drawable.ic_shield), null, GlanceModifier.size(18.dp))
                    Spacer(GlanceModifier.width(6.dp))
                    Text("YeniKapı", maxLines = 1, style = TextStyle(color = ColorProvider(TXT), fontSize = 15.sp, fontWeight = FontWeight.Bold))
                    Spacer(GlanceModifier.defaultWeight())
                    Box(GlanceModifier.cornerRadius(12.dp).background(if (on) ON else OFF).padding(horizontal = 10.dp, vertical = 4.dp)
                        .clickable(actionRunCallback<ToggleAction>())) {
                        Text(if (on) "● AÇIK" else "○ KAPALI", maxLines = 1, style = TextStyle(color = ColorProvider(Color(0xFF0B1220)), fontSize = 11.sp, fontWeight = FontWeight.Bold))
                    }
                }
                Spacer(GlanceModifier.height(4.dp))
                Text(strategy, maxLines = 1, style = TextStyle(color = ColorProvider(SUB), fontSize = 11.sp))
                Spacer(GlanceModifier.height(8.dp))
                if (perm) {
                    Row(GlanceModifier.fillMaxWidth()) {
                        Text("Bugün  ↓ ${Fmt.bytes(rx)}   ↑ ${Fmt.bytes(tx)}", maxLines = 1, style = TextStyle(color = ColorProvider(TXT), fontSize = 13.sp, fontWeight = FontWeight.Medium))
                    }
                    Spacer(GlanceModifier.height(6.dp))
                    top.forEach { (n, v) ->
                        Row(GlanceModifier.fillMaxWidth()) {
                            Text(n, maxLines = 1, modifier = GlanceModifier.defaultWeight(), style = TextStyle(color = ColorProvider(SUB), fontSize = 12.sp))
                            Text(v, maxLines = 1, style = TextStyle(color = ColorProvider(TXT), fontSize = 12.sp))
                        }
                    }
                } else if (counter) Text("Kullanım istatistikleri için uygulamadan izin ver", maxLines = 1, style = TextStyle(color = ColorProvider(SUB), fontSize = 12.sp))
            }
        }
    }
}

class ToggleWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = ToggleWidget() }
class StatusWidgetReceiver : GlanceAppWidgetReceiver() { override val glanceAppWidget: GlanceAppWidget = StatusWidget() }
