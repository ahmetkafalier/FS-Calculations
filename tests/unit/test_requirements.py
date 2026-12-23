"""Gereksinim modeli, değerlendirme kuralları, katalog bütünlüğü."""

import math

import pytest

from vep_core.calc import ComputeContext, Engine
from vep_core.modules import StaticStability, default_engine
from vep_core.params import CATALOG, DataSource
from vep_core.project import ProjectSession
from vep_core.requirements import REQUIREMENTS, VEP_EXTENSIONS, Basis, Bound, Requirement, Status, evaluate
from vep_core.units import Dimension as D


def test_static_stability_hand_calculation() -> None:
    i = {
        "vehicle.track_front": 1.2,
        "vehicle.track_rear": 1.1,
        "vehicle.wheelbase": 1.6,
        "vehicle.cg_height": 0.3,
        "static_loads.cg_to_front_axle": 0.8,
    }
    o = StaticStability().compute(i, ComputeContext()).outputs
    assert o["static_stability.track_ratio"] == pytest.approx(1.1 / 1.2)
    assert o["static_stability.tipping_width_at_cg"] == pytest.approx(1.15)
    assert o["static_stability.tilt_angle"] == pytest.approx(math.atan(1.15 / 0.6))


def _req(bounds: tuple[Bound, ...], expr: str = "vehicle.wheelbase", **kw: object) -> Requirement:
    return Requirement(
        id="t.x",
        gate="V1",
        department="VD",
        title="deneme",
        basis=Basis.RULE_OF_THUMB,
        quantity=lambda g: g(expr),
        uses=(expr,),
        bounds=bounds,
        dimension=D.LENGTH,
        **kw,  # type: ignore[arg-type]
    )


def test_bound_semantics_and_worst_severity(fs07c: ProjectSession, engine: Engine) -> None:
    P = fs07c.resolve()
    rec = engine.run(P, asset_resolver=fs07c.asset_path)
    L = P["vehicle.wheelbase"].value
    cases = [
        ((Bound(">=", L),), Status.PASS),
        ((Bound(">", L),), Status.FAIL),
        ((Bound("<=", L - 0.01, Status.WARN),), Status.WARN),
        ((Bound("<=", L - 0.01, Status.WARN), Bound("<=", L - 0.02, Status.FAIL)), Status.FAIL),
        ((Bound("<=", L - 0.01, Status.INFO),), Status.INFO),
        ((Bound(">=", "vehicle.track_front", factor=1.0, offset=0.29),), Status.PASS),  # 1250 + 290 = 1540
        ((Bound(">=", "vehicle.track_front", offset=0.2901),), Status.FAIL),
    ]
    for bounds, expected in cases:
        r = evaluate(rec, P, [_req(bounds)]).results[0]
        assert r.status == expected, bounds
    r = evaluate(rec, P, [_req((Bound(">=", 1.5),))]).results[0]
    assert r.bounds[0].margin == pytest.approx(L - 1.5)
    with pytest.raises(ValueError):
        Bound(">=", 1.0, Status.PASS)


def test_undefined_quantity_fails_and_not_applicable(fs07c: ProjectSession, engine: Engine) -> None:
    P = fs07c.resolve()
    rec = engine.run(P, asset_resolver=fs07c.asset_path)
    nan = Requirement(
        id="t.nan",
        gate="V5",
        department="VD",
        title="tanımsız",
        basis=Basis.CONSISTENCY,
        quantity=lambda g: math.nan,
        uses=(),
        bounds=(Bound(">=", 0.0),),
        dimension=D.LENGTH,
    )
    assert evaluate(rec, P, [nan]).results[0].status == Status.FAIL
    na = _req((Bound(">=", 99.0),), applies=lambda g: False, applies_note="uygulanmaz")
    assert evaluate(rec, P, [na]).results[0].status == Status.NOT_APPLICABLE


def test_failed_module_gives_not_evaluated_with_reason(fs07c: ProjectSession, engine: Engine) -> None:
    with fs07c.change("mekanizmayı kır", "t", unlock=True) as cs:
        cs.set("steering.rack_travel", 0.09, source=DataSource.ESTIMATED)
    P = fs07c.resolve()
    rec = engine.run(P, asset_resolver=fs07c.asset_path)
    rep = evaluate(rec, P)
    r = rep.by_id("vd.ackermann_realized")
    assert r.status == Status.NOT_EVALUATED
    assert "steering_kinematics.ackermann_at_lock (failed)" in r.message
    assert rep.by_id("vd.steering_torque").status == Status.NOT_EVALUATED  # aşağı akış BLOCKED
    assert rep.counts["not_evaluated"] >= 2


def test_catalog_integrity() -> None:
    eng = default_engine()
    known = {d.id for d in CATALOG} | set(eng.output_spec)
    ids = [r.id for r in REQUIREMENTS]
    assert len(ids) == len(set(ids))
    for r in REQUIREMENTS:
        unknown = [i for i in r.all_ids if i not in known]
        assert not unknown, (r.id, unknown)
        assert all(lv in CATALOG for lv in r.levers), r.id
        assert r.gatevd or r.id in VEP_EXTENSIONS, r.id
        assert r.gate[0] in "VSAP"
        if r.basis == Basis.FS_RULE:
            assert r.references, r.id


def test_derived_updates(fs07c: ProjectSession, engine: Engine) -> None:
    from vep_core.views import derived_updates

    r = derived_updates(fs07c, engine)
    rows = {x["param_id"]: x for x in r["rows"]}
    assert r["available"] and len(rows) == 10
    assert rows["steering.kingpin_inclination"]["computed"] == pytest.approx(5.9806, abs=1e-4)
    assert rows["steering.rack_inner_joint_x"]["differs"] is False
    with fs07c.change("kinematikten güncelle", "t", unlock=True) as cs:
        for x in r["rows"]:
            if x["differs"]:
                cs.set(x["param_id"], x["computed"], x["unit"], source=DataSource.CALCULATED)
    assert not any(x["differs"] for x in derived_updates(fs07c, engine)["rows"])
    with fs07c.change("sert noktayı sil", "t", unlock=True) as cs:
        cs.remove("hardpoints.front_tie_rod_inner")
    r2 = derived_updates(fs07c, engine)
    assert not r2["available"] and "front_tie_rod_inner" in r2["note"]
