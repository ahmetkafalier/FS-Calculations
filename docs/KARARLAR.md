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

## K-008 · Faz 1b taşımasındaki farklar (2026-12-23)
1. **Aero kontrol hızı** hedef azami hızdır. Gate VD hedef ile hesaplanan azami hızın küçüğünü alıyordu. FS07C'de
   ikisi aynı (110 km/h). Bu bağ K-009/1 ile kurulmayacak.
2. **Disk ısınmasında duruş hızı** hedef azami hızdır; Gate VD hesaplanan azami hızı (113,4 km/h) kullanıyordu.
3. **Islak zemin:** azami yavaşlama μ'nün ıslak oranıyla ölçeklendiği kapasite eşitliğinden çözülür; Gate VD
   kuru azami yavaşlamayı 0,65 ile çarpıyordu.
4. **Sabitler parametre oldu:** hava yoğunluğu (`environment.air_density`, Gate VD 1,2) ve frenle giriş yavaşlaması
   (`tests.corner_entry_deceleration`, Gate VD 0,5 g). İçe aktarıcı bunları Gate VD değerleriyle yazar.
5. **Tasarım kontrolleri taşınmadı.** Gate VD'nin "hedef bandında mı" kontrolleri (gate'ler) uygulama katmanında,
   ayrı bir gereksinim/doğrulama sistemi olarak yeniden kurulacak. Modüller yalnız fiziksel olarak uygulanamaz ya da
   model dışı durumlar için tanılama üretir (ör. negatif ARB, sürüş katılığı ≥ lastik katılığı, önce arka kilitlenme).

## K-009 · Faz 1c taşımasındaki farklar (2026-12-23)
1. **Aero ve fren modülleri güç aktarmaya bağlanmadı.** Aero kontrolü ve disk ısınması hedef azami hızla
   (`targets.top_speed`) yapılır. Sebep: fren ya da aero çalışan biri motor verisi girmeden analiz alabilsin; bir
   tasarım hedefine göre boyutlandırma da mühendislik açısından geçerli. Hesaplanan azami hızın hedefi karşılayıp
   karşılamadığını `powertrain.top_speed` gereksinimi kontrol eder (K-010).
2. **Azami hız** kök bulmayla çözülür; Gate VD 0,25 m/s'lik ızgarada son pozitif artık kuvveti alıyordu. FS07C'de
   araç son viteste devir sınırında: 31,56 m/s (Gate VD 31,50).
3. **Restriktör** ψ(γ) kapalı formdan hesaplanır; Gate VD γ = 1,4 için 0,5787'ye yuvarlıyordu (göreli fark 6e-6).
4. **Direksiyon kuvvetindeki direksiyon açısı** platformun kararlı-durum aks modeliyle (K-006) ve gerçekleşen
   devrilme momentiyle (yalpa terimi dahil) hesaplanır. Gate VD `W·h` kullanıyordu. FS07C'de ortalama teker açısı
   9,2897° (Gate VD 9,2878°); farkın çoğu K-006'dan, `W·h` ile platform 9,2901° veriyor.
5. **Koda gömülü sabitler parametre oldu:** tork eğrisi biçimi (1500 rpm, 0,45 ve 0,85 oranları), teker ve aktarma
   ataleti (0,6 kg·m²), restriktör ve yakıt değerleri (Cd, p₀, T₀, γ, R, AFR, LHV, η_th, yakıt yoğunluğu), yuvarlanma
   direnci (0,015) ve test mesafeleri (75 m, 0,3 m, 80 m, 22 km). İçe aktarıcı bunları Gate VD değerleriyle ve
   "Gate VD varsayımı" notuyla yazar. Tork eğrisi bir dinamometre eğrisi değil; ölçüm gelince eğri tablosu desteği
   eklenecek.
6. **Mekanizma çözülemezse modül hata verir.** Gate VD'de ilk adım başarısız olunca kod çöküyordu (KNOWN_ISSUES).
   Platform hangi kremayer yolunda çözümün koptuğunu söyleyen bir hata verir; bağlı modüller BLOCKED olur.
7. **Hızlanma izi (zaman–hız eğrisi) ve vites anları** çıktı değil; çıktılar skaler. Eğri çıktıları arayüz fazında
   eklenecek.

## K-010 · Tasarım kontrolleri ayrı bir gereksinim katmanı (2026-12-23)
1. Gate VD'nin `checks()` kontrolleri modüllerden ayrı, bildirimsel bir katalogda (`vep_core.requirements`). Modül
   fiziği hesaplar; kabul kararını gereksinim verir. Bu yüzden Faz 1c'de modüllere eklenen hedef tanılamaları
   (azami hız ↔ hedef, restriktör gücü, iletim açısı < 40°) kaldırıldı. İletim açısındaki 40° eşiği Gate VD'de
   yoktu (35°), bir hataydı.
2. Takımın seçtiği eşikler parametre oldu (`targets.understeer_gradient_min/max`, `targets.limit_balance_min/max`,
   `targets.acceleration_time`, `targets.max_steering_torque`); revizyon sistemiyle izlenir. FS kuralları, kaynak
   değerleri ve başlangıç kuralları gereksinimde sabit; dayanakları `basis` alanında. Proje bazında sabit eşik
   değiştirme henüz yok.
3. Eksik girdi ya da çalışmayan modül, gereksinimi `not_evaluated` yapar. Geçti sayılmaz.
4. Gate VD'nin 102 kontrolünden 66'sı gereksinim oldu; geri kalanlar ve sebepleri `docs/GEREKSINIMLER.md`'de.
5. Aks limiti kök bulucusunun üst sınırı 40 m/s²'den 100 m/s²'ye çıkarıldı. Yüksek aero yükünde (CL·A 4,5, %60 ön)
   ön aks limiti 40 m/s²'yi aşınca `aero_performance` hata veriyordu. Bir çözücü aralığı; fizik değişmedi.

## K-011 · Arayüz teknolojisi ve veri akışı (2026-12-23)
1. Vite + React 19 + TypeScript + Tailwind 4; Radix (diyalog), Lucide, KaTeX. shadcn bileşenleri CLI ile üretilmedi,
   aynı tarzda elle yazıldı: az sayıda bileşen gerekiyor ve her biri depoda okunabilir.
2. Arayüz mühendislik hesabı yapmaz; gösterim birimine çevirme ve biçimlendirme Python tarafında
   (`vep_core.views`). Böylece API, komut satırı ve önizleme aynı sayıları gösterir.
3. Parametre değişiklikleri bekleyen listesinde toplanır ve tek revizyon olarak kaydedilir. Sebep zorunlu, veri
   kaynağı her değişiklikte seçilir; kabul aralığı dışı değer arayüzde girilemez, sunucu da reddeder.
4. Sunucu yoksa arayüz `snapshot.json`'u salt okunur açar (önizleme modu). Değişiklik ve analiz düğmeleri kapalı.
5. Hesap sonuçları sayfası (KaTeX) ayrı parça olarak yüklenir; ana paket 108 kB gzip.

## K-012 · Senaryolar ve karşılaştırma (2026-12-23)
1. Senaryo yalnız farklarını tutar (veri modeli Faz 1'den beri böyle). Senaryo oluşturmak revizyon değildir;
   farkları değiştirmek, kopyalamak ve kaldırmak revizyondur ve kapsamı senaryo kimliğidir.
2. Karşılaştırmada ilk senaryo referanstır. Değerler göreli 1e-9'dan fazla ayrışıyorsa "farklı" sayılır. Her senaryo
   tam analizden geçer; modül önbelleği aynı girdili modülleri yeniden hesaplamaz (FS07C, 4 senaryo ≈ 0,3 s).
3. En fazla altı senaryo: tablo okunabilirliği ve hesap süresi için.
4. Arayüzde değiştirilen içe aktarılmış değerin kaynağı "İçe aktarılmış" olarak bırakılmaz; öneri hedeflerde
   "Tasarım hedefi", diğerlerinde "Tahmini". Kaynak hâlâ kişinin seçimidir.

## K-013 · Öneri motoru (2026-12-23)
1. Tek parametreli arama; çok parametreli optimizasyon yok. Sonuç her zaman açıklanabilir: "şu parametre şu değere,
   şu yan etkiyle". Çok parametreli arama sonuçları kişinin anlayamayacağı kombinasyonlar verebilir.
2. Motor kaydetmez; öneri bekleyen değişikliğe eklenir, sebep ve kaynakla kişi kaydeder.
3. Önerilen değer gösterim biriminde yuvarlanır ve yuvarlanmış hâli yeniden doğrulanır; doğrulanamayan öneri
   verilmez.
4. Modül önbelleği en son kullanılan 4096 kayıtla sınırlandı (taramalar çok giriş üretir).
5. Önizleme dosyası geçmeyen gereksinimlerin önerilerini ve dört parametrenin (LLTD, balans, c faktörü, aero dengesi)
   taramasını önceden hesaplanmış taşır.

## K-014 · Rapor (2026-12-23)
1. Biçim tek dosyalık HTML; PDF tarayıcının yazdırmasıyla. Python tarafına PDF bağımlılığı (WeasyPrint vb.)
   eklenmedi; yazdırma stilleri (A4, sayfa kırılımı) CSS'te.
2. Rapor hesap yapmaz; görünüm katmanının ve öneri motorunun çıktılarını dizer. Bu yüzden arayüz, komut satırı ve
   rapor aynı sayıları verir.
3. Başlıkta "hazırlayan" kişinin yazdığı metindir; platform kimseyi kendiliğinden yazar yapmaz. Bütün metin
   HTML kaçışından geçer.
4. Denklemler KaTeX CDN'den; ağ yoksa LaTeX kaynağı kalır. KaTeX'i rapora gömmek ~1 MB eklerdi.

## K-018 · Sunucu kurulumu: takım şifresi, eşzamanlı yazma (2026-12-23)
1. **Kullanıcı sistemi yok** (proje sahibinin kararı). Dışarıya açık kurulumda takımın tek bir şifresi var
   (`VEP_TEAM_PASSWORD`); veri taşıyan bütün uçlar oturum çerezi ister. Çerez durumsuz ve imzalı (HMAC-SHA256, 30 gün);
   şifre değişince oturumlar düşer. Hatalı deneme IP başına sınırlı. Şifre tanımlı değilse koruma kapalı (yerel
   kullanım) ve `vep serve --host 0.0.0.0` uyarı basar.
2. **Değişikliği kimin yaptığı** revizyondaki "Yapan" alanıdır; hesap olmadığı için doğrulanmaz.
3. **Yazmalar sıraya girer.** GET dışındaki veri istekleri çalışma alanındaki bir dosya kilidiyle (`flock`) tek tek
   işlenir; birden çok süreçte de geçerli (Passenger). İstemci gördüğü revizyonu (`base_revision`) gönderir; arada
   başkası kaydettiyse 409 döner, arayüz en son hâli yükler ve bekleyen değişiklikleri korur.
4. **İki kurulum yolu:** paylaşımlı hostingte cPanel "Setup Python App" (Passenger, `a2wsgi` köprüsü) ya da VPS'te
   Docker + Caddy (otomatik HTTPS). WordPress sitesine dokunulmaz; VEP `vep.duzmuhendis.com` alt alan adında çalışır.
   Ayrıntı: `docs/KURULUM.md`.

## K-017 · Gate akışı ve kilitler (2026-12-23)
1. **Gate yapısı Gate VD'den.** 18 gate, 4 departman (VD, Şasi, Aero, Güç aktarma), ön koşullar (`req`) ve gate
   açıklamaları Gate VD `domain/gates.ts`'ten (`vep_core/gates.py`). Parametrenin gate'i, Gate VD anahtarının içe
   aktarıcıdaki eşlemesinden gelir; Gate VD'de olmayan VEP parametreleri `_EXTRA` ile bağlanır (lastik dosyası V2, arka
   sert noktalar V9, motor ve yakıt sabitleri P1–P3). Ortam sabitleri ve test koşulları gate'e bağlı değildir.
2. **Kurallar Gate VD `gateEngine` ile aynı.** Gate, departmanındaki önceki gate'ler ve `req` listesi kilitliyse
   kullanılabilir. Kilit açılınca artık kullanılabilir olmayan kilitli gate'ler de açılır (`settle`); FS07C'de lastik
   kilidi 13 bağlı gate'i açar, Gate VD kaydıyla aynı.
3. **Kilitleme koşulu.** Gate'in gereksinimlerinde "kaldı" yoksa kilitlenir; uyarılar kabul edilerek kilitlenir ve
   kabul edilen uyarılar revizyon sebebine yazılır. VEP farkları: "değerlendirilemedi" ve yer tutucuya dayanan (geçici)
   sonuç da kilidi engeller (eksik ya da uydurma veriyle onay yok, K-016).
4. **Kilitli gate'in parametresi kilit açılmadan değişmez.** Kontrol tek yerde, `ProjectSession.change`'te: komut
   satırı, API ve arayüz aynı kurala bağlı. `unlock=True` verilirse o gate'ler ve bağlıları aynı revizyonda açılır;
   API 409 döner, arayüz onay ister. Kilit değişiklikleri revizyona (`lock_changes`) yazılır.
5. **İçe aktarılan Gate VD kilitleri olduğu gibi alınır** (kural dışı kalanlar düşer). VEP gereksinimleri o an
   kilidi karşılamıyorsa gate "kilitli · kural karşılanmıyor" (`stale`) gösterilir; FS07C'de V9 (arka gereksinimler).
   Kilit, sonuçlar değişince kendiliğinden açılmaz; gösterilir.
6. **Senaryolar kilitsiz başlar.** Senaryo bir deneme alanıdır; kilitler kapsam başına tutulur (`project.locks`), bir
   senaryoda yeniden onaylanabilir. Temel sette yapılan değişiklik senaryo kilitlerini denetlemez.
7. **Arayüzde Gate akışı** Gate VD'deki gibi: kullanılabilir ve kilitsiz gate'in değerleri düzenlenir, kilitlenince
   sıradaki gate açılır. Parametreler sayfası serbest düzenlemeyi korur; kilitli değer için kaydederken onay ister.

## K-016 · Yer tutucu veri ve arka köşe (2026-12-23)
1. **Yer tutucu ayrı bir veri kaynağıdır** (`DataSource.PLACEHOLDER`, "Yer tutucu"). Gerçek verisi henüz olmayan
   parametreye akışı çalıştırmak için konur; tahmini değerden farkı, kimsenin savunmadığı bir değer olmasıdır.
   Proje sahibi arka sert noktaları sonra girmek üzere yer tutucu istedi.
2. **Geçicilik yayılır.** Motor her modül çalıştırmasına doğrudan ya da üst modüller üzerinden dayandığı yer tutucu
   parametreleri yazar (`placeholder_inputs`). Gereksinim sonucu da bunları taşır (`provisional`); boş değilse sonuç
   geçicidir. Durum (geçti/kaldı) değişmez, ama komut satırında, arayüzde (genel bakış bandı, gate kutusu,
   gereksinim satırı, eğri kartı) ve raporda "GEÇİCİ" yazar.
3. **Yer tutucu sessizce gerçek veriye dönüşmez.** `vep fill-placeholders` yalnız eksik parametreyi doldurur, var
   olanın üzerine yazmaz. "Sert noktalardan güncelle" önerisi yer tutucudan hesaplanan değerleri listeler ama
   bekleyenlere eklemez. Yer tutucu parametre düzenlenince önerilen kaynak "Tasarım hedefi" olur (kişi değiştirebilir).
4. **FS07C arka yer tutucusu** (`data/placeholders/fs07c_rear_hardpoints.json`): ön köşenin oranları arka ize ve aks
   mesafesine taşındı; iç mafsal yükseklikleri girilen arka roll center (51 mm) ve kamber geri kazanımını (0,45),
   toe link iç yüksekliği sıfır bump steer'i verecek şekilde çözüldü. Bu yüzden arka tutarlılık gereksinimlerinin
   geçmesi doğrulama değildir.
5. **Arka köşe ön köşeyle aynı çözücü** (`_Corner`); noktalar arka aks merkezine taşınır (x' = x + L), rot yerine sabit
   toe link. Ön noktaları arka aksa taşıyınca bütün geometri çıktıları 1e-9 içinde aynı (birim test).
6. **Arka roll steer işareti:** K_rs = (ε_f − ε_r)·φ' (Gillespie 8.3). Dış arka tekerin toe-out'u arka aksı dönüşün
   dışına çevirir, oversteer ekler; katkı −(dδ_r/dz)·(t_r/2)·φ'. Gate VD'deki "ön roll steer dahil" gereksinimi
   değişmedi; arka dahil olanı ayrı gereksinim (`vd.understeer_band_with_both_roll_steer`).
7. **VEP eklentisi gereksinimler** (`VEP_EXTENSIONS`, `gatevd` alanı boş): Gate VD regresyonu bunları atlar; Gate VD'den
   içe aktarılan projede arka sert nokta olmadığından "değerlendirilemedi" olurlar ve `rear_suspension_kinematics`
   eksik girdiyle başarısız olur (`vep analyze` çıkış kodu 1). Sessiz varsayılan yok.
8. **Kinematik eğrileri modül çıktısı değil, görünüm** (`views.kinematic_curves`, `GET /view/curves`): motor
   çıktıları skaler (K-009/7). Aynı çözücüyle, tekerlek yolu −30…+30 mm (2,5 mm) ve yalpa 0…3° (0,25°). Yalpada dış
   teker z = +(t/2)·tanφ, yere göre kamber γ(z) + φ; iç teker z = −(t/2)·tanφ, γ(z) − φ.

## K-015 · Sert noktalar ve kinematik (2026-12-23)
1. Sert noktalar `hardpoints.*` altında 3 bileşenli vektör parametre (m). Koordinat sistemi Gate VD ile aynı: x
   ileri, y sola, z yukarı, orijin ön aks merkezinin zemindeki izdüşümü; sol ön köşe. İçe aktarıcı Gate VD'nin
   `a1x/a1y/a1z` gibi üçlülerini birleştirir.
2. `suspension_kinematics` ve `link_loads` Gate VD `suspension3d` ve `linkLoads` ile aynı çözümü kullanır. Newton
   toleransları metre cinsine çevrildi (1e-6 mm → 1e-9 m); dört vakada kinematik 1e-6, yükler 1e-12 göreli
   içinde aynı.
3. **Pushrod açısı yatay düzlemle ölçülür.** Gate VD açıyı düşeyle hesaplayıp mesajda "yatayla" diyordu ve "≥ 20°"
   kontrolü bu yüzden niyetin tersini yapıyordu (neredeyse dikey pushrod'da uyarı). Proje sahibinin onayıyla Gate VD'de
   de düzeltildi (FIX-1, e075a3c); referans dosyası yeni tanıma göre. FS07C: yatayla 54,4°, geçiyor.
4. **Hesap zinciri otomatik bağlanmadı.** KPI, kaster, roll center, kamber geri kazanımı ve direksiyon kolu
   değerleri tasarım parametresi olarak kalır; denge ve direksiyon modülleri bunları kullanır. Sebep: sert noktalar
   tasarımın geç bir aşamasında gelir ve erken aşamada bu analizler sert noktasız çalışabilmeli; aynı büyüklüğün iki
   kaynağı olmamalı. Bunun yerine (a) V9 gereksinimleri hesaplanan ile girilenin toleransta olduğunu kontrol eder,
   (b) `views.derived_updates` farklı olanları "Hesaplanmış" kaynağıyla ve analiz kimliği notuyla güncelleme önerisi
   olarak verir; kişi kaydeder.
5. Öneri motoru vektör parametrelerin bileşenleriyle çalışır (`kimlik[z]`). Koordinatlarda arama aralığı mevcut
   değer ± 100 mm (tarama ± 30 mm); önce mevcut değerin yakınında, bulamazsa bütün aralıkta arar (dar pencereler
   kaçmasın).
6. `steering_effort` 1.1.0: dış ve iç teker yanal kuvvetleri çıktı oldu (bağlantı yükleri için). Önceki çıktılar
   değişmedi.

## K-007 · Yerçekimi açık bir parametre (2026-12-23)
**Bağlam:** Gate VD sabit G = 9,81 kullanıyor; standart değer 9,80665. **Karar:** `environment.gravity` proje
parametresi. Gate VD içe aktarımı 9,81 yazar ve Gate VD'deki "°/g", "g" değerlerini 9,81 ile çevirir; böylece Gate VD
sonuçları birebir üretilir. Gösterimdeki "g" birimi her zaman g_n = 9,80665'tir; bu yüzden içe aktarılan 1,5 g hedef
gösterimde 1,5005 g görünür.

## K-019 · Arka bağlantı yükleri ve 3B sert nokta görünümü (2026-12-23)
1. `rear_link_loads` 1.0.0 ön köşedeki `link_loads` ile aynı 6 × 6 denge çözücüsünü arka köşede kullanır (rot yerine
   toe link). Yük durumları ön köşenin karşılığıdır:
   - Viraj, dış arka teker: F_z = statik köşe yükü + arka aero payının yarısı + (1 − LLTD)·M'·a_y / t_r. Yanal kuvvet,
     arka aks ihtiyacı m_r·a_y'nin dış ve iç teker kapasitesi oranındaki payı.
   - Azami fren: F_z = (W_r − W·(D/g)·h/L)/2; fren kuvveti o yükteki lastik tepe boyuna kuvveti.
   - Tümsek: 3 × statik köşe yükü (ön köşedeki katsayı).
   Gate VD'de karşılığı yok; doğrulama düzeyi "tutarlılık testi". Yer tutucu arka noktalarla sonuçlar geçicidir.
2. 3B görünüm sunucudan konumları alır (`POST /view/poses`): her aks için sabit noktalar ve −30…+30 mm (5 mm)
   tekerlek yolunda hareketli noktalar (rotiller, rot/toe link dış ucu, pushrod dış ucu, teker merkezi, dönme ekseni,
   toe, kamber). Geometri arayüzde yeniden hesaplanmaz; kinematikle aynı çözücüden gelir.
3. Bekleyen (kaydedilmemiş) sert nokta değişiklikleri `overrides` olarak gönderilir ve görünümde önizlenir; hiçbir şey
   kaydedilmez.
4. Teker yüklü yarıçapta şematik bir halkadır, jant ve lastik genişliği temsili. Sağ köşeler sol köşenin aynasıdır
   (K-015/1: tasarım simetrik kabul ediliyor).
5. Three.js ayrı parça olarak yüklenir (yaklaşık 140 kB gzip); ana paket büyümez. WebGL yoksa kart açıklama gösterir.

## K-020 · 3B görünümde yükler, tablodan sert nokta girişi, proje yedeği (2026-12-23)
1. `POST /view/poses` her aks için `loads` döner: `link_loads` ve `rear_link_loads` çıktıları (statik konum, üç yük
   durumu), analizdeki değerlerin aynısı. Bekleyen sert nokta değişiklikleri yüklere de uygulanır; projede değeri
   olmayan bir parametre ilk kez giriliyorsa yük önizlemesine girmez ve `loads_note` bunu söyler.
2. Arayüzde yük durumu seçilince çubuklar çekme kırmızı, basma mavi renklenir; kalınlık o durumdaki iki akstaki en
   büyük |F|'ye göre ölçeklenir. Yükler statik konumda hesaplandığı için yük görünümünde tekerlek yolu sıfıra kilitlenir.
   |F| < 1 mN sıfır gösterilir (simetrik geometride sayısal gürültü).
3. Tablodan yapıştırma yalnız bekleyen değişiklik üretir; kayıt her zamanki akıştan geçer (zorunlu sebep, kilit
   onayı, revizyon). Kaynak varsayılanı "Tasarım hedefi" (CAD değeri); kişi "Ölçülmüş" ya da "Tahmini" seçebilir.
   Eşleştirme kimlik, öneksiz kimlik ya da arayüz adıyla; tanınmayan, tekrarlanan ve sayı olmayan satırlar alınmaz
   ve satır numarasıyla gösterilir. Sessiz düzeltme yok.
4. CSV şablonu Türkçe Excel için `;` ayırıcı, ondalık virgül, UTF-8 BOM. Şablon olduğu gibi geri yapıştırılırsa hiçbir
   değer değişmez; x/y/z'si boş bırakılan satırlar atlanır.
5. `GET /projects/{proje}/export` proje klasörünün tamamını zip olarak verir (yedek; nokta ile başlayan dosyalar ve
   bağlantılar hariç). Geri yükleme: zip'i çalışma alanına açmak.

## K-021 · Rocker ve hareket oranı sert noktalardan (2026-12-23)
1. Her köşeye dört yeni sert nokta: rocker pivotu, rocker ekseni üzerinde ikinci nokta, yay-damper rocker ucu,
   yay-damper şasi ucu. Hepsi V9'a bağlı. Rocker ekseni iki noktayla verilir (CAD'den okunması kolay; açı girişi yok).
2. Pushrod iç ucu artık rocker'la döner; boyu sabit. Köşe kinematiği değişmedi (pushrod köşeyi kısıtlamaz, yay esnektir).
   Her z için rocker açısı |R(φ)·P_iç − P_dış(z)| = L_p denkleminden Newton ile çözülür.
3. Hareket oranı katalogdaki tanımla aynı: yay hareketi / tekerlek hareketi, MR = −dL_d/dz (merkezi fark, h = 0,5 mm).
   Basmada pozitif; negatif çıkarsa yay basmada uzuyor demektir ve tutarlılık gereksinimi kalır.
4. Yeni modüller `rocker_kinematics` ve `rear_rocker_kinematics` 1.0.0: statik ve ±25 mm'de MR, progresyon
   (MR(+25) − MR(−25)) / MR(0), yay-damper boyu ve +25 mm'deki kısalması, rocker dönüşü, kollar ve statik
   yay-damper/pushrod kuvvet oranı (rocker'ın eksen etrafında moment dengesi).
5. Yeni gereksinimler (V9, VEP başlangıç kuralı): geometrik MR ile V5'te girilen MR farkı ≤ 0,02 uyarı, ≤ 0,05 kalır.
   Gerekçe: teker sertliği MR² ile ölçeklenir; 0,72'de 0,02 ≈ %6 teker sertliği. V5'teki yay ve ARB hesapları hâlâ
   girilen MR'yi kullanır; geometriden hesaplananı otomatik kullanmaz (girdi değişmez, uyarı verir).
6. 3B görünümde rocker mor, yay-damper sarı; yük görünümünde yay-damper kuvveti = pushrod kuvveti × kuvvet oranı.
   Eğrilerde MR(z) grafiği.
7. FS07C yer tutucu seti `fs07c_rockers`: eksen boyuna (x), pivot pushrod iç ucundan pushrod'a dik 60 mm içeride,
   yay-damper 200 mm yatay; yay-damper kolu girilen MR'yi (0,72 / 0,76) verecek şekilde çözüldü. Bu yüzden MR
   gereksinimlerinin geçmesi doğrulama değildir.
8. `vep fill-placeholders` set adı verilmezse paketteki tüm setleri tek revizyonda doldurur.

## K-022 · Pushrod dış ucu bağlantısı seçilebilir (2026-12-23)
1. Yeni seçenekli parametreler `hardpoints.front_pushrod_mount` ve `hardpoints.rear_pushrod_mount` (V9): `upright`,
   `lower_arm`, `upper_arm`. FS07C'de pushrod salıncağa bağlı (Ahmet); nokta alt rotile çok yakın olduğu için alt
   salıncak seçildi.
2. Kinematik: salıncağa bağlı pushrod dış ucu, salıncağın pivot ekseni etrafında salıncakla aynı açıyla döner.
   Köşe kinematiği (toe, kamber, RC) değişmez; değişen pushrod dış ucunun yolu ve dolayısıyla rocker hareket oranı.
   FS07C yer tutucu rocker'ıyla upright varsayımı MR'yi yaklaşık %7 yüksek gösteriyordu.
3. Yükler: salıncağa bağlıyken önce upright çözülür (taşıyan salıncağın rotil kuvveti 3 bileşen, diğer salıncağın
   iki bacağı, rot); sonra salıncak: pushrod kuvveti pivot ekseni etrafında moment dengesinden (tam), pivot
   reaksiyonlarının eksene dik bileşenleri moment dengesinden (tam). Eksen boyunca bileşen statik olarak belirsizdir;
   iki burca eşit paylaştırılır (varsayım). Taşıyan salıncağın "bacak" çıktıları pivot reaksiyonunun bacak
   yönündeki bileşenidir; salıncak eğilme de taşır. Taşıyan salıncağın rotili pushrod yükünü de taşır.
4. Bağlantı girilmezse upright kabul edilir (Gate VD modeli) ve `link_loads`, `rear_link_loads`, `rocker_kinematics`,
   `rear_rocker_kinematics` uyarı verir (`pushrod_mount_assumed`). Gate VD'den içe aktarılan projelerin sonuçları
   böylece aynı kalır; fark açıkça görünür.
5. Modül sürümleri: `link_loads`, `rear_link_loads`, `rocker_kinematics`, `rear_rocker_kinematics` 1.1.0.
6. Yer tutucu rocker'lar alt salıncak bağlantısına göre yeniden çözüldü.
7. CLI: `vep set <proje> <parametre> <değer…> --source --reason --author [--unit] [--unlock]` (tek parametre,
   yeni revizyon). Arayüzde seçenekli parametreler listeden seçilir.

## K-023 · Joint tabanlı mekanizma ve kinematik çözücü (2026-12-24)
1. Mekanizma; parçalar (tam bir şasi), noktalar, jointler, sürücüler, teker ve ölçümlerle tanımlanır
   (`vep.mechanism/1`, `vep_core.mbs`). Noktalar sert nokta parametrelerine kimlikle bağlıdır; parametre değişince
   mekanizma da değişir. Türetilmiş noktalar: teker merkezi ve dönme ekseni (köşe çözücüsüyle aynı tanım), bir
   noktaya eklenen ofset (ör. kremayer ekseni yönü) ve sabit koordinat.
2. Joint tipleri ve denklem sayıları: küresel 3, döner 5, kardan 4, silindirik 4, kayar 5, sabit 6, bağlantı çubuğu
   (iki uçta küresel, sabit boy) 1. Denklemler Haug (1989) bölüm 3'teki tanımlar.
3. Çözüm: hareketli gövde başına 6 bilinmeyen (dönme vektörü ve öteleme artımı), sayısal Jacobian, en küçük
   kareler adımlı Newton; kısıt kalıntısı < 1e-12 m. Jacobian yalnız yakınsama yavaşlayınca yenilenir.
4. Serbestlik analizi statik konumda: Grübler (6n − Σ denklem), kısıt Jacobian'ının rankından gerçek serbestlik ve
   gereksiz kısıt sayısı; sürücüsüz serbestlik ve aşırı sürme uyarısı. Gereksiz kısıt kinematiği bozmaz, ileride
   yük çözümünde reaksiyonları belirsiz kılar.
5. Şablon: sert noktalardan çift salıncak (döner pivotlar, küresel rotiller), ön akste kremayer (kayar) ve rot
   (bağlantı çubuğu), arkada şasiye toe link, rocker noktaları varsa rocker (döner) ve pushrod (bağlantı çubuğu,
   K-022 bağlantısına göre). Şablon mevcut köşe çözücüsü ve rocker ile her iki aksta ve üç bağlantı tipinde
   1e-10 içinde aynı sonucu verir.
6. Mekanizma kaydedilmezse şablon kullanılır. Kayıt `project.mechanisms` içinde; her kayıt ya da şablona dönüş
   yeni revizyondur (sebep zorunlu), önceki ve sonraki tanımın tamamı revizyonda saklanır. Mekanizma gate
   kilitlerine bağlı değildir: şimdilik yalnız analiz aracıdır, hesap modüllerine girmez.
7. Süpürme: bir sürücü aralık boyunca değişir, diğerleri sabit; her konumda teker toe ve kamber, ölçümler ve ölçüm
   oranları (−dM/ds, merkezi fark h = 0,5 mm; yay-damper için hareket oranı). Sürücü şablondaki tekerlek yoluysa
   yerleşik çözücüyle en büyük fark verilir.
8. Kapsam dışı (şimdilik): yük çözümü (Lagrange çarpanları; C aşaması), burç esnekliği (D), dinamik (E, yapılmayacak).

## K-024 · Joint çözücüsünde quasi-static yükler (2026-12-24)
1. Statik denge Lagrange çarpanlarıyla: Jᵀλ = Q (Haug 1989, bölüm 6). J kısıt Jacobian'ı (merkezi fark),
   Q dış kuvvetlerin genelleştirilmiş karşılığı; gövde artımlarıyla (ω, δr) δx = ω × (x − r) + δr olduğundan
   Q = [(x − r) × F; F]. En küçük karelerle çözülür; kalıntı büyükse "yükü taşıyamıyor", rank eksikse "gereksiz
   kısıt: reaksiyonlar tek değil (en küçük norm)" uyarısı.
2. Yeni eleman: **yay** (`springs`). Kinematikte kısıt değildir; yük çözümünde o konumdaki boyunda rijit kabul
   edilir ve tekerlek yolu sürücüsünün yerini alır. Kremayer gibi diğer sürücüler kısıt olarak tutulur; taşıdıkları
   kuvvet (kremayer kuvveti) verilir. Şablonda rocker varsa yay-damper yay elemanıdır; rocker yoksa pushrod şasiye
   dayalı yay elemanıdır (yerleşik 6×6 modelinin karşılığı).
3. Çıktılar: her joint için j parçasının i parçasına uyguladığı kuvvet ve joint noktasında moment (döner jointte
   eksene dik moment, iki burcun kuvvet çiftinin toplamıdır); bağlantı çubuğu ve yaylarda eksenel kuvvet (+ çekme).
4. Yük durumları yerleşik modüllerden: `link_loads` ve `rear_link_loads` 1.2.0 her yük durumunun temas kuvvetini
   (x, y, z) çıktı olarak verir; diğer çıktılar değişmedi. Özel kuvvet de girilebilir. Kuvvet teker temas noktasına
   (köşe çözücüsüyle aynı tanım, türetilmiş nokta `contact_patch`) statik konumda uygulanır.
5. Şablon ve statik konumda yerleşik bağlantı yükleriyle karşılaştırma verilir (rot, pushrod, rotil bileşkeleri).

## K-025 · Esneklik (compliance) analizi (2026-12-24)
1. Kurulum ADAMS/Car statik yük testine benzer: rijit konum çözülür; tekerlek yolu (teker merkezi yüksekliği =
   kriko) ve kremayer kısıt olarak tutulur; temas noktasına kuvvet uygulanır. Sonuç, uygulanan yüke karşı **ek**
   esnemedir (esnek elemanların referansı rijit konum, orada kuvvetleri sıfır).
2. Sertlik tanımı (`Stiffness`, her değer kaynak ve notla): eksenli jointte radyal, eksenel (N/m), konik ve burulma
   (N·m/rad); küresel jointte radyal (her yönde); bağlantı çubuğu ve yayda eksenel. Verilmeyen bileşen serbesttir;
   sertliği olmayan joint rijit, sertliği olmayan yay serbest kalır.
3. Çözüm: dış + esnek kuvvetler − Jᵀλ = 0, kalan rijit kısıtlar Φ = 0; KKT-Newton. Esnek kuvvetlerin türevi
   merkezi farkla; kısıt satırları sertlik büyüklüğüne ölçeklenir (çok sert elemanlarda sayısal kayıp olmasın);
   kısıt kuvvetlerinin geometrik sertliği ihmal (yakınsama doğrusal, sonuç kalıntı ölçütüyle denetlenir:
   yükün 1e-7'si + sertlik × 1e-14 m).
4. Çıktılar: teker toe ve kamber değişimi (ve |F| başına), teker merkezi yer değiştirmesi, esnek elemanların sehim
   ve kuvvetleri (dönme yalnız sertliği olan bileşenlerde), rijit joint reaksiyonları, kriko ve kremayer kuvvetleri.
5. Yer tutucu sertlikler (gerçek değil, kırmızı etiketli): rod end + kulak 1e7 N/m radyal, 5e6 N/m eksenel (salıncak
   pivotunda iki adet: radyal 2e7, eksenel 1e7, konik k·s²/2, s pivot açıklığı; rocker yatağı açıklığı 30 mm),
   rotil 2e7 N/m, rot ve pushrod Ø16×1 4130 boru EA/L (E = 205 GPa). Yay-damper sertliği VEP'in hesapladığı
   `roll_stiffness.spring_rate` (kaynak: hesaplanmış). Kremayer rijit kalır.
6. Sertlikler mekanizma tanımında saklanır (kayıt = revizyon). Gate kilitlerine bağlı değildir.

## K-026 · Sistem denetimi ve Bknz (2026-12-24)
1. Denetim sonucu [DENETIM.md](DENETIM.md). Yeniden yazım yapılmadı: doğrulanmış çekirdek korunup sessiz hata
   üreten iki açık kapatıldı (hesaplanan yay sertliğinin eskimesi, kayıtlı mekanizmanın şablondan sapması).
2. **Bknz dizini** (`vep_core.xref`): parametre, modül, çıktı, gereksinim, gate ve mekanizma düğümleri; ilişkiler
   elle tutulmaz, kodun meta verisinden türetilir (modül girdi/çıktıları, gereksinimin `uses`, `levers`, `gate`,
   `related_gates` alanları, gate parametreleri, sert nokta → mekanizma). Her ilişki iki uçtan görünür. Dizin yalnız
   koda bağlıdır, proje verisine değil; motor başına bir kez kurulur.
3. Arayüz: her parametre, gereksinim, modül, çıktı, gate ve mekanizmada "Bknz." düğmesi; sağda panel (güncel
   değer ya da durum, ilişki grupları, geri, "Sayfasına git"); üst çubukta "Ara" ve Ctrl+K (Türkçe harf duyarsız,
   kelime başı eşleşmesi önde; Enter panelde açar, Shift+Enter sayfaya gider).
4. İki kinematik çekirdek korunur: yerleşik köşe çözücüsü gereksinim, öneri ve taramalarda; joint çözücüsü
   mekanizma tanımı, yük ve esneklikte. Eşdeğerlik CI'da test edilir; kayıtlı tanım şablondan saparsa uyarılır.
5. `Stiffness.axial_ref`: hesaplanan sertlik çıktı kimliğiyle saklanır ve analiz anında okunur; elle girilen değer
   ya da "hesaplanmış" dışı kaynak bağı koparır.
6. Rapora "Köşe mekanizmaları" bölümü: tanım (kayıtlı/şablon), serbestlik, gereksiz kısıt, hata ve şablondan fark;
   sertlik tanımlıysa üç yük durumunda Δtoe ve Δkamber. Bu bölüm analiz kaydının dışındadır ve öyle yazılır.
