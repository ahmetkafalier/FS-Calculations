"""Gate VD'ye karşı regresyon.

Bu bir *bağımsız doğrulama değildir*: Gate VD aynı modeli kullanan, aynı ekibin yazılımıdır. Amaç, taşınan
hesapların taşıma sırasında bozulmadığını göstermek ve bilinçli model farklarının büyüklüğünü kayıt altına almaktır.

Referans dosyası: tests/reference/gatevd_fs07c_mf61.json (Gate VD commit c0d62af).
Bilinçli farklar (docs/KARARLAR.md K-006): aks limiti max_α Σ F (Gate VD Σ max F), viraj katılığı statik kamberde,
α* = tan α, direksiyon eğrisinde yalpa terimi dahil devrilme momenti.
"""

import json
import math

import pytest

from tests.conftest import REF
from vep_core.calc import AnalysisRecord, Engine
from vep_core.params import DataSource
from vep_core.project import ProjectSession

G = 9.81  # Gate VD sabiti
RD = 180 / math.pi
CASES = json.loads((REF / "gatevd_fs07c_mf61.json").read_text(encoding="utf-8"))["cases"]


def run(s: ProjectSession, e: Engine, lltd: float | None = None) -> AnalysisRecord:
    if lltd is not None:
        with s.change("regresyon vakası", "test", unlock=True) as cs:
            cs.set("targets.lltd_front", lltd, "percent", source=DataSource.DESIGN_TARGET)
    return e.run(s.resolve(), asset_resolver=s.asset_path)


@pytest.mark.parametrize(("case", "lltd"), [("final", None), ("lltd48", 48)])
def test_closed_form_modules_match_exactly(
    fs07c: ProjectSession, engine: Engine, case: str, lltd: float | None
) -> None:
    ref = CASES[case]
    a = run(fs07c, engine, lltd)
    pairs = {
        "static_loads.weight": ref["W"],
        "static_loads.axle_load_front": ref["Wf"],
        "static_loads.axle_load_rear": ref["Wr"],
        "static_loads.corner_load_front": ref["Fsf"],
        "static_loads.corner_load_rear": ref["Fsr"],
        "static_loads.cg_to_front_axle": ref["a"],
        "static_loads.cg_to_rear_axle": ref["b"],
        "roll_geometry.sprung_weight": ref["Ws"],
        "roll_geometry.sprung_cg_height": ref["hs"],
        "roll_geometry.sprung_cg_to_rear_axle": ref["bs"],
        "roll_geometry.roll_axis_height_at_cg": ref["hRA"],
        "roll_geometry.roll_moment_arm": ref["H"],
        "roll_geometry.overturning_moment_gradient": ref["MtT"] / G,
        "tire_static.lateral_friction_front": ref["muY_f"],
        "tire_static.lateral_friction_rear": ref["muY_r"],
    }
    for k, v in pairs.items():
        assert a.output(k) == pytest.approx(v, rel=1e-12), k


@pytest.mark.parametrize(("case", "lltd"), [("final", None), ("lltd48", 48)])
def test_balance_within_documented_model_differences(
    fs07c: ProjectSession, engine: Engine, case: str, lltd: float | None
) -> None:
    ref = CASES[case]
    a = run(fs07c, engine, lltd)
    K = a.output("steady_state_balance.understeer_gradient") * G * RD
    assert pytest.approx(ref["K_deg_per_g"], abs=0.005) == K  # statik kamberde K_yα: ≈ 0,002 °/g fark
    assert a.output("steady_state_balance.axle_limit_front") / G == pytest.approx(ref["ayF_g"], abs=0.003)
    assert a.output("steady_state_balance.axle_limit_rear") / G == pytest.approx(ref["ayR_g"], abs=0.003)
    assert a.output("steady_state_balance.limit_balance") / G == pytest.approx(ref["margin_g"], abs=0.002)
    kloc = a.output("steady_state_balance.local_understeer_gradient_near_limit") * G * RD
    assert kloc == pytest.approx(ref["KlimMF_deg_per_g"], abs=0.08)
    # karar düzeyinde aynı sonuç: işaretler ve sıralama
    assert (a.output("steady_state_balance.limit_balance") < 0) == (ref["margin_g"] < 0)


def test_lltd_decision_is_reproduced(fs07c: ProjectSession, engine: Engine) -> None:
    """Gate VD'deki karar: %48'de limite yakın yerel K < −1 °/g, %52'de > −1 °/g."""
    k52 = run(fs07c, engine).output("steady_state_balance.local_understeer_gradient_near_limit") * G * RD
    k48 = run(fs07c, engine, 48).output("steady_state_balance.local_understeer_gradient_near_limit") * G * RD
    assert k48 < -1 < k52
