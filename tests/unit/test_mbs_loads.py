"""K-024: joint çözücüsünde quasi-static yükler (Lagrange çarpanları)."""

import numpy as np
import pytest

from vep_core.mbs import Joint, Mechanism, Part, Point, Spring, System, static_loads
from vep_core.mbs.template import corner_template, resolve_coords
from vep_core.modules.kinematics import _corner, _rear_corner
from vep_core.modules.rocker import rocker_from
from vep_core.project import ProjectSession
from vep_core.project.placeholders import load_placeholders

ROCK = load_placeholders("fs07c_rockers")["values"]
REAR = load_placeholders("fs07c_rear_hardpoints")["values"]
FC = (-1200.0, -2600.0, 1900.0)  # temas kuvveti (N): fren + viraj + düşey karışık, her elemanı yükler


def P(i: str, x: float, y: float, z: float) -> Point:
    return Point(id=i, name=i, xyz=(x, y, z))


def test_lever_with_spring_closed_form() -> None:
    """y ekseni etrafında dönen kaldıraç; uçta F, 0,1 m'de düşey yay. Moment dengesi: T = −F·0,3/0,1."""
    m = Mechanism(
        id="lev",
        name="kaldıraç",
        points=[P("O", 0, 0, 0), P("Oy", 0, 0.1, 0), P("S", 0.1, 0, 0), P("G", 0.1, 0, -0.2), P("T", 0.3, 0, 0)],
        parts=[Part(id="g", name="şasi", ground=True), Part(id="lev", name="kaldıraç")],
        joints=[Joint(id="pin", name="mafsal", type="revolute", part_i="lev", part_j="g", point="O", axis=("O", "Oy"))],
        springs=[Spring(id="k", name="yay", part_i="lev", point_i="S", part_j="g", point_j="G")],
    )
    sys = System(m, {p.id: p.xyz for p in m.points})  # type: ignore[misc]
    r = static_loads(sys, {}, [("lev", "T", (0.0, 0.0, -100.0))])
    assert r.messages == [] and r.residual < 1e-9
    assert r.springs[0]["axial"] == pytest.approx(-300.0, rel=1e-9)  # basma: yay kaldıracı yukarı iter
    pin = r.joints[0]
    assert np.allclose(pin["force"], [0, 0, -200.0], atol=1e-6)  # yerden kaldıraca
    assert np.allclose(pin["moment"], [0, 0, 0], atol=1e-6)


def _values(fs07c: ProjectSession, mount: str, rocker: bool) -> dict[str, object]:
    v: dict[str, object] = {
        k: (list(p.value) if isinstance(p.value, tuple) else p.value) for k, p in fs07c.resolve().items()
    }
    v.update(REAR)
    if rocker:
        v.update(ROCK)
    v["hardpoints.front_pushrod_mount"] = v["hardpoints.rear_pushrod_mount"] = mount
    return v


def _solve(axle: str, v: dict[str, object], F=FC):  # type: ignore[no-untyped-def]
    m = corner_template(axle, v)
    sys = System(m, resolve_coords(m, v))
    held = ["rack_travel"] if axle == "front" else []
    pos = {"wheel_travel": 0.0, **({"rack_travel": 0.0} if axle == "front" else {})}
    r = static_loads(sys, pos, [("upright", "contact_patch", F)], held)
    return r, {j["id"]: j for j in r.joints}, {s["id"]: s for s in r.springs}


@pytest.mark.parametrize("axle", ["front", "rear"])
def test_upright_mount_matches_six_link_model(fs07c: ProjectSession, axle: str) -> None:
    """Rocker'sız şablon (pushrod şasiye dayalı, upright bağlantısı) = yerleşik 6×6 bağlantı yükü çözümü."""
    v = _values(fs07c, "upright", rocker=False)
    k = _corner(v) if axle == "front" else _rear_corner(v)
    f, lbj, ubj = k.solve_loads(FC)
    r, J, S = _solve(axle, v)
    assert r.messages == [] and r.redundant == 0
    assert J["tie_rod"]["axial"] == pytest.approx(f[4], rel=1e-6, abs=1e-3)
    assert S["pushrod"]["axial"] == pytest.approx(f[5], rel=1e-6)
    assert J["lower_ball_joint"]["force_magnitude"] == pytest.approx(lbj, rel=1e-6)
    assert J["upper_ball_joint"]["force_magnitude"] == pytest.approx(ubj, rel=1e-6)
    # rotil bağlantıları moment taşımaz
    assert np.allclose(J["lower_ball_joint"]["moment"], 0, atol=1e-6)


@pytest.mark.parametrize("mount", ["lower_arm", "upper_arm"])
def test_arm_mount_matches_k022(fs07c: ProjectSession, mount: str) -> None:
    """Salıncağa bağlı pushrod: rotil kuvvet vektörü, pushrod, rot ve salıncak pivot toplam reaksiyonu K-022 ile aynı."""
    v = _values(fs07c, mount, rocker=False)
    k = _corner(v)
    a = k.arm_reactions(FC)
    assert a is not None
    _r, J, S = _solve("front", v)
    bj = "lower_ball_joint" if mount == "lower_arm" else "upper_ball_joint"
    piv = "lower_arm_pivot" if mount == "lower_arm" else "upper_arm_pivot"
    assert np.allclose(J[bj]["force"], a["Fb"], rtol=1e-6, atol=1e-3)
    assert S["pushrod"]["axial"] == pytest.approx(a["Fp"], rel=1e-6)
    assert J["tie_rod"]["axial"] == pytest.approx(a["tie"], rel=1e-6, abs=1e-3)
    R = np.asarray(a["R1"]) + np.asarray(a["R2"])
    assert np.allclose(J[piv]["force"], R, rtol=1e-6, atol=1e-3)


def test_rocker_carries_pushrod_into_damper(fs07c: ProjectSession) -> None:
    """Rocker'lı şablon: pushrod kuvveti şasiye dayalı modelle aynı; yay-damper = kuvvet oranı × pushrod."""
    v = _values(fs07c, "lower_arm", rocker=True)
    k = _corner(v)
    a = k.arm_reactions(FC)
    assert a is not None
    r, J, S = _solve("front", v)
    assert r.messages == []
    assert J["pushrod"]["axial"] == pytest.approx(a["Fp"], rel=1e-6)
    ratio = rocker_from(v, "front").force_ratio()
    assert S["damper"]["axial"] == pytest.approx(ratio * a["Fp"], rel=1e-6)
    # kremayer yükü: rot kuvvetinin kremayer eksenindeki bileşeni (+y)
    assert r.drivers[0]["id"] == "rack_travel"


def test_missing_load_path_is_reported(fs07c: ProjectSession) -> None:
    v = _values(fs07c, "upright", rocker=False)
    m = corner_template("front", v).model_copy(update={"springs": []})
    sys = System(m, resolve_coords(m, v))
    r = static_loads(
        sys, {"wheel_travel": 0.0, "rack_travel": 0.0}, [("upright", "contact_patch", FC)], ["rack_travel"]
    )
    assert any("taşıyamıyor" in x for x in r.messages)
