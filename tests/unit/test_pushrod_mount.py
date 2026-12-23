"""K-022: pushrod dış ucunun bağlandığı parça (upright, alt salıncak, üst salıncak)."""

import pytest

from vep_core.modules.kinematics import _add, _Corner, _corner, _crs, _dot, _mul, _nrm, _sub, _unit
from vep_core.modules.rocker import Rocker, rocker_geometry
from vep_core.params import DataSource
from vep_core.project import ProjectSession
from vep_core.project.placeholders import load_placeholders

ROCK = load_placeholders("fs07c_rockers")["values"]


def _inputs(fs07c: ProjectSession, mount: str | None = None) -> dict[str, object]:
    P = fs07c.resolve()
    i: dict[str, object] = {k: (list(v.value) if isinstance(v.value, tuple) else v.value) for k, v in P.items()}
    i.update(ROCK)
    if mount:
        i["hardpoints.front_pushrod_mount"] = mount
    return i


def _cam(k: _Corner) -> float:
    import math

    return -math.asin(k.S0[2])


FC = (0.0, -2600.0, 1900.0)  # örnek temas kuvveti (N): viraj dış tekeri benzeri


@pytest.mark.parametrize("mount", ["lower_arm", "upper_arm"])
def test_arm_mount_bodies_are_in_equilibrium(fs07c: ProjectSession, mount: str) -> None:
    """Upright ve pushrod'u taşıyan salıncak ayrı ayrı kuvvet ve moment dengesinde; eksen boyu payı eşit."""
    k = _corner(_inputs(fs07c, mount))
    r = k.arm_reactions(FC)
    assert r is not None
    lower = mount == "lower_arm"
    Bj, A1, A2, uA = (k.L0, k.A1, k.A2, k.uL) if lower else (k.U0, k.B1, k.B2, k.uU)
    O, O1, O2 = (k.U0, k.B1, k.B2) if lower else (k.L0, k.A1, k.A2)  # noqa: E741
    C = k.contact()
    # upright
    forces = [
        (Bj, r["Fb"]),
        (O, _mul(_unit(_sub(O1, O)), r["other"][0])),
        (O, _mul(_unit(_sub(O2, O)), r["other"][1])),
        (k.T20, _mul(_unit(_sub(k.T1, k.T20)), r["tie"])),
        (C, FC),
    ]
    F = (0.0, 0.0, 0.0)
    M = (0.0, 0.0, 0.0)
    for p, f in forces:
        F, M = _add(F, f), _add(M, _crs(p, f))
    assert _nrm(F) < 1e-6 and _nrm(M) < 1e-6
    # salıncak
    e = _unit(_sub(k.P1, k.P20))
    arm = [(Bj, _mul(r["Fb"], -1.0)), (k.P20, _mul(e, r["Fp"])), (A1, r["R1"]), (A2, r["R2"])]
    F = M = (0.0, 0.0, 0.0)
    for p, f in arm:
        F, M = _add(F, f), _add(M, _crs(p, f))
    assert _nrm(F) < 1e-6 and _nrm(M) < 1e-6
    assert _dot(r["R1"], uA) == pytest.approx(_dot(r["R2"], uA), abs=1e-9)


def test_pushrod_at_ball_joint_matches_upright_model(fs07c: ProjectSession) -> None:
    """Pushrod dış ucu alt rotilin tam üstündeyse alt salıncağa ya da upright'a bağlamak aynı mekanizmadır:
    pushrod, rot ve üst salıncak kuvvetleri iki modelde aynı. Alt rotil ise salıncak modelinde pushrod yükünü de
    taşır."""
    base = _corner(_inputs(fs07c))
    hp = {
        "lower_front_pivot": base.A1,
        "lower_rear_pivot": base.A2,
        "lower_ball_joint": base.L0,
        "upper_front_pivot": base.B1,
        "upper_rear_pivot": base.B2,
        "upper_ball_joint": base.U0,
        "tie_rod_inner": base.T1,
        "tie_rod_outer": base.T20,
        "pushrod_inner": base.P1,
        "pushrod_outer": base.L0,
    }
    cam = _cam(base)
    up = _Corner(hp, cam, base.track, base.rl, 0.0, "upright")
    arm = _Corner(hp, cam, base.track, base.rl, 0.0, "lower_arm")
    a, b = up.solve_loads(FC), arm.solve_loads(FC)
    assert a is not None and b is not None
    fa, lbj_a, ubj_a = a
    fb, lbj_b, ubj_b = b
    for j in (2, 3, 4, 5):  # üst ön, üst arka, rot, pushrod
        assert fb[j] == pytest.approx(fa[j], rel=1e-9, abs=1e-6)
    assert ubj_b == pytest.approx(ubj_a, rel=1e-9)
    # alt salıncağa bağlıyken pushrod kuvveti upright'a alt rotil üzerinden geçer: rotil = bacaklar + pushrod
    legs_and_pushrod = _add(
        _add(_mul(_unit(_sub(up.A1, up.L0)), fa[0]), _mul(_unit(_sub(up.A2, up.L0)), fa[1])),
        _mul(_unit(_sub(up.P1, up.L0)), fa[5]),
    )
    assert lbj_b == pytest.approx(_nrm(legs_and_pushrod), rel=1e-9)
    assert lbj_b != pytest.approx(lbj_a, rel=1e-3)


def test_arm_mounted_pushrod_moves_with_the_arm(fs07c: ProjectSession) -> None:
    """Alt salıncağa bağlı pushrod dış ucu salıncak ekseni etrafında döner: pivotlara uzaklığı sabit."""
    k = _corner(_inputs(fs07c, "lower_arm"))
    up = _corner(_inputs(fs07c, "upright"))
    for z in (-0.03, 0.0, 0.025):
        t = k.theta_at(z)
        p = k.pose(t, 0.0) if t is not None else None
        assert p is not None
        P = k.pushrod_outer(p)
        assert _nrm(_sub(P, k.A1)) == pytest.approx(_nrm(_sub(k.P20, k.A1)), abs=1e-12)
        assert _nrm(_sub(P, k.A2)) == pytest.approx(_nrm(_sub(k.P20, k.A2)), abs=1e-12)
        if z == 0.0:
            assert _nrm(_sub(P, k.P20)) < 1e-12
    t = up.theta_at(0.025)
    p = up.pose(t, 0.0) if t is not None else None
    assert p is not None and _nrm(_sub(up.pushrod_outer(p), k.pushrod_outer(p))) > 1e-4


def test_mount_changes_motion_ratio(fs07c: ProjectSession) -> None:
    """Aynı noktalarla salıncağa bağlı pushrod farklı hareket oranı verir (salıncak upright'tan az yükselir)."""
    i_up, i_arm = _inputs(fs07c, "upright"), _inputs(fs07c, "lower_arm")
    pts = {
        n: tuple(ROCK[f"hardpoints.front_{n}"])
        for n in ("rocker_pivot", "rocker_axis_point", "damper_rocker", "damper_chassis")
    }
    g_up = rocker_geometry(Rocker(_corner(i_up), pts))  # type: ignore[arg-type]
    g_arm = rocker_geometry(Rocker(_corner(i_arm), pts))  # type: ignore[arg-type]
    assert g_arm["motion_ratio"] < g_up["motion_ratio"]
    # statik kuvvet oranı yalnız rocker geometrisine bağlı: bağlantıdan bağımsız
    assert g_arm["damper_to_pushrod_force_ratio"] == pytest.approx(g_up["damper_to_pushrod_force_ratio"], rel=1e-12)


def test_missing_mount_warns(fs07c: ProjectSession, engine) -> None:  # type: ignore[no-untyped-def]
    rec = engine.run(fs07c.resolve(), modules=["link_loads"], asset_resolver=fs07c.asset_path)
    run = next(r for r in rec.runs if r.module_id == "link_loads")
    assert run.status.value == "warning"
    assert [d.code for d in run.diagnostics] == ["pushrod_mount_assumed"]


def test_unknown_mount_is_rejected(fs07c: ProjectSession) -> None:
    with pytest.raises(ValueError, match="Bilinmeyen pushrod bağlantısı"):
        _corner(_inputs(fs07c, "chassis"))


def test_views_honour_mount_and_preview_it(fs07c: ProjectSession) -> None:
    """3B görünüm ve eğriler kaydedilmiş bağlantıyı kullanır; bekleyen bağlantı değişikliği önizlenir."""
    from vep_core.views import kinematic_curves, kinematic_poses

    with fs07c.change(reason="rocker ve bağlantı", author="t", unlock=True) as cs:
        for pid, v in ROCK.items():
            if pid.startswith("hardpoints.front_"):
                cs.set(pid, v, "m", source=DataSource.PLACEHOLDER)
        cs.set("hardpoints.front_pushrod_mount", "lower_arm", source=DataSource.DESIGN_TARGET)
    d = kinematic_poses(fs07c)
    assert d["front"]["pushrod_mount"] == "lower_arm" and not d["front"]["pushrod_mount_assumed"]
    assert "error" in d["rear"]  # bu projede arka sert noktalar yok
    mr_arm = next(p["motion_ratio"] for p in d["front"]["poses"] if p["z_mm"] == 0)
    c = kinematic_curves(fs07c)
    assert c["front"]["motion_ratio"][len(c["front"]["motion_ratio"]) // 2] == pytest.approx(mr_arm, rel=1e-9)
    prev = kinematic_poses(fs07c, overrides={"hardpoints.front_pushrod_mount": "upright"})
    assert prev["front"]["pushrod_mount"] == "upright"
    mr_up = next(p["motion_ratio"] for p in prev["front"]["poses"] if p["z_mm"] == 0)
    assert mr_up > mr_arm
