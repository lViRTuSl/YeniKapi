package com.virtus.yenikapi.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.widget.Toast
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.data.Apps
import java.text.SimpleDateFormat
import java.util.*

private data class Sel(val host: String?, val ip: String, val port: Int, val proto: Int, val uid: Int)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ConnectionsScreen(vm: MainViewModel, openApp: (Int) -> Unit) {
    val ctx = LocalContext.current
    var tab by remember { mutableIntStateOf(0) }
    var q by remember { mutableStateOf("") }
    val flows by Engine.flows.collectAsStateWithLifecycle()
    val since = remember { System.currentTimeMillis() - 86_400_000L }
    val history by vm.dao.recent(since).collectAsStateWithLifecycle(emptyList())
    var sel by remember { mutableStateOf<Sel?>(null) }
    val tf = remember { SimpleDateFormat("HH:mm", Locale("tr")) }
    val settings by Prefs.flow.collectAsStateWithLifecycle()
    if (!settings.monitor) {
        Column(Modifier.fillMaxSize().padding(16.dp)) {
            Text("Bağlantılar", fontSize = 24.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(vertical = 12.dp))
            InfoCard("Uygulama izleme kapalı", "Bağlantı ve uç nokta kaydı için Ayarlar > Uygulama izleme'yi aç. Kapalıyken motor en hızlı yoldan çalışır.")
        }
        return
    }

    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        Text("Bağlantılar", fontSize = 24.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(vertical = 12.dp))
        SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
            listOf("Canlı (${flows.size})", "Son 24 saat").forEachIndexed { i, t ->
                SegmentedButton(tab == i, { tab = i }, SegmentedButtonDefaults.itemShape(i, 2), icon = {}) { Text(t, fontSize = 12.sp) }
            }
        }
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth(), placeholder = { Text("Alan adı, IP veya uygulama ara") },
            leadingIcon = { Icon(Icons.Rounded.Search, null) }, singleLine = true, shape = MaterialTheme.shapes.large)
        Spacer(Modifier.height(8.dp))
        fun match(host: String?, ip: String, uid: Int) = q.isBlank() || listOfNotNull(host, ip, Apps.meta(ctx, uid).label).any { it.contains(q, true) }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
            if (tab == 0) {
                if (flows.isEmpty()) item { Text("Motor açıkken canlı bağlantılar burada görünür.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                items(flows.filter { match(it.host, it.remoteIp, it.uid) }, key = { it.key }) { f ->
                    val m = Apps.meta(ctx, f.uid)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        AppIcon(m.pkg, 28); Spacer(Modifier.width(8.dp))
                        Box(Modifier.weight(1f)) {
                            EndpointRow(f.host, f.remoteIp, f.remotePort, f.proto, f.rx, f.tx,
                                if (f.blocked) "${m.label} • ENGELLENDİ" else if (f.speed > 0) "${m.label} • ${Fmt.speed(f.speed)}" else m.label) {
                                sel = Sel(f.host, f.remoteIp, f.remotePort, f.proto, f.uid)
                            }
                        }
                    }
                }
            } else {
                items(history.filter { match(it.host, it.ip, it.uid) }) { e ->
                    val m = Apps.meta(ctx, e.uid)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        AppIcon(m.pkg, 28); Spacer(Modifier.width(8.dp))
                        Box(Modifier.weight(1f)) {
                            EndpointRow(e.host, e.ip, e.port, e.proto, e.rx, e.tx, "${m.label} • ${tf.format(Date(e.lastSeen))}") {
                                sel = Sel(e.host, e.ip, e.port, e.proto, e.uid)
                            }
                        }
                    }
                }
            }
        }
    }

    sel?.let { c ->
        ModalBottomSheet({ sel = null }) {
            val m = Apps.meta(ctx, c.uid)
            val s by Prefs.flow.collectAsStateWithLifecycle()
            Column(Modifier.padding(20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(c.host ?: c.ip, fontSize = 18.sp, fontWeight = FontWeight.Bold)
                Text("${c.ip} • ${Fmt.proto(c.proto)} ${c.port}", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(verticalAlignment = Alignment.CenterVertically) { AppIcon(m.pkg, 24); Spacer(Modifier.width(8.dp)); Text(m.label) }
                var block by remember { mutableStateOf(false) }
                if (block) BlockDialog(c.host ?: c.ip, m.pkg, m.label) { block = false; sel = null }
                Button({ block = true }, colors = ButtonDefaults.buttonColors(containerColor = Rose)) { Text("Engelle…") }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilledTonalButton({
                        ctx.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("uc", c.host ?: c.ip))
                        Toast.makeText(ctx, "Kopyalandı", Toast.LENGTH_SHORT).show()
                    }) { Text("Kopyala") }
                    OutlinedButton({ sel = null; openApp(c.uid) }) { Text("Uygulamayı aç") }
                }
                c.host?.let { h ->
                    val base = Fmt.baseDomain(h)
                    val inList = s.hosts.lines().any { it.trim() == base }
                    Button({
                        Prefs.update { it.copy(hosts = if (inList) it.hosts.lines().filter { l -> l.trim() != base }.joinToString("\n") else (it.hosts.trimEnd() + "\n" + base).trim()) }
                    }) { Text(if (inList) "$base alan adı listesinden çıkar" else "$base alan adı listesine ekle") }
                }
            }
        }
    }
}
