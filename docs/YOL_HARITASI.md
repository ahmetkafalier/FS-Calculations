# Yol haritası

Bir faz, önceki fazın veri ve hesap altyapısı kararlı olmadan başlamaz. Süre tahminleri tek geliştirici + AI
desteği varsayımıyla kabadır.

| Faz | Hedef | Çıktı | Bitme ölçütü |
| --- | --- | --- | --- |
| **1** ✅ | Veri motoru ve hesap altyapısı | birimler, parametre kaydı, proje/senaryo/revizyon, modül standardı, DAG, run kayıtları, MF 6.1, 4 pilot modül, API, CLI | bu depo |
| **1b** ✅ | Gate VD'nin kalan VD hesaplarını taşı (yay/ARB/sönüm, şasi, aero, fren, hidrolik, frenle giriş; 1c: direksiyon V6–V8, kütle bütçesi, güç aktarma, restriktör, hızlanma, dayanıklılık) | yay/ARB/damper, direksiyon (V6–V8), aero denge, fren dağılımı ve donanım, güç aktarma ve 75 m; frenle giriş dengesi | her modül Gate VD regresyonu + el hesabı; katalog Gate VD girdilerini kapsar |
| **1d** ✅ | Gereksinim sistemi | Gate VD kontrollerinden 66 gereksinim, dayanak türleri, `vep check`, API | durumlar Gate VD ile 4 vakada aynı |
| **2a** ✅ | Arayüz çekirdeği | genel bakış ve gate matrisi, gereksinimler, parametre düzenleme (tek revizyon, zorunlu sebep), hesap sonuçları, revizyonlar, önizleme modu, `vep serve` | FS07C arayüzden açılıp değiştirilip analiz edilebiliyor |
| **2b** ✅ | Arayüz devamı | ✅ senaryo oluşturma ve karşılaştırma, ✅ öneri motoru (çözüm önerisi, etki analizi), ✅ rapor (HTML → PDF), ✅ arayüzden proje yönetimi (oluşturma, Gate VD içe aktarma, lastik dosyası, yer tutucu, girilmemiş parametre girişi); ✅ gate akışı ve kilitler (Gate VD kuralları, kilitli değer için onay, revizyonda kilit kaydı) | — |
| **2** | Arayüz (ilk plan) | React + TS + Tailwind + shadcn; proje, parametre formları (kaynak ve doğrulama rozetleriyle), analiz sonuçları, senaryo karşılaştırma, revizyon geçmişi, rehberli mühendislik modu | ölçüt: kullanıcı FS07C'yi arayüzden açıp değiştirip analiz edebiliyor |
| **3a/3b** ✅ | Sert noktalar | sert nokta vektörleri, ön köşe kinematiği, bağlantı yükleri, 14 V9 gereksinimi, sert noktalardan güncelleme önerisi, vektör düzenleme ve bileşen taraması | Gate VD V9 ile birebir |
| **3c** ✅ | Arka köşe ve eğriler | arka sert noktalar (FS07C için yer tutucu), arka kinematik, 6 arka gereksinim, yer tutucu kaynağı ve geçici sonuç işareti, bump ve yalpa eğrileri | ön köşeyi arka aksa taşıma testi; gerçek arka veriyle yeniden |
| **3d** | Geometri devamı | ✓ arka bağlantı yükleri, ✓ Three.js görünüm (K-019), ✓ rocker ve hareket oranı (K-021); direksiyonla birleşik bump, STEP içe aktarma | OptimumKinematics karşılaştırması |
| **4** | Geçici dinamik ve tur simülasyonu | 7–14 serbestlik dereceli araç modeli, quasi-statik tur simülasyonu (OptimumLap benzeri) | skidpad/ivmelenme pist verisiyle karşılaştırma |
| **5** | Masaüstü | Tauri 2 + Python sidecar | kurulum paketi |
| **6+** | Optimizasyon, çok cisimli dinamik, raporlama | CasADi ile parametre optimizasyonu, MBD, otomatik rapor | — |

Veri katmanı geçişi: analiz geçmişinde sorgu ihtiyacı doğduğunda SQLite (Faz 2–3); çok kullanıcılı bulut çalışma
gerekirse PostgreSQL.

### Joint tabanlı mekanizma (K-023)
| Aşama | Kapsam | Durum |
|---|---|---|
| A | Parça, nokta, joint tanımı; serbestlik ve gereksiz kısıt analizi; şablon | ✓ |
| B | Kinematik çözücü, sürücüler, süpürme, yerleşik çözücüyle eşdeğerlik | ✓ |
| C | Quasi-static yükler (Lagrange çarpanları), 6×6 bağlantı yükü çözümüyle eşdeğerlik | ✓ (K-024) |
| D | Burç ve yay esnekliği, compliance steer | ✓ (K-025) |
| E | Dinamik | yapılmayacak (ADAMS'ın işi) |
