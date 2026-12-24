# Doğrulama kaydı

Yapılmamış doğrulama yapılmış gibi gösterilmez. Gate VD ile karşılaştırma **bağımsız doğrulama değildir**: aynı
modelleri kullanan, aynı ekibin yazılımıdır. Bu yüzden "regresyon referansı" olarak ayrı tutulur.

## Modüller

| Modül | Sürüm | Seviye | Kanıt | Eksik |
| --- | --- | --- | --- | --- |
| `static_loads` | 1.0.0 | Referansla doğrulanmış | Analitik el hesabı (`tests/unit/test_modules_static.py`), moment dengesi, boyutsal test | Ölçüm (tartı) ile karşılaştırma |
| `roll_geometry` | 1.0.0 | Doğrulanmamış | El hesabı ve boyutsal test; Gate VD ile birebir aynı (regresyon) | Milliken 18. bölüm sayısal örneğiyle karşılaştırma |
| `tire_static` / MF 6.1 | 1.0.0 | Referansla doğrulanmış (sınırlı) | Kullanıcının MF 6.1 Excel çalışma kitabı: 1000 N'da tepe yanal kuvvet 0°, ±2° kamberde 0,1 N içinde; kapalı form tepe ile sayısal eğri tutarlılığı; K_yα'nın sayısal türevle eşitliği | Excel aynı .tir ve aynı denklem kaynağını kullanıyor; bağımsız MF uygulamasıyla (ör. MFeval, Adams) karşılaştırma yok. Boyuna kuvvet için referans yok |
| `steady_state_balance` | 1.0.0 | Doğrulanmamış | Gate VD regresyonu (aşağıda), sayısal yakınsama testleri | Bağımsız yazılım (OptimumLap, Adams/Car) ve pist verisi (skidpad direksiyon açısı–ivme eğrisi) |
| `roll_stiffness` | 1.0.0 | Doğrulanmamış | El hesabı (`test_modules_phase1b.py`); hedefler uygulanabilirken gerçekleşen yalpa gradyanı ve LLTD hedefe eşit; Gate VD ile birebir | Milliken 18.4 sayısal örneği (s.683); yay–tekerlek ölçümü |
| `chassis_torsion` | 1.0.0 | Doğrulanmamış | Rijit şasi limitinde LLTD kayması 0; Gate VD ile birebir | Burulma testi ölçümü |
| `aero_performance` | 1.0.0 | Doğrulanmamış | Gate VD regresyonu; CL·A = 0'da skidpad = mekanik limit; aero dengesi öne kaydıkça limit dengesi oversteer'a gidiyor | Rüzgâr tüneli / CFD aero haritası, pist verisi |
| `braking` | 1.0.0 | Doğrulanmamış | Gate VD ile 1e-6 içinde; tutarlılık testleri (kilitlenme sırası, geçiş, ıslak) | Fren testinde kilitlenme sırası ve hat basıncı ölçümü |
| `brake_hydraulics` | 1.0.0 | Doğrulanmamış | El hesabı; Gate VD ile birebir (duruş hızı farkı hariç) | Pedal yolu ve disk sıcaklığı ölçümü |
| `corner_entry` | 1.0.0 | Doğrulanmamış | Gate VD ile 0,002 g içinde; ön fren payı artınca denge iyileşiyor | MF birleşik kayma ile karşılaştırma; pist verisi |
| `steering_targets` | 1.0.0 | Referansla | Jazar 7. bölüm bağıntılarıyla el hesabı; tam ve sıfır Ackermann sınır durumları; Gate VD ile birebir | — |
| `steering_kinematics` | 1.0.0 | Doğrulanmamış | Gate VD ile birebir (iki geometri); simetri, kol açısı–Ackermann eğilimi, çözülemeyen mekanizmada hata | CAD mekanizma ölçümü ya da Adams/Car; araç üzerinde teker açısı ölçümü |
| `wheel_geometry` | 1.0.0 | Referansla | Milliken 19.1 ile el hesabı; direksiyon kamberinde küçük açı yaklaşımı; Gate VD ile birebir | Sert noktalı 3B kinematik (Faz 3) |
| `steering_effort` | 1.0.0 | Doğrulanmamış | Park momentinde saf dönme kapalı formu (%1); bileşen toplamı; Gate VD ile 1e-4 içinde (K-009/4) | Simit torku ölçümü (tork sensörlü direksiyon) |
| `mass_budget` | 1.0.0 | Referansla | El hesabı; Gate VD ile birebir | Araç tartımı ve CG yüksekliği ölçümü |
| `powertrain` | 1.0.0 | Doğrulanmamış | Gate VD ile birebir (azami hız hariç, K-009/2); güç/devir sınırı eğilimleri | Dinamometre tork eğrisi |
| `restrictor` | 1.0.0 | Referansla | Heywood Ek C; ψ(1,4) = 0,5787 | Akış tezgâhı |
| `acceleration` | 1.0.0 | Doğrulanmamış | Gate VD ile birebir (aynı Euler adımı); vites süresi ve oran eğilimleri | 75 m zaman ölçümü, veri kaydı |
| `endurance` | 1.0.0 | Doğrulanmamış | El hesabı; Gate VD ile birebir | Yarış sonrası yakıt ölçümü |
| `suspension_kinematics` | 1.0.0 | Doğrulanmamış | Gate VD ile dört geometride 1e-6 göreli içinde (`test_gatevd_v9.py`) | OptimumKinematics / Adams/Car; araç üzerinde bump steer ölçümü |
| `link_loads` | 1.0.0 | Doğrulanmamış | Gate VD ile 1e-12 göreli; denge denklemleri kapalı | FEA ya da bağımsız statik çözüm; gerinim ölçer |
| `rear_suspension_kinematics` | 1.0.0 | Doğrulanmamış | Ön köşe noktaları arka aksa taşınınca ön modülle 1e-9 içinde aynı; roll steer işareti ters (`test_rear_kinematics.py`). FS07C girdisi yer tutucu | Gerçek arka CAD noktaları; OptimumKinematics |

## Gate VD regresyonu (FS07C, MF 6.1)

Referans: `tests/reference/gatevd_fs07c_mf61.json` (Gate VD commit `c0d62af`). Kapalı form modüllerin bütün çıktıları
göreli 1e-12 içinde aynı. Denge modülünde bilinçli model farkları (K-006) nedeniyle küçük farklar var:

| Büyüklük | LLTD | Platform | Gate VD | Fark | Sebep |
| --- | --- | --- | --- | --- | --- |
| Understeer gradyanı K | %52 | −0,0634 °/g | −0,0652 °/g | 0,0018 | Viraj katılığı statik kamberde |
| Ön aks limiti | %52 | 1,7368 g | 1,7382 g | −0,0014 | max_α Σ F (Gate VD Σ max F) |
| Arka aks limiti | %52 | 1,7144 g | 1,7159 g | −0,0015 | aynı |
| Limit farkı | %52 | −0,0225 g | −0,0223 g | −0,0002 | aynı |
| Limite yakın yerel K | %52 | −0,760 °/g | −0,771 °/g | 0,011 | tan α; eğride yalpa terimi |
| Limit farkı | %48 | −0,0533 g | −0,0533 g | 0,0000 | |
| Limite yakın yerel K | %48 | −1,533 °/g | −1,539 °/g | 0,006 | |

Karar düzeyinde sonuç aynı: %48'de limite yakın yerel K −1 °/g'nin altında, %52'de üstünde
(`test_lltd_decision_is_reproduced`).

## Faz 1b Gate VD regresyonu (FS07C, LLTD %52, aero %43, balans %60)

Referans: `tests/reference/gatevd_fs07c_phase1b.json` (Gate VD commit `c34b543`). Kapalı form çıktılar (yay, tekerlek ve
sürüş katılıkları, sönüm, ARB ihtiyacı, gerçekleşen LLTD ve yalpa gradyanı, kamber, etkin LLTD, fren payları, pedal
kuvveti, hidrolik) göreli 1e-10 içinde aynı.

| Büyüklük | Platform | Gate VD | Sebep |
| --- | --- | --- | --- |
| Azami yavaşlama, ideal ön pay | 1,7566 g, %75,00 | 1,7566 g, %75,00 | aynı |
| 110 km/h'de limit farkı | −0,0034 g | −0,0025 g | K-006 (aks limiti tanımı) |
| 110 km/h'de K | −0,091 °/g | −0,092 °/g | K-006 (statik kamberde K_yα) |
| Skidpad (aero dahil) | 12,973 m/s, 4,420 s | 12,979 m/s, 4,417 s | K-006 |
| Frenle giriş farkı (0,5 g) | +0,0136 g | +0,0136 g | aynı yöntem |
| Islak azami yavaşlama | çözülen | 0,65 × kuru | K-008 |
| Disk ısınması, ön | 117,6 K | 125,0 K | K-008 (duruş hızı 110 km/h, Gate VD 113,4 km/h) |

Karar düzeyinde sonuçlar aynı: %48 LLTD'de ve %58 balansta frenle girişte arka önce bırakıyor, seçilen tasarımda
bırakmıyor (`test_entry_decision_is_reproduced`).

## Faz 1c Gate VD regresyonu (FS07C ve iki varyant)

Referans: `tests/reference/gatevd_fs07c_phase1c.json` (Gate VD commit `c34b543`). Vakalar: seçilen tasarım;
Ackermann hedefi %60 ve kremayer yolu 38 mm; son redüksiyon 3,2 ve vites süresi 0. Direksiyon hedefleri ve
mekanizması, teker geometrisi, kilitte tork, geri tepme, park torku, kütle bütçesi, aktarma oranları, kütle
faktörleri, hızlanma (süre, hız, vites sayısı) ve dayanıklılık göreli 1e-9 içinde aynı.

| Büyüklük | Platform | Gate VD | Sebep |
| --- | --- | --- | --- |
| 1,5 g'de simit torku | 6,9875 N·m | 6,9875 N·m | göreli 3e-6 (K-009/4) |
| 1,5 g'de ortalama teker açısı | 9,2897° | 9,2878° | K-006, K-009/4 |
| Azami hız | 113,61 km/h | 113,40 km/h | K-009/2 (ızgara) |
| Restriktör güç sınırı | 66,133 kW | 66,133 kW | göreli 6e-6 (K-009/3) |
| 75 m süresi | 3,808 s | 3,808 s | aynı |

## Gereksinim durumlarının Gate VD'ye karşı regresyonu

Referans: `tests/reference/gatevd_fs07c_checks.json` (Gate VD `c34b543`, `checks()`). Dört vaka: seçilen tasarım,
LLTD %48, balans %58 ve 32 girdinin birden değiştirildiği zorlama vakası (Gate VD'de 21 kalan, 13 uyarı). 66
gereksinimin hepsi dört vakada Gate VD ile aynı durumu veriyor. Seçilen tasarımda iki uyarı var: hedef ve gerçekleşen
simit kilit açısı 120°'nin üstünde (137,6° ve 134,6°).

## Faz 3a: sert noktalar (V9) Gate VD'ye karşı

Referans: `tests/reference/gatevd_fs07c_v9.json`. Dört geometri: seçilen tasarım; rot 15 mm alçak; üst rotil ve iç
mafsallar kaymış; kremayer ileride, jant küçük, pushrod alçak. Kinematik çıktılar 1e-6 göreli, bağlantı ve rotil
yükleri 1e-12 göreli içinde; 14 V9 gereksinimi dört vakada Gate VD ile aynı durum. Yedi gereksinim Gate VD'nin
`checks()` vakalarında da aynı (toplam 80 gereksinim).

## Faz 3c: arka köşe ve yer tutucular

Gate VD'de arka köşe olmadığından karşılaştırma referansı yok. Çözücü doğrulaması: ön köşenin noktaları arka aksa
taşınınca 11 geometri çıktısı 1e-9 göreli içinde aynı, roll steer katkısı ters işaretli. Yer tutucu akışı: 10 arka
nokta "placeholder" kaynağıyla doldurulunca 6 arka gereksinimin hepsi `provisional` taşıyor, ön köşeye dayananlar
taşımıyor; "sert noktalardan güncelle" arka satırları geçici işaretliyor (`test_api.py`).

## Arka bağlantı yükleri ve 3B görünüm (K-019)

`rear_link_loads`: ön köşe noktaları arka aksa taşınıp aynı temas kuvvetiyle çözülünce eleman kuvvetleri ön
çözücüyle 1e-9 göreli içinde aynı. Modül çıktısında her yük durumunda eleman kuvvetlerinin toplamı temas kuvvetini
dengeliyor (kalıntı < 1e-6 göreli; moment dengesi ayrıca test edilmiyor, çözücü onu da içeriyor). Tümsekte pushrod
basmada, viraj teker yükü statikten büyük (`tests/unit/test_rear_kinematics.py`). Gate VD karşılığı yok. `POST /view/poses`: z = 0 konumu statik noktalarla aynı, +30 mm'de teker merkezi
30 mm yükseliyor, rot iç ucu `overrides` ile değişince bump steer değişiyor (`test_api.py`). Arayüz: Chrome'da
(SwiftShader WebGL) V9 sayfasında görünüm, tekerlek yolu kaydırıcısı ve nokta seçimi denendi; birim testi WebGL'siz
kartı sınar (`app.test.tsx`).

## 3B yükler, tablodan giriş, yedek (K-020)

`test_api.py::test_poses_carry_link_loads`: görünümdeki ön köşe yükleri analizdeki `link_loads` çıktılarıyla 1e-12
göreli içinde aynı; pushrod dış ucu önizlemede değişince tümsek pushrod kuvveti değişiyor; projede olmayan parametre
`loads_note`'a düşüyor. `test_project_export_zip`: zip içinde project.json ve revizyonlar. `hardpoints.test.tsx`:
ayırıcı/ondalık virgül/başlık/yorum, kimlik ve Türkçe adla eşleşme, bilinmeyen, tekrar ve sayı olmayan satırların
satır numarasıyla reddi; indirilen şablon geri yapıştırılınca 20 noktanın hiçbiri değişmiyor; yapıştırılan iki nokta
bekleyen değişikliğe giriyor; yük tablosu ve kaydırıcı kilidi. Chrome'da (SwiftShader) tümsek yük görünümü ve
yapıştırma diyaloğu denendi.

## Rocker ve hareket oranı (K-021)

Gate VD karşılığı yok; fiziksel tutarlılık testleri (`tests/unit/test_rocker.py`):
- Her konumda pushrod boyu ve rocker noktalarının pivota uzaklığı 1e-9 m içinde korunuyor.
- ∫ MR dz (−25…+25 mm, Simpson, 50 aralık) yay-damper boy değişimine 1e-5 göreli içinde eşit.
- Kuvvet oranı (moment dengesi) virtual work'ten bulunan −δL_p/δL_d ile 1e-5 göreli içinde aynı.
- Yay-damper kolu iki katına çıkınca (yön ve damper ekseni aynı) statik MR tam iki katı, kuvvet oranı yarısı.
- Arka rocker arka aks kaydırmasını kullanıyor; statikte rocker açısı 0.
- Tanımsız eksen, çakışan yay-damper uçları, eksen üzerindeki rocker noktası hata mesajıyla reddediliyor.
- Yer tutucu rocker'lar girilen MR'yi 0,001 içinde veriyor (çözüldükleri hedef; doğrulama değil).

Arayüz: yük tablosundaki yay-damper satırı = pushrod × kuvvet oranı (`hardpoints.test.tsx`). Chrome'da 3B rocker
çizimi, tümsek yükleri ve MR eğrisi denendi.

## Pushrod bağlantısı (K-022)

`tests/unit/test_pushrod_mount.py`:
- Alt ve üst salıncak bağlantısında upright ve taşıyan salıncak ayrı ayrı kuvvet ve moment dengesinde (< 1e-6);
  pivot reaksiyonlarının eksen boyu bileşenleri eşit.
- Pushrod dış ucu alt rotilin üstüne konunca alt salıncak ve upright modelleri aynı mekanizma: pushrod, rot ve üst
  salıncak kuvvetleri 1e-9 göreli içinde aynı; alt rotil bileşkesi salıncak modelinde bacaklar + pushrod.
- Salıncağa bağlı pushrod dış ucunun pivotlara uzaklığı tekerlek yolunda değişmiyor; upright bağlantısından farklı.
- Aynı rocker'la alt salıncak bağlantısı daha düşük MR veriyor; statik kuvvet oranı bağlantıdan bağımsız.
- Girilmeyen bağlantı uyarı veriyor; bilinmeyen seçenek reddediliyor; 3B görünüm ve eğriler kaydedilmiş bağlantıyı
  kullanıyor, bekleyen bağlantı değişikliği önizleniyor.

Gate VD ön bağlantı yükü regresyonu değişmedi (bağlantı girilmemiş Gate VD projesi = upright).

## Joint çözücüsü (K-023)

Analitik (`tests/unit/test_mbs.py`):
- Düzlemsel dört çubuk (dört döner joint, uzayda): Grübler −2, gerçek serbestlik 1, 3 gereksiz kısıt; kol ucunun
  konumu çember kesişiminin kapalı çözümüyle 1e-10 m içinde aynı.
- Krank-biyel (döner, kayar, bağlantı çubuğu): serbestlik 1, gereksiz 0; krank pimi kapalı çözümle 1e-10 m
  içinde, biyel boyu ve krank yarıçapı 1e-12 m içinde korunuyor.
- İki ucu şasiye küresel bağlı çubuk: 1 gereksiz kısıt (uçlar arası mesafe iki kez) ve sürücüsüz dönme uyarısı.
- Yapısal hatalar (bilinmeyen parça, eksik koordinat, iki şasi) açık mesajla reddediliyor; tanım JSON'a gidip geliyor.

Şablon eşdeğerliği (`tests/unit/test_mbs_template.py`): ön ve arka köşe, upright / alt / üst salıncak bağlantısı
(6 durum), −30…+30 mm'de toe ve kamber 1e-10 rad, alt rotil ve pushrod dış ucu konumu 1e-10 m, yay-damper boyu
1e-10 m içinde yerleşik çözücü ve rocker ile aynı. Hareket oranı (aynı merkezi fark) 1e-8 ve kremayerle toe/kamber
1e-9 içinde aynı. Rocker girilmemişse şablon pushrod'suz kuruluyor.

API (`test_api.py::test_mechanism_template_sweep_and_save`): şablon, serbestlik, süpürmede yerleşik çözücüyle fark
< 1e-9 rad, taslak denetimi (kaydetmeden), eski revizyonla 409, kayıt revizyonu ve `verify()`, değişmeyen kayıt
revizyon üretmiyor, şablona dönüş. Arayüz (`mechanism.test.tsx`) ve Chrome'da joint tipi değişimiyle serbestliğin
canlı değişmesi, kaydetme ve grafikler denendi.

## Joint çözücüsünde yükler (K-024)

`tests/unit/test_mbs_loads.py`:
- Yaylı kaldıraç (kapalı çözüm): yay kuvveti −300 N (1e-9 göreli), mafsal reaksiyonu (0; 0; −200) N, moment 0.
- Rocker'sız şablon, upright bağlantısı: ön ve arka köşede rot, pushrod, alt ve üst rotil bileşkeleri yerleşik 6×6
  çözümüyle 1e-6 göreli içinde aynı; rotillerde moment 0.
- Alt ve üst salıncak bağlantısı: rotil kuvvet vektörü, pushrod, rot ve salıncak pivot toplam reaksiyonu K-022
  çözümüyle (`arm_reactions`) 1e-6 göreli içinde aynı.
- Rocker'lı şablon: pushrod kuvveti aynı, yay-damper = rocker kuvvet oranı × pushrod (1e-6).
- Yay elemanı kaldırılınca "yükü taşıyamıyor" uyarısı.

FS07C demo projesinde (ws9) üç yük durumu ve iki aksta karşılaştırma farkları < 1e-6 N. API
(`test_mechanism_loads`) ve arayüz (`mechanism.test.tsx`) testleri; Chrome'da yük tablosu denendi.

## Esneklik (K-025)

`tests/unit/test_mbs_compliance.py`:
- Yaylı kaldıraç (rijit mafsal, yay k): yay kuvveti 3F, uç sehimi 9F/k (küçük açı; 1e-3 göreli).
- Esnek döner mafsal: radyal ve eksenel öteleme F/k (1e-6 göreli); kuvvet çifti → konik dönme θ = M/k_c (1e-3).
- FS07C yer tutucu sertliklerle viraj yanal kuvveti: Δtoe ve Δkamber yükle doğrusal (2 kat yük → 2 kat, %2),
  sertliklerle ters orantılı (2 kat sertlik → yarı), teker merkezi düşeyde kıpırdamıyor (kriko), sertlikler 1e5 kat
  artınca Δtoe 1e-4'ün altına iniyor.

API (`test_mechanism_compliance`): sertliksiz tanımda açık hata, yer tutucu sertlik ucu kaydetmiyor, kremayer rijit
kalıyor. Arayüz (`mechanism.test.tsx`): önizlemede hazır sonuç, canlıda yer tutucu ekleme taslağa giriyor, birimler
N/mm. Chrome'da sertlik tablosu ve viraj sonucu denendi.

## Denetim ve Bknz (K-026)

- `tests/unit/test_xref.py`: katalogdaki her parametre, modül, çıktı, gereksinim ve gate dizinde; her ilişki hedefi
  var ve tekrarsız; ilişkiler iki yönlü; her modül girdisi ↔ parametre/çıktı, her çıktı ↔ üreten modül, her
  gereksinim ↔ gate'i ve kullandığı büyüklükler; örnekler (iz oranı, ön iz, sert nokta → mekanizma).
- `test_calculated_spring_rate_follows_current_output`: yarıya indirilmiş (eskimiş) kayıtlı yay sertliği güncel
  çıktıyla değiştirilir ve mesaj verir; sonuç güncel değerle aynı (1e-9); bağı kopmuş elle girilen değer olduğu gibi
  kullanılır.
- `test_template_drift_reports_mount_change`: aynı şablon fark vermez; pushrod bağlantısı değişince yalnız pushrod
  jointi `part_i: upright → lower_arm` olarak raporlanır. API testi kayıt → parametre değişikliği → uyarı zincirini dener.
- Rapor testi yeni bölümü ve başlık sayısını (9) denetler. Arayüz (`bknz.test.tsx`): Türkçe harf duyarsız arama ve
  sıralama, Ctrl+K → Enter → panel → ilişkiye geçiş → geri → "Sayfasına git"; parametre satırındaki Bknz düğmesi, Esc.

## Sunucu kurulumu (K-018)

`test_auth.py`: şifresiz açık kurulum; şifre isteyen uçlar (401), yanlış/doğru şifre, sahte ve süresi geçmiş çerez,
şifre değişince oturumun düşmesi, deneme sınırı (429), eski revizyona dayanan kaydın reddi (409), dört eşzamanlı
yazmanın kayıpsız sıralanması (revizyon zinciri 1–5). Temiz sanal ortamda `pip install .[api]` + `uvicorn
vep_api.asgi:app` ile tarayıcıdan giriş, Gate VD içe aktarma ve sayfa yenilemede oturumun korunması denendi.
`deploy/passenger_wsgi.py` WSGI olarak çağrıldı (401 → giriş → veri, arayüz kökü). Docker imajı burada derlenemedi
(kayıt deposuna erişim yok).

## Test türleri ve kapsam

`pytest` → 179 test; arayüz `npm test` → 11 test. Gate kuralları Gate VD gateEngine ile aynı vakalarda sınandı (`test_gates.py`: lastik kilidi 13 bağlı gate, V0 her şeyi açar, P3 hiçbir şeyi). Birim, sınır koşulu, boyutsal tutarlılık, sayısal yakınsama, regresyon, API ve komut satırı
entegrasyonu. Satır kapsaması %95 (`pytest --cov=vep_core --cov=vep_api`).
