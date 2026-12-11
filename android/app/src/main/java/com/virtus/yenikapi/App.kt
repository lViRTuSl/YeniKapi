package com.virtus.yenikapi

import android.app.Application
import android.content.ComponentCallbacks2
import com.virtus.yenikapi.core.Engine
import com.virtus.yenikapi.core.Prefs
import com.virtus.yenikapi.data.Apps
import com.virtus.yenikapi.widget.Widgets

class App : Application() {
    override fun onCreate() {
        super.onCreate()
        Prefs.init(this)
        if (getProcessName().endsWith(":probe")) return   // ölçüm süreci: yalnızca ayarlar
        Engine.touch()
        Widgets.schedule(this)
        com.virtus.yenikapi.update.Updater.schedule(this)
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level >= ComponentCallbacks2.TRIM_MEMORY_UI_HIDDEN) Apps.trim()
    }
}
