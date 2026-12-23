import pytest
from pydantic import ValidationError

from vep_core.params import CATALOG, DataSource, Limits, ParameterDefinition, ParameterValue, ValueKind
from vep_core.units import Dimension, unit_matches


def test_catalog_definitions_are_consistent() -> None:
    for d in CATALOG:
        if d.display_unit:
            assert unit_matches(d.display_unit, d.dimension), d.id
        if d.limits.min is not None and d.limits.max is not None:
            assert d.limits.min < d.limits.max, d.id


def test_id_format() -> None:
    with pytest.raises(ValidationError):
        ParameterDefinition(id="Mass", name="x", description="", dimension=Dimension.MASS)


def test_choice_needs_choices_and_no_dimension() -> None:
    with pytest.raises(ValidationError):
        ParameterDefinition(
            id="a.b", name="x", description="", dimension=Dimension.DIMENSIONLESS, kind=ValueKind.CHOICE
        )
    with pytest.raises(ValidationError):
        ParameterDefinition(
            id="a.b", name="x", description="", dimension=Dimension.MASS, kind=ValueKind.CHOICE, choices=("a",)
        )


def test_value_checks() -> None:
    d = CATALOG.get("vehicle.mass_total")
    ok = ParameterValue(param_id=d.id, value=270.0, source=DataSource.MEASURED)
    assert ok.check_against(d) == []
    out = ParameterValue(param_id=d.id, value=5.0, source=DataSource.MEASURED)
    assert out.check_against(d)
    wrong_kind = ParameterValue(param_id=d.id, value="270", source=DataSource.MEASURED)
    assert wrong_kind.check_against(d)


def test_nan_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ParameterValue(param_id="vehicle.mass_total", value=float("nan"), source=DataSource.ESTIMATED)


def test_unknown_parameter() -> None:
    v = ParameterValue(param_id="vehicle.nope", value=1.0, source=DataSource.ESTIMATED)
    assert CATALOG.validate(v)


def test_limits() -> None:
    assert Limits(min=0, max=1).contains(0.5)
    assert not Limits(min=0).contains(-1)
