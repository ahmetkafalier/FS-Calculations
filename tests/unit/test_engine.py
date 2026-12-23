from collections.abc import Mapping
from typing import Any, ClassVar

import pytest

from vep_core.calc import (
    CalculationModule,
    ComputeContext,
    ComputeResult,
    Engine,
    GraphError,
    ModuleSpec,
    PortSpec,
    RunStatus,
    Validity,
)
from vep_core.params import DataSource, ParameterValue
from vep_core.units import Dimension as D


def mk(
    mid: str,
    ins: list[tuple[str, D]],
    outs: list[tuple[str, D]],
    fn: Any = None,
    validity: dict[str, Validity] | None = None,
) -> CalculationModule:
    spec = ModuleSpec(
        id=mid,
        version="1.0.0",
        title=mid,
        description="",
        method="",
        inputs=tuple(PortSpec(id=i, dimension=d, validity=(validity or {}).get(i)) for i, d in ins),
        outputs=tuple(PortSpec(id=o, dimension=d) for o, d in outs),
    )

    class M(CalculationModule):
        spec: ClassVar[ModuleSpec]
        calls = 0

        def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
            type(self).calls += 1
            return ComputeResult(outputs=fn(inputs) if fn else {o: 1.0 for o, _ in outs})

    M.spec = spec
    return M()


def pv(pid: str, x: float) -> ParameterValue:
    return ParameterValue(param_id=pid, value=x, source=DataSource.MEASURED)


A = mk("a", [("vehicle.mass_total", D.MASS)], [("a.w", D.FORCE)], lambda i: {"a.w": i["vehicle.mass_total"] * 9.81})
B = mk(
    "b",
    [("a.w", D.FORCE), ("vehicle.wheelbase", D.LENGTH)],
    [("b.m", D.TORQUE)],
    lambda i: {"b.m": i["a.w"] * i["vehicle.wheelbase"]},
)


def test_topological_order_and_values() -> None:
    e = Engine([B, A])
    assert e.order == ["a", "b"]
    rec = e.run({"vehicle.mass_total": pv("vehicle.mass_total", 100), "vehicle.wheelbase": pv("vehicle.wheelbase", 2)})
    assert rec.status == RunStatus.SUCCESS
    assert rec.output("b.m") == pytest.approx(1962.0)
    b = rec.runs[1]
    assert {r.origin for r in b.inputs} == {"a", "parameter"}
    assert b.input_sources == {"calculated": 1, "measured": 1}


def test_missing_input_fails_and_blocks_downstream() -> None:
    rec = Engine([A, B]).run({"vehicle.wheelbase": pv("vehicle.wheelbase", 2)})
    assert [r.status for r in rec.runs] == [RunStatus.FAILED, RunStatus.BLOCKED]
    assert rec.runs[0].diagnostics[0].code == "missing_input"
    assert rec.status == RunStatus.FAILED


def test_invalid_parameter_is_not_used() -> None:
    rec = Engine([A]).run({"vehicle.mass_total": pv("vehicle.mass_total", 1)})  # 50 kg altı
    assert rec.runs[0].status == RunStatus.FAILED
    assert rec.runs[0].diagnostics[0].code == "invalid_input"


def test_validity_range_gives_warning() -> None:
    m = mk("v", [("vehicle.mass_total", D.MASS)], [("v.x", D.MASS)], validity={"vehicle.mass_total": Validity(max=300)})
    rec = Engine([m]).run({"vehicle.mass_total": pv("vehicle.mass_total", 400)})
    assert rec.runs[0].status == RunStatus.WARNING
    assert rec.runs[0].diagnostics[0].code == "out_of_validity"


def test_graph_errors() -> None:
    with pytest.raises(GraphError, match="iki kez"):
        Engine([A, A])
    with pytest.raises(GraphError):  # çıktı kimliği modül adıyla başlamıyor
        Engine([mk("x", [], [("y.z", D.FORCE)])])
    with pytest.raises(GraphError, match="ne parametre"):
        Engine([mk("x", [("bilinmeyen.girdi", D.MASS)], [("x.o", D.MASS)])])
    with pytest.raises(GraphError, match="boyutu"):
        Engine([mk("x", [("vehicle.mass_total", D.LENGTH)], [("x.o", D.MASS)])])
    with pytest.raises(GraphError, match="boyutu üreticiyle"):
        Engine([A, mk("y", [("a.w", D.MASS)], [("y.o", D.MASS)])])
    with pytest.raises(GraphError, match="döngü"):
        Engine([mk("p", [("q.o", D.MASS)], [("p.o", D.MASS)]), mk("q", [("p.o", D.MASS)], [("q.o", D.MASS)])])


def test_downstream_and_upstream() -> None:
    e = Engine([A, B])
    assert e.downstream(["vehicle.wheelbase"]) == ["b"]
    assert e.downstream(["vehicle.mass_total"]) == ["a", "b"]
    assert e.upstream(["b"]) == ["a", "b"]


def test_cache_reuses_identical_inputs() -> None:
    e = Engine([A])
    p = {"vehicle.mass_total": pv("vehicle.mass_total", 100)}
    n = type(A).calls
    r1, r2 = e.run(p), e.run(p)
    assert type(A).calls == n + 1
    assert r2.runs[0].cached_from == r1.runs[0].run_id
    assert e.run(p, use_cache=False).runs[0].cached_from is None


def test_output_contract_and_exceptions_are_recorded() -> None:
    bad = mk("c", [("vehicle.mass_total", D.MASS)], [("c.x", D.MASS)], lambda i: {})
    boom = mk("d", [("vehicle.mass_total", D.MASS)], [("d.x", D.MASS)], lambda i: 1 / 0)
    rec = Engine([bad, boom]).run({"vehicle.mass_total": pv("vehicle.mass_total", 100)})
    assert all(r.status == RunStatus.FAILED for r in rec.runs)
    assert "sözleşme" in rec.runs[0].diagnostics[-1].message
    assert "ZeroDivisionError" in rec.runs[1].diagnostics[-1].message
