package com.virtus.yenikapi.widget

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import com.virtus.yenikapi.MainActivity
import com.virtus.yenikapi.core.Engine
import com.virtus.yenikapi.core.EngineStatus
import com.virtus.yenikapi.core.Prefs
import com.virtus.yenikapi.core.Strategies
import com.virtus.yenikapi.core.VpnEngineService

/** Hızlı ayarlar kutucuğu. */
class QuickTile : TileService() {
    override fun onStartListening() = update()

    override fun onClick() {
        Prefs.init(this)
        if (Engine.scanning) return
        if (!VpnEngineService.toggle(this)) {
            val i = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra("connect", true)
            if (Build.VERSION.SDK_INT >= 34) startActivityAndCollapse(PendingIntent.getActivity(this, 0, i, PendingIntent.FLAG_IMMUTABLE))
            else legacyCollapse(i)
        }
    }

    @android.annotation.SuppressLint("StartActivityAndCollapseDeprecated")
    @Suppress("DEPRECATION")
    private fun legacyCollapse(i: Intent) = startActivityAndCollapse(i) // yalnızca API < 34

    private fun update() {
        val t = qsTile ?: return
        val st = Engine.status.value
        t.state = if (st is EngineStatus.Running || st is EngineStatus.Starting) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
        t.subtitle = when (st) {
            is EngineStatus.Running -> Strategies.displayName(Prefs.value)
            EngineStatus.Starting -> "Bağlanıyor"
            is EngineStatus.Error -> "Hata"
            else -> "Kapalı"
        }
        t.updateTile()
    }
}

/** Açılışta / güncellemeden sonra: kullanıcı açık bıraktıysa motoru sürdür. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED && intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        Prefs.init(ctx)
        val s = Prefs.value
        val replaced = intent.action == Intent.ACTION_MY_PACKAGE_REPLACED
        if (s.wantRunning && (s.autostart || replaced)) VpnEngineService.start(ctx)  // güncellemeden sonra kaldığı yerden devam
        Widgets.schedule(ctx)
    }
}
