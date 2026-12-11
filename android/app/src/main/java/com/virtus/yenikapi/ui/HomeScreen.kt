package com.virtus.yenikapi.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.update.Updater

@Composable
fun HomeScreen(vm: MainViewModel, onToggle: () -> Unit, openScan: () -> Unit, openStrategy: () -> Unit, openSettings: () -> Unit, openGuide: () -> Unit) {
    val ctx = LocalContext.current
    val status by Engine.status.collectAsStateWithLifecycle()
    val speed by Engine.speed.collectAsStateWithLifecycle()
    val hist by Engine.speedHistory.collectAsStateWithLifecycle()
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val today by vm.today.collectAsStateWithLifecycle()
    val perm by vm.hasPerm.collectAsStateWithLifecycle()
    val battery by vm.batteryOk.collectAsStateWithLifecycle()
    val on = status is EngineStatus.Running
    val busy = status is EngineStatus.Starting
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }

    WhileResumed(s.usageStats, 60_000) { vm.checkPerms(); vm.refreshToday(); Updater.maybeCheck(ctx) }
    WhileResumed(on, 1000) { now = System.currentTimeMillis() }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                AutoText("YeniKapı", fontSize = 26.sp, fontWeight = FontWeight.Bold, minSize = 16.sp)
                Text("DPI aşımı • root gerektirmez", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
            }
            IconButton(openGuide) { Icon(Icons.Rounded.HelpOutline, "Kullanma kılavuzu", tint = MaterialTheme.colorScheme.onSurfaceVariant) }
            Pill(when (status) { is EngineStatus.Running -> "Korumalı"; EngineStatus.Starting -> "Bağlanıyor"; is EngineStatus.Error -> "Hata"; else -> "Kapalı" },
                when (status) { is EngineStatus.Running -> Teal; is EngineStatus.Error -> Rose; EngineStatus.Starting -> Amber; else -> MaterialTheme.colorScheme.onSurfaceVariant })
        }
        Spacer(Modifier.height(28.dp))
        PowerButton(on, busy, onToggle)
        Spacer(Modifier.height(16.dp))
        val since = (status as? EngineStatus.Running)?.since
        Text(
            when {
                since != null -> "Açık • " + ((now - since).coerceAtLeast(0) / 1000).let { "%02d:%02d:%02d".format(it / 3600, it / 60 % 60, it % 60) }
                busy -> "Bağlanıyor…"
                status is EngineStatus.Error -> (status as EngineStatus.Error).msg
                else -> "Başlatmak için dokun"
            }, color = if (status is EngineStatus.Error) Rose else MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp,
            textAlign = TextAlign.Center
        )
        Spacer(Modifier.height(16.dp))
        SpeedTestCard()
        Spacer(Modifier.height(12.dp))

        UpdateCard(compact = true, after = 12)
        if (!battery) {
            InfoCard("Kesintisiz çalışma", "Sistem YeniKapı'yı arka planda kapatmasın diye pil optimizasyonundan muaf tut.", "Muaf tut") {
                runCatching { ctx.startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${ctx.packageName}"))) }
            }
            Spacer(Modifier.height(12.dp))
        }

        YkCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                SpeedCell("İndirme", speed.down, Teal, Modifier.weight(1f))
                SpeedCell("Yükleme", speed.up, Indigo, Modifier.weight(1f))
            }
            Spacer(Modifier.height(10.dp))
            Sparkline(hist)
        }
        Spacer(Modifier.height(12.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            YkCard(Modifier.weight(1f).clip(RoundedCornerShape(22.dp)).clickable { openStrategy() }) {
                Icon(Icons.Rounded.Tune, null, tint = Teal)
                Spacer(Modifier.height(6.dp))
                Text("Strateji", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                AutoText(Strategies.displayName(s), fontWeight = FontWeight.SemiBold, minSize = 10.sp)
            }
            YkCard(Modifier.weight(1f).clip(RoundedCornerShape(22.dp)).clickable { openScan() }) {
                Icon(Icons.Rounded.AutoFixHigh, null, tint = Indigo)
                Spacer(Modifier.height(6.dp))
                Text("Otomatik bul", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                AutoText("Strateji taraması", fontWeight = FontWeight.SemiBold, minSize = 10.sp)
            }
        }
        Spacer(Modifier.height(12.dp))
        if (s.usageStats) {
            if (!perm) InfoCard("Veri sayacı için izin gerekli", "Uygulama başına kullanım için \"Kullanım erişimi\" iznini ver.", "İzin ver") { ctx.startActivity(vm.repo.permissionIntent()) }
            else YkCard(Modifier.fillMaxWidth()) {
                Text("Bugün", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                Spacer(Modifier.height(4.dp))
                AutoText(Fmt.bytes(today.total), fontSize = 28.sp, fontWeight = FontWeight.Bold, minSize = 14.sp)
                Spacer(Modifier.height(6.dp))
                Row {
                    AutoText("Wi‑Fi ${Fmt.bytes(today.rxWifi + today.txWifi)}", Modifier.weight(1f), fontSize = 13.sp)
                    AutoText("Mobil ${Fmt.bytes(today.rxMob + today.txMob)}", Modifier.weight(1f), fontSize = 13.sp)
                }
            }
            Spacer(Modifier.height(12.dp))
        }
        val mode = when (s.splitMode) { SplitMode.ALL -> "Tüm uygulamalar"; SplitMode.ONLY -> "${s.apps.size} seçili uygulama"; SplitMode.EXCEPT -> "${s.apps.size} uygulama hariç" }
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).clickable { openSettings() }, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Pill(mode, Teal)
            Pill(if (s.dns.startsWith("doh")) "Şifreli DNS" else "DNS: ${Strategies.dnsOptions.firstOrNull { it.first == s.dns }?.second ?: s.dns}", Indigo)
            if (s.blockQuic) Pill("QUIC kapalı", Amber)
            if (!s.monitor) Pill("İzleme kapalı", MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun SpeedCell(t: String, v: Long, c: Color, m: Modifier) = Column(m) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(c)); Spacer(Modifier.width(6.dp))
        AutoText(t, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
    }
    AutoText(Fmt.speed(v), fontSize = 20.sp, fontWeight = FontWeight.SemiBold, minSize = 11.sp)
}

@Composable
private fun PowerButton(on: Boolean, busy: Boolean, onClick: () -> Unit) {
    val inf = rememberInfiniteTransition(label = "p")
    val rot by inf.animateFloat(0f, 360f, infiniteRepeatable(tween(1400, easing = LinearEasing)), label = "r")
    val pulse by inf.animateFloat(1f, 1.06f, infiniteRepeatable(tween(1600), RepeatMode.Reverse), label = "s")
    val ring by animateColorAsState(if (on) Teal else MaterialTheme.colorScheme.outlineVariant, label = "c")
    val track = MaterialTheme.colorScheme.surfaceContainerHigh
    Box(Modifier.size(210.dp).scale(if (on) pulse else 1f), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            drawCircle(track, style = Stroke(14f))
            if (busy) drawArc(Brush.sweepGradient(listOf(Teal, Indigo, Teal)), rot, 90f, false, style = Stroke(14f, cap = StrokeCap.Round))
            else if (on) drawCircle(Brush.sweepGradient(listOf(Teal, Indigo, Teal)), style = Stroke(14f))
        }
        Surface(
            Modifier.size(160.dp).clip(CircleShape).clickable(onClick = onClick), shape = CircleShape,
            color = if (on) Teal.copy(alpha = 0.14f) else MaterialTheme.colorScheme.surfaceContainer,
            border = BorderStroke(1.dp, ring.copy(alpha = 0.4f))
        ) {
            Box(contentAlignment = Alignment.Center) {
                Icon(Icons.Rounded.PowerSettingsNew, "Aç/Kapat", Modifier.size(64.dp), tint = if (on) Teal else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}
