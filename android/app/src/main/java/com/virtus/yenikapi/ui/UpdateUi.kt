package com.virtus.yenikapi.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.BuildConfig
import com.virtus.yenikapi.core.Prefs
import com.virtus.yenikapi.update.UpdateState
import com.virtus.yenikapi.update.Updater
import kotlinx.coroutines.launch

/** Güncelleme kartı. compact=true: yalnızca güncelleme varken/işlem sürerken görünür (ana ekran). */
@Composable
fun UpdateCard(compact: Boolean, after: Int = 0) {
    val ctx = LocalContext.current
    val st by Updater.state.collectAsStateWithLifecycle()
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    if (compact && st !is UpdateState.Available && st !is UpdateState.Downloading && st !is UpdateState.Installing) return
    fun install(r: com.virtus.yenikapi.update.Release) {
        if (!ctx.packageManager.canRequestPackageInstalls()) { runCatching { ctx.startActivity(Updater.unknownSourcesIntent(ctx)) }; return }
        scope.launch { Updater.downloadAndInstall(ctx, r) }
    }
    YkCard(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Rounded.SystemUpdate, null, tint = Teal); Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(when (val x = st) {
                    is UpdateState.Available -> "Yeni sürüm: ${x.r.version}"
                    is UpdateState.Downloading -> "İndiriliyor ${x.r.version}"
                    is UpdateState.Installing -> "Kuruluyor ${x.r.version}"
                    UpdateState.Checking -> "Denetleniyor…"
                    UpdateState.UpToDate -> "Güncel (${BuildConfig.VERSION_NAME})"
                    is UpdateState.Failed -> "Güncelleme sorunu"
                    else -> "Sürüm ${BuildConfig.VERSION_NAME}"
                }, fontWeight = FontWeight.SemiBold)
                val sub = when (val x = st) {
                    is UpdateState.Available -> x.r.notes.lines().firstOrNull { it.isNotBlank() }?.take(120)
                    is UpdateState.Failed -> x.msg
                    is UpdateState.Installing -> "Sistem onay isteyebilir."
                    else -> if (s.lastUpdateCheck > 0) "Son denetim: " + java.text.SimpleDateFormat("d MMM HH:mm", java.util.Locale("tr")).format(java.util.Date(s.lastUpdateCheck)) else null
                }
                if (sub != null) Text(sub, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 3)
            }
        }
        (st as? UpdateState.Downloading)?.let { Spacer(Modifier.height(8.dp)); LinearProgressIndicator({ it.progress }, Modifier.fillMaxWidth()) }
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            when (val x = st) {
                is UpdateState.Available -> {
                    Button({ install(x.r) }) { Text(if (ctx.packageManager.canRequestPackageInstalls()) "Şimdi güncelle" else "Kurulum iznini ver") }
                    TextButton({ runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Updater.PAGE))) } }) { Text("Notlar") }
                }
                is UpdateState.Downloading, is UpdateState.Installing, UpdateState.Checking -> {}
                else -> if (!compact) {
                    FilledTonalButton({ scope.launch { Updater.check(ctx) } }) { Text("Güncellemeleri denetle") }
                    if (st is UpdateState.Failed && !ctx.packageManager.canRequestPackageInstalls())
                        TextButton({ runCatching { ctx.startActivity(Updater.unknownSourcesIntent(ctx)) } }) { Text("İzin ver") }
                }
            }
        }
        if (!compact) Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Otomatik güncelle", Modifier.weight(1f), fontSize = 14.sp)
            Switch(s.autoUpdate, { v -> Prefs.update { it.copy(autoUpdate = v) } })
        }
    }
    if (after > 0) Spacer(Modifier.height(after.dp))
}
