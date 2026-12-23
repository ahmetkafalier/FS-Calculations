"""Statik modüller: analitik el hesabı ve boyutsal tutarlılık."""

import pytest

from vep_core.calc import ComputeContext
from vep_core.modules import RollGeometry, StaticLoads
from vep_core.units import registry, si_unit

CTX = ComputeContext()


def test_static_loads_hand_calculation() -> None:
    # 300 kg, %40 ön, L = 1,5 m, g = 10: W = 3000 N, Wf = 1200 N, a = 0,9 m, b = 0,6 m
    r = (
        StaticLoads()
        .compute(
            {
                "vehicle.mass_total": 300.0,
                "vehicle.front_mass_fraction": 0.4,
                "vehicle.wheelbase": 1.5,
                "environment.gravity": 10.0,
            },
            CTX,
        )
        .outputs
    )
    assert r["static_loads.weight"] == pytest.approx(3000)
    assert r["static_loads.axle_load_front"] == pytest.approx(1200)
    assert r["static_loads.corner_load_rear"] == pytest.approx(900)
    assert r["static_loads.cg_to_front_axle"] == pytest.approx(0.9)
    assert r["static_loads.cg_to_rear_axle"] == pytest.approx(0.6)
    # moment dengesi: W_f L = W b
    assert r["static_loads.axle_load_front"] * 1.5 == pytest.approx(r["static_loads.weight"] * 0.6)


ROLL_IN = {
    "static_loads.weight": 3000.0,
    "static_loads.cg_to_rear_axle": 0.6,
    "vehicle.wheelbase": 1.5,
    "vehicle.cg_height": 0.3,
    "environment.gravity": 10.0,
    "suspension.unsprung_mass_front_corner": 10.0,
    "suspension.unsprung_mass_rear_corner": 15.0,
    "tire.loaded_radius": 0.25,
    "suspension.roll_center_height_front": 0.03,
    "suspension.roll_center_height_rear": 0.06,
    "targets.roll_gradient": 0.001,
}


def test_roll_geometry_hand_calculation() -> None:
    r = RollGeometry().compute(ROLL_IN, CTX).outputs
    # W_u = 2·10·10 + 2·15·10 = 500 N, W_s = 2500 N
    assert r["roll_geometry.sprung_weight"] == pytest.approx(2500)
    # h_s = (3000·0,3 − 500·0,25)/2500 = 0,31
    assert r["roll_geometry.sprung_cg_height"] == pytest.approx(0.31)
    # b_s = (3000·0,6 − 200·1,5)/2500 = 0,6
    assert r["roll_geometry.sprung_cg_to_rear_axle"] == pytest.approx(0.6)
    # h_RA = 0,03 + 0,03·(1,5 − 0,6)/1,5 = 0,048; H = 0,262
    assert r["roll_geometry.roll_axis_height_at_cg"] == pytest.approx(0.048)
    assert r["roll_geometry.roll_moment_arm"] == pytest.approx(0.262)
    # dM/da = 300·0,3 + 2500·0,262·0,001 = 90,655
    assert r["roll_geometry.overturning_moment_gradient"] == pytest.approx(90.655)


def test_unsprung_heavier_than_vehicle_is_an_error() -> None:
    bad = dict(ROLL_IN, **{"suspension.unsprung_mass_front_corner": 200.0})
    with pytest.raises(ValueError):
        RollGeometry().compute(bad, CTX)


@pytest.mark.parametrize("module", [StaticLoads(), RollGeometry()])
def test_dimensional_consistency(module, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Kapalı form modüller Pint büyüklükleriyle çalıştırılır; her çıktının boyutu beyan edilenle aynı olmalı."""

    class Raw:  # ComputeResult float ister; bu testte birimli büyüklükler geçsin diye
        def __init__(self, outputs: dict, **_: object) -> None:  # type: ignore[type-arg]
            self.outputs = outputs

    monkeypatch.setattr("vep_core.modules.static.ComputeResult", Raw)
    ureg = registry()
    vals = {
        "vehicle.mass_total": 270.0,
        "vehicle.front_mass_fraction": 0.45,
        "vehicle.wheelbase": 1.54,
        "environment.gravity": 9.81,
        **ROLL_IN,
    }
    q = {p.id: ureg.Quantity(vals[p.id], si_unit(p.dimension)) for p in module.spec.inputs}
    out = module.compute(q, CTX)
    for p in module.spec.outputs:
        got = out.outputs[p.id]
        assert got.dimensionality == ureg.Unit(si_unit(p.dimension)).dimensionality, p.id
