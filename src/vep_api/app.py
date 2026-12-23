"""İnce HTTP katmanı. Mühendislik mantığı içermez; ``vep_core``'u çağırır.

Yerel, tek kullanıcılı çalışma için tasarlandı. Projeler ``VEP_WORKSPACE`` klasörü altındaki yollarla açılır;
bu klasörün dışına çıkan yol reddedilir.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from vep_core import __version__
from vep_core.calc import AnalysisRecord
from vep_core.modules import default_engine
from vep_core.params import CATALOG, DataSource, ValidationStatus, ValueKind
from vep_core.project import ProjectError, ProjectSession, parameter_set_hash
from vep_core.requirements import REQUIREMENTS, RequirementReport, evaluate, save_report
from vep_core.units import DISPLAY_PRESETS, from_si

app = FastAPI(title="KOU Formula Vehicle Engineering Platform", version=__version__)
ENGINE = default_engine()


def workspace() -> Path:
    return Path(os.environ.get("VEP_WORKSPACE", Path.cwd())).resolve()


def _open(rel: str) -> ProjectSession:
    root = workspace()
    path = (root / rel).resolve()
    if root != path and root not in path.parents:
        raise HTTPException(400, "Proje yolu çalışma alanının dışında")
    try:
        return ProjectSession.open(path)
    except ProjectError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/modules")
def modules() -> list[dict[str, Any]]:
    return [m.spec.model_dump(mode="json") for m in ENGINE.modules.values()]


@app.get("/catalog")
def catalog() -> list[dict[str, Any]]:
    return [d.model_dump(mode="json") | {"si_unit": d.si_unit} for d in CATALOG]


@app.get("/projects/{project:path}/summary")
def summary(project: str) -> dict[str, Any]:
    s = _open(project)
    p = s.project
    return {
        "id": p.id,
        "name": p.name,
        "vehicle": p.vehicle.model_dump(by_alias=True),
        "revision": p.revision,
        "scenarios": list(p.scenarios),
        "parameters": len(p.parameters),
        "assets": list(p.assets),
    }


@app.get("/projects/{project:path}/parameters")
def parameters(project: str, scenario: str = "base", units: str = "fs_engineering") -> list[dict[str, Any]]:
    if units not in DISPLAY_PRESETS:
        raise HTTPException(400, f"Bilinmeyen birim seti: {units}")
    s = _open(project)
    try:
        resolved = s.resolve(scenario)
    except ProjectError as e:
        raise HTTPException(404, str(e)) from e
    preset = DISPLAY_PRESETS[units]
    out = []
    for pid, v in sorted(resolved.items()):
        d = CATALOG.get(pid)
        row: dict[str, Any] = {
            "id": pid,
            "name": d.name,
            "si_value": v.value,
            "si_unit": d.si_unit,
            "source": v.source,
            "validation": v.validation,
            "revision": v.revision,
            "note": v.source_note,
        }
        if d.kind in (ValueKind.SCALAR, ValueKind.VECTOR3) and not isinstance(v.value, str):
            unit = d.display_unit or preset[d.dimension]
            val = v.value if isinstance(v.value, float) else list(v.value)
            row |= {"display_value": from_si(val, unit, d.dimension), "display_unit": unit}
        out.append(row)
    return out


class ChangeIn(BaseModel):
    param_id: str
    value: float | list[float] | str
    unit: str | None = None
    source: DataSource
    validation: ValidationStatus = ValidationStatus.UNVERIFIED
    note: str = ""


class ChangeRequest(BaseModel):
    reason: str = Field(min_length=3)
    author: str
    scope: str = "base"
    changes: list[ChangeIn]


@app.post("/projects/{project:path}/changes")
def change(project: str, req: ChangeRequest) -> dict[str, Any]:
    s = _open(project)
    before = s.project.revision
    try:
        with s.change(req.reason, req.author, req.scope) as cs:
            for c in req.changes:
                cs.set(c.param_id, c.value, c.unit, source=c.source, validation=c.validation, note=c.note)
    except (ProjectError, ValueError, KeyError) as e:
        raise HTTPException(422, str(e)) from e
    if s.project.revision == before:
        return {"revision": None, "message": "Değişiklik yok"}
    return s.revisions()[-1].model_dump(mode="json")


class AnalysisRequest(BaseModel):
    scenario: str = "base"
    modules: list[str] | None = None
    save: bool = True


@app.post("/projects/{project:path}/analyses")
def analyse(project: str, req: AnalysisRequest) -> AnalysisRecord:
    s = _open(project)
    try:
        params = s.resolve(req.scenario)
        rec = ENGINE.run(
            params,
            project_id=s.project.id,
            scenario=req.scenario,
            project_revision=s.project.revision,
            parameter_set_hash=parameter_set_hash(params),
            modules=req.modules,
            asset_resolver=s.asset_path,
        )
    except (ProjectError, KeyError) as e:
        raise HTTPException(404, str(e)) from e
    if req.save:
        rec.save(s.folder)
    return rec


@app.get("/requirements")
def requirements() -> list[dict[str, Any]]:
    """Gereksinim kataloğu: kimlik, gate, dayanak, kullanılan büyüklükler, sınırlar."""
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
            "references": list(r.references),
        }
        for r in REQUIREMENTS
    ]


class CheckRequest(BaseModel):
    scenario: str = "base"
    units: str = "fs_engineering"
    save: bool = True


@app.post("/projects/{project:path}/requirements")
def check(project: str, req: CheckRequest) -> RequirementReport:
    """Bütün modülleri çalıştırır ve gereksinimleri değerlendirir."""
    if req.units not in DISPLAY_PRESETS:
        raise HTTPException(400, f"Bilinmeyen birim seti: {req.units}")
    s = _open(project)
    try:
        params = s.resolve(req.scenario)
    except (ProjectError, KeyError) as e:
        raise HTTPException(404, str(e)) from e
    rec = ENGINE.run(
        params,
        project_id=s.project.id,
        scenario=req.scenario,
        project_revision=s.project.revision,
        parameter_set_hash=parameter_set_hash(params),
        asset_resolver=s.asset_path,
    )
    rep = evaluate(rec, params, units=req.units)
    if req.save:
        rec.save(s.folder)
        save_report(rep, s.folder)
    return rep
