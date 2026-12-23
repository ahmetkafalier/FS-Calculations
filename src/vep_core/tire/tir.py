"""TYDEX/ADAMS .tir lastik özellik dosyası okuyucusu (MF-Tyre biçimi)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["TirFile", "TirParseError", "parse_tir"]


class TirParseError(ValueError):
    pass


_LINE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$")
_SECTION = re.compile(r"^\s*\[([A-Z_0-9]+)\]\s*$")


@dataclass
class TirFile:
    path: Path | None
    sections: dict[str, dict[str, float | str]] = field(default_factory=dict)
    comments: list[str] = field(default_factory=list)

    def get(self, key: str, default: float | None = None) -> float:
        for sec in self.sections.values():
            if key in sec:
                v = sec[key]
                if isinstance(v, str):
                    raise TirParseError(f"{key} sayısal değil: {v!r}")
                return v
        if default is None:
            raise KeyError(key)
        return default

    def text(self, key: str) -> str | None:
        for sec in self.sections.values():
            v = sec.get(key)
            if isinstance(v, str):
                return v
        return None


def parse_tir(path: Path | str) -> TirFile:
    p = Path(path)
    out = TirFile(path=p)
    section = ""
    for n, raw in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("$"):
            continue
        if line.startswith("!"):
            out.comments.append(line[1:].strip())
            continue
        m = _SECTION.match(line)
        if m:
            section = m.group(1)
            out.sections.setdefault(section, {})
            continue
        m = _LINE.match(line)
        if not m:
            raise TirParseError(f"{p.name}:{n}: okunamayan satır: {raw!r}")
        key, rest = m.group(1), m.group(2)
        rest = rest.split("$", 1)[0].strip()  # satır sonu açıklaması
        if rest.startswith("'"):
            end = rest.find("'", 1)
            if end < 0:
                raise TirParseError(f"{p.name}:{n}: kapanmayan tırnak")
            val: float | str = rest[1:end]
        else:
            try:
                val = float(rest)
            except ValueError:
                raise TirParseError(f"{p.name}:{n}: sayı bekleniyor: {rest!r}") from None
        sec = out.sections.setdefault(section, {})
        if key in sec and key not in ("PROPERTY_FILE_FORMAT",):
            raise TirParseError(f"{p.name}:{n}: {key} [{section}] içinde iki kez var")
        sec[key] = val
    return out
