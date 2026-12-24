"""Uygulama katmanı görünümleri: arayüz ve API'nin kullandığı, gösterim birimine çevrilmiş veri.

Mühendislik mantığı içermez; proje, katalog, analiz kaydı ve gereksinim raporunu arayüze uygun sözlüklere çevirir.
``snapshot`` aynı verinin tamamını tek dosyada verir (arayüzün sunucusuz önizleme modu).
"""

from __future__ import annotations

import contextlib
import math
from datetime import UTC, datetime
from typing import Any

from . import __version__
from .calc import AnalysisRecord, Engine
from .params import CATALOG, DataSource, ParameterValue, ValueKind
from .project import ProjectSession, parameter_set_hash
from .requirements import REQUIREMENTS, RequirementReport, evaluate
from .units import DISPLAY_PRESETS, Dimension, from_si, pretty_unit
from .xref import xref_index

__all__ = [
    "GROUPS",
    "compare",
    "create_scenario",
    "derived_updates",
    "display_outputs",
    "evaluate_project",
    "parameter_rows",
    "project_summary",
    "requirement_catalog",
    "revision_rows",
    "scenario_rows",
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
    "hardpoints": "Sert noktalar",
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


def input_users(engine: Engine) -> dict[str, list[str]]:
    """Parametre → onu girdi olarak kullanan modüller (kayıt sırasıyla)."""
    out: dict[str, list[str]] = {}
    for mid, m in engine.modules.items():
        for p in m.spec.inputs:
            if p.id not in engine.producer:
                out.setdefault(p.id, []).append(mid)
    return out


def _missing_row(pid: str, units: str) -> dict[str, Any]:
    """Projede değeri olmayan katalog parametresi: arayüzde 'girilmedi' olarak gösterilir ve girilebilir."""
    d = CATALOG.get(pid)
    row: dict[str, Any] = {
        "id": pid,
        "group": pid.split(".")[0],
        "group_name": GROUPS.get(pid.split(".")[0], pid.split(".")[0]),
        "name": d.name,
        "description": d.description,
        "kind": d.kind.value,
        "dimension": d.dimension.value,
        "si_value": None,
        "si_unit": d.si_unit,
        "source": None,
        "validation": None,
        "revision": None,
        "note": "",
        "choices": list(d.choices),
        "missing": True,
    }
    if d.kind in (ValueKind.SCALAR, ValueKind.VECTOR3):
        unit = _unit(d.dimension, units, d.display_unit if units != "si" else None)
        lim = d.limits
        row |= {
            "display_value": None,
            "display_unit": unit,
            "unit_label": pretty_unit(unit),
            "display_min": _disp(lim.min, unit, d.dimension) if lim.min is not None else None,
            "display_max": _disp(lim.max, unit, d.dimension) if lim.max is not None else None,
        }
    return row


def parameter_rows(
    s: ProjectSession,
    scenario: str = "base",
    units: str = "fs_engineering",
    *,
    include_missing: bool = False,
    engine: Engine | None = None,
) -> list[dict[str, Any]]:
    """Projedeki parametreler; ``include_missing`` ise katalogda olup girilmemiş olanlar da (``missing: True``).

    ``engine`` verilirse her satır onu kullanan modülleri taşır (``used_by``); girilmemiş bir parametrenin neyi
    bloke ettiğini göstermek için.
    """
    resolved = s.resolve(scenario)
    order = {g: n for n, g in enumerate(GROUPS)}
    over = s.project.scenarios[scenario].overrides if scenario != "base" else {}
    base = s.project.parameters
    rows = []
    for pid, v in resolved.items():
        row = _value_row(pid, v, units)
        row["overridden"] = pid in over
        if pid in over and pid in base:
            b = _value_row(pid, base[pid], units)
            row["base_display_value"] = b.get("display_value", b["si_value"])
        rows.append(row)
    if include_missing:
        rows += [_missing_row(d.id, units) for d in CATALOG if d.id not in resolved]
    if engine is not None:
        users = input_users(engine)
        for r in rows:
            r["used_by"] = users.get(r["id"], [])
    from .gates import gate_of

    locked = set(s.locks(scenario))
    for r in rows:
        g = gate_of(r["id"])
        r["gate"] = g
        r["gate_locked"] = g in locked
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
                "placeholder_inputs": run.placeholder_inputs,
                "duration_ms": run.duration_ms,
                "error": getattr(run, "error", None),
            }
        )
    return out


def _gate_name(g: str) -> str:
    from .gates import GI

    return GI[g].name if g in GI else g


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
                "lock_changes": [
                    {"gate": lc.gate, "name": _gate_name(lc.gate), "locked": lc.locked} for lc in rev.lock_changes
                ],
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
        "parameters": parameter_rows(s, scenario, units, include_missing=True, engine=engine),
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
        "scenarios": scenario_rows(s),
        "comparison": compare(s, engine, [r["id"] for r in scenario_rows(s)][:6], units),
        **_advice(s, engine, scenario, units, rep),
        "derived": derived_updates(s, engine, scenario, units),
        "curves": kinematic_curves(s, scenario),
        "gates": _gates_for_snapshot(s, engine, scenario, rep),
        "poses": kinematic_poses(s, scenario, engine=engine),
        **_mechanism_snapshot(s, scenario),
        "xref": xref_index(engine),
    }


SNAPSHOT_SWEEPS = (
    "targets.lltd_front",
    "brakes.balance_bar_front",
    "steering.rack_travel_per_revolution",
    "aero.balance_front",
)


def _gates_for_snapshot(s: ProjectSession, engine: Engine, scenario: str, rep: RequirementReport) -> dict[str, Any]:
    from .gateflow import gate_rows

    return gate_rows(s, engine, scenario, rep)


def _advice(s: ProjectSession, engine: Engine, scenario: str, units: str, rep: RequirementReport) -> dict[str, Any]:
    """Önizleme için önceden hesaplanmış öneriler (geçmeyen gereksinimler) ve birkaç parametre taraması."""
    from .advisor import AdvisorError, suggest, sweep

    advice = {}
    for r in rep.results:
        if r.status.value in ("fail", "warn", "info"):
            advice[r.id] = suggest(s, engine, r.id, scenario, units)
    sweeps = {}
    for pid in SNAPSHOT_SWEEPS:
        try:
            sweeps[pid] = sweep(s, engine, pid, scenario, units)
        except AdvisorError:
            continue
    return {"advice": advice, "sweeps": sweeps}


# ---------------------------------------------------------------------------------------------------- senaryolar
def scenario_rows(s: ProjectSession) -> list[dict[str, Any]]:
    rows = [
        {
            "id": "base",
            "name": "Temel",
            "description": "Projenin temel parametre seti",
            "overrides": 0,
            "override_ids": [],
        }
    ]
    for sc in s.project.scenarios.values():
        rows.append(
            {
                "id": sc.id,
                "name": sc.name,
                "description": sc.description,
                "overrides": len(sc.overrides),
                "override_ids": sorted(sc.overrides),
            }
        )
    return rows


def create_scenario(
    s: ProjectSession, sid: str, name: str, description: str, author: str, copy_from: str | None = None
) -> dict[str, Any]:
    """Yeni senaryo; ``copy_from`` verilirse o senaryonun farkları tek revizyonla kopyalanır."""
    s.add_scenario(sid, name, description)
    if copy_from and copy_from != "base":
        src = s.project.scenarios[copy_from]
        with s.change(f"'{src.name}' senaryosundan kopyalandı", author, sid) as cs:
            for pid, pv in src.overrides.items():
                cs.set(
                    pid,
                    pv.value if not isinstance(pv.value, tuple) else list(pv.value),
                    source=pv.source,
                    validation=pv.validation,
                    note=pv.source_note,
                )
    return next(r for r in scenario_rows(s) if r["id"] == sid)


def _close(a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        if not (math.isfinite(a) and math.isfinite(b)):
            return (math.isnan(a) and math.isnan(b)) or a == b
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    return bool(a == b)


def compare(s: ProjectSession, engine: Engine, scenarios: list[str], units: str = "fs_engineering") -> dict[str, Any]:
    """Senaryoları yan yana: özet, parametre farkları, gereksinim ve çıktı değerleri. İlk senaryo referanstır."""
    if not 1 <= len(scenarios) <= 6:
        raise ValueError("1 ile 6 arasında senaryo seç")
    names = {r["id"]: r["name"] for r in scenario_rows(s)}
    evals = {sid: evaluate_project(s, engine, sid, units) for sid in scenarios}
    resolved = {sid: s.resolve(sid) for sid in scenarios}
    ref = scenarios[0]

    summary = []
    for sid in scenarios:
        rec, rep = evals[sid]
        summary.append(
            {
                "id": sid,
                "name": names[sid],
                "overrides": 0 if sid == "base" else len(s.project.scenarios[sid].overrides),
                "analysis_status": rec.status.value,
                "analysis_id": rec.analysis_id,
                "parameter_set_hash": rec.parameter_set_hash,
                "counts": rep.counts,
            }
        )

    params = []
    ids = sorted(set().union(*(set(r) for r in resolved.values())))
    for pid in ids:
        vals = [resolved[sid].get(pid) for sid in scenarios]
        if all(v is not None for v in vals) and all(_close(v.value, vals[0].value) for v in vals if v):  # type: ignore[union-attr]
            continue
        cells = []
        for sid, v in zip(scenarios, vals, strict=True):
            row = _value_row(pid, v, units) if v is not None else None
            cells.append(
                {
                    "display_value": row.get("display_value", row["si_value"]) if row else None,
                    "source": row["source"] if row else None,
                    "overridden": sid != "base" and pid in s.project.scenarios[sid].overrides,
                }
            )
        d = CATALOG.get(pid)
        unit = _unit(d.dimension, units, d.display_unit if units != "si" else None)
        params.append(
            {
                "id": pid,
                "name": d.name,
                "group_name": GROUPS.get(pid.split(".")[0], ""),
                "unit_label": pretty_unit(unit),
                "values": cells,
            }
        )

    reqs = []
    for i, r0 in enumerate(evals[ref][1].results):
        rs = [evals[sid][1].results[i] for sid in scenarios]
        differs = any(r.status != r0.status for r in rs) or any(
            not _close(r.value if r.value is not None else math.nan, r0.value if r0.value is not None else math.nan)
            for r in rs
        )
        reqs.append(
            {
                "id": r0.id,
                "gate": r0.gate,
                "title": r0.title,
                "basis": r0.basis.value,
                "unit_label": r0.unit_label,
                "status_differs": any(r.status != r0.status for r in rs),
                "value_differs": differs,
                "cells": [{"status": r.status.value, "display_value": r.display_value} for r in rs],
            }
        )

    outs = []
    disp = {sid: display_outputs(evals[sid][0], engine, units) for sid in scenarios}
    for mi, m0 in enumerate(disp[ref]):
        rows = {sid: {o["id"]: o for o in disp[sid][mi]["outputs"]} for sid in scenarios}
        all_ids = list(dict.fromkeys(oid for sid in scenarios for oid in rows[sid]))
        for oid in all_ids:
            ocells = [rows[sid].get(oid) for sid in scenarios]
            ovals = [c["si_value"] if c else None for c in ocells]
            differs = any(
                (v is None) != (ovals[0] is None)
                or (v is not None and ovals[0] is not None and not _close(v, ovals[0]))
                for v in ovals
            )
            first = next(c for c in ocells if c)
            outs.append(
                {
                    "id": oid,
                    "module_id": m0["module_id"],
                    "description": first["description"],
                    "unit_label": first["unit_label"],
                    "differs": differs,
                    "values": [c["display_value"] if c else None for c in ocells],
                }
            )
    return {"scenarios": summary, "parameters": params, "requirements": reqs, "outputs": outs}


# ------------------------------------------------------------------------------------------- türetilmiş değerler
#: Sert noktalardan hesaplanan büyüklük → tasarımda elle girilen karşılığı (K-015)
DERIVED = (
    ("suspension_kinematics.kingpin_inclination", "steering.kingpin_inclination"),
    ("suspension_kinematics.caster", "steering.caster"),
    ("suspension_kinematics.kingpin_offset_at_hub", "steering.kingpin_offset_at_hub"),
    ("suspension_kinematics.caster_offset_at_hub", "steering.caster_offset_at_hub"),
    ("suspension_kinematics.roll_center_height", "suspension.roll_center_height_front"),
    ("suspension_kinematics.camber_recovery", "suspension.camber_recovery_front"),
    ("suspension_kinematics.steering_arm_length", "steering.arm_length"),
    ("suspension_kinematics.steering_arm_angle", "steering.arm_angle"),
    ("suspension_kinematics.rack_inner_joint_x", "steering.rack_inner_joint_x"),
    ("suspension_kinematics.rack_inner_joint_y", "steering.rack_inner_joint_y"),
    ("rear_suspension_kinematics.roll_center_height", "suspension.roll_center_height_rear"),
    ("rear_suspension_kinematics.camber_recovery", "suspension.camber_recovery_rear"),
)


def derived_updates(
    s: ProjectSession, engine: Engine, scenario: str = "base", units: str = "fs_engineering"
) -> dict[str, Any]:
    """Sert noktalardan hesaplanan değerler ile girilen değerler; farklı olanlar güncelleme önerisidir.

    Hesap zinciri bilinçli olarak otomatik bağlanmaz (K-015): girilen değer kişinin kararıdır. Kişi isterse bu
    listeyi "Hesaplanmış" kaynağıyla ve analiz kimliği notuyla kaydeder. Yer tutucu sert noktalardan gelen satırlar
    ``provisional`` işaretlidir ve kaydedilmesi önerilmez (yer tutucu, hesaplanmış veriye dönüşmemeli).
    """
    params = s.resolve(scenario)
    rec = engine.run(params, asset_resolver=s.asset_path)
    runs = {r.module_id: r for r in rec.runs}
    rows = []
    notes = []
    any_ok = False
    for out, pid in DERIVED:
        mid = out.split(".")[0]
        run = runs.get(mid)
        if run is None or run.status.value not in ("success", "warning"):
            why = _why(run.diagnostics) if run else "modül yok"
            note = f"{mid} hesaplanamadı: {why}"
            if note not in notes:
                notes.append(note)
            continue
        any_ok = True
        x = run.outputs[out]
        d = CATALOG.get(pid)
        unit = _unit(d.dimension, units, d.display_unit if units != "si" else None)
        cur = params.get(pid)
        cv = cur.value if cur is not None and isinstance(cur.value, float) else None
        rows.append(
            {
                "param_id": pid,
                "name": d.name,
                "from_output": out,
                "module_version": run.module_version,
                "computed": _disp(x, unit, d.dimension),
                "current": _disp(cv, unit, d.dimension) if cv is not None else None,
                "unit": unit,
                "unit_label": pretty_unit(unit),
                "differs": cv is None or not _close(float(x), float(cv)),
                "delta": _disp(x, unit, d.dimension) - _disp(cv, unit, d.dimension) if cv is not None else None,
                "source": cur.source.value if cur is not None else None,
                "provisional": list(run.placeholder_inputs),
            }
        )
    if not any_ok:
        return {"available": False, "note": "Kinematik hesaplanamadı: " + " · ".join(notes), "rows": []}
    return {
        "available": True,
        "module_version": runs["suspension_kinematics"].module_version if "suspension_kinematics" in runs else "",
        "analysis_id": rec.analysis_id,
        "rows": rows,
        "notes": notes,
    }


def _why(diags: Any) -> str:
    miss = [d.port for d in diags if d.code == "missing_input"]
    rest = [d.message for d in diags if d.code != "missing_input"]
    if miss:
        rest.insert(0, f"{len(miss)} zorunlu girdi eksik ({', '.join(miss[:3])}{' …' if len(miss) > 3 else ''})")
    return "; ".join(rest)


BUMP_Z_MM = tuple(x / 2 for x in range(-60, 61, 5))  # −30 … +30 mm, 2,5 mm adım
ROLL_DEG = tuple(x / 4 for x in range(0, 13))  # 0 … 3°


def kinematic_curves(s: ProjectSession, scenario: str = "base") -> dict[str, Any]:
    """Ön ve arka köşe için tekerlek yolu ve gövde yalpası eğrileri (derece, mm). Hesaplanamayan aks None.

    Yalpa: dış teker z = +(t/2)·tanφ, iç teker z = −(t/2)·tanφ; yere göre kamber dış teker γ(z) + φ, iç teker
    γ(z) − φ (+: üst dışa). Simetrik köşe ve rijit lastik varsayımı (suspension_kinematics ile aynı).
    """
    from .modules.kinematics import (
        CORNER_INPUTS,
        REAR_CORNER_INPUTS,
        _corner,
        _rear_corner,
        corner_curves,
    )
    from .modules.rocker import ROCKER_POINTS, Rocker

    params = s.resolve(scenario)
    rd = 180 / math.pi

    def axle(ports: Any, build: Any, track_id: str) -> dict[str, Any] | None:
        ids = [p.id for p in ports]
        if any(i not in params for i in ids):
            miss = [i for i in ids if i not in params]
            return {"error": f"{len(miss)} girdi eksik: " + ", ".join(miss[:3]) + (" …" if len(miss) > 3 else "")}
        vals: dict[str, Any] = {}
        side = "front" if track_id == "vehicle.track_front" else "rear"
        for i in [*ids, f"hardpoints.{side}_pushrod_mount"]:  # bağlantı rocker MR'sini etkiler (K-022)
            if i in params:
                v = params[i].value
                vals[i] = list(v) if isinstance(v, tuple) else v
        try:
            k = build(vals)
        except ValueError as e:
            return {"error": str(e)}
        b = corner_curves(k, BUMP_Z_MM)
        t = float(vals[track_id])
        outer, inner = [], []
        for ph in ROLL_DEG:
            z = (t / 2) * math.tan(ph / rd) * 1e3
            co = corner_curves(k, (z, -z))["camber"]
            outer.append(None if co[0] is None else co[0] * rd + ph)
            inner.append(None if co[1] is None else co[1] * rd - ph)
        side = "front" if track_id == "vehicle.track_front" else "rear"
        rids = [f"hardpoints.{side}_{n}" for n in ROCKER_POINTS]
        mr: list[float | None] | None = None
        mr_err = None
        if all(i in params for i in rids):
            try:
                r = Rocker(k, {n: _v3(params[i].value) for n, i in zip(ROCKER_POINTS, rids, strict=True)})
                mr = [r.motion_ratio(z / 1e3) for z in BUMP_Z_MM]
            except (ValueError, ZeroDivisionError) as e:
                mr_err = str(e)
        else:
            mr_err = "rocker noktaları girilmedi"
        return {
            "toe": [None if v is None else v * rd for v in b["toe"]],
            "camber": [None if v is None else v * rd for v in b["camber"]],
            "roll_outer_camber": outer,
            "roll_inner_camber": inner,
            "motion_ratio": mr,
            "motion_ratio_error": mr_err,
            "motion_ratio_provisional": sorted(
                i for i in [*ids, *rids] if mr and params[i].source.value == "placeholder"
            ),
            "provisional": sorted(i for i in ids if params[i].source.value == "placeholder"),
        }

    return {
        "bump_z_mm": list(BUMP_Z_MM),
        "roll_deg": list(ROLL_DEG),
        "front": axle(CORNER_INPUTS, _corner, "vehicle.track_front"),
        "rear": axle(REAR_CORNER_INPUTS, _rear_corner, "vehicle.track_rear"),
    }


def _v3(v: Any) -> tuple[float, float, float]:
    return (float(v[0]), float(v[1]), float(v[2]))


POSE_Z_MM = tuple(range(-30, 31, 5))


def kinematic_poses(
    s: ProjectSession,
    scenario: str = "base",
    overrides: dict[str, Any] | None = None,
    engine: Engine | None = None,
) -> dict[str, Any]:
    """3B görünüm için ön ve arka köşe: sabit noktalar, tekerlek yolunda hareketli noktalar, teker (SI, m).

    ``overrides`` (SI değerler) bekleyen değişiklikleri kaydetmeden önizlemek içindir; projeye yazılmaz.
    """
    from .modules.kinematics import (
        CORNER_INPUTS,
        CORNER_POINTS,
        HARDPOINTS,
        REAR_CORNER_INPUTS,
        REAR_HARDPOINTS,
        _corner,
        _rear_corner,
        corner_poses,
    )
    from .modules.rocker import rocker_poses
    from .params import CATALOG as CAT

    params = s.resolve(scenario)
    vals: dict[str, Any] = {}
    for pid, pv in params.items():
        v = pv.value
        vals[pid] = list(v) if isinstance(v, tuple) else v
    bad: list[str] = []
    for pid, v in (overrides or {}).items():
        if pid not in CAT:
            bad.append(pid)
            continue
        vals[pid] = list(v) if isinstance(v, (list, tuple)) else v
    if bad:
        raise KeyError("Bilinmeyen parametre: " + ", ".join(bad))

    def rocker(k: Any, side: str, poses: list[dict[str, Any]]) -> dict[str, Any]:
        """Rocker noktaları ve tekerlek yolunda hareketi; pozlara pushrod iç ucu ve yay-damper ucu eklenir (K-021)."""
        from .modules.rocker import ROCKER_POINTS, Rocker

        rid = {n: f"hardpoints.{side}_{n}" for n in ROCKER_POINTS}
        info: dict[str, Any] = {
            "points": {n: vals.get(i) for n, i in rid.items()},
            "param_ids": rid,
            "provisional": sorted(
                i
                for i in rid.values()
                if i in params and params[i].source.value == "placeholder" and i not in (overrides or {})
            ),
        }
        miss = [i for i in rid.values() if i not in vals]
        if miss:
            return info | {"error": f"{len(miss)} rocker noktası girilmedi"}
        try:
            r = Rocker(k, {n: _v3(vals[i]) for n, i in rid.items()})
            rp = rocker_poses(r, POSE_Z_MM)
            ratio = r.force_ratio()
        except (ValueError, ZeroDivisionError) as e:
            return info | {"error": str(e)}
        for p in poses:
            p.update(rp.get(p["z_mm"], {}))
        return info | {"force_ratio": ratio, "damper_length_static": r.Ld0}

    def axle(ports: Any, build: Any, names: tuple[str, ...], track: str, camber: str) -> dict[str, Any]:
        ids = [p.id for p in ports]
        miss = [i for i in ids if i not in vals]
        prov = sorted(
            i for i in ids if i in params and params[i].source.value == "placeholder" and i not in (overrides or {})
        )
        pts = {g: vals.get(f"hardpoints.{n}") for g, n in zip(CORNER_POINTS, names, strict=True)}
        base = {
            "points": pts,
            "param_ids": {g: f"hardpoints.{n}" for g, n in zip(CORNER_POINTS, names, strict=True)},
            "provisional": prov,
        }
        if miss:
            return base | {"error": f"{len(miss)} girdi eksik", "poses": []}
        side = "front" if names is HARDPOINTS else "rear"
        mid = f"hardpoints.{side}_pushrod_mount"  # K-022: pushrod dış ucunun hareketi bağlantıya göre
        try:
            k = build({i: vals[i] for i in [*ids, mid] if i in vals})
        except (ValueError, ZeroDivisionError) as e:
            return base | {"error": str(e), "poses": []}
        poses = corner_poses(k, POSE_Z_MM)
        return base | {
            "loads": None,
            "pushrod_mount": k.mount,
            "pushrod_mount_assumed": not vals.get(f"hardpoints.{side}_pushrod_mount"),
            "rocker": rocker(k, side, poses),
            "poses": poses,
            "wheel_radius": float(vals["tire.loaded_radius"]),
            "track": float(vals[track]),
            "static_camber": float(vals[camber]),
        }

    out: dict[str, Any] = {
        "z_mm": list(POSE_Z_MM),
        "wheelbase": vals.get("vehicle.wheelbase"),
        "front": axle(CORNER_INPUTS, _corner, HARDPOINTS, "vehicle.track_front", "suspension.static_camber_front"),
        "rear": axle(
            REAR_CORNER_INPUTS, _rear_corner, REAR_HARDPOINTS, "vehicle.track_rear", "suspension.static_camber_rear"
        ),
        "overrides": sorted(overrides or {}),
    }
    if engine is not None:
        _attach_link_loads(out, s, engine, params, overrides or {})
    return out


def _attach_link_loads(
    out: dict[str, Any], s: ProjectSession, engine: Engine, params: Any, overrides: dict[str, Any]
) -> None:
    """Ön ve arka bağlantı yüklerini (statik konum, üç yük durumu) 3B görünüm verisine ekler (K-020).

    Bekleyen değişiklikler yalnız projede değeri olan parametrelere uygulanır; ilk kez girilen bir parametre yük
    önizlemesine girmez (``loads_note``).
    """
    from .modules.kinematics import CASES, MEMBER_NAMES, MEMBERS, REAR_MEMBER_NAMES, REAR_MEMBERS

    p = dict(params)
    skipped = []
    for pid, v in overrides.items():
        if pid not in p:
            skipped.append(pid)
            continue
        val = tuple(float(x) for x in v) if isinstance(v, (list, tuple)) else v if isinstance(v, str) else float(v)
        p[pid] = p[pid].model_copy(update={"value": val, "source": DataSource.DESIGN_TARGET})
    rec = engine.run(p, modules=["link_loads", "rear_link_loads"], asset_resolver=s.asset_path, use_cache=False)
    cases = [{"id": c, "name": n} for c, n in CASES]
    for key, mid, members, names in (
        ("front", "link_loads", MEMBERS, MEMBER_NAMES),
        ("rear", "rear_link_loads", REAR_MEMBERS, REAR_MEMBER_NAMES),
    ):
        run = next((r for r in rec.runs if r.module_id == mid), None)
        if run is None or run.status.value not in ("success", "warning"):
            out[key]["loads"] = None
            out[key]["loads_error"] = "bağlantı yükleri hesaplanamadı" + (
                f" ({run.status.value})" if run is not None else ""
            )
            continue
        o = run.outputs
        out[key]["loads"] = {
            "cases": cases,
            "members": [{"id": m, "name": n} for m, n in zip(members, names, strict=True)],
            "forces": {c: {m: o[f"{mid}.{c}_{m}"] for m in members} for c, _ in CASES},
            "provisional": sorted(run.placeholder_inputs),
        }
    if skipped:
        out["loads_note"] = "Projede değeri olmayan bekleyen değişiklikler yük önizlemesine girmedi: " + ", ".join(
            skipped
        )


def _mechanism_snapshot(s: ProjectSession, scenario: str) -> dict[str, Any]:
    """Önizleme için mekanizma görünümleri ve şablon tekerlek yolu süpürmesi (K-023)."""
    from .mbs import MechanismError
    from .mbs.views import (
        mechanism_compliance,
        mechanism_loads,
        mechanism_sweep,
        mechanism_view,
        stiffness_placeholders,
    )

    views: dict[str, Any] = {}
    sweeps: dict[str, Any] = {}
    loads: dict[str, dict[str, Any]] = {}
    compliance: dict[str, Any] = {}
    for axle in ("front", "rear"):
        try:
            v = mechanism_view(s, axle, scenario)
        except (MechanismError, ValueError):
            continue
        views[axle] = v
        if not v["errors"] and any(d["id"] == "wheel_travel" for d in v["mechanism"]["drivers"]):
            with contextlib.suppress(MechanismError, ValueError):
                sweeps[axle] = mechanism_sweep(s, axle, "wheel_travel", -0.03, 0.03, 0.0025, scenario=scenario)
            for case in ("cornering", "braking", "bump"):
                with contextlib.suppress(MechanismError, ValueError):
                    loads.setdefault(axle, {})[case] = mechanism_loads(s, axle, case, scenario=scenario)
            # esneklik: kayıtlı tanım sertlik içermiyorsa yer tutucu sertlikli taslakla (K-025)
            with contextlib.suppress(MechanismError, ValueError):
                m = v["mechanism"]
                if not any(j.get("stiffness") for j in m["joints"]):
                    m = stiffness_placeholders(s, axle, scenario)
                res = {
                    c: mechanism_compliance(s, axle, c, scenario=scenario, draft=m)
                    for c in ("cornering", "braking", "bump")
                }
                compliance[axle] = {"mechanism": m, "results": res}
    return {
        "mechanism": views,
        "mechanism_sweeps": sweeps,
        "mechanism_loads": loads,
        "mechanism_compliance": compliance,
    }
