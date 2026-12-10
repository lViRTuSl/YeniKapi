# Değişiklikler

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
