"""K-023: FS07C şablonu mevcut köşe çözücüsü ve rocker ile birebir aynı sonucu verir."""

import math

import pytest

from vep_core.mbs import System, sweep
from vep_core.mbs.template import corner_template, resolve_coords
from vep_core.modules.kinematics import _corner, _rear_corner
from vep_core.modules.rocker import Rocker, rocker_from
from vep_core.project import ProjectSession
from vep_core.project.placeholders import load_placeholders

ROCK = load_placeholders("fs07c_rockers")["values"]
REAR = load_placeholders("fs07c_rear_hardpoints")["values"]
ZS = [z / 1000 for z in range(-30, 31, 5)]


def _values(fs07c: ProjectSession, mount: str = "lower_arm") -> dict[str, object]:
    v: dict[str, object] = {
        k: (list(p.value) if isinstance(p.value, tuple) else p.value) for k, p in fs07c.resolve().items()
    }
    v.update(REAR)
    v.update(ROCK)
    v["hardpoints.front_pushrod_mount"] = v["hardpoints.rear_pushrod_mount"] = mount
    return v


def _system(axle: str, v: dict[str, object]) -> System:
    m = corner_template(axle, v)
    return System(m, resolve_coords(m, v))


@pytest.mark.parametrize("axle", ["front", "rear"])
@pytest.mark.parametrize("mount", ["upright", "lower_arm", "upper_arm"])
def test_template_matches_corner_solver(fs07c: ProjectSession, axle: str, mount: str) -> None:
    v = _values(fs07c, mount)
    k = _corner(v) if axle == "front" else _rear_corner(v)
    rk: Rocker = rocker_from(v, axle)
    s = _system(axle, v)
    a = s.analyse()
    assert a.dof == (2 if axle == "front" else 1) and a.redundant == 0 and a.dof == a.drivers
    res = sweep(s, "wheel_travel", ZS)
    for z, st in zip(ZS, res, strict=True):
        assert st is not None, z
        t = k.theta_at(z)
        p = k.pose(t, 0.0)
        toe, cam = k.angles(p)
        assert st["wheel"]["toe"] == pytest.approx(toe, abs=1e-10)
        assert st["wheel"]["camber"] == pytest.approx(cam, abs=1e-10)
        L = st["points"]["upright"]["lower_ball_joint"]
        assert math.dist(L, (p.L[0] + k.x0, p.L[1], p.L[2])) < 1e-10
        Po = k.pushrod_outer(p)
        part = {"upright": "upright", "lower_arm": "lower_arm", "upper_arm": "upper_arm"}[mount]
        assert math.dist(st["points"][part]["pushrod_outer"], (Po[0] + k.x0, Po[1], Po[2])) < 1e-10
        assert st["measures"]["damper_length"] == pytest.approx(rk.damper_length(z), abs=1e-10)


def test_template_motion_ratio_and_rack(fs07c: ProjectSession) -> None:
    """Hareket oranı (aynı merkezi fark) ve kremayerle toe, köşe çözücüsüyle aynı."""
    v = _values(fs07c)
    k = _corner(v)
    rk = rocker_from(v, "front")
    s = _system("front", v)
    h = 5e-4
    for z in (-0.02, 0.0, 0.025):
        lens = []
        for dz in (h, -h):
            s.reset()
            assert s.solve({"wheel_travel": z + dz})
            lens.append(s.state()["measures"]["damper_length"])
        assert -(lens[0] - lens[1]) / (2 * h) == pytest.approx(rk.motion_ratio(z), abs=1e-8)
    for rack in (-0.01, 0.012):
        s.reset()
        assert s.solve({"wheel_travel": 0.0, "rack_travel": rack})
        # köşe çözücüsünde aynı konum: teker merkezi statik yükseklikte, kremayer s kadar kaymış
        t, W0z = 0.0, k.W0[2]
        for _ in range(40):
            f = k.pose(t, rack).W[2] - W0z
            df = (k.pose(t + 1e-7, rack).W[2] - k.pose(t, rack).W[2]) / 1e-7
            t -= f / df
        toe, cam = k.angles(k.pose(t, rack))
        st = s.state()
        assert st["wheel"]["toe"] == pytest.approx(toe, abs=1e-9)
        assert st["wheel"]["camber"] == pytest.approx(cam, abs=1e-9)


def test_template_without_rocker_points(fs07c: ProjectSession) -> None:
    """Rocker girilmemişse şablon pushrod'suz kurulur ve köşe yine çözülür."""
    v = {k: (list(p.value) if isinstance(p.value, tuple) else p.value) for k, p in fs07c.resolve().items()}
    m = corner_template("front", v)
    assert {p.id for p in m.parts} == {"chassis", "lower_arm", "upper_arm", "upright", "rack"}
    assert not m.measures
    s = System(m, resolve_coords(m, v))
    assert s.analyse().dof == 2
    assert s.solve({"wheel_travel": 0.02, "rack_travel": 0.0})
