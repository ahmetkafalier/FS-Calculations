# Öneri motoru

`vep_core.advisor`. Gate VD'deki `fix()` (bir kontrolü düzelten değer) ve `rangeOf()` (bir parametrenin izin verilen
aralığı) fikirlerinin platformdaki karşılığı. Motor hiçbir şeyi kaydetmez; önerileri bekleyen değişikliklere eklemek
ve sebebiyle kaydetmek kişinin işidir.

## Çözüm önerisi (`suggest`)

Kalan, uyarı ya da bilgi veren bir gereksinim için, gereksinimin `levers` listesindeki her parametre **tek başına**
değiştirilir, diğer parametreler sabit kalır:

1. Arama aralığı mevcut değer ±%100, katalog kabul aralığıyla kırpılır.
2. 16 eşit aralıklı nokta ve mevcut değer hesaplanır. Ölçüt, gereksinimin bütün sınırlarının en küçük payıdır (SI);
   pay ≥ 0 gereksinimin geçtiği anlamına gelir. Değerlendirilemeyen nokta (modül hatası) kullanılmaz.
3. Mevcut değere en yakın "geçmiyor → geçiyor" geçişi ikiye bölmeyle (22 adım) daraltılır, geçen uç alınır.
4. Değer, gösterim biriminde hâlâ geçen en kaba yuvarlak sayıya (2–5 anlamlı basamak) çekilir ve yeniden doğrulanır.
5. O değerde bütün gereksinimler yeniden değerlendirilir; durumu kötüleşen ve iyileşen gereksinimler yan etki olarak
   verilir.

Öneriler önce yan etkisi olmayanlar gelecek şekilde sıralanır. Önerinin kaynak önerisi hedef parametrelerde
"Tasarım hedefi", diğerlerinde "Tahmini"dir.

## Etki analizi (`sweep`)

Bir parametre bir aralıkta (varsayılan mevcut değer ±%30, katalog sınırında) 21 noktada taranır. Her noktada bütün
gereksinimler değerlendirilir ve iki aralık verilir:

- **Hepsi geçiyor**: bu parametreyle durumu değişen gereksinimlerin hepsi geçiyor.
- **Hiçbiri kalmıyor**: bunlardan hiçbiri kalmıyor ya da değerlendirilemez değil (uyarı olabilir).

Aralık kenarları 12 adım ikiye bölmeyle daraltılır. Taranan aralıkta durumu hiç değişmeyen gereksinimler (ör. bu
parametreden bağımsız bir uyarı) aralığı boşaltmaz; arayüzde istenirse ayrıca gösterilir. Aralık taramanın kenarına
dayanıyorsa gerçek sınır daha ötede olabilir; arayüz bunu belirtir.

## Sınırlamalar

- Tek parametreli: iki parametrenin birlikte değişmesiyle açılan çözümler bulunmaz. Örnek: FS07C'de simit kilit
  açısı c faktörünü 111'den 125 mm'ye çıkararak düzelir, ama bu direksiyon oranını 4,5 hedefinden uzaklaştırır.
  İkisini birlikte sağlamak için kilit açısı ya da kol geometrisi de değişmeli.
- Bir aralıkta birden çok geçiş varsa yalnız mevcut değere en yakını önerilir; etki analizi bütün tabloyu gösterir.
- Önerilen değer bir mühendislik kararı değildir; üretilebilirlik, maliyet ve paketleme kontrol edilmez.

## FS07C örnekleri (temel set)

| Parametre | Hepsi geçiyor | Hiçbiri kalmıyor | Aralığı belirleyen gereksinimler |
| --- | --- | --- | --- |
| Hedef ön LLTD | %51,6 … %54,9 | ≤ %54,9 | alt: limite yakın yerel K, frenle giriş; üst: limit dengesi bandı |
| Balans çubuğu ön payı | %58,8 … %63,9 | ≥ %57,0 | alt: önce ön kilitlenme, frenle giriş; üst: fren verimi |
| c faktörü | yok | 106,9 … 122,2 mm | direksiyon oranı ±0,3 ile simit açısı ≤ 120° çakışıyor |
| Aero dengesi | %37,6 … %49,6 | aynı | alt: hızda K bandı; üst: hızda limit dengesi |

Seçilen değerler (LLTD %52, balans %60, aero %43) uygun pencerelerin içinde; LLTD alt kenara yakın.
