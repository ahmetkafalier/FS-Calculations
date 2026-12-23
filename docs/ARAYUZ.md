# Arayüz (Faz 2a)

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
| Genel bakış | Gereksinim durum sayıları, gate matrisi (tıklayınca o gate'in gereksinimleri), temel sonuçlar, dikkat gerekenler, modül durumları, veri kaynağı dağılımı |
| Gereksinimler | Durum, departman, dayanak ve gate süzgeçleri; her gereksinimde sınırlar ve paylar, eksik girdiler, etkili parametreler (tıklayınca parametreye gider), kaynaklar |
| Parametreler | Gruplar, arama, değer ve birim, veri kaynağı ve doğrulama rozetleri, revizyon. Değişiklikler önce "bekleyen" listesine girer; hepsi tek revizyon olarak, zorunlu bir sebeple kaydedilir ve analiz yeniden çalışır. Kabul aralığı dışındaki değer girilemez |
| Hesap sonuçları | Modül başına durum, doğrulama düzeyi ve kanıtı, girdi kaynakları, tanılamalar, çıktılar, denklemler (KaTeX), varsayımlar, kaynaklar |
| Revizyonlar | Her revizyonun sebebi, yapanı, zamanı ve parametre bazında önce → sonra |

Birim seti başlıktan değişir (FS birimleri / SI). SI setinde parametrelerin kendi gösterim birimi (ör. %) yok
sayılır.

## API uçları (arayüz için)

| Uç | Açıklama |
| --- | --- |
| `GET /projects` | Çalışma alanındaki projeler |
| `GET /view/summary?project=` | Proje özeti |
| `GET /view/parameters?project=&units=` | Parametre satırları, gösterim biriminde, kabul aralığıyla |
| `GET /view/revisions?project=&units=` | Revizyonlar, önce → sonra |
| `POST /view/evaluate` | `{project, units, save}`: analiz + gereksinimler, gösterim biriminde |
| `POST /projects/{p}/changes` | Değişiklik (sebep zorunlu) |

Görünüm uçlarında proje yolu sorgu parametresidir: `/projects/{project:path}/…` biçimi `view/…` alt yolunu proje
adının parçası sayıyordu.

## Testler

`cd ui && npm test`: biçim yardımcıları, önizleme modunun salt okunurluğu, gate matrisi, değişiklik akışı (aralık
dışı değer reddi, zorunlu sebep, tek revizyon). Uçtan uca akış Playwright ile elle denendi (LLTD %52 → %47:
revizyon 2, beş uyarı; Gate VD'nin %48 vakasıyla aynı uyarılar).
