"""Gereksinim durumlarının Gate VD kontrol durumlarına karşı regresyonu.

Referans: tests/reference/gatevd_fs07c_checks.json, Gate VD c34b543 ``checks()``. Dört vaka: seçilen tasarım, LLTD %48,
balans %58 ve 32 girdinin birden değiştirildiği zorlama vakası (21 kontrol kalıyor). Her gereksinimin ``gatevd``
başlığına uyan bütün Gate VD kontrolleri aynı durumda olmalı. Gate VD'de karşılığı olmayan, yalnız ihlalde üretilen
kontroller (V0 limit dengesi bandı) için platform PASS vermeli.
"""

import json
from pathlib import Path

import pytest

from tests.conftest import REF, TIR, needs_tir
from vep_core.modules import default_engine
from vep_core.project.importers import import_gatevd
from vep_core.requirements import REQUIREMENTS, VEP_EXTENSIONS, Status, evaluate

pytestmark = needs_tir

CASES = json.loads((REF / "gatevd_fs07c_checks.json").read_text(encoding="utf-8"))["cases"]
SEV = {"ok": Status.PASS, "warn": Status.WARN, "fail": Status.FAIL, "info": Status.INFO}


@pytest.mark.parametrize("case", list(CASES))
def test_requirement_status_matches_gatevd(tmp_path: Path, case: str) -> None:
    pj = json.loads((REF / "gatevd_fs07c_project.json").read_text(encoding="utf-8"))
    pj["scenarios"][0]["v"].update(CASES[case]["inputs_override"])
    src = tmp_path / "gatevd.json"
    src.write_text(json.dumps(pj), encoding="utf-8")
    s, _ = import_gatevd(src, tmp_path / "p", name="x", author="t", tire_file=TIR)
    P = s.resolve()
    rep = evaluate(default_engine().run(P, asset_resolver=s.asset_path), P)
    checks = CASES[case]["checks"]
    diffs = []
    for rq in REQUIREMENTS:
        if rq.gatevd is None:  # VEP eklentisi (arka köşe); Gate VD projesinde arka sert nokta yok
            assert rq.id in VEP_EXTENSIONS and rep.by_id(rq.id).status == Status.NOT_EVALUATED, rq.id
            continue
        r = rep.by_id(rq.id)
        gv = [SEV[c[1]] for c in checks if c[2].startswith(rq.gatevd)]
        if not gv:
            if r.status != Status.PASS:
                diffs.append((rq.id, r.status, "Gate VD'de yok"))
        elif any(x != r.status for x in gv):
            diffs.append((rq.id, r.status, gv))
    assert diffs == []
    assert rep.counts["not_evaluated"] == len(VEP_EXTENSIONS)


def test_stress_case_really_exercises_failures() -> None:
    sev = [c[1] for c in CASES["stress"]["checks"]]
    assert sev.count("fail") >= 20 and sev.count("warn") >= 10
