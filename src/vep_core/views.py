"""Uygulama katmanı görünümleri: arayüz ve API'nin kullandığı, gösterim birimine çevrilmiş veri.

Mühendislik mantığı içermez; proje, katalog, analiz kaydı ve gereksinim raporunu arayüze uygun sözlüklere çevirir.
``snapshot`` aynı verinin tamamını tek dosyada verir (arayüzün sunucusuz önizleme modu).
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from . import __version__
from .calc import AnalysisRecord, Engine
from .params import CATALOG, ParameterValue, ValueKind
from .project import ProjectSession, parameter_set_hash
from .requirements import REQUIREMENTS, RequirementReport, evaluate
from .units import DISPLAY_PRESETS, Dimension, from_si, pretty_unit

__all__ = [
    "GROUPS",
    "display_outputs",
    "evaluate_project",
    "parameter_rows",
    "project_summary",
    "requirement_catalog",
    "revision_rows",
    "snapshot",
]

GROUPS = {
    "vehicle": "Araç",
    "environment": "Ortam",
    "tire": "Lastik",
    "wheel": "Teker",
    "suspension": "Süspansiyon",
    "chassis": "Şasi",
    "steering": "Direksiyon",
    "aero": "Aero",
    "brakes": "Fren",
    "powertrain": "Güç aktarma",
    "fuel": "Yakıt",
    "mass": "Kütle bütçesi",
    "targets": "Hedefler",
    "tests": "Test koşulları",
}


def _num(x: Any) -> Any:
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, list):
        return [_num(v) for v in x]
    return x


def _unit(dim: Dimension, units: str, override: str | None = None) -> str:
    return override or DISPLAY_PRESETS[units].get(dim, DISPLAY_PRESETS["si"][dim])


def _disp(v: float | list[float], unit: str, dim: Dimension) -> Any:
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return _num(from_si(v, unit, dim))


def project_summary(s: ProjectSession) -> dict[str, Any]:
    p = s.project
    return {
        "id": p.id,
        "name": p.name,
        "vehicle": p.vehicle.model_dump(mode="json", by_alias=True),
        "revision": p.revision,
        "scenarios": [{"id": k, "name": v.name} for k, v in p.scenarios.items()],
        "parameters": len(p.parameters),
        "assets": list(p.assets),
        "unmapped_raw": len((p.imported_raw or {}).get("values", {})),
    }


def _value_row(pid: str, v: ParameterValue, units: str) -> dict[str, Any]:
    d = CATALOG.get(pid)
    row: dict[str, Any] = {
        "id": pid,
        "group": pid.split(".")[0],
        "group_name": GROUPS.get(pid.split(".")[0], pid.split(".")[0]),
        "name": d.name,
        "description": d.description,
        "kind": d.kind.value,
        "dimension": d.dimension.value,
        "si_value": _num(v.value if not isinstance(v.value, tuple) else list(v.value)),
        "si_unit": d.si_unit,
        "source": v.source.value,
        "validation": v.validation.value,
        "revision": v.revision,
        "note": v.source_note,
        "choices": list(d.choices),
    }
    if d.kind in (ValueKind.SCALAR, ValueKind.VECTOR3) and not isinstance(v.value, str):
        unit = _unit(d.dimension, units, d.display_unit if units != "si" else None)  # SI seti gerçekten SI
        val = v.value if isinstance(v.value, float) else [float(x) for x in v.value]
        lim = d.limits
        row |= {
            "display_value": _disp(val, unit, d.dimension),
            "display_unit": unit,
            "unit_label": pretty_unit(unit),
            "display_min": _disp(lim.min, unit, d.dimension) if lim.min is not None else None,
            "display_max": _disp(lim.max, unit, d.dimension) if lim.max is not None else None,
        }
    return row


def parameter_rows(s: ProjectSession, scenario: str = "base", units: str = "fs_engineering") -> list[dict[str, Any]]:
    resolved = s.resolve(scenario)
    order = {g: n for n, g in enumerate(GROUPS)}
    rows = [_value_row(pid, v, units) for pid, v in resolved.items()]
    return sorted(rows, key=lambda r: (order.get(r["group"], 99), r["id"]))


def display_outputs(record: AnalysisRecord, engine: Engine, units: str = "fs_engineering") -> list[dict[str, Any]]:
    """Modül çalıştırmaları, çıktıları gösterim biriminde."""
    out = []
    order = {mid: n for n, mid in enumerate(engine.modules)}  # kayıt sırası: mantıksal akış
    for run in sorted(record.runs, key=lambda r: order.get(r.module_id, 999)):
        spec = engine.modules[run.module_id].spec
        ports = {p.id: p for p in spec.outputs}
        outputs = []
        for oid, x in run.outputs.items():
            dim = ports[oid].dimension
            unit = _unit(dim, units)
            outputs.append(
                {
                    "id": oid,
                    "description": ports[oid].description,
                    "si_value": _num(x),
                    "display_value": _disp(x, unit, dim),
                    "display_unit": unit,
                    "unit_label": pretty_unit(unit),
                }
            )
        out.append(
            {
                "module_id": run.module_id,
                "version": run.module_version,
                "title": spec.title,
                "description": spec.description,
                "method": spec.method,
                "status": run.status.value,
                "validation": run.validation.value,
                "evidence": list(spec.validation_evidence),
                "outputs": outputs,
                "diagnostics": [d.model_dump(mode="json") for d in run.diagnostics],
                "assumptions": [a.text for a in spec.assumptions],
                "equations": [e.model_dump(mode="json") for e in spec.equations],
                "references": [r.citation + (f", {r.location}" if r.location else "") for r in spec.references],
                "input_sources": run.input_sources,
                "duration_ms": run.duration_ms,
                "error": getattr(run, "error", None),
            }
        )
    return out


def revision_rows(s: ProjectSession, units: str = "fs_engineering") -> list[dict[str, Any]]:
    rows = []
    for rev in reversed(s.revisions()):
        changes = []
        for c in rev.changes:
            if c.param_id not in CATALOG:
                continue
            ch: dict[str, Any] = {"id": c.param_id, "name": CATALOG.get(c.param_id).name}
            for side, pv in (("before", c.before), ("after", c.after)):
                ch[side] = None if pv is None else _value_row(c.param_id, pv, units)
            changes.append(ch)
        rows.append(
            {
                "number": rev.number,
                "timestamp": rev.timestamp.isoformat(),
                "author": rev.author,
                "reason": rev.reason,
                "scope": rev.scope,
                "count": len(rev.changes),
                "changes": changes[:200],
            }
        )
    return rows


def requirement_catalog() -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "version": r.version,
            "gate": r.gate,
            "department": r.department,
            "title": r.title,
            "basis": r.basis.value,
            "dimension": r.dimension.value,
            "uses": list(r.all_ids),
            "bounds": [
                {"op": b.op, "limit": b.limit, "severity": b.severity.value, "factor": b.factor, "offset": b.offset}
                for b in r.bounds
            ],
            "levers": list(r.levers),
            "related_gates": list(r.related_gates),
            "references": list(r.references),
        }
        for r in REQUIREMENTS
    ]


def evaluate_project(
    s: ProjectSession, engine: Engine, scenario: str = "base", units: str = "fs_engineering", save: bool = False
) -> tuple[AnalysisRecord, RequirementReport]:
    params = s.resolve(scenario)
    rec = engine.run(
        params,
        project_id=s.project.id,
        scenario=scenario,
        project_revision=s.project.revision,
        parameter_set_hash=parameter_set_hash(params),
        asset_resolver=s.asset_path,
    )
    rep = evaluate(rec, params, units=units)
    if save:
        from .requirements import save_report

        rec.save(s.folder)
        save_report(rep, s.folder)
    return rec, rep


def snapshot(
    s: ProjectSession, engine: Engine, scenario: str = "base", units: str = "fs_engineering"
) -> dict[str, Any]:
    """Arayüzün bütün sayfaları için tek dosya (sunucusuz önizleme)."""
    rec, rep = evaluate_project(s, engine, scenario, units)
    return {
        "schema": "vep.ui_snapshot/1",
        "created_at": datetime.now(UTC).isoformat(),
        "platform_version": __version__,
        "units": units,
        "scenario": scenario,
        "summary": project_summary(s),
        "parameters": parameter_rows(s, scenario, units),
        "analysis": {
            "analysis_id": rec.analysis_id,
            "status": rec.status.value,
            "created_at": rec.created_at.isoformat(),
            "parameter_set_hash": rec.parameter_set_hash,
            "modules": display_outputs(rec, engine, units),
        },
        "requirements": rep.model_dump(mode="json", by_alias=True),
        "requirement_catalog": requirement_catalog(),
        "revisions": revision_rows(s, units),
    }
