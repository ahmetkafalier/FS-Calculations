import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vep_api.app import app
from vep_core.params import DataSource
from vep_core.project import ProjectSession


@pytest.fixture
def client(fs07c: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("VEP_WORKSPACE", str(fs07c.folder.parent))
    return TestClient(app)


def test_health_modules_catalog(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    ids = [m["id"] for m in client.get("/modules").json()]
    assert len(ids) == 26 and {"steering_effort", "powertrain", "acceleration", "roll_stiffness"} <= set(ids)
    assert any(d["id"] == "targets.lltd_front" for d in client.get("/catalog").json())


def test_parameters_in_display_units(client: TestClient) -> None:
    rows = {r["id"]: r for r in client.get("/projects/fs07c/parameters").json()}
    assert rows["vehicle.wheelbase"]["display_value"] == pytest.approx(1540)
    assert rows["vehicle.wheelbase"]["display_unit"] == "mm"
    assert rows["targets.lltd_front"]["source"] == "design_target"
    assert client.get("/projects/fs07c/parameters?units=foo").status_code == 400


def test_change_requires_reason_and_records_revision(client: TestClient) -> None:
    body = {
        "author": "ahmet",
        "changes": [{"param_id": "targets.lltd_front", "value": 50, "unit": "percent", "source": "design_target"}],
    }
    assert client.post("/projects/fs07c/changes", json=body | {"reason": ""}).status_code == 422
    # FS07C bütün gate'leri kilitli içe aktarıldı: LLTD (V3) kilit açılmadan değişmez (K-017)
    r = client.post("/projects/fs07c/changes", json=body | {"reason": "deneme"})
    assert r.status_code == 409 and r.json()["detail"]["gates"] == ["V3"]
    assert r.json()["detail"]["cascade"] == ["V4", "V5", "V6", "V7", "V8", "V9", "S2", "S3", "A1", "A2"]
    r = client.post("/projects/fs07c/changes", json=body | {"reason": "deneme", "unlock": True})
    assert r.status_code == 200 and r.json()["number"] == 2
    assert [lc["gate"] for lc in r.json()["lock_changes"]] == [
        "V3",
        "V4",
        "V5",
        "V6",
        "V7",
        "V8",
        "V9",
        "S2",
        "S3",
        "A1",
        "A2",
    ]
    assert not any(lc["locked"] for lc in r.json()["lock_changes"])
    bad = body | {
        "reason": "hatalı birim",
        "changes": [{"param_id": "vehicle.wheelbase", "value": 1, "unit": "kg", "source": "measured"}],
    }
    assert client.post("/projects/fs07c/changes", json=bad).status_code == 422


def test_analysis_is_saved_with_provenance(client: TestClient, fs07c: ProjectSession) -> None:
    r = client.post("/projects/fs07c/analyses", json={})
    assert r.status_code == 200
    rec = r.json()
    # Gate VD projesinde arka sert noktalar ve rocker noktaları yok: yalnız onlara dayanan modüller başarısız
    assert rec["status"] == "failed"
    assert sorted(x["module_id"] for x in rec["runs"] if x["status"] == "failed") == [
        "rear_link_loads",
        "rear_rocker_kinematics",
        "rear_suspension_kinematics",
        "rocker_kinematics",
    ]
    assert rec["project_revision"] == 1 and len(rec["parameter_set_hash"]) == 64
    bal = next(x for x in rec["runs"] if x["module_id"] == "steady_state_balance")
    assert bal["outputs"]["steady_state_balance.limit_balance"] / 9.81 == pytest.approx(-0.022, abs=0.002)
    assert bal["equations"] and bal["assumptions"] and bal["references"]
    assert bal["input_sources"]["design_target"] == 2
    assert all(
        r["status"] in ("success", "warning")
        for r in rec["runs"]
        if r["module_id"]
        not in ("rear_suspension_kinematics", "rear_link_loads", "rocker_kinematics", "rear_rocker_kinematics")
    )
    assert math.isfinite(bal["outputs"]["steady_state_balance.critical_speed"])
    assert list((fs07c.folder / "runs").glob("*.json"))


def test_workspace_escape_is_rejected(client: TestClient) -> None:
    assert client.get("/projects/../../etc/summary").status_code in (400, 404)


def test_missing_project(client: TestClient, tmp_path: Path) -> None:
    assert client.get("/projects/yok/summary").status_code == 404


def test_open_rejects_paths_outside_workspace(client: TestClient) -> None:
    from fastapi import HTTPException

    from vep_api.app import _open

    with pytest.raises(HTTPException) as e:
        _open("../../etc")
    assert e.value.status_code == 400


def test_requirements_endpoints(client: TestClient) -> None:
    cat = client.get("/requirements").json()
    assert len(cat) >= 60 and {c["basis"] for c in cat} >= {"fs_rule", "design_target", "rule_of_thumb"}
    rep = client.post("/projects/fs07c/requirements", json={"save": False}).json()
    assert rep["counts"]["fail"] == 0 and rep["counts"]["warn"] == 2
    assert client.post("/projects/fs07c/requirements", json={"units": "yok"}).status_code == 400


def test_ui_view_endpoints(client: TestClient) -> None:
    pl = client.get("/projects").json()
    assert [(x["path"], x["name"], x["revision"]) for x in pl] == [("fs07c", "FS07C", 1)]
    assert pl[0]["placeholders"] == 0 and pl[0]["tires"] and pl[0]["parameters"] == 149
    rows = client.get("/view/parameters", params={"project": "fs07c"}).json()
    lltd = next(r for r in rows if r["id"] == "targets.lltd_front")
    assert lltd["display_value"] == pytest.approx(52) and lltd["unit_label"] == "%" and lltd["group_name"] == "Hedefler"
    assert rows[0]["group"] == "vehicle"  # grup sırası
    si = client.get("/view/parameters", params={"project": "fs07c", "units": "si"}).json()
    assert next(r for r in si if r["id"] == "targets.lltd_front")["display_value"] == pytest.approx(0.52)
    assert client.get("/view/parameters", params={"project": "fs07c", "units": "x"}).status_code == 400
    assert client.get("/view/summary", params={"project": "../.."}).status_code == 400
    ev = client.post("/view/evaluate", json={"project": "fs07c", "save": False}).json()
    mods = ev["analysis"]["modules"]
    assert mods[0]["module_id"] == "static_loads" and len(mods) == 26
    k = next(o for m in mods for o in m["outputs"] if o["id"] == "steady_state_balance.understeer_gradient")
    assert k["unit_label"] == "°/g" and k["display_value"] == pytest.approx(-0.0634, abs=5e-4)
    r = next(x for x in ev["requirements"]["results"] if x["id"] == "vd.steering_wheel_angle_target")
    assert r["status"] == "warn" and r["unit_label"] == "°" and r["bounds"][0]["display_limit"] == pytest.approx(120)
    body = {
        "reason": "arayüz testi",
        "author": "t",
        "changes": [{"param_id": "targets.lltd_front", "value": 47, "unit": "percent", "source": "design_target"}],
        "unlock": True,
    }
    assert client.post("/projects/fs07c/changes", json=body).status_code == 200
    revs = client.get("/view/revisions", params={"project": "fs07c"}).json()
    assert revs[0]["number"] == 2 and revs[0]["changes"][0]["after"]["display_value"] == pytest.approx(47)
    ev2 = client.post("/view/evaluate", json={"project": "fs07c", "save": True}).json()
    assert ev2["requirements"]["project_revision"] == 2 and ev2["requirements"]["counts"]["warn"] == 5


def test_scenarios_and_compare(client: TestClient) -> None:
    assert [s["id"] for s in client.get("/view/scenarios", params={"project": "fs07c"}).json()] == ["base"]
    sc = client.post(
        "/view/scenarios", json={"project": "fs07c", "name": "LLTD %48", "author": "t", "description": "dene"}
    ).json()
    assert sc["id"] == "lltd_48" and sc["overrides"] == 0
    body = {
        "reason": "LLTD 48",
        "author": "t",
        "scope": "lltd_48",
        "changes": [{"param_id": "targets.lltd_front", "value": 48, "unit": "percent", "source": "design_target"}],
    }
    assert client.post("/projects/fs07c/changes", json=body).status_code == 200
    # kopyalayarak ikinci senaryo, aynı adla çakışma çözülür
    sc2 = client.post(
        "/view/scenarios", json={"project": "fs07c", "name": "LLTD %48", "author": "t", "copy_from": "lltd_48"}
    ).json()
    assert sc2["id"] == "lltd_48_2" and sc2["overrides"] == 1
    rows = client.get("/view/parameters", params={"project": "fs07c", "scenario": "lltd_48"}).json()
    lltd = next(r for r in rows if r["id"] == "targets.lltd_front")
    assert lltd["overridden"] and lltd["display_value"] == pytest.approx(48) and lltd["base_display_value"] == 52
    c = client.post("/view/compare", json={"project": "fs07c", "scenarios": ["base", "lltd_48"]}).json()
    assert [p["id"] for p in c["parameters"]] == ["targets.lltd_front"]
    changed = {r["id"]: [x["status"] for x in r["cells"]] for r in c["requirements"] if r["status_differs"]}
    assert changed == {"vd.local_understeer_near_limit": ["pass", "warn"], "vd.braked_entry_balance": ["pass", "warn"]}
    assert all(o["differs"] is False for o in c["outputs"] if o["id"].startswith("static_loads."))
    # farkı kaldır: senaryo temele döner
    rm = {
        "reason": "temele dön",
        "author": "t",
        "scope": "lltd_48",
        "changes": [{"param_id": "targets.lltd_front", "remove": True, "source": "design_target"}],
    }
    assert client.post("/projects/fs07c/changes", json=rm).status_code == 200
    c2 = client.post("/view/compare", json={"project": "fs07c", "scenarios": ["base", "lltd_48"]}).json()
    assert c2["parameters"] == [] and not any(r["value_differs"] for r in c2["requirements"])
    assert client.post("/view/compare", json={"project": "fs07c", "scenarios": ["yok"]}).status_code == 422
    assert client.post("/view/compare", json={"project": "fs07c", "scenarios": []}).status_code == 422


def test_advisor_endpoints(client: TestClient) -> None:
    r = client.post("/view/suggest", json={"project": "fs07c", "requirement": "vd.steering_wheel_angle_target"}).json()
    assert any(s["found"] for s in r["suggestions"])
    w = client.post(
        "/view/sweep", json={"project": "fs07c", "param": "brakes.balance_bar_front", "lo": 50, "hi": 70, "points": 11}
    ).json()
    assert len(w["xs"]) == 11 and w["unit_label"] == "%" and w["all_pass"]
    assert client.post("/view/sweep", json={"project": "fs07c", "param": "tire.model_file"}).status_code == 422
    assert client.post("/view/suggest", json={"project": "fs07c", "requirement": "x"}).status_code == 422


def test_vector_change_and_derived(client: TestClient) -> None:
    d = client.get("/view/derived", params={"project": "fs07c"}).json()
    assert d["available"] and sum(r["differs"] for r in d["rows"]) == 8
    body = {
        "reason": "rot iç mafsalı",
        "author": "t",
        "changes": [
            {
                "param_id": "hardpoints.front_tie_rod_inner",
                "value": [-118, 200, 160],
                "unit": "mm",
                "source": "estimated",
            }
        ],
        "unlock": True,
    }
    assert client.post("/projects/fs07c/changes", json=body).status_code == 200
    row = next(
        r
        for r in client.get("/view/parameters", params={"project": "fs07c"}).json()
        if r["id"] == "hardpoints.front_tie_rod_inner"
    )
    assert row["display_value"] == pytest.approx([-118, 200, 160]) and row["kind"] == "vector3"
    bad = {**body, "changes": [{**body["changes"][0], "value": [0, 0, 5000]}]}
    assert client.post("/projects/fs07c/changes", json=bad).status_code == 422
    ev = client.post("/view/evaluate", json={"project": "fs07c", "save": False}).json()
    bump = next(r for r in ev["requirements"]["results"] if r["id"] == "vd.bump_steer")
    assert bump["status"] == "fail"


def test_placeholders_mark_results_provisional(client: TestClient, fs07c: ProjectSession) -> None:
    from vep_core.project.placeholders import fill_placeholders

    added, kept = fill_placeholders(fs07c, "fs07c_rear_hardpoints", "test", unlock=True)
    assert len(added) == 10 and kept == []
    assert fill_placeholders(fs07c, "fs07c_rear_hardpoints", "test") == ([], added)
    assert "V9" not in fs07c.locks()  # V9 açıldı; ondan sonra gelen VD gate'i yok, başka kilit açılmadı
    assert len(fs07c.locks()) == 17  # var olana dokunmaz
    rows = {r["id"]: r for r in client.get("/view/parameters", params={"project": "fs07c"}).json()}
    assert rows["hardpoints.rear_toe_link_inner"]["source"] == "placeholder"
    ev = client.post("/view/evaluate", json={"project": "fs07c", "save": False}).json()
    assert ev["requirements"]["counts"]["not_evaluated"] == 2  # rocker noktaları henüz yok (K-021)
    added_r, _ = fill_placeholders(fs07c, "fs07c_rockers", "test", unlock=True)
    assert len(added_r) == 8
    # FS07C'de pushrod alt salıncağa bağlı (K-022); yer tutucu rocker buna göre çözüldü
    with fs07c.change(reason="Pushrod alt salıncakta", author="test", unlock=True) as cs:
        for ax in ("front", "rear"):
            cs.set(f"hardpoints.{ax}_pushrod_mount", "lower_arm", source=DataSource.DESIGN_TARGET)
    ev = client.post("/view/evaluate", json={"project": "fs07c", "save": False}).json()
    assert ev["requirements"]["counts"]["not_evaluated"] == 0
    res = {r["id"]: r for r in ev["requirements"]["results"]}
    # yer tutucu rocker girilen MR'ye göre çözüldü: tutarlılık geçer ama geçici
    assert res["hardpoints.motion_ratio_front"]["status"] == "pass"
    assert len(res["hardpoints.motion_ratio_front"]["provisional"]) == 4
    assert len(res["hardpoints.motion_ratio_rear"]["provisional"]) == 14  # arka köşe 10 + rocker 4
    assert len(res["vd.rear_bump_steer"]["provisional"]) == 10
    assert res["vd.rear_bump_steer"]["status"] == "pass"
    assert res["vd.bump_steer"]["provisional"] == []  # ön köşe yer tutucuya dayanmıyor
    assert len(res["vd.understeer_band_with_both_roll_steer"]["provisional"]) == 10
    mods = {m["module_id"]: m for m in ev["analysis"]["modules"]}
    assert len(mods["rear_suspension_kinematics"]["placeholder_inputs"]) == 10
    assert mods["suspension_kinematics"]["placeholder_inputs"] == []
    der = client.get("/view/derived", params={"project": "fs07c"}).json()
    rear = [r for r in der["rows"] if r["param_id"].endswith("_rear")]
    assert len(rear) == 2 and all(len(r["provisional"]) == 10 for r in rear)
    cur = client.get("/view/curves", params={"project": "fs07c"}).json()
    assert len(cur["bump_z_mm"]) == 25 and cur["front"]["provisional"] == []
    assert len(cur["rear"]["provisional"]) == 10
    assert max(abs(x) for x in cur["rear"]["toe"]) < 0.02  # yer tutucu sıfır bump steer için çözüldü
    # yalpa: dış teker kamberi yalpayla artar (pozitife gider), iç teker azalır
    ro, ri = cur["front"]["roll_outer_camber"], cur["front"]["roll_inner_camber"]
    assert ro[-1] > ro[0] and ri[-1] < ri[0]


def test_project_management_from_ui(client: TestClient, fs07c: ProjectSession) -> None:
    import json

    from tests.conftest import REF

    tires = client.get("/tires").json()
    assert tires[0]["name"].endswith(".tir") and "Pirelli" in tires[0]["description"]
    assert client.get("/placeholder-sets").json()[0]["id"] == "fs07c_rear_hardpoints"

    # boş proje: bütün katalog "girilmedi", modüller eksik girdiyi raporlar
    r = client.post("/projects", json={"name": "FS08 Ön çalışma", "vehicle": {"season": "2027"}})
    assert r.status_code == 200 and r.json()["path"] == "fs08_on_calisma"
    assert client.post("/projects", json={"name": "FS08 Ön çalışma"}).json()["path"] == "fs08_on_calisma_2"
    assert client.post("/projects", json={"name": ""}).status_code == 422
    rows = client.get("/view/parameters", params={"project": "fs08_on_calisma"}).json()
    assert len(rows) == 169 and all(x["missing"] for x in rows)
    mass = next(x for x in rows if x["id"] == "vehicle.mass_total")
    assert "static_loads" in mass["used_by"] and mass["unit_label"] == "kg" and mass["display_value"] is None
    ev = client.post("/view/evaluate", json={"project": "fs08_on_calisma", "save": False}).json()
    assert ev["requirements"]["counts"]["pass"] == 0 and ev["requirements"]["counts"]["not_evaluated"] > 50
    body = {
        "reason": "ilk değer",
        "author": "t",
        "changes": [{"param_id": "vehicle.mass_total", "value": 280, "unit": "kg", "source": "design_target"}],
    }
    assert client.post("/projects/fs08_on_calisma/changes", json=body).status_code == 200
    rows = {x["id"]: x for x in client.get("/view/parameters", params={"project": "fs08_on_calisma"}).json()}
    assert rows["vehicle.mass_total"].get("missing") is None and rows["vehicle.mass_total"]["display_value"] == 280

    # lastik dosyası: bozuk dosya reddedilir, paketteki atanır
    bad = {"project": "fs08_on_calisma", "author": "t", "name": "x.tir", "text": "çöp"}
    assert client.post("/view/tire", json=bad).status_code == 422
    ok = {"project": "fs08_on_calisma", "author": "t", "builtin": tires[0]["name"]}
    r = client.post("/view/tire", json=ok)
    assert r.status_code == 200 and r.json()["revision"] == 2
    rows = {x["id"]: x for x in client.get("/view/parameters", params={"project": "fs08_on_calisma"}).json()}
    assert rows["tire.model_file"]["si_value"] == r.json()["asset"]["id"]
    assert client.post("/view/tire", json=ok).status_code == 200  # aynı dosya: varlık tekrar eklenmez

    # Gate VD içe aktarma, yüklenen .tir metniyle
    gv = json.loads((REF / "gatevd_fs07c_project.json").read_text(encoding="utf-8"))
    tir_text = (Path(fs07c.asset_path(fs07c.resolve()["tire.model_file"].value))).read_text(encoding="utf-8")  # type: ignore[arg-type]
    r = client.post(
        "/projects/import-gatevd",
        json={"name": "FS07C kopya", "author": "t", "gatevd": gv, "tire": {"name": "lastik.tir", "text": tir_text}},
    )
    assert r.status_code == 200, r.text
    assert r.json()["path"] == "fs07c_kopya" and r.json()["report"]["mapped"] > 140
    assert (
        client.post("/projects/import-gatevd", json={"name": "Bozuk", "author": "t", "gatevd": {"x": 1}}).status_code
        == 422
    )
    assert "bozuk" not in [x["path"] for x in client.get("/projects").json()]  # yarım proje kalmaz

    # yer tutucu seti
    ph = {"project": "fs07c_kopya", "set": "fs07c_rear_hardpoints", "author": "t"}
    r = client.post("/view/placeholders", json=ph)
    assert r.status_code == 409 and r.json()["detail"]["gates"] == ["V9"]  # içe aktarılan V9 kilitli
    r = client.post("/view/placeholders", json=ph | {"unlock": True})
    assert r.status_code == 200 and len(r.json()["added"]) == 10
    assert (
        client.post("/view/placeholders", json={"project": "fs07c_kopya", "set": "yok", "author": "t"}).status_code
        == 422
    )
    pl = {x["path"]: x for x in client.get("/projects").json()}
    assert pl["fs07c_kopya"]["placeholders"] == 10 and pl["fs07c_kopya"]["parameters"] == 159


def test_gate_endpoints(client: TestClient) -> None:
    g = client.get("/view/gates", params={"project": "fs07c"}).json()
    assert len(g["gates"]) == 18 and len(g["locked"]) == 18 and g["departments"][0]["name"] == "Araç dinamiği"
    v9 = next(x for x in g["gates"] if x["id"] == "V9")
    assert v9["stale"] and len(v9["params"]) == 30
    r = client.post("/view/gates/unlock", json={"project": "fs07c", "gate": "V8", "author": "t", "reason": "kol boyu"})
    assert r.status_code == 200 and r.json()["opened"] == ["V8", "V9"]
    assert (
        client.post(
            "/view/gates/unlock", json={"project": "fs07c", "gate": "V8", "author": "t", "reason": "xx"}
        ).status_code
        == 422
    )
    r = client.post("/view/gates/lock", json={"project": "fs07c", "gate": "V8", "author": "t", "note": "simit kabul"})
    assert r.status_code == 200 and r.json()["accepted_warnings"] == ["vd.steering_wheel_angle_realized"]
    assert client.post("/view/gates/lock", json={"project": "fs07c", "gate": "V9", "author": "t"}).status_code == 422
    rows = {x["id"]: x for x in client.get("/view/parameters", params={"project": "fs07c"}).json()}
    assert rows["steering.arm_length"]["gate"] == "V8" and rows["steering.arm_length"]["gate_locked"]
    assert (
        rows["hardpoints.front_tie_rod_inner"]["gate"] == "V9"
        and not rows["hardpoints.front_tie_rod_inner"]["gate_locked"]
    )
    revs = client.get("/view/revisions", params={"project": "fs07c"}).json()
    assert revs[0]["lock_changes"] == [{"gate": "V8", "name": "Dir. kinematiği", "locked": True}]
    assert "1 uyarı kabul edildi" in revs[0]["reason"]


def test_kinematic_poses(client: TestClient, fs07c: ProjectSession) -> None:
    d = client.post("/view/poses", json={"project": "fs07c"}).json()
    f = d["front"]
    assert len(d["z_mm"]) == 13 and len(f["poses"]) == 13 and d["rear"]["error"] == "10 girdi eksik"
    mid = f["poses"][6]
    assert mid["z_mm"] == 0 and mid["lower_ball_joint"] == pytest.approx(f["points"]["lower_ball_joint"], abs=1e-9)
    assert mid["wheel_center"] == pytest.approx([0, 0.625, 0.23], abs=1e-9)
    assert f["poses"][-1]["wheel_center"][2] == pytest.approx(0.26, abs=1e-6)  # +30 mm tekerlek yolu
    # önizleme: rotu 25 mm alçaltmak bump steer üretir, projeye yazılmaz
    rev = client.get("/view/summary", params={"project": "fs07c"}).json()["revision"]
    p = client.post(
        "/view/poses",
        json={"project": "fs07c", "overrides": {"hardpoints.front_tie_rod_inner": [-0.118, 0.2, 0.15]}},
    ).json()
    assert abs(p["front"]["poses"][-1]["toe"]) > 10 * abs(f["poses"][-1]["toe"])
    assert p["overrides"] == ["hardpoints.front_tie_rod_inner"]
    assert client.get("/view/summary", params={"project": "fs07c"}).json()["revision"] == rev
    assert client.post("/view/poses", json={"project": "fs07c", "overrides": {"yok.x": 1}}).status_code == 422


def test_poses_carry_link_loads(client: TestClient, fs07c: ProjectSession) -> None:
    """3B görünümdeki yükler analizdeki link_loads çıktılarının aynısı; önizleme değişikliği yükleri değiştirir."""
    from vep_core.modules import default_engine

    rec = default_engine().run(fs07c.resolve(), asset_resolver=fs07c.asset_path)
    d = client.post("/view/poses", json={"project": "fs07c"}).json()
    L = d["front"]["loads"]
    assert [c["id"] for c in L["cases"]] == ["cornering", "braking", "bump"]
    assert [m["id"] for m in L["members"]][-1] == "pushrod"
    for c in ("cornering", "braking", "bump"):
        for m, v in L["forces"][c].items():
            assert v == pytest.approx(rec.output(f"link_loads.{c}_{m}"), rel=1e-12), (c, m)
    assert L["provisional"] == []
    assert d["rear"]["loads"] is None and "hesaplanamadı" in d["rear"]["loads_error"]
    p = client.post(
        "/view/poses",
        json={"project": "fs07c", "overrides": {"hardpoints.front_pushrod_outer": [-0.01, 0.5, 0.12]}},
    ).json()
    assert p["front"]["loads"]["forces"]["bump"]["pushrod"] != pytest.approx(L["forces"]["bump"]["pushrod"])
    q = client.post(
        "/view/poses",
        json={"project": "fs07c", "overrides": {"hardpoints.rear_toe_link_inner": [-1.5, 0.2, 0.15]}},
    ).json()
    assert "rear_toe_link_inner" in q["loads_note"]


def test_project_export_zip(client: TestClient, fs07c: ProjectSession) -> None:
    import io
    import zipfile

    r = client.get("/projects/fs07c/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="fs07c_r' in r.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert "fs07c/project.json" in names and any(n.startswith("fs07c/revisions/") for n in names)
    assert client.get("/projects/../x/export").status_code in (400, 404)


def test_mechanism_template_sweep_and_save(client: TestClient, fs07c: ProjectSession) -> None:
    """K-023: şablon, serbestlik, süpürme (yerleşik çözücüyle fark), taslak, kaydetme ve şablona dönme."""
    v = client.get("/view/mechanism", params={"project": "fs07c", "axle": "front"}).json()
    assert v["stored"] is False and v["errors"] == []
    assert v["analysis"]["dof"] == 2 and v["analysis"]["redundant"] == 0 and v["analysis"]["drivers"] == 2
    assert {p["id"] for p in v["mechanism"]["parts"]} == {"chassis", "lower_arm", "upper_arm", "upright", "rack"}
    assert v["point_info"]["lower_ball_joint"] == {
        "source": "param",
        "param": "hardpoints.front_lower_ball_joint",
        "missing": False,
        "provisional": False,
    }
    sw = client.post(
        "/view/mechanism/sweep",
        json={
            "project": "fs07c",
            "axle": "front",
            "driver": "wheel_travel",
            "start": -0.03,
            "stop": 0.03,
            "step": 0.01,
        },
    ).json()
    assert len(sw["poses"]) == 7 and all(p is not None for p in sw["poses"])
    assert sw["reference"]["max_diff"]["toe"] < 1e-9 and sw["reference"]["max_diff"]["camber"] < 1e-9
    # taslak: alt rotili döner joint yap → mekanizma kilitlenir (serbestlik düşer), hiçbir şey kaydedilmez
    m = v["mechanism"]
    m2 = {
        **m,
        "joints": [
            {**j, "type": "revolute", "axis": ["lower_front_pivot", "lower_rear_pivot"]}
            if j["id"] == "lower_ball_joint"
            else j
            for j in m["joints"]
        ],
    }
    c = client.post("/view/mechanism/check", json={"project": "fs07c", "mechanism": m2}).json()
    assert c["draft"] is True and c["analysis"]["dof"] < 2
    bad = {**m, "joints": [*m["joints"], {**m["joints"][0], "id": "x", "part_j": "yok"}]}
    assert (
        "bilinmeyen parça yok"
        in client.post("/view/mechanism/check", json={"project": "fs07c", "mechanism": bad}).json()["errors"][0]
    )
    rev = fs07c.project.revision
    # kaydet: eski revizyonla 409, sebeple yeni revizyon
    named = {**m, "name": "FS07C ön köşe (ekip modeli)"}
    stale = client.post(
        "/view/mechanism/save",
        json={"project": "fs07c", "mechanism": named, "reason": "ekip modeli", "author": "t", "base_revision": rev - 1},
    )
    assert stale.status_code == 409
    r = client.post(
        "/view/mechanism/save",
        json={"project": "fs07c", "mechanism": named, "reason": "ekip modeli", "author": "t", "base_revision": rev},
    ).json()
    assert r["changed"] and r["revision"] == rev + 1 and r["view"]["stored"] is True
    s2 = ProjectSession.open(fs07c.folder)
    assert s2.verify() == []
    last = s2.revisions()[-1]
    assert last.mechanism_changes[0].mechanism_id == "front_corner" and last.mechanism_changes[0].before is None
    again = client.post(
        "/view/mechanism/save", json={"project": "fs07c", "mechanism": named, "reason": "aynı", "author": "t"}
    ).json()
    assert again["changed"] is False and again["revision"] == rev + 1
    back = client.post(
        "/view/mechanism/save", json={"project": "fs07c", "mechanism": None, "reason": "şablona dön", "author": "t"}
    ).json()
    assert back["changed"] and back["view"]["stored"] is False
    assert (
        client.post(
            "/view/mechanism/save", json={"project": "fs07c", "mechanism": bad, "reason": "bozuk", "author": "t"}
        ).status_code
        == 422
    )


def test_mechanism_loads(client: TestClient, fs07c: ProjectSession) -> None:
    """K-024: yerleşik yük durumu ile şablonun yük çözümü, yerleşik 6×6 ile aynı; özel kuvvet; eksik veri 422."""
    r = client.post("/view/mechanism/loads", json={"project": "fs07c", "axle": "front", "case": "bump"}).json()
    assert r["messages"] == [] and r["contact_force"][2] > 0
    for row in r["reference"]:
        assert row["diff"] == pytest.approx(0, abs=1e-3), row
    assert [s["id"] for s in r["springs"]] == ["pushrod"]  # rocker yok: pushrod şasiye dayalı
    assert r["drivers"][0]["id"] == "rack_travel"
    c = client.post("/view/mechanism/loads", json={"project": "fs07c", "case": "custom", "force": [0, 0, 1000]}).json()
    assert c["reference"] is None and c["springs"][0]["axial"] < 0  # düşey yük pushrod'u basar
    assert client.post("/view/mechanism/loads", json={"project": "fs07c", "case": "custom"}).status_code == 422
    rear = client.post("/view/mechanism/loads", json={"project": "fs07c", "axle": "rear", "case": "bump"})
    assert rear.status_code == 422  # bu projede arka sert noktalar yok


def test_mechanism_compliance(client: TestClient, fs07c: ProjectSession) -> None:
    """K-025: sertliksiz tanımda açık hata; yer tutucu sertliklerle esneklik analizi; taslak kaydedilmez."""
    no = client.post("/view/mechanism/compliance", json={"project": "fs07c", "case": "cornering"})
    assert no.status_code == 422 and "Sertliği tanımlı eleman yok" in no.json()["detail"]
    m = client.post("/view/mechanism/stiffness-placeholders", json={"project": "fs07c"}).json()
    st = {j["id"]: j["stiffness"] for j in m["joints"]}
    assert st["lower_arm_pivot"]["radial"] == 2e7 and st["lower_arm_pivot"]["source"] == "placeholder"
    assert st["rack_slide"] is None  # kremayer rijit kalır
    assert st["tie_rod"]["axial"] > 1e7
    r = client.post("/view/mechanism/compliance", json={"project": "fs07c", "case": "cornering", "mechanism": m}).json()
    assert r["placeholder"] is True
    # bu projede rocker yok: şablondaki pushrod yay elemanının sertliği yok → serbest kabul edildi uyarısı
    assert r["messages"] == ["Yay elemanlarının sertliği yok: esneklik analizinde serbest kabul edildi"]
    assert abs(r["wheel_delta"]["toe"]) > 0 and abs(r["wheel_delta"]["center"][2]) < 1e-9
    assert {e["kind"] for e in r["elements"]} >= {"bushing", "link"}
    assert client.get("/view/mechanism", params={"project": "fs07c"}).json()["stored"] is False


def test_xref_and_mechanism_drift(client: TestClient, fs07c: ProjectSession) -> None:
    """K-026: Bknz dizini; kayıtlı mekanizma pushrod bağlantısı değişince şablondan sapma raporlar."""
    x = client.get("/view/xref").json()
    assert x["schema"] == "vep.xref/1" and x["nodes"]["gate:V5"]["page"] == "gates"
    labels = {g["label"] for g in x["nodes"]["param:vehicle.track_front"]["rel"]}
    assert {"Kullanan modüller", "Kilitleyen gate"} <= labels
    from vep_core.project.placeholders import fill_placeholders

    fill_placeholders(fs07c, "fs07c_rockers", "test", unlock=True)
    v = client.get("/view/mechanism", params={"project": "fs07c"}).json()
    assert v["drift"] == []  # kaydedilmemiş şablon
    saved = client.post(
        "/view/mechanism/save",
        json={"project": "fs07c", "mechanism": v["template"], "reason": "test", "author": "t"},
    )
    assert saved.status_code == 200, saved.text
    assert client.get("/view/mechanism", params={"project": "fs07c"}).json()["drift"] == []
    pv = fs07c.resolve("base").get("hardpoints.front_pushrod_mount")
    cur = pv.value if pv else "upright"
    other = "upright" if cur != "upright" else "lower_arm"
    r = client.post(
        "/projects/fs07c/changes",
        json={
            "reason": "mount",
            "author": "t",
            "unlock": True,
            "changes": [{"param_id": "hardpoints.front_pushrod_mount", "value": other, "source": "estimated"}],
        },
    )
    assert r.status_code == 200, r.text
    d = client.get("/view/mechanism", params={"project": "fs07c"}).json()["drift"]
    assert d and "pushrod" in d[0], d
