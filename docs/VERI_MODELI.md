# Veri modeli ve birimler

## Birimler

- Platform içindeki her sayı **SI**'dır. Açı radyan, sıcaklık kelvin, basınç pascal.
- Pint yalnızca sınırlarda kullanılır: kullanıcı girdisi, içe/dışa aktarma, gösterim (`vep_core.units`). Hesap
  modülleri düz `float` ile çalışır (Pint büyüklükleriyle aritmetik 10–100 kat yavaştır).
- Fiziksel boyutlar `Dimension` sıralamasında tanımlıdır; her boyutun tek bir SI birimi vardır
  (ör. `ANGLE_PER_ACCELERATION` → `rad/(m/s**2)`, understeer ve yalpa gradyanı için).
- Gösterim birim setleri `DISPLAY_PRESETS` içinde: `si` ve `fs_engineering` (mm, °, bar, g, km/h, N/mm, °/g …).
  Gösterimdeki `g`, standart yerçekimi **g_n = 9,80665 m/s²**'dir.
- Sıcaklık dönüşümü mutlak sıcaklık içindir; sıcaklık *farkı* için ayrı boyut henüz yok (bkz. sınırlamalar).

## Parametre

Tanım (`ParameterDefinition`, katalogda) ve değer (`ParameterValue`, projede) ayrıdır.

| Alan | Nerede | Açıklama |
| --- | --- | --- |
| `id` | tanım, değer | `grup.ad` biçiminde, küçük harf, İngilizce (ör. `targets.lltd_front`) |
| `name`, `description` | tanım | Türkçe isim ve açıklama |
| `dimension`, SI birimi | tanım | fiziksel boyut |
| `kind` | tanım | `scalar`, `vector3`, `choice`, `asset` |
| `limits` | tanım | fiziksel kabul aralığı (SI); dışı **reddedilir** |
| `display_unit` | tanım | önerilen gösterim birimi |
| `value` | değer | SI |
| `source` | değer | `measured`, `calculated`, `estimated`, `design_target`, `imported` |
| `validation` | değer | `unverified`, `reference_verified`, `independent_software_verified`, `experimentally_verified` |
| `revision` | değer | değeri son değiştiren revizyon |
| `source_note` | değer | serbest açıklama (ör. ".tir dosyası, VERTICAL_STIFFNESS") |

Kabul aralığı (parametre tanımında) ile **modelin geçerlilik aralığı** (hesap modülünde) farklıdır: birincisi
fiziksel olarak anlamsız değeri engeller, ikincisi modelin dışına taşan ama mümkün değeri uyarıyla işaretler.

## Proje klasörü (`vep.project/1`)

```
fs07c/
  project.json          meta, temel parametre seti, varlıklar (sha256), senaryolar, ham içe aktarım
  revisions/0001.json   her değişiklik: numara, zaman, yazar, sebep (zorunlu), kapsam, önce/sonra değerleri
  runs/<zaman>_<id>.json  analiz kayıtları
  assets/tir/....tir    lastik dosyaları vb.
```

- **Revizyon:** `ProjectSession.change(reason=..., author=...)` bloğundaki bütün değişiklikler tek revizyondur.
  Sebep boşsa ya da bir değer kataloğa uymuyorsa hiçbir şey yazılmaz. Değeri değişmeyen atama revizyon üretmez.
- **Senaryo:** temel sete göre farklar (`overrides`). `resolve(scenario)` temel set + farkları döndürür.
- **Varlık:** proje içine kopyalanır, sha256 özeti saklanır; dosya değişirse proje açılmaz.
- **Ham içe aktarım:** katalogda karşılığı olmayan içe aktarılmış veri `imported_raw` altında kayıpsız saklanır.

## Analiz kaydı (`vep.analysis/1`)

| Alan | Açıklama |
| --- | --- |
| `analysis_id`, `created_at` | kimlik, zaman |
| `project_id`, `scenario`, `project_revision` | hangi proje durumunda çalıştırıldığı |
| `parameter_set_hash` | çözülen parametre setinin sha256 özeti (değer + veri kaynağı) |
| `status` | en kötü modül durumu |
| `runs[]` | modül çalıştırmaları |

Modül çalıştırması (`ModuleRun`): modül kimliği ve sürümü, durum (`success`, `warning`, `failed`, `blocked`), girdi
özeti, her girdinin değeri/birimi/kökeni/veri kaynağı/doğrulama durumu, girdi kaynağı sayımı, çıktılar ve
birimleri, tanılamalar, denklem/varsayım/kaynak kimlikleri, çözücü bilgisi, modülün doğrulama durumu, önbellekten
geldiyse önceki çalıştırmanın kimliği, süre.

Hesaplanan bir değerin veri kaynağı her zaman `calculated`'dır; girdi kaynağı sayımı, sonucun tahmini ya da hedef
değerlere dayanıp dayanmadığını gösterir.
