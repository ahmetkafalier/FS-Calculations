"""Gate akışı (K-017): kurallar Gate VD gateEngine ile aynı; kilit, gereksinim durumuna bağlı."""

import pytest

from vep_core.calc import Engine
from vep_core.gateflow import GateError, gate_rows, lock_gate, unlock_gate
from vep_core.gates import GATES, available, dependents, gate_of, gate_params, settle
from vep_core.params import CATALOG
from vep_core.project import LockedGateError, ProjectSession

ALL = {g.id for g in GATES}


def test_rules_match_gatevd() -> None:
    assert available(set(), "V0") and available(set(), "P1") is False  # P1 V0'ı ister
    assert available({"V0", "V1"}, "S1") and not available({"V0"}, "S1")
    # Gate VD kaydı: lastik kilidi açılınca 14 gate açıldı (V2–V9, S2, S3, A1, A2, P2, P3)
    assert dependents(ALL, "V2") == ["V3", "V4", "V5", "V6", "V7", "V8", "V9", "S2", "S3", "A1", "A2", "P2", "P3"]
    assert settle(ALL - {"V0"}) == set()  # her şey V0'a bağlı (P1 req V0, VD sırası)
    assert settle(ALL - {"P3"}) == ALL - {"P3"}


def test_every_design_parameter_has_a_gate() -> None:
    free = [d.id for d in CATALOG if gate_of(d.id) is None]
    assert all(p.startswith(("environment.", "tests.")) for p in free), free
    assert len(gate_params("V9")) == 30 and gate_of("tire.model_file") == "V2"
    assert gate_of("targets.lltd_front") == "V3"


def test_import_keeps_gatevd_locks_and_flags_stale(fs07c: ProjectSession, engine: Engine) -> None:
    assert set(fs07c.locks()) == ALL
    rows = {r["id"]: r for r in gate_rows(fs07c, engine)["gates"]}
    # V9: arka sert noktalar ve rocker'lar Gate VD'de yok → VEP'in 6 arka ve 2 hareket oranı gereksinimi
    # değerlendirilemedi; onay Gate VD'den geliyor
    assert rows["V9"]["locked"] and rows["V9"]["stale"] and rows["V9"]["counts"]["not_evaluated"] == 8
    assert rows["V6"]["locked"] and not rows["V6"]["stale"] and rows["V6"]["warnings"] == 1
    assert rows["V2"]["cascade"][:2] == ["V3", "V4"]


def test_locked_parameter_needs_unlock(fs07c: ProjectSession) -> None:
    with pytest.raises(LockedGateError) as e, fs07c.change("dene", "t") as cs:
        cs.set("targets.lltd_front", 50, "percent", source="design_target")  # type: ignore[arg-type]
    assert e.value.gates == ["V3"] and "V9" in e.value.cascade and "P2" not in e.value.cascade
    assert fs07c.project.revision == 1  # hiçbir şey yazılmadı
    with fs07c.change("dene", "t", unlock=True) as cs:
        cs.set("targets.lltd_front", 50, "percent", source="design_target")  # type: ignore[arg-type]
    rev = fs07c.revisions()[-1]
    assert rev.changes and [lc.gate for lc in rev.lock_changes][:2] == ["V3", "V4"]
    assert "V3" not in fs07c.locks() and "V2" in fs07c.locks() and "P2" in fs07c.locks()
    # ortam sabiti hiçbir gate'e bağlı değil: kilit yokken değişir
    with fs07c.change("hava", "t") as cs:
        cs.set("environment.air_density", 1.2, source="measured")  # type: ignore[arg-type]


def test_lock_unlock_flow(fs07c: ProjectSession, engine: Engine) -> None:
    r = unlock_gate(fs07c, "V3", "t", "LLTD'yi yeniden değerlendir")
    assert r["opened"][:3] == ["V3", "V4", "V5"] and "P1" in r["locked"]
    with pytest.raises(GateError, match="kullanılabilir değil"):
        lock_gate(fs07c, engine, "V5", "t")
    with pytest.raises(GateError, match="sebebi"):
        unlock_gate(fs07c, "V2", "t", "")
    assert lock_gate(fs07c, engine, "V3", "t")["accepted_warnings"] == []
    for g in ("V4", "V5"):
        lock_gate(fs07c, engine, g, "t")
    w = lock_gate(fs07c, engine, "V6", "t", note="simit açısı sürücü testinde bakılacak")
    assert w["accepted_warnings"] == ["vd.steering_wheel_angle_target"]
    assert "1 uyarı kabul edildi" in fs07c.revisions()[-1].reason and "sürücü testinde" in fs07c.revisions()[-1].reason
    lock_gate(fs07c, engine, "V7", "t")
    lock_gate(fs07c, engine, "V8", "t")
    # V9: arka gereksinimler değerlendirilemiyor → eksik veriyle onay yok
    with pytest.raises(GateError, match="kilitlenemez"):
        lock_gate(fs07c, engine, "V9", "t")


def test_lock_refused_on_failing_requirement(fs07c: ProjectSession, engine: Engine) -> None:
    with fs07c.change("LLTD çok düşük", "t", unlock=True) as cs:
        cs.set("targets.lltd_front", 30, "percent", source="design_target")  # type: ignore[arg-type]
    lock_gate(fs07c, engine, "V3", "t")  # V3'te yalnız uyarı var: kabul edilerek kilitlenir
    lock_gate(fs07c, engine, "V4", "t")
    rows = {r["id"]: r for r in gate_rows(fs07c, engine)["gates"]}
    assert rows["V5"]["available"] and not rows["V5"]["can_lock"] and "kalıyor" in rows["V5"]["blocked_reason"]
    with pytest.raises(GateError, match="kilitlenemez"):
        lock_gate(fs07c, engine, "V5", "t")


def test_scenarios_start_unlocked(fs07c: ProjectSession) -> None:
    fs07c.add_scenario("dene", "Deneme")
    assert fs07c.locks("dene") == []
    with fs07c.change("senaryoda dene", "t", "dene") as cs:
        cs.set("targets.lltd_front", 48, "percent", source="design_target")  # type: ignore[arg-type]
    assert set(fs07c.locks()) == ALL


def test_provisional_results_block_lock(fs07c: ProjectSession, engine: Engine) -> None:
    from vep_core.project.placeholders import fill_placeholders

    fill_placeholders(fs07c, ["fs07c_rear_hardpoints", "fs07c_rockers"], "t", unlock=True)
    rows = {r["id"]: r for r in gate_rows(fs07c, engine)["gates"]}
    v9 = rows["V9"]
    assert v9["available"] and not v9["locked"] and v9["counts"]["not_evaluated"] == 0
    assert not v9["can_lock"] and "yer tutucuya dayanıyor" in v9["blocked_reason"]
    with pytest.raises(GateError, match="geçici"):
        lock_gate(fs07c, engine, "V9", "t")
