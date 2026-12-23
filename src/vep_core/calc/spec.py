"""Hesap modülü standardı.

Her modül bir ``ModuleSpec`` beyan eder (kimlik, sürüm, girdi/çıktı şeması, birimler, denklemler, varsayımlar,
kaynaklar, yöntem, doğrulama durumu) ve saf bir ``compute`` fonksiyonu uygular. Modül SI float alır, SI float
döndürür; birim dönüşümü yapmaz, diske ya da arayüze dokunmaz.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..params import ValidationStatus, ValueKind
from ..units import Dimension, si_unit

__all__ = [
    "Assumption",
    "CalculationModule",
    "ComputeContext",
    "ComputeResult",
    "Diagnostic",
    "Equation",
    "ModuleSpec",
    "PortSpec",
    "Reference",
    "Severity",
    "Validity",
]

_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_MODULE_ID = re.compile(r"^[a-z][a-z0-9_]*$")


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class Diagnostic(BaseModel):
    model_config = ConfigDict(frozen=True)
    code: str
    severity: Severity
    message: str
    port: str | None = None


class Validity(BaseModel):
    """Modelin geçerlilik aralığı (SI). Dışında hesap yapılır ama uyarı üretilir."""

    model_config = ConfigDict(frozen=True)
    min: float | None = None
    max: float | None = None
    note: str = ""


class PortSpec(BaseModel):
    """Bir girdi ya da çıktı. Girdinin kimliği bir parametre kimliği veya başka modülün çıktı kimliğidir."""

    model_config = ConfigDict(frozen=True)
    id: str
    dimension: Dimension
    kind: ValueKind = ValueKind.SCALAR
    description: str = ""
    required: bool = True
    validity: Validity | None = None

    @property
    def unit(self) -> str:
        return si_unit(self.dimension)


class Equation(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    latex: str
    description: str
    references: tuple[str, ...] = ()


class Reference(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    citation: str
    location: str = ""


class Assumption(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    text: str


class ModuleSpec(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    version: str
    title: str
    description: str
    method: str
    inputs: tuple[PortSpec, ...]
    outputs: tuple[PortSpec, ...]
    equations: tuple[Equation, ...] = ()
    assumptions: tuple[Assumption, ...] = ()
    references: tuple[Reference, ...] = ()
    validation: ValidationStatus = ValidationStatus.UNVERIFIED
    validation_evidence: tuple[str, ...] = Field(default=(), description="Doğrulamanın neye karşı yapıldığı")

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not _MODULE_ID.match(v):
            raise ValueError(f"Modül kimliği küçük harf ve alt çizgi olmalı: {v!r}")
        return v

    @field_validator("version")
    @classmethod
    def _ver(cls, v: str) -> str:
        if not _SEMVER.match(v):
            raise ValueError(f"Modül sürümü MAJOR.MINOR.PATCH olmalı: {v!r}")
        return v

    def check(self) -> list[str]:
        """Beyanın kendi içinde tutarlılığı."""
        errs: list[str] = []
        ins = [p.id for p in self.inputs]
        outs = [p.id for p in self.outputs]
        if len(set(ins)) != len(ins):
            errs.append(f"{self.id}: tekrarlanan girdi")
        if len(set(outs)) != len(outs):
            errs.append(f"{self.id}: tekrarlanan çıktı")
        for o in outs:
            if not o.startswith(self.id + "."):
                errs.append(f"{self.id}: çıktı kimliği modül adıyla başlamalı: {o}")
        refs = {r.id for r in self.references}
        for e in self.equations:
            for r in e.references:
                if r not in refs:
                    errs.append(f"{self.id}: {e.id} denklemi tanımsız kaynağa atıf yapıyor: {r}")
        if self.validation != ValidationStatus.UNVERIFIED and not self.validation_evidence:
            errs.append(f"{self.id}: doğrulama durumu {self.validation} ama kanıt yazılmamış")
        return errs


class ComputeContext:
    """Modüle hesap sırasında verilen yardımcılar (ör. varlık dosyasının yolunu çözmek)."""

    def __init__(self, asset_resolver: Any = None) -> None:
        self._assets = asset_resolver

    def asset_path(self, asset_id: str) -> Any:
        if self._assets is None:
            raise LookupError("Bu çalıştırmada varlık çözücü yok")
        return self._assets(asset_id)


class ComputeResult(BaseModel):
    outputs: dict[str, float]
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    solver: dict[str, Any] = Field(default_factory=dict)


class CalculationModule(ABC):
    spec: ClassVar[ModuleSpec]

    @abstractmethod
    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        """Saf hesap: aynı girdi → aynı çıktı. Girdi ve çıktılar SI."""
