package com.virtus.yenikapi.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.lifecycle.repeatOnLifecycle
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.virtus.yenikapi.core.Speed
import com.virtus.yenikapi.data.Apps
import com.virtus.yenikapi.data.Bin

@Composable
fun YkCard(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Surface(modifier, shape = RoundedCornerShape(22.dp), color = MaterialTheme.colorScheme.surfaceContainer, tonalElevation = 0.dp) {
        Column(Modifier.padding(16.dp), content = content)
    }
}

@Composable
fun SectionTitle(t: String, modifier: Modifier = Modifier) =
    Text(t, modifier.padding(start = 4.dp, top = 8.dp, bottom = 6.dp), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)

@Composable
fun AppIcon(pkg: String?, size: Int = 36) {
    val ctx = LocalContext.current
    val bmp = remember(pkg) { Apps.icon(ctx, pkg) }
    if (bmp != null) Image(bmp, null, Modifier.size(size.dp).clip(RoundedCornerShape(10.dp)))
    else Box(Modifier.size(size.dp).clip(RoundedCornerShape(10.dp)).background(MaterialTheme.colorScheme.surfaceContainerHigh), contentAlignment = Alignment.Center) {
        Text("⚙", fontSize = (size / 2).sp)
    }
}

@Composable
fun Pill(text: String, color: Color) {
    Box(Modifier.clip(CircleShape).background(color.copy(alpha = 0.16f)).padding(horizontal = 10.dp, vertical = 3.dp)) {
        AutoText(text, color = color, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, minSize = 8.sp)
    }
}

/** Basit yığılı çubuk grafik: indirme (teal) + yükleme (indigo). */
@Composable
fun BarChart(bins: List<Bin>, modifier: Modifier = Modifier.fillMaxWidth().height(150.dp)) {
    val max = (bins.maxOfOrNull { it.rx + it.tx } ?: 0L).coerceAtLeast(1)
    val labelColor = MaterialTheme.colorScheme.onSurfaceVariant
    Column(modifier) {
        Canvas(Modifier.fillMaxWidth().weight(1f)) {
            val n = bins.size.coerceAtLeast(1)
            val slot = size.width / n; val w = slot * 0.62f
            bins.forEachIndexed { i, b ->
                val x = i * slot + (slot - w) / 2
                val hRx = size.height * b.rx / max; val hTx = size.height * b.tx / max
                drawRoundRect(Indigo, Offset(x, size.height - hRx - hTx), Size(w, hTx), CornerRadius(4f))
                drawRoundRect(Teal, Offset(x, size.height - hRx), Size(w, hRx), CornerRadius(4f))
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 4.dp)) {
            val step = (bins.size / 6).coerceAtLeast(1)
            bins.forEachIndexed { i, b ->
                Text(if (i % step == 0) b.label else "", Modifier.weight(1f), fontSize = 9.sp, color = labelColor, maxLines = 1)
            }
        }
    }
}

/** Canlı hız çizgisi (son 60 sn). */
@Composable
fun Sparkline(data: List<Speed>, modifier: Modifier = Modifier.fillMaxWidth().height(64.dp)) {
    Canvas(modifier) {
        if (data.size < 2) return@Canvas
        val max = data.maxOf { maxOf(it.down, it.up) }.coerceAtLeast(1024).toFloat()
        fun path(sel: (Speed) -> Long): Path = Path().apply {
            data.forEachIndexed { i, s ->
                val x = size.width * i / (data.size - 1); val y = size.height - size.height * sel(s) / max
                if (i == 0) moveTo(x, y) else lineTo(x, y)
            }
        }
        drawPath(path { it.up }, Indigo, style = Stroke(3f))
        drawPath(path { it.down }, Teal, style = Stroke(4f))
    }
}

/** Ekran gerçekten önde (RESUMED) iken periyodik iş; arka planda hiç çalışmaz. */
@Composable
fun WhileResumed(key: Any?, intervalMs: Long, block: suspend () -> Unit) {
    val owner = androidx.lifecycle.compose.LocalLifecycleOwner.current
    LaunchedEffect(owner, key) {
        owner.lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) {
            while (true) { block(); kotlinx.coroutines.delay(intervalMs) }
        }
    }
}

@Composable
fun InfoCard(title: String, text: String, action: String? = null, onAction: (() -> Unit)? = null) {
    YkCard(Modifier.fillMaxWidth()) {
        Text(title, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(2.dp))
        Text(text, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (action != null && onAction != null) {
            Spacer(Modifier.height(8.dp))
            FilledTonalButton(onAction) { Text(action) }
        }
    }
}

@Composable
fun <T> ChipRow(items: List<Pair<T, String>>, selected: T, onSelect: (T) -> Unit) {
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items.forEach { (v, t) ->
            FilterChip(selected == v, { onSelect(v) }, { Text(t, maxLines = 1, softWrap = false) }, shape = CircleShape)
        }
    }
}


/** Tek satıra sığmazsa yazı boyutunu otomatik küçültür (büyük yazı tipi / dar ekran). */
@Composable
fun AutoText(
    text: String, modifier: Modifier = Modifier, style: androidx.compose.ui.text.TextStyle = LocalTextStyle.current,
    color: Color = Color.Unspecified, fontWeight: FontWeight? = null, fontSize: androidx.compose.ui.unit.TextUnit = androidx.compose.ui.unit.TextUnit.Unspecified,
    minSize: androidx.compose.ui.unit.TextUnit = 8.sp, textAlign: androidx.compose.ui.text.style.TextAlign? = null,
) {
    val c = if (color != Color.Unspecified) color else if (style.color != Color.Unspecified) style.color else LocalContentColor.current
    val st = style.merge(androidx.compose.ui.text.TextStyle(color = c, fontWeight = fontWeight, fontSize = fontSize,
        textAlign = textAlign ?: androidx.compose.ui.text.style.TextAlign.Unspecified))
    val max = if (st.fontSize != androidx.compose.ui.unit.TextUnit.Unspecified) st.fontSize else 14.sp
    androidx.compose.foundation.text.BasicText(
        text, modifier, style = st, maxLines = 1, softWrap = false, overflow = TextOverflow.Clip,  // autoSize taşmayı Clip ile algılar
        autoSize = androidx.compose.foundation.text.TextAutoSize.StepBased(minFontSize = minSize, maxFontSize = max, stepSize = 0.5.sp),
    )
}

/** Sığmayan düğmeleri alt satıra kaydırır. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ButtonFlow(modifier: Modifier = Modifier, content: @Composable FlowRowScope.() -> Unit) =
    FlowRow(modifier, horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp), content = content)
