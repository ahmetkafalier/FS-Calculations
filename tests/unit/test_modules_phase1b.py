"""Faz 1b modülleri: el hesabı, sınır koşulları, fiziksel tutarlılık."""

import math

import pytest

from vep_core.calc import AnalysisRecord, ComputeContext, Engine
from vep_core.modules import BrakeHydraulics, ChassisTorsion, RollStiffness
from vep_core.params import DataSource
from vep_core.project import ProjectSession

CTX = ComputeContext()
G = 10.0
RS_IN = {
    "static_loads.weight": 3000.0,
    "static_loads.corner_load_front": 600.0,
    "static_loads.corner_load_rear": 900.0,
    "roll_geometry.sprung_weight": 2500.0,
    "roll_geometry.sprung_cg_to_rear_axle": 0.6,
    "roll_geometry.roll_moment_arm": 0.25,
    "environment.gravity": G,
    "vehicle.wheelbase": 1.5,
    "vehicle.cg_height": 0.3,
    "vehicle.track_front": 1.2,
    "vehicle.track_rear": 1.2,
    "suspension.unsprung_mass_front_corner": 10.0,
    "suspension.unsprung_mass_rear_corner": 15.0,
    "suspension.roll_center_height_front": 0.03,
    "suspension.roll_center_height_rear": 0.06,
    "suspension.ride_frequency_front": 3.0,
    "suspension.ride_frequency_rear": 3.0,
    "suspension.motion_ratio_front": 1.0,
    "suspension.motion_ratio_rear": 0.5,
    "suspension.damping_ratio": 0.7,
    "suspension.static_camber_front": 0.0,
    "suspension.static_camber_rear": 0.0,
    "suspension.camber_recovery_front": 0.0,
    "suspension.camber_recovery_rear": 1.0,
    "tire.vertical_stiffness": 1e5,
    "tire.loaded_radius": 0.25,
    "targets.roll_gradient": 0.001,
    "targets.lltd_front": 0.5,
    "targets.lateral_acceleration": 15.0,
}


def test_roll_stiffness_hand_calculation() -> None:
    o = RollStiffness().compute(RS_IN, CTX).outputs
    ms = (600 - 100) / G  # 50 kg
    kr = ms * (2 * math.pi * 3) ** 2
    assert o["roll_stiffness.ride_rate_front"] == pytest.approx(kr)
    kw = kr * 1e5 / (1e5 - kr)
    assert o["roll_stiffness.wheel_rate_front"] == pytest.approx(kw)
    assert o["roll_stiffness.spring_rate_front"] == pytest.approx(kw)  # MR = 1
    # MR = 0,5 → yay 4 kat
    ms_r = (900 - 150) / G
    kw_r = ms_r * (2 * math.pi * 3) ** 2 * 1e5 / (1e5 - ms_r * (2 * math.pi * 3) ** 2)
    assert o["roll_stiffness.spring_rate_rear"] == pytest.approx(4 * kw_r)
    assert o["roll_stiffness.spring_roll_stiffness_front"] == pytest.approx(kw * 1.2**2 / 2)
    assert o["roll_stiffness.tire_roll_stiffness_front"] == pytest.approx(1e5 * 1.2**2 / 2)
    assert o["roll_stiffness.damping_front"] == pytest.approx(0.7 * 2 * math.sqrt(kr * ms))


def test_targets_are_met_when_arbs_are_feasible() -> None:
    o = RollStiffness().compute(RS_IN, CTX).outputs
    assert o["roll_stiffness.arb_required_front"] > 0 and o["roll_stiffness.arb_required_rear"] > 0
    assert o["roll_stiffness.roll_gradient"] == pytest.approx(0.001, rel=1e-9)
    assert o["roll_stiffness.lltd_front"] == pytest.approx(0.5, rel=1e-9)
    # tam kamber geri kazanımı: arka dış teker yalnız lastik yalpasıyla döner
    phi = o["roll_stiffness.body_roll_at_target"]
    assert phi == pytest.approx(0.001 * 15)
    assert o["roll_stiffness.outer_camber_front_at_target"] > o["roll_stiffness.outer_camber_rear_at_target"]


def test_ride_rate_above_tyre_rate_is_an_error() -> None:
    with pytest.raises(ValueError, match="lastik"):
        RollStiffness().compute(dict(RS_IN, **{"suspension.ride_frequency_front": 9.0}), CTX)


def test_stiff_springs_give_negative_arb_warning() -> None:
    r = RollStiffness().compute(dict(RS_IN, **{"targets.roll_gradient": 0.005}), CTX)
    assert any(d.code == "arb_negative" for d in r.diagnostics)


def test_rigid_chassis_limit() -> None:
    base = {
        "roll_stiffness.axle_roll_stiffness_front": 3e4,
        "roll_stiffness.axle_roll_stiffness_rear": 2.5e4,
        "roll_stiffness.fixed_transfer_front": 10.0,
        "roll_geometry.sprung_weight": 2200.0,
        "roll_geometry.roll_moment_arm": 0.23,
        "roll_geometry.sprung_cg_to_rear_axle": 0.68,
        "vehicle.wheelbase": 1.54,
        "environment.gravity": 9.81,
    }
    kf, kr, mE = 3e4, 2.5e4, 2200 * 0.23
    ph = mE / (kf + kr - mE)
    mt = 270 * 0.27 + mE * ph / 9.81
    lltd_rigid = (10 * 9.81 + kf / (kf + kr) * mE * (1 + ph)) / (mt * 9.81)
    base |= {"roll_stiffness.overturning_moment_gradient": mt, "roll_stiffness.lltd_front": lltd_rigid}
    stiff = ChassisTorsion().compute(base | {"chassis.torsional_stiffness": 1e12}, CTX).outputs
    assert stiff["chassis_torsion.lltd_shift"] == pytest.approx(0, abs=1e-6)
    soft = ChassisTorsion().compute(base | {"chassis.torsional_stiffness": 1e3}, CTX).outputs
    # çok esnek şasi: LLTD askılı kütle dağılımına (b_s / L) yaklaşır
    assert abs(soft["chassis_torsion.lltd_shift"]) > 0.01


def test_brake_hydraulics_hand_calculation() -> None:
    inp = {
        "braking.line_pressure_front": 50e5,
        "braking.line_pressure_rear": 30e5,
        "braking.system_front_share": 0.75,
        "brakes.caliper_piston_area_front": 1e-3,
        "brakes.caliper_piston_area_rear": 5e-4,
        "brakes.master_cylinder_bore_front": 0.016,
        "brakes.master_cylinder_bore_rear": 0.016,
        "brakes.master_cylinder_stroke": 0.025,
        "brakes.pedal_ratio": 4.0,
        "brakes.pad_clearance": 1e-4,
        "brakes.hydraulic_compliance": 2e-13,
        "brakes.disc_mass_front": 1.0,
        "brakes.disc_mass_rear": 1.0,
        "brakes.disc_specific_heat": 500.0,
        "vehicle.mass_total": 250.0,
        "targets.top_speed": 20.0,
    }
    o = BrakeHydraulics().compute(inp, CTX).outputs
    vf = 4 * 1e-3 * 1e-4 + 2e-13 * 50e5  # 4e-7 + 1e-6
    assert o["brake_hydraulics.fluid_volume_front"] == pytest.approx(vf)
    xf = vf / (math.pi / 4 * 0.016**2)
    assert o["brake_hydraulics.pedal_travel"] == pytest.approx(4 * xf)
    assert o["brake_hydraulics.stop_energy"] == pytest.approx(50000)
    assert o["brake_hydraulics.disc_temperature_rise_front"] == pytest.approx(50000 * 0.75 / 2 / 500)


def _run(s: ProjectSession, e: Engine, **changes: float) -> AnalysisRecord:
    with s.change("deneme", "t", unlock=True) as cs:
        for k, v in changes.items():
            cs.set(k.replace("__", "."), v, source=DataSource.ESTIMATED)
    return e.run(s.resolve(), asset_resolver=s.asset_path)


def test_braking_consistency(fs07c: ProjectSession, engine: Engine) -> None:
    a = engine.run(fs07c.resolve(), asset_resolver=fs07c.asset_path)
    o = a.output
    # azami yavaşlamada sistem payıyla ön kilitlenir: kilitlenmeden önce ulaşılan ≤ azami
    assert o("braking.deceleration_before_lock") <= o("braking.max_deceleration")
    assert o("braking.front_locks_first") == 1.0
    # pay > ideal → ön önce; geçiş yavaşlaması azamiden büyük
    assert o("braking.system_front_share") > o("braking.ideal_front_share")
    assert o("braking.crossover_deceleration") > o("braking.max_deceleration")
    # balans aralığı monoton
    assert o("braking.front_share_at_bar_min") < o("braking.system_front_share") < o("braking.front_share_at_bar_max")
    # ıslakta azami yavaşlama yaklaşık oranla düşer, ideal pay arkaya kayar
    assert o("braking.wet_max_deceleration") == pytest.approx(0.65 * o("braking.max_deceleration"), rel=0.03)
    assert o("braking.wet_ideal_front_share") < o("braking.ideal_front_share")


def test_more_front_brake_improves_entry(fs07c: ProjectSession, engine: Engine) -> None:
    m1 = engine.run(fs07c.resolve(), asset_resolver=fs07c.asset_path).output("corner_entry.limit_balance")
    m2 = _run(fs07c, engine, brakes__balance_bar_front=0.64).output("corner_entry.limit_balance")
    assert m2 > m1


def test_aero_increases_grip_and_more_front_aero_is_more_oversteer(fs07c: ProjectSession, engine: Engine) -> None:
    a = engine.run(fs07c.resolve(), asset_resolver=fs07c.asset_path)
    assert a.output("aero_performance.axle_limit_rear_at_check_speed") > a.output(
        "steady_state_balance.axle_limit_rear"
    )
    b = _run(fs07c, engine, aero__balance_front=0.50)
    assert b.output("aero_performance.limit_balance_at_check_speed") < a.output(
        "aero_performance.limit_balance_at_check_speed"
    )
    c = _run(fs07c, engine, aero__lift_area=0.0)
    assert c.output("aero_performance.skidpad_lateral_acceleration") == pytest.approx(
        c.output("steady_state_balance.lateral_limit"), rel=0.01
    )
