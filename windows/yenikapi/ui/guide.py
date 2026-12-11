"""Uygulama içi kullanma kılavuzu (açılır-kapanır bölümler)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSizePolicy, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .theme import TEAL
from .widgets import label

GUIDE = [
    ("ℹ", "YeniKapı nedir?", False, [
        "İnternet sağlayıcının uyguladığı engellemeleri (DPI) aşarak Discord gibi erişilemeyen sitelere ve uygulamalara ulaşmanı sağlar.",
        "VPN değildir: trafiğin başka bir ülkeden geçmez, hızın düşmez.",
    ]),
    ("🚀", "İlk kullanım (1 dakika)", True, [
        "Kalkan sayfasındaki büyük düğmeye tıkla.",
        "\"Strateji taraması\" > Hızlı tarama. Sana en uygun ayar bulunur ve kaydedilir.",
        "Discord'u veya açılmayan siteyi dene. Hepsi bu kadar.",
    ]),
    ("🔄", "Otomatik strateji kontrolü", False, [
        "Koruma açıkken saatte bir (isterseniz 30 dakikada bir) ve ağ değiştiğinde stratejiler arka planda denenir.",
        "Çalışanlar arasında en hızlı ve sorunsuz olanı seçilir; açık bağlantılarınız kesilmez.",
        "Mevcut strateji çalışmıyorsa hemen, yalnızca daha yavaşsa bilgisayarı kullanmadığınız bir anda geçilir.",
        "Strateji seçimi \"Otomatik\" iken uygulanır. Sıklığı Ayarlar > DPI aşımı > \"Otomatik kontrol\" bölümünden değiştirebilir ya da kapatabilirsiniz.",
    ]),
    ("⏱", "Hız testi", False, [
        "Kalkan sayfasında, büyük düğmenin altındaki kartta Speedtest ya da Fast.com'u seç ve \"Testi başlat\"a tıkla.",
        "Yaklaşık 25 saniye sürer: gecikme, indirme ve yükleme ölçülür; sonuç aynı kartta görünür.",
        "Test süresince diğer uygulamaların interneti Windows Güvenlik Duvarı ile bekletilir; test bitince (program kapansa bile bir sonraki açılışta) eski haline döner.",
    ]),
    ("⚙", "GoodbyeDPI mi, ByeDPI mi?", False, [
        "GoodbyeDPI (önerilen): tüm bilgisayarı kapsar; Discord uygulaması, oyunlar ve tarayıcılar dahil.",
        "ByeDPI: yalnızca tarayıcılar ve sistem proxy'sini kullanan uygulamalar. GoodbyeDPI antivirüs yüzünden çalışmazsa bunu dene.",
        "Seçim Ayarlar > Motor'dan yapılır; değişiklik anında uygulanır.",
    ]),
    ("🛠", "Bir site hâlâ açılmıyorsa", True, [
        "Strateji taramasını yeniden çalıştır.",
        "Çalışmayan ayarı Ayarlar > \"Mevcut stratejiyi yasakla\" ile ele; tarama bir sonrakini dener.",
        "Ayarlar > DNS \"Şifreli DNS – DoH (önerilen)\" olsun. İnternet sağlayıcıları 53. porttaki DNS'e müdahale ederek siteyi yanlış adrese yönlendirebilir.",
        "Discord'da yazı çalışıyor ama sesli kanala bağlanmıyorsa Ayarlar > \"Discord sesli kanal desteği (UDP)\" açık olsun.",
        "Tarayıcıyı tamamen kapatıp yeniden aç.",
        "Kaspersky veya ESET kuruluysa GoodbyeDPI'ı engelleyebilir; ByeDPI'a geç ya da antivirüsü değiştir.",
    ]),
    ("⚠", "\"Çakışabilecek programlar\" uyarısı", False, [
        "SplitWire, GoodbyeDPI hizmeti veya zapret aynı anda çalışırsa birbirini bozar.",
        "Kalkan sayfasındaki \"Durdur\" ile kapat ya da o programları kaldır.",
    ]),
    ("🖥", "Arka planda çalışma", False, [
        "Pencereyi kapatmak uygulamayı kapatmaz; saatin yanındaki simgede çalışmaya devam eder.",
        "Tamamen kapatmak için simgeye sağ tıkla > Çıkış.",
        "\"Windows açılınca başlat\" açıksa oturum açtığında kendiliğinden başlar, onay sormaz.",
        "Kapanırken değiştirdiği proxy/DNS ayarlarını her zaman eski haline getirir.",
    ]),
    ("🛡", "Güvenlik duvarı", True, [
        "Güvenlik duvarı sayfası > \"Uygulama engelle…\" ile bir programın internetini tamamen kes.",
        "\"Adres engelle…\" ile bir siteyi ya da IP'yi tüm programlar için engelle.",
        "Bağlantılar sayfasında bir satıra sağ tıkla: adresi herkes için ya da yalnızca o program için engelle.",
        "Kurallar Windows Güvenlik Duvarı'na eklenir ve YeniKapı kapalıyken de geçerlidir. Kaldırmak için listedeki \"Kaldır\"a bas.",
    ]),
    ("📊", "Veri kullanımı ve bağlantılar", False, [
        "Uygulamalar: hangi program ne kadar veri kullandı (anlık, saatlik, günlük, haftalık, aylık). Bir satıra tıklayınca grafiği ve bağlandığı adresler görünür.",
        "Bağlantılar: şu an açık bağlantılar ve son 24 saat; çift tıklayınca adres kopyalanır.",
        "İstemezsen Ayarlar'dan Veri sayacı ve Uygulama izleme'yi kapat; program daha da hafif çalışır.",
    ]),
    ("⬆", "Güncellemeler", False, [
        "Kurulum sürümü yeni sürümü GitHub'dan kendisi indirir, doğrular ve sessizce kurar.",
        "Taşınabilir sürümde yeni sürüm bildirilir; indirme sayfası açılır.",
    ]),
    ("❓", "Sık sorulanlar", False, [
        "İnternetim yavaşlar mı? Hayır; trafik doğrudan gider.",
        "Neden yönetici izni istiyor? GoodbyeDPI sürücüsü ve trafik izleme yönetici yetkisi gerektirir.",
        "Kaldırırsam ayarlarım bozulur mu? Hayır; kaldırırken proxy/DNS ayarları ve otomatik başlatma temizlenir.",
        "Verilerim bir yere gönderiliyor mu? Hayır; istatistikler yalnızca bilgisayarında tutulur.",
    ]),
]


class Section(QFrame):
    def __init__(self, icon, title, numbered, steps, open_=False):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.head = QPushButton(f"{icon}   {title}")
        self.head.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.head.setCursor(Qt.PointingHandCursor)
        self.head.setStyleSheet("QPushButton{background:transparent;border:none;text-align:left;font-weight:600;padding:4px 0;}")
        f = self.head.font(); f.setPointSizeF(f.pointSizeF() * 1.12); self.head.setFont(f)
        self.head.clicked.connect(self.toggle)
        lay.addWidget(self.head)
        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(4, 4, 0, 4)
        bl.setSpacing(8)
        for i, t in enumerate(steps, 1):
            row = QHBoxLayout()
            n = QLabel(str(i) if numbered else "•")
            n.setStyleSheet(f"color:{TEAL};font-weight:700;")
            n.setMinimumWidth(n.fontMetrics().horizontalAdvance("00") + 4)
            n.setAlignment(Qt.AlignTop)
            row.addWidget(n)
            row.addWidget(label(t, "sub", True), 1)
            bl.addLayout(row)
        lay.addWidget(self.body)
        self.body.setVisible(open_)

    def toggle(self):
        self.body.setVisible(not self.body.isVisible())


def _read_changelog() -> str:
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
    for p in (base / "CHANGELOG.md", Path(__file__).resolve().parents[3] / "CHANGELOG.md"):
        try:
            return p.read_text(encoding="utf-8")
        except OSError:
            continue
    return ""


def changelog_lines(md: str, limit: int = 6) -> list[str]:
    """CHANGELOG.md -> "Sürüm 0.5.0 — madde" satırları (en yeni önce, son 6 sürüm)."""
    out, ver, n = [], None, 0
    for line in md.splitlines():
        t = line.strip()
        if t.startswith("## "):
            ver = t[3:].strip()
            n += 1
            if n > limit:
                break
        elif t.startswith("- ") and ver:
            from .whatsnew import for_platform
            it = for_platform(t[2:].strip())
            if it:
                out.append(f"Sürüm {ver} — {it}")
    return out


class GuidePage(QWidget):
    def __init__(self, ctl):
        super().__init__()
        from .pages import scroll
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        inner = QWidget()
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(10)
        root.addWidget(label("Kullanma kılavuzu", "h1"))
        root.addWidget(label("Başlıklara tıklayarak açıp kapatabilirsin.", "sub"))
        for i, (ic, t, num, steps) in enumerate(GUIDE):
            root.addWidget(Section(ic, t, num, steps, open_=(i == 1)))
        news = changelog_lines(_read_changelog())
        if news:
            root.addWidget(Section("✨", "Yenilikler", False, news, open_=False))
        root.addStretch()
        outer.addWidget(scroll(inner))

    def refresh(self):
        pass
