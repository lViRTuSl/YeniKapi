package com.virtus.yenikapi

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.VpnService
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.*
import androidx.navigation.navArgument
import com.virtus.yenikapi.core.Engine
import com.virtus.yenikapi.core.EngineStatus
import com.virtus.yenikapi.core.Prefs
import com.virtus.yenikapi.core.VpnEngineService
import com.virtus.yenikapi.ui.*

class MainActivity : ComponentActivity() {
    private val vpnPerm = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (it.resultCode == RESULT_OK) VpnEngineService.start(this)
        else Engine.status.value = EngineStatus.Error("VPN izni verilmedi.")
    }
    private val notifPerm = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    private fun toggle() {
        if (Engine.scanning) return
        if (!VpnEngineService.toggle(this)) VpnService.prepare(this)?.let { vpnPerm.launch(it) }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            notifPerm.launch(Manifest.permission.POST_NOTIFICATIONS)
        if (savedInstanceState == null) handle(intent)
        setContent {
            val s by Prefs.flow.collectAsStateWithLifecycle()
            val dark = when (s.theme) { 1 -> true; 2 -> false; else -> isSystemInDarkTheme() }
            LaunchedEffect(dark) {
                val style = if (dark) SystemBarStyle.dark(Color.TRANSPARENT) else SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                enableEdgeToEdge(style, style)
            }
            YkTheme(s.theme) { Root(::toggle) }
        }
    }

    override fun onResume() { super.onResume(); com.virtus.yenikapi.update.Updater.foreground = true }
    override fun onPause() { com.virtus.yenikapi.update.Updater.foreground = false; super.onPause() }

    override fun onNewIntent(intent: Intent) { super.onNewIntent(intent); handle(intent) }

    private fun handle(i: Intent?) {
        if (i?.getBooleanExtra("connect", false) == true) { i.removeExtra("connect"); if (!Engine.isActive) toggle() }
    }
}

private data class Tab(val route: String, val title: String, val icon: ImageVector)

@Composable
internal fun Root(toggle: () -> Unit) {
    val nav = rememberNavController()
    val vm: MainViewModel = viewModel()
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val tabs = buildList {
        add(Tab("home", "Kalkan", Icons.Rounded.Shield))
        if (s.usageStats || s.monitor) add(Tab("apps", "Kullanım", Icons.Rounded.DataUsage))
        if (s.monitor) add(Tab("conns", "Bağlantı", Icons.Rounded.Hub))
        add(Tab("firewall", "Duvar", Icons.Rounded.Security))
        add(Tab("settings", "Ayarlar", Icons.Rounded.Settings))
    }
    val entry by nav.currentBackStackEntryAsState()
    val cur = entry?.destination?.route
    WhatsNewDialog()
    Scaffold(bottomBar = {
        if (tabs.any { it.route == cur }) NavigationBar(containerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
            tabs.forEach { t ->
                NavigationBarItem(cur == t.route, {
                    if (cur != t.route) nav.navigate(t.route) { popUpTo("home") { saveState = true }; launchSingleTop = true; restoreState = true }
                }, { Icon(t.icon, t.title) }, label = { AutoText(t.title, style = MaterialTheme.typography.labelMedium, minSize = 5.sp) })
            }
        }
    }) { pad ->
        NavHost(nav, "home", Modifier.padding(pad)) {
            composable("home") { HomeScreen(vm, toggle, { nav.navigate("scan") }, { nav.navigate("strategy") }, { nav.navigate("settings") { popUpTo("home"); launchSingleTop = true } }, { nav.navigate("guide") }) }
            composable("apps") { AppsScreen(vm) { nav.navigate("app/$it") } }
            composable("conns") { ConnectionsScreen(vm) { nav.navigate("app/$it") } }
            composable("settings") { SettingsScreen(vm) { nav.navigate(it) } }
            composable("firewall") { FirewallScreen { pkg ->
                val uid = runCatching { nav.context.packageManager.getApplicationInfo(pkg, 0).uid }.getOrNull()
                if (uid != null) nav.navigate("app/$uid") } }
            composable("app/{uid}", listOf(navArgument("uid") { type = NavType.IntType })) {
                AppDetailScreen(vm, it.arguments?.getInt("uid") ?: -1) { nav.popBackStack() }
            }
            composable("strategy") { StrategyScreen { nav.popBackStack() } }
            composable("scan") { ScanScreen(vm) { nav.popBackStack() } }
            composable("hosts") { HostsScreen { nav.popBackStack() } }
            composable("dns") { DnsScreen { nav.popBackStack() } }
            composable("split") { SplitScreen { nav.popBackStack() } }
            composable("guide") { GuideScreen { nav.popBackStack() } }
        }
    }
    // Sekme gizlenirse o ekrandan çık
    LaunchedEffect(s.usageStats, s.monitor, cur) {
        if ((cur == "apps" && !s.usageStats && !s.monitor) || (cur == "conns" && !s.monitor)) nav.navigate("home") { popUpTo("home") { inclusive = true } }
    }
}
