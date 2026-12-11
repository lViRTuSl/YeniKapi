package com.virtus.yenikapi.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.NewReleases
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.virtus.yenikapi.BuildConfig
import com.virtus.yenikapi.core.WhatsNew

/** Güncellemeden sonraki ilk açılışta bir kez: "Tamam" ile kapanır ve bir daha gösterilmez. */
@Composable
fun WhatsNewDialog() {
    val ctx = LocalContext.current
    var items by remember { mutableStateOf(runCatching { WhatsNew.pending(ctx) }.getOrDefault(emptyList())) }
    if (items.isEmpty()) return
    val close = { WhatsNew.markSeen(ctx); items = emptyList() }
    AlertDialog(
        onDismissRequest = close,
        icon = { Icon(Icons.Rounded.NewReleases, null, tint = Teal) },
        title = { Text("Yenilikler • ${BuildConfig.VERSION_NAME}") },
        text = {
            Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                items.forEachIndexed { i, (v, list) ->
                    if (items.size > 1) Text("Sürüm $v", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = if (i > 0) 8.dp else 0.dp))
                    list.forEach { t ->
                        Row {
                            Text("•", Modifier.width(16.dp), color = Teal, fontWeight = FontWeight.Bold)
                            Text(t, fontSize = 14.sp, lineHeight = 20.sp)
                        }
                    }
                }
            }
        },
        confirmButton = { Button(close) { Text("Tamam") } },
    )
}
