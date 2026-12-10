package com.virtus.yenikapi.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color

val Teal = Color(0xFF2DD4BF)
val Indigo = Color(0xFF6366F1)
val Rose = Color(0xFFF43F5E)
val Amber = Color(0xFFF59E0B)
val Accent = Brush.linearGradient(listOf(Teal, Indigo))

private val Dark = darkColorScheme(
    primary = Teal, onPrimary = Color(0xFF042F2E), secondary = Indigo, tertiary = Amber,
    background = Color(0xFF0B1220), surface = Color(0xFF0B1220), surfaceContainer = Color(0xFF111A2E),
    surfaceContainerHigh = Color(0xFF16213A), surfaceContainerLow = Color(0xFF0F182A),
    onBackground = Color(0xFFE5E7EB), onSurface = Color(0xFFE5E7EB), onSurfaceVariant = Color(0xFF94A3B8),
    outlineVariant = Color(0xFF1F2A44), error = Rose,
)
private val Light = lightColorScheme(
    primary = Color(0xFF0D9488), secondary = Indigo, tertiary = Amber,
    background = Color(0xFFF6F7FB), surface = Color(0xFFF6F7FB), surfaceContainer = Color(0xFFFFFFFF),
    surfaceContainerHigh = Color(0xFFEFF2F8), surfaceContainerLow = Color(0xFFFFFFFF), error = Rose,
)

@Composable
fun YkTheme(mode: Int, content: @Composable () -> Unit) {
    val dark = when (mode) { 1 -> true; 2 -> false; else -> isSystemInDarkTheme() }
    MaterialTheme(colorScheme = if (dark) Dark else Light, typography = Typography(), content = content)
}
