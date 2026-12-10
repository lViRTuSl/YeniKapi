package com.virtus.yenikapi.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.data.*

@Composable
fun PeriodTabs(sel: Period, onSel: (Period) -> Unit, live: Boolean = true, history: Boolean = true) {
    val list = Period.entries.filter { (it == Period.LIVE && live) || (it != Period.LIVE && history) }
    ChipRow(list.map { it to it.title }, sel, onSel)
}

@Composable
fun AppsScreen(vm: MainViewModel, openApp: (Int) -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val period by vm.period.collectAsStateWithLifecycle()
    val perm by vm.hasPerm.collectAsStateWithLifecycle()
    // Geçerli olmayan periyottan uygun olana geç
    LaunchedEffect(s.usageStats, s.monitor) {
        if (period == Period.LIVE && !s.monitor) vm.setPeriod(Period.DAY)
        if (period != Period.LIVE && !s.usageStats && s.monitor) vm.setPeriod(Period.LIVE)
    }
    WhileResumed(period, if (period == Period.HOUR) 30_000 else 120_000) { vm.checkPerms(); vm.refreshList() }

    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        Text("Uygulamalar", fontSize = 24.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(vertical = 12.dp))
        PeriodTabs(period, vm::setPeriod, live = s.monitor, history = s.usageStats)
        Spacer(Modifier.height(10.dp))
        when {
            period == Period.LIVE -> LiveApps(openApp)
            !perm -> PermissionCard(vm)
            else -> UsageList(vm, openApp)
        }
    }
}

@Composable
private fun LiveApps(openApp: (Int) -> Unit) {
    val ctx = LocalContext.current
    val live by Engine.appSpeeds.collectAsStateWithLifecycle()
    val session by Engine.appSession.collectAsStateWithLifecycle()
    val status by Engine.status.collectAsStateWithLifecycle()
    if (status !is EngineStatus.Running) { InfoCard("Motor kapalı", "Anlık uygulama hızları YeniKapı açıkken görünür."); return }
    val rows = session.keys.map { uid -> Triple(uid, live[uid] ?: Speed(), session[uid] ?: Speed()) }
        .sortedWith(compareByDescending<Triple<Int, Speed, Speed>> { it.second.down + it.second.up }.thenByDescending { it.third.down + it.third.up })
    if (rows.isEmpty()) { Text("Henüz trafik yok.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant); return }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
        items(rows, key = { it.first }) { (uid, sp, tot) ->
            val m = remember(uid) { Apps.meta(ctx, uid) }
            AppRow(m, "↓ ${Fmt.speed(sp.down)}  ↑ ${Fmt.speed(sp.up)}", "Bu oturum ${Fmt.bytes(tot.down + tot.up)}", 0f) { openApp(uid) }
        }
    }
}

@Composable
private fun UsageList(vm: MainViewModel, openApp: (Int) -> Unit) {
    val ctx = LocalContext.current
    val usage by vm.usage.collectAsStateWithLifecycle()
    val period by vm.period.collectAsStateWithLifecycle()
    val max = usage.firstOrNull()?.total?.coerceAtLeast(1) ?: 1
    val total = usage.sumOf { it.total }
    Text("${if (period == Period.HOUR) "Son 1 saat" else period.title} • ${Fmt.bytes(total)} • ${usage.size} uygulama", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    Spacer(Modifier.height(8.dp))
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), contentPadding = PaddingValues(bottom = 16.dp)) {
        items(usage, key = { it.uid }) { u ->
            val m = remember(u.uid) { Apps.meta(ctx, u.uid) }
            AppRow(m, Fmt.bytes(u.total), "↓ ${Fmt.bytes(u.rx)}  ↑ ${Fmt.bytes(u.tx)}  •  Wi‑Fi ${Fmt.bytes(u.rxWifi + u.txWifi)}  Mobil ${Fmt.bytes(u.rxMob + u.txMob)}", u.total.toFloat() / max) { openApp(u.uid) }
        }
    }
}

@Composable
fun PermissionCard(vm: MainViewModel) {
    val ctx = LocalContext.current
    InfoCard("Kullanım erişimi gerekli", "Saatlik/günlük/haftalık/aylık uygulama kullanımını görmek için Android'in \"Kullanım erişimi\" iznini ver.", "İzin ver") {
        ctx.startActivity(vm.repo.permissionIntent())
    }
}

@Composable
fun AppRow(m: AppMeta, value: String, sub: String, frac: Float, onClick: () -> Unit) {
    Surface(onClick, Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                AppIcon(m.pkg)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(m.label, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(sub, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Text(value, fontWeight = FontWeight.SemiBold, fontSize = 13.sp, maxLines = 1, softWrap = false)
            }
            if (frac > 0f) {
                Spacer(Modifier.height(8.dp))
                LinearProgressIndicator({ frac }, Modifier.fillMaxWidth().height(4.dp), color = Teal, trackColor = MaterialTheme.colorScheme.surfaceContainerHigh, drawStopIndicator = {})
            }
        }
    }
}

@Composable
fun AppDetailScreen(vm: MainViewModel, uid: Int, back: () -> Unit) {
    val ctx = LocalContext.current
    val m = remember(uid) { Apps.meta(ctx, uid) }
    var period by remember { mutableStateOf(Period.DAY) }
    var bins by remember { mutableStateOf(emptyList<Bin>()) }
    var tot by remember { mutableStateOf(AppUsage(uid)) }
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val live by Engine.appSpeeds.collectAsStateWithLifecycle()
    val since = remember(period) { System.currentTimeMillis() - when (period) { Period.LIVE, Period.HOUR -> 3_600_000L; Period.DAY -> 86_400_000L; Period.WEEK -> 7 * 86_400_000L; Period.MONTH -> 31 * 86_400_000L } }
    val hosts by vm.dao.hostsForUid(uid, since).collectAsStateWithLifecycle(emptyList())
    var blockTarget by remember { mutableStateOf<String?>(null) }
    blockTarget?.let { t -> BlockDialog(t, m.pkg, m.label) { blockTarget = null } }
    LaunchedEffect(period, s.usageStats) { if (s.usageStats) { bins = vm.timeline(period, uid); tot = vm.appTotal(period, uid) } }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(back) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Geri") }
                AppIcon(m.pkg, 44); Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    AutoText(m.label, fontSize = 20.sp, fontWeight = FontWeight.Bold, minSize = 13.sp)
                    Text(m.pkg ?: "UID $uid", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        if (s.usageStats) item { PeriodTabs(period, { period = it }, live = false) }
        if (s.usageStats) item {
            YkCard(Modifier.fillMaxWidth()) {
                live[uid]?.let { Text("Şu an ↓ ${Fmt.speed(it.down)}  ↑ ${Fmt.speed(it.up)}", color = Teal, fontSize = 13.sp); Spacer(Modifier.height(6.dp)) }
                AutoText(Fmt.bytes(tot.total), fontSize = 26.sp, fontWeight = FontWeight.Bold, minSize = 14.sp)
                Text("↓ ${Fmt.bytes(tot.rx)}  ↑ ${Fmt.bytes(tot.tx)}  •  Wi‑Fi ${Fmt.bytes(tot.rxWifi + tot.txWifi)}  •  Mobil ${Fmt.bytes(tot.rxMob + tot.txMob)}",
                    fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Spacer(Modifier.height(12.dp))
                BarChart(bins)
            }
        }
        if (m.pkg != null && uid >= 10000) item { FirewallCard(m.pkg) }
        if (m.pkg != null) item {
            val inList = m.pkg in s.apps
            YkCard(Modifier.fillMaxWidth()) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(when (s.splitMode) { SplitMode.ONLY -> "DPI aşımı uygula"; SplitMode.EXCEPT -> "DPI aşımından hariç tut"; else -> "Uygulama listesinde" }, fontWeight = FontWeight.Medium)
                        if (s.splitMode == SplitMode.ALL) Text("Bölünmüş tünel kapalı (tüm uygulamalar)", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Switch(inList, { v -> Prefs.update { it.copy(apps = if (v) it.apps + m.pkg else it.apps - m.pkg) } }, enabled = s.splitMode != SplitMode.ALL)
                }
            }
        }
        item { SectionTitle("Bağlandığı uç noktalar (${hosts.size})") }
        if (hosts.isEmpty()) item { Text(if (s.monitor) "Kayıt yok. Uç noktalar motor açıkken kaydedilir (dakikada bir)." else "Uygulama izleme kapalı; Ayarlar'dan açabilirsin.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        items(hosts) { h -> EndpointRow(h.host, h.ip, h.port, h.proto, h.rx, h.tx, "${h.conns} bağlantı") { blockTarget = h.host ?: h.ip } }
    }
}

@Composable
fun EndpointRow(host: String?, ip: String, port: Int, proto: Int, rx: Long, tx: Long, extra: String, onClick: (() -> Unit)? = null) {
    Surface(Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).let { if (onClick != null) it.clickable(onClick = onClick) else it }, shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.surfaceContainer) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(host ?: ip, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 14.sp)
                Text("${if (host != null) "$ip • " else ""}${Fmt.proto(proto)} $port • $extra", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text("↓ ${Fmt.bytes(rx)}", fontSize = 11.sp, color = Teal, maxLines = 1, softWrap = false)
                Text("↑ ${Fmt.bytes(tx)}", fontSize = 11.sp, color = Indigo, maxLines = 1, softWrap = false)
            }
        }
    }
}

/** Bir adresi bu uygulama ya da tüm uygulamalar için engelleme penceresi. */
@Composable
fun BlockDialog(target: String, pkg: String?, label: String, dismiss: () -> Unit) {
    val base = if (target.any { it.isLetter() } && !target.contains(':')) Fmt.baseDomain(target) else target
    var whole by remember { mutableStateOf(base != target) }
    val t = if (whole) base else target
    AlertDialog(dismiss,
        confirmButton = {
            Column(horizontalAlignment = Alignment.End) {
                if (pkg != null) TextButton({ fwAddHost(pkg, t); dismiss() }) { Text("Yalnızca $label için engelle", maxLines = 1, overflow = TextOverflow.Ellipsis) }
                TextButton({ fwAddHost(null, t); dismiss() }) { Text("Tüm uygulamalar için engelle") }
                TextButton(dismiss) { Text("Vazgeç") }
            }
        },
        title = { Text("Adresi engelle") },
        text = {
            Column {
                Text(t, fontWeight = FontWeight.SemiBold)
                if (base != target) Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(whole, { whole = it }); Text("Tüm alan adını engelle ($base)", fontSize = 13.sp)
                }
                Text("Bağlantı hemen kesilir; kuralı Duvar sekmesinden kaldırabilirsin.", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        })
}
