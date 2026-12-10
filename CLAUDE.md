# YeniKapı — geliştirme notları

- Dil: Türkçe (arayüz, yorumlar, commit mesajları).
- Sürüm tek kaynaktan: `VERSION`. Android versionCode = major*10000+minor*100+patch. Sürüm = `vX.Y.Z` etiketi + CHANGELOG girdisi.
- Güncelleme manifesti: `releases/latest/download/latest.json` (scripts/make_latest.py). Alan adlarını değiştirme; eski sürümler bunu okuyor.
- Android imza anahtarı asla depoya girmez (secrets). Anahtar değişirse kurulu uygulamalar güncellenemez.
- Testler: `android/: ./gradlew testDebugUnitTest lintDebug`, `android/app/src/test/native/relay_test.c` (ASan), `windows/: pytest tests`, Windows'ta `--selftest`.
- Windows uygulaması yönetici olarak çalışır; sistem proxy/DNS değişiklikleri `settings.json` içinde yedeklenir ve her kapanışta/açılışta geri yüklenir — bu sözleşmeyi bozma.
