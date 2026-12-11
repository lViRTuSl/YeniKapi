# YeniKapı — geliştirme notları

- Dil: Türkçe (arayüz, yorumlar, commit mesajları).
- Her sürümde (sormadan): `CHANGELOG.md`'ye son kullanıcı için kısa, profesyonel, teknik ayrıntısız Türkçe girdi yaz (uygulamada Kılavuz > Yenilikler ve güncelleme notu olarak görünür); gerekiyorsa iki platformun kullanma kılavuzunu (`GuideScreen.kt`, `windows/yenikapi/ui/guide.py`) güncelle. Geliştirici ayrıntıları commit mesajına. Yalnızca tek platformu ilgilendiren maddeye `Windows:` / `Android:` öneki koy (diğer platformda gizlenir). Güncellemeden sonraki ilk açılışta yenilikler penceresi bu dosyadan beslenir.
- Sürüm tek kaynaktan: `VERSION`. Android versionCode = major*10000+minor*100+patch. Sürüm = `vX.Y.Z` etiketi + CHANGELOG girdisi.
- Güncelleme manifesti: `releases/latest/download/latest.json` (scripts/make_latest.py). Alan adlarını değiştirme; eski sürümler bunu okuyor.
- Android imza anahtarı asla depoya girmez (secrets). Anahtar değişirse kurulu uygulamalar güncellenemez.
- Testler: `android/: ./gradlew testDebugUnitTest lintDebug`, `android/app/src/test/native/relay_test.c` (ASan), `windows/: pytest tests`, Windows'ta `--selftest`.
- Windows uygulaması yönetici olarak çalışır; sistem proxy/DNS değişiklikleri `settings.json` içinde yedeklenir ve her kapanışta/açılışta geri yüklenir — bu sözleşmeyi bozma.
