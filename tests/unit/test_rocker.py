"""K-021: rocker ve yay-damper kinematiği. Fiziksel tutarlılık denetimleri; Gate VD karşılığı yok."""

import math

import pytest

from vep_core.modules.kinematics import _corner, _nrm, _rot, _sub
from vep_core.modules.rocker import BUMP, Rocker, rocker_from, rocker_geometry
from vep_core.project import ProjectSession
from vep_core.project.placeholders import load_placeholders

ROCK = load_placeholders("fs07c_rockers")["values"]
REAR = load_placeholders("fs07c_rear_hardpoints")["values"]


def _inputs(fs07c: ProjectSession) -> dict[str, object]:
    P = fs07c.resolve()
    i: dict[str, object] = {k: (list(v.value) if isinstance(v.value, tuple) else v.value) for k, v in P.items()}
    i.update(REAR)
    i.update(ROCK)
    # FS07C: pushrod dış ucu alt salıncakta (K-022); yer tutucu rocker buna göre çözüldü
    i["hardpoints.front_pushrod_mount"] = i["hardpoints.rear_pushrod_mount"] = "lower_arm"
    return i


def _pts(i: dict[str, object], axle: str) -> dict[str, tuple[float, float, float]]:
    return {
        n: tuple(float(x) for x in i[f"hardpoints.{axle}_{n}"])  # type: ignore[attr-defined]
        for n in ("rocker_pivot", "rocker_axis_point", "damper_rocker", "damper_chassis")
    }


def test_placeholder_rockers_reproduce_entered_motion_ratio(fs07c: ProjectSession) -> None:
    """Yer tutucu rocker'lar girilen MR'ye göre çözüldü (0,1 mm adımla): tutarlılık ±0,001."""
    i = _inputs(fs07c)
    f = rocker_geometry(rocker_from(i, "front"))
    r = rocker_geometry(rocker_from(i, "rear"))
    assert f["motion_ratio"] == pytest.approx(i["suspension.motion_ratio_front"], abs=1e-3)
    assert r["motion_ratio"] == pytest.approx(i["suspension.motion_ratio_rear"], abs=1e-3)
    assert f["damper_length_static"] == pytest.approx(0.2, abs=1e-9)
    assert 0 < f["damper_travel_bump_25"] < BUMP  # basmada kısalır, tekerlek yolundan az


def test_constraints_hold_along_travel(fs07c: ProjectSession) -> None:
    """Her konumda pushrod boyu ve rocker noktalarının pivota uzaklığı değişmez."""
    i = _inputs(fs07c)
    rk = rocker_from(i, "front")
    for zmm in (-30, -15, 0, 12.5, 30):
        z = zmm / 1e3
        a = rk.phi(z)
        assert a is not None
        P = _rot(rk.P1, rk.C, rk.u, a)
        Po = rk.pushrod_outer(z)
        assert Po is not None
        assert _nrm(_sub(P, Po)) == pytest.approx(rk.Lp, abs=1e-9)
        Dr = _rot(rk.D0, rk.C, rk.u, a)
        assert _nrm(_sub(Dr, rk.C)) == pytest.approx(_nrm(_sub(rk.D0, rk.C)), abs=1e-12)


def test_motion_ratio_integrates_to_damper_travel(fs07c: ProjectSession) -> None:
    """∫ MR dz (−25…+25 mm, Simpson) = L_d(−25) − L_d(+25): türev ile boy değişimi tutarlı."""
    rk = rocker_from(_inputs(fs07c), "front")
    n = 50
    h = 2 * BUMP / n
    zs = [-BUMP + k * h for k in range(n + 1)]
    mr = [rk.motion_ratio(z) for z in zs]
    assert all(m is not None for m in mr)
    simpson = h / 3 * sum((1 if k in (0, n) else 4 if k % 2 else 2) * m for k, m in enumerate(mr))  # type: ignore[misc]
    a, b = rk.damper_length(-BUMP), rk.damper_length(BUMP)
    assert a is not None and b is not None
    assert simpson == pytest.approx(a - b, rel=1e-5)


def test_force_ratio_matches_virtual_work(fs07c: ProjectSession) -> None:
    """Moment dengesinden F_d/F_p = −δL_p/δL_d (rocker küçük δφ döner, pushrod dış ucu sabit)."""
    rk = rocker_from(_inputs(fs07c), "rear")
    d = 1e-7
    dLp = _nrm(_sub(_rot(rk.P1, rk.C, rk.u, d), rk.P20)) - rk.Lp
    dLd = _nrm(_sub(_rot(rk.D0, rk.C, rk.u, d), rk.Dc)) - rk.Ld0
    assert rk.force_ratio() == pytest.approx(-dLp / dLd, rel=1e-5)


def test_doubling_damper_arm_doubles_motion_ratio(fs07c: ProjectSession) -> None:
    """Yay-damper ucu pivottan iki kat uzağa (yön ve damper ekseni aynı) → statik MR tam iki katı."""
    i = _inputs(fs07c)
    k = _corner(i)
    p = _pts(i, "front")
    C, D, Dc = p["rocker_pivot"], p["damper_rocker"], p["damper_chassis"]
    D2 = tuple(C[j] + 2 * (D[j] - C[j]) for j in range(3))
    Dc2 = tuple(Dc[j] + (D2[j] - D[j]) for j in range(3))
    r1 = Rocker(k, p)
    r2 = Rocker(k, {**p, "damper_rocker": D2, "damper_chassis": Dc2})  # type: ignore[dict-item]
    m1, m2 = r1.motion_ratio(0.0), r2.motion_ratio(0.0)
    assert m1 is not None and m2 is not None
    assert m2 == pytest.approx(2 * m1, rel=1e-6)
    assert r2.force_ratio() == pytest.approx(r1.force_ratio() / 2, rel=1e-9)


def test_rear_rocker_uses_shifted_axle(fs07c: ProjectSession) -> None:
    """Arka rocker, arka köşeyle aynı aks kaydırmasını kullanır: statik rocker açısı 0, pushrod dış ucu statik."""
    rk = rocker_from(_inputs(fs07c), "rear")
    assert rk.k.x0 == pytest.approx(-1.54)
    assert rk.phi(0.0) == pytest.approx(0.0, abs=1e-9)
    Po = rk.pushrod_outer(0.0)
    assert Po is not None and _nrm(_sub(Po, rk.P20)) < 1e-9


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        ({"rocker_axis_point": "pivot"}, "Rocker ekseni tanımsız"),
        ({"damper_chassis": "damper_rocker"}, "Yay-damper uçları çakışıyor"),
        ({"damper_rocker": "on_axis"}, "rocker ekseninin üzerinde"),
    ],
)
def test_bad_geometry_is_reported(fs07c: ProjectSession, change: dict[str, str], msg: str) -> None:
    i = _inputs(fs07c)
    k = _corner(i)
    p = dict(_pts(i, "front"))
    C, A = p["rocker_pivot"], p["rocker_axis_point"]
    for key, what in change.items():
        if what == "pivot":
            p[key] = C
        elif what == "on_axis":
            p[key] = tuple(C[j] + 0.5 * (A[j] - C[j]) for j in range(3))  # type: ignore[assignment]
        else:
            p[key] = p[what]
    with pytest.raises(ValueError, match=msg):
        Rocker(k, p)


def test_progression_sign_convention(fs07c: ProjectSession) -> None:
    g = rocker_geometry(rocker_from(_inputs(fs07c), "front"))
    assert g["motion_ratio_progression"] == pytest.approx(
        (g["motion_ratio_bump_25"] - g["motion_ratio_droop_25"]) / g["motion_ratio"]
    )
    assert math.isfinite(g["rocker_rotation_bump_25"]) and abs(g["rocker_rotation_bump_25"]) < math.pi / 4
