# Mimari kararlar

Her karar: bağlam, karar, sonuç. Değişirse yeni numarayla eklenir, eskisi silinmez.

## K-001 · Python çekirdek, TypeScript arayüz (2026-12-23)
**Bağlam:** Referans uygulama Gate VD TypeScript. Yol haritasında optimizasyon, optimal kontrol, CAD ve çok cisimli
dinamik var. **Karar:** Mühendislik çekirdeği Python (NumPy, SciPy; ileride CasADi, OpenCascade). Arayüz React +
TypeScript, çekirdeğe HTTP ile bağlanır. **Sonuç:** Gate VD modülleri Python'a taşınır; taşıma regresyon testiyle
korunur. Arayüz ve çekirdek bağımsız sürümlenebilir.

## K-002 · Pint yalnızca sınırlarda (2026-12-23)
**Bağlam:** Talimat merkezi birim yönetimi istiyor; Pint büyüklükleriyle sayısal döngüler çok yavaş. **Karar:** İç
temsil SI `float`; dönüşüm `vep_core.units` içinde, girdi/çıktı sınırında. Modül portları boyut beyan eder, motor
boyut uyumunu kurulumda denetler, kapalı form modüller Pint ile boyut testinden geçer. **Sonuç:** Hız korunur; boyut
hatası kurulumda ya da testte yakalanır, çalışma anında değil.

## K-003 · Proje = JSON klasörü, veritabanı yok (2026-12-23)
**Karar:** Proje, revizyonlar ve analiz kayıtları okunabilir JSON dosyaları; git ile sürümlenebilir. SQLite, analiz
geçmişinde sorgu ihtiyacı doğunca eklenecek (dosyalar kaynak olarak kalır, veritabanı dizin olur).

## K-004 · Gate VD ayrı kalır, referans olur (2026-12-23)
**Karar:** Gate VD çalışmaya devam eder; formüllerin ve regresyon referanslarının kaynağıdır. Gate VD projeleri
kayıpsız içe aktarılır. **Sonuç:** Platform temiz başlar; iki uygulama arasındaki farklar belgelenir.

## K-005 · Masaüstü (Tauri) ertelendi (2026-12-23)
**Bağlam:** Python çekirdeğini Tauri'ye sidecar olarak paketlemek (PyInstaller, imzalama, güncelleme) ciddi bakım
yükü. **Karar:** Faz 2–3 web üzerinden; Tauri, arayüz kararlı olunca.

## K-006 · Gate VD'den bilinçli model farkları (2026-12-23)
1. **Aks limiti** = max_α Σ F_y(α): iki teker aynı slip açısında. Gate VD tekerlerin ayrı tepe değerlerini topluyordu
   (tekerler farklı açılarda tepe yaptığı için ≈ 0,0015 g iyimser).
2. **Direksiyon açısı eğrisi** aks limitiyle aynı devrilme momentini (yalpa terimi dahil) kullanır; Gate VD eğride
   yalnız W·h kullanıyordu (iç tutarsızlık).
3. **Viraj katılığı** statik kamberde; Gate VD 0° kamberde.
4. **Kayma açısı** MF 6.1 tanımına uygun α* = tan α; Gate VD α kullanıyordu.
5. **Lastik basıncı** MF 6.1 basınç terimleriyle hesaba girer; Gate VD nominal basınçta sabitti (125 kPa'da aynı).

## K-007 · Yerçekimi açık bir parametre (2026-12-23)
**Bağlam:** Gate VD sabit G = 9,81 kullanıyor; standart değer 9,80665. **Karar:** `environment.gravity` proje
parametresi. Gate VD içe aktarımı 9,81 yazar ve Gate VD'deki "°/g", "g" değerlerini 9,81 ile çevirir; böylece Gate VD
sonuçları birebir üretilir. Gösterimdeki "g" birimi her zaman g_n = 9,80665'tir; bu yüzden içe aktarılan 1,5 g hedef
gösterimde 1,5005 g görünür.
