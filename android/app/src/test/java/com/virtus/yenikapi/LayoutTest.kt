package com.virtus.yenikapi

import android.app.Application
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.assertCountEquals
import org.junit.Assert.assertEquals
import androidx.test.core.app.ApplicationProvider
import com.github.takahirom.roborazzi.captureRoboImage
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.ui.YkTheme
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.ParameterizedRobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

class TestApp : Application()

/**
 * Tüm sekmeler en dar telefon genişliğinde (320dp) ve farklı yazı ölçeklerinde çizilir.
 * Çizim hatası/çökme testi düşürür; görüntüler build/screens altına kaydedilir.
 */
@RunWith(ParameterizedRobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(application = TestApp::class, sdk = [34], qualifiers = "w320dp-h640dp-xhdpi")
class LayoutTest(private val scale: Float) {
    companion object {
        @JvmStatic
        @ParameterizedRobolectricTestRunner.Parameters(name = "yazı {0}")
        fun params() = listOf(arrayOf<Any>(1.0f), arrayOf<Any>(1.3f), arrayOf<Any>(2.0f))
    }

    @get:Rule val rule = createComposeRule()

    @Test
    fun allTabs() {
        RuntimeEnvironment.setFontScale(scale)
        Prefs.init(ApplicationProvider.getApplicationContext())
        rule.setContent { YkTheme(1) { Root {} } }
        rule.waitForIdle()
        for (tab in listOf("Kalkan", "Kullanım", "Bağlantı", "Duvar", "Ayarlar")) {
            rule.onAllNodesWithText(tab)[0].performClick()
            rule.waitForIdle()
            rule.onRoot().captureRoboImage("build/screens/${tab}_$scale.png")
        }
        // Hız testi kartı: ölçüm sırasında ve sonuç
        rule.onAllNodesWithText("Kalkan")[0].performClick()
        SpeedTest.setForTest(SpeedState.Running("İndirme", 734.6, 0.4f))
        rule.waitForIdle()
        rule.onRoot().captureRoboImage("build/screens/Hiz_calisiyor_$scale.png")
        SpeedTest.setForTest(SpeedState.Done(SpeedResult(SpeedProvider.SPEEDTEST, 943.27, 512.8, 7, 2,
            "Türk Telekom — İstanbul", "Superonline İletişim Hizmetleri", "88.230.123.45", 1_200_000_000, 640_000_000, true)))
        rule.waitForIdle()
        rule.onRoot().captureRoboImage("build/screens/Hiz_sonuc_$scale.png")
        SpeedTest.setForTest(SpeedState.Idle)
    }

    @Test
    fun whatsNewDialog() {
        RuntimeEnvironment.setFontScale(scale)
        val ctx = ApplicationProvider.getApplicationContext<Application>()
        Prefs.init(ctx)
        ctx.getSharedPreferences("yenikapi", android.content.Context.MODE_PRIVATE).edit().putString("seenVersion", "0.0.1").commit()
        rule.setContent { YkTheme(1) { Root {} } }
        rule.waitForIdle()
        rule.onAllNodesWithText("Tamam")[0].assertExists()
        rule.onRoot(useUnmergedTree = true).captureRoboImage("build/screens/Yenilikler_$scale.png")
        rule.onAllNodesWithText("Tamam")[0].performClick()
        rule.waitForIdle()
        rule.onAllNodesWithText("Tamam").assertCountEquals(0)
        assertEquals(BuildConfig.VERSION_NAME, ctx.getSharedPreferences("yenikapi", 0).getString("seenVersion", ""))
    }
}
