"""Mekanizma görünümleri: tanım + serbestlik analizi + süpürme (API ve arayüz için, K-023)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ..project import ProjectSession
from .model import JOINT_EQUATIONS, JOINT_NAMES, Mechanism
from .solver import MechanismError, System, sweep
from .template import AXLE_NAME, corner_template, resolve_coords

H = 5e-4  # m; ölçüm türevleri (ör. hareket oranı) için merkezi fark adımı, rocker modülüyle aynı


def _values(s: ProjectSession, scenario: str) -> dict[str, Any]:
    return {k: (list(v.value) if isinstance(v.value, tuple) else v.value) for k, v in s.resolve(scenario).items()}


def _mid(axle: str) -> str:
    if axle not in AXLE_NAME:
        raise MechanismError(f"Bilinmeyen aks: {axle}")
    return f"{axle}_corner"


def mechanism_for(s: ProjectSession, axle: str, scenario: str = "base") -> tuple[Mechanism, bool]:
    """Kaydedilmiş mekanizma ya da (yoksa) sert noktalardan şablon; ikincisi kaydedilmiş mi."""
    stored = s.project.mechanisms.get(_mid(axle))
    if stored is not None:
        return Mechanism.model_validate(stored), True
    return corner_template(axle, _values(s, scenario)), False


def mechanism_view(
    s: ProjectSession, axle: str, scenario: str = "base", draft: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Tanım, şablon, nokta koordinatları ve kaynakları, serbestlik analizi, statik konum.

    ``draft`` verilirse (kaydedilmemiş düzenleme) o tanım değerlendirilir.
    """
    vals = _values(s, scenario)
    params = s.resolve(scenario)
    template = corner_template(axle, vals)
    if draft is not None:
        mech, stored = Mechanism.model_validate(draft), False
    else:
        mech, stored = mechanism_for(s, axle, scenario)
    out: dict[str, Any] = {
        "axle": axle,
        "mechanism": mech.model_dump(mode="json", by_alias=True),
        "stored": stored,
        "draft": draft is not None,
        "template": template.model_dump(mode="json", by_alias=True),
        "joint_types": [{"id": t, "name": JOINT_NAMES[t], "equations": n} for t, n in JOINT_EQUATIONS.items()],
        "hardpoint_params": sorted(
            pid
            for pid, d in ((d.id, d) for d in s.catalog)
            if pid.startswith("hardpoints.") and d.kind.value == "vector3"
        ),
        "errors": mech.check(),
        "analysis": None,
        "coords": {},
        "point_info": {},
        "static": None,
    }
    for p in mech.points:
        info: dict[str, Any] = {
            "source": "xyz" if p.xyz else "offset" if p.offset_from else "wheel" if p.wheel else "param"
        }
        if p.param:
            pv = params.get(p.param)
            info |= {
                "param": p.param,
                "missing": pv is None,
                "provisional": bool(pv and pv.source.value == "placeholder"),
            }
        out["point_info"][p.id] = info
    if out["errors"]:
        return out
    try:
        coords = resolve_coords(mech, vals)
        sys = System(mech, coords)
    except MechanismError as e:
        out["errors"] = [str(e)]
        return out
    out["coords"] = {k: list(v) for k, v in coords.items()}
    out["analysis"] = sys.analyse().as_dict()
    out["part_points"] = sys.part_points()
    out["static"] = sys.state()
    return out


def _reference(s: ProjectSession, axle: str, scenario: str, zs: list[float]) -> dict[str, list[float | None]] | None:
    """Yerleşik köşe çözücüsü ve rocker'dan aynı tekerlek yollarında toe, kamber, yay-damper boyu (karşılaştırma)."""
    from ..modules.kinematics import _corner, _rear_corner
    from ..modules.rocker import ROCKER_POINTS, Rocker

    vals = _values(s, scenario)
    try:
        k = _corner(vals) if axle == "front" else _rear_corner(vals)
    except (KeyError, ValueError, ZeroDivisionError):
        return None
    rk = None
    if all(f"hardpoints.{axle}_{n}" in vals for n in ROCKER_POINTS):
        try:
            rk = Rocker(k, {n: tuple(float(x) for x in vals[f"hardpoints.{axle}_{n}"]) for n in ROCKER_POINTS})  # type: ignore[misc]
        except ValueError:
            rk = None
    toe: list[float | None] = []
    cam: list[float | None] = []
    dl: list[float | None] = []
    for z in zs:
        t = k.theta_at(z)
        p = k.pose(t, 0.0) if t is not None else None
        if p is None:
            toe.append(None)
            cam.append(None)
        else:
            a, b = k.angles(p)
            toe.append(a)
            cam.append(b)
        dl.append(rk.damper_length(z) if rk is not None else None)
    return {"toe": toe, "camber": cam, "damper_length": dl}


def mechanism_sweep(
    s: ProjectSession,
    axle: str,
    driver: str,
    start: float,
    stop: float,
    step: float,
    *,
    fixed: Mapping[str, float] | None = None,
    scenario: str = "base",
    draft: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Bir sürücüyü süpürür; her konumda teker açıları, ölçümler, ölçüm oranları (−dM/ds) ve noktalar.

    Sürücü şablondaki tekerlek yoluysa ve diğer sürücüler sıfırdaysa yerleşik çözücüyle fark da verilir.
    """
    if step <= 0 or stop < start or (stop - start) / step > 400:
        raise MechanismError("Aralık geçersiz (başlangıç ≤ bitiş, adım > 0, en çok 400 adım)")
    vals = _values(s, scenario)
    mech = Mechanism.model_validate(draft) if draft is not None else mechanism_for(s, axle, scenario)[0]
    if driver not in {d.id for d in mech.drivers}:
        raise MechanismError(f"Bilinmeyen sürücü: {driver}")
    sys = System(mech, resolve_coords(mech, vals))
    n = round((stop - start) / step)
    values = [start + k * step for k in range(n + 1)]
    fixed = {k: float(v) for k, v in (fixed or {}).items() if k != driver}
    res = sweep(sys, driver, values, fixed)
    dist = [m.id for m in mech.measures if m.kind == "distance"]
    poses: list[dict[str, Any] | None] = []
    for v, st in zip(values, res, strict=True):
        if st is None:
            poses.append(None)
            continue
        rates: dict[str, float | None] = {}
        if dist:
            base = (sys.R, sys.r)  # bu konumun çözümü: ±H komşuları buradan başlar
            got = []
            for dv in (H, -H):
                sys.R, sys.r = base
                ok = sys.solve({**fixed, driver: v + dv})
                got.append(sys.state()["measures"] if ok else None)
            sys.R, sys.r = base
            for mid in dist:
                a, b = (g[mid] if g else None for g in got)
                rates[mid] = None if a is None or b is None else -(a - b) / (2 * H)
        poses.append({"value": v, **st, "rates": rates})
    out: dict[str, Any] = {"driver": driver, "values": values, "fixed": fixed, "poses": poses, "reference": None}
    drv = next(d for d in mech.drivers if d.id == driver)
    std = drv.kind == "point_coord" and drv.axis == "z" and mech.wheel is not None and drv.point == mech.wheel.center
    if std and not any(abs(x) > 0 for x in fixed.values()):
        ref = _reference(s, axle, scenario, values)
        if ref is not None:
            diffs: dict[str, float | None] = {}

            def get(p: dict[str, Any], key: str) -> float | None:
                v = p["measures"].get(key) if key == "damper_length" else p["wheel"][key]
                return None if v is None else float(v)

            for key in ("toe", "camber", "damper_length"):
                d = []
                for p, r in zip(poses, ref[key], strict=True):
                    g = get(p, key) if p is not None else None
                    if g is not None and r is not None:
                        d.append(abs(g - r))
                diffs[key] = max(d) if d else None
            out["reference"] = {**ref, "max_diff": diffs}
    return out


def mechanism_summary(st: Mapping[str, Any]) -> str:
    """Kısa metin (CLI için)."""
    w = st.get("wheel")
    if not w:
        return ""
    return f"toe {math.degrees(w['toe']):.4f}°, kamber {math.degrees(w['camber']):.4f}°"
