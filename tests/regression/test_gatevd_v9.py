"""Faz 3a: sert nokta kinematiği, bağlantı yükleri ve V9 gereksinimleri Gate VD'ye karşı.

Referans: tests/reference/gatevd_fs07c_v9.json (Gate VD c34b543 ``suspension3d``, ``linkLoads``, V9 ``checks``;
pushrod açısı Gate VD FIX-1 (e075a3c) sonrasına göre).
Dört vaka: seçilen tasarım; rot alçak (bump steer); üst rotil ve iç mafsallar kaymış; kremayer ileride, jant küçük,
pushrod alçak. Pushrod açısı yatay düzlemle ölçülür (K-015); Gate VD'de de FIX-1 ile aynı tanıma geçildi.
"""

import json
import math
from pathlib import Path

import pytest

from tests.conftest import REF, TIR, needs_tir
from vep_core.modules import default_engine
from vep_core.project.importers import import_gatevd
from vep_core.requirements import REQUIREMENTS, VEP_EXTENSIONS, Status, evaluate

pytestmark = needs_tir

RD = 180 / math.pi
CASES = json.loads((REF / "gatevd_fs07c_v9.json").read_text(encoding="utf-8"))["cases"]
K = "suspension_kinematics."
SEV = {"ok": Status.PASS, "warn": Status.WARN, "fail": Status.FAIL, "info": Status.INFO}
MEMBERS = ("lower_front", "lower_rear", "upper_front", "upper_rear", "tie_rod", "pushrod")


@pytest.fixture(scope="module", params=list(CASES))
def case(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory):  # type: ignore[no-untyped-def]
    name = request.param
    pj = json.loads((REF / "gatevd_fs07c_project.json").read_text(encoding="utf-8"))
    pj["scenarios"][0]["v"].update(CASES[name]["inputs_override"])
    d: Path = tmp_path_factory.mktemp(name)
    (d / "g.json").write_text(json.dumps(pj), encoding="utf-8")
    s, _ = import_gatevd(d / "g.json", d / "p", name="x", author="t", tire_file=TIR)
    P = s.resolve()
    rec = default_engine().run(P, asset_resolver=s.asset_path)
    return name, rec, evaluate(rec, P)


def test_kinematics_matches_gatevd(case) -> None:  # type: ignore[no-untyped-def]
    name, rec, _ = case
    h, o = CASES[name]["hp"], rec.output
    pairs = {
        "bump_steer_gradient": h["k1"] / RD * 1e3,
        "bump_camber_gradient": h["c1"] / RD * 1e3,
        "max_bump_steer": h["bump"] / RD,
        "kingpin_inclination": h["kpi"] / RD,
        "caster": h["cas"] / RD,
        "kingpin_offset_at_hub": h["sl"] / 1e3,
        "caster_offset_at_hub": h["ko"] / 1e3,
        "scrub_radius": h["scrubT"] / 1e3,
        "mechanical_trail": h["trailT"] / 1e3,
        "steering_arm_length": h["armL"] / 1e3,
        "steering_arm_angle": h["armB"] / RD,
        "rack_inner_joint_x": h["rx"] / 1e3,
        "rack_inner_joint_y": h["ry"] / 1e3,
        "tie_rod_outer_height": h["zT"] / 1e3,
        "instant_center_y": h["IC"][0] / 1e3,
        "instant_center_z": h["IC"][1] / 1e3,
        "roll_center_height": h["rc"] / 1e3,
        "front_view_swing_arm": h["fvsa"] / 1e3,
        "camber_recovery": h["gRec"],
        "roll_steer_understeer": h["Krs"] / RD / 9.81,
        "lower_ball_joint_radius": h["rL"] / 1e3,
        "upper_ball_joint_radius": h["rU"] / 1e3,
        "tie_rod_outer_radius": h["rT"] / 1e3,
        "static_camber": h["cam0"] / RD,
        "static_toe": h["toe0"] / RD,
    }
    for k, v in pairs.items():
        assert o(K + k) == pytest.approx(v, rel=1e-6, abs=1e-9), k
    assert o(K + "pushrod_angle_from_horizontal") * RD == pytest.approx(h["prAng"], abs=1e-6)


def test_link_loads_match_gatevd(case) -> None:  # type: ignore[no-untyped-def]
    name, rec, _ = case
    for key, L in zip(("cornering", "braking", "bump"), CASES[name]["loads"], strict=True):
        for m, f in zip(MEMBERS, L["f"], strict=True):
            assert rec.output(f"link_loads.{key}_{m}") == pytest.approx(f, rel=1e-6, abs=1e-6), (key, m)
        assert rec.output(f"link_loads.{key}_lower_ball_joint") == pytest.approx(L["LBJ"], rel=1e-6)
        assert rec.output(f"link_loads.{key}_upper_ball_joint") == pytest.approx(L["UBJ"], rel=1e-6)


def test_v9_requirement_status_matches_gatevd(case) -> None:  # type: ignore[no-untyped-def]
    name, _, rep = case
    checks = CASES[name]["checks"]
    diffs = []
    for rq in REQUIREMENTS:
        if rq.gate != "V9" or rq.id in VEP_EXTENSIONS:
            continue
        assert rq.gatevd is not None
        gv = [SEV[c[1]] for c in checks if c[2].startswith(rq.gatevd)]
        assert gv, rq.id
        if any(x != rep.by_id(rq.id).status for x in gv):
            diffs.append((rq.id, rep.by_id(rq.id).status, gv))
    assert diffs == []
