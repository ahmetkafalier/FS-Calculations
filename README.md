# KOU Formula — Vehicle Engineering Platform

Formula Student araçları için modüler araç mühendisliği platformu. İlk doğrulama aracı: **FS07C**.

**Durum: Faz 1, 1b, 1d, 2a, 2b, 3a, 3c ve 3d'nin büyük kısmı tamam (gate akışı ve kilitler dahil): 26 hesap modülü (ön ve arka köşe kinematiği, bağlantı yükleri ve rocker dahil), 88 gereksinim, 169 parametre, joint tabanlı mekanizma çözücülü (kinematik, yük, esneklik: K-023…K-025), Bknz çapraz referanslı ve Ctrl+K aramalı (K-026), 3B sert nokta görünümlü, senaryo karşılaştırmalı ve öneri motorlu web arayüzü (`vep serve`). FS07C arka sert noktaları ve rocker'lar şimdilik yer tutucu (K-016, K-021).**
Yol haritası: [docs/YOL_HARITASI.md](docs/YOL_HARITASI.md).

## Faz 1'de olanlar

| Bileşen | Paket | Durum |
| --- | --- | --- |
| SI birim sistemi, gösterim birimleri | `vep_core.units` | çalışıyor, testli |
| Parametre kaydı (kaynak, doğrulama durumu, revizyon) | `vep_core.params` | çalışıyor, testli |
| Proje klasörü, senaryolar, sebepli revizyonlar | `vep_core.project` | çalışıyor, testli |
| Gate VD içe aktarıcı (kayıpsız) | `vep_core.project.importers` | çalışıyor, testli |
| Hesap modülü standardı, bağımlılık grafiği, run kayıtları | `vep_core.calc` | çalışıyor, testli |
| MF 6.1 lastik modeli (.tir okuyucu dahil) | `vep_core.tire` | referansla doğrulanmış (sınırlı) |
| Pilot modüller: statik yükler, yalpa geometrisi, lastik, kararlı-durum denge | `vep_core.modules` | bkz. [DOGRULAMA.md](docs/DOGRULAMA.md) |
| Faz 1b: yay/ARB/sönüm, şasi burulması, aero, frenleme, fren hidroliği, frenle giriş | `vep_core.modules` | Gate VD regresyonu; bkz. [DOGRULAMA.md](docs/DOGRULAMA.md) |
| Gereksinim sistemi: Gate VD tasarım kontrolleri, dayanak türleri (FS kuralı, hedef, kaynak, başlangıç kuralı) | `vep_core.requirements`, `vep check` | [GEREKSINIMLER.md](docs/GEREKSINIMLER.md) |
| Faz 1c: direksiyon hedefleri, mekanizma, teker geometrisi, direksiyon kuvveti; kütle bütçesi; güç aktarma, restriktör, hızlanma, dayanıklılık | `vep_core.modules` | Gate VD regresyonu; bkz. [DOGRULAMA.md](docs/DOGRULAMA.md) |
| Faz 3: sert noktalar, ön ve arka kinematik, ön ve arka bağlantı yükleri, rocker ve hareket oranı, 3B sert nokta görünümü | `vep_core.modules.kinematics`, arayüz | ön köşe Gate VD regresyonu; arka köşe tutarlılık testi (K-019) |
| HTTP API | `vep_api` | çalışıyor, testli |
| Komut satırı (`vep`) | `vep_core.cli` | çalışıyor, testli |

## En kolay yol: tek tıkla yerelde aç

1. [Python 3.12+](https://www.python.org/downloads/) kur (Windows'ta "Add python.exe to PATH" işaretli).
2. Repoyu indir (GitHub → Code → Download ZIP ya da `git clone`).
3. **Windows:** `baslat.bat` dosyasına çift tıkla. **macOS/Linux:** `./baslat.sh`.

İlk açılışta sanal ortam kurulur (birkaç dakika), sonra tarayıcıda `http://127.0.0.1:8000/` açılır. Projeler repo
klasöründeki `calisma_alani/` altında durur (git'e girmez). Node.js gerekmez: derlenmiş arayüz paketle gelir
(`src/vep_api/static`). Durdurmak için pencerede Ctrl+C.

## Kurulum

```bash
python -m pip install -e ".[api,dev]"     # Python ≥ 3.12
```

## Hızlı başlangıç (FS07C)

```bash
# Gate VD'den dışa aktarılmış projeyi içe aktar
vep import-gatevd tests/reference/gatevd_fs07c_project.json ~/projeler/fs07c \
    --name FS07C --author "Ahmet" --tire src/vep_core/data/tires/pirelli_185_40R13_9Z0481_MF61.tir

vep params ~/projeler/fs07c                 # parametreler, kaynakları ve revizyonları
vep analyze ~/projeler/fs07c                # bütün modüller; sonuç runs/ altına kaydedilir
vep revisions ~/projeler/fs07c              # değişiklik geçmişi ve sebepleri
vep check ~/projeler/fs07c                  # analiz + gereksinimler

# Arka sert noktalar henüz yoksa: yer tutucuyla doldur (var olana dokunmaz; sonuçlar "GEÇİCİ" işaretli)
vep fill-placeholders ~/projeler/fs07c --author "Ahmet" --unlock

# Gate akışı (K-017): durum, kilitle, kilidi aç
vep gates ~/projeler/fs07c
vep unlock ~/projeler/fs07c V3 --author "Ahmet" --reason "LLTD yeniden"
vep lock ~/projeler/fs07c V3 --author "Ahmet" --note "uyarı kabul"
```

Arayüz (proje oluşturma, Gate VD içe aktarma, lastik dosyası ve yer tutucular arayüzden de yapılır; terminal
yalnız sunucuyu başlatmak için gerekir):

```bash
vep serve --workspace ~/projeler --open     # http://127.0.0.1:8000/ → Projeler
```

Arayüzü değiştirdiysen paketteki derlemeyi yenile: `cd ui && npm ci && npm run build:paket` (çıktı
`src/vep_api/static`, git'e girer; `npm run build` geliştirme için `ui/dist`'e yazar ve önceliklidir).

API:

```bash
VEP_WORKSPACE=~/projeler uvicorn vep_api.app:app --reload
# GET  /modules, /catalog, /projects/fs07c/summary, /projects/fs07c/parameters?units=fs_engineering
# POST /projects/fs07c/changes   (sebep zorunlu)
# POST /projects/fs07c/analyses
```

Python'dan:

```python
from vep_core.project import ProjectSession, parameter_set_hash
from vep_core.params import DataSource
from vep_core.modules import default_engine

s = ProjectSession.open("~/projeler/fs07c")
with s.change(reason="Frenle girişte arka önce bırakıyordu", author="Ahmet") as cs:
    cs.set("targets.lltd_front", 52, "percent", source=DataSource.DESIGN_TARGET)
p = s.resolve()
rec = default_engine().run(p, project_id=s.project.id, project_revision=s.project.revision,
                           parameter_set_hash=parameter_set_hash(p), asset_resolver=s.asset_path)
rec.save(s.folder)
```

## Geliştirme

```bash
pytest                      # birim, sınır, boyut, yakınsama, regresyon, entegrasyon
pytest --cov=vep_core       # kapsama
ruff check src tests && ruff format --check src tests
mypy                        # strict
```

## Sunucuya kurulum

Takımın ortak kullanımı için `docs/KURULUM.md`: cPanel "Setup Python App" ya da VPS (Docker + otomatik HTTPS),
`vep.duzmuhendis.com`, takım şifresi, yedekleme.

## Dokümantasyon

- [Mimari](docs/MIMARI.md)
- [Veri modeli ve birimler](docs/VERI_MODELI.md)
- [Hesap modülü standardı](docs/MODUL_STANDARDI.md)
- [Gereksinim sistemi](docs/GEREKSINIMLER.md)
- [Arayüz](docs/ARAYUZ.md)
- [Sunucuya kurulum](docs/KURULUM.md)
- [Öneri motoru](docs/ONERI_MOTORU.md)
- [Doğrulama kaydı](docs/DOGRULAMA.md)
- [Mimari kararlar](docs/KARARLAR.md)
- [Bilinen sınırlamalar](docs/BILINEN_SINIRLAMALAR.md)
- [Yol haritası](docs/YOL_HARITASI.md)
