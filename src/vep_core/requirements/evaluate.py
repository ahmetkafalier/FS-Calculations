"""Gereksinimleri bir analiz kaydı ve çözülmüş parametre seti üzerinde değerlendirir."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from pathlib import Path

from ..calc import AnalysisRecord, RunStatus
from ..params import DataSource, ParameterValue
from ..units import DISPLAY_PRESETS, Dimension, from_si, pretty_unit
from .model import BoundResult, Requirement, RequirementReport, RequirementResult, Status, worst

__all__ = ["evaluate", "save_report"]

_SYM = {"<=": "≤", ">=": "≥", "<": "<", ">": ">"}


class _MissingError(KeyError):
    pass


def _fmt(v: float, unit: str) -> str:
    if not math.isfinite(v):
        return "tanımsız"
    u = pretty_unit(unit)
    sep = "" if u in ("%", "°") else " "
    return f"{v:.4g}{sep}{u}".replace(".", ",").strip()


def _disp(v: float, unit: str, dim: Dimension) -> float:
    if not math.isfinite(v):
        return v
    x = from_si(v, unit, dim)
    assert isinstance(x, float)
    return x


def evaluate(
    record: AnalysisRecord,
    params: Mapping[str, ParameterValue],
    requirements: Iterable[Requirement] | None = None,
    units: str = "fs_engineering",
) -> RequirementReport:
    """Her gereksinim için durum, değer, sınırlar ve pay. Eksik ya da üretilemeyen girdide NOT_EVALUATED.

    Modül çıktısı parametreye göre önceliklidir; ikisi aynı kimliği taşımaz (kimlik kuralları).
    """
    from .catalog import REQUIREMENTS

    reqs = list(REQUIREMENTS if requirements is None else requirements)
    outputs: dict[str, float] = {}
    failed: dict[str, str] = {}
    ph_of_output: dict[str, list[str]] = {}
    for run in record.runs:
        for o in run.outputs:
            ph_of_output[o] = run.placeholder_inputs
        if run.status in (RunStatus.SUCCESS, RunStatus.WARNING):
            outputs.update(run.outputs)
        else:
            failed[run.module_id] = run.status.value

    def get(i: str) -> float:
        if i in outputs:
            return outputs[i]
        if i in params:
            v = params[i].value
            if isinstance(v, (int, float)):
                return float(v)
        raise _MissingError(i)

    preset = DISPLAY_PRESETS[units]
    results = []
    for rq in reqs:
        missing = [i for i in rq.all_ids if i not in outputs and i not in params]
        unit = rq.display_unit or preset.get(rq.dimension, DISPLAY_PRESETS["si"][rq.dimension])
        base = {
            "id": rq.id,
            "version": rq.version,
            "gate": rq.gate,
            "department": rq.department,
            "title": rq.title,
            "basis": rq.basis,
            "dimension": rq.dimension.value,
            "levers": list(rq.levers),
            "related_gates": list(rq.related_gates),
            "references": list(rq.references),
        }
        ph: set[str] = set()
        for i in rq.all_ids:
            if i in outputs:
                ph.update(ph_of_output.get(i, ()))
            elif i in params and params[i].source == DataSource.PLACEHOLDER:
                ph.add(i)
        base["provisional"] = sorted(ph)
        if missing:
            why = []
            for i in missing:
                mod = i.split(".")[0]
                why.append(f"{i} ({failed[mod]})" if mod in failed else i)
            results.append(
                RequirementResult(
                    **base,
                    status=Status.NOT_EVALUATED,
                    missing=missing,
                    message="Değerlendirilemedi; eksik ya da üretilemeyen: " + ", ".join(why),
                )
            )
            continue
        if rq.applies is not None and not rq.applies(get):
            results.append(RequirementResult(**base, status=Status.NOT_APPLICABLE, message=rq.applies_note))
            continue
        q = float(rq.quantity(get))
        brs, violated = [], []
        qd = _disp(q, unit, rq.dimension)
        for b in rq.bounds:
            lim = b.value(get)
            ok = b.holds(q, lim)
            margin = (q - lim) if b.op in (">=", ">") else (lim - q)
            ld = _disp(lim, unit, rq.dimension)
            dm = (qd - ld) if b.op in (">=", ">") else (ld - qd)
            brs.append(
                BoundResult(
                    op=b.op,
                    limit=lim,
                    limit_source=b.limit if isinstance(b.limit, str) else "sabit",
                    severity=b.severity,
                    holds=ok,
                    margin=margin if math.isfinite(margin) else math.nan,
                    display_limit=ld if math.isfinite(ld) else None,
                    display_margin=dm if math.isfinite(dm) else None,
                )
            )
            if not ok:
                violated.append(b.severity)
        status = worst(violated) if violated else Status.PASS
        parts = []
        for br in brs:
            ld = br.display_limit if br.display_limit is not None else math.nan
            mark = "✓" if br.holds else "✗"
            parts.append(f"{mark} {_SYM[br.op]} {_fmt(ld, unit)}")
        msg = f"{_fmt(qd, unit)}; " + ", ".join(parts)
        if rq.rationale and status != Status.PASS:
            msg += f". {rq.rationale}"
        results.append(
            RequirementResult(
                **base,
                status=status,
                value=q if math.isfinite(q) else None,
                display_value=qd if math.isfinite(qd) else None,
                unit_label=pretty_unit(unit),
                bounds=brs,
                message=msg,
            )
        )
    counts = {s.value: sum(r.status == s for r in results) for s in Status}
    return RequirementReport(
        analysis_id=record.analysis_id,
        project_id=record.project_id,
        scenario=record.scenario,
        project_revision=record.project_revision,
        parameter_set_hash=record.parameter_set_hash,
        counts=counts,
        results=results,
    )


def save_report(report: RequirementReport, folder: Path) -> Path:
    path = Path(folder) / "runs" / f"requirements_{report.analysis_id[:8]}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2, by_alias=True), encoding="utf-8")
    return path
