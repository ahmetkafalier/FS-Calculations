"""Çalışma alanında proje yönetimi: oluşturma, Gate VD içe aktarma, lastik dosyası, yer tutucu setleri.

Arayüz ve API bunları çağırır; komut satırının yaptığı işlerin aynısı, dosya yolu yerine içerikle.
Bütün yollar çalışma alanının içinde kalır; klasör adı proje adından üretilir.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from importlib import resources
from pathlib import Path
from typing import Any

from ..params import DataSource
from ..tire.tir import TirParseError, parse_tir
from .importers import import_gatevd
from .model import VehicleInfo
from .store import ProjectError, ProjectSession

__all__ = [
    "add_tire",
    "builtin_tires",
    "create_project",
    "import_gatevd_into",
    "placeholder_sets",
    "project_folder",
]

_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def slug(name: str, fallback: str = "proje") -> str:
    out = "".join(ch if ch.isalnum() else "_" for ch in name.translate(_TR).lower())
    return "_".join(p for p in out.split("_") if p)[:40] or fallback


def project_folder(root: Path, name: str, folder: str | None = None) -> Path:
    """Çalışma alanında boş bir klasör; ad çakışırsa sonuna sayı eklenir."""
    base = slug(folder or name)
    path, n = root / base, 2
    while path.exists():
        path, n = root / f"{base}_{n}", n + 1
    return path


def create_project(root: Path, name: str, vehicle: VehicleInfo, folder: str | None = None) -> ProjectSession:
    """Boş proje: parametre yok, revizyon 0. Modüller girilen veriye göre çalışır, eksik girdiyi raporlar."""
    if not name.strip():
        raise ProjectError("Proje adı boş olamaz")
    return ProjectSession.create(project_folder(root, name, folder), name.strip(), vehicle)


def builtin_tires() -> list[dict[str, str]]:
    """Paketle gelen .tir dosyaları."""
    d = resources.files("vep_core") / "data" / "tires"
    out = []
    for f in sorted(d.iterdir(), key=lambda x: x.name):
        if f.name.endswith(".tir"):
            out.append({"name": f.name, "description": _tir_title(f.read_bytes().decode("utf-8", "replace"))})
    return out


def _tir_title(text: str) -> str:
    """Başlık yorumlarından okunur bir ad: üretici, lastik, ölçüm zemini (yoksa FILE_NAME)."""
    info: dict[str, str] = {}
    for line in text.splitlines()[:60]:
        s = line.strip()
        if not s.startswith("!") or ":" not in s:
            continue
        key, _, val = s.lstrip("! ").partition(":")
        key, val = key.strip(), val.strip()
        if key == "COMMENT":
            for k in ("Manufacturer", "Tire", "Road surface"):
                if val.startswith(k):
                    info[k] = val[len(k) :].strip()
        elif key in ("FILE_NAME", "TIRE_VERSION"):
            info[key] = val
    bits = [info.get("Manufacturer", ""), info.get("Tire", ""), info.get("FILE_NAME", "")]
    out = " ".join(b for b in bits if b)
    if info.get("Road surface"):
        out += f" · zemin: {info['Road surface']}"
    return out[:120]


def _materialize_tire(name: str | None, text: str | None, builtin: str | None, tmp: Path) -> Path:
    """Yüklenen ya da paketteki .tir dosyasını geçici klasöre yazar ve ayrıştırarak doğrular."""
    if builtin:
        src = resources.files("vep_core") / "data" / "tires" / builtin
        if not builtin.endswith(".tir") or "/" in builtin or not src.is_file():
            raise ProjectError(f"Paketteki lastik dosyası yok: {builtin}")
        name, text = builtin, src.read_text(encoding="utf-8")
    if not name or text is None:
        raise ProjectError("Lastik dosyası adı ve içeriği gerekli")
    fname = Path(name).name
    if not fname.lower().endswith(".tir"):
        raise ProjectError("Lastik dosyası .tir uzantılı olmalı")
    path = tmp / fname
    path.write_text(text, encoding="utf-8")
    try:
        parse_tir(path)
    except (TirParseError, OSError, ValueError) as e:
        raise ProjectError(f"{fname} MF 6.1 .tir dosyası olarak okunamadı: {e}") from e
    return path


def add_tire(
    s: ProjectSession,
    author: str,
    *,
    name: str | None = None,
    text: str | None = None,
    builtin: str | None = None,
    assign: bool = True,
    unlock: bool = False,
) -> dict[str, Any]:
    """Projeye .tir ekler; ``assign`` ise ``tire.model_file`` bu dosyaya bağlanır (revizyonla)."""
    with tempfile.TemporaryDirectory() as td:
        path = _materialize_tire(name, text, builtin, Path(td))
        same = [a for a in s.project.assets.values() if a.kind == "tir" and Path(a.path).name == path.name]
        if same:
            ref = same[0]
        else:
            ref = s.add_asset(
                path, "tir", description="MF 6.1 lastik modeli", source_note=f"Arayüzden yüklendi: {author}"
            )
    rev = None
    if assign:
        with s.change(reason=f"Lastik modeli dosyası: {path.name}", author=author, unlock=unlock) as cs:
            cs.set(
                "tire.model_file", ref.id, source=DataSource.MEASURED, note=f"{path.name} (sha256 {ref.sha256[:12]})"
            )
        rev = s.project.revision
    return {"asset": ref.model_dump(mode="json"), "revision": rev}


def import_gatevd_into(
    root: Path,
    data: dict[str, Any],
    name: str,
    author: str,
    *,
    folder: str | None = None,
    tire_name: str | None = None,
    tire_text: str | None = None,
    tire_builtin: str | None = None,
) -> tuple[ProjectSession, dict[str, Any]]:
    """Gate VD proje JSON'undan yeni proje (``vep import-gatevd`` ile aynı)."""
    if not isinstance(data, dict):
        raise ProjectError("Gate VD dosyası JSON nesnesi değil")
    dest = project_folder(root, name, folder)
    with tempfile.TemporaryDirectory() as td:
        tire = None
        if tire_builtin or tire_text is not None:
            tire = _materialize_tire(tire_name, tire_text, tire_builtin, Path(td))
        try:
            s, rep = import_gatevd(data, dest, name=name, author=author, tire_file=tire)
        except ProjectError:
            shutil.rmtree(dest, ignore_errors=True)  # klasör bu çağrıda oluşturuldu; yarım proje kalmasın
            raise
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as e:
            shutil.rmtree(dest, ignore_errors=True)
            raise ProjectError(f"Gate VD dosyası okunamadı: {e}") from e
    return s, {"mapped": len(rep.mapped), "unmapped": len(rep.unmapped), "warnings": rep.warnings}


def placeholder_sets() -> list[dict[str, Any]]:
    from .placeholders import load_placeholders

    d = resources.files("vep_core") / "data" / "placeholders"
    out = []
    for f in sorted(d.iterdir(), key=lambda x: x.name):
        if f.name.endswith(".json"):
            p = load_placeholders(f.name.removesuffix(".json"))
            out.append(
                {"id": f.name.removesuffix(".json"), "name": p["name"], "note": p["note"], "params": list(p["values"])}
            )
    return out
