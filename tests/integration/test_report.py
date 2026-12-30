"""Rapor: bölümler, izlenebilirlik, kaçış, senaryo bölümü."""

from pathlib import Path

import pytest

from tests.conftest import REF, TIR, needs_tir
from vep_core.calc import Engine
from vep_core.cli import main
from vep_core.params import DataSource
from vep_core.project import ProjectError, ProjectSession, parameter_set_hash
from vep_core.report import build_report


def test_report_sections_and_traceability(fs07c: ProjectSession, engine: Engine) -> None:
    h = build_report(fs07c, engine, sweeps=("targets.lltd_front",), author="<script>x</script>")
    for sec in (
        "1. Özet",
        "2. Temel sonuçlar",
        "3. Gereksinimler",
        "Uygun aralıklar",
        "Hesap modülleri",
        "Köşe mekanizmaları",
        "Parametreler",
        "Veri kaynakları ve doğrulama",
        "Revizyon geçmişi",
    ):
        assert sec in h, sec
    assert "Senaryo karşılaştırması" not in h
    assert parameter_set_hash(fs07c.resolve()) in h  # her sayı bu parametre setine bağlı
    assert "&lt;script&gt;x&lt;/script&gt;" in h and "<script>x</script>" not in h
    assert "Ölçülmüş parametre yok" in h and "Doğrulanmamış modüller" in h
    assert "51,5" in h or "51,6" in h  # LLTD için "hepsi geçiyor" alt sınırı
    assert h.count("<h2") == 9
    assert "Serbestlik" in h and "Kayıtlı tanımlarda sertlik yok" in h  # K-026


def test_report_with_scenarios(fs07c: ProjectSession, engine: Engine) -> None:
    fs07c.add_scenario("l48", "LLTD %48")
    with fs07c.change("dene", "t", "l48") as cs:
        cs.set("targets.lltd_front", 0.48, source=DataSource.DESIGN_TARGET)
    h = build_report(fs07c, engine, compare_with=["l48"], sweeps=())
    assert "4. Senaryo karşılaştırması" in h and "LLTD %48" in h and "Limite yakın yerel K" in h
    with pytest.raises(ProjectError):
        build_report(fs07c, engine, scenario="yok", sweeps=())


@needs_tir
def test_report_cli_and_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "p"
    assert (
        main(
            [
                "import-gatevd",
                str(REF / "gatevd_fs07c_project.json"),
                str(folder),
                "--name",
                "FS07C",
                "--author",
                "t",
                "--tire",
                str(TIR),
            ]
        )
        == 0
    )
    out = tmp_path / "r.html"
    assert main(["report", str(folder), str(out), "--sweeps", "", "--author", "Ahmet"]) == 0
    assert "FS07C araç mühendisliği raporu" in out.read_text(encoding="utf-8")
    import os

    from fastapi.testclient import TestClient

    os.environ["VEP_WORKSPACE"] = str(tmp_path)
    from vep_api.app import app

    r = TestClient(app).get("/view/report", params={"project": "p", "sweeps": ""})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html") and "3. Gereksinimler" in r.text
    assert TestClient(app).get("/view/report", params={"project": "p", "scenario": "yok"}).status_code == 422
