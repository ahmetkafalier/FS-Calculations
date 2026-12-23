"""Faz 1b modüllerinin Gate VD'ye karşı regresyonu (bağımsız doğrulama değil; bkz. docs/DOGRULAMA.md).

Referans: tests/reference/gatevd_fs07c_phase1b.json (Gate VD commit c34b543).
Kapalı form modüller (roll_stiffness, chassis_torsion, braking'in donanım kısmı, brake_hydraulics) birebir; MF 6.1 aks
limiti kullananlar K-006 farkları kadar; disk ısınması K-008 (duruş hızı) kadar farklıdır.
"""

import json
import math

import pytest

from tests.conftest import REF
from vep_core.calc import AnalysisRecord, Engine
from vep_core.params import DataSource
from vep_core.project import ProjectSession

G = 9.81
RD = 180 / math.pi
CASES = json.loads((REF / "gatevd_fs07c_phase1b.json").read_text(encoding="utf-8"))["cases"]


def run(s: ProjectSession, e: Engine, case: str) -> AnalysisRecord:
    o = CASES[case]["inputs_override"]
    if o:
        with s.change("regresyon vakası", "test", unlock=True) as cs:
            if "lltd" in o:
                cs.set("targets.lltd_front", o["lltd"], "percent", source=DataSource.DESIGN_TARGET)
            if "bb" in o:
                cs.set("brakes.balance_bar_front", o["bb"], "percent", source=DataSource.IMPORTED)
    return e.run(s.resolve(), asset_resolver=s.asset_path)


@pytest.mark.parametrize("case", ["final", "lltd48", "bb58"])
def test_closed_form_suspension_and_brakes_exact(fs07c: ProjectSession, engine: Engine, case: str) -> None:
    r, a = CASES[case], run(fs07c, engine, case)
    o = a.output
    exact = {
        "roll_stiffness.ride_rate_front": r["Kr_f"],
        "roll_stiffness.ride_rate_rear": r["Kr_r"],
        "roll_stiffness.wheel_rate_front": r["Kw_f"],
        "roll_stiffness.wheel_rate_rear": r["Kw_r"],
        "roll_stiffness.spring_rate_front": r["Ks_f"],
        "roll_stiffness.spring_rate_rear": r["Ks_r"],
        "roll_stiffness.damping_front": r["cd_f"],
        "roll_stiffness.damping_rear": r["cd_r"],
        "roll_stiffness.spring_roll_stiffness_front": r["Kp_f"],
        "roll_stiffness.tire_roll_stiffness_rear": r["KtR"],
        "roll_stiffness.arb_required_front": r["arbf"],
        "roll_stiffness.arb_required_rear": r["arbr"],
        "roll_stiffness.axle_roll_stiffness_front": r["Kaf"],
        "roll_stiffness.axle_roll_stiffness_rear": r["Kar"],
        "roll_stiffness.elastic_front_share": r["chi"],
        "roll_stiffness.lltd_front": r["lltdA"],
        "roll_stiffness.overturning_moment_gradient": r["MtA"] / G,
        "roll_stiffness.roll_gradient": r["rgA_deg_per_g"] / RD / G,
        "roll_stiffness.outer_camber_front_at_target": r["camF_deg"] / RD,
        "roll_stiffness.outer_camber_rear_at_target": r["camR_deg"] / RD,
        "chassis_torsion.effective_lltd_front": r["lltdE"],
        "chassis_torsion.stiffness_ratio": r["kcRatio"],
        "aero_performance.downforce_at_check_speed": r["aF"] + r["aR"],
        "aero_performance.ride_height_drop_front": r["dzF_mm"] / 1e3,
        "braking.system_front_share": r["bias"],
        "braking.pedal_force_for_1g": r["Fp1g"],
        "braking.front_share_at_bar_min": r["biasLo"],
        "braking.front_share_at_bar_max": r["biasHi"],
    }
    for k, v in exact.items():
        assert o(k) == pytest.approx(v, rel=1e-10), k


@pytest.mark.parametrize("case", ["final", "lltd48", "bb58"])
def test_tyre_dependent_outputs_within_model_differences(fs07c: ProjectSession, engine: Engine, case: str) -> None:
    r, a = CASES[case], run(fs07c, engine, case)
    o = a.output
    # frenleme: aynı boyuna kuvvet modeli; yalnız kök bulucu toleransı farkı
    assert o("braking.max_deceleration") / G == pytest.approx(r["Dmax_g"], abs=1e-6)
    assert o("braking.ideal_front_share") == pytest.approx(r["biasId"], abs=1e-6)
    assert o("braking.deceleration_before_lock") / G == pytest.approx(r["Dach_g"], abs=1e-6)
    assert o("braking.efficiency") == pytest.approx(r["etaB"], abs=1e-6)
    assert (o("braking.front_locks_first") == 1.0) == (r["firstLock"] == "ön")
    assert o("braking.line_pressure_front") / 1e5 == pytest.approx(r["pF_bar"], rel=1e-6)
    assert o("braking.crossover_deceleration") / G == pytest.approx(r["Dcross_g"], abs=1e-6)
    # ıslak: platform azami yavaşlamayı ölçeklenmiş μ ile çözer, Gate VD 0,65 × kuru alır (K-008)
    assert o("braking.wet_max_deceleration") / G == pytest.approx(r["Dwet_g"], abs=0.01)
    assert o("braking.wet_ideal_front_share") == pytest.approx(r["biasIdWet"], abs=0.002)
    assert o("brake_hydraulics.master_stroke_front") * 1e3 == pytest.approx(r["strokeF_mm"], rel=1e-6)
    assert o("brake_hydraulics.pedal_travel") * 1e3 == pytest.approx(r["pedTravel_mm"], rel=1e-6)
    # aero: K-006 aks limiti farkı
    assert o("aero_performance.axle_limit_front_at_check_speed") / G == pytest.approx(r["ayHiF_g"], abs=0.004)
    assert o("aero_performance.axle_limit_rear_at_check_speed") / G == pytest.approx(r["ayHiR_g"], abs=0.004)
    assert o("aero_performance.limit_balance_at_check_speed") / G == pytest.approx(r["mgV_g"], abs=0.002)
    assert o("aero_performance.understeer_gradient_at_check_speed") * G * RD == pytest.approx(
        r["KV_deg_per_g"], abs=0.005
    )
    assert o("aero_performance.skidpad_speed") == pytest.approx(r["Vsk"], abs=0.02)
    assert o("aero_performance.skidpad_lap_time") == pytest.approx(r["tSk"], abs=0.01)
    # frenle giriş: aynı yöntem (tekerlek başına tepe + elips)
    assert o("corner_entry.limit_balance") / G == pytest.approx(r["trailMg_g"], abs=0.002)


def test_disc_temperature_differs_only_by_stop_speed(fs07c: ProjectSession, engine: Engine) -> None:
    r, a = CASES["final"], run(fs07c, engine, "final")
    scale = (110 / 3.6) ** 2 / r["Vtop"] ** 2  # platform: hedef azami hız; Gate VD: hesaplanan azami hız
    assert a.output("brake_hydraulics.disc_temperature_rise_front") == pytest.approx(r["dTF"] * scale, rel=1e-9)


@pytest.mark.parametrize(("case", "rear_first"), [("final", False), ("lltd48", True), ("bb58", True)])
def test_entry_decision_is_reproduced(fs07c: ProjectSession, engine: Engine, case: str, rear_first: bool) -> None:
    """Gate VD'deki karar: %48 LLTD'de ve %58 balansta frenle girişte arka önce bırakır; seçilen tasarımda bırakmaz."""
    assert (run(fs07c, engine, case).output("corner_entry.limit_balance") < 0) == rear_first
