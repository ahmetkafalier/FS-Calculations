import math

import pytest

from vep_core.units import DISPLAY_PRESETS, Dimension, UnitError, from_si, si_unit, to_si, unit_matches


@pytest.mark.parametrize(
    ("value", "unit", "dim", "si"),
    [
        (1250, "mm", Dimension.LENGTH, 1.25),
        (1.25, "bar", Dimension.PRESSURE, 1.25e5),
        (76, "N/mm", Dimension.LINEAR_STIFFNESS, 76e3),
        (48, "percent", Dimension.DIMENSIONLESS, 0.48),
        (180, "deg", Dimension.ANGLE, math.pi),
        (36, "km/h", Dimension.VELOCITY, 10.0),
        (1, "gn", Dimension.ACCELERATION, 9.80665),
        (20, "degC", Dimension.TEMPERATURE, 293.15),
        (1, "N*m/deg", Dimension.ROTATIONAL_STIFFNESS, 180 / math.pi),
    ],
)
def test_to_si_known_values(value: float, unit: str, dim: Dimension, si: float) -> None:
    assert to_si(value, unit, dim) == pytest.approx(si, rel=1e-12)


def test_round_trip_every_display_unit() -> None:
    for preset in DISPLAY_PRESETS.values():
        for dim, unit in preset.items():
            x = 3.7 if dim != Dimension.TEMPERATURE else 300.0
            assert to_si(from_si(x, unit, dim), unit, dim) == pytest.approx(x, rel=1e-12), (dim, unit)


def test_dimension_mismatch_is_an_error() -> None:
    with pytest.raises(UnitError):
        to_si(1, "kg", Dimension.LENGTH)
    with pytest.raises(UnitError):
        from_si(1, "N", Dimension.TORQUE)


def test_unknown_unit_is_an_error() -> None:
    with pytest.raises(UnitError):
        to_si(1, "furlongz", Dimension.LENGTH)


def test_si_units_have_their_own_dimension() -> None:
    for d in Dimension:
        assert unit_matches(si_unit(d), d)


def test_vectors_convert_componentwise() -> None:
    assert to_si([100, 200, 300], "mm", Dimension.LENGTH) == pytest.approx([0.1, 0.2, 0.3])
