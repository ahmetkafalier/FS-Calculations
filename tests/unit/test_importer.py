import json
import math
from pathlib import Path

import pytest

from tests.conftest import REF, TIR, needs_tir
from vep_core.params import DataSource
from vep_core.project import ProjectSession
from vep_core.project.importers import GATEVD_G, import_gatevd


@needs_tir
def test_full_project_import_is_lossless(tmp_path: Path) -> None:
    s, rep = import_gatevd(REF / "gatevd_fs07c_project.json", tmp_path / "p", name="FS07C", author="t", tire_file=TIR)
    assert rep.warnings == []
    p = s.project.parameters
    assert p["environment.gravity"].value == GATEVD_G
    assert p["tire.vertical_stiffness"].value == 76e3
    assert p["tire.loaded_radius"].value == pytest.approx(0.230)
    assert p["targets.lltd_front"].value == pytest.approx(0.52)
    assert p["targets.lltd_front"].source == DataSource.DESIGN_TARGET
    assert p["vehicle.mass_total"].source == DataSource.IMPORTED
    assert p["targets.roll_gradient"].value == pytest.approx(0.5 * math.pi / 180 / 9.81)
    assert p["suspension.static_camber_front"].value == pytest.approx(math.radians(-1.5))
    assert p["tire.model_file"].value == "tir-pirelli_185_40r13_9z0481_mf61"
    raw = s.project.imported_raw
    assert p["brakes.balance_bar_front"].value == pytest.approx(0.60)
    assert p["aero.balance_front"].value == pytest.approx(0.43)
    assert p["brakes.hydraulic_compliance"].value == pytest.approx(25e-14)
    assert p["chassis.torsional_stiffness"].value == pytest.approx(4.1e3 * 180 / math.pi)
    assert p["environment.air_density"].value == 1.2
    assert "a1x" not in raw["values"] and raw["values"]["mu0"] == 1.82 and "kpi" not in raw["values"]
    assert p["hardpoints.front_lower_front_pivot"].value == pytest.approx((0.150, 0.200, 0.107))
    assert p["steering.kingpin_inclination"].value == pytest.approx(math.radians(6))
    assert p["powertrain.max_engine_speed"].value == pytest.approx(11500 * 2 * math.pi / 60)
    assert p["powertrain.brake_specific_fuel_consumption"].value == pytest.approx(380e-3 / 3.6e6)
    assert p["steering.rack_travel_per_revolution"].value == pytest.approx(0.111)
    assert p["powertrain.torque_curve_low_fraction"].source == DataSource.IMPORTED
    assert all(raw["locked"].values()) and len(raw["locked"]) == 18
    src = json.loads((REF / "gatevd_fs07c_project.json").read_text(encoding="utf-8"))["scenarios"][0]["v"]
    assert {m.key for m in rep.mapped} | set(raw["values"]) == set(src)  # her Gate VD girdisi bir yerde
    for m in rep.mapped:
        assert m.gatevd_value == src[m.key]
    assert ProjectSession.open(tmp_path / "p").verify() == []


def test_design_export_without_tire_file_warns(tmp_path: Path) -> None:
    s, rep = import_gatevd(REF / "gatevd_fs07c_design_20261220.json", tmp_path / "p", name="FS07C", author="t")
    assert any("doğrusal" in w for w in rep.warnings)
    assert "tire.model_file" not in s.project.parameters
    assert s.project.parameters["targets.lltd_front"].value == pytest.approx(0.48)


def test_unknown_format(tmp_path: Path) -> None:
    from vep_core.project import ProjectError

    with pytest.raises(ProjectError):
        import_gatevd({"foo": 1}, tmp_path / "p", name="x", author="t")
