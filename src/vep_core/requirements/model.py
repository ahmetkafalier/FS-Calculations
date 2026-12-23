"""Gereksinim modeli: tanım, sınır, sonuç.

Bir gereksinim, bir analiz kaydındaki çıktılar ve parametrelerden basit cebirle türetilen tek bir büyüklüğü bir veya
daha fazla sınırla karşılaştırır. Fiziksel hesap modüllerde yapılır; gereksinim ifadeleri yalnız oran, fark, en büyük
ya da mutlak değer gibi basit işlemler içerir (docs/GEREKSINIMLER.md).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from ..units import Dimension

__all__ = [
    "Basis",
    "Bound",
    "BoundResult",
    "Getter",
    "Requirement",
    "RequirementReport",
    "RequirementResult",
    "Status",
]

Getter = Callable[[str], float]


class Basis(StrEnum):
    """Sınırın dayanağı. Arayüz ve raporda gösterilir; mühendis sınırın ne kadar pazarlık edilebilir olduğunu bilir."""

    FS_RULE = "fs_rule"  # Formula Student kuralı; her sezon güncel kural kitabından doğrulanmalı
    DESIGN_TARGET = "design_target"  # takımın tasarım hedefi (parametre olarak projede)
    LITERATURE = "literature"  # kaynakta verilen değer ya da öneri
    RULE_OF_THUMB = "rule_of_thumb"  # başlangıç kuralı: sezgisel eşik, veriyle ayarlanmalı
    CONSISTENCY = "consistency"  # girdilerin kendi aralarında tutarlılığı


class Status(StrEnum):
    PASS = "pass"
    INFO = "info"
    WARN = "warn"
    FAIL = "fail"
    NOT_APPLICABLE = "not_applicable"
    NOT_EVALUATED = "not_evaluated"


_RANK = {Status.PASS: 0, Status.INFO: 1, Status.WARN: 2, Status.FAIL: 3}

Op = Literal["<=", ">=", "<", ">"]


@dataclass(frozen=True)
class Bound:
    """``quantity op limit`` sağlanmazsa ``severity``. ``limit``: SI sabit ya da parametre/çıktı kimliği.

    Etkin sınır = ``factor · limit + offset`` (SI).
    """

    op: Op
    limit: float | str
    severity: Status = Status.FAIL
    factor: float = 1.0
    offset: float = 0.0

    def __post_init__(self) -> None:
        if self.severity not in (Status.FAIL, Status.WARN, Status.INFO):
            raise ValueError("Sınır ihlali FAIL, WARN ya da INFO olmalı")

    def value(self, get: Getter) -> float:
        base = get(self.limit) if isinstance(self.limit, str) else self.limit
        return self.factor * base + self.offset

    def holds(self, q: float, lim: float) -> bool:
        if not (math.isfinite(q) and math.isfinite(lim)):
            return False  # tanımsız büyüklük sınırı sağlamaz
        return {"<=": q <= lim, ">=": q >= lim, "<": q < lim, ">": q > lim}[self.op]


@dataclass(frozen=True)
class Requirement:
    id: str
    gate: str  # Gate VD izlenebilirliği: V0…V9, S1…S3, A1…A2, P1…P3
    department: str
    title: str
    basis: Basis
    quantity: Callable[[Getter], float]
    uses: tuple[str, ...]
    bounds: tuple[Bound, ...]
    dimension: Dimension
    rationale: str = ""
    references: tuple[str, ...] = ()
    levers: tuple[str, ...] = ()  # büyüklüğü değiştiren başlıca parametreler
    related_gates: tuple[str, ...] = ()
    applies: Callable[[Getter], bool] | None = None
    applies_note: str = ""
    display_unit: str | None = None
    gatevd: str | None = None  # Gate VD kontrol başlığının başı (regresyon eşlemesi)
    version: str = "1.0.0"
    all_ids: tuple[str, ...] = field(init=False, default=())

    def __post_init__(self) -> None:
        ids = list(self.uses) + [b.limit for b in self.bounds if isinstance(b.limit, str)]
        object.__setattr__(self, "all_ids", tuple(dict.fromkeys(ids)))
        if not self.bounds:
            raise ValueError(f"{self.id}: en az bir sınır gerekli")


class BoundResult(BaseModel):
    op: str
    limit: float
    limit_source: str  # sabit ya da kimlik
    severity: Status
    holds: bool
    margin: float  # pozitif = sınırın güvenli tarafında, SI
    display_limit: float | None = None
    display_margin: float | None = None


class RequirementResult(BaseModel):
    id: str
    version: str
    gate: str
    department: str
    title: str
    basis: Basis
    status: Status
    value: float | None = None
    dimension: str
    display_value: float | None = None
    unit_label: str = ""
    bounds: list[BoundResult] = Field(default_factory=list)
    message: str = ""
    levers: list[str] = Field(default_factory=list)
    related_gates: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    provisional: list[str] = Field(
        default_factory=list, description="Sonucun dayandığı yer tutucu parametreler; boş değilse sonuç geçicidir"
    )


class RequirementReport(BaseModel):
    schema_: str = Field(default="vep.requirements/1", alias="schema")
    analysis_id: str
    project_id: str
    scenario: str
    project_revision: int
    parameter_set_hash: str
    counts: dict[str, int]
    results: list[RequirementResult]
    model_config = {"populate_by_name": True}

    def by_id(self, rid: str) -> RequirementResult:
        for r in self.results:
            if r.id == rid:
                return r
        raise KeyError(rid)


def worst(statuses: list[Status]) -> Status:
    return max(statuses, key=lambda s: _RANK[s], default=Status.PASS)
