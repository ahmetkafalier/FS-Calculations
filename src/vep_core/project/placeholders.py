"""Yer tutucu değerler: gerçek veri gelene kadar hesap zincirini çalıştırmak için.

Yer tutucu bir değer ``DataSource.PLACEHOLDER`` kaynağıyla kaydedilir. Analiz motoru ona dayanan her modül çıktısını,
gereksinim değerlendirmesi de her sonucu "geçici" olarak işaretler (``placeholder_inputs``, ``provisional``). Var olan
bir değerin üzerine yazılmaz: yer tutucu yalnız eksik parametreyi doldurur.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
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
    s: ProjectSession,
    name_or_path: str | Path | Sequence[str | Path],
    author: str,
    *,
    unlock: bool = False,
) -> tuple[list[str], list[str]]:
    """Eksik parametreleri temel sette yer tutucuyla doldurur; (eklenenler, zaten olanlar) döndürür.

    Birden çok set verilirse hepsi tek revizyonda doldurulur; aynı parametre iki sette varsa ilki geçerli.
    Parametrenin gate'i kilitliyse ``LockedGateError``; ``unlock`` ile kilit (ve bağlıları) açılarak doldurulur.
    """
    names = [name_or_path] if isinstance(name_or_path, (str, Path)) else list(name_or_path)
    sets = [load_placeholders(n) for n in names]
    have = s.resolve()
    entries: dict[str, tuple[Any, str | None, str]] = {}
    for d in sets:
        for pid, v in d["values"].items():
            entries.setdefault(pid, (v, d.get("unit"), d["note"]))
    added = [pid for pid in entries if pid not in have]
    kept = [pid for pid in entries if pid in have]
    if added:
        title = " + ".join(d["name"] for d in sets)
        with s.change(reason=f"Yer tutucu: {title}", author=author, unlock=unlock) as cs:
            for pid in added:
                v, unit, note = entries[pid]
                cs.set(pid, v, unit, source=DataSource.PLACEHOLDER, note=note)
    return added, kept
