"""Faz 3c: arka köşe, ön köşeyle aynı çözücü. Ön noktaları arka aksa taşıyınca aynı geometri çıkmalı."""

import pytest

from vep_core.modules.kinematics import HARDPOINTS, REAR_HARDPOINTS, corner_geometry, rear_corner_geometry
from vep_core.project import ProjectSession

L = 1.54


def _inputs(fs07c: ProjectSession) -> dict[str, object]:
    P = fs07c.resolve()
    i: dict[str, object] = {k: (list(v.value) if isinstance(v.value, tuple) else v.value) for k, v in P.items()}
    for f, r in zip(HARDPOINTS, REAR_HARDPOINTS, strict=True):  # ön köşeyi olduğu gibi arka aksa taşı
        x, y, z = i[f"hardpoints.{f}"]  # type: ignore[misc]
        i[f"hardpoints.{r}"] = [x - L, y, z]
    i["vehicle.wheelbase"] = L
    i["vehicle.track_rear"] = i["vehicle.track_front"]
    i["suspension.static_camber_rear"] = i["suspension.static_camber_front"]
    return i


def test_rear_corner_equals_shifted_front(fs07c: ProjectSession) -> None:
    i = _inputs(fs07c)
    rg = 1.0
    f, r = corner_geometry(i, rg), rear_corner_geometry(i, rg)
    for k in (
        "bump_steer_gradient",
        "bump_camber_gradient",
        "max_bump_steer",
        "kingpin_inclination",
        "caster",
        "scrub_radius",
        "roll_center_height",
        "camber_recovery",
        "lower_ball_joint_radius",
        "pushrod_angle_from_horizontal",
        "static_camber",
    ):
        assert r[k] == pytest.approx(f[k], rel=1e-9, abs=1e-12), k
    # Gillespie 8.3: K_rs = (ε_f − ε_r)·φ' → aynı toe değişimi arkada ters işaretle katkı verir
    assert f["roll_steer_understeer"] != 0
    assert r["roll_steer_understeer"] == pytest.approx(-f["roll_steer_understeer"], rel=1e-9)


def test_rear_link_loads_match_front_solver(fs07c: ProjectSession) -> None:
    from vep_core.modules.kinematics import _corner, _rear_corner

    i = _inputs(fs07c)
    f, r = _corner(i), _rear_corner(i)
    for F in ((0.0, -1500.0, 1100.0), (-1600.0, 0.0, 1000.0), (0.0, 0.0, 2000.0)):
        a, b = f.solve_loads(F), r.solve_loads(F)
        assert a is not None and b is not None
        assert b[0] == pytest.approx(a[0], rel=1e-9, abs=1e-6) and b[1] == pytest.approx(a[1], rel=1e-9)


def test_rear_link_loads_module_equilibrium(fs07c: ProjectSession) -> None:
    import math

    from vep_core.modules import default_engine
    from vep_core.modules.kinematics import _rear_corner, _sub, _unit
    from vep_core.project.placeholders import fill_placeholders

    fill_placeholders(fs07c, "fs07c_rear_hardpoints", "t", unlock=True)
    P = fs07c.resolve()
    rec = default_engine().run(P, asset_resolver=fs07c.asset_path)
    run = next(x for x in rec.runs if x.module_id == "rear_link_loads")
    # bağlantı girilmedi → upright kabul edilir ve uyarı verilir (K-022)
    assert run.status.value == "warning" and len(run.placeholder_inputs) == 10
    assert [d.code for d in run.diagnostics] == ["pushrod_mount_assumed"]
    o = run.outputs
    i = {k: (list(v.value) if isinstance(v.value, tuple) else v.value) for k, v in P.items()}
    k = _rear_corner(i)
    members = k.members()
    for case, F in (
        ("cornering", (0.0, -o["rear_link_loads.cornering_lateral_force"], o["rear_link_loads.cornering_wheel_load"])),
        ("bump", (0.0, 0.0, 3 * o["static_loads.corner_load_rear"] if "static_loads.corner_load_rear" in o else 0.0)),
    ):
        if case == "bump":
            F = (0.0, 0.0, 3 * rec.output("static_loads.corner_load_rear"))
        names = ("lower_front", "lower_rear", "upper_front", "upper_rear", "toe_link", "pushrod")
        tot = list(F)
        for (a, b), n in zip(members, names, strict=True):
            u = _unit(_sub(b, a))
            for j in range(3):
                tot[j] += o[f"rear_link_loads.{case}_{n}"] * u[j]
        assert math.hypot(*tot) < 1e-6 * max(abs(x) for x in F)  # kuvvet dengesi
    # yatay kuvvet yokken tümsekte pushrod basmada, dış tekerde yük statikten büyük
    assert o["rear_link_loads.bump_pushrod"] < 0
    assert o["rear_link_loads.cornering_wheel_load"] > rec.output("static_loads.corner_load_rear")
