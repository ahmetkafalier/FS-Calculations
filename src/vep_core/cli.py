"""Komut satırı: ``vep import-gatevd``, ``vep params``, ``vep analyze``, ``vep check``, ``vep revisions``."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from .modules import default_engine
from .params import CATALOG, ValueKind
from .project import LockedGateError, ProjectSession, parameter_set_hash
from .project.importers import import_gatevd
from .requirements import Status, evaluate, save_report
from .units import DISPLAY_PRESETS, from_si, pretty_unit


def _fmt(pid: str, x: float, preset: str) -> str:
    """Bir parametre ya da çıktıyı gösterim biriminde yazar."""
    if pid in CATALOG:
        d = CATALOG.get(pid)
        dim, unit = d.dimension, d.display_unit or DISPLAY_PRESETS[preset][d.dimension]
    else:
        eng = default_engine()
        dim = eng.output_spec[pid].dimension
        unit = DISPLAY_PRESETS[preset][dim]
    if isinstance(x, float) and math.isnan(x):
        return "tanımsız"
    v = from_si(x, unit, dim)
    assert isinstance(v, float)
    return f"{v:.5g} {pretty_unit(unit)}".rstrip()


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows konsolunda Türkçe karakter ve simge yüzünden çökmesin
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="vep", description="KOU Formula Vehicle Engineering Platform")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("import-gatevd", help="Gate VD JSON dosyasından yeni proje")
    a.add_argument("source", type=Path)
    a.add_argument("folder", type=Path)
    a.add_argument("--name", required=True)
    a.add_argument("--author", required=True)
    a.add_argument("--tire", type=Path, help="MF 6.1 .tir dosyası")
    p = sub.add_parser("params", help="Parametreleri listele")
    p.add_argument("folder", type=Path)
    p.add_argument("--scenario", default="base")
    p.add_argument("--units", default="fs_engineering", choices=list(DISPLAY_PRESETS))
    r = sub.add_parser("analyze", help="Bütün modülleri çalıştır ve kaydet")
    r.add_argument("folder", type=Path)
    r.add_argument("--scenario", default="base")
    r.add_argument("--units", default="fs_engineering", choices=list(DISPLAY_PRESETS))
    r.add_argument("--no-save", action="store_true")
    c = sub.add_parser("check", help="Analizi çalıştır ve gereksinimleri değerlendir")
    c.add_argument("folder", type=Path)
    c.add_argument("--scenario", default="base")
    c.add_argument("--units", default="fs_engineering", choices=list(DISPLAY_PRESETS))
    c.add_argument("--all", action="store_true", help="geçenleri de göster")
    c.add_argument("--no-save", action="store_true")
    sn = sub.add_parser("snapshot", help="Arayüzün sunucusuz önizlemesi için tek JSON dosyası")
    sn.add_argument("folder", type=Path)
    sn.add_argument("out", type=Path)
    sn.add_argument("--scenario", default="base")
    sn.add_argument("--units", default="fs_engineering", choices=list(DISPLAY_PRESETS))
    rp = sub.add_parser("report", help="Yazdırılabilir mühendislik raporu (HTML; tarayıcıdan PDF)")
    rp.add_argument("folder", type=Path)
    rp.add_argument("out", type=Path)
    rp.add_argument("--scenario", default="base")
    rp.add_argument("--units", default="fs_engineering", choices=list(DISPLAY_PRESETS))
    rp.add_argument("--compare", default="", help="karşılaştırılacak senaryolar, virgülle; 'all' bütün senaryolar")
    rp.add_argument("--sweeps", default=None, help="taranacak parametreler, virgülle (varsayılan dört parametre)")
    rp.add_argument("--author", default="")
    sv = sub.add_parser("serve", help="API'yi ve derlenmiş arayüzü yerelde çalıştır")
    sv.add_argument("--workspace", type=Path, default=Path.cwd(), help="projelerin bulunduğu klasör")
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--ui", type=Path, default=None, help="derlenmiş arayüz klasörü (varsayılan: ui/dist)")
    sv.add_argument("--host", default="127.0.0.1", help="sunucuda 0.0.0.0 (ters vekil arkasında)")
    sv.add_argument("--open", action="store_true", help="sunucu açılınca tarayıcıda aç")
    fp = sub.add_parser(
        "fill-placeholders",
        help="Eksik parametreleri yer tutucu değerlerle doldur (var olanlara dokunmaz; kaynak 'placeholder')",
    )
    fp.add_argument("folder", type=Path)
    fp.add_argument(
        "file", nargs="?", default=None, help="paketteki ad ya da JSON dosya yolu (verilmezse paketteki tüm setler)"
    )
    fp.add_argument("--author", required=True)
    fp.add_argument("--unlock", action="store_true", help="parametrenin gate'i kilitliyse kilidi açarak doldur")
    setp = sub.add_parser("set", help="Temel sette bir parametreyi değiştir (yeni revizyon; sebep zorunlu)")
    setp.add_argument("folder", type=Path)
    setp.add_argument("param_id")
    setp.add_argument("value", nargs="+", help="sayı, üç sayı (vektör) ya da seçenek adı")
    setp.add_argument("--unit", default=None, help="girilen değerin birimi (ör. mm); verilmezse SI")
    setp.add_argument(
        "--source", required=True, choices=["measured", "calculated", "estimated", "design_target", "imported"]
    )
    setp.add_argument("--reason", required=True)
    setp.add_argument("--author", required=True)
    setp.add_argument("--note", default="")
    setp.add_argument("--unlock", action="store_true", help="parametrenin gate'i kilitliyse kilidi açarak değiştir")
    gt = sub.add_parser("gates", help="Gate durumları: kilitli, kullanılabilir, kilitlenebilir (K-017)")
    gt.add_argument("folder", type=Path)
    gt.add_argument("--scenario", default="base")
    lkp = sub.add_parser("lock", help="Gate'i kilitle (kurallar denetlenir)")
    lkp.add_argument("folder", type=Path)
    lkp.add_argument("gate")
    lkp.add_argument("--author", required=True)
    lkp.add_argument("--scenario", default="base")
    lkp.add_argument("--note", default="")
    ulp = sub.add_parser("unlock", help="Gate kilidini aç (bağlı gate'ler de açılır)")
    ulp.add_argument("folder", type=Path)
    ulp.add_argument("gate")
    ulp.add_argument("--author", required=True)
    ulp.add_argument("--reason", required=True)
    ulp.add_argument("--scenario", default="base")
    v = sub.add_parser("revisions", help="Revizyon geçmişi")
    v.add_argument("folder", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "import-gatevd":
        s, rep = import_gatevd(args.source, args.folder, name=args.name, author=args.author, tire_file=args.tire)
        print(f"Proje oluşturuldu: {s.folder} ({len(rep.mapped)} parametre, {len(rep.unmapped)} ham değer saklandı)")
        for w in rep.warnings:
            print("UYARI:", w)
        return 0
    if args.cmd == "serve":
        return _serve(args.workspace, args.port, args.ui, args.host, args.open)
    s = ProjectSession.open(args.folder)
    if args.cmd == "snapshot":
        import json

        from .views import snapshot

        data = snapshot(s, default_engine(), args.scenario, args.units)
        args.out.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        print(f"Önizleme verisi yazıldı: {args.out}")
        return 0
    if args.cmd == "report":
        from .report import DEFAULT_SWEEPS, build_report

        comp = list(s.project.scenarios) if args.compare == "all" else [x for x in args.compare.split(",") if x]
        sw = DEFAULT_SWEEPS if args.sweeps is None else tuple(x for x in args.sweeps.split(",") if x)
        html = build_report(s, default_engine(), args.scenario, args.units, comp or None, sw, args.author)
        args.out.write_text(html, encoding="utf-8")
        print(f"Rapor yazıldı: {args.out} (tarayıcıda açıp Yazdır → PDF)")
        return 0
    if args.cmd == "params":
        for pid, pv in sorted(s.resolve(args.scenario).items()):
            d = CATALOG.get(pid)
            shown = (
                _fmt(pid, pv.value, args.units)
                if d.kind == ValueKind.SCALAR and isinstance(pv.value, float)
                else str(pv.value)
            )
            print(f"{pid:45s} {shown:>18s}  [{pv.source.value}, rev {pv.revision}]  {d.name}")
        return 0
    if args.cmd == "fill-placeholders":
        from .project.placeholders import fill_placeholders

        try:
            from .project.manage import placeholder_sets

            names = [args.file] if args.file else [p["id"] for p in placeholder_sets()]
            added, kept = fill_placeholders(s, names, args.author, unlock=args.unlock)
        except LockedGateError as e:
            print(f"HATA: {e}\nKilidi açarak doldurmak için --unlock ekle.")
            return 2
        print(f"{len(added)} parametre yer tutucuyla dolduruldu, {len(kept)} parametre zaten vardı (dokunulmadı).")
        for pid in added:
            print("  +", pid)
        return 0
    if args.cmd == "set":
        from .params import CATALOG as CAT
        from .params import DataSource
        from .params import ValueKind as VK
        from .project.store import ProjectError

        try:
            d = CAT.get(args.param_id)
        except KeyError:
            print(f"HATA: bilinmeyen parametre {args.param_id}")
            return 2
        raw = [v.replace(",", ".") for v in args.value]
        val: float | list[float] | str
        try:
            if d.kind == VK.CHOICE:
                val = args.value[0]
            elif d.kind == VK.VECTOR3:
                val = [float(x) for x in raw]
            else:
                val = float(raw[0])
        except ValueError:
            print(f"HATA: {args.param_id} için geçersiz değer: {' '.join(args.value)}")
            return 2
        try:
            with s.change(reason=args.reason, author=args.author, unlock=args.unlock) as cs:
                cs.set(args.param_id, val, args.unit, source=DataSource(args.source), note=args.note)
        except LockedGateError as e:
            print(f"HATA: {e}\nKilidi açarak değiştirmek için --unlock ekle.")
            return 2
        except (ValueError, ProjectError) as e:
            print(f"HATA: {e}")
            return 2
        unit = f" {args.unit}" if args.unit else ""
        print(f"{args.param_id} = {' '.join(args.value)}{unit} (revizyon {s.project.revision})")
        return 0
    if args.cmd in ("gates", "lock", "unlock"):
        from .gateflow import GateError, gate_rows, lock_gate, unlock_gate

        try:
            if args.cmd == "lock":
                lr = lock_gate(s, default_engine(), args.gate, args.author, args.scenario, args.note)
                n = len(lr["accepted_warnings"])
                print(f"{args.gate} kilitlendi (revizyon {lr['revision']}); kabul edilen uyarı: {n}")
                return 0
            if args.cmd == "unlock":
                ur = unlock_gate(s, args.gate, args.author, args.reason, args.scenario)
                print(f"Açılan gate'ler: {', '.join(ur['opened'])} (revizyon {ur['revision']})")
                return 0
        except GateError as e:
            print("HATA:", e)
            return 2
        g = gate_rows(s, default_engine(), args.scenario)
        for row in g["gates"]:
            mark = "🔒" if row["locked"] else ("○" if row["available"] else "·")
            c = row["counts"]
            st = f"{c['pass']} geçti, {c['warn']} uyarı, {c['fail']} kaldı, {c['not_evaluated']} değerlendirilemedi"
            extra = " KİLİTLİ AMA KURAL KARŞILANMIYOR" if row["stale"] else ""
            why = f" — {row['blocked_reason']}" if row["blocked_reason"] and not row["locked"] else ""
            print(f"{mark} {row['id']:3s} {row['name']:24s} {st}{why}{extra}")
        return 0
    if args.cmd == "revisions":
        for rev in s.revisions():
            lks = ", ".join(f"{lc.gate}{'🔒' if lc.locked else '🔓'}" for lc in rev.lock_changes)
            print(
                f"#{rev.number} {rev.timestamp:%Y-%m-%d %H:%M} {rev.author} [{rev.scope}] {rev.reason} "
                f"({len(rev.changes)} değişiklik{'; kilit: ' + lks if lks else ''})"
            )
        return 0
    params = s.resolve(args.scenario)
    rec = default_engine().run(
        params,
        project_id=s.project.id,
        scenario=args.scenario,
        project_revision=s.project.revision,
        parameter_set_hash=parameter_set_hash(params),
        asset_resolver=s.asset_path,
    )
    if args.cmd == "check":
        report = evaluate(rec, params, units=args.units)
        icon = {"pass": "✓", "info": "i", "warn": "!", "fail": "✗", "not_applicable": "-", "not_evaluated": "?"}
        gate = None
        for res in report.results:
            if res.status == Status.PASS and not args.all:
                continue
            if res.gate != gate:
                gate = res.gate
                print(f"\n{gate}")
            tmp = " [GEÇİCİ: yer tutucu girdi]" if res.provisional else ""
            print(f"  {icon[res.status.value]} [{res.basis.value}] {res.title}: {res.message}{tmp}")
        cnt = report.counts
        print(
            f"\n{len(report.results)} gereksinim: {cnt['pass']} geçti, {cnt['warn']} uyarı, {cnt['fail']} kaldı, "
            f"{cnt['info']} bilgi, {cnt['not_evaluated']} değerlendirilemedi, {cnt['not_applicable']} uygulanmaz"
        )
        prov = [r for r in report.results if r.provisional]
        if prov:
            phs = sorted({p for r in prov for p in r.provisional})
            print(
                f"{len(prov)} sonuç GEÇİCİ: {len(phs)} yer tutucu parametreye dayanıyor. Gerçek veri girilince "
                "yeniden değerlendir (vep params ile 'placeholder' kaynaklılara bak)."
            )
        if not args.no_save:
            print("Kaydedildi:", rec.save(s.folder), save_report(report, s.folder))
        return 1 if cnt["fail"] or cnt["not_evaluated"] else 0
    for run in rec.runs:
        tmp = f" GEÇİCİ: {len(run.placeholder_inputs)} yer tutucu girdi" if run.placeholder_inputs else ""
        print(f"[{run.status.value}] {run.module_id} {run.module_version} ({run.validation.value}){tmp}")
        for k, x in run.outputs.items():
            print(f"    {k:60s} {_fmt(k, x, args.units)}")
        for dg in run.diagnostics:
            print(f"    {dg.severity.value.upper()}: {dg.message}")
    if not args.no_save:
        print("Kaydedildi:", rec.save(s.folder))
    return 0 if rec.status.value in ("success", "warning") else 1


def _serve(  # pragma: no cover - sunucu döngüsü
    ws: Path, port: int, ui: Path | None, host: str = "127.0.0.1", open_browser: bool = False
) -> int:
    import os

    try:
        import uvicorn
    except ImportError:
        print("uvicorn gerekli: pip install 'vehicle-engineering-platform[api]'")
        return 1
    ws.mkdir(parents=True, exist_ok=True)
    os.environ["VEP_WORKSPACE"] = str(ws.resolve())
    from vep_api.app import app, mount_ui

    # Öncelik: --ui, geliştirme derlemesi (ui/dist), paketle gelen derleme (vep_api/static; Node.js gerekmez)
    dev = Path(__file__).resolve().parents[2] / "ui" / "dist"
    pkg = Path(__file__).resolve().parents[1] / "vep_api" / "static"
    ui_dir = ui or (dev if (dev / "index.html").exists() else pkg)
    if (ui_dir / "index.html").exists():
        mount_ui(ui_dir)
        print(f"Arayüz: http://127.0.0.1:{port}/   API belgeleri: http://127.0.0.1:{port}/docs")
    else:
        print(f"Derlenmiş arayüz yok ({ui_dir}); yalnız API: http://127.0.0.1:{port}/docs")
    if host != "127.0.0.1" and not os.environ.get("VEP_TEAM_PASSWORD"):
        print("UYARI: dışarıya açık sunucuda VEP_TEAM_PASSWORD tanımlı değil; adresi bilen herkes düzenleyebilir.")
    if open_browser:
        import threading
        import webbrowser

        threading.Timer(2.0, webbrowser.open, args=(f"http://127.0.0.1:{port}/",)).start()
    print(f"Çalışma alanı: {ws.resolve()}   Durdurmak için Ctrl+C.")
    # Ters vekil (Caddy, nginx) arkasında https bilgisi X-Forwarded-Proto'dan gelir (güvenli çerez için).
    uvicorn.run(app, host=host, port=port, proxy_headers=True, forwarded_allow_ips="*")
    return 0


if __name__ == "__main__":
    sys.exit(main())
