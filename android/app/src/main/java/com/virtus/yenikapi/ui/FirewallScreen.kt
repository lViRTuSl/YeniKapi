package com.virtus.yenikapi.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.data.Apps
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

const val FW_WIFI = 1
const val FW_MOBILE = 2

/** Uygulamanın Wi‑Fi/mobil engel bitini değiştirir. */
fun fwToggle(pkg: String, bit: Int) = Prefs.update { s ->
    val v = (s.fwApps[pkg] ?: 0) xor bit
    s.copy(fwApps = if (v == 0) s.fwApps - pkg else s.fwApps + (pkg to v))
}

fun fwAddHost(pkg: String?, target: String) {
    val t = target.trim().lowercase().removePrefix("*.").trimEnd('.')
    if (t.isNotEmpty()) Prefs.update { it.copy(fwHosts = it.fwHosts + "${pkg ?: "*"}|$t") }
}

/** Wi‑Fi / mobil izin düğmesi: yeşil = izinli, kırmızı = engelli. */
@Composable
fun NetToggle(icon: ImageVector, blocked: Boolean, desc: String, onClick: () -> Unit) {
    val c = if (blocked) Rose else Teal
    Box(Modifier.size(40.dp).clip(CircleShape).clickable(onClick = onClick), contentAlignment = Alignment.Center) {
        Surface(shape = CircleShape, color = c.copy(alpha = 0.15f)) {
            Icon(icon, "$desc: " + if (blocked) "engelli" else "izinli", Modifier.padding(7.dp).size(20.dp), tint = c)
        }
    }
}

@Composable
fun FirewallScreen(openApp: (String) -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val status by Engine.status.collectAsStateWithLifecycle()
    val net by Engine.network.collectAsStateWithLifecycle()
    var q by remember { mutableStateOf("") }
    var filter by remember { mutableStateOf("user") }
    var addHost by remember { mutableStateOf(false) }
    val apps by produceState<List<Apps.Installed>?>(null) { value = withContext(Dispatchers.IO) { Apps.installed(ctx) } }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    AutoText("Güvenlik duvarı", fontSize = 24.sp, fontWeight = FontWeight.Bold, minSize = 15.sp)
                    Text("Uygulamaların Wi‑Fi ve mobil veri erişimini yönet", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Switch(s.fwEnabled, { v -> Prefs.update { it.copy(fwEnabled = v) } })
            }
        }
        if (status !is EngineStatus.Running) item {
            InfoCard("Motor kapalı", "Kurallar YeniKapı açıkken uygulanır. Kalkan ekranından başlat.")
        } else item {
            Text("Şu anki ağ: " + when (net) { 1 -> "Wi‑Fi"; 2 -> "Mobil veri"; else -> "bilinmiyor" } +
                "   •   " + (if (s.splitMode == SplitMode.ALL) "tüm uygulamalar korunuyor" else "kuralı olan uygulamalar tünele alınır"),
                fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        item {
            OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth(), placeholder = { Text("Uygulama ara") }, singleLine = true,
                leadingIcon = { Icon(Icons.Rounded.Search, null) }, shape = MaterialTheme.shapes.large)
        }
        item { ChipRow(listOf("user" to "Kullanıcı", "blocked" to "Engelliler", "all" to "Tümü"), filter) { filter = it } }
        item {
            Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("Uygulama", Modifier.weight(1f), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                AutoText("Wi‑Fi", Modifier.width(40.dp), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
                AutoText("Mobil", Modifier.width(40.dp), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            }
        }
        val all = apps
        if (all == null) item { Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() } }
        else {
            val list = all.filter { a ->
                (q.isBlank() || a.label.contains(q, true) || a.pkg.contains(q, true)) && when (filter) {
                    "user" -> !a.system || (s.fwApps[a.pkg] ?: 0) != 0
                    "blocked" -> (s.fwApps[a.pkg] ?: 0) != 0
                    else -> true
                }
            }
            if (list.isEmpty()) item { Text("Uygulama yok.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            items(list, key = { it.pkg }) { a ->
                val bits = s.fwApps[a.pkg] ?: 0
                Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainer) {
                    Row(Modifier.padding(start = 12.dp, end = 6.dp, top = 6.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Row(Modifier.weight(1f).clip(MaterialTheme.shapes.medium).clickable { openApp(a.pkg) }.padding(vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            AppIcon(a.pkg, 34); Spacer(Modifier.width(10.dp))
                            Column {
                                Text(a.label, maxLines = 1, overflow = TextOverflow.Ellipsis, fontWeight = FontWeight.Medium)
                                Text(a.pkg, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                        NetToggle(Icons.Rounded.Wifi, bits and FW_WIFI != 0, "Wi‑Fi") { fwToggle(a.pkg, FW_WIFI) }
                        NetToggle(Icons.Rounded.SignalCellularAlt, bits and FW_MOBILE != 0, "Mobil") { fwToggle(a.pkg, FW_MOBILE) }
                    }
                }
            }
        }
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                SectionTitle("Engelli adresler (${s.fwHosts.size})", Modifier.weight(1f))
                TextButton({ addHost = true }) { Icon(Icons.Rounded.Add, null); Spacer(Modifier.width(4.dp)); Text("Ekle") }
            }
        }
        if (s.fwHosts.isEmpty()) item {
            Text("Bağlantı sekmesinde bir adrese dokunup engelleyebilir ya da buradan ekleyebilirsin. Alan adı engeli alt alan adlarını da kapsar.",
                fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        items(s.fwHosts.sorted(), key = { it }) { e ->
            val pkg = e.substringBefore('|'); val target = e.substringAfter('|')
            val who = if (pkg == "*") "Tüm uygulamalar" else (all?.firstOrNull { it.pkg == pkg }?.label ?: pkg)
            Surface(Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surfaceContainer) {
                Row(Modifier.padding(start = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.Block, null, tint = Rose, modifier = Modifier.size(18.dp)); Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
                        Text(target, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(who, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    IconButton({ Prefs.update { it.copy(fwHosts = it.fwHosts - e) } }) { Icon(Icons.Rounded.Close, "Kaldır") }
                }
            }
        }
    }

    if (addHost) {
        var t by remember { mutableStateOf("") }
        AlertDialog({ addHost = false },
            confirmButton = { TextButton({ fwAddHost(null, t); addHost = false }, enabled = t.isNotBlank()) { Text("Engelle") } },
            dismissButton = { TextButton({ addHost = false }) { Text("Vazgeç") } },
            title = { Text("Adres engelle") },
            text = {
                Column {
                    Text("Tüm uygulamalar için. Alan adı (ör. ornek.com) veya IP adresi.", fontSize = 13.sp)
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(t, { t = it }, singleLine = true, placeholder = { Text("ornek.com") })
                }
            })
    }
}

/** Uygulama detayında Wi‑Fi / mobil izin kartı. */
@Composable
fun FirewallCard(pkg: String) {
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val bits = s.fwApps[pkg] ?: 0
    YkCard(Modifier.fillMaxWidth()) {
        Text("İnternet erişimi", fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(6.dp))
        for ((bit, icon, name) in listOf(Triple(FW_WIFI, Icons.Rounded.Wifi, "Wi‑Fi"), Triple(FW_MOBILE, Icons.Rounded.SignalCellularAlt, "Mobil veri"))) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(icon, null, tint = if (bits and bit != 0) Rose else Teal); Spacer(Modifier.width(12.dp))
                Text(name, Modifier.weight(1f))
                Text(if (bits and bit != 0) "Engelli" else "İzinli", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.width(8.dp))
                Switch(bits and bit == 0, { fwToggle(pkg, bit) })
            }
        }
        if (!s.fwEnabled) Text("Güvenlik duvarı kapalı; Duvar sekmesinden aç.", fontSize = 12.sp, color = Amber)
    }
}
