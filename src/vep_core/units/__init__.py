"""Merkezi birim sistemi.

Kural: platform içinde her sayı SI'dır. Pint yalnızca sınırlarda (girdi, içe/dışa aktarma, gösterim) kullanılır;
hesap modülleri düz ``float`` ile çalışır. Bu modül, bir fiziksel boyutun SI birimini, gösterim birimlerini ve
dönüşümleri tek yerden yönetir.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from functools import lru_cache
from typing import Any

import pint

__all__ = [
    "DISPLAY_PRESETS",
    "Dimension",
    "UnitError",
    "from_si",
    "pretty_unit",
    "registry",
    "si_unit",
    "to_si",
    "unit_matches",
]


class UnitError(ValueError):
    """Birim, beklenen fiziksel boyutla uyuşmuyor ya da tanınmıyor."""


@lru_cache(maxsize=1)
def registry() -> pint.UnitRegistry:
    ureg = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)
    # FS mühendisliğinde sık kullanılan ama Pint'te adı farklı olan gösterim birimleri
    ureg.define("g_n_accel = 9.80665 * meter / second ** 2 = gn")
    return ureg


class Dimension(StrEnum):
    """Platformdaki fiziksel boyutlar. Değer, SI birimini veren anahtardır."""

    DIMENSIONLESS = "dimensionless"
    LENGTH = "length"
    AREA = "area"
    VOLUME = "volume"
    MASS = "mass"
    TIME = "time"
    FREQUENCY = "frequency"
    VELOCITY = "velocity"
    ACCELERATION = "acceleration"
    FORCE = "force"
    TORQUE = "torque"
    PRESSURE = "pressure"
    ENERGY = "energy"
    POWER = "power"
    ANGLE = "angle"
    ANGULAR_VELOCITY = "angular_velocity"
    TEMPERATURE = "temperature"
    TEMPERATURE_DIFFERENCE = "temperature_difference"
    VOLUME_COMPLIANCE = "volume_compliance"
    LINEAR_STIFFNESS = "linear_stiffness"
    ROTATIONAL_STIFFNESS = "rotational_stiffness"
    LINEAR_DAMPING = "linear_damping"
    CORNERING_STIFFNESS = "cornering_stiffness"
    ANGLE_PER_ACCELERATION = "angle_per_acceleration"
    MASS_MOMENT = "mass_moment"
    MOMENT_OF_INERTIA = "moment_of_inertia"
    DENSITY = "density"
    SPECIFIC_HEAT = "specific_heat"
    MASS_FLOW = "mass_flow"
    ANGLE_PER_LENGTH = "angle_per_length"
    SPECIFIC_ENERGY = "specific_energy"
    SPECIFIC_FUEL_CONSUMPTION = "specific_fuel_consumption"


_SI: dict[Dimension, str] = {
    Dimension.DIMENSIONLESS: "dimensionless",
    Dimension.LENGTH: "m",
    Dimension.AREA: "m**2",
    Dimension.VOLUME: "m**3",
    Dimension.MASS: "kg",
    Dimension.TIME: "s",
    Dimension.FREQUENCY: "Hz",
    Dimension.VELOCITY: "m/s",
    Dimension.ACCELERATION: "m/s**2",
    Dimension.FORCE: "N",
    Dimension.TORQUE: "N*m",
    Dimension.PRESSURE: "Pa",
    Dimension.ENERGY: "J",
    Dimension.POWER: "W",
    Dimension.ANGLE: "rad",
    Dimension.ANGULAR_VELOCITY: "rad/s",
    Dimension.TEMPERATURE: "K",
    Dimension.TEMPERATURE_DIFFERENCE: "delta_degC",
    Dimension.VOLUME_COMPLIANCE: "m**3/Pa",
    Dimension.LINEAR_STIFFNESS: "N/m",
    Dimension.ROTATIONAL_STIFFNESS: "N*m/rad",
    Dimension.LINEAR_DAMPING: "N*s/m",
    Dimension.CORNERING_STIFFNESS: "N/rad",
    Dimension.ANGLE_PER_ACCELERATION: "rad/(m/s**2)",
    Dimension.MASS_MOMENT: "kg*m",
    Dimension.MOMENT_OF_INERTIA: "kg*m**2",
    Dimension.DENSITY: "kg/m**3",
    Dimension.SPECIFIC_HEAT: "J/(kg*K)",
    Dimension.MASS_FLOW: "kg/s",
    Dimension.ANGLE_PER_LENGTH: "rad/m",
    Dimension.SPECIFIC_ENERGY: "J/kg",
    Dimension.SPECIFIC_FUEL_CONSUMPTION: "kg/J",
}

#: Gösterim birimi setleri. Hesap her zaman SI'dır; bunlar yalnızca arayüz ve rapor içindir.
DISPLAY_PRESETS: dict[str, dict[Dimension, str]] = {
    "si": dict(_SI),
    "fs_engineering": {
        **_SI,
        Dimension.LENGTH: "mm",
        Dimension.ANGLE: "deg",
        Dimension.PRESSURE: "bar",
        Dimension.ACCELERATION: "gn",
        Dimension.VELOCITY: "km/h",
        Dimension.LINEAR_STIFFNESS: "N/mm",
        Dimension.ROTATIONAL_STIFFNESS: "N*m/deg",
        Dimension.CORNERING_STIFFNESS: "N/deg",
        Dimension.ANGLE_PER_ACCELERATION: "deg/gn",
        Dimension.TEMPERATURE: "degC",
        Dimension.VOLUME_COMPLIANCE: "mm**3/bar",
        Dimension.ANGULAR_VELOCITY: "rpm",
        Dimension.POWER: "kW",
        Dimension.MASS_FLOW: "g/s",
        Dimension.ANGLE_PER_LENGTH: "deg/mm",
        Dimension.SPECIFIC_ENERGY: "MJ/kg",
        Dimension.SPECIFIC_FUEL_CONSUMPTION: "g/(kW*h)",
        Dimension.ENERGY: "kJ",
        Dimension.VOLUME: "cm**3",
    },
}


def si_unit(dimension: Dimension) -> str:
    """Boyutun SI birimi (Pint ifadesi)."""
    return _SI[dimension]


def _unit(expr: str) -> Any:
    try:
        return registry().Unit(expr)
    except (pint.UndefinedUnitError, pint.DimensionalityError, ValueError, AttributeError) as e:
        raise UnitError(f"Tanınmayan birim: {expr!r}") from e


def unit_matches(unit: str, dimension: Dimension) -> bool:
    """Birim, beklenen boyutla aynı fiziksel boyutta mı?"""
    u = _unit(unit)
    return bool(u.dimensionality == _unit(si_unit(dimension)).dimensionality)


def _convert(value: float, src: str, dst: str) -> float:
    ureg = registry()
    return float(ureg.Quantity(value, src).to(dst).magnitude)


def to_si(value: float | Sequence[float], unit: str, dimension: Dimension) -> float | list[float]:
    """Kullanıcı biriminden SI'a. Boyut uyuşmazsa ``UnitError``."""
    if not unit_matches(unit, dimension):
        raise UnitError(f"{unit!r} birimi {dimension.value} boyutunda değil (beklenen SI: {si_unit(dimension)})")
    dst = si_unit(dimension)
    if isinstance(value, (int, float)):
        return _convert(float(value), unit, dst)
    return [_convert(float(x), unit, dst) for x in value]


def from_si(value: float | Sequence[float], unit: str, dimension: Dimension) -> float | list[float]:
    """SI'dan gösterim birimine. Boyut uyuşmazsa ``UnitError``."""
    if not unit_matches(unit, dimension):
        raise UnitError(f"{unit!r} birimi {dimension.value} boyutunda değil (beklenen SI: {si_unit(dimension)})")
    src = si_unit(dimension)
    if isinstance(value, (int, float)):
        return _convert(float(value), src, unit)
    return [_convert(float(x), src, unit) for x in value]


_PRETTY = {
    "dimensionless": "",
    "percent": "%",
    "gn": "g",
    "deg/gn": "°/g",
    "deg": "°",
    "m/s**2": "m/s²",
    "kg*m": "kg·m",
    "N*m": "N·m",
    "N*m/deg": "N·m/°",
    "N/deg": "N/°",
    "cm**3": "cm³",
    "mm**3/bar": "mm³/bar",
    "kg*m**2": "kg·m²",
    "kg/m**3": "kg/m³",
    "J/(kg*K)": "J/(kg·K)",
    "g/(kW*h)": "g/kWh",
    "degC": "°C",
    "deg/mm": "°/mm",
}


def pretty_unit(unit: str) -> str:
    """Pint ifadesinin okunur yazımı (yalnız gösterim)."""
    return _PRETTY.get(unit, unit)
