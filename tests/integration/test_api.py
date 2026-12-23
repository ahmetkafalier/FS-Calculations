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
