"""Parametre tanımı ve parametre değeri.

Tanım (``ParameterDefinition``) neyin ölçüldüğünü söyler: kimlik, isim, fiziksel boyut, SI birimi, sınırlar.
Değer (``ParameterValue``) bir projedeki somut değeri taşır: SI değer, veri kaynağı, doğrulama durumu, revizyon.
"""

from __future__ import annotations

import math
import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..units import Dimension, si_unit

__all__ = [
    "DataSource",
    "Limits",
    "ParameterDefinition",
    "ParameterValue",
    "ScalarValue",
    "ValidationStatus",
    "ValueKind",
]

PARAM_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")


class DataSource(StrEnum):
    """Verinin nereden geldiği. Tahmini değer ölçülmüş gibi sunulmaz."""

    MEASURED = "measured"  # Ölçülmüş veri
    CALCULATED = "calculated"  # Hesaplanmış veri
    ESTIMATED = "estimated"  # Tahmini veri
    DESIGN_TARGET = "design_target"  # Tasarım hedefi
    IMPORTED = "imported"  # İçe aktarılmış veri
    PLACEHOLDER = "placeholder"  # Yer tutucu: gerçek veri yok, akışı denemek için konmuş; dayanan her sonuç geçici


class ValidationStatus(StrEnum):
    """Doğrulama seviyesi. Yapılmamış doğrulama yapılmış gibi gösterilmez."""

    UNVERIFIED = "unverified"  # DOĞRULANMAMIŞ
    REFERENCE_VERIFIED = "reference_verified"  # REFERANSLA DOĞRULANMIŞ
    INDEPENDENT_SOFTWARE_VERIFIED = "independent_software_verified"  # BAĞIMSIZ YAZILIMLA DOĞRULANMIŞ
    EXPERIMENTALLY_VERIFIED = "experimentally_verified"  # DENEYSEL OLARAK DOĞRULANMIŞ


class ValueKind(StrEnum):
    SCALAR = "scalar"
    VECTOR3 = "vector3"
    CHOICE = "choice"
    ASSET = "asset"  # projedeki bir dosyaya referans (ör. .tir lastik dosyası)


class Limits(BaseModel):
    """Fiziksel olarak kabul edilebilir aralık (SI). Dışındaki değer reddedilir.

    Modelin geçerlilik aralığı ayrıdır ve hesap modülünde tanımlanır; o aralığın dışı uyarı üretir.
    """

    model_config = ConfigDict(frozen=True)
    min: float | None = None
    max: float | None = None

    def contains(self, x: float) -> bool:
        return (self.min is None or x >= self.min) and (self.max is None or x <= self.max)


class ParameterDefinition(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    description: str
    dimension: Dimension
    kind: ValueKind = ValueKind.SCALAR
    display_unit: str | None = None
    limits: Limits = Limits()
    choices: tuple[str, ...] = ()
    asset_kinds: tuple[str, ...] = ()

    @field_validator("id")
    @classmethod
    def _id_format(cls, v: str) -> str:
        if not PARAM_ID.match(v):
            raise ValueError(f"Parametre kimliği 'grup.ad' biçiminde olmalı, küçük harf: {v!r}")
        return v

    @model_validator(mode="after")
    def _kind_consistency(self) -> ParameterDefinition:
        if self.kind == ValueKind.CHOICE and not self.choices:
            raise ValueError(f"{self.id}: seçimli parametrenin seçenekleri tanımlanmalı")
        if self.kind in (ValueKind.CHOICE, ValueKind.ASSET) and self.dimension != Dimension.DIMENSIONLESS:
            raise ValueError(f"{self.id}: seçim ve dosya parametreleri boyutsuz olmalı")
        return self

    @property
    def si_unit(self) -> str:
        return si_unit(self.dimension)


ScalarValue = Annotated[float, Field(allow_inf_nan=False)]


class ParameterValue(BaseModel):
    """Projede bir parametrenin değeri. ``value`` her zaman SI'dır."""

    model_config = ConfigDict(frozen=True)

    param_id: str
    value: ScalarValue | tuple[ScalarValue, ScalarValue, ScalarValue] | str
    source: DataSource
    validation: ValidationStatus = ValidationStatus.UNVERIFIED
    source_note: str = ""
    revision: int = Field(default=0, ge=0)
    entered_unit: str | None = None  # kullanıcının girdiği birim; yalnızca bilgi

    def scalar(self) -> float:
        if isinstance(self.value, (str, tuple)):
            raise TypeError(f"{self.param_id} skaler değil")
        return float(self.value)

    def check_against(self, d: ParameterDefinition) -> list[str]:
        """Tanıma göre hataları döndürür (boşsa geçerli)."""
        errs: list[str] = []
        if self.param_id != d.id:
            errs.append(f"kimlik uyuşmuyor: {self.param_id} ≠ {d.id}")
        v = self.value
        match d.kind:
            case ValueKind.SCALAR:
                if not isinstance(v, (int, float)):
                    errs.append(f"{d.id}: skaler değer bekleniyor")
                elif not math.isfinite(v):
                    errs.append(f"{d.id}: sonlu değer bekleniyor")
                elif not d.limits.contains(float(v)):
                    errs.append(f"{d.id}: {v} {d.si_unit} kabul aralığı dışında ({d.limits.min} … {d.limits.max})")
            case ValueKind.VECTOR3:
                if not isinstance(v, tuple) or len(v) != 3:
                    errs.append(f"{d.id}: 3 bileşenli vektör bekleniyor")
                elif not all(math.isfinite(x) for x in v):
                    errs.append(f"{d.id}: sonlu değerler bekleniyor")
                elif not all(d.limits.contains(float(x)) for x in v):
                    errs.append(f"{d.id}: {v} {d.si_unit} bileşenlerden biri kabul aralığı dışında")
            case ValueKind.CHOICE:
                if v not in d.choices:
                    errs.append(f"{d.id}: {v!r} geçerli bir seçenek değil ({', '.join(d.choices)})")
            case ValueKind.ASSET:
                if not isinstance(v, str) or not v:
                    errs.append(f"{d.id}: dosya kimliği bekleniyor")
        return errs


SourceLiteral = Literal["measured", "calculated", "estimated", "design_target", "imported", "placeholder"]
