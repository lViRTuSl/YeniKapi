# Değişiklikler

## 0.5.0
- Hız testi (Android + Windows): ana ekranda büyük düğmenin altında küçük kart. Speedtest (Ookla sunucuları) veya Fast.com seçilir; gecikme, titreşim, indirme, yükleme, sunucu, internet sağlayıcısı, IP ve kullanılan veri aynı kartta gösterilir. Ayrı pencere açılmaz.
- Test süresince diğer uygulamaların interneti geçici olarak bekletilir: Android'de Kalkan açıkken VPN'deki uygulamalar (DNS hariç), Windows'ta güvenlik duvarında giden trafik varsayılanı geçici olarak engellenir ve yalnızca YeniKapı'ya izin verilir. Ayarlar yedeklenir; test bitince, program kapanırken ya da çökme sonrası açılışta geri yüklenir.

## 0.4.4
- Windows: Discord sesli kanal desteği. GoodbyeDPI/ByeDPI UDP'ye dokunmadığı için yanında yalnızca Discord/STUN ses paketlerini işleyen bir zapret (winws) eşlik süreci çalışır. Ayarlar > "Discord sesli kanal desteği (UDP)" ile kapatılabilir.
- CI: Robolectric dosyaları önbellekli ve yeniden denemeli indiriliyor; ağ kaynaklı geçici hatalar yayını durdurmuyor.

## 0.4.3
- Windows: 0.4.2'de GoodbyeDPI + Şifreli DNS ile alan adlarının çözülememesi giderildi (WinDivert DNS'i yerel sunucuya yönlendiremiyor). Artık Windows DNS'i doğrudan yerel şifreli DNS sunucusuna ayarlanıyor; olmazsa Yandex 1253'e düşülüyor
- Strateji taraması GoodbyeDPI-Turkey'nin kanıtlanmış DNS yolunu (Yandex 1253) kullanıyor

## 0.4.2
- Windows: Discord masaüstü uygulamasının bağlanamaması giderildi. Sebep: İnternet sağlayıcıları 53. porttaki DNS sorgularına müdahale ederek discord.com'u yanlış adrese yönlendiriyordu
- Windows: yeni varsayılan "Şifreli DNS (DoH)" — yerel DNS sunucusu sorguları şifreli çözer; Yandex 1253 ve AdGuard 5353 özel port seçenekleri
- Windows: motor açılıp kapanırken DNS önbelleği temizleniyor; strateji taraması artık gerçek uygulamaların yolunu (sistem DNS'i) test ediyor
- Eski DNS ayarı (port 53) kullananlar otomatik olarak şifreli DNS'e geçirilir

## 0.4.1
- Yazı ve düğmeler her ekran boyutuna ve yazı ölçeğine uyuyor: uzun yazılar küçülerek tek satıra sığıyor, düğme satırları sığmayınca alt satıra geçiyor, sayfalar yana taşmıyor
- Windows: Windows'un "metni büyüt" ayarına uyuyor; seçili düğmelerde yazı kırpılması giderildi; dar pencerede Kalkan sayfası alt alta diziliyor
- Windows: kullanım verileri sayfayı açınca anında görünüyor; izleme başlatılamazsa nedeni gösteriliyor
- Android: alt menüde kısa sekme adları (Kullanım, Bağlantı)
- Windows: kurulumun sonunda "YeniKapı'yı başlat" seçildiğinde çıkan "yükseltme gerekiyor (740)" hatası giderildi

## 0.4.0
- Güvenlik duvarı (NetGuard tarzı): Android'de her uygulama için Wi‑Fi / mobil veri izni, adres (alan adı/IP) engelleme; engellenen bağlantı anında kesilir
- Windows: Güvenlik duvarı sayfası; uygulama, adres ya da uygulama+adres engelleme; Bağlantılar ve Uygulamalar'da sağ tık ile engelleme
- Kılavuza güvenlik duvarı bölümü

## 0.3.1
- Uygulama içi kullanma kılavuzu (Android: Kalkan ekranındaki ? simgesi ve Ayarlar; Windows: Kılavuz sayfası)

## 0.3.0
- Windows sürümü: GoodbyeDPI / ByeDPI motorları, strateji taraması, uygulama başına kullanım ve uç noktalar, tepsi, otomatik başlatma
- Android ve Windows GitHub'dan kendini güncelliyor (SHA-256 ve imza doğrulamalı)
- Android: güncelleme sonrası motor kaldığı yerden devam ediyor
- Proje GitHub'a taşındı; derleme ve sürümler GitHub Actions ile
