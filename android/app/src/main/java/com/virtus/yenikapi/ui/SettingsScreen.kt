package com.virtus.yenikapi.ui

import android.content.Intent
import android.net.Uri
import android.provider.Settings as AS
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.virtus.yenikapi.BuildConfig
import com.virtus.yenikapi.core.*
import com.virtus.yenikapi.data.Apps
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext


@Composable
fun SettingRow(icon: ImageVector, title: String, sub: String? = null, onClick: (() -> Unit)? = null, trailing: @Composable (() -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().let { if (onClick != null) it.clickable(onClick = onClick) else it }.padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = MaterialTheme.colorScheme.primary); Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.Medium)
            if (sub != null) Text(sub, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2)
        }
        trailing?.invoke() ?: if (onClick != null) Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, null) else Unit
    }
}

@Composable
fun SettingsScreen(vm: MainViewModel, nav: (String) -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    val battery by vm.batteryOk.collectAsStateWithLifecycle()
    val perm by vm.hasPerm.collectAsStateWithLifecycle()
    var confirmClear by remember { mutableStateOf(false) }
    WhileResumed(Unit, 5_000) { vm.checkPerms() }
    fun open(i: Intent) = runCatching { ctx.startActivity(i) }.isSuccess

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { Text("Ayarlar", fontSize = 24.sp, fontWeight = FontWeight.Bold) }
        item { YkCard(Modifier.fillMaxWidth()) { SettingRow(Icons.Rounded.MenuBook, "Kullanma kılavuzu", "Kurulum, sorun giderme ve sık sorulanlar", { nav("guide") }) } }
        item { SectionTitle("DPI aşımı") }
        item { YkCard(Modifier.fillMaxWidth()) {
            SettingRow(Icons.Rounded.Tune, "Strateji", Strategies.displayName(s) + " • " + Strategies.desyncArgs(s).ifBlank { "henüz tarama yok, ilk ön ayar kullanılır" }.take(60), { nav("strategy") })
            SettingRow(Icons.Rounded.AutoFixHigh, "Otomatik strateji taraması", "Adayları sırayla dener, discord.com açılanı kaydeder", { nav("scan") })
            SettingRow(Icons.Rounded.Language, "Alan adı listesi", if (s.hostMode == HostMode.LIST) "Yalnızca listedeki alan adları (${s.hosts.lines().count { it.isNotBlank() }})" else "Tüm alan adlarına uygula", { nav("hosts") })
        } }
        item { SectionTitle("Tünel") }
        item { YkCard(Modifier.fillMaxWidth()) {
            SettingRow(Icons.Rounded.Apps, "Bölünmüş tünel", when (s.splitMode) { SplitMode.ALL -> "Tüm uygulamalar"; SplitMode.ONLY -> "Yalnızca seçili ${s.apps.size} uygulama"; SplitMode.EXCEPT -> "Seçili ${s.apps.size} uygulama hariç" }, { nav("split") })
            SettingRow(Icons.Rounded.Dns, "DNS", Strategies.dnsOptions.firstOrNull { it.first == s.dns }?.second ?: "Özel: ${s.dns}", { nav("dns") })
            SettingRow(Icons.Rounded.Block, "QUIC'i engelle", "UDP 443 kesilir, uygulamalar DPI aşımının çalıştığı TCP'ye geçer", trailing = { Switch(s.blockQuic, { v -> Prefs.update { it.copy(blockQuic = v) } }) })
            SettingRow(Icons.Rounded.Router, "Yerel ağı hariç tut", "Modem, yazıcı, Chromecast gibi ev ağı cihazlarına doğrudan erişilir",
                trailing = { Switch(s.bypassLan, { v -> Prefs.update { it.copy(bypassLan = v) } }) })
            val tuneInfo by Engine.tuneInfo.collectAsStateWithLifecycle()
            SettingRow(Icons.Rounded.Autorenew, "Otomatik strateji kontrolü",
                (when (s.autoTuneMin) { 0 -> "Kapalı"; 30 -> "30 dakikada bir ve ağ değişince"; else -> "Saatte bir ve ağ değişince" }) +
                    (if (s.autoTuneMin > 0 && tuneInfo.isNotBlank()) " • $tuneInfo" else ""),
                { Prefs.update { it.copy(autoTuneMin = when (it.autoTuneMin) { 60 -> 30; 30 -> 0; else -> 60 }) } })
            SettingRow(Icons.Rounded.DirectionsCar, "Android Auto uyumluluğu", "Android Auto, HiCar, CarLife ve ekran yansıtma uygulamaları tünel dışında kalır ve araca bağlanabilir",
                trailing = { Switch(s.carBypass, { v -> Prefs.update { it.copy(carBypass = v) } }) })
            SettingRow(Icons.Rounded.Public, "IPv6", listOf("Otomatik (ağda varsa tünelle)", "Her zaman tünelle", "Tünelleme")[s.ipv6Mode], { Prefs.update { it.copy(ipv6Mode = (it.ipv6Mode + 1) % 3) } })
        } }
        item { SectionTitle("İstatistik ve performans") }
        item { YkCard(Modifier.fillMaxWidth()) {
            SettingRow(Icons.Rounded.BarChart, "Veri sayacı", "Uygulama başına saatlik/günlük/haftalık/aylık kullanım. Android'in kendi sayaçlarını okur, arka planda ek yük yok.",
                trailing = { Switch(s.usageStats, { v -> Prefs.update { it.copy(usageStats = v) } }) })
            if (s.usageStats && !perm) SettingRow(Icons.Rounded.Lock, "Kullanım erişimi izni", "Veri sayacı için gerekli", { open(vm.repo.permissionIntent()) })
            SettingRow(Icons.Rounded.QueryStats, "Uygulama izleme", "Anlık uygulama hızı ve bağlanılan uç noktalar. Kapatınca motor en hızlı yoldan çalışır.",
                trailing = { Switch(s.monitor, { v -> Prefs.update { it.copy(monitor = v) } }) })
            SettingRow(Icons.Rounded.Speed, "Bildirimde canlı hız", "Yalnızca ekran açıkken, 3 sn'de bir güncellenir",
                trailing = { Switch(s.liveNotif, { v -> Prefs.update { it.copy(liveNotif = v) } }) })
            SettingRow(Icons.Rounded.DeleteSweep, "İzleme geçmişini sil", "Kaydedilen uç noktalar (en fazla 31 gün tutulur)", { confirmClear = true })
        } }
        item { SectionTitle("Arka planda çalışma") }
        item { YkCard(Modifier.fillMaxWidth()) {
            SettingRow(Icons.Rounded.BatteryChargingFull, "Pil optimizasyonundan muaf tut", if (battery) "Muaf — sistem kapatmaz" else "Önerilir: sistem arka planda kapatabilir",
                { if (!open(Intent(AS.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${ctx.packageName}")))) open(Intent(AS.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) },
                trailing = { if (battery) Icon(Icons.Rounded.CheckCircle, null, tint = Teal) })
            SettingRow(Icons.Rounded.VpnLock, "Her zaman açık VPN", "En sağlam yöntem: Android VPN ayarlarında YeniKapı için aç", { open(Intent(AS.ACTION_VPN_SETTINGS)) })
            SettingRow(Icons.Rounded.RestartAlt, "Açılışta sürdür", "Telefon yeniden başlayınca, açık bıraktıysan otomatik başlar",
                trailing = { Switch(s.autostart, { v -> Prefs.update { it.copy(autostart = v) } }) })
            SettingRow(Icons.Rounded.PhonelinkSetup, "Üretici arka plan izni", "Xiaomi/Huawei/Samsung vb.: Otomatik başlatma ve arka plan etkinliğine izin ver",
                { open(Intent(AS.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${ctx.packageName}"))) })
        } }
        item { SectionTitle("Güncelleme") }
        item { UpdateCard(compact = false) }
        item { SectionTitle("Görünüm") }
        item { YkCard(Modifier.fillMaxWidth()) {
            SettingRow(Icons.Rounded.DarkMode, "Tema", listOf("Sistem", "Koyu", "Açık")[s.theme], { Prefs.update { it.copy(theme = (it.theme + 1) % 3) } })
        } }
        item { Text("YeniKapı ${BuildConfig.VERSION_NAME} • byedpi + hev-socks5-tunnel\nGoodbyeDPI-Turkey, SplitWire-Turkey ve SplitCord-Turkey'den esinlenmiştir.",
            fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(8.dp)) }
    }
    if (confirmClear) AlertDialog({ confirmClear = false },
        confirmButton = { TextButton({ vm.clearHistory(); confirmClear = false }) { Text("Sil") } },
        dismissButton = { TextButton({ confirmClear = false }) { Text("Vazgeç") } },
        title = { Text("Geçmiş silinsin mi?") }, text = { Text("Kaydedilen tüm bağlantı ve uç nokta verileri silinir. Bu işlem geri alınamaz.") })
}

@Composable
fun SubPage(title: String, back: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize().imePadding().padding(horizontal = 16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(vertical = 8.dp)) {
            IconButton(back) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Geri") }
            Text(title, fontSize = 20.sp, fontWeight = FontWeight.Bold)
        }
        content()
    }
}

@Composable
fun StrategyScreen(back: () -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    var custom by remember { mutableStateOf(s.customArgs) }
    SubPage("Strateji", back) {
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), contentPadding = PaddingValues(bottom = 24.dp)) {
            item {
                ChoiceRow(!s.useCustom && s.presetId == Strategies.AUTO, "Otomatik (tarama sonucu)", s.autoArgs.ifBlank { "Henüz tarama yapılmadı" }) {
                    Prefs.update { it.copy(presetId = Strategies.AUTO, useCustom = false) }
                }
            }
            items(Strategies.presets) { p ->
                ChoiceRow(!s.useCustom && s.presetId == p.id, p.name, "${p.desc}\n${p.args}") { Prefs.update { it.copy(presetId = p.id, useCustom = false) } }
            }
            item {
                YkCard(Modifier.fillMaxWidth()) {
                    Text("Özel byedpi argümanları", fontWeight = FontWeight.Medium)
                    Spacer(Modifier.height(6.dp))
                    OutlinedTextField(custom, { custom = it }, Modifier.fillMaxWidth(), textStyle = LocalTextStyle.current.copy(fontFamily = FontFamily.Monospace, fontSize = 13.sp),
                        placeholder = { Text("--split 1+s --disorder 3+s") })
                    Spacer(Modifier.height(8.dp))
                    ButtonFlow {
                        Button({ Prefs.update { it.copy(customArgs = custom.trim(), useCustom = custom.isNotBlank()) } }) { Text("Uygula") }
                        if (s.banned.isNotEmpty()) OutlinedButton({ Prefs.update { it.copy(banned = emptySet()) } }) { Text("Yasakları temizle (${s.banned.size})") }
                    }
                }
            }
        }
    }
}

@Composable
private fun ChoiceRow(sel: Boolean, title: String, sub: String, onClick: () -> Unit) {
    Surface(Modifier.fillMaxWidth().clickable(onClick = onClick), shape = MaterialTheme.shapes.large,
        color = if (sel) MaterialTheme.colorScheme.primary.copy(alpha = 0.12f) else MaterialTheme.colorScheme.surfaceContainer) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            RadioButton(sel, onClick)
            Column {
                Text(title, fontWeight = FontWeight.Medium)
                Text(sub, fontSize = 11.sp, fontFamily = FontFamily.Monospace, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
fun ScanScreen(vm: MainViewModel, back: () -> Unit) {
    val st by vm.scan.collectAsStateWithLifecycle()
    SubPage("Strateji taraması", back) {
        Text("Motor geçici olarak durdurulur; her aday byedpi'de açılıp discord.com'a gerçek TLS isteği atılır. İlk çalışan kaydedilir (SplitCord-Turkey yöntemi).",
            fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(10.dp))
        ButtonFlow {
            Button({ vm.autoScan(false) }, enabled = !st.running) { Text("Hızlı tarama") }
            OutlinedButton({ vm.autoScan(true) }, enabled = !st.running) { Text("Tümünü test et") }
            TextButton({ vm.banCurrent() }, enabled = !st.running) { Text("Mevcudu yasakla") }
        }
        Spacer(Modifier.height(10.dp))
        if (st.running || st.finished) {
            LinearProgressIndicator({ if (st.total == 0) 0f else st.step.toFloat() / st.total }, Modifier.fillMaxWidth())
            Spacer(Modifier.height(6.dp))
            Text(when { st.running -> "Deneniyor ${st.step}/${st.total}"; st.result != null -> "Bulundu ve uygulandı: ${st.result}"; else -> "Çalışan strateji bulunamadı. DNS'i değiştirip tekrar dene." },
                fontSize = 13.sp, color = if (!st.running && st.result == null) Rose else Teal)
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp), contentPadding = PaddingValues(vertical = 10.dp)) {
            items(st.log.reversed()) { r ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(if (r.ok) "✓" else "✗", color = if (r.ok) Teal else Rose, fontWeight = FontWeight.Bold, modifier = Modifier.width(22.dp))
                    Column(Modifier.weight(1f)) {
                        Text(r.args, fontSize = 12.sp, fontFamily = FontFamily.Monospace, maxLines = 2)
                        Text(if (r.ok) "${r.ms} ms" else r.detail, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        }
    }
}

@Composable
fun HostsScreen(back: () -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    var text by remember { mutableStateOf(s.hosts) }
    SubPage("Alan adı listesi", back) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Yalnızca listedekilere uygula", Modifier.weight(1f))
            Switch(s.hostMode == HostMode.LIST, { v -> Prefs.update { it.copy(hostMode = if (v) HostMode.LIST else HostMode.ALL) } })
        }
        Text("GoodbyeDPI blacklist mantığı: açıkken DPI aşımı sadece bu alan adlarına (ve alt alan adlarına) uygulanır, diğer siteler hiç etkilenmez.",
            fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(8.dp))
        OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth().weight(1f), textStyle = LocalTextStyle.current.copy(fontFamily = FontFamily.Monospace, fontSize = 13.sp))
        Row(Modifier.padding(vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button({ Prefs.update { it.copy(hosts = text.trim()) } }) { Text("Kaydet") }
            OutlinedButton({ text = Strategies.defaultHosts.joinToString("\n") }) { Text("Varsayılan") }
        }
    }
}

@Composable
fun DnsScreen(back: () -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    var custom by remember { mutableStateOf(if (s.dns.startsWith("doh") || Strategies.dnsOptions.any { it.first == s.dns }) "" else s.dns) }
    var doh by remember { mutableStateOf(s.dohUrl) }
    SubPage("DNS", back) {
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(Strategies.dnsOptions) { (k, v) ->
                ChoiceRow(s.dns == k, v, when (k) { "doh" -> "Google → Cloudflare → OpenDNS → AdGuard → Quad9 sırasıyla"; "doh-custom" -> s.dohUrl; "preset" -> "Ön ayardaki DNS (çoğunlukla Yandex)"; else -> k }) { Prefs.update { it.copy(dns = k) } }
            }
            item {
                YkCard(Modifier.fillMaxWidth()) {
                    OutlinedTextField(doh, { doh = it }, Modifier.fillMaxWidth(), label = { Text("Özel DoH URL") }, singleLine = true)
                    Spacer(Modifier.height(6.dp))
                    OutlinedTextField(custom, { custom = it }, Modifier.fillMaxWidth(), label = { Text("Özel DNS IP") }, singleLine = true)
                    Spacer(Modifier.height(8.dp))
                    ButtonFlow {
                        Button({ if (doh.trim().startsWith("https://")) Prefs.update { it.copy(dohUrl = doh.trim(), dns = "doh-custom") } }, enabled = doh.trim().startsWith("https://")) { Text("DoH URL kullan") }
                        OutlinedButton({ Prefs.update { it.copy(dns = custom.trim()) } }, enabled = isIp(custom.trim())) { Text("DNS IP kullan") }
                    }
                }
            }
        }
    }
}

@Composable
fun SplitScreen(back: () -> Unit) {
    val ctx = LocalContext.current
    val s by Prefs.flow.collectAsStateWithLifecycle()
    var q by remember { mutableStateOf("") }
    var showSys by remember { mutableStateOf(false) }
    var sel by remember { mutableStateOf(Prefs.value.apps) }   // çıkışta tek seferde uygulanır
    val apps by produceState<List<Apps.Installed>?>(null) { value = withContext(Dispatchers.IO) { Apps.installed(ctx) } }
    DisposableEffect(Unit) { onDispose { if (sel != Prefs.value.apps) Prefs.update { it.copy(apps = sel) } } }
    SubPage("Bölünmüş tünel", back) {
        ChipRow(listOf(SplitMode.ALL to "Tümü", SplitMode.ONLY to "Yalnızca seçili", SplitMode.EXCEPT to "Seçili hariç"), s.splitMode) { m -> Prefs.update { it.copy(splitMode = m) } }
        Text(when (s.splitMode) {
            SplitMode.ALL -> "DPI aşımı tüm uygulamalara uygulanır; aşağıdaki liste kullanılmaz."
            SplitMode.ONLY -> "Yalnızca işaretli uygulamalar tünelden geçer (SplitWire varsayılanı)."
            SplitMode.EXCEPT -> "İşaretli uygulamalar tünelden geçmez (ör. bankacılık)."
        }, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 6.dp))
        OutlinedTextField(q, { q = it }, Modifier.fillMaxWidth(), placeholder = { Text("Uygulama ara") }, singleLine = true, leadingIcon = { Icon(Icons.Rounded.Search, null) })
        ButtonFlow(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(showSys, { showSys = it }); Text("Sistem uygulamaları", fontSize = 13.sp) }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("${sel.size} seçili", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                TextButton({ sel = Strategies.defaultApps }) { Text("Varsayılan") }
            }
        }
        val all = apps
        if (all == null) { Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }; return@SubPage }
        val initial = remember { Prefs.value.apps }
        val list = remember(all, q, showSys) {
            all.filter { (showSys || !it.system || it.pkg in initial) && (q.isBlank() || it.label.contains(q, true) || it.pkg.contains(q, true)) }
                .sortedByDescending { it.pkg in initial }
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            items(list, key = { it.pkg }) { a ->
                val on = a.pkg in sel
                Row(Modifier.fillMaxWidth().clickable { sel = if (on) sel - a.pkg else sel + a.pkg }.padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    AppIcon(a.pkg, 32); Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) { Text(a.label, maxLines = 1); Text(a.pkg, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1) }
                    Checkbox(on, null)
                }
            }
        }
    }
}

private fun isIp(s: String): Boolean {
    val v4 = Regex("""^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$""").matchEntire(s)
    if (v4 != null) return v4.groupValues.drop(1).all { it.toInt() <= 255 }
    return s.contains(':') && s.matches(Regex("^[0-9a-fA-F:]+$")) && runCatching { java.net.InetAddress.getByName(s) is java.net.Inet6Address }.getOrDefault(false)
}
