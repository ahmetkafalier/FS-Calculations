"""Öneri motoru: önerilen değer gereksinimi gerçekten geçiriyor mu, yan etkiler ve aralıklar doğru mu."""

import pytest

from vep_core.advisor import AdvisorError, suggest, sweep
from vep_core.calc import Engine
from vep_core.params import DataSource
from vep_core.project import ProjectSession
from vep_core.requirements import Status, evaluate


def _status_with(s: ProjectSession, e: Engine, pid: str, si: float, rid: str) -> Status:
    p = dict(s.resolve())
    p[pid] = p[pid].model_copy(update={"value": si})
    return evaluate(e.run(p, asset_resolver=s.asset_path), p).by_id(rid).status


def test_suggestion_passes_and_reports_side_effects(fs07c: ProjectSession, engine: Engine) -> None:
    r = suggest(fs07c, engine, "vd.steering_wheel_angle_realized")
    assert r["requirement"]["status"] == "warn"
    cfac = next(x for x in r["suggestions"] if x["param_id"] == "steering.rack_travel_per_revolution")
    assert cfac["found"] and cfac["current"] == pytest.approx(111)
    # 360° · 41,5 mm / c ≤ 120° ⇒ c ≥ 124,5 mm; yuvarlanmış öneri bunun hemen üstünde
    assert 124.5 <= cfac["proposed"] <= 126
    assert (
        _status_with(fs07c, engine, cfac["param_id"], cfac["proposed_si"], "vd.steering_wheel_angle_realized")
        == Status.PASS
    )
    worse = {w["id"] for w in cfac["side_effects"]["worse"]}
    assert "vd.steering_ratio_realized" in worse  # oran hedefi 4,5:1'den uzaklaşıyor
    assert cfac["source_hint"] == "estimated"


def test_target_lever_and_already_passing(fs07c: ProjectSession, engine: Engine) -> None:
    fs07c.add_scenario("l48", "LLTD 48")
    with fs07c.change("dene", "t", "l48") as cs:
        cs.set("targets.lltd_front", 0.48, source=DataSource.DESIGN_TARGET)
    r = suggest(fs07c, engine, "vd.local_understeer_near_limit", scenario="l48")
    s = r["suggestions"][0]
    assert s["found"] and 48 < s["proposed"] <= 52 and s["source_hint"] == "design_target"
    assert suggest(fs07c, engine, "vd.local_understeer_near_limit")["note"] == "Gereksinim zaten geçiyor."
    with pytest.raises(AdvisorError):
        suggest(fs07c, engine, "yok.boyle")


def test_sweep_intervals(fs07c: ProjectSession, engine: Engine) -> None:
    w = sweep(fs07c, engine, "targets.lltd_front", lo=40, hi=62, points=23)
    assert w["xs"][0] == pytest.approx(40) and w["xs"][-1] == pytest.approx(62) and w["current"] == pytest.approx(52)
    ((lo, hi, *_),) = w["all_pass"]
    assert 51 < lo < 52 < hi < 56  # FS07C seçimi uygun pencerenin içinde, alt ucuna yakın
    varying = {r["id"] for r in w["rows"] if r["varies"]}
    assert {"vd.limit_balance_band", "vd.braked_entry_balance", "vd.local_understeer_near_limit"} <= varying
    assert "vd.steering_wheel_angle_target" not in varying  # LLTD'den bağımsız uyarı aralığı boşaltmaz
    # aralık kenarı gerçekten kenar: biraz içi geçer, biraz dışı geçmez
    for x, ok in ((lo + 0.05, True), (lo - 0.3, False), (hi - 0.05, True), (hi + 0.3, False)):
        st = _status_with(fs07c, engine, "targets.lltd_front", x / 100, "vd.limit_balance_band")
        st2 = _status_with(fs07c, engine, "targets.lltd_front", x / 100, "vd.braked_entry_balance")
        st3 = _status_with(fs07c, engine, "targets.lltd_front", x / 100, "vd.local_understeer_near_limit")
        assert (st == st2 == st3 == Status.PASS) == ok, x


def test_sweep_errors(fs07c: ProjectSession, engine: Engine) -> None:
    with pytest.raises(AdvisorError):
        sweep(fs07c, engine, "tire.model_file")
    with pytest.raises(AdvisorError):
        sweep(fs07c, engine, "targets.lltd_front", points=2)
    with pytest.raises(AdvisorError):
        sweep(fs07c, engine, "targets.lltd_front", lo=60, hi=50)


def test_vector_component_levers_and_sweep(fs07c: ProjectSession, engine: Engine) -> None:
    with fs07c.change("rotu alçalt", "t", unlock=True) as cs:
        v = fs07c.resolve()["hardpoints.front_tie_rod_inner"].value
        cs.set("hardpoints.front_tie_rod_inner", [v[0], v[1], 0.160], source=DataSource.ESTIMATED)  # type: ignore[index]
        w = fs07c.resolve()["hardpoints.front_tie_rod_outer"].value
        cs.set("hardpoints.front_tie_rod_outer", [w[0], w[1], 0.210], source=DataSource.ESTIMATED)  # type: ignore[index]
    r = suggest(fs07c, engine, "vd.bump_steer")
    assert r["requirement"]["status"] == "fail"
    z = next(x for x in r["suggestions"] if x["param_id"] == "hardpoints.front_tie_rod_inner[z]")
    assert z["found"] and z["name"].endswith("(z)") and z["unit_label"] == "mm"
    assert 160 < z["proposed"] < 175
    s = sweep(fs07c, engine, "hardpoints.front_tie_rod_inner[z]")
    assert s["xs"][0] == pytest.approx(130) and s["xs"][-1] == pytest.approx(190)  # ±30 mm
    ((lo, hi, *_),) = s["all_pass"]
    assert lo < z["proposed"] < hi or z["proposed"] == pytest.approx(lo, abs=1)
    with pytest.raises(AdvisorError):
        sweep(fs07c, engine, "hardpoints.front_tie_rod_inner")  # bileşen seçilmeli
    with pytest.raises(AdvisorError):
        sweep(fs07c, engine, "hardpoints.front_tie_rod_inner[w]")
