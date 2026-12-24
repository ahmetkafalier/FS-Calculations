# Mimari

Platform **modüler monolit**tir: tek depo, tek dağıtım; içeride katmanlar ve modüller arasında açık sınırlar.

## Katmanlar ve paketler

| Katman | Görev | Paketler |
| --- | --- | --- |
| A. Sunum | Arayüz, 3D, formlar, grafikler, rapor, Bknz | `ui/` (React), `vep_core.views`, `vep_core.mbs.views` (gösterim verisi), `vep_core.report`, `vep_core.xref` |
| B. Uygulama | Proje, senaryo, analiz, revizyon, gate akışı ve kilitler, öneri | `vep_core.project`, `vep_core.gates`, `vep_core.gateflow`, `vep_core.advisor`, `vep_core.cli`, `vep_api` |
| C. Mühendislik | Fiziksel modeller, denklemler, çözücüler | `vep_core.units`, `vep_core.params`, `vep_core.tire`, `vep_core.calc`, `vep_core.modules`, `vep_core.mbs` (joint çözücüsü) |
| D. Altyapı | Dosya depolama, API, takım şifresi | JSON proje klasörü (`vep_core.project.store`), FastAPI (`vep_api`, `vep_api.auth`), `deploy/` |
| E. Doğrulama | Tasarım gereksinimleri; test ve mühendislik doğrulaması | `vep_core.requirements`, `tests/`, `docs/DOGRULAMA.md`, `docs/DENETIM.md` |

İki kinematik çekirdek vardır (K-026): `modules.kinematics` içindeki yerleşik köşe çözücüsü (Gate VD'ye karşı
doğrulanmış, analitik; gereksinim, öneri ve taramalar) ve `mbs` joint çözücüsü (genel mekanizma, yük ve esneklik).
Şablonda ikisi 1e-10 içinde aynıdır; kayıtlı mekanizma şablondan saparsa Mekanizma sayfası ve rapor uyarır.

## Bağımlılık kuralları

```mermaid
flowchart LR
  api[vep_api] --> project
  cli[vep_core.cli] --> project
  api --> calc
  cli --> calc
  project[vep_core.project] --> params
  calc[vep_core.calc] --> params
  modules[vep_core.modules] --> calc
  modules --> tire[vep_core.tire]
  params[vep_core.params] --> units[vep_core.units]
  calc --> units
  requirements[vep_core.requirements] --> calc
  requirements --> params
  mbs[vep_core.mbs] --> project
  mbs --> modules
  gates[vep_core.gates] --> requirements
  xref[vep_core.xref] --> calc
  xref --> requirements
  xref --> gates
  api --> mbs
  api --> xref
  cli --> requirements
  api --> requirements
```

- Mühendislik paketleri (`units`, `params`, `tire`, `calc`, `modules`) hiçbir zaman `vep_api`'yi, arayüzü ya da dosya
  sistemini doğrudan kullanmaz. Tek istisna, varlık dosyalarının (ör. `.tir`) yolunun `ComputeContext` üzerinden
  modüle verilmesidir.
- Hesap modülü saf fonksiyondur: aynı girdi → aynı çıktı. Bu, önbelleği ve tekrar üretilebilirliği mümkün kılar.
- Formül arayüzde ya da API'de yazılmaz.

## Veri akışı

1. Proje klasörü açılır; katalog, varlık dosyalarının sha256 özetleri ve revizyon zinciri doğrulanır.
2. Seçilen senaryo için parametre seti çözülür (temel set + senaryo farkları).
3. `Engine` modülleri topolojik sırada çalıştırır. Her modül için girdi kaydı (değer, birim, köken, veri kaynağı,
   doğrulama durumu), çıktılar, tanılamalar, denklem/varsayım/kaynak kimlikleri ve çözücü bilgisi `ModuleRun`
   kaydına yazılır.
4. Analiz kaydı (`AnalysisRecord`) parametre seti özeti ve proje revizyon numarasıyla `runs/` klasörüne yazılır.

## Neden Python çekirdeği

Faz 1'in mevcut referansı (Gate VD) TypeScript'tir. Çekirdek yine de Python'dadır, çünkü yol haritasındaki ağır
işler (optimizasyon, OCP/MPC çözücüler, OpenCascade, çok cisimli dinamik) Python ekosisteminde olgun
(SciPy, CasADi, pythonOCC). Arayüz TypeScript/React olacak ve çekirdeğe API üzerinden bağlanacak. Ayrıntı:
[KARARLAR.md](KARARLAR.md), K-001.
