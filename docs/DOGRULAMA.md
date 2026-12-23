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

## Test türleri ve kapsam

`pytest` → 87 test. Birim, sınır koşulu, boyutsal tutarlılık, sayısal yakınsama, regresyon, API ve komut satırı
entegrasyonu. Satır kapsaması %94 (`pytest --cov=vep_core --cov=vep_api`).
