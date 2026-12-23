from pathlib import Path

import pytest

from tests.conftest import REF, TIR
from vep_core.cli import main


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
    assert main(["analyze", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "steady_state_balance.limit_balance" in out and "°/g" in out
    assert list((folder / "runs").glob("*.json"))
    assert main(["revisions", str(folder)]) == 0
    assert "Gate VD projesinden içe aktarma" in capsys.readouterr().out
    assert main(["params", str(folder), "--units", "si"]) == 0
    capsys.readouterr()
    assert main(["check", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "66 gereksinim: 64 geçti, 2 uyarı, 0 kaldı" in out and "simit" in out
    assert list((folder / "runs").glob("requirements_*.json"))
    out_json = tmp_path / "snap.json"
    assert main(["snapshot", str(folder), str(out_json)]) == 0
    import json

    snap = json.loads(out_json.read_text(encoding="utf-8"))
    assert snap["schema"] == "vep.ui_snapshot/1" and len(snap["parameters"]) == 139
    assert snap["requirements"]["counts"]["pass"] == 64 and len(snap["analysis"]["modules"]) == 20
