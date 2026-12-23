"""Gate akışı: gate durumları, kilitleme ve kilit açma (K-017).

Kilitleme bir tasarım onayıdır ve şu kurallara bağlıdır (Gate VD ile aynı, bir farkla):
- gate kullanılabilir olmalı (departmandaki önceki gate'ler ve ``req`` listesi kilitli);
- gate'in gereksinimlerinde "kaldı" olmamalı; uyarılar kabul edilerek kilitlenebilir;
- VEP farkı: "değerlendirilemedi" de kilidi engeller (Gate VD'de bu durum yoktu): eksik veriyle onay verilmez;
  yer tutucuya dayanan (geçici) sonuç da engeller (K-016: geçici sonuç tasarım kararına dayanak olmaz).
Kilit açma, artık kullanılabilir olmayan bağlı gate'leri de açar.
"""

from __future__ import annotations

from typing import Any

from .calc import Engine
from .gates import DEPARTMENTS, GATES, GI, available, dependents, gate_params, ordered, settle
from .project import ProjectError, ProjectSession
from .requirements import RequirementReport, Status

__all__ = ["GateError", "gate_rows", "lock_gate", "unlock_gate"]

_BLOCK = (Status.FAIL, Status.NOT_EVALUATED)


def _blocks(r: Any) -> bool:
    return r.status in _BLOCK or bool(r.provisional)


class GateError(ProjectError):
    pass


def _report(s: ProjectSession, engine: Engine, scenario: str) -> RequirementReport:
    from .views import evaluate_project

    _, rep = evaluate_project(s, engine, scenario, "fs_engineering", save=False)
    return rep


def gate_rows(
    s: ProjectSession, engine: Engine, scenario: str = "base", rep: RequirementReport | None = None
) -> dict[str, Any]:
    """Her gate'in durumu: kilitli mi, kullanılabilir mi, gereksinim sayıları, kilitlenebilir mi ve neden değil."""
    rep = rep or _report(s, engine, scenario)
    locked = set(s.locks(scenario))
    params = s.resolve(scenario)
    by_gate: dict[str, list[Any]] = {}
    for r in rep.results:
        by_gate.setdefault(r.gate, []).append(r)
    rows = []
    for g in GATES:
        rs = by_gate.get(g.id, [])
        counts = {st.value: sum(r.status == st for r in rs) for st in Status}
        blockers = [r.id for r in rs if _blocks(r)]
        n_prov = sum(1 for r in rs if r.provisional and r.status not in _BLOCK)
        av = available(locked, g.id)
        lk = g.id in locked
        ps = gate_params(g.id)
        missing = [p for p in ps if p not in params]
        if lk:
            why = None
        elif not av:
            need = [x.id for x in GATES if x.dept == g.dept and GATES.index(x) < GATES.index(g) and x.id not in locked]
            need += [r for r in g.req if r not in locked]
            why = "Önce kilitlenmeli: " + ", ".join(ordered(need))
        elif blockers:
            nf, ne = counts["fail"], counts["not_evaluated"]
            parts = ([f"{nf} gereksinim kalıyor"] if nf else []) + ([f"{ne} değerlendirilemedi"] if ne else [])
            parts += [f"{n_prov} sonuç yer tutucuya dayanıyor (geçici)"] if n_prov else []
            why = "; ".join(parts)
        else:
            why = None
        rows.append(
            {
                "id": g.id,
                "dept": g.dept,
                "name": g.name,
                "full": g.full,
                "why": g.why,
                "req": list(g.req),
                "locked": lk,
                "available": av,
                "can_lock": (not lk) and av and not blockers,
                "blocked_reason": why,
                "warnings": counts["warn"],
                "counts": counts,
                "blockers": blockers,
                "requirements": [r.id for r in rs],
                "params": ps,
                "missing_params": missing,
                "cascade": dependents(locked, g.id) if lk else [],
                # kilitli ama kuralı şu an karşılamıyor (ör. içe aktarılan onay, sonradan eklenen gereksinim)
                "stale": lk and bool(blockers),
            }
        )
    return {
        "scenario": scenario,
        "departments": [{"id": d, "name": n} for d, n in DEPARTMENTS],
        "locked": ordered(locked),
        "gates": rows,
        "analysis_id": rep.analysis_id,
    }


def lock_gate(
    s: ProjectSession,
    engine: Engine,
    gate: str,
    author: str,
    scenario: str = "base",
    note: str = "",
) -> dict[str, Any]:
    """Kuralları denetleyip kilitler; uyarılar kabul notuyla revizyona yazılır."""
    if gate not in GI:
        raise GateError(f"Bilinmeyen gate: {gate}")
    locked = set(s.locks(scenario))
    if gate in locked:
        raise GateError(f"{gate} zaten kilitli")
    if not available(locked, gate):
        raise GateError(f"{gate} kullanılabilir değil: önce ön koşul gate'leri kilitle")
    rep = _report(s, engine, scenario)
    rs = [r for r in rep.results if r.gate == gate]
    blockers = [r for r in rs if _blocks(r)]
    if blockers:
        raise GateError(
            f"{gate} kilitlenemez: "
            + "; ".join(f"{r.title} ({'geçici' if r.provisional else r.status.value})" for r in blockers[:5])
        )
    warns = [r for r in rs if r.status == Status.WARN]
    reason = f"{gate} {GI[gate].name} kilitlendi"
    if warns:
        reason += f"; {len(warns)} uyarı kabul edildi: " + "; ".join(r.title for r in warns)
    if note.strip():
        reason += f". Not: {note.strip()}"
    with s.change(reason=reason, author=author, scope=scenario) as cs:
        cs.set_locks(locked | {gate})
    return {"revision": s.project.revision, "locked": s.locks(scenario), "accepted_warnings": [r.id for r in warns]}


def unlock_gate(s: ProjectSession, gate: str, author: str, reason: str, scenario: str = "base") -> dict[str, Any]:
    """Kilidi açar; artık kullanılabilir olmayan bağlı gate'ler de açılır. Sebep zorunlu."""
    if gate not in GI:
        raise GateError(f"Bilinmeyen gate: {gate}")
    if len(reason.strip()) < 3:
        raise GateError("Kilit açmanın sebebi yazılmalı")
    locked = set(s.locks(scenario))
    if gate not in locked:
        raise GateError(f"{gate} kilitli değil")
    after = settle(locked - {gate})
    opened = ordered(locked - after)
    why = f"{gate} {GI[gate].name} kilidi açıldı: {reason.strip()}"
    with s.change(reason=why, author=author, scope=scenario) as cs:
        cs.set_locks(after)
    return {"revision": s.project.revision, "opened": opened, "locked": s.locks(scenario)}
