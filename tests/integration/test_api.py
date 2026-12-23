import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vep_api.app import app
from vep_core.project import ProjectSession


@pytest.fixture
def client(fs07c: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("VEP_WORKSPACE", str(fs07c.folder.parent))
    return TestClient(app)


def test_health_modules_catalog(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    ids = [m["id"] for m in client.get("/modules").json()]
    assert len(ids) == 20 and {"steering_effort", "powertrain", "acceleration", "roll_stiffness"} <= set(ids)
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
    r = client.post("/projects/fs07c/changes", json=body | {"reason": "deneme"})
    assert r.status_code == 200 and r.json()["number"] == 2
    bad = body | {
        "reason": "hatalı birim",
        "changes": [{"param_id": "vehicle.wheelbase", "value": 1, "unit": "kg", "source": "measured"}],
    }
    assert client.post("/projects/fs07c/changes", json=bad).status_code == 422


def test_analysis_is_saved_with_provenance(client: TestClient, fs07c: ProjectSession) -> None:
    r = client.post("/projects/fs07c/analyses", json={})
    assert r.status_code == 200
    rec = r.json()
    assert rec["status"] in ("success", "warning")
    assert rec["project_revision"] == 1 and len(rec["parameter_set_hash"]) == 64
    bal = next(x for x in rec["runs"] if x["module_id"] == "steady_state_balance")
    assert bal["outputs"]["steady_state_balance.limit_balance"] / 9.81 == pytest.approx(-0.022, abs=0.002)
    assert bal["equations"] and bal["assumptions"] and bal["references"]
    assert bal["input_sources"]["design_target"] == 2
    assert all(r["status"] in ("success", "warning") for r in rec["runs"])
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
    assert client.get("/projects").json() == [{"path": "fs07c", "name": "FS07C", "revision": 1}]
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
    assert mods[0]["module_id"] == "static_loads" and len(mods) == 20
    k = next(o for m in mods for o in m["outputs"] if o["id"] == "steady_state_balance.understeer_gradient")
    assert k["unit_label"] == "°/g" and k["display_value"] == pytest.approx(-0.0634, abs=5e-4)
    r = next(x for x in ev["requirements"]["results"] if x["id"] == "vd.steering_wheel_angle_target")
    assert r["status"] == "warn" and r["unit_label"] == "°" and r["bounds"][0]["display_limit"] == pytest.approx(120)
    body = {
        "reason": "arayüz testi",
        "author": "t",
        "changes": [{"param_id": "targets.lltd_front", "value": 47, "unit": "percent", "source": "design_target"}],
    }
    assert client.post("/projects/fs07c/changes", json=body).status_code == 200
    revs = client.get("/view/revisions", params={"project": "fs07c"}).json()
    assert revs[0]["number"] == 2 and revs[0]["changes"][0]["after"]["display_value"] == pytest.approx(47)
    ev2 = client.post("/view/evaluate", json={"project": "fs07c", "save": True}).json()
    assert ev2["requirements"]["project_revision"] == 2 and ev2["requirements"]["counts"]["warn"] == 5
