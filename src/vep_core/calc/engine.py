"""Bağımlılık grafiği, analiz çalıştırıcı ve çalıştırma kayıtları.

- Grafik: her çıktı tek bir modül tarafından üretilir. Bir modülün girdisi ya katalogdaki bir parametre ya da başka
  bir modülün çıktısıdır. Döngü veya çözülemeyen girdi kurulum sırasında hata verir.
- Çalıştırıcı: modülleri topolojik sırada çalıştırır. Eksik zorunlu girdi sessizce doldurulmaz: modül FAILED,
  ona bağlı modüller BLOCKED olur. Geçerlilik aralığı dışı girdiler uyarı üretir.
- Önbellek: (modül, sürüm, girdi özeti) aynıysa önceki sonuç yeniden kullanılır ve kayıtta belirtilir.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
import uuid
from collections import OrderedDict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..params import CATALOG, Catalog, DataSource, ParameterValue, ValidationStatus, ValueKind
from ..project.model import utcnow
from .spec import CalculationModule, ComputeContext, Diagnostic, PortSpec, Severity

__all__ = ["AnalysisRecord", "Engine", "GraphError", "InputRecord", "ModuleRun", "RunStatus"]


class GraphError(Exception):
    pass


class RunStatus(StrEnum):
    SUCCESS = "success"
    WARNING = "warning"  # sonuç var, ama uyarı (ör. geçerlilik aralığı dışı)
    FAILED = "failed"
    BLOCKED = "blocked"  # bağımlı olduğu modül başarısız


class InputRecord(BaseModel):
    id: str
    value: float | list[float] | str
    unit: str
    origin: str  # 'parameter' ya da üreten modül kimliği
    source: DataSource  # parametre için veri kaynağı; modül çıktısı için 'calculated'
    validation: ValidationStatus


class ModuleRun(BaseModel):
    run_id: str
    module_id: str
    module_version: str
    status: RunStatus
    input_hash: str
    inputs: list[InputRecord]
    outputs: dict[str, float] = Field(default_factory=dict)
    output_units: dict[str, str] = Field(default_factory=dict)
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    equations: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    solver: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationStatus = ValidationStatus.UNVERIFIED
    input_sources: dict[str, int] = Field(default_factory=dict, description="Girdilerin veri kaynağı sayımı")
    placeholder_inputs: list[str] = Field(
        default_factory=list, description="Doğrudan ya da üst modüller üzerinden dayandığı yer tutucu parametreler"
    )
    cached_from: str | None = None
    started_at: datetime
    duration_ms: float


class AnalysisRecord(BaseModel):
    schema_: str = Field(default="vep.analysis/1", alias="schema")
    analysis_id: str
    project_id: str
    scenario: str
    project_revision: int
    parameter_set_hash: str
    created_at: datetime
    status: RunStatus
    runs: list[ModuleRun]
    model_config = {"populate_by_name": True}

    def output(self, oid: str) -> float:
        for r in self.runs:
            if oid in r.outputs:
                return r.outputs[oid]
        raise KeyError(oid)

    def save(self, folder: Path) -> Path:
        path = Path(folder) / "runs" / f"{self.created_at:%Y%m%dT%H%M%S}_{self.analysis_id[:8]}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2, by_alias=True), encoding="utf-8")
        return path


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


class Engine:
    def __init__(self, modules: Iterable[CalculationModule], catalog: Catalog = CATALOG) -> None:
        self.catalog = catalog
        self.modules: dict[str, CalculationModule] = {}
        self.producer: dict[str, str] = {}
        self.output_spec: dict[str, PortSpec] = {}
        for m in modules:
            s = m.spec
            errs = s.check()
            if errs:
                raise GraphError("; ".join(errs))
            if s.id in self.modules:
                raise GraphError(f"Modül iki kez eklendi: {s.id}")
            self.modules[s.id] = m
            for o in s.outputs:
                if o.id in self.producer:
                    raise GraphError(f"{o.id} iki modül tarafından üretiliyor: {self.producer[o.id]}, {s.id}")
                self.producer[o.id] = s.id
                self.output_spec[o.id] = o
        self.deps: dict[str, set[str]] = {}
        for mid, m in self.modules.items():
            d: set[str] = set()
            for i in m.spec.inputs:
                if i.id in self.producer:
                    if self.output_spec[i.id].dimension != i.dimension:
                        raise GraphError(f"{mid}: {i.id} boyutu üreticiyle uyuşmuyor")
                    d.add(self.producer[i.id])
                elif i.id in catalog:
                    pd = catalog.get(i.id)
                    if pd.dimension != i.dimension or pd.kind != i.kind:
                        raise GraphError(
                            f"{mid}: {i.id} boyutu/türü katalogla uyuşmuyor "
                            f"({i.dimension}/{i.kind} ≠ {pd.dimension}/{pd.kind})"
                        )
                else:
                    raise GraphError(f"{mid}: {i.id} ne parametre ne de bir modül çıktısı")
            self.deps[mid] = d
        self.order = self._toposort()
        self._cache: OrderedDict[tuple[str, str, str], ModuleRun] = OrderedDict()
        self.cache_size = 4096  # taramalar çok giriş üretir; en eski kullanılan atılır

    def _toposort(self) -> list[str]:
        indeg = {m: len(d) for m, d in self.deps.items()}
        users: dict[str, list[str]] = {m: [] for m in self.deps}
        for m, d in self.deps.items():
            for x in d:
                users[x].append(m)
        ready = sorted(m for m, k in indeg.items() if k == 0)
        out: list[str] = []
        while ready:
            m = ready.pop(0)
            out.append(m)
            for u in sorted(users[m]):
                indeg[u] -= 1
                if indeg[u] == 0:
                    ready.append(u)
        if len(out) != len(self.deps):
            cyc = sorted(m for m, k in indeg.items() if k > 0)
            raise GraphError(f"Bağımlılık döngüsü: {', '.join(cyc)}")
        return out

    def downstream(self, changed: Iterable[str]) -> list[str]:
        """Değişen parametre veya çıktılardan etkilenen modüller (topolojik sırada)."""
        hit: set[str] = set()
        ch = set(changed)
        for mid in self.order:
            m = self.modules[mid]
            if any(i.id in ch for i in m.spec.inputs) or self.deps[mid] & hit:
                hit.add(mid)
        return [m for m in self.order if m in hit]

    def upstream(self, targets: Sequence[str]) -> list[str]:
        need: set[str] = set()
        stack = list(targets)
        while stack:
            m = stack.pop()
            if m in need:
                continue
            if m not in self.modules:
                raise GraphError(f"Bilinmeyen modül: {m}")
            need.add(m)
            stack += list(self.deps[m])
        return [m for m in self.order if m in need]

    # ------------------------------------------------------------------ çalıştırma
    def run(
        self,
        params: Mapping[str, ParameterValue],
        *,
        project_id: str = "",
        scenario: str = "base",
        project_revision: int = 0,
        parameter_set_hash: str = "",
        modules: Sequence[str] | None = None,
        asset_resolver: Any = None,
        use_cache: bool = True,
    ) -> AnalysisRecord:
        ctx = ComputeContext(asset_resolver)
        todo = self.upstream(modules) if modules else list(self.order)
        produced: dict[str, float] = {}
        status_of: dict[str, RunStatus] = {}
        placeholders_of: dict[str, set[str]] = {}
        runs: list[ModuleRun] = []
        for mid in todo:
            m = self.modules[mid]
            s = m.spec
            t0 = time.perf_counter()
            started = utcnow()
            diags: list[Diagnostic] = []
            inputs: dict[str, Any] = {}
            recs: list[InputRecord] = []
            blocked = [d for d in self.deps[mid] if status_of.get(d) in (RunStatus.FAILED, RunStatus.BLOCKED)]
            for p in s.inputs:
                if p.id in self.producer:
                    if p.id in produced:
                        inputs[p.id] = produced[p.id]
                        recs.append(
                            InputRecord(
                                id=p.id,
                                value=produced[p.id],
                                unit=p.unit,
                                origin=self.producer[p.id],
                                source=DataSource.CALCULATED,
                                validation=self.modules[self.producer[p.id]].spec.validation,
                            )
                        )
                    continue
                pv = params.get(p.id)
                if pv is None:
                    if p.required:
                        diags.append(
                            Diagnostic(
                                code="missing_input",
                                severity=Severity.ERROR,
                                port=p.id,
                                message=f"Zorunlu girdi eksik: {p.id} ({self.catalog.get(p.id).name})",
                            )
                        )
                    continue
                errs = self.catalog.validate(pv)
                if errs:
                    diags += [
                        Diagnostic(code="invalid_input", severity=Severity.ERROR, port=p.id, message=e) for e in errs
                    ]
                    continue
                val = pv.value if not isinstance(pv.value, tuple) else list(pv.value)
                inputs[p.id] = val
                recs.append(
                    InputRecord(
                        id=p.id,
                        value=val,
                        unit=p.unit if p.kind == ValueKind.SCALAR else "-",
                        origin="parameter",
                        source=pv.source,
                        validation=pv.validation,
                    )
                )
            for p in s.inputs:  # geçerlilik aralığı
                if p.validity and p.id in inputs and isinstance(inputs[p.id], (int, float)):
                    x = float(inputs[p.id])
                    v = p.validity
                    if (v.min is not None and x < v.min) or (v.max is not None and x > v.max):
                        diags.append(
                            Diagnostic(
                                code="out_of_validity",
                                severity=Severity.WARNING,
                                port=p.id,
                                message=f"{p.id} = {x:.6g} {p.unit}, modelin geçerlilik aralığı "
                                f"dışında ({v.min} … {v.max}). {v.note}".strip(),
                            )
                        )
            ihash = _hash({"m": mid, "v": s.version, "i": {k: inputs[k] for k in sorted(inputs)}})
            src_count: dict[str, int] = {}
            ph: set[str] = set()
            for r in recs:
                src_count[r.source.value] = src_count.get(r.source.value, 0) + 1
                if r.origin == "parameter" and r.source == DataSource.PLACEHOLDER:
                    ph.add(r.id)
                elif r.origin in placeholders_of:
                    ph |= placeholders_of[r.origin]
            placeholders_of[mid] = ph
            base = dict(
                run_id=str(uuid.uuid4()),
                module_id=mid,
                module_version=s.version,
                input_hash=ihash,
                inputs=recs,
                equations=[e.id for e in s.equations],
                assumptions=[a.id for a in s.assumptions],
                references=[r.id for r in s.references],
                validation=s.validation,
                input_sources=src_count,
                placeholder_inputs=sorted(ph),
                started_at=started,
            )
            if blocked:
                run = ModuleRun(
                    **base,
                    status=RunStatus.BLOCKED,
                    duration_ms=0.0,
                    diagnostics=[
                        Diagnostic(
                            code="blocked",
                            severity=Severity.ERROR,
                            message=f"Bağımlı modül başarısız: {', '.join(blocked)}",
                        )
                    ],
                )
            elif any(d.severity == Severity.ERROR for d in diags):
                run = ModuleRun(
                    **base, status=RunStatus.FAILED, diagnostics=diags, duration_ms=(time.perf_counter() - t0) * 1e3
                )
            elif use_cache and (key := (mid, s.version, ihash)) in self._cache:
                prev = self._cache[key]
                self._cache.move_to_end(key)
                run = ModuleRun(
                    **base,
                    status=prev.status,
                    outputs=prev.outputs,
                    output_units=prev.output_units,
                    diagnostics=prev.diagnostics,
                    solver=prev.solver,
                    cached_from=prev.run_id,
                    duration_ms=(time.perf_counter() - t0) * 1e3,
                )
            else:
                try:
                    res = m.compute(inputs, ctx)
                    diags += res.diagnostics
                    missing = [o.id for o in s.outputs if o.id not in res.outputs]
                    extra = [k for k in res.outputs if k not in self.output_spec or self.producer[k] != mid]
                    bad = [k for k, x in res.outputs.items() if not isinstance(x, float) or math.isinf(x)]
                    if missing or extra or bad:
                        raise RuntimeError(f"çıktı sözleşmesi ihlali: eksik {missing}, fazla {extra}, geçersiz {bad}")
                    st = RunStatus.WARNING if any(d.severity != Severity.INFO for d in diags) else RunStatus.SUCCESS
                    run = ModuleRun(
                        **base,
                        status=st,
                        outputs=dict(res.outputs),
                        output_units={o.id: o.unit for o in s.outputs},
                        diagnostics=diags,
                        solver=res.solver,
                        duration_ms=(time.perf_counter() - t0) * 1e3,
                    )
                    if use_cache:
                        self._cache[(mid, s.version, ihash)] = run
                        while len(self._cache) > self.cache_size:
                            self._cache.popitem(last=False)
                except Exception as e:  # modül hatası analizi durdurmaz, kayda geçer
                    diags.append(
                        Diagnostic(code="exception", severity=Severity.ERROR, message=f"{type(e).__name__}: {e}")
                    )
                    run = ModuleRun(
                        **base, status=RunStatus.FAILED, diagnostics=diags, duration_ms=(time.perf_counter() - t0) * 1e3
                    )
            status_of[mid] = run.status
            produced.update(run.outputs)
            runs.append(run)
        order = [RunStatus.FAILED, RunStatus.BLOCKED, RunStatus.WARNING, RunStatus.SUCCESS]
        worst = min((r.status for r in runs), key=order.index, default=RunStatus.SUCCESS)
        return AnalysisRecord(
            analysis_id=str(uuid.uuid4()),
            project_id=project_id,
            scenario=scenario,
            project_revision=project_revision,
            parameter_set_hash=parameter_set_hash,
            created_at=utcnow(),
            status=worst,
            runs=runs,
        )
