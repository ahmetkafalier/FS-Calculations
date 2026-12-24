"""Mekanizma görünümleri: tanım + serbestlik analizi + süpürme (API ve arayüz için, K-023)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ..project import ProjectSession
from .model import JOINT_EQUATIONS, JOINT_NAMES, Mechanism, Stiffness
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
        "drift": template_drift(mech, template) if stored else [],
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


CASE_NAMES = {"cornering": "Viraj (dış teker)", "braking": "Azami fren", "bump": "Tümsek (3 × statik)"}


def mechanism_loads(
    s: ProjectSession,
    axle: str,
    case: str,
    *,
    force: tuple[float, float, float] | None = None,
    wheel_travel: float = 0.0,
    scenario: str = "base",
    draft: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Temas noktasına kuvvet uygulayıp joint reaksiyonlarını çözer (K-024).

    ``case`` yerleşik yük durumlarından biri (temas kuvveti ``link_loads`` / ``rear_link_loads`` modülünden) ya da
    ``custom`` (``force`` verilir). Kremayer (varsa) yerinde tutulur; tekerlek yolu yay elemanlarına devredilir.
    Mekanizma şablonsa ve konum statikse yerleşik bağlantı yükleriyle karşılaştırma verilir.
    """
    from ..modules import default_engine
    from .solver import static_loads

    mid = "link_loads" if axle == "front" else "rear_link_loads"
    ref: dict[str, float] | None = None
    if case == "custom":
        if force is None:
            raise MechanismError("Özel yük durumu için kuvvet gerekli")
        F = (float(force[0]), float(force[1]), float(force[2]))
    elif case in CASE_NAMES:
        rec = default_engine().run(s.resolve(scenario), modules=[mid], asset_resolver=s.asset_path)
        run = next((r for r in rec.runs if r.module_id == mid), None)
        if run is None or run.status.value not in ("success", "warning"):
            why = "; ".join(d.message for d in run.diagnostics) if run else ""
            raise MechanismError(f"Yerleşik yük durumu hesaplanamadı ({mid}){': ' + why if why else ''}")
        o = run.outputs
        F = (o[f"{mid}.{case}_contact_fx"], o[f"{mid}.{case}_contact_fy"], o[f"{mid}.{case}_contact_fz"])
        ref = {k.split(".", 1)[1].removeprefix(f"{case}_"): v for k, v in o.items() if k.startswith(f"{mid}.{case}_")}
    else:
        raise MechanismError(f"Bilinmeyen yük durumu: {case}")
    vals = _values(s, scenario)
    mech = Mechanism.model_validate(draft) if draft is not None else mechanism_for(s, axle, scenario)[0]
    if mech.wheel is None:
        raise MechanismError("Mekanizmada teker tanımlı değil")
    if "contact_patch" not in {p.id for p in mech.points}:
        raise MechanismError("Temas noktası (contact_patch) yok: yük teker temas noktasına uygulanır")
    sys = System(mech, resolve_coords(mech, vals))
    pos: dict[str, float] = {}
    held: list[str] = []
    for d in mech.drivers:
        if d.kind == "point_coord" and d.point == mech.wheel.center and d.axis == "z":
            pos[d.id] = wheel_travel
        else:
            pos[d.id] = 0.0
            held.append(d.id)
    r = static_loads(sys, pos, [(mech.wheel.part, "contact_patch", F)], held)
    out: dict[str, Any] = {
        "case": case,
        "case_name": CASE_NAMES.get(case, "Özel"),
        "contact_force": list(F),
        "wheel_travel": wheel_travel,
        **r.as_dict(),
        "reference": None,
    }
    if ref is not None and abs(wheel_travel) < 1e-12:
        J = {j["id"]: j for j in r.joints}
        S = {x["id"]: x for x in r.springs}
        pairs: list[tuple[str, float | None, float | None]] = [
            (
                "Rot / toe link",
                J["tie_rod"].get("axial") if "tie_rod" in J else None,
                ref.get("tie_rod", ref.get("toe_link")),
            ),
            ("Pushrod", (J.get("pushrod") or S.get("pushrod") or {}).get("axial"), ref.get("pushrod")),
            (
                "Alt rotil (bileşke)",
                J["lower_ball_joint"]["force_magnitude"] if "lower_ball_joint" in J else None,
                ref.get("lower_ball_joint"),
            ),
            (
                "Üst rotil (bileşke)",
                J["upper_ball_joint"]["force_magnitude"] if "upper_ball_joint" in J else None,
                ref.get("upper_ball_joint"),
            ),
        ]
        out["reference"] = [
            {"name": n, "mechanism": a, "builtin": b, "diff": None if a is None or b is None else a - b}
            for n, a, b in pairs
        ]
    return out


def _case_force(s: ProjectSession, axle: str, case: str, force: Any, scenario: str) -> tuple[float, float, float]:
    """Yerleşik yük durumunun temas kuvveti ya da özel kuvvet."""
    from ..modules import default_engine

    if case == "custom":
        if force is None:
            raise MechanismError("Özel yük durumu için kuvvet gerekli")
        return (float(force[0]), float(force[1]), float(force[2]))
    if case not in CASE_NAMES:
        raise MechanismError(f"Bilinmeyen yük durumu: {case}")
    mid = "link_loads" if axle == "front" else "rear_link_loads"
    rec = default_engine().run(s.resolve(scenario), modules=[mid], asset_resolver=s.asset_path)
    run = next((r for r in rec.runs if r.module_id == mid), None)
    if run is None or run.status.value not in ("success", "warning"):
        why = "; ".join(d.message for d in run.diagnostics) if run else ""
        raise MechanismError(f"Yerleşik yük durumu hesaplanamadı ({mid}){': ' + why if why else ''}")
    o = run.outputs
    return (o[f"{mid}.{case}_contact_fx"], o[f"{mid}.{case}_contact_fy"], o[f"{mid}.{case}_contact_fz"])


def stiffness_placeholders(
    s: ProjectSession, axle: str, scenario: str = "base", draft: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Mekanizmaya (taslak, kaydedilmez) yer tutucu sertlikleri ekler; yay sertliği VEP'in hesapladığı değer (K-025)."""
    from ..modules import default_engine
    from .template import with_placeholder_stiffness

    vals = _values(s, scenario)
    mech = Mechanism.model_validate(draft) if draft is not None else mechanism_for(s, axle, scenario)[0]
    coords = resolve_coords(mech, vals)
    rate = None
    rec = default_engine().run(s.resolve(scenario), modules=["roll_stiffness"], asset_resolver=s.asset_path)
    run = next((r for r in rec.runs if r.module_id == "roll_stiffness"), None)
    if run is not None and run.status.value in ("success", "warning"):
        rate = run.outputs.get(f"roll_stiffness.spring_rate_{axle}")
    out = with_placeholder_stiffness(mech, coords, rate, f"roll_stiffness.spring_rate_{axle}")
    return out.model_dump(mode="json", by_alias=True)


def refresh_stiffness_refs(s: ProjectSession, mech: Mechanism, scenario: str = "base") -> tuple[Mechanism, list[str]]:
    """``axial_ref`` taşıyan sertlikleri güncel VEP çıktısından yeniler (kayıtlı sayı eskimesin).

    Çıktı hesaplanamazsa kayıtlı değer kullanılır ve bu açıkça yazılır.
    """
    from ..modules import default_engine

    refs = {
        st.axial_ref
        for st in [j.stiffness for j in mech.joints] + [x.stiffness for x in mech.springs]
        if st is not None and st.axial_ref
    }
    if not refs:
        return mech, []
    eng = default_engine()
    mods = sorted({eng.producer[r] for r in refs if r in eng.producer})
    rec = eng.run(s.resolve(scenario), modules=mods, asset_resolver=s.asset_path) if mods else None
    current: dict[str, float] = {}
    for run in rec.runs if rec else []:
        if run.status.value in ("success", "warning"):
            current |= {k: v for k, v in run.outputs.items() if k in refs and isinstance(v, (int, float))}
    msgs: list[str] = []

    def fresh(st: Stiffness | None, name: str) -> Stiffness | None:
        if st is None or not st.axial_ref:
            return st
        v = current.get(st.axial_ref)
        if v is None or v <= 0:
            msgs.append(f"{name}: {st.axial_ref} hesaplanamadı, kayıtlı sertlik kullanıldı")
            return st
        if st.axial is None or abs(v - st.axial) > 1e-3 * abs(v):
            old = f"{st.axial / 1000:.1f}" if st.axial else "—"
            msgs.append(f"{name}: sertlik güncel {st.axial_ref} değerinden alındı ({v / 1000:.1f} N/mm, kayıtlı {old})")
        return st.model_copy(update={"axial": float(v)})

    joints = [j.model_copy(update={"stiffness": fresh(j.stiffness, j.name)}) for j in mech.joints]
    springs = [x.model_copy(update={"stiffness": fresh(x.stiffness, x.name)}) for x in mech.springs]
    return mech.model_copy(update={"joints": joints, "springs": springs}), msgs


def template_drift(stored: Mechanism, template: Mechanism) -> list[str]:
    """Kaydedilmiş tanımın güncel şablondan (sert noktalar ve seçimlerden) farkları.

    Bilinçli düzenleme olabilir; ama ör. pushrod bağlantısı değiştiyse kayıtlı tanım yerleşik hesaplarla çelişir.
    Sertlikler ve adlar karşılaştırılmaz (şablonda yoklar ya da kullanıcıya aittirler).
    """
    groups: list[tuple[str, Any, Any, tuple[str, ...]]] = [
        ("Parça", stored.parts, template.parts, ("ground",)),
        ("Nokta", stored.points, template.points, ("param", "wheel", "offset_from", "offset", "xyz")),
        ("Joint", stored.joints, template.joints, ("type", "part_i", "part_j", "point", "point_j", "axis", "axis_j")),
        ("Yay", stored.springs, template.springs, ("part_i", "point_i", "part_j", "point_j")),
        ("Sürücü", stored.drivers, template.drivers, ("kind", "part", "point", "joint", "axis")),
    ]
    out: list[str] = []
    for label, a_items, b_items, fields in groups:
        a = {x.id: x for x in a_items}
        b = {x.id: x for x in b_items}
        out += [f"{label} '{k}' şablonda var, kayıtlı tanımda yok" for k in sorted(b.keys() - a.keys())]
        out += [f"{label} '{k}' kayıtlı tanımda var, şablonda yok" for k in sorted(a.keys() - b.keys())]
        for k in sorted(a.keys() & b.keys()):
            diff = [
                f"{f}: {getattr(a[k], f)} → {getattr(b[k], f)}" for f in fields if getattr(a[k], f) != getattr(b[k], f)
            ]
            if diff:
                out.append(f"{label} '{k}' şablondan farklı ({'; '.join(diff)})")
    return out


def mechanism_compliance(
    s: ProjectSession,
    axle: str,
    case: str,
    *,
    force: tuple[float, float, float] | None = None,
    scenario: str = "base",
    draft: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Esneklik analizi (K-025): teker merkezi yüksekliği ve kremayer tutulur (kriko), temas noktasına kuvvet;
    burç, çubuk ve yay esnemesiyle toe, kamber ve teker merkezi değişimi, eleman sehim ve kuvvetleri."""
    from .compliance import compliance

    F = _case_force(s, axle, case, force, scenario)
    vals = _values(s, scenario)
    mech = Mechanism.model_validate(draft) if draft is not None else mechanism_for(s, axle, scenario)[0]
    mech, ref_msgs = refresh_stiffness_refs(s, mech, scenario)
    if mech.wheel is None or "contact_patch" not in {p.id for p in mech.points}:
        raise MechanismError("Teker ve temas noktası (contact_patch) gerekli")
    sys = System(mech, resolve_coords(mech, vals))
    pos = {d.id: 0.0 for d in mech.drivers}
    held = [d.id for d in mech.drivers]
    r = compliance(sys, pos, [(mech.wheel.part, "contact_patch", F)], held).as_dict()
    r["messages"] = ref_msgs + r["messages"]
    stiff = [
        {"id": j.id, "name": j.name, "kind": "joint", "type": j.type, **j.stiffness.model_dump()}
        for j in mech.joints
        if j.stiffness is not None
    ] + [
        {"id": x.id, "name": x.name, "kind": "spring", "type": "spring", **x.stiffness.model_dump()}
        for x in mech.springs
        if x.stiffness is not None
    ]
    return {
        "case": case,
        "case_name": CASE_NAMES.get(case, "Özel"),
        "contact_force": list(F),
        "stiffness": stiff,
        "placeholder": any(x["source"] == "placeholder" for x in stiff),
        **r,
    }
