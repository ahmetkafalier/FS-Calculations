from __future__ import annotations

from pathlib import Path

import pytest

from vep_core.modules import default_engine
from vep_core.project import ProjectSession
from vep_core.project.importers import import_gatevd

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "tests" / "reference"
TIR = ROOT / "src" / "vep_core" / "data" / "tires" / "pirelli_185_40R13_9Z0481_MF61.tir"


@pytest.fixture
def fs07c(tmp_path: Path) -> ProjectSession:
    """FS07C, Gate VD'de kilitlenen son tasarım (MF 6.1, LLTD %52)."""
    s, _ = import_gatevd(
        REF / "gatevd_fs07c_project.json", tmp_path / "fs07c", name="FS07C", author="test", tire_file=TIR
    )
    return s


@pytest.fixture
def engine():  # type: ignore[no-untyped-def]
    return default_engine()
