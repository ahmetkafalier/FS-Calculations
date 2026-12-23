# Bilinen sınırlamalar (Faz 1–1c)

## Kapsam
- Katalogda 139 parametre var. Gate VD'nin 37 girdisi `imported_raw` altında ham hâliyle duruyor: 30 sert nokta
  koordinatı (V9) ve doğrusal lastik modelinin 7 katsayısı.
- Gereksinimlerde FS kuralı ve başlangıç kuralı eşikleri sabit; proje bazında değiştirilemiyor (K-010/2). Düzeltme
  önerisi (hangi parametre hangi değere) üretilmiyor; yalnız etkili parametreler (`levers`) listeleniyor.
- Gate VD'nin doğrusal lastik modeli taşınmadı. MF 6.1 dosyası olmayan bir Gate VD projesi içe aktarılabilir, ama denge
  modülleri lastik dosyası atanana kadar çalışmaz (eksik girdi hatası verir, sessizce varsayılan kullanmaz).
- Sert noktalı 3B süspansiyon kinematiği ve bağlantı yükleri (V9) henüz taşınmadı (Faz 3).
- Direksiyon mekanizması düzlemsel (üstten bakış); KPI, kaster ve süspansiyon hareketi mekanizmaya girmiyor.
- Direksiyon kuvvetinde hizalama momenti MF Mz yerine fırça modeli pnömatik iziyle; iz katsayısı
  (`tire.pneumatic_trail_initial`) ölçülmüş değil.
- Tork eğrisi dört noktalı yaklaşım (K-009/5); dayanıklılık enerjisi tur benzetimi değil, tek bir çevrim katsayısı.
- Hızlanma izi ve diğer eğri çıktıları yok; çıktılar skaler (K-009/7).
- Gate VD'nin tasarım kontrolleri (hedef bantları, gate kilitleri) henüz yok (K-008/5).
- Frenle giriş dengesi sürtünme elipsiyle; MF 6.1 birleşik kayma denklemleri yok.

## Model
- Kararlı durum; yaw/yalpa dinamiği, sönüm ve geçiş davranışı yok.
- Aksın iki tekeri aynı slip açısında; Ackermann, toe ve roll steer ayrı modellenmiyor (`compliance_steer` doğrusal terim).
- MF 6.1 saf kayma; birleşik kayma, dönüş kayması ve hız etkisi yok. Sol-sağ lastik ayna simetrik ortalama.
- Gövde yalpası hedef yalpa gradyanıyla doğrusal; roll center göçü yok.
- FS07C'de ön iç teker limitte ≈ 76 N yüke iniyor; bu, .tir dosyasının geçerlilik aralığının (100–1920 N) altında.
  Modül bunu uyarı olarak raporluyor; sonuç bu bölgede güvenilirliğini yitirir.
- Lastik verisi Safety Walk zemininde ölçülmüş; asfaltta μ daha düşüktür. Ölçekleme katsayıları (LMUY vb.) şu an 1.

## Birim sistemi
- Sıcaklık farkı (ΔK) için ayrı boyut yok; `TEMPERATURE` mutlak sıcaklıktır. Disk ısınması gibi farklar taşınırken
  `TEMPERATURE_DIFFERENCE` eklenecek.
- Gösterimdeki "g" standart g_n; Gate VD'den gelen değerler 9,81 ile çevrildiği için gösterimde son basamakta fark var
  (K-007).

## Altyapı
- API yerel ve tek kullanıcılı; kimlik doğrulama yok. Projeler yalnız `VEP_WORKSPACE` altından açılır.
- Eşzamanlı yazma koruması yok (aynı projeyi iki süreç aynı anda değiştirmemeli).
- Önbellek bellek içi; süreç kapanınca sıfırlanır (kayıtlar diskte kalır).
