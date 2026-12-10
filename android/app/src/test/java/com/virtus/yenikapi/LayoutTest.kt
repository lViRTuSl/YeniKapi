package com.virtus.yenikapi

import android.app.Application
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.performClick
import androidx.test.core.app.ApplicationProvider
import com.github.takahirom.roborazzi.captureRoboImage
import com.virtus.yenikapi.core.Prefs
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
    }
}
