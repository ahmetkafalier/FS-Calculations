from pathlib import Path

import pytest

from tests.conftest import REF, TIR, needs_tir
from vep_core.cli import main


@needs_tir
def test_cli_end_to_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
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
    assert main(["analyze", str(folder)]) == 1  # arka sert noktalar yok
    out = capsys.readouterr().out
    assert "Zorunlu girdi eksik: hardpoints.rear_" in out
    assert main(["fill-placeholders", str(folder), "--author", "t"]) == 2  # V9 kilitli
    assert "--unlock" in capsys.readouterr().out
    assert main(["fill-placeholders", str(folder), "--author", "t", "--unlock"]) == 0
    assert "18 parametre yer tutucuyla dolduruldu" in capsys.readouterr().out  # arka köşe + rocker setleri
    # pushrod bağlantısı (K-022): geçersiz seçenek reddedilir, FS07C alt salıncak
    common = ["--source", "design_target", "--reason", "Pushrod alt salıncakta", "--author", "t"]
    assert main(["set", str(folder), "hardpoints.front_pushrod_mount", "chassis", *common]) == 2
    assert "geçerli bir seçenek değil" in capsys.readouterr().out
    for ax in ("front", "rear"):
        assert main(["set", str(folder), f"hardpoints.{ax}_pushrod_mount", "lower_arm", *common, "--unlock"]) == 0
    assert "(revizyon" in capsys.readouterr().out
    assert main(["analyze", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "rear_suspension_kinematics 1.0.0 (unverified) GEÇİCİ: 10 yer tutucu girdi" in out
    assert "steady_state_balance.limit_balance" in out and "°/g" in out
    assert list((folder / "runs").glob("*.json"))
    assert main(["revisions", str(folder)]) == 0
    assert "Gate VD projesinden içe aktarma" in capsys.readouterr().out
    assert main(["params", str(folder), "--units", "si"]) == 0
    capsys.readouterr()
    assert main(["check", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "88 gereksinim: 86 geçti, 2 uyarı, 0 kaldı" in out and "simit" in out
    assert "8 sonuç GEÇİCİ: 18 yer tutucu parametreye dayanıyor" in out
    assert list((folder / "runs").glob("requirements_*.json"))
    out_json = tmp_path / "snap.json"
    assert main(["snapshot", str(folder), str(out_json)]) == 0
    import json

    snap = json.loads(out_json.read_text(encoding="utf-8"))
    assert snap["schema"] == "vep.ui_snapshot/1" and len(snap["parameters"]) == 169
    assert snap["requirements"]["counts"]["pass"] == 86 and len(snap["analysis"]["modules"]) == 26
    assert snap["curves"]["rear"]["provisional"] and not snap["curves"]["front"]["provisional"]
