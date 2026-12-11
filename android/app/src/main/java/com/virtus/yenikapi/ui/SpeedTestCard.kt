package com.virtus.yenikapi.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Speed
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.core.*

/** Ana ekrandaki küçük hız testi kartı: Speedtest / Fast.com, sonuç aynı kartta gösterilir. */
@Composable
fun SpeedTestCard(modifier: Modifier = Modifier) {
    val st by SpeedTest.state.collectAsStateWithLifecycle()
    var prov by rememberSaveable { mutableStateOf(SpeedProvider.SPEEDTEST) }
    val muted = MaterialTheme.colorScheme.onSurfaceVariant
    YkCard(modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Rounded.Speed, null, tint = Teal)
            Spacer(Modifier.width(8.dp))
            AutoText("Hız testi", Modifier.weight(1f), fontWeight = FontWeight.SemiBold, fontSize = 15.sp, minSize = 10.sp)
            if (st is SpeedState.Done || st is SpeedState.Failed)
                IconButton({ SpeedTest.reset() }, Modifier.size(32.dp)) { Icon(Icons.Rounded.Close, "Sonucu kapat", tint = muted) }
        }
        Spacer(Modifier.height(6.dp))
        when (val s = st) {
            is SpeedState.Running -> {
                Row(verticalAlignment = Alignment.Bottom) {
                    AutoText("%.1f".format(s.mbps), fontSize = 28.sp, fontWeight = FontWeight.Bold, minSize = 14.sp)
                    Spacer(Modifier.width(4.dp))
                    Text("Mbps", color = muted, fontSize = 13.sp, modifier = Modifier.padding(bottom = 4.dp))
                    Spacer(Modifier.weight(1f))
                    AutoText(s.phase, color = muted, fontSize = 13.sp, minSize = 9.sp)
                }
                Spacer(Modifier.height(6.dp))
                LinearProgressIndicator({ s.progress }, Modifier.fillMaxWidth(), color = Teal)
                Spacer(Modifier.height(8.dp))
                ButtonFlow { OutlinedButton({ SpeedTest.cancel() }) { Text("Durdur", maxLines = 1) } }
            }
            else -> {
                if (s is SpeedState.Done) { Result(s.r); Spacer(Modifier.height(8.dp)) }
                if (s is SpeedState.Failed) { Text(s.msg, color = Rose, fontSize = 13.sp); Spacer(Modifier.height(8.dp)) }
                ChipRow(SpeedProvider.entries.map { it to it.title }, prov) { prov = it }
                Spacer(Modifier.height(6.dp))
                ButtonFlow {
                    Button({ SpeedTest.start(prov) }) { Text(if (s is SpeedState.Idle) "Testi başlat" else "Yeniden test et", maxLines = 1) }
                }
                if (s is SpeedState.Idle)
                    Text("Test süresince Kalkan açıksa diğer uygulamaların interneti geçici olarak bekletilir.", color = muted, fontSize = 12.sp)
            }
        }
    }
}

@Composable
private fun Result(r: SpeedResult) {
    val muted = MaterialTheme.colorScheme.onSurfaceVariant
    Row {
        Big("İndirme", r.downMbps, Teal, Modifier.weight(1f))
        Big("Yükleme", r.upMbps, Indigo, Modifier.weight(1f))
    }
    Spacer(Modifier.height(6.dp))
    Row {
        Small("Gecikme", "${r.pingMs} ms", Modifier.weight(1f))
        Small("Titreşim", "${r.jitterMs} ms", Modifier.weight(1f))
        Small("Veri", Fmt.bytes(r.downBytes + r.upBytes), Modifier.weight(1f))
    }
    Spacer(Modifier.height(6.dp))
    val lines = listOfNotNull(
        "${r.provider.title} • ${r.server}".takeIf { r.server.isNotBlank() } ?: r.provider.title,
        listOf(r.isp, r.ip).filter { it.isNotBlank() }.joinToString(" • ").takeIf { it.isNotBlank() },
        if (r.paused) "Diğer uygulamalar test süresince bekletildi" else "Diğer uygulamalar bekletilemedi (Kalkan kapalı ya da hızlı yol)",
    )
    lines.forEach { AutoText(it, color = muted, fontSize = 12.sp, minSize = 8.sp) }
}

@Composable
private fun Big(t: String, v: Double, c: Color, m: Modifier) = Column(m) {
    AutoText(t, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
    Row(verticalAlignment = Alignment.Bottom) {
        AutoText("%.1f".format(v), Modifier.weight(1f, fill = false), color = c, fontSize = 26.sp, fontWeight = FontWeight.Bold, minSize = 12.sp)
        Spacer(Modifier.width(3.dp))
        Text("Mbps", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 1, modifier = Modifier.padding(bottom = 3.dp))
    }
}

@Composable
private fun Small(t: String, v: String, m: Modifier) = Column(m) {
    AutoText(t, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
    AutoText(v, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, minSize = 9.sp)
}
