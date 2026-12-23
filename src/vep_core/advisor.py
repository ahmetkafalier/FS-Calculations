"""Öneri motoru: bir gereksinimi sağlatacak parametre değerleri ve bir parametrenin gereksinimlere etkisi.

Gate VD'nin ``fix()`` ve ``rangeOf()`` fikirlerinin genelleştirilmiş hâli (docs/ONERI_MOTORU.md):

* ``suggest``: kalan ya da uyarı veren bir gereksinim için ``levers`` parametrelerinin her birinde, mevcut değere en
  yakın ve gereksinimi geçiren değeri arar; o değerde diğer gereksinimlerde ne değiştiğini (yan etki) raporlar.
* ``sweep``: bir parametreyi bir aralıkta tarar; her noktada bütün gereksinimlerin durumunu ve "hiçbiri kalmıyor" ile
  "hepsi geçiyor" aralıklarını verir.

Motor hiçbir şeyi kaydetmez. Arama tek parametrelidir; diğer parametreler sabit tutulur. Hesap modülleri ve
gereksinimler olduğu gibi kullanılır; önbellek etkilenmeyen modülleri yeniden hesaplamaz.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Mapping
from typing import Any

from .calc import Engine
from .params import CATALOG, DataSource, ParameterValue, ValueKind
from .project import ProjectSession
from .requirements import REQUIREMENTS, RequirementReport, RequirementResult, Status, evaluate, requirement
from .units import DISPLAY_PRESETS, from_si, pretty_unit, to_si

__all__ = ["AdvisorError", "suggest", "sweep"]

Params = dict[str, ParameterValue]


class AdvisorError(ValueError):
    pass


_AX = "xyz"


def _split(pid: str) -> tuple[str, int | None]:
    """``hardpoints.front_tie_rod_inner[z]`` → (kimlik, 2): vektör parametrenin tek bileşeni."""
    if pid.endswith("]") and "[" in pid:
        base, c = pid[:-1].split("[", 1)
        if c not in _AX:
            raise AdvisorError(f"{pid}: bileşen x, y ya da z olmalı")
        return base, _AX.index(c)
    return pid, None


def _name(pid: str) -> str:
    base, c = _split(pid)
    n = CATALOG.get(base).name
    return n if c is None else f"{n} ({_AX[c]})"


class _Ctx:
    def __init__(self, s: ProjectSession, engine: Engine, scenario: str, units: str) -> None:
        self.s, self.engine, self.units = s, engine, units
        self.base: Params = s.resolve(scenario)
        self.evals = 0

    def report(self, params: Mapping[str, ParameterValue]) -> RequirementReport:
        self.evals += 1
        rec = self.engine.run(params, asset_resolver=self.s.asset_path)
        return evaluate(rec, params, units=self.units)

    def with_value(self, pid: str, x: float) -> Params:
        base, c = _split(pid)
        p = dict(self.base)
        if c is None:
            p[base] = self.base[base].model_copy(update={"value": float(x)})
        else:
            v = list(self.base[base].value)  # type: ignore[arg-type]
            v[c] = float(x)
            p[base] = self.base[base].model_copy(update={"value": tuple(v)})
        return p

    def unit(self, pid: str) -> str:
        d = CATALOG.get(_split(pid)[0])
        return d.display_unit if (d.display_unit and self.units != "si") else DISPLAY_PRESETS[self.units][d.dimension]

    def disp(self, pid: str, x: float) -> float:
        v = from_si(x, self.unit(pid), CATALOG.get(_split(pid)[0]).dimension)
        assert isinstance(v, float)
        return v

    def si(self, pid: str, x: float) -> float:
        v = to_si(x, self.unit(pid), CATALOG.get(_split(pid)[0]).dimension)
        assert isinstance(v, float)
        return v


def _scalar(ctx: _Ctx, pid: str) -> float:
    base, c = _split(pid)
    d = CATALOG.get(base)
    if base not in ctx.base:
        raise AdvisorError(f"{pid}: projede değer yok")
    v = ctx.base[base].value
    if c is not None:
        if d.kind != ValueKind.VECTOR3:
            raise AdvisorError(f"{pid}: bileşen yalnız vektör parametrelerde seçilebilir")
        assert isinstance(v, tuple)
        return float(v[c])
    if d.kind != ValueKind.SCALAR:
        raise AdvisorError(f"{pid}: vektör parametrede bir bileşen seç (ör. {pid}[z])")
    assert isinstance(v, float)
    return v


def _range(
    pid: str, x0: float, lo: float | None = None, hi: float | None = None, rel: float = 0.5
) -> tuple[float, float]:
    base, c = _split(pid)
    lim = CATALOG.get(base).limits
    # koordinatlarda göreli aralık anlamsız (sıfır olabilir): ±100 mm × rel
    span = 0.1 * rel if c is not None else (abs(x0) * rel if x0 != 0 else 1.0)
    a = lo if lo is not None else max(lim.min if lim.min is not None else -math.inf, x0 - span)
    b = hi if hi is not None else min(lim.max if lim.max is not None else math.inf, x0 + span)
    if lim.min is not None:
        a = max(a, lim.min)
    if lim.max is not None:
        b = min(b, lim.max)
    if not a < b:
        raise AdvisorError(f"{pid}: arama aralığı boş")
    return a, b


def _margin(r: RequirementResult) -> float:
    """Bütün sınırların en küçük payı (SI). Değerlendirilemeyen ya da tanımsız: NaN."""
    if r.status in (Status.NOT_EVALUATED, Status.NOT_APPLICABLE) or not r.bounds:
        return math.nan
    ms = [b.margin for b in r.bounds]
    if any(not math.isfinite(m) for m in ms):
        return -math.inf if r.status == Status.FAIL else math.nan
    m = min(ms)
    # katı eşitsizlikte sınırın kendisi geçmez
    if m == 0 and r.status != Status.PASS:
        return -1e-300
    return float(m)


def _diff(before: RequirementReport, after: RequirementReport) -> dict[str, list[dict[str, str]]]:
    rank = {
        Status.PASS: 0,
        Status.NOT_APPLICABLE: 0,
        Status.INFO: 1,
        Status.WARN: 2,
        Status.NOT_EVALUATED: 3,
        Status.FAIL: 4,
    }
    worse: list[dict[str, str]] = []
    better: list[dict[str, str]] = []
    for a, b in zip(before.results, after.results, strict=True):
        if a.status == b.status:
            continue
        row = {"id": a.id, "gate": a.gate, "title": a.title, "from": a.status.value, "to": b.status.value}
        (worse if rank[b.status] > rank[a.status] else better).append(row)
    return {"worse": worse, "better": better}


def _nice(ctx: _Ctx, pid: str, x: float, ok: Callable[[float], bool]) -> float:
    """Gösterim biriminde en kaba yuvarlak değer (2…5 anlamlı basamak), hâlâ geçiyorsa."""
    xd = ctx.disp(pid, x)
    if xd == 0:
        return x
    for digits in (2, 3, 4, 5):
        k = digits - 1 - math.floor(math.log10(abs(xd)))
        cand = ctx.si(pid, round(xd, k))
        if cand != x and ok(cand):
            return cand
    return x


def suggest(
    s: ProjectSession,
    engine: Engine,
    requirement_id: str,
    scenario: str = "base",
    units: str = "fs_engineering",
    levers: list[str] | None = None,
    grid: int = 16,
    iters: int = 22,
) -> dict[str, Any]:
    """Gereksinimi geçirecek tek parametre değişiklikleri; her biri için yan etkiler."""
    try:
        rq = requirement(requirement_id)
    except KeyError:
        raise AdvisorError(f"Gereksinim yok: {requirement_id}") from None
    ctx = _Ctx(s, engine, scenario, units)
    now = ctx.report(ctx.base)
    r_now = now.by_id(requirement_id)
    out: dict[str, Any] = {
        "requirement": {
            "id": rq.id,
            "title": rq.title,
            "gate": rq.gate,
            "status": r_now.status.value,
            "message": r_now.message,
        },
        "scenario": scenario,
        "suggestions": [],
    }
    if r_now.status == Status.PASS:
        out["note"] = "Gereksinim zaten geçiyor."
        return out
    expanded: list[str] = []
    for lv in levers or list(rq.levers):
        if CATALOG.get(_split(lv)[0]).kind == ValueKind.VECTOR3 and _split(lv)[1] is None:
            expanded += [f"{lv}[{a}]" for a in _AX]
        else:
            expanded.append(lv)
    for pid in expanded:
        row: dict[str, Any] = {
            "param_id": pid,
            "name": _name(pid),
            "unit": ctx.unit(pid),
            "unit_label": pretty_unit(ctx.unit(pid)),
        }
        try:
            x0 = _scalar(ctx, pid)
            a, b = _range(pid, x0, rel=1.0)
        except AdvisorError as e:
            out["suggestions"].append(row | {"found": False, "note": str(e)})
            continue
        row["current"] = ctx.disp(pid, x0)
        row["search_range"] = [ctx.disp(pid, a), ctx.disp(pid, b)]
        cache: dict[float, float] = {}

        def m(x: float, pid: str = pid, cache: dict[float, float] = cache) -> float:
            if x not in cache:
                cache[x] = _margin(ctx.report(ctx.with_value(pid, x)).by_id(requirement_id))
            return cache[x]

        # Önce mevcut değerin yakınında (aralığın 1/5'i), sonra bütün aralıkta: dar pencereler kaçmasın.
        brackets: list[tuple[float, float]] = []  # (geçmeyen, geçen) komşu noktalar
        passing: list[float] = []
        near = ((max(a, x0 - (b - a) / 10), min(b, x0 + (b - a) / 10)), (a, b))
        for lo_, hi_ in near:
            xs = sorted({lo_ + (hi_ - lo_) * j / grid for j in range(grid + 1)} | {x0})
            ms = [m(x) for x in xs]
            for (xa, ma), (xb, mb) in itertools.pairwise(zip(xs, ms, strict=True)):
                if math.isnan(ma) or math.isnan(mb):
                    continue
                if (ma >= 0) != (mb >= 0):
                    brackets.append((xa, xb) if ma < 0 else (xb, xa))
            passing = [x for x, mm in zip(xs, ms, strict=True) if mm >= 0]
            if brackets or passing:
                break
        if not brackets and not passing:
            out["suggestions"].append(
                row | {"found": False, "note": "Arama aralığında bu parametreyle tek başına çözüm yok."}
            )
            continue
        if brackets:
            bad, good = min(brackets, key=lambda br: abs(br[1] - x0))
            for _ in range(iters):
                mid = (bad + good) / 2
                if m(mid) >= 0:
                    good = mid
                else:
                    bad = mid
            x = good
        else:
            x = min(passing, key=lambda v: abs(v - x0))

        def passes(v: float, pid: str = pid) -> bool:
            lim = CATALOG.get(_split(pid)[0]).limits
            if (lim.min is not None and v < lim.min) or (lim.max is not None and v > lim.max):
                return False
            return ctx.report(ctx.with_value(pid, v)).by_id(requirement_id).status == Status.PASS

        x = _nice(ctx, pid, x, passes)
        after = ctx.report(ctx.with_value(pid, x))
        if after.by_id(requirement_id).status != Status.PASS:
            out["suggestions"].append(row | {"found": False, "note": "Sınır bulundu ama geçen değer doğrulanamadı."})
            continue
        r_after = after.by_id(requirement_id)
        out["suggestions"].append(
            row
            | {
                "found": True,
                "proposed": ctx.disp(pid, x),
                "proposed_si": x,
                "requirement_value": r_after.display_value,
                "requirement_unit": r_after.unit_label,
                "side_effects": _diff(now, after),
                "counts": after.counts,
                "source_hint": (DataSource.DESIGN_TARGET if pid.startswith("targets.") else DataSource.ESTIMATED).value,
            }
        )
    out["suggestions"].sort(key=lambda r: (not r.get("found"), len(r.get("side_effects", {}).get("worse", []))))
    out["evaluations"] = ctx.evals
    return out


def sweep(
    s: ProjectSession,
    engine: Engine,
    param_id: str,
    scenario: str = "base",
    units: str = "fs_engineering",
    lo: float | None = None,
    hi: float | None = None,
    points: int = 21,
    refine: int = 12,
) -> dict[str, Any]:
    """Bir parametrenin taranması.

    ``lo``/``hi`` gösterim biriminde; verilmezse mevcut değer ±%30, katalog sınırında kırpılır.
    """
    if not 3 <= points <= 61:
        raise AdvisorError("Nokta sayısı 3 ile 61 arasında olmalı")
    ctx = _Ctx(s, engine, scenario, units)
    x0 = _scalar(ctx, param_id)
    a, b = _range(
        param_id,
        x0,
        ctx.si(param_id, lo) if lo is not None else None,
        ctx.si(param_id, hi) if hi is not None else None,
        rel=0.3,
    )
    xs = [a + (b - a) * j / (points - 1) for j in range(points)]
    reps = [ctx.report(ctx.with_value(param_id, x)) for x in xs]
    now = ctx.report(ctx.base)

    # Aralıklar yalnız bu parametreyle durumu değişen gereksinimlere göre: taranan aralıkta durumu hiç değişmeyen
    # gereksinim (ör. bu parametreden bağımsız bir uyarı) aralığı boşaltmasın.
    varying = {i for i in range(len(now.results)) if len({rep.results[i].status for rep in [*reps, now]}) > 1}

    def ok_nofail(rep: RequirementReport) -> bool:
        return not any(rep.results[i].status in (Status.FAIL, Status.NOT_EVALUATED) for i in varying)

    def ok_pass(rep: RequirementReport) -> bool:
        return all(rep.results[i].status in (Status.PASS, Status.NOT_APPLICABLE, Status.INFO) for i in varying)

    def intervals(pred: Callable[[RequirementReport], bool]) -> list[list[float]]:
        flags = [pred(r) for r in reps]
        segs: list[list[float]] = []
        j = 0
        while j < len(xs):
            if not flags[j]:
                j += 1
                continue
            k = j
            while k + 1 < len(xs) and flags[k + 1]:
                k += 1

            def edge(good: float, bad: float) -> float:
                for _ in range(refine):
                    mid = (good + bad) / 2
                    if pred(ctx.report(ctx.with_value(param_id, mid))):
                        good = mid
                    else:
                        bad = mid
                return good

            left = edge(xs[j], xs[j - 1]) if j > 0 else xs[j]
            right = edge(xs[k], xs[k + 1]) if k + 1 < len(xs) else xs[k]
            segs.append([ctx.disp(param_id, left), ctx.disp(param_id, right), float(j == 0), float(k == len(xs) - 1)])
            j = k + 1
        return segs

    rows = []
    by_id = {r.id: r for r in REQUIREMENTS}
    for i, r0 in enumerate(now.results):
        sts = [rep.results[i].status.value for rep in reps]
        if all(x == "pass" for x in sts) and r0.status == Status.PASS:
            continue
        rows.append(
            {
                "id": r0.id,
                "gate": r0.gate,
                "title": r0.title,
                "basis": by_id[r0.id].basis.value,
                "current": r0.status.value,
                "statuses": sts,
                "values": [rep.results[i].display_value for rep in reps],
                "unit_label": r0.unit_label,
                "varies": i in varying,
            }
        )
    rows.sort(key=lambda r: not r["varies"])
    return {
        "param_id": param_id,
        "name": _name(param_id),
        "unit_label": pretty_unit(ctx.unit(param_id)),
        "current": ctx.disp(param_id, x0),
        "xs": [ctx.disp(param_id, x) for x in xs],
        "rows": rows,
        # [sol, sağ, sol uç aralık sınırı mı, sağ uç aralık sınırı mı]
        "no_fail": intervals(ok_nofail),
        "all_pass": intervals(ok_pass),
        "counts": [rep.counts for rep in reps],
        "evaluations": ctx.evals,
    }
