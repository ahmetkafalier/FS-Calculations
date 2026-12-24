"""İnce HTTP katmanı. Mühendislik mantığı içermez; ``vep_core``'u çağırır.

Yerel, tek kullanıcılı çalışma için tasarlandı. Projeler ``VEP_WORKSPACE`` klasörü altındaki yollarla açılır;
bu klasörün dışına çıkan yol reddedilir.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import anyio
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from vep_api import auth, filelock
from vep_core import __version__, gateflow, views
from vep_core.calc import AnalysisRecord
from vep_core.modules import default_engine
from vep_core.params import CATALOG, DataSource, ValidationStatus, ValueKind
from vep_core.project import LockedGateError, ProjectError, ProjectSession, manage, parameter_set_hash
from vep_core.project.model import VehicleInfo
from vep_core.requirements import RequirementReport, evaluate, save_report
from vep_core.units import DISPLAY_PRESETS, from_si

app = FastAPI(title="KOU Formula Vehicle Engineering Platform", version=__version__)
ENGINE = default_engine()


# ---------------------------------------------------------------------------- erişim ve eşzamanlılık (K-018)
@app.middleware("http")
async def guard(request: Request, call_next: Any) -> Response:
    """Takım şifresi (tanımlıysa) ve yazmaların sıralanması.

    Yazan istekler (GET dışı) çalışma alanındaki bir dosya kilidiyle sıraya girer: aynı anda iki kişi kaydederse
    biri diğerini bekler; süreç sayısından bağımsızdır (Passenger birden çok süreç açabilir).
    """
    if auth.is_protected_path(request.url.path) and not auth.valid(request.cookies.get(auth.COOKIE)):
        return JSONResponse({"detail": "Giriş gerekli"}, status_code=401)
    if request.method == "GET" or not auth.is_data_path(request.url.path):
        resp: Response = await call_next(request)
        return resp
    fd = await anyio.to_thread.run_sync(_acquire_write_lock)
    try:
        resp = await call_next(request)
        return resp
    finally:
        _release_write_lock(fd)


def _acquire_write_lock() -> int:
    return filelock.acquire(workspace() / ".vep-write.lock")


def _release_write_lock(fd: int) -> None:
    filelock.release(fd)


class LoginIn(BaseModel):
    password: str = Field(max_length=200)


@app.get("/auth/status")
def auth_status(request: Request) -> dict[str, bool]:
    return {"enabled": auth.enabled(), "authenticated": auth.valid(request.cookies.get(auth.COOKIE))}


@app.post("/auth/login")
def auth_login(req: LoginIn, request: Request, response: Response) -> dict[str, bool]:
    if not auth.enabled():
        return {"enabled": False, "authenticated": True}
    if auth.rate_limited(request):
        raise HTTPException(429, "Çok fazla hatalı deneme; 15 dakika sonra tekrar dene.")
    if not auth.check_password(req.password):
        auth.record_failure(request)
        raise HTTPException(401, "Şifre yanlış")
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        auth.COOKIE, auth.issue(), max_age=auth.SESSION_S, httponly=True, samesite="lax", secure=https, path="/"
    )
    return {"enabled": True, "authenticated": True}


@app.post("/auth/logout")
def auth_logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(auth.COOKIE, path="/")
    return {"enabled": auth.enabled(), "authenticated": False}


def _stale(s: ProjectSession, base_revision: int | None) -> None:
    """İstemcinin gördüğü revizyon eskiyse başkası araya girmiştir: üzerine yazma, yenilemesini iste."""
    if base_revision is not None and base_revision != s.project.revision:
        raise HTTPException(
            409,
            {
                "message": f"Proje sen açtıktan sonra değişti (revizyon {base_revision} → {s.project.revision}). "
                "Sayfayı yenile; bekleyen değişikliklerin kaybolmaz.",
                "stale": True,
                "revision": s.project.revision,
            },
        )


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
    value: float | list[float] | str | None = None
    remove: bool = False  # senaryoda farkı kaldır (temel değere dön) ya da temelden sil
    unit: str | None = None
    source: DataSource
    validation: ValidationStatus = ValidationStatus.UNVERIFIED
    note: str = ""


class ChangeRequest(BaseModel):
    reason: str = Field(min_length=3)
    author: str
    scope: str = "base"
    changes: list[ChangeIn]
    unlock: bool = Field(
        default=False, description="Kilitli gate'in parametresi değişiyorsa kilidi (ve bağlılarını) aç"
    )
    base_revision: int | None = Field(default=None, description="İstemcinin gördüğü proje revizyonu (eşzamanlılık)")


@app.post("/projects/{project:path}/changes")
def change(project: str, req: ChangeRequest) -> dict[str, Any]:
    s = _open(project)
    _stale(s, req.base_revision)
    before = s.project.revision
    try:
        with s.change(req.reason, req.author, req.scope, unlock=req.unlock) as cs:
            for c in req.changes:
                if c.remove:
                    cs.remove(c.param_id)
                elif c.value is None:
                    raise ValueError(f"{c.param_id}: değer yok")
                else:
                    cs.set(c.param_id, c.value, c.unit, source=c.source, validation=c.validation, note=c.note)
    except LockedGateError as e:
        raise _locked(e) from e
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
    return views.requirement_catalog()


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


# ---------------------------------------------------------------------------------------------------- arayüz uçları
# Proje yolu sorgu parametresidir: ``/projects/{project:path}/…`` biçimi alt yolları yuttuğu için burada kullanılmaz.
def _units(units: str) -> str:
    if units not in DISPLAY_PRESETS:
        raise HTTPException(400, f"Bilinmeyen birim seti: {units}")
    return units


@app.get("/projects")
def projects() -> list[dict[str, Any]]:
    """Çalışma alanındaki projeler (bir alt klasör derinliğe kadar)."""
    root, out = workspace(), []
    for f in sorted([*root.glob("*/project.json"), *root.glob("*/*/project.json")]):
        try:
            s = ProjectSession.open(f.parent)
        except ProjectError:
            continue
        p = s.project
        out.append(
            {
                "path": str(f.parent.relative_to(root)),
                "name": p.name,
                "revision": p.revision,
                "vehicle": p.vehicle.model_dump(by_alias=True),
                "parameters": len(p.parameters),
                "catalog": len(CATALOG),
                "placeholders": sum(v.source == DataSource.PLACEHOLDER for v in p.parameters.values()),
                "scenarios": len(p.scenarios),
                "tires": [a.id for a in p.assets.values() if a.kind == "tir"],
                "updated_at": p.updated_at.isoformat(),
            }
        )
    return out


def _locked(e: LockedGateError) -> HTTPException:
    """409: kilitli gate. Arayüz onay isteyip ``unlock: true`` ile yeniden gönderir."""
    return HTTPException(409, {"message": str(e), "gates": e.gates, "cascade": e.cascade})


# ---------------------------------------------------------------------------- mekanizma (K-023)
@app.get("/view/xref")
def view_xref() -> dict[str, Any]:
    """Bknz dizini: parametre, modül, çıktı, gereksinim, gate ve mekanizma arası ilişkiler (K-026)."""
    from vep_core.xref import xref_index

    return xref_index(ENGINE)


@app.get("/view/mechanism")
def view_mechanism(project: str, axle: str = "front", scenario: str = "base") -> dict[str, Any]:
    """Köşe mekanizması (kaydedilmiş ya da şablon), serbestlik analizi ve statik konum."""
    from vep_core.mbs import MechanismError
    from vep_core.mbs.views import mechanism_view

    s = _open(project)
    try:
        return mechanism_view(s, axle, scenario)
    except MechanismError as e:
        raise HTTPException(422, str(e)) from e


class MechanismDraftIn(BaseModel):
    project: str
    axle: str = "front"
    scenario: str = "base"
    mechanism: dict[str, Any]


@app.post("/view/mechanism/check")
def view_mechanism_check(req: MechanismDraftIn) -> dict[str, Any]:
    """Kaydedilmemiş bir tanımı değerlendirir (hata, serbestlik, statik konum); hiçbir şey kaydetmez."""
    from pydantic import ValidationError

    from vep_core.mbs import MechanismError
    from vep_core.mbs.views import mechanism_view

    s = _open(req.project)
    try:
        return mechanism_view(s, req.axle, req.scenario, draft=req.mechanism)
    except (MechanismError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e


class MechanismSweepIn(BaseModel):
    project: str
    axle: str = "front"
    scenario: str = "base"
    mechanism: dict[str, Any] | None = Field(None, description="Kaydedilmemiş tanım; yoksa kaydedilmiş ya da şablon")
    driver: str
    start: float
    stop: float
    step: float = Field(gt=0)
    fixed: dict[str, float] = Field(default_factory=dict)


@app.post("/view/mechanism/sweep")
def view_mechanism_sweep(req: MechanismSweepIn) -> dict[str, Any]:
    """Bir sürücüyü süpürür (SI); her konumda teker açıları, ölçümler, oranlar ve yerleşik çözücüyle fark."""
    from pydantic import ValidationError

    from vep_core.mbs import MechanismError
    from vep_core.mbs.views import mechanism_sweep

    s = _open(req.project)
    try:
        return mechanism_sweep(
            s,
            req.axle,
            req.driver,
            req.start,
            req.stop,
            req.step,
            fixed=req.fixed,
            scenario=req.scenario,
            draft=req.mechanism,
        )
    except (MechanismError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e


class MechanismLoadsIn(BaseModel):
    project: str
    axle: str = "front"
    scenario: str = "base"
    mechanism: dict[str, Any] | None = None
    case: str = Field("bump", description="cornering, braking, bump ya da custom")
    force: list[float] | None = Field(None, description="custom için temas kuvveti (N), taşıt ekseninde")
    wheel_travel: float = 0.0


@app.post("/view/mechanism/loads")
def view_mechanism_loads(req: MechanismLoadsIn) -> dict[str, Any]:
    """Temas noktasına kuvvet uygulayıp joint, bağlantı çubuğu ve yay kuvvetlerini çözer (K-024)."""
    from pydantic import ValidationError

    from vep_core.mbs import MechanismError
    from vep_core.mbs.views import mechanism_loads

    s = _open(req.project)
    if req.force is not None and len(req.force) != 3:
        raise HTTPException(422, "Kuvvet üç bileşenli olmalı")
    try:
        return mechanism_loads(
            s,
            req.axle,
            req.case,
            force=(req.force[0], req.force[1], req.force[2]) if req.force else None,
            wheel_travel=req.wheel_travel,
            scenario=req.scenario,
            draft=req.mechanism,
        )
    except (MechanismError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e


class MechanismComplianceIn(BaseModel):
    project: str
    axle: str = "front"
    scenario: str = "base"
    mechanism: dict[str, Any] | None = None
    case: str = Field("cornering", description="cornering, braking, bump ya da custom")
    force: list[float] | None = None


@app.post("/view/mechanism/compliance")
def view_mechanism_compliance(req: MechanismComplianceIn) -> dict[str, Any]:
    """Esneklik analizi: kriko ile tutulan tekerde yük altında toe, kamber, eleman esnemeleri (K-025)."""
    from pydantic import ValidationError

    from vep_core.mbs import MechanismError
    from vep_core.mbs.views import mechanism_compliance

    s = _open(req.project)
    if req.force is not None and len(req.force) != 3:
        raise HTTPException(422, "Kuvvet üç bileşenli olmalı")
    try:
        return mechanism_compliance(
            s,
            req.axle,
            req.case,
            force=(req.force[0], req.force[1], req.force[2]) if req.force else None,
            scenario=req.scenario,
            draft=req.mechanism,
        )
    except (MechanismError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e


class MechanismDraftOptIn(BaseModel):
    project: str
    axle: str = "front"
    scenario: str = "base"
    mechanism: dict[str, Any] | None = None


@app.post("/view/mechanism/stiffness-placeholders")
def view_mechanism_stiffness_placeholders(req: MechanismDraftOptIn) -> dict[str, Any]:
    """Tanıma yer tutucu sertlikler eklenmiş hali (kaydetmez; arayüz taslak olarak alır)."""
    from pydantic import ValidationError

    from vep_core.mbs import MechanismError
    from vep_core.mbs.views import stiffness_placeholders

    s = _open(req.project)
    try:
        return stiffness_placeholders(s, req.axle, req.scenario, draft=req.mechanism)
    except (MechanismError, ValidationError) as e:
        raise HTTPException(422, str(e)) from e


class MechanismSaveIn(BaseModel):
    project: str
    axle: str = "front"
    mechanism: dict[str, Any] | None = Field(None, description="None: kaydı sil, sert nokta şablonuna dön")
    reason: str = Field(min_length=3)
    author: str = Field(min_length=1)
    base_revision: int | None = None


@app.post("/view/mechanism/save")
def view_mechanism_save(req: MechanismSaveIn) -> dict[str, Any]:
    """Mekanizma tanımını kaydeder ya da şablona döner; yeni revizyon (sebep zorunlu)."""
    from pydantic import ValidationError

    from vep_core.mbs.views import mechanism_view

    s = _open(req.project)
    _stale(s, req.base_revision)
    if req.axle not in ("front", "rear"):
        raise HTTPException(422, f"Bilinmeyen aks: {req.axle}")
    try:
        changed = s.set_mechanism(f"{req.axle}_corner", req.mechanism, req.reason, req.author)
    except (ProjectError, ValidationError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    return {"changed": changed, "revision": s.project.revision, "view": mechanism_view(s, req.axle)}


# ---------------------------------------------------------------------------- gate akışı (K-017)
@app.get("/view/gates")
def view_gates(project: str, scenario: str = "base") -> dict[str, Any]:
    s = _open(project)
    try:
        return gateflow.gate_rows(s, ENGINE, scenario)
    except (ProjectError, KeyError) as e:
        raise HTTPException(404, str(e)) from e


class GateIn(BaseModel):
    project: str
    gate: str
    author: str = Field(min_length=1)
    scenario: str = "base"
    note: str = ""
    reason: str = ""
    base_revision: int | None = None


@app.post("/view/gates/lock")
def view_lock(req: GateIn) -> dict[str, Any]:
    s = _open(req.project)
    _stale(s, req.base_revision)
    try:
        return gateflow.lock_gate(s, ENGINE, req.gate, req.author, req.scenario, req.note)
    except ProjectError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/view/gates/unlock")
def view_unlock(req: GateIn) -> dict[str, Any]:
    s = _open(req.project)
    _stale(s, req.base_revision)
    try:
        return gateflow.unlock_gate(s, req.gate, req.author, req.reason, req.scenario)
    except ProjectError as e:
        raise HTTPException(422, str(e)) from e


# ---------------------------------------------------------------------------- proje yönetimi (arayüz)
class VehicleIn(BaseModel):
    name: str = ""
    team: str = ""
    season: str = ""
    class_: str = Field(default="", alias="class")


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    folder: str | None = None
    vehicle: VehicleIn = VehicleIn()


@app.post("/projects")
def create_project(req: ProjectIn) -> dict[str, Any]:
    """Boş proje. Klasör adı proje adından üretilir; çakışırsa sonuna sayı eklenir."""
    v = req.vehicle
    try:
        s = manage.create_project(
            workspace(),
            req.name,
            VehicleInfo(name=v.name or req.name, team=v.team, season=v.season, **{"class": v.class_}),
            req.folder,
        )
    except ProjectError as e:
        raise HTTPException(422, str(e)) from e
    return {"path": str(s.folder.relative_to(workspace())), "name": s.project.name, "revision": s.project.revision}


class TireIn(BaseModel):
    """Lastik dosyası: paketteki bir dosyanın adı ya da yüklenen dosyanın adı ve metni."""

    builtin: str | None = None
    name: str | None = None
    text: str | None = Field(default=None, max_length=2_000_000)


class ImportIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    author: str = Field(min_length=1)
    folder: str | None = None
    gatevd: dict[str, Any]
    tire: TireIn | None = None


@app.post("/projects/import-gatevd")
def import_project(req: ImportIn) -> dict[str, Any]:
    """Gate VD proje JSON'undan yeni proje (``vep import-gatevd``)."""
    t = req.tire or TireIn()
    try:
        s, rep = manage.import_gatevd_into(
            workspace(),
            req.gatevd,
            req.name,
            req.author,
            folder=req.folder,
            tire_name=t.name,
            tire_text=t.text,
            tire_builtin=t.builtin,
        )
    except ProjectError as e:
        raise HTTPException(422, str(e)) from e
    return {
        "path": str(s.folder.relative_to(workspace())),
        "name": s.project.name,
        "revision": s.project.revision,
        "report": rep,
    }


@app.get("/tires")
def tires() -> list[dict[str, str]]:
    """Paketle gelen MF 6.1 .tir dosyaları."""
    return manage.builtin_tires()


@app.get("/placeholder-sets")
def placeholder_sets() -> list[dict[str, Any]]:
    return manage.placeholder_sets()


class ProjectTireIn(TireIn):
    project: str
    author: str = Field(min_length=1)
    assign: bool = True
    unlock: bool = False


@app.post("/view/tire")
def view_tire(req: ProjectTireIn) -> dict[str, Any]:
    """Projeye .tir ekler ve (``assign``) ``tire.model_file``'ı ona bağlar; yeni revizyon."""
    s = _open(req.project)
    try:
        return manage.add_tire(
            s, req.author, name=req.name, text=req.text, builtin=req.builtin, assign=req.assign, unlock=req.unlock
        )
    except LockedGateError as e:
        raise _locked(e) from e
    except ProjectError as e:
        raise HTTPException(422, str(e)) from e


class PlaceholderIn(BaseModel):
    project: str
    set: str = Field(min_length=1)
    author: str = Field(min_length=1)
    unlock: bool = False


@app.post("/view/placeholders")
def view_placeholders(req: PlaceholderIn) -> dict[str, Any]:
    """Eksik parametreleri yer tutucuyla doldurur; var olana dokunmaz (K-016)."""
    from vep_core.project.placeholders import fill_placeholders

    if req.set not in {x["id"] for x in manage.placeholder_sets()}:
        raise HTTPException(422, f"Yer tutucu seti yok: {req.set}")
    s = _open(req.project)
    try:
        added, kept = fill_placeholders(s, req.set, req.author, unlock=req.unlock)
    except LockedGateError as e:
        raise _locked(e) from e
    return {"added": added, "kept": kept, "revision": s.project.revision}


@app.get("/view/parameters")
def view_parameters(project: str, scenario: str = "base", units: str = "fs_engineering") -> list[dict[str, Any]]:
    s = _open(project)
    try:
        return views.parameter_rows(s, scenario, _units(units), include_missing=True, engine=ENGINE)
    except ProjectError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/view/revisions")
def view_revisions(project: str, units: str = "fs_engineering") -> list[dict[str, Any]]:
    return views.revision_rows(_open(project), _units(units))


@app.get("/view/summary")
def view_summary(project: str) -> dict[str, Any]:
    return views.project_summary(_open(project))


class EvaluateRequest(BaseModel):
    project: str
    scenario: str = "base"
    units: str = "fs_engineering"
    save: bool = True


@app.post("/view/evaluate")
def view_evaluate(req: EvaluateRequest) -> dict[str, Any]:
    """Analiz + gereksinimler, arayüz için gösterim biriminde."""
    s = _open(req.project)
    try:
        rec, rep = views.evaluate_project(s, ENGINE, req.scenario, _units(req.units), save=req.save)
    except (ProjectError, KeyError) as e:
        raise HTTPException(404, str(e)) from e
    return {
        "analysis": {
            "analysis_id": rec.analysis_id,
            "status": rec.status.value,
            "created_at": rec.created_at.isoformat(),
            "parameter_set_hash": rec.parameter_set_hash,
            "modules": views.display_outputs(rec, ENGINE, req.units),
        },
        "requirements": rep.model_dump(mode="json", by_alias=True),
    }


def mount_ui(ui_dir: Path) -> None:
    """Derlenmiş arayüzü köke bağlar (``vep serve``). API yolları önceliklidir."""
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")


@app.get("/view/scenarios")
def view_scenarios(project: str) -> list[dict[str, Any]]:
    return views.scenario_rows(_open(project))


_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def _slug(name: str) -> str:
    out = "".join(ch if ch.isalnum() else "_" for ch in name.translate(_TR).lower())
    return "_".join(p for p in out.split("_") if p)[:40] or "senaryo"


class ScenarioIn(BaseModel):
    project: str
    name: str = Field(min_length=1)
    description: str = ""
    author: str = Field(min_length=1)
    copy_from: str | None = None
    id: str | None = None


@app.post("/view/scenarios")
def view_create_scenario(req: ScenarioIn) -> dict[str, Any]:
    s = _open(req.project)
    sid = req.id or _slug(req.name)
    n, base = 2, sid
    while sid in s.project.scenarios or sid == "base":
        sid, n = f"{base}_{n}", n + 1
    try:
        return views.create_scenario(s, sid, req.name, req.description, req.author, req.copy_from)
    except (ProjectError, KeyError) as e:
        raise HTTPException(422, str(e)) from e


class CompareIn(BaseModel):
    project: str
    scenarios: list[str] = Field(min_length=1, max_length=6)
    units: str = "fs_engineering"


@app.post("/view/compare")
def view_compare(req: CompareIn) -> dict[str, Any]:
    s = _open(req.project)
    try:
        return views.compare(s, ENGINE, req.scenarios, _units(req.units))
    except (ProjectError, ValueError, KeyError) as e:
        raise HTTPException(422, str(e)) from e


class SuggestIn(BaseModel):
    project: str
    requirement: str
    scenario: str = "base"
    units: str = "fs_engineering"


@app.post("/view/suggest")
def view_suggest(req: SuggestIn) -> dict[str, Any]:
    """Gereksinimi geçirecek tek parametre değişiklikleri ve yan etkileri. Hiçbir şey kaydedilmez."""
    from vep_core.advisor import AdvisorError, suggest

    s = _open(req.project)
    try:
        return suggest(s, ENGINE, req.requirement, req.scenario, _units(req.units))
    except (AdvisorError, ProjectError) as e:
        raise HTTPException(422, str(e)) from e


class SweepIn(BaseModel):
    project: str
    param: str
    scenario: str = "base"
    units: str = "fs_engineering"
    lo: float | None = None
    hi: float | None = None
    points: int = 21


@app.post("/view/sweep")
def view_sweep(req: SweepIn) -> dict[str, Any]:
    """Bir parametrenin taranması: gereksinim durumları ve uygun aralıklar. Hiçbir şey kaydedilmez."""
    from vep_core.advisor import AdvisorError, sweep

    s = _open(req.project)
    try:
        return sweep(s, ENGINE, req.param, req.scenario, _units(req.units), req.lo, req.hi, req.points)
    except (AdvisorError, ProjectError, KeyError) as e:
        raise HTTPException(422, str(e)) from e


@app.get("/view/report", response_class=HTMLResponse)
def view_report(
    project: str,
    scenario: str = "base",
    units: str = "fs_engineering",
    compare: str = "",
    sweeps: str | None = None,
    author: str = "",
) -> HTMLResponse:
    """Yazdırılabilir mühendislik raporu (tarayıcıdan PDF). ``compare``/``sweeps``: virgülle ayrılmış kimlikler."""
    from vep_core.report import DEFAULT_SWEEPS, build_report

    s = _open(project)
    comp = [x for x in compare.split(",") if x]
    sw = DEFAULT_SWEEPS if sweeps is None else tuple(x for x in sweeps.split(",") if x)
    try:
        html = build_report(s, ENGINE, scenario, _units(units), comp or None, sw, author)
    except (ProjectError, KeyError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    return HTMLResponse(html)


@app.get("/view/derived")
def view_derived(project: str, scenario: str = "base", units: str = "fs_engineering") -> dict[str, Any]:
    """Sert noktalardan hesaplanan değerler ↔ girilen tasarım değerleri."""
    s = _open(project)
    try:
        return views.derived_updates(s, ENGINE, scenario, _units(units))
    except (ProjectError, KeyError) as e:
        raise HTTPException(404, str(e)) from e


class PosesIn(BaseModel):
    project: str
    scenario: str = "base"
    overrides: dict[str, float | list[float] | str] = Field(
        default_factory=dict, description="SI (seçenekli parametrede seçenek adı); kaydedilmez, önizleme"
    )


@app.post("/view/poses")
def view_poses(req: PosesIn) -> dict[str, Any]:
    """3B görünüm: sert noktalar ve tekerlek yolunda mekanizma (bekleyen değişikliklerle önizleme)."""
    s = _open(req.project)
    try:
        return views.kinematic_poses(s, req.scenario, req.overrides, ENGINE)
    except (ProjectError, KeyError) as e:
        raise HTTPException(422, str(e)) from e


@app.get("/projects/{project:path}/export")
def export_project(project: str) -> Response:
    """Proje klasörünün tamamı (parametreler, revizyonlar, analizler, lastik dosyaları) tek zip olarak (yedek)."""
    import io
    import zipfile
    from datetime import UTC, datetime

    s = _open(project)
    root = s.folder
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob("*")):
            if f.is_file() and not f.is_symlink() and not f.name.startswith("."):
                z.write(f, Path(root.name) / f.relative_to(root))
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    name = f"{root.name}_r{s.project.revision}_{stamp}.zip"
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@app.get("/view/curves")
def view_curves(project: str, scenario: str = "base") -> dict[str, Any]:
    """Ön ve arka köşe kinematik eğrileri: tekerlek yolu (toe, kamber) ve gövde yalpası (yere göre kamber)."""
    s = _open(project)
    try:
        return views.kinematic_curves(s, scenario)
    except (ProjectError, KeyError) as e:
        raise HTTPException(404, str(e)) from e
