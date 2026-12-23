# Gereksinim sistemi

Gereksinimler, hesap modüllerinden ayrı bir katmandır. Modül fiziği hesaplar ve yalnız fiziksel olarak uygulanamaz ya
da model dışı durumlarda tanılama üretir (K-008/5). "Bu değer kabul edilebilir mi?" sorusu gereksinimlerindir. Bu
ayrım iki şey sağlar: aynı hesap farklı hedeflerle (başka araç, başka sezon kuralı) yeniden kullanılır ve her
kararın dayanağı görünür olur.

## Bir gereksinim

| Alan | Anlamı |
| --- | --- |
| `id`, `version` | Kalıcı kimlik (`vd.understeer_band`) ve sürüm; eşik ya da ifade değişince sürüm artar |
| `gate`, `department` | Gate VD izlenebilirliği (V0…V8, S1…S3, A1…A2, P1…P3) ve sorumlu departman |
| `basis` | Sınırın dayanağı (aşağıda) |
| `quantity`, `uses` | Kontrol edilen büyüklük ve kullandığı çıktı/parametre kimlikleri |
| `bounds` | Bir ya da daha fazla sınır: `op` (≤ ≥ < >), sabit (SI) ya da kimlik, çarpan, öteleme, ihlalde durum |
| `applies` | Uygulanabilirlik koşulu (ör. kritik hız yalnız K < 0 iken) |
| `levers` | Büyüklüğü değiştiren başlıca parametreler (öneri motoru ve arayüz için) |
| `references`, `rationale` | Kaynak ve ihlal durumunda gösterilen açıklama |
| `gatevd` | Gate VD kontrol başlığının başı; regresyon testi bununla eşler |

Büyüklük ifadeleri yalnız basit cebir içerir (oran, fark, mutlak değer, en büyük). Fiziksel bir hesap gerekiyorsa önce
modüle çıktı olarak eklenir. Örnek: eğim testi açısı için `static_stability` modülü yazıldı.

## Dayanak türleri

| Dayanak | Anlamı | Değer nerede |
| --- | --- | --- |
| FS kuralı | Formula Student kural kitabı. Her sezon güncel kitaptan doğrulanmalı | Gereksinimde sabit |
| Tasarım hedefi | Takımın seçtiği hedef (K bandı, 75 m süresi, simit torku sınırı…) | Projede parametre (`targets.*`) |
| Kaynak | Literatürde verilen değer (Milliken KPI ≤ 8°, burulma katılığı ≈ 4,1 kN·m/°) | Gereksinimde sabit |
| Başlangıç kuralı | Sezgisel eşik; veriyle ayarlanmalı | Gereksinimde sabit |
| Tutarlılık | Girdilerin kendi aralarında tutarlılığı (bant alt < üst, önce ön kilitlenme…) | — |

## Durumlar

| Durum | Ne zaman |
| --- | --- |
| `pass` | Bütün sınırlar sağlanıyor |
| `info` / `warn` / `fail` | İhlal edilen sınırların en ağırı |
| `not_applicable` | `applies` koşulu sağlanmıyor |
| `not_evaluated` | Gereken bir girdi yok ya da onu üreten modül FAILED/BLOCKED. Sebep mesajda yazar. Sessizce geçmez |

Tanımsız büyüklük (NaN, ör. lastik yalpa katılığını aşan ARB ihtiyacı) hiçbir sınırı sağlamaz. Pay (`margin`) SI
biriminde ve sınırın güvenli tarafında pozitiftir.

## Kullanım

```bash
vep check proje/            # analiz + gereksinimler; yalnız geçmeyenleri gösterir, kalan varsa çıkış kodu 1
vep check proje/ --all      # hepsi
```

HTTP: `GET /requirements` kataloğu, `POST /projects/{p}/requirements` raporu verir. Rapor
`runs/requirements_<analiz>.json` olarak analiz kaydının yanına yazılır ve aynı `analysis_id` ile
`parameter_set_hash`'i taşır.

## Gereksinim ekleme

1. Büyüklük bir modül çıktısı ya da parametre değilse önce modüle ekle.
2. `src/vep_core/requirements/catalog.py`'ye `R(...)` ile ekle. Takımın seçeceği bir değer sınırsa sabit yazma,
   kataloğa `targets.*` parametresi ekle.
3. Dayanağı ve kaynağı doldur; FS kuralında kural maddesi zorunlu (katalog bütünlük testi).
4. Gate VD karşılığı varsa `gatevd` başlığını yaz; regresyon testi durumu karşılaştırır.

## Katalog (88 gereksinim)

(VEP): Gate VD'de karşılığı yok, VEP ekledi (K-016/7).

| Gate | Kimlik | Gereksinim | Dayanak | Sınır (ihlalde) |
| --- | --- | --- | --- | --- |
| V0 | `targets.understeer_band_consistent` | K hedef bandı tutarlı | Tutarlılık | > 0 °/g (kalır) |
| V0 | `targets.limit_balance_band_consistent` | Limit dengesi bandı tutarlı | Tutarlılık | > 0 g (kalır) |
| V1 | `fs.wheelbase` | Dingil mesafesi ≥ 1525 mm | FS kuralı | ≥ 1525 mm (kalır) |
| V1 | `fs.track_ratio` | Küçük iz ≥ büyük izin %75'i | FS kuralı | ≥ 75 % (kalır) |
| V1 | `fs.tilt_60` | 60° eğim testi (rijit araç) | FS kuralı | ≥ 60 ° (kalır) |
| V1 | `vd.ride_height_margin` | Yerden yükseklik payı ≥ 25 mm | Başlangıç kuralı | ≥ 25 mm (uyarı) |
| V2 | `vd.mechanical_grip_vs_target` | Statik yükte mekanik tutunma ↔ hedef yanal ivme | Tutarlılık | ≥ `targets.lateral_acceleration` (bilgi) |
| V3 | `vd.understeer_band` | Understeer gradyanı K hedef bandında | Tasarım hedefi | ≥ `targets.understeer_gradient_min` (kalır); ≤ `targets.understeer_gradient_max` (kalır) |
| V3 | `vd.critical_speed` | Oversteer: kritik hız ≥ 1,2 × hedef azami hız | Başlangıç kuralı | ≥ 1,2 × `targets.top_speed` (kalır) |
| V3 | `vd.limit_balance_band` | Limit dengesi hedef bandında | Tasarım hedefi | ≥ `targets.limit_balance_min` (kalır); ≤ `targets.limit_balance_max` (kalır) |
| V3 | `vd.mechanical_limit_vs_target` | Aerosuz yanal limit ↔ hedef yanal ivme | Tutarlılık | ≥ `targets.lateral_acceleration` (bilgi) |
| V3 | `vd.local_understeer_near_limit` | Limite yakın yerel K ≥ −1 °/g | Başlangıç kuralı | ≥ -0,9997 °/g (uyarı) |
| V3 | `vd.braked_entry_balance` | Frenle viraja girişte arka önden sonra bırakmalı | Tutarlılık | ≥ 0 g (uyarı) |
| V4 | `vd.roll_moment_arm` | Yalpa moment kolu > 50 mm | Başlangıç kuralı | > 50 mm (kalır) |
| V4 | `vd.elastic_share_feasible` | LLTD hedefi elastik olarak kurulabilir | Tutarlılık | > 2 % (kalır); < 98 % (kalır) |
| V4 | `vd.jacking` | Jacking riski: en yüksek RC / CG yüksekliği < %30 | Başlangıç kuralı | < 30 % (uyarı) |
| V5 | `vd.frequency_ratio` | Arka/ön sürüş frekansı oranı 1–1,25 | Başlangıç kuralı | ≥ 1 (uyarı); ≤ 1,25 (uyarı) |
| V5 | `vd.arb_front_feasible` | Ön ARB uygulanabilir (≥ 0) | Tutarlılık | ≥ 0 N·m/° (kalır) |
| V5 | `vd.arb_rear_feasible` | Arka ARB uygulanabilir (≥ 0) | Tutarlılık | ≥ 0 N·m/° (kalır) |
| V5 | `vd.outer_camber_front` | Ön dış teker kamberi hedef ivmede | Başlangıç kuralı | ≤ -0,3 ° (uyarı); ≤ 0 ° (kalır) |
| V5 | `vd.outer_camber_rear` | Arka dış teker kamberi hedef ivmede | Başlangıç kuralı | ≤ -0,3 ° (uyarı); ≤ 0 ° (kalır) |
| V6 | `fs.turning_diameter_target` | Dönüş çapı ≤ parkurdaki en dar çap (hedef geometri) | FS kuralı | ≤ `tests.hairpin_diameter` (kalır) |
| V6 | `vd.steering_wheel_angle_target` | Hedef simit kilit açısı ≤ 120° | Başlangıç kuralı | ≤ 120 ° (uyarı) |
| V7 | `vd.kingpin_inclination` | KPI ≤ 8° (arkadan itişli araç) | Kaynak | ≤ 8 ° (uyarı) |
| V7 | `vd.scrub_radius` | |Scrub yarıçapı| ≤ 40 mm | Başlangıç kuralı | ≤ 40 mm (uyarı) |
| V7 | `vd.mechanical_trail` | Mekanik iz 5–40 mm | Başlangıç kuralı | ≥ 5 mm (uyarı); ≤ 40 mm (uyarı) |
| V7 | `vd.pneumatic_trail_share` | Limit hissi: pnömatik iz payı ≥ %25 | Başlangıç kuralı | ≥ 25 % (uyarı) |
| V7 | `vd.outer_camber_with_steer` | Dış ön kamber, direksiyon dahil, hedef ivmede | Başlangıç kuralı | ≤ -0,3 ° (uyarı); ≤ 0 ° (kalır) |
| V8 | `vd.ackermann_realized` | Gerçekleşen Ackermann hedefin ±10 puanında | Tasarım hedefi | ≤ 10 % (kalır) |
| V8 | `vd.lock_angle_realized` | Gerçekleşen kilit açısı ≥ hedef − 0,5° | Tasarım hedefi | ≥ `steering.max_inner_angle_target` − 0,5 ° (kalır) |
| V8 | `vd.steering_ratio_realized` | Gerçekleşen direksiyon oranı hedefin ±0,3'ünde | Tasarım hedefi | ≤ 0,3 (kalır) |
| V8 | `fs.turning_diameter_realized` | Gerçekleşen dönüş çapı ≤ parkurdaki en dar çap | FS kuralı | ≤ `tests.hairpin_diameter` (kalır) |
| V8 | `vd.transmission_angle` | Rot–kol iletim açısı ≥ 35° | Başlangıç kuralı | ≥ 35 ° (uyarı) |
| V8 | `vd.steering_wheel_angle_realized` | Gerçekleşen simit açısı (ortadan kilide) ≤ 120° | Başlangıç kuralı | ≤ 120 ° (uyarı) |
| V8 | `vd.steering_torque` | Hedef ivmede simit torku ≤ sınır | Tasarım hedefi | ≤ `targets.max_steering_torque` (kalır) |
| V8 | `vd.parking_torque` | Duran araçta (fren açık) simit torku ≤ sınır | Tasarım hedefi | ≤ `targets.max_steering_torque` (uyarı) |
| V9 | `hardpoints.kingpin_inclination` | Sert noktalardan KPI ↔ V7 hedefi (±0,3°) | Tutarlılık | ≤ 0,3 ° (kalır) |
| V9 | `hardpoints.caster` | Sert noktalardan kaster ↔ V7 hedefi (±0,3°) | Tutarlılık | ≤ 0,3 ° (kalır) |
| V9 | `hardpoints.kingpin_offset` | Göbekte kingpin ofseti ↔ V7 hedefi (±2 mm) | Tutarlılık | ≤ 2 mm (kalır) |
| V9 | `hardpoints.caster_offset` | Göbekte kaster ofseti ↔ V7 hedefi (±2 mm) | Tutarlılık | ≤ 2 mm (kalır) |
| V9 | `hardpoints.roll_center` | Sert noktalardan ön roll center ↔ V4 hedefi (±5 mm) | Tutarlılık | ≤ 5 mm (kalır) |
| V9 | `hardpoints.camber_recovery` | Sert noktalardan kamber geri kazanımı ↔ V4 hedefi (±0,05) | Tutarlılık | ≤ 0,05 (kalır) |
| V9 | `hardpoints.steering_arm_length` | Sert noktalardan direksiyon kolu ↔ V8 (±2 mm) | Tutarlılık | ≤ 2 mm (kalır) |
| V9 | `hardpoints.steering_arm_angle` | Sert noktalardan direksiyon kolu açısı ↔ V8 (±1°) | Tutarlılık | ≤ 1 ° (kalır) |
| V9 | `hardpoints.rack_x` | Sert noktalardan kremayer konumu ↔ V8 (±2 mm) | Tutarlılık | ≤ 2 mm (kalır) |
| V9 | `hardpoints.rack_y` | Sert noktalardan kremayer iç mafsal aralığı ↔ V8 (±2 mm) | Tutarlılık | ≤ 2 mm (kalır) |
| V9 | `vd.bump_steer` | Bump steer: ±25 mm'de toe değişimi ≤ 0,1° (0,25° üstü kalır) | Başlangıç kuralı | ≤ 0,1 ° (uyarı); ≤ 0,25 ° (kalır) |
| V9 | `vd.understeer_band_with_roll_steer` | Understeer gradyanı (ön roll steer dahil) hedef bandında | Tasarım hedefi | ≥ `targets.understeer_gradient_min` (kalır); ≤ `targets.understeer_gradient_max` (kalır) |
| V9 | `vd.ball_joints_in_rim` | Rotiller jant içinde (10 mm gövde payıyla) | Başlangıç kuralı | ≤ `wheel.rim_inner_radius` − 10 mm (kalır) |
| V9 | `vd.pushrod_angle` | Pushrod yatayla ≥ 20° | Başlangıç kuralı | ≥ 20 ° (uyarı) |
| V9 | `hardpoints.rear_roll_center` (VEP) | Sert noktalardan arka roll center ↔ V4 hedefi (±5 mm) | Tutarlılık | ≤ 5 mm (kalır) |
| V9 | `hardpoints.rear_camber_recovery` (VEP) | Sert noktalardan arka kamber geri kazanımı ↔ V4 hedefi (±0,05) | Tutarlılık | ≤ 0,05 (kalır) |
| V9 | `vd.rear_bump_steer` (VEP) | Arka bump steer: ±25 mm'de toe değişimi ≤ 0,1° (0,25° üstü kalır) | Başlangıç kuralı | ≤ 0,1 ° (uyarı); ≤ 0,25 ° (kalır) |
| V9 | `vd.understeer_band_with_both_roll_steer` (VEP) | Understeer gradyanı (ön ve arka roll steer dahil) hedef bandında | Tasarım hedefi | ≥ `targets.understeer_gradient_min` (kalır); ≤ `targets.understeer_gradient_max` (kalır) |
| V9 | `vd.rear_ball_joints_in_rim` (VEP) | Arka rotiller jant içinde (10 mm gövde payıyla) | Başlangıç kuralı | ≤ `wheel.rim_inner_radius` − 10 mm (kalır) |
| V9 | `vd.rear_pushrod_angle` (VEP) | Arka pushrod yatayla ≥ 20° | Başlangıç kuralı | ≥ 20 ° (uyarı) |
| V9 | `hardpoints.motion_ratio_front` (VEP) | Rocker geometrisinden ön hareket oranı ↔ V5 girdisi | Tutarlılık | ≤ 0,02 (uyarı), ≤ 0,05 (kalır) |
| V9 | `hardpoints.motion_ratio_rear` (VEP) | Rocker geometrisinden arka hareket oranı ↔ V5 girdisi | Tutarlılık | ≤ 0,02 (uyarı), ≤ 0,05 (kalır) |
| S1 | `mass.total_vs_budget` | Entegre kütle ≤ VD kütle bütçesi | Tasarım hedefi | ≤ `vehicle.mass_total` + 0,5 kg (kalır) |
| S1 | `mass.front_fraction` | Entegre ağırlık dağılımı VD hedefinin ±1 puanında | Tasarım hedefi | ≤ 1 % (kalır) |
| S1 | `mass.cg_height` | Entegre CG yüksekliği ≤ VD hedefi + 5 mm | Tasarım hedefi | ≤ `vehicle.cg_height` + 5 mm (kalır) |
| S2 | `chassis.torsion_lltd_shift` | Şasi esnemesiyle LLTD kayması ≤ 1 puan | Tasarım hedefi | ≤ 1 % (kalır) |
| S2 | `chassis.torsion_reference` | Burulma katılığı ≥ 4,07 kN·m/° (küçük formül aracı referansı) | Kaynak | ≥ 4070 N·m/° (uyarı) |
| A1 | `aero.skidpad_vs_target` | Skidpad yanal ivmesi ≥ hedef | Tasarım hedefi | ≥ `targets.lateral_acceleration` (kalır) |
| A1 | `aero.understeer_band_at_speed` | Hedef azami hızda K hedef bandında | Tasarım hedefi | ≥ `targets.understeer_gradient_min` (kalır); ≤ `targets.understeer_gradient_max` (kalır) |
| A1 | `aero.limit_balance_at_speed` | Hedef azami hızda limit dengesi ≥ alt sınır | Tasarım hedefi | ≥ `targets.limit_balance_min` (kalır) |
| A1 | `aero.ride_height_compression` | Aero sıkışması ≤ yerden yükseklik − 10 mm | Başlangıç kuralı | ≤ `vehicle.ride_height` − 10 mm (kalır) |
| A2 | `aero.efficiency` | Aero verimi CL·A / CD·A ≥ 1,5 | Başlangıç kuralı | ≥ 1,5 (uyarı) |
| P1 | `fs.displacement` | Silindir hacmi ≤ 710 cm³ | FS kuralı | ≤ 710 cm³ (kalır) |
| P1 | `fs.restrictor_diameter` | Restriktör çapı ≤ 20 mm (benzin) | FS kuralı | ≤ 20 mm (kalır) |
| P1 | `powertrain.power_vs_restrictor` | Azami güç ≤ 1,05 × restriktör güç tahmini | Tutarlılık | ≤ 1,05 × `restrictor.power_limit` (uyarı) |
| P1 | `powertrain.torque_curve_consistent` | Tork eğrisi tutarlı | Tutarlılık | ≥ 1 (kalır) |
| P1 | `powertrain.launch_speed` | Kalkış devri < devir sınırı | Tutarlılık | < `powertrain.max_engine_speed` (kalır) |
| P2 | `powertrain.top_speed` | Azami hız ≥ hedef | Tasarım hedefi | ≥ `targets.top_speed` (kalır) |
| P2 | `powertrain.acceleration_time` | 75 m hızlanma süresi ≤ hedef | Tasarım hedefi | ≤ `targets.acceleration_time` (kalır) |
| P2 | `powertrain.launch_traction` | Kalkışta itme ≤ 1,25 × çekiş sınırı | Başlangıç kuralı | ≤ 1,25 × `acceleration.traction_limit_at_rest` (uyarı) |
| P2 | `powertrain.gears_decreasing` | Vites oranları azalan sırada | Tutarlılık | ≥ 1 (kalır) |
| P2 | `powertrain.top_speed_vs_straight` | Hedef azami hız ≤ 1,15 × 80 m düzlük sonu hızı | Başlangıç kuralı | ≤ 1,15 × `acceleration.speed_at_simulation_end` (bilgi) |
| P3 | `powertrain.endurance_fuel` | Depo ≥ dayanıklılık yakıtı + %10 | Başlangıç kuralı | ≥ 1,1 × `endurance.fuel_volume` (kalır) |
| S3 | `brakes.front_locks_first` | Önce ön aks kilitlenmeli | Tutarlılık | ≥ `braking.ideal_front_share` (kalır) |
| S3 | `brakes.efficiency` | Fren dağılımı ideale göre ≤ 5 puan önde | Başlangıç kuralı | ≤ 5 % (uyarı) |
| S3 | `brakes.pedal_force` | Dört teker kilidi için pedal kuvveti ≤ rahat pedal kuvveti | Tasarım hedefi | ≤ `brakes.max_pedal_force` (kalır) |
| S3 | `brakes.caliper_clearance` | Kaliper ile jant arası boşluk ≥ 3 mm | Başlangıç kuralı | ≥ 3 mm (kalır) |
| S3 | `brakes.caliper_vs_disc` | Kaliper dış yarıçapı ≥ disk etkin yarıçapı + 20 mm | Tutarlılık | ≥ `brakes.disc_effective_radius_front` + 20 mm (uyarı) |
| S3 | `brakes.line_pressure` | Tam kilitte hat basıncı ≤ 120 bar | Başlangıç kuralı | ≤ 120 bar (uyarı) |
| S3 | `brakes.bar_dry` | Balans çubuğu: kuruda önce ön kilitlenebilmeli | Tutarlılık | ≥ `braking.ideal_front_share` (kalır) |
| S3 | `brakes.bar_wet` | Balans çubuğu: ıslak zemin ayarına inebilmeli | Tutarlılık | ≤ `braking.wet_ideal_front_share` + 1 % (uyarı) |
| S3 | `brakes.master_stroke` | Ana merkez strok kullanımı ≤ %80 | Başlangıç kuralı | ≤ 80 % (kalır) |

Gösterimde `°/g` ve `g`, 9,80665 m/s² ile çevrilir; Gate VD eşikleri 9,81 ile yazıldığı için −1 °/g gibi bir sınır
−0,9997 °/g görünür (K-007).

## Gate VD'den taşınmayan kontroller

| Gate VD kontrolü | Sebep |
| --- | --- |
| V2 doğrusal lastik verisinin geçerlilik aralığı, MF 6.1 dosya tutarlılığı | Platform doğrusal lastik modelini kullanmıyor; dosya tutarlılığı `tire_static` tanılamasında |
| V3 limite yakın davranış (1 g'de doğrusal modelle yerel K) | MF 6.1 ile limitin %75–85'inde hesaplanan yerel K (`vd.local_understeer_near_limit`) yerini aldı |
| V5 sürüş katılığı < lastik katılığı; V8 bağlantı tam kilide kadar çalışıyor; P2 en az bir vites | Bunlar modülün çalışma koşulu. Modül hata verir ve bağlı gereksinimler `not_evaluated` olur; `vep check` 1 döner |
| Bilgi metinleri (Ackermann yorumu, spindle, simit torkunun limite yaklaşırken değişimi, geri tepme, geçiş yavaşlaması, pedal yolu, disk sıcaklığı, fren kazancı) | Sınırı olmayan açıklamalar; değerler modül çıktılarında |
| V9 "süspansiyon mekanizması çözülüyor" ve "bağlantı yükleri" | Mekanizma kapanmazsa ya da bağlantı sistemi tekilse modül hata verir; yük değerleri modül çıktısı (sınırsız bilgi) |
| Düzeltme önerileri (`fx`) ve izin verilen aralıklar (`RANGES`) | Öneri motoru olarak ayrıca yapılacak; şimdilik `levers` alanı hangi parametrelerin etkili olduğunu söylüyor |
| Gate başına tekrarlanan kontroller (kütle bütçesi S1/A2/P3, azami hız A2/P2) | Tek gereksinim, `related_gates` ile |
