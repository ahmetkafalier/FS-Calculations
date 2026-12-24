# Bilinen sınırlamalar (Faz 1–1c)

## Kapsam
- Katalogda 159 parametre var. Gate VD'nin yalnız doğrusal lastik modeline ait 7 girdisi `imported_raw` altında ham
  hâliyle duruyor.
- Gereksinimlerde FS kuralı ve başlangıç kuralı eşikleri sabit; proje bazında değiştirilemiyor (K-010/2). Düzeltme
  önerisi (hangi parametre hangi değere) üretilmiyor; yalnız etkili parametreler (`levers`) listeleniyor.
- Gate VD'nin doğrusal lastik modeli taşınmadı. MF 6.1 dosyası olmayan bir Gate VD projesi içe aktarılabilir, ama denge
  modülleri lastik dosyası atanana kadar çalışmaz (eksik girdi hatası verir, sessizce varsayılan kullanmaz).
- Kinematik sol ön (çift salıncak, pushrod, ön rot) ve sol arka köşe (çift salıncak, pushrod, toe link). Arka
  bağlantı yükleri ve 3B görünüm var (K-019). Direksiyonla birlikte bump, sağ-sol asimetrisi ve STEP içe aktarma
  henüz yok.
- 3B görünümde teker şematik (yüklü yarıçapta halka); ARB ve şasi çizilmez.
- Rocker modeli (K-021) ARB bağlantısını, rocker yatağı boşluğunu ve yay-damper uçlarındaki mafsal esnemesini içermez.
  Geometrik MR, V5'teki yay/ARB hesaplarına otomatik girmez; yalnız girilen MR ile karşılaştırılır.
- Pushrod salıncağa bağlıyken (K-022) o salıncağın pivot reaksiyonunun eksen boyu bileşeni iki burca eşit
  paylaştırılır (statik belirsizlik); gerçek paylaşım burç ve bağlantı esnekliğine bağlıdır. Salıncak eğilmesi ayrı
  çıktı olarak verilmez. Yalpa konumu
  gösterilmez, yalnız tekerlek yolu.
- **FS07C arka sert noktaları yer tutucu** (K-016): CAD'den ölçülene kadar arka köşeye dayanan altı gereksinim ve
  arka eğriler geçicidir; arka tutarlılık kontrolleri yer tutucu o hedeflere göre çözüldüğü için zaten geçer.
- Arka yüklü yarıçap öndekiyle aynı alınıyor (ayrı parametre yok).
- Yalpa eğrisi sabit yalpa merkezli: gövde yalpa ederken roll center göçü ve lastik esnemesi hesaba girmiyor.
- KPI, kaster, roll center gibi değerler sert noktalardan kendiliğinden güncellenmez (K-015/4); "sert noktalardan
  güncelle" önerisiyle kaydedilir.
- Gate kilitleri sonuçlar değişince kendiliğinden açılmaz; "kural karşılanmıyor" olarak gösterilir (K-017/5).
  Temel setteki değişiklik senaryo kilitlerini denetlemez (K-017/6).
- Bağlantı yükleri statik; darbe ve yorulma katsayıları, burç esnekliği yok.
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
- Kullanıcı hesabı yok; tek takım şifresi (K-018). "Yapan" alanı doğrulanmaz. Projeler yalnız `VEP_WORKSPACE`
  altından açılır.
- Yazmalar sıraya girer ve eski revizyona dayanan kayıt reddedilir (K-018/3); iki kişi aynı anda aynı değeri
  düzenlerse ikincisi yenileyip yeniden kaydetmelidir (birleştirme yok).
- Docker imajı bu geliştirme ortamında derlenemedi (Docker Hub'a erişim yok); aynı paket temiz bir sanal ortamda
  kurulup `uvicorn vep_api.asgi:app` ile, cPanel giriş noktası da WSGI çağrısıyla denendi. İlk gerçek kurulumda
  `docker build` çıktısına bak.
- Önbellek bellek içi; süreç kapanınca sıfırlanır (kayıtlar diskte kalır).
- Joint çözücüsü (K-023…K-025): kinematik, quasi-static yükler ve esneklik var; dinamik yok. Esneklik doğrusal-elastik
  ve statik konumda; burç sertliklerinde yük bağımlılığı (ilerleyen sertlik) ve sönüm yok. FS07C sertlikleri yer
  tutucu: compliance steer sayıları ölçüm ya da katalog değerleri girilene kadar yalnız yöntem göstergesidir. Yükler
  yalnız statik konumda karşılaştırılır; tekerlek yolunda yük uygulanınca temas noktası upright'a bağlı kabul edilir.
  Döner jointin momenti iki burç arasındaki paylaşımı vermez. Kaydedilen mekanizma
  hesap modüllerine (gereksinimler, bağlantı yükleri) girmez; onlar yerleşik köşe çözücüsünü kullanır. Serbestlik
  analizi statik konumda yapılır; tekil konumlar (ölü nokta) süpürmede "kapanmadı" olarak görünür. Mekanizmanın 3B
  çizimi yok (3B görünüm yerleşik köşe modelini çizer).
- Bknz dizini kod meta verisinden türetilir: dokümanlardaki kararlar (K-xxx) ve doğrulama notları düğüm değildir.
  Çıktıların bir kısmının açıklaması kısa olduğu için Bknz'de çıktı kimliğiyle görünürler (DENETIM.md, bulgu 7).
- Kayıtlı mekanizma şablondan saptığında yalnız uyarılır; otomatik güncellenmez (bilinçli düzenleme olabilir).
