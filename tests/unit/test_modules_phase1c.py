"""Faz 1c modülleri: el hesabı, sınır durumları, fiziksel tutarlılık."""

import itertools
import math

import pytest

from vep_core.calc import AnalysisRecord, ComputeContext, Engine
from vep_core.modules import Endurance, MassBudget, Restrictor, SteeringKinematics, SteeringTargets
from vep_core.modules.steering import parking_moment, pneumatic_trail, steer_camber
from vep_core.params import DataSource
from vep_core.project import ProjectSession

CTX = ComputeContext()
DEG = math.pi / 180
ST_IN = {
    "steering.max_inner_angle_target": 30 * DEG,
    "steering.ackermann_target": 1.0,
    "steering.ratio_target": 5.0,
    "vehicle.wheelbase": 1.6,
    "vehicle.track_front": 1.2,
    "vehicle.overall_width": 1.4,
    "vehicle.front_overhang": 0.8,
    "static_loads.cg_to_rear_axle": 0.8,
}


def test_steering_targets_hand_calculation() -> None:
    o = SteeringTargets().compute(ST_IN, CTX).outputs
    cot_o = 1 / math.tan(30 * DEG) + 1.2 / 1.6
    assert o["steering_targets.ideal_outer_angle"] == pytest.approx(math.atan(1 / cot_o))
    assert o["steering_targets.outer_angle"] == pytest.approx(o["steering_targets.ideal_outer_angle"])  # A = 1
    R1 = 1.6 * (1 / math.tan(30 * DEG) + cot_o) / 2
    assert o["steering_targets.rear_axle_center_radius"] == pytest.approx(R1)
    # tam Ackermann: arka aks ortası yarıçapı = L·cot δi + t/2
    assert pytest.approx(1.6 / math.tan(30 * DEG) + 0.6) == R1
    assert o["steering_targets.turning_diameter"] == pytest.approx(2 * math.hypot(R1 + 0.7, 2.4))
    assert o["steering_targets.cg_radius"] == pytest.approx(math.hypot(0.8, R1))
    par = SteeringTargets().compute(dict(ST_IN, **{"steering.ackermann_target": 0.0}), CTX).outputs
    assert par["steering_targets.outer_angle"] == pytest.approx(30 * DEG)
    assert par["steering_targets.steering_wheel_angle_at_lock"] == pytest.approx(5 * 30 * DEG)


LINK = {
    "vehicle.track_front": 1.25,
    "steering.kingpin_offset_at_hub": 0.046,
    "steering.arm_length": 0.082,
    "steering.arm_angle": 2 * DEG,
    "steering.rack_inner_joint_x": 0.118,
    "steering.rack_inner_joint_y": 0.200,
    "steering.rack_travel": 0.0415,
    "steering.rack_travel_per_revolution": 0.111,
    "vehicle.wheelbase": 1.54,
    "vehicle.overall_width": 1.435,
    "vehicle.front_overhang": 0.898,
}


def test_linkage_is_symmetric_at_center_and_more_arm_angle_gives_more_ackermann() -> None:
    o = SteeringKinematics().compute(LINK, CTX).outputs
    assert o["steering_kinematics.inner_angle_at_lock"] > o["steering_kinematics.outer_angle_at_lock"] > 0
    # kremayer kolun arkasında ve dışında: kol içe bakınca Ackermann artar
    hi = SteeringKinematics().compute(dict(LINK, **{"steering.arm_angle": 12 * DEG}), CTX).outputs
    assert hi["steering_kinematics.ackermann_at_lock"] > o["steering_kinematics.ackermann_at_lock"]
    assert o["steering_kinematics.steering_wheel_angle_at_lock"] == pytest.approx(2 * math.pi * 0.0415 / 0.111)


def test_linkage_that_cannot_reach_full_travel_fails_loudly() -> None:
    with pytest.raises(ValueError, match="çözülemiyor"):
        SteeringKinematics().compute(dict(LINK, **{"steering.rack_travel": 0.2}), CTX)


@pytest.mark.parametrize("delta", [-10, -5, 5, 10])
def test_steer_camber_small_angle(delta: float) -> None:
    lam, nu, d = 6 * DEG, 3.5 * DEG, delta * DEG
    approx = nu * math.sin(d) + lam * (1 - math.cos(d))
    assert steer_camber(lam, nu, d) == pytest.approx(approx, abs=0.03 * abs(d) * max(lam, nu) + 1e-4)
    assert steer_camber(0.0, 0.0, d) == pytest.approx(0.0, abs=1e-12)
    assert steer_camber(lam, 0.0, d) == pytest.approx(steer_camber(lam, 0.0, -d), abs=1e-12)  # KPI simetrik


def test_pneumatic_trail_brush_model() -> None:
    assert pneumatic_trail(0.008, 0.0) == 0.008
    assert pneumatic_trail(0.008, 1.0) == 0.0
    vals = [pneumatic_trail(0.008, u / 10) for u in range(11)]
    assert all(a > b for a, b in itertools.pairwise(vals))


def test_parking_moment_pure_spin_matches_closed_form() -> None:
    """Eksen temas merkezinde (iz = scrub = 0), duran teker: M = (2/3) μ F_z R_c."""
    M, Rc = parking_moment(600.0, 1.25e5, 1.8, 0.0, 0.0, False)
    assert Rc == pytest.approx(math.sqrt(600 / (math.pi * 1.25e5)))
    assert pytest.approx(2 / 3 * 1.8 * 600 * Rc, rel=0.01) == M
    # scrub büyüdükçe kayma kolu uzar, moment artar
    assert parking_moment(600.0, 1.25e5, 1.8, 0.0, 0.03, False)[0] > M


def test_mass_budget_hand_calculation() -> None:
    i = {
        "suspension.unsprung_mass_front_corner": 10.0,
        "suspension.unsprung_mass_rear_corner": 10.0,
        "tire.loaded_radius": 0.25,
        "vehicle.wheelbase": 1.5,
        "vehicle.mass_total": 200.0,
        "vehicle.front_mass_fraction": 0.5,
        "vehicle.cg_height": 0.3,
    }
    for c in ("frame", "driver", "other_systems", "aero_package", "powertrain"):
        i |= {f"mass.{c}": 0.0, f"mass.{c}_x": 0.0, f"mass.{c}_z": 0.0}
    i |= {"mass.driver": 60.0, "mass.driver_x": 0.75, "mass.driver_z": 0.35}
    o = MassBudget().compute(i, CTX).outputs
    assert o["mass_budget.mass_total"] == 100.0
    assert o["mass_budget.front_mass_fraction"] == pytest.approx(0.5)
    assert o["mass_budget.cg_height"] == pytest.approx((40 * 0.25 + 60 * 0.35) / 100)
    assert o["mass_budget.mass_difference"] == -100.0


def test_restrictor_choked_flow() -> None:
    i = {
        "powertrain.restrictor_diameter": 0.020,
        "powertrain.restrictor_discharge_coefficient": 1.0,
        "environment.ambient_pressure": 101325.0,
        "environment.ambient_temperature": 293.0,
        "environment.air_heat_capacity_ratio": 1.4,
        "environment.air_gas_constant": 287.0,
        "powertrain.air_fuel_ratio": 13.0,
        "fuel.lower_heating_value": 43e6,
        "powertrain.thermal_efficiency": 0.28,
        "powertrain.peak_power": 80e3,
    }
    r = Restrictor().compute(i, CTX)
    psi = (2 / 2.4) ** (2.4 / 0.8)
    assert psi == pytest.approx(0.5787, abs=1e-4)
    mdot = math.pi / 4 * 0.02**2 * 101325 * math.sqrt(1.4 / (287 * 293)) * psi
    assert r.outputs["restrictor.choked_mass_flow"] == pytest.approx(mdot)
    assert mdot == pytest.approx(0.0752, abs=5e-4)
    assert any(d.code == "power_above_restrictor_limit" for d in r.diagnostics)


def test_endurance_hand_calculation() -> None:
    i = {
        "static_loads.weight": 3000.0,
        "aero.lift_area": 0.0,
        "aero.drag_area": 1.0,
        "environment.air_density": 1.2,
        "tire.rolling_resistance_coefficient": 0.01,
        "targets.endurance_average_speed": 10.0,
        "tests.endurance_length": 1000.0,
        "tests.endurance_cycle_factor": 2.0,
        "powertrain.drivetrain_efficiency": 0.5,
        "powertrain.brake_specific_fuel_consumption": 1e-7,
        "fuel.density": 750.0,
    }
    o = Endurance().compute(i, CTX).outputs
    E = 1000 * (30 + 60) * 2 / 0.5
    assert o["endurance.engine_energy"] == pytest.approx(E)
    assert o["endurance.fuel_volume"] == pytest.approx(E * 1e-7 / 750)


def _run(s: ProjectSession, e: Engine, **ch: float) -> AnalysisRecord:
    with s.change("deneme", "t") as cs:
        for k, v in ch.items():
            cs.set(k.replace("__", "."), v, source=DataSource.ESTIMATED)
    return e.run(s.resolve(), asset_resolver=s.asset_path)


def test_drivetrain_physics(fs07c: ProjectSession, engine: Engine) -> None:
    a = engine.run(fs07c.resolve(), asset_resolver=fs07c.asset_path)
    o = a.output
    # FS07C son viteste devir sınırında
    assert o("powertrain.top_speed") == pytest.approx(o("powertrain.rev_limited_speed_top_gear"), rel=1e-6)
    slow = _run(fs07c, engine, powertrain__shift_time=0.15).output("acceleration.time")
    assert slow > o("acceleration.time")
    # çok kısa oran: kalkışta çekiş sınırı
    short = _run(fs07c, engine, powertrain__final_drive_ratio=4.5)
    assert short.output("acceleration.traction_limited_fraction") > 0
    # sürükleme çok yüksek: azami hız güçle sınırlı ve devir sınırının altında
    drag = _run(fs07c, engine, aero__drag_area=4.0, powertrain__final_drive_ratio=2.95)
    assert drag.output("powertrain.top_speed") < drag.output("powertrain.rev_limited_speed_top_gear")
    assert any(
        d.code == "top_speed_below_target"
        for d in next(r for r in drag.runs if r.module_id == "powertrain").diagnostics
    )


def test_steering_effort_physics(fs07c: ProjectSession, engine: Engine) -> None:
    a = engine.run(fs07c.resolve(), asset_resolver=fs07c.asset_path)
    o = a.output
    parts = sum(o(f"steering_effort.torque_{k}") for k in ("mechanical_trail", "pneumatic_trail", "kingpin", "caster"))
    assert o("steering_effort.steering_wheel_torque") == pytest.approx(parts)
    assert o("steering_effort.parking_torque_stationary") > o("steering_effort.parking_torque_rolling") > 0
    more_trail = _run(fs07c, engine, steering__caster=6 * DEG)
    assert more_trail.output("steering_effort.steering_wheel_torque") > o("steering_effort.steering_wheel_torque")
