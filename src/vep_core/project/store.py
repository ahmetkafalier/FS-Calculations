"""Proje klasörünü okuma/yazma ve değişiklik kaydıyla düzenleme.

Bütün değişiklikler ``ProjectSession.change(reason=...)`` üzerinden yapılır: her çağrı tek bir revizyon dosyası
üretir, değişikliğin sebebi zorunludur ve parametreler kataloğa göre doğrulanmadan hiçbir şey diske yazılmaz.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..params import CATALOG, Catalog, DataSource, ParameterValue, ValidationStatus, ValueKind
from ..units import to_si
from .model import AssetRef, ParameterChange, Project, Revision, Scenario, VehicleInfo, utcnow

__all__ = ["ChangeSet", "ProjectError", "ProjectSession", "ResolvedParameters", "parameter_set_hash", "sha256_file"]


class ProjectError(Exception):
    pass


ResolvedParameters = Mapping[str, ParameterValue]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def parameter_set_hash(params: ResolvedParameters) -> str:
    """Parametre setinin içerik özeti: aynı değerler ve kaynaklar → aynı hash."""
    data = {k: [list(v.value) if isinstance(v.value, tuple) else v.value, v.source.value] for k, v in params.items()}
    return hashlib.sha256(_canonical(data).encode()).hexdigest()


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class ChangeSet:
    """Bir revizyonda toplanacak değişiklikler. Doğrudan oluşturulmaz; ``ProjectSession.change`` kullanılır."""

    def __init__(self, session: ProjectSession, scope: str) -> None:
        self._s = session
        self._scope = scope
        self._pending: dict[str, ParameterValue | None] = {}

    def set(
        self,
        param_id: str,
        value: float | Sequence[float] | str,
        unit: str | None = None,
        *,
        source: DataSource,
        validation: ValidationStatus = ValidationStatus.UNVERIFIED,
        note: str = "",
    ) -> ParameterValue:
        d = self._s.catalog.get(param_id)
        v: float | tuple[float, float, float] | str
        if d.kind == ValueKind.SCALAR:
            if isinstance(value, str) or not isinstance(value, (int, float)):
                raise ProjectError(f"{param_id}: skaler değer bekleniyor")
            conv_s = to_si(float(value), unit, d.dimension) if unit else float(value)
            assert isinstance(conv_s, float)
            v = conv_s
        elif d.kind == ValueKind.VECTOR3:
            if isinstance(value, (str, int, float)) or len(value) != 3:
                raise ProjectError(f"{param_id}: 3 bileşenli vektör bekleniyor")
            conv = to_si(list(value), unit, d.dimension) if unit else [float(x) for x in value]
            assert isinstance(conv, list)
            v = (conv[0], conv[1], conv[2])
        else:
            if not isinstance(value, str):
                raise ProjectError(f"{param_id}: metin değer bekleniyor")
            v = value
            if d.kind == ValueKind.ASSET:
                a = self._s.project.assets.get(value)
                if a is None:
                    raise ProjectError(f"{param_id}: projede '{value}' kimlikli dosya yok")
                if d.asset_kinds and a.kind not in d.asset_kinds:
                    raise ProjectError(f"{param_id}: '{a.kind}' türü kabul edilmiyor ({', '.join(d.asset_kinds)})")
        pv = ParameterValue(
            param_id=param_id, value=v, source=source, validation=validation, source_note=note, entered_unit=unit
        )
        errs = pv.check_against(d)
        if errs:
            raise ProjectError("; ".join(errs))
        self._pending[param_id] = pv
        return pv

    def remove(self, param_id: str) -> None:
        self._s.catalog.get(param_id)
        self._pending[param_id] = None


class ProjectSession:
    """Açık bir proje klasörü."""

    def __init__(self, folder: Path, project: Project, catalog: Catalog = CATALOG) -> None:
        self.folder = folder
        self.project = project
        self.catalog = catalog

    # ------------------------------------------------------------------ oluşturma / açma
    @classmethod
    def create(cls, folder: Path, name: str, vehicle: VehicleInfo, catalog: Catalog = CATALOG) -> ProjectSession:
        folder = Path(folder)
        if folder.exists() and any(folder.iterdir()):
            raise ProjectError(f"Klasör boş değil: {folder}")
        now = utcnow()
        p = Project(id=str(uuid.uuid4()), name=name, vehicle=vehicle, created_at=now, updated_at=now)
        s = cls(folder, p, catalog)
        s.save()
        return s

    @classmethod
    def open(cls, folder: Path, catalog: Catalog = CATALOG) -> ProjectSession:
        folder = Path(folder)
        f = folder / "project.json"
        if not f.exists():
            raise ProjectError(f"Proje dosyası yok: {f}")
        p = Project.model_validate_json(f.read_text(encoding="utf-8"))
        s = cls(folder, p, catalog)
        problems = s.verify()
        if problems:
            raise ProjectError("Proje doğrulanamadı:\n- " + "\n- ".join(problems))
        return s

    def save(self) -> None:
        _write_json(self.folder / "project.json", self.project.model_dump(mode="json", by_alias=True))

    def verify(self) -> list[str]:
        """Katalog, varlık dosyaları ve revizyon zinciri tutarlı mı?"""
        out: list[str] = []
        for v in self.project.parameters.values():
            out += self.catalog.validate(v)
        for sc in self.project.scenarios.values():
            for v in sc.overrides.values():
                out += [f"[{sc.id}] {e}" for e in self.catalog.validate(v)]
        for a in self.project.assets.values():
            path = self.folder / a.path
            if not path.exists():
                out.append(f"Dosya eksik: {a.path}")
            elif sha256_file(path) != a.sha256:
                out.append(f"Dosya değişmiş (sha256 uyuşmuyor): {a.path}")
        nums = [r.number for r in self.revisions()]
        if nums != list(range(1, len(nums) + 1)) or (nums and nums[-1] != self.project.revision):
            out.append(f"Revizyon zinciri bozuk: {nums} / proje revizyonu {self.project.revision}")
        return out

    # ------------------------------------------------------------------ varlıklar
    def add_asset(self, src: Path, kind: str, *, description: str = "", source_note: str = "") -> AssetRef:
        src = Path(src)
        rel = Path("assets") / kind / src.name
        dst = self.folder / rel
        if dst.exists():
            raise ProjectError(f"Aynı adda dosya var: {rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        aid = f"{kind}-{src.stem}".lower()
        ref = AssetRef(
            id=aid,
            kind=kind,
            path=rel.as_posix(),
            sha256=sha256_file(dst),
            description=description,
            source_note=source_note,
        )
        self.project.assets[aid] = ref
        self.save()
        return ref

    def asset_path(self, asset_id: str) -> Path:
        a = self.project.assets.get(asset_id)
        if a is None:
            raise ProjectError(f"Varlık yok: {asset_id}")
        return self.folder / a.path

    # ------------------------------------------------------------------ senaryolar
    def add_scenario(self, sid: str, name: str, description: str = "") -> Scenario:
        if sid in self.project.scenarios or sid == "base":
            raise ProjectError(f"Senaryo zaten var: {sid}")
        sc = Scenario(id=sid, name=name, description=description)
        self.project.scenarios[sid] = sc
        self.save()
        return sc

    def resolve(self, scenario: str | None = None) -> dict[str, ParameterValue]:
        """Temel set + senaryo farkları."""
        out = dict(self.project.parameters)
        if scenario and scenario != "base":
            sc = self.project.scenarios.get(scenario)
            if sc is None:
                raise ProjectError(f"Senaryo yok: {scenario}")
            out.update(sc.overrides)
        return out

    # ------------------------------------------------------------------ değişiklik ve revizyon
    @contextmanager
    def change(self, reason: str, author: str, scope: str = "base") -> Iterator[ChangeSet]:
        if scope != "base" and scope not in self.project.scenarios:
            raise ProjectError(f"Senaryo yok: {scope}")
        cs = ChangeSet(self, scope)
        yield cs
        if not cs._pending:
            return
        target = self.project.parameters if scope == "base" else self.project.scenarios[scope].overrides
        number = self.project.revision + 1
        changes: list[ParameterChange] = []
        for pid, new in cs._pending.items():
            before = target.get(pid)
            after = new.model_copy(update={"revision": number}) if new is not None else None
            if (
                before is not None
                and after is not None
                and before.model_dump(exclude={"revision"}) == after.model_dump(exclude={"revision"})
            ):
                continue
            changes.append(ParameterChange(param_id=pid, before=before, after=after))
        if not changes:
            return
        rev = Revision(
            number=number, timestamp=utcnow(), author=author, reason=reason, scope=scope, changes=tuple(changes)
        )
        for ch in changes:
            if ch.after is None:
                target.pop(ch.param_id, None)
            else:
                target[ch.param_id] = ch.after
        self.project.revision = number
        self.project.updated_at = rev.timestamp
        _write_json(self.folder / "revisions" / f"{number:04d}.json", rev.model_dump(mode="json"))
        self.save()

    def revisions(self) -> list[Revision]:
        d = self.folder / "revisions"
        if not d.exists():
            return []
        return [Revision.model_validate_json(f.read_text(encoding="utf-8")) for f in sorted(d.glob("*.json"))]
