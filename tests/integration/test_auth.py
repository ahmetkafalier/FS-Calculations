"""K-018: takım şifresi ve eşzamanlı yazma."""

import threading

import pytest
from fastapi.testclient import TestClient

from vep_api import auth
from vep_api.app import app
from vep_core.project import ProjectSession


@pytest.fixture
def ws(fs07c: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> ProjectSession:
    monkeypatch.setenv("VEP_WORKSPACE", str(fs07c.folder.parent))
    auth.reset_failures()
    return fs07c


def test_no_password_means_open(ws: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VEP_TEAM_PASSWORD", raising=False)
    c = TestClient(app)
    assert c.get("/view/summary", params={"project": "fs07c"}).status_code == 200
    assert c.get("/auth/status").json() == {"enabled": False, "authenticated": True}


def test_team_password(ws: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VEP_TEAM_PASSWORD", "fs07c-takim")
    c = TestClient(app)
    assert c.get("/health").status_code == 200  # açık
    for path in ("/projects", "/view/summary?project=fs07c", "/tires", "/catalog"):
        assert c.get(path).status_code == 401, path
    assert c.post("/view/evaluate", json={"project": "fs07c"}).status_code == 401
    assert c.get("/auth/status").json() == {"enabled": True, "authenticated": False}
    assert c.post("/auth/login", json={"password": "yanlis"}).status_code == 401
    r = c.post("/auth/login", json={"password": "fs07c-takim"})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/view/summary", params={"project": "fs07c"}).status_code == 200
    # sahte ya da süresi geçmiş çerez
    exp = auth.issue(now=0)
    assert not auth.valid(exp) and not auth.valid("123.abc") and not auth.valid("bozuk")
    # şifre değişince oturum düşer
    monkeypatch.setenv("VEP_TEAM_PASSWORD", "yeni-sifre")
    assert c.get("/projects").status_code == 401
    c.post("/auth/logout")
    assert c.get("/auth/status").json()["authenticated"] is False


def test_password_rate_limit(ws: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VEP_TEAM_PASSWORD", "dogru")
    c = TestClient(app)
    for _ in range(8):
        assert c.post("/auth/login", json={"password": "x"}).status_code == 401
    assert c.post("/auth/login", json={"password": "dogru"}).status_code == 429  # doğru şifre de bekler


def test_stale_revision_is_rejected(ws: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VEP_TEAM_PASSWORD", raising=False)
    c = TestClient(app)
    body = {
        "reason": "hava yoğunluğu",
        "author": "a",
        "changes": [{"param_id": "environment.air_density", "value": 1.2, "source": "measured"}],
        "base_revision": 1,
    }
    assert c.post("/projects/fs07c/changes", json=body).status_code == 200  # rev 2
    r = c.post("/projects/fs07c/changes", json=body | {"author": "b"})  # b hâlâ rev 1'i görüyor
    assert r.status_code == 409 and r.json()["detail"]["stale"] and r.json()["detail"]["revision"] == 2
    g = c.post(
        "/view/gates/unlock",
        json={"project": "fs07c", "gate": "V9", "author": "b", "reason": "xxx", "base_revision": 1},
    )
    assert g.status_code == 409


def test_concurrent_writes_are_serialized(ws: ProjectSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VEP_TEAM_PASSWORD", raising=False)
    c = TestClient(app)
    ws.add_scenario("es", "Eşzamanlı")  # kilitsiz kapsam
    ids = ["targets.lltd_front", "brakes.balance_bar_front", "aero.balance_front", "vehicle.cg_height"]
    vals = [50, 60, 45, 280]
    units = ["percent", "percent", "percent", "mm"]
    codes: list[int] = []

    def put(i: int) -> None:
        body = {
            "reason": f"eşzamanlı {i}",
            "author": f"k{i}",
            "scope": "es",
            "changes": [{"param_id": ids[i], "value": vals[i], "unit": units[i], "source": "estimated"}],
        }
        codes.append(c.post("/projects/fs07c/changes", json=body).status_code)

    ts = [threading.Thread(target=put, args=(i,)) for i in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert codes == [200] * 4
    s = ProjectSession.open(ws.folder)  # zincir bozuksa open() hata verir
    assert s.project.revision == 5 and [r.number for r in s.revisions()] == [1, 2, 3, 4, 5]
    assert set(s.project.scenarios["es"].overrides) == set(ids)
