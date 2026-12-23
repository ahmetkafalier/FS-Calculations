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
