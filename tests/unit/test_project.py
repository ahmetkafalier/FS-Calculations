import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.conftest import TIR, needs_tir
from vep_core.params import DataSource, ValidationStatus
from vep_core.project import ProjectError, ProjectSession, VehicleInfo, parameter_set_hash


def new(tmp_path: Path) -> ProjectSession:
    return ProjectSession.create(tmp_path / "p", "Deneme", VehicleInfo(name="FS07C", team="KOU Formula"))


def test_create_and_reopen(tmp_path: Path) -> None:
    s = new(tmp_path)
    with s.change("ilk değerler", "ahmet") as cs:
        cs.set("vehicle.mass_total", 270, "kg", source=DataSource.DESIGN_TARGET)
        cs.set("vehicle.wheelbase", 1540, "mm", source=DataSource.MEASURED, validation=ValidationStatus.UNVERIFIED)
    s2 = ProjectSession.open(tmp_path / "p")
    assert s2.project.parameters["vehicle.wheelbase"].value == pytest.approx(1.54)
    assert s2.project.parameters["vehicle.wheelbase"].revision == 1
    assert s2.project.revision == 1
    assert [r.number for r in s2.revisions()] == [1]


def test_reason_is_required(tmp_path: Path) -> None:
    s = new(tmp_path)
    with pytest.raises(ValidationError), s.change("", "ahmet") as cs:
        cs.set("vehicle.mass_total", 270, "kg", source=DataSource.DESIGN_TARGET)
    assert s.project.revision == 0
    assert "vehicle.mass_total" not in s.project.parameters


def test_revision_records_before_and_after(tmp_path: Path) -> None:
    s = new(tmp_path)
    with s.change("ilk", "a") as cs:
        cs.set("targets.lltd_front", 48, "percent", source=DataSource.DESIGN_TARGET)
    with s.change("Frenle girişte arka önce bırakıyordu", "a") as cs:
        cs.set("targets.lltd_front", 52, "percent", source=DataSource.DESIGN_TARGET)
    r = s.revisions()[-1]
    assert r.reason.startswith("Frenle")
    (ch,) = r.changes
    assert ch.before is not None and ch.after is not None
    assert (ch.before.value, ch.after.value) == pytest.approx((0.48, 0.52))


def test_unchanged_value_creates_no_revision(tmp_path: Path) -> None:
    s = new(tmp_path)
    with s.change("ilk", "a") as cs:
        cs.set("vehicle.mass_total", 270, source=DataSource.MEASURED)
    with s.change("aynı", "a") as cs:
        cs.set("vehicle.mass_total", 270, source=DataSource.MEASURED)
    assert s.project.revision == 1


def test_invalid_value_writes_nothing(tmp_path: Path) -> None:
    s = new(tmp_path)
    with pytest.raises(ProjectError), s.change("hatalı", "a") as cs:
        cs.set("vehicle.mass_total", 270, source=DataSource.MEASURED)
        cs.set("vehicle.mass_total", 2, source=DataSource.MEASURED)  # kabul aralığı dışında
    assert s.project.revision == 0
    assert not (tmp_path / "p" / "revisions").exists()


def test_wrong_unit_dimension(tmp_path: Path) -> None:
    s = new(tmp_path)
    with pytest.raises(ValueError), s.change("x", "a") as cs:
        cs.set("vehicle.wheelbase", 1540, "kg", source=DataSource.MEASURED)


def test_scenario_overrides(tmp_path: Path) -> None:
    s = new(tmp_path)
    with s.change("ilk", "a") as cs:
        cs.set("targets.lltd_front", 0.48, source=DataSource.DESIGN_TARGET)
    s.add_scenario("lltd52", "LLTD %52")
    with s.change("deneme", "a", scope="lltd52") as cs:
        cs.set("targets.lltd_front", 0.52, source=DataSource.DESIGN_TARGET)
    assert s.resolve()["targets.lltd_front"].value == 0.48
    assert s.resolve("lltd52")["targets.lltd_front"].value == 0.52
    assert parameter_set_hash(s.resolve()) != parameter_set_hash(s.resolve("lltd52"))
    assert parameter_set_hash(s.resolve()) == parameter_set_hash(dict(s.resolve()))


@needs_tir
def test_asset_tampering_is_detected(tmp_path: Path) -> None:
    s = new(tmp_path)
    a = s.add_asset(TIR, "tir")
    with s.change("lastik", "a") as cs:
        cs.set("tire.model_file", a.id, source=DataSource.IMPORTED)
    (tmp_path / "p" / a.path).write_text("bozuk", encoding="utf-8")
    with pytest.raises(ProjectError, match="sha256"):
        ProjectSession.open(tmp_path / "p")


def test_asset_must_exist(tmp_path: Path) -> None:
    s = new(tmp_path)
    with pytest.raises(ProjectError), s.change("x", "a") as cs:
        cs.set("tire.model_file", "tir-yok", source=DataSource.IMPORTED)


def test_project_file_is_plain_json(tmp_path: Path) -> None:
    s = new(tmp_path)
    data = json.loads((tmp_path / "p" / "project.json").read_text(encoding="utf-8"))
    assert data["schema"] == "vep.project/1"
    assert data["id"] == s.project.id
