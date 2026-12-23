"""Yer tutucu değerler: gerçek veri gelene kadar hesap zincirini çalıştırmak için.

Yer tutucu bir değer ``DataSource.PLACEHOLDER`` kaynağıyla kaydedilir. Analiz motoru ona dayanan her modül çıktısını,
gereksinim değerlendirmesi de her sonucu "geçici" olarak işaretler (``placeholder_inputs``, ``provisional``). Var olan
bir değerin üzerine yazılmaz: yer tutucu yalnız eksik parametreyi doldurur.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

from ..params import DataSource
from .store import ProjectSession

__all__ = ["fill_placeholders", "load_placeholders"]


def load_placeholders(name_or_path: str | Path) -> dict[str, Any]:
    p = Path(name_or_path)
    if p.suffix == ".json" and p.exists():
        text = p.read_text(encoding="utf-8")
    else:
        text = (resources.files("vep_core") / "data" / "placeholders" / f"{name_or_path}.json").read_text(
            encoding="utf-8"
        )
    data: dict[str, Any] = json.loads(text)
    if data.get("schema") != "vep.placeholders/1":
        raise ValueError(f"{name_or_path}: yer tutucu dosyası değil")
    return data


def fill_placeholders(
    s: ProjectSession, name_or_path: str | Path, author: str, *, unlock: bool = False
) -> tuple[list[str], list[str]]:
    """Eksik parametreleri temel sette yer tutucuyla doldurur; (eklenenler, zaten olanlar) döndürür.

    Parametrenin gate'i kilitliyse ``LockedGateError``; ``unlock`` ile kilit (ve bağlıları) açılarak doldurulur.
    """
    data = load_placeholders(name_or_path)
    have = s.resolve()
    added = [pid for pid in data["values"] if pid not in have]
    kept = [pid for pid in data["values"] if pid in have]
    if added:
        with s.change(reason=f"Yer tutucu: {data['name']}", author=author, unlock=unlock) as cs:
            for pid in added:
                cs.set(pid, data["values"][pid], data.get("unit"), source=DataSource.PLACEHOLDER, note=data["note"])
    return added, kept
