<p align="center"><img src="windows/packaging/yenikapi.ico" width="96"></p>

# YeniKapı

Türkiye'deki DPI (Derin Paket İnceleme) kısıtlamalarını aşmak için **Android** ve **Windows** uygulaması.
[GoodbyeDPI-Turkey](https://github.com/cagritaskn/GoodbyeDPI-Turkey), [SplitWire-Turkey](https://github.com/cagritaskn/SplitWire-Turkey) ve [SplitCord-Turkey](https://github.com/cagritaskn/SplitCord-Turkey)'den esinlenmiştir. VPN değildir; trafiğin sunucu tarafı değişmez, hız kaybı olmaz.

## İndir
**[Son sürüm →](https://github.com/lViRTuSl/YeniKapi/releases/latest)**

| | Dosya | Not |
|---|---|---|
| Android 10+ | `YeniKapi-x.y.z.apk` | Root gerekmez |
| Windows 10/11 x64 | `YeniKapi-Setup-x.y.z.exe` | Önerilen; kendini güncelleyebilir |
| Windows taşınabilir | `YeniKapi-Windows-x.y.z-portable.zip` | Güncellemeleri bildirir, elle kurulur |

Her iki uygulama da GitHub'daki son sürümü denetler, dosyanın SHA-256 özetini (Android'de ayrıca imza sertifikasını) doğrulayıp kendini günceller.

## Özellikler
**Ortak:** tek dokunuşla aç/kapa • otomatik strateji taraması (discord.com'a gerçek bağlantıyla) ve "mevcut stratejiyi yasakla" • GoodbyeDPI-Turkey/SplitWire/SplitCord ön ayarları • alan adı listesi • uygulama başına kullanım (anlık/saatlik/günlük/haftalık/aylık) • uygulamaların bağlandığı uç noktalar ve alan adları • veri sayacı ve izleme ayrı ayrı kapatılabilir • otomatik güncelleme

**Android:** VpnService + byedpi + hev-socks5-tunnel (C aktarım katmanı) • şifreli DNS (DoH) • QUIC engelleme • bölünmüş tünel (uygulama seç) • 2 widget + hızlı ayar kutucuğu • kullanıcı kapatmadıkça arka planda çalışır

**Windows:** GoodbyeDPI (WinDivert, tüm sistem) veya ByeDPI (PAC ile tarayıcılar/proxy kullanan uygulamalar) • DNS yönlendirme • ETW ile süreç başına trafik ve DNS adları • tepside çalışır, Windows açılışında UAC sormadan başlar • kapanırken sistem ayarlarını (proxy/DNS) geri yükler

## Depo yapısı
```
VERSION                 tek sürüm kaynağı (ör. 0.3.0)
CHANGELOG.md            sürüm notları (güncelleme ekranında gösterilir)
android/                Android uygulaması (Kotlin, Compose, C/JNI)
windows/                Windows uygulaması (Python 3.12, PySide6)
scripts/make_latest.py  latest.json (güncelleme manifesti) üretir
.github/workflows/      derleme, testler ve sürüm yayınlama
```

## Geliştirme
```bash
git clone --recursive https://github.com/lViRTuSl/YeniKapi
# Android (JDK 17, NDK 27.2)
cd android && ./gradlew testDebugUnitTest assembleDebug
# Windows
cd windows && pip install -r requirements-build.txt && python -m pytest tests && python -m yenikapi
```

## Sürüm yayınlama
1. `VERSION` ve `CHANGELOG.md` güncellenip `main`'e gönderilir.
2. **Actions → Derle ve yayınla → Run workflow → "Sürümü yayınla" işaretli → Run** (ya da `git tag vX.Y.Z && git push --tags`).
   Actions her şeyi derler, test eder, `vX.Y.Z` etiketini ve sürümü oluşturur; uygulamalar `latest.json` üzerinden güncellenir.

Android imzası için depo ayarlarında (**Settings → Secrets and variables → Actions**) şu secret'lar bulunmalıdır:
`ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.
İmza anahtarı değişirse kurulu uygulamalar güncellenemez; anahtarı güvenli yerde yedekleyin.

## Lisans
MIT. Kullanılan bileşenler: [byedpi](https://github.com/hufrea/byedpi) (MIT), [hev-socks5-tunnel](https://github.com/heiher/hev-socks5-tunnel) (MIT), [GoodbyeDPI](https://github.com/ValdikSS/GoodbyeDPI) (Apache-2.0), [WinDivert](https://github.com/basil00/WinDivert) (LGPL-3.0), [PySide6](https://doc.qt.io/qtforpython/) (LGPL-3.0).
