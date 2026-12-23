"""Komut satırı: ``vep import-gatevd``, ``vep params``, ``vep analyze``, ``vep revisions``."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from .modules import default_engine
from .params import CATALOG, ValueKind
from .project import ProjectSession, parameter_set_hash
from .project.importers import import_gatevd
from .units import DISPLAY_PRESETS, from_si

_PRETTY = {
    "dimensionless": "",
    "percent": "%",
    "gn": "g",
    "deg/gn": "°/g",
    "deg": "°",
    "m/s**2": "m/s²",
    "kg*m": "kg·m",
    "N*m/deg": "N·m/°",
    "N/deg": "N/°",
}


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
    return f"{v:.5g} {_PRETTY.get(unit, unit)}".rstrip()


def main(argv: list[str] | None = None) -> int:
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
    v = sub.add_parser("revisions", help="Revizyon geçmişi")
    v.add_argument("folder", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "import-gatevd":
        s, rep = import_gatevd(args.source, args.folder, name=args.name, author=args.author, tire_file=args.tire)
        print(f"Proje oluşturuldu: {s.folder} ({len(rep.mapped)} parametre, {len(rep.unmapped)} ham değer saklandı)")
        for w in rep.warnings:
            print("UYARI:", w)
        return 0
    s = ProjectSession.open(args.folder)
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
    if args.cmd == "revisions":
        for rev in s.revisions():
            print(
                f"#{rev.number} {rev.timestamp:%Y-%m-%d %H:%M} {rev.author} [{rev.scope}] {rev.reason} "
                f"({len(rev.changes)} değişiklik)"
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
    for run in rec.runs:
        print(f"[{run.status.value}] {run.module_id} {run.module_version} ({run.validation.value})")
        for k, x in run.outputs.items():
            print(f"    {k:60s} {_fmt(k, x, args.units)}")
        for dg in run.diagnostics:
            print(f"    {dg.severity.value.upper()}: {dg.message}")
    if not args.no_save:
        print("Kaydedildi:", rec.save(s.folder))
    return 0 if rec.status.value in ("success", "warning") else 1


if __name__ == "__main__":
    sys.exit(main())
