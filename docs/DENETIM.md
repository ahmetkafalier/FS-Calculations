# Sistem denetimi (2026-12-24, K-026)

Bütün katmanlar gözden geçirildi: çekirdek, mekanizma çözücüsü, API, arayüz, rapor, testler ve dokümanlar.
Amaç, sistemi yeniden yazmak değildi; doğrulanmış çekirdek korunarak yapısal açıklar kapatıldı.

## Ölçümler

| Ölçüt | Değer |
| --- | --- |
| Python testleri | hepsi geçiyor; kapsam modül başına %84–100 (`cli` %84, `mbs.model` %86, geri kalanı %87 üstü) |
| Arayüz testleri | 24 (vitest) |
| Statik denetim | ruff, mypy (49 dosya) temiz; `tsc -b` temiz |
| API gecikmesi (FS07C, yerel) | görünümler 0,02–0,2 s; rapor ≈ 10 s (4 parametre taraması) |
| Arayüz paketi | ana 425 kB; 3B (three.js) 579 kB ve sonuçlar (KaTeX) 266 kB tembel yükleniyor |

## Bulgular ve durum

| # | Bulgu | Etki | Durum |
| --- | --- | --- | --- |
| 1 | "Yer tutucu sertlik ekle" yay-damper sertliğini VEP'in hesapladığı yay sertliğinden **sayı olarak** kopyalıyordu. Mekanizma kaydedildikten sonra sürüş frekansı ya da hareket oranı değişince esneklik analizi eski yay sertliğiyle çalışıyordu | yanlış sonuç, sessiz | **Düzeltildi**: `Stiffness.axial_ref`; değer her analizde güncel çıktıdan okunur, fark mesajla yazılır; elle girilen değer bağı koparır |
| 2 | Kayıtlı mekanizma, sonradan değişen şablonla (ör. pushrod bağlantısı `upright` → `lower_arm`) karşılaştırılmıyordu. Mekanizma sayfası eski topolojiyle, gereksinimler yeni topolojiyle hesap yapıyordu | çelişen sonuç, sessiz | **Düzeltildi**: `template_drift`; Mekanizma sayfasında uyarı bandı ve alan alan fark (`part_i: upright → lower_arm`), raporda da yazılır |
| 3 | Mekanizma sonuçları (serbestlik, esneklik) raporda yoktu | izlenebilirlik | **Düzeltildi**: raporda "Köşe mekanizmaları" bölümü |
| 4 | Parametre, modül, çıktı, gereksinim ve gate arasındaki ilişkiler sayfalara dağınıktı; "bu parametre neyi etkiliyor, bu gereksinim neye bakıyor" sorusunun tek cevabı yoktu | kullanılabilirlik | **Eklendi**: Bknz dizini ve paneli, Ctrl+K arama (K-026) |
| 5 | `MIMARI.md` Faz 1'de kalmıştı (mekanizma, gate, öneri motoru, rapor, kimlik doğrulama yoktu) | doküman | **Güncellendi** |
| 6 | İki kinematik çekirdek var: yerleşik köşe çözücüsü (Gate VD'ye karşı doğrulanmış, analitik, hızlı) ve joint çözücüsü (genel) | bakım | **Bilinçli korundu** (K-026 m. 4). Öneri motoru ve taramalar binlerce köşe çözümü ister; joint çözücüsü sayısal Jacobian'la ~100 kat yavaş. Şablonda ikisi 1e-10 içinde eşit (CI testi); sapma artık bulgu 2 ile görünür |
| 7 | 299 çıktının 102'sinin açıklaması kısa ya da boş ("yayda", "") | okunabilirlik | **Açık**. Bknz ve aramada çıktı kimliği başlık olarak kullanılıyor; çıktı adları ayrı bir metin işi |
| 8 | `vep_api/app.py` (≈ 920 satır) ve `Mechanism.tsx` (≈ 1 380 satır) tek dosyada büyüyor | bakım | **Açık**. Davranış riski yok; router ve bileşen dosyalarına bölünmesi sonraki temizlik işi |
| 9 | Arayüzde ESLint kurulu ama yapılandırması yok; denetim yalnız `tsc` ile | kod kalitesi | **Açık** |
| 10 | Mekanizma tanımı gate kilitlerine bağlı değil (V9 kilitliyken de joint/sertlik değişebilir) | süreç | **Açık**, bilinçli: sertlik verisi gate'ten bağımsız gelişiyor. Her değişiklik revizyona yazılıyor |
| 11 | Rapor ≈ 10 s | bekleme | kabul edildi; süre parametre taramalarından |
