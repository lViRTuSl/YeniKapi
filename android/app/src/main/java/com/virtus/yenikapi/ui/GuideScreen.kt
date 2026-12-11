package com.virtus.yenikapi.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private data class GuideSection(val icon: ImageVector, val title: String, val steps: List<String>)

private val guide = listOf(
    GuideSection(Icons.Rounded.Info, "YeniKapı nedir?", listOf(
        "İnternet sağlayıcının uyguladığı engellemeleri (DPI) aşarak Discord gibi erişilemeyen sitelere ve uygulamalara ulaşmanı sağlar.",
        "VPN değildir: trafiğin başka bir ülkeden geçmez, hızın düşmez. Android bu özelliği VPN altyapısıyla çalıştırdığı için durum çubuğunda anahtar simgesi görürsün.",
    )),
    GuideSection(Icons.Rounded.RocketLaunch, "İlk kullanım (1 dakika)", listOf(
        "Kalkan ekranındaki büyük düğmeye dokun.",
        "Android \"bağlantı isteği\" sorarsa Tamam'a bas. Bu yalnızca bir kez sorulur.",
        "\"Otomatik bul\" kartına dokunup Hızlı tarama'yı başlat. Sana en uygun ayar bulunur ve kaydedilir.",
        "Discord'u veya açılmayan siteyi dene. Hepsi bu kadar.",
    )),
    GuideSection(Icons.Rounded.Build, "Bir site hâlâ açılmıyorsa", listOf(
        "Strateji taramasını yeniden çalıştır.",
        "Çalışmayan ayarı \"Mevcudu yasakla\" ile ele; tarama bir sonrakini dener.",
        "Ayarlar > DNS'ten başka bir sağlayıcı seç (önerilen: Şifreli DNS).",
        "Ayarlar > \"QUIC'i engelle\" açık olsun.",
        "Tarayıcıyı tamamen kapatıp yeniden aç.",
    )),
    GuideSection(Icons.Rounded.Autorenew, "Otomatik strateji kontrolü", listOf(
        "Kalkan açıkken saatte bir (isterseniz 30 dakikada bir) ve Wi‑Fi ile mobil veri arasında geçiş yaptığınızda stratejiler arka planda denenir.",
        "Çalışanlar arasında en hızlı ve sorunsuz olanı seçilir; deneme sırasında bağlantınız kesilmez ve yavaşlamaz.",
        "Mevcut strateji çalışmıyorsa hemen, yalnızca daha yavaşsa telefon boştayken geçilir.",
        "Strateji seçimi \"Otomatik\" iken uygulanır. Ayarlar > \"Otomatik strateji kontrolü\" ile sıklığı değiştirebilir ya da kapatabilirsiniz.",
    )),
    GuideSection(Icons.Rounded.DirectionsCar, "Android Auto ve araç bağlantısı", listOf(
        "Android Auto, HiCar, CarLife ve ekran yansıtma uygulamaları Kalkan açıkken de araca bağlanır.",
        "Bağlantı kurulamıyorsa Ayarlar > \"Android Auto uyumluluğu\"nun açık olduğundan emin olun.",
        "Bu uygulamalar internete Kalkan olmadan çıkar; Duvar'da kural verdiğiniz uygulamalar bundan etkilenmez.",
    )),
    GuideSection(Icons.Rounded.Speed, "Hız testi", listOf(
        "Ana ekranda, büyük düğmenin altındaki kartta Speedtest ya da Fast.com'u seç ve \"Testi başlat\"a dokun.",
        "Yaklaşık 25 saniye sürer: gecikme, indirme ve yükleme ölçülür; sonuç aynı kartta görünür.",
        "Kalkan açıksa test süresince diğer uygulamaların interneti bekletilir, test bitince kendiliğinden devam eder.",
    )),
    GuideSection(Icons.Rounded.Apps, "Yalnızca bazı uygulamalar için kullanmak", listOf(
        "Ayarlar > Bölünmüş tünel.",
        "\"Yalnızca seçili\": sadece işaretlediğin uygulamalar (ör. Discord, tarayıcı) etkilenir.",
        "\"Seçili hariç\": işaretlediklerin (ör. bankacılık) hiç etkilenmez.",
        "Değişiklik ekrandan çıkınca kendiliğinden uygulanır.",
    )),
    GuideSection(Icons.Rounded.Security, "Güvenlik duvarı (internet erişimi)", listOf(
        "Duvar sekmesini aç. Her uygulamanın yanında Wi‑Fi ve mobil simgesi var: yeşil = izinli, kırmızı = engelli.",
        "Simgeye dokunarak o ağda uygulamanın internetini kes veya aç. Ağ değişince kurallar kendiliğinden uygulanır.",
        "Belirli bir adresi engellemek için Bağlantı sekmesinde adrese dokun > Engelle: yalnızca o uygulama ya da tüm uygulamalar için.",
        "Kurallar YeniKapı açıkken çalışır; engellenen bağlantı anında kesilir.",
    )),
    GuideSection(Icons.Rounded.BatteryChargingFull, "Arka planda kesintisiz çalışma", listOf(
        "Ana ekrandaki \"Muaf tut\" ile pil optimizasyonunu kapat.",
        "Ayarlar > Her zaman açık VPN > YeniKapı'yı seç: en sağlam yöntem budur.",
        "Xiaomi, Huawei, Samsung gibi cihazlarda Ayarlar > Üretici arka plan izni'nden otomatik başlatmaya izin ver.",
        "YeniKapı yalnızca sen kapattığında durur; telefon yeniden başlasa da kaldığı yerden devam eder.",
    )),
    GuideSection(Icons.Rounded.DataUsage, "Veri kullanımı ve bağlantılar", listOf(
        "Kullanım sekmesi: hangi uygulama ne kadar veri kullandı (anlık, saatlik, günlük, haftalık, aylık).",
        "Bir uygulamaya dokun: grafiğini ve bağlandığı adresleri gör.",
        "Bağlantı sekmesi: şu an açık bağlantılar ve son 24 saat. Bir adrese dokunup kopyalayabilir veya listeye ekleyebilirsin.",
        "İlk seferde \"Kullanım erişimi\" izni istenir.",
        "İstemezsen Ayarlar'dan Veri sayacı ve Uygulama izleme'yi kapat; uygulama daha da hafif çalışır.",
    )),
    GuideSection(Icons.Rounded.Widgets, "Widget ve hızlı ayar", listOf(
        "Ana ekranda boş bir yere basılı tut > Widget'lar > YeniKapı.",
        "Küçük widget: tek dokunuşla aç/kapat. Geniş widget: durum ve bugünkü kullanım.",
        "Bildirim panelini aşağı çek > kalem simgesi > YeniKapı kutucuğunu ekle.",
    )),
    GuideSection(Icons.Rounded.SystemUpdate, "Güncellemeler", listOf(
        "YeniKapı yeni sürümü GitHub'dan kendisi denetler ve doğrulayarak kurar.",
        "İlk güncellemede \"Bilinmeyen uygulamaları yükleme\" izni istenir.",
        "Ayarlar > Güncelleme'den elle de denetleyebilirsin.",
    )),
    GuideSection(Icons.Rounded.HelpOutline, "Sık sorulanlar", listOf(
        "İnternetim yavaşlar mı? Hayır; trafik doğrudan gider.",
        "Başka bir VPN ile birlikte çalışır mı? Hayır; Android aynı anda tek VPN'e izin verir. Diğeri açılınca YeniKapı durur ve haber verir.",
        "Pil tüketir mi? Çok az; trafik yokken hiçbir bileşen çalışmaz.",
        "Verilerim bir yere gönderiliyor mu? Hayır; istatistikler yalnızca telefonunda tutulur.",
    )),
)

/** CHANGELOG.md -> "Sürüm 0.5.0 — madde" satırları (en yeni önce, son 6 sürüm). */
internal fun changelogLines(md: String): List<String> {
    val out = mutableListOf<String>(); var ver: String? = null; var n = 0
    for (line in md.lines()) {
        val l = line.trim()
        if (l.startsWith("## ")) { ver = l.removePrefix("## ").trim(); if (++n > 6) break }
        else if (l.startsWith("- ") && ver != null) com.virtus.yenikapi.core.WhatsNew.forPlatform(l.removePrefix("- ").trim())?.let { out += "Sürüm $ver — $it" }
    }
    return out
}

@Composable
fun GuideScreen(back: () -> Unit) {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val sections = remember {
        val notes = runCatching { ctx.assets.open("CHANGELOG.md").use { it.readBytes().decodeToString() } }.getOrDefault("")
        val news = changelogLines(notes)
        if (news.isEmpty()) guide else guide + GuideSection(Icons.Rounded.NewReleases, "Yenilikler", news)
    }
    var open by rememberSaveable { mutableIntStateOf(1) }
    Column(Modifier.fillMaxSize()) {
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(horizontal = 8.dp, vertical = 8.dp)) {
            IconButton(back) { Icon(Icons.AutoMirrored.Rounded.ArrowBack, "Geri") }
            Text("Kullanma kılavuzu", fontSize = 20.sp, fontWeight = FontWeight.Bold)
        }
        LazyColumn(contentPadding = PaddingValues(16.dp, 0.dp, 16.dp, 24.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            itemsIndexed(sections) { i, g ->
                val expanded = open == i
                val rot by animateFloatAsState(if (expanded) 180f else 0f, label = "r")
                Surface({ open = if (expanded) -1 else i }, Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.extraLarge,
                    color = MaterialTheme.colorScheme.surfaceContainer) {
                    Column(Modifier.padding(16.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Surface(shape = MaterialTheme.shapes.medium, color = Teal.copy(alpha = 0.14f)) {
                                Icon(g.icon, null, Modifier.padding(8.dp).size(22.dp), tint = Teal)
                            }
                            Spacer(Modifier.width(12.dp))
                            Text(g.title, Modifier.weight(1f), fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
                            Icon(Icons.Rounded.ExpandMore, null, Modifier.rotate(rot))
                        }
                        AnimatedVisibility(expanded) {
                            Column(Modifier.padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                val numbered = g.steps.size > 2 && i in 1..8
                                g.steps.forEachIndexed { n, t ->
                                    Row {
                                        Text(if (numbered) "${n + 1}" else "•", Modifier.width(22.dp), color = Teal, fontWeight = FontWeight.Bold)
                                        Text(t, fontSize = 14.sp, color = MaterialTheme.colorScheme.onSurfaceVariant, lineHeight = 20.sp)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
