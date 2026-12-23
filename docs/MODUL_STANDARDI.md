# Hesap modülü standardı

Her mühendislik hesabı `vep_core.calc.CalculationModule` alt sınıfıdır ve bir `ModuleSpec` beyan eder.

## Beyan (`ModuleSpec`)

| Alan | Kural |
| --- | --- |
| `id` | küçük harf ve alt çizgi (`steady_state_balance`) |
| `version` | `MAJOR.MINOR.PATCH`. Sonucu değiştiren her değişiklikte artırılır; önbellek anahtarına girer |
| `title`, `description`, `method` | Türkçe; yöntem çözücüyü ve toleransları söyler |
| `inputs` | `PortSpec`: kimlik (katalog parametresi ya da başka modülün çıktısı), boyut, tür, zorunluluk, geçerlilik aralığı |
| `outputs` | `PortSpec`: kimlik `<modül>.<ad>` biçiminde, boyut |
| `equations` | kimlik, LaTeX, açıklama, kaynak kimlikleri |
| `assumptions` | kimlik ve metin |
| `references` | kimlik, künye, konum |
| `validation`, `validation_evidence` | doğrulama seviyesi ve kanıtı; kanıtsız seviye kabul edilmez |

`Engine` kurulurken: çıktı kimliklerinin tekliği, girdilerin çözülebilirliği, boyut ve tür uyumu (katalogla ve
üretici modülle), döngü yokluğu denetlenir. Hata varsa motor kurulmaz.

## Hesap (`compute`)

```python
def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult: ...
```

- Girdi ve çıktılar SI `float`; birim dönüşümü yapılmaz.
- Saf fonksiyon: dosya yazmaz, global durum değiştirmez. Varlık dosyası `ctx.asset_path(id)` ile okunur.
- Eksik veri sessizce doldurulmaz; motor, zorunlu girdi eksikse modülü hiç çağırmaz.
- Geçerlilik dışı durumlar `Diagnostic` (severity `warning`) olarak döner; hesap sürer.
- Tanımsız sonuç `NaN` + `info` tanılaması ile döner (ör. understeer araçta kritik hız). `inf` kabul edilmez.
- Çözücü toleransları ve değerlendirme sayıları `solver` sözlüğüne yazılır.

## Zorunlu testler

| Test | Ne kanıtlar |
| --- | --- |
| Birim (el hesabı / analitik) | denklemler doğru uygulandı |
| Sınır koşulu | sıfır yük, aralık dışı, geçersiz girdi |
| Boyutsal tutarlılık | kapalı form modüller Pint büyüklükleriyle çalıştırılır, çıktı boyutları beyanla karşılaştırılır |
| Sayısal yakınsama | kök/en büyük değer çözücüleri: artık, sık ızgara karşılaştırması, pencere duyarlılığı |
| Regresyon | taşınan modüller için Gate VD referansı; bilinçli farklar belgelenir |

## Yeni modül ekleme listesi

1. Fiziksel modeli ve denklemleri kaynağıyla yaz; varsayımları listele.
2. Gereken parametreleri `params/catalog.py`'ye ekle (boyut, kabul aralığı, gösterim birimi, açıklama).
3. `ModuleSpec`'i ve `compute`'u yaz; `modules/__init__.py` içindeki `default_engine`'e ekle.
4. Testleri yaz; `pytest`, `ruff`, `mypy` geçsin.
5. `docs/DOGRULAMA.md`'ye modülün doğrulama satırını ekle.
