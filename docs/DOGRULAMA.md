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

## Test türleri ve kapsam

`pytest` → 106 test. Birim, sınır koşulu, boyutsal tutarlılık, sayısal yakınsama, regresyon, API ve komut satırı
entegrasyonu. Satır kapsaması %94 (`pytest --cov=vep_core --cov=vep_api`).
