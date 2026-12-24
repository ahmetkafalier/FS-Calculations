"""Proje veri modeli (şema sürümü ``vep.project/1``).

Diskte proje bir klasördür::

    <proje>/
      project.json        meta veri, temel parametre seti, varlıklar, senaryolar, ham içe aktarım
      revisions/0001.json her değişiklik ve sebebi (git ile okunabilir)
      runs/<analiz>.json  analiz ve modül çalıştırma kayıtları
      assets/...          lastik dosyaları vb.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..params import ParameterValue

__all__ = [
    "PROJECT_SCHEMA",
    "AssetRef",
    "LockChange",
    "ParameterChange",
    "Project",
    "Revision",
    "Scenario",
    "VehicleInfo",
    "utcnow",
]

PROJECT_SCHEMA = "vep.project/1"


def utcnow() -> datetime:
    return datetime.now(UTC)


class VehicleInfo(BaseModel):
    name: str
    team: str = ""
    season: str = ""
    class_: str = Field(default="", alias="class", description="Örn. CV (içten yanmalı), EV")
    model_config = ConfigDict(populate_by_name=True)


class AssetRef(BaseModel):
    """Projeye ait bir dosya. ``sha256`` dosyanın değişmediğini doğrulamak içindir."""

    model_config = ConfigDict(frozen=True)
    id: str
    kind: str  # 'tir', ...
    path: str  # proje klasörüne göre
    sha256: str
    description: str = ""
    source_note: str = ""


class Scenario(BaseModel):
    """Temel parametre setine göre farkları tutan senaryo."""

    id: str
    name: str
    description: str = ""
    overrides: dict[str, ParameterValue] = Field(default_factory=dict)


class ParameterChange(BaseModel):
    model_config = ConfigDict(frozen=True)
    param_id: str
    before: ParameterValue | None
    after: ParameterValue | None


class LockChange(BaseModel):
    """Gate kilidinin değişmesi (K-017). ``locked`` yeni durum."""

    model_config = ConfigDict(frozen=True)
    gate: str
    locked: bool


class MechanismChange(BaseModel):
    """Bir mekanizma tanımının değişimi (K-023); ``after`` None ise silindi (şablona dönüldü)."""

    model_config = ConfigDict(frozen=True)
    mechanism_id: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class Revision(BaseModel):
    """Bir veya birden çok parametre ya da gate kilidi değişikliği. Sebep zorunludur."""

    model_config = ConfigDict(frozen=True)
    number: int = Field(ge=1)
    timestamp: datetime
    author: str
    reason: str
    scope: str  # 'base' ya da senaryo kimliği
    changes: tuple[ParameterChange, ...]
    lock_changes: tuple[LockChange, ...] = ()
    mechanism_changes: tuple[MechanismChange, ...] = ()

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        if len(v.strip()) < 3:
            raise ValueError("Her değişikliğin sebebi yazılmalı")
        return v.strip()


class Project(BaseModel):
    schema_: Literal["vep.project/1"] = Field(default="vep.project/1", alias="schema")
    id: str
    name: str
    vehicle: VehicleInfo
    created_at: datetime
    updated_at: datetime
    revision: int = Field(default=0, ge=0, description="Son revizyon numarası")
    parameters: dict[str, ParameterValue] = Field(default_factory=dict)
    assets: dict[str, AssetRef] = Field(default_factory=dict)
    mechanisms: dict[str, dict[str, Any]] = Field(
        default_factory=dict, description="Kaydedilmiş mekanizma tanımları (vep.mechanism/1), kimlikle (K-023)"
    )
    scenarios: dict[str, Scenario] = Field(default_factory=dict)
    locks: dict[str, list[str]] = Field(
        default_factory=dict, description="Kapsam ('base' ya da senaryo) → kilitli gate'ler, gate sırasıyla (K-017)"
    )
    imported_raw: dict[str, Any] = Field(
        default_factory=dict, description="Katalogda karşılığı olmayan içe aktarılmış veri; kaybolmasın diye saklanır"
    )
    model_config = ConfigDict(populate_by_name=True)
