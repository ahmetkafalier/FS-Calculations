"""Faz 1c modüllerinin (direksiyon, kütle bütçesi, güç aktarma, hızlanma, dayanıklılık) Gate VD'ye karşı regresyonu.

Referans: tests/reference/gatevd_fs07c_phase1c.json (Gate VD commit c34b543). Bağımsız doğrulama değildir.
Kapalı form ve aynı sayısal yöntemle çözülen çıktılar göreli 1e-9 içinde aynı. Farklar (K-009):
- azami hız: Gate VD 0,25 m/s ızgarada, platform kök bulmayla;
- direksiyon açısına bağlı çıktılar: K-006 lastik modeli farkı (≈ 0,002°);
- restriktör: ψ(γ) kapalı formu, Gate VD 0,5787'ye yuvarlıyordu.
"""

import json
import math

import pytest

from tests.conftest import REF
from vep_core.calc import AnalysisRecord, Engine
from vep_core.params import DataSource
from vep_core.project import ProjectSession

RD = 180 / math.pi
CASES = json.loads((REF / "gatevd_fs07c_phase1c.json").read_text(encoding="utf-8"))["cases"]
_OVR = {
    "ack": ("steering.ackermann_target", 1e-2),
    "rtr": ("steering.rack_travel", 1e-3),
    "fd": ("powertrain.final_drive_ratio", 1.0),
    "tsh": ("powertrain.shift_time", 1.0),
}


def run(s: ProjectSession, e: Engine, case: str) -> AnalysisRecord:
    o = CASES[case]["inputs_override"]
    if o:
        with s.change("regresyon vakası", "test", unlock=True) as cs:
            for k, v in o.items():
                pid, f = _OVR[k]
                cs.set(pid, v * f, source=DataSource.ESTIMATED)
    return e.run(s.resolve(), asset_resolver=s.asset_path)


@pytest.mark.parametrize("case", list(CASES))
def test_exact_outputs(fs07c: ProjectSession, engine: Engine, case: str) -> None:
    r, a = CASES[case], run(fs07c, engine, case)
    o, k, pk = a.output, r["kin"], r["park"]
    exact = {
        "steering_targets.ideal_outer_angle": r["doA"] / RD,
        "steering_targets.outer_angle": r["dO"] / RD,
        "steering_targets.outer_wheel_radius": r["Rout"],
        "steering_targets.rear_axle_center_radius": r["R1"],
        "steering_targets.inner_rear_wheel_radius": r["Rmin"],
        "steering_targets.turning_diameter": r["Dturn"],
        "steering_targets.cg_radius": r["Rcg"],
        "steering_targets.steering_wheel_angle_at_lock": r["swa"] / RD,
        "steering_kinematics.tie_rod_length": k["lt"] / 1e3,
        "steering_kinematics.inner_angle_at_lock": k["di"] / RD,
        "steering_kinematics.outer_angle_at_lock": k["do"] / RD,
        "steering_kinematics.ackermann_at_lock": k["A"],
        "steering_kinematics.on_center_ratio": k["sr0"],
        "steering_kinematics.steering_wheel_angle_at_lock": k["lockSW"] / RD,
        "steering_kinematics.turning_diameter": k["D"],
        "steering_kinematics.min_transmission_angle": k["tmin"] / RD,
        "steering_kinematics.transmission_angle_at_center": k["t0"] / RD,
        "wheel_geometry.scrub_radius": r["scrub"] / 1e3,
        "wheel_geometry.mechanical_trail": r["trail"] / 1e3,
        "steering_effort.steering_wheel_torque_at_lock": r["effLock"],
        "steering_effort.brake_kickback_torque": r["kick"],
        "steering_effort.parking_torque_rolling": pk["roll"],
        "steering_effort.parking_torque_stationary": pk["lock"],
        "steering_effort.contact_patch_radius": pk["Rc"],
        "mass_budget.mass_total": r["mAct"],
        "mass_budget.front_mass_fraction": r["wfdAct"] / 100,
        "mass_budget.cg_height": r["hAct"] / 1e3,
        "powertrain.torque_at_peak_power": r["TP"],
        "powertrain.overall_ratio_first": r["NN"][0],
        "powertrain.overall_ratio_top": r["NN"][-1],
        "powertrain.mass_factor_first": r["km"][0],
        "powertrain.mass_factor_top": r["km"][-1],
        "powertrain.rev_limited_speed_top_gear": r["Vrpm"],
        "powertrain.tractive_force_at_rest": r["F0"],
        "acceleration.drive_friction_rear": r["muR"],
        "acceleration.traction_limit_at_rest": r["Ft0"],
        "acceleration.time": r["tAcc"],
        "acceleration.finish_speed": r["vAcc"] / 3.6,
        "acceleration.shift_count": r["shifts"],
        "acceleration.speed_at_simulation_end": r["v80"] / 3.6,
        "endurance.engine_energy": r["Eneed"] * 3.6e6,
        "endurance.fuel_volume": r["fuelL"] / 1e3,
    }
    for key, v in exact.items():
        assert o(key) == pytest.approx(v, rel=1e-9, abs=1e-12), key
    assert o("acceleration.traction_limited_fraction") == pytest.approx(r["tractFrac"], abs=1e-9)
    assert o("powertrain.gear_count") == len(r["NN"])


@pytest.mark.parametrize("case", list(CASES))
def test_outputs_within_documented_differences(fs07c: ProjectSession, engine: Engine, case: str) -> None:
    r, a = CASES[case], run(fs07c, engine, case)
    o, e = a.output, r["eff"]
    # K-006: hedef ivmedeki direksiyon açısı
    assert o("steering_effort.mean_wheel_angle") * RD == pytest.approx(e["dav"], abs=0.005)
    assert o("steering_effort.steering_wheel_torque") == pytest.approx(e["T"], rel=1e-4)
    assert o("steering_effort.torque_mechanical_trail") == pytest.approx(e["lat"], rel=1e-9)
    assert o("steering_effort.torque_pneumatic_trail") == pytest.approx(e["al"], rel=1e-9)
    assert o("steering_effort.front_tire_utilization") == pytest.approx(e["u"], rel=1e-9)
    assert o("steering_effort.outer_wheel_load") == pytest.approx(e["Fo"], rel=1e-9)
    assert o("steering_effort.outer_camber_with_steer") * RD == pytest.approx(r["camSk"], abs=0.001)
    # azami hız: Gate VD 0,25 m/s ızgarası
    assert 0 <= o("powertrain.top_speed") - r["Vtop"] < 0.25
    # restriktör: ψ(1,4) = 0,578704 (Gate VD 0,5787)
    assert o("restrictor.choked_mass_flow") == pytest.approx(r["mdot"], rel=1e-5)
    assert o("restrictor.power_limit") / 1e3 == pytest.approx(r["Pres"], rel=1e-5)
