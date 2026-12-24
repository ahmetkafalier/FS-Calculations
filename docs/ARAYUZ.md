# Arayüz (Faz 2a, 2b senaryolar)

React + TypeScript + Vite + Tailwind CSS 4; diyalog ve sekmeler Radix, simgeler Lucide, denklemler KaTeX. Bileşenler
shadcn tarzında elle yazıldı (`ui/src/components/ui.tsx`); shadcn CLI kullanılmadı (K-011).

## Çalıştırma

```bash
pip install -e ".[api]"            # bir kez
cd ui && npm ci && npm run build   # bir kez ve arayüz değiştikçe
cd ..
vep serve --workspace projeler/    # http://127.0.0.1:8000/
```

`projeler/` altındaki her `project.json` klasörü bir proje olarak listelenir; ilki açılır. Belirli bir proje için
adres çubuğuna `?project=fs07c` ekle.

Geliştirme: bir terminalde `vep serve --workspace projeler/`, diğerinde `cd ui && npm run dev`. Vite, API yollarını
8000 portuna yönlendirir.

Sunucusuz önizleme: `vep snapshot projeler/fs07c ui/public/snapshot.json` (SI için ayrıca `--units si` ile
`snapshot_si.json`). Sunucu bulunamazsa arayüz bu dosyaları salt okunur yükler.

## Sayfalar

| Sayfa | İçerik |
| --- | --- |
| Projeler | Çalışma alanındaki projeler (parametre doluluğu, lastik dosyası, yer tutucu ve senaryo sayısı). Yeni boş proje, Gate VD proje JSON'undan içe aktarma (lastik dosyası paketten ya da yüklenerek), projeye .tir ekleyip atama, yer tutucu seti doldurma. Proje yoksa uygulama bu sayfayla açılır; son açılan proje hatırlanır |
| Gate akışı | Gate VD'deki akış: departman başına gate listesi (kilitli, açık, ön koşul bekliyor), seçili gate'in açıklaması, ön koşulları, gereksinimleri, kararları (parametreler; yalnız kullanılabilir ve kilitsiz gate'te düzenlenir) ve kilit çubuğu. Kilitlerken uyarılar kabul edilir ve revizyona yazılır; sonra sıradaki gate açılır. Kilit açma sebep ister ve açılacak bağlı gate'leri gösterir |
| Genel bakış | Yer tutucu parametre varsa kırmızı bant (kaç parametre, kaç sonuç geçici); gereksinim durum sayıları, gate matrisi (tıklayınca o gate'in gereksinimleri), temel sonuçlar, dikkat gerekenler, modül durumları, veri kaynağı dağılımı |
| Gereksinimler | Durum, departman, dayanak ve gate süzgeçleri; her gereksinimde sınırlar ve paylar, eksik girdiler, etkili parametreler (tıklayınca parametreye gider), kaynaklar |
| Parametreler | Girilmemiş parametreler de listelenir ("Girilmedi", kaç modülün beklediği) ve buradan girilir; "Girilmemiş" süzgeci. Gruplar, arama, değer ve birim, veri kaynağı ve doğrulama rozetleri, revizyon. Değişiklikler önce "bekleyen" listesine girer; hepsi tek revizyon olarak, zorunlu bir sebeple kaydedilir ve analiz yeniden çalışır. Kabul aralığı dışındaki değer girilemez |
| Hesap sonuçları | Kinematik modüllerinde ön ve arka eğriler (bump steer, kamber–tekerlek yolu, yalpada yere göre kamber). Modül başına durum, doğrulama düzeyi ve kanıtı, girdi kaynakları, tanılamalar, çıktılar, denklemler (KaTeX), varsayımlar, kaynaklar |
| Senaryo karşılaştırma | 1–6 senaryo yan yana: gereksinim sayıları, parametre farkları, durumu ya da değeri değişen gereksinimler, değişen hesap çıktıları ve referansa göre farkları (mutlak ve %) |
| 3B sert noktalar | V9 gate sayfasında ve Parametreler → Sert noktalar grubunda. Sol ön ve sol arka köşe, sağ taraf soluk ayna. Fareyle döndür/yakınlaştır/kaydır; tekerlek yolu kaydırıcısı (−30…+30 mm) ve o konumdaki toe ve kamber; noktaya tıklayınca adı, koordinatı (mm) ve "Parametreye git". Bekleyen sert nokta değişiklikleri kaydetmeden önizlenir. Yer tutucuya dayanan aks rozetle işaretlenir. "Bağlantı yükleri" seçiciyle viraj, fren ya da tümsek durumunda çubuklar çekme (kırmızı) / basma (mavi) renginde ve kuvvetle orantılı kalınlıkta; altında ön ve arka eleman kuvvetleri tablosu. "CSV şablonu" mevcut noktaları Excel'e indirir; "Tablodan yapıştır" Excel ya da CAD tablosundaki noktaları önizleyip bekleyen değişikliklere ekler (K-020). Rocker noktaları girilmişse rocker (mor) ve yay-damper (sarı) çizilir; köşe satırında o konumdaki hareket oranı (MR) ve yük tablosunda yay-damper kuvveti görünür (K-021). Kaydedilmemiş değişiklik varsa kartın üstünde "Kaydetmeye git". Köşe satırında pushrod bağlantısı yazar; girilmemişse "varsayıldı" uyarısı (K-022). Seçenekli parametreler (pushrod bağlantısı) Parametreler sayfasında listeden seçilir |
| Mekanizma | Ön/arka köşe. Serbestlik analizi (Grübler, gerçek serbestlik, gereksiz kısıt, sürücü) ve uyarılar. Jointler tablosu: ad, tip, i ve j parçası, nokta, bağlantı çubuğunun j noktası, eksen (iki nokta), kardanın j ekseni; ekle/sil. Parçalar ve noktalar (sert noktaya bağlı ya da türetilmiş, koordinat mm, yer tutucu/girilmedi işaretleri; sert nokta ekleme). Her düzenleme sunucuda taslak olarak denetlenir; "Kaydet" ve "Şablona dön" sebep ister. Analiz: sürücü ve aralık seçimi; toe, kamber (yerleşik çözücüyle üst üste), ölçüm ve oran (MR) grafikleri (K-023). Yükler: viraj, fren, tümsek ya da özel kuvvet; joint tablosu (kuvvet bileşenleri, büyüklük, eksenel, moment), yay ve kremayer kuvvetleri, yerleşik çözümle karşılaştırma (K-024). Esneklik: sertlik tablosu (N/mm, N·m/°, kaynak; boş = rijit/serbest), "Yer tutucu sertlik ekle", yük durumunda Δtoe, Δkamber (°/kN ile), teker merkezi yer değiştirmesi ve eleman sehimleri (K-025). Hesaplanan yay sertliği "↻ çıktı kimliği" ile gösterilir ve her analizde güncel değerden okunur; kayıtlı tanım güncel şablondan saparsa (ör. pushrod bağlantısı değişti) uyarı bandı ve alan alan fark (K-026) |
| Bknz ve arama | Her parametre, gereksinim, modül, çıktı, gate ve mekanizmada "Bknz." düğmesi: sağda panel, güncel değer ya da durum, ilişki grupları (kullanan modüller, denetleyen gereksinimler, kaldıraç olduğu gereksinimler, kilitleyen gate, üreten modül, sert noktalar…), geri ve "Sayfasına git". Üst çubukta "Ara" ya da Ctrl+K: Türkçe harf duyarsız arama, tür süzgeci; Enter panelde açar, Shift+Enter sayfaya gider (K-026) |
| Revizyonlar | Her revizyonun sebebi, yapanı, zamanı, kapsamı (temel ya da senaryo) ve parametre bazında önce → sonra |

## Rapor

Başlıktaki **Rapor** düğmesi etkin senaryonun yazdırılabilir raporunu yeni sekmede açar; diğer senaryolar
karşılaştırmaya eklenir. Tarayıcıda Yazdır → PDF olarak kaydet. Komut satırından:

```bash
vep report projeler/fs07c rapor.html --compare all --author "Ad Soyad"
```

Bölümler: özet (sayılar, gate matrisi, dikkat gerekenler), temel sonuçlar, bütün gereksinimler (değer, sınır, pay,
dayanak, kaynak), senaryo karşılaştırması, uygun aralıklar (dört parametrenin taraması ve durum şeritleri), hesap
modülleri (doğrulama düzeyi ve kanıtı, çıktılar, denklemler, varsayımlar, kaynaklar), parametreler (kaynak,
doğrulama, revizyon, not), veri kaynakları ve doğrulama durumu, revizyon geçmişi. Başlıkta ve sayfa sonunda analiz
kimliği, parametre seti özeti ve proje revizyonu yazar; rapordaki her sayı bunlarla izlenir.

Denklemler KaTeX ile CDN'den çizilir; ağ yoksa LaTeX kaynağı okunur biçimde kalır. Rapor üretimi FS07C'de dört
senaryo ve dört taramayla birkaç saniye sürer.

## Öneri motoru

- Gereksinimler sayfasında geçmeyen bir gereksinimi açınca **Çözüm öner**: etkili parametrelerin her biri için
  gereksinimi geçiren en yakın değer, o değerde gereksinimin değeri ve kötüleşen/iyileşen diğer gereksinimler.
  "Bekleyenlere ekle" öneriyi değişiklik listesine koyar.
- Parametreler sayfasında her skaler parametrede **etki analizi** (çubuk grafik simgesi) ya da gereksinimdeki "tara"
  bağlantısı: parametre bir aralıkta taranır; satırlar gereksinimler, sütunlar değerler, hücre rengi durum. Üstteki
  yeşil şerit "hepsi geçiyor", turuncu şerit "hiçbiri kalmıyor" aralığı; dikey çizgi mevcut değer.
- Yöntem ve sınırlamalar: [ONERI_MOTORU.md](ONERI_MOTORU.md).

## Senaryolar

Senaryo, temel setten yalnız farklarını tutar. Temel set değişince farkı olmayan değerler senaryoya da yansır.

- Başlıktaki seçici etkin senaryoyu belirler. Parametreler, analiz ve değişiklikler o senaryoda çalışır.
- `+` yeni senaryo açar. İstenirse başka bir senaryonun farklarıyla başlar; kopyalama ayrı bir revizyondur.
- Parametreler sayfasında senaryo farkları rozetle ve temel değeriyle görünür. Geri al düğmesi farkı kaldırır,
  parametre temel değere döner. Bu da bekleyen değişiklik olarak girer ve sebebiyle kaydedilir.
- Değiştirilen içe aktarılmış bir değerin kaynağı otomatik "İçe aktarılmış" kalmaz: hedeflerde "Tasarım hedefi",
  diğerlerinde "Tahmini" önerilir. Kişi isterse değiştirir.
- Önizlemede senaryo seçici kapalıdır; karşılaştırma kaydedilmiş sonuçlardan yapılır ve seçilen alt kümeye göre fark
  bayrakları yeniden hesaplanır.

Birim seti başlıktan değişir (FS birimleri / SI). SI setinde parametrelerin kendi gösterim birimi (ör. %) yok
sayılır.

## API uçları (arayüz için)

| Uç | Açıklama |
| --- | --- |
| `GET /auth/status`, `POST /auth/login`, `POST /auth/logout` | Takım şifresi (K-018); veri uçları oturum ister, yoksa 401 |
| `GET /projects` | Çalışma alanındaki projeler: revizyon, araç bilgisi, girilen/katalog parametre sayısı, yer tutucu sayısı, lastik dosyaları |
| `POST /projects` | `{name, folder?, vehicle}`: boş proje; klasör adı addan, çakışırsa sonuna sayı |
| `POST /projects/import-gatevd` | `{name, author, gatevd, tire?}`: Gate VD JSON'undan proje; `tire` = `{builtin}` ya da `{name, text}`; hata olursa yarım klasör kalmaz |
| `GET /tires` | Paketle gelen .tir dosyaları |
| `GET /placeholder-sets` | Paketle gelen yer tutucu setleri |
| `POST /view/tire` | `{project, author, builtin \| name+text, assign}`: .tir ekle (MF 6.1 olarak okunamazsa red) ve `tire.model_file`'a ata |
| `POST /view/placeholders` | `{project, set, author}`: eksik parametreleri yer tutucuyla doldur (K-016) |
| `GET /view/summary?project=` | Proje özeti |
| `GET /view/parameters?project=&units=` | Parametre satırları, gösterim biriminde, kabul aralığıyla; girilmemişler `missing: true`, her satırda `used_by` (kullanan modüller) |
| `GET /view/revisions?project=&units=` | Revizyonlar, önce → sonra |
| `POST /view/evaluate` | `{project, units, save}`: analiz + gereksinimler, gösterim biriminde |
| `GET /view/scenarios?project=` | Senaryolar ve fark sayıları |
| `POST /view/scenarios` | `{project, name, description, author, copy_from}`: yeni senaryo; kimlik addan üretilir, çakışırsa sonuna sayı eklenir |
| `POST /view/suggest` | `{project, requirement, scenario, units}`: çözüm önerileri ve yan etkiler |
| `POST /view/sweep` | `{project, param, scenario, units, lo, hi, points}`: etki analizi |
| `GET /view/report?project=&scenario=&units=&compare=&sweeps=&author=` | Rapor (HTML) |
| `GET /view/derived?project=&scenario=&units=` | Sert noktalardan hesaplanan ↔ girilen değerler; yer tutucudan gelenler `provisional` |
| `GET /view/curves?project=&scenario=` | Ön ve arka köşe eğrileri (mm, derece) |
| `GET /projects/{proje}/export` | Proje klasörü zip olarak (yedek). Projeler sayfasında "Yedek" düğmesi |
| `GET /view/mechanism?project=&axle=&scenario=` | Köşe mekanizması (kayıtlı ya da şablon), nokta koordinatları ve kaynakları, serbestlik analizi, statik konum (K-023) |
| `POST /view/mechanism/check` | Kaydedilmemiş tanımı değerlendirir; hiçbir şey kaydetmez |
| `POST /view/mechanism/sweep` | Bir sürücüyü süpürür (SI): teker açıları, ölçümler, oranlar; şablon tekerlek yolunda yerleşik çözücüyle fark |
| `POST /view/mechanism/loads` | Temas noktasına kuvvet (yerleşik yük durumu: cornering, braking, bump ya da `custom` + `force`); joint kuvvet ve momentleri, bağlantı çubuğu ve yay kuvvetleri, kremayer kuvveti, yerleşik bağlantı yükleriyle karşılaştırma (K-024) |
| `POST /view/mechanism/compliance` | Esneklik analizi (yük durumu ya da özel kuvvet); teker toe/kamber değişimi, teker merkezi yer değiştirmesi, eleman sehim ve kuvvetleri (K-025) |
| `POST /view/mechanism/stiffness-placeholders` | Tanıma yer tutucu sertlikler eklenmiş hali (kaydetmez) |
| `GET /view/xref` | Bknz dizini: düğümler (tür, başlık, sayfa bağlantısı) ve iki yönlü ilişki grupları (K-026) |
| `POST /view/mechanism/save` | Tanımı kaydeder ya da (`mechanism: null`) şablona döner; sebep zorunlu, yeni revizyon |
| `POST /view/poses` | 3B görünüm için noktalar, −30…+30 mm tekerlek yolu konumları (m, rad) ve statik konumda bağlantı yükleri (N); gövde: `project`, `scenario`, `overrides` (kaydedilmemiş sert noktalar, m) |
| `GET /view/gates?project=&scenario=` | Gate durumları: kilitli, kullanılabilir, kilitlenebilir, engel sebebi, gereksinim sayıları, parametreler, açılırsa açılacaklar |
| `POST /view/gates/lock` | `{project, gate, author, scenario, note}`: kuralları denetleyip kilitler (422 ve sebep) |
| `POST /view/gates/unlock` | `{project, gate, author, reason, scenario}`: kilidi ve bağlıları açar |
| `POST /view/compare` | `{project, scenarios, units}`: karşılaştırma (ilk senaryo referans) |
| `POST /projects/{p}/changes` | Değişiklik (sebep zorunlu); `scope` senaryo kimliği; `remove: true` farkı kaldırır; kilitli gate'e dokunuyorsa 409 `{message, gates, cascade}`, `unlock: true` ile kilit açılarak kaydedilir |

Görünüm uçlarında proje yolu sorgu parametresidir: `/projects/{project:path}/…` biçimi `view/…` alt yolunu proje
adının parçası sayıyordu.

## Testler

`cd ui && npm test`: biçim yardımcıları, önizleme modunun salt okunurluğu, gate matrisi, değişiklik akışı (aralık
dışı değer reddi, zorunlu sebep, tek revizyon), karşılaştırmanın alt kümeye göre süzülmesi, senaryo farkını kaldırma. Uçtan uca akış Playwright ile elle denendi (LLTD %52 → %47:
revizyon 2, beş uyarı; Gate VD'nin %48 vakasıyla aynı uyarılar).

Proje yönetimi: `npm test` sahte çalışma alanıyla liste, yeni proje (girilmemişlere yönlendirme) ve yer tutucu
doldurma akışını; `pytest tests/integration/test_api.py` gerçek uçlarla boş proje → değer girme → bozuk/paketteki .tir →
Gate VD içe aktarma (yüklenen .tir metniyle) → bozuk dosyada yarım proje kalmaması → yer tutucu akışını sınar. Boş
çalışma alanından başlayan uçtan uca akış Playwright ile denendi (proje oluştur, kütle gir, lastik ata: revizyon 2).
