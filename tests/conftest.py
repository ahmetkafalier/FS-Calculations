from __future__ import annotations

import os
from pathlib import Path

import pytest

from vep_core.modules import default_engine
from vep_core.project import ProjectSession
from vep_core.project.importers import import_gatevd

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "tests" / "reference"
TIRES = ROOT / "src" / "vep_core" / "data" / "tires"


def _find_tir() -> Path:
    """Gizli lastik dosyası depoda yok: VEP_TEST_TIR ya da veri klasöründeki ilk .tir."""
    env = os.environ.get("VEP_TEST_TIR")
    return Path(env) if env else next(iter(sorted(TIRES.glob("*.tir"))), TIRES / "yok.tir")


TIR = _find_tir()
needs_tir = pytest.mark.skipif(not TIR.is_file(), reason="Lastik dosyası (.tir) yok; bkz. src/vep_core/data/tires")
# modül düzeyinde lastik yükleyen testler
collect_ignore = [] if TIR.is_file() else ["unit/test_convergence.py", "unit/test_tire_mf61.py"]


@pytest.fixture
def fs07c(tmp_path: Path) -> ProjectSession:
    """FS07C, Gate VD'de kilitlenen son tasarım (MF 6.1, LLTD %52)."""
    if not TIR.is_file():
        pytest.skip("Lastik dosyası (.tir) yok")
    s, _ = import_gatevd(
        REF / "gatevd_fs07c_project.json", tmp_path / "fs07c", name="FS07C", author="test", tire_file=TIR
    )
    return s


@pytest.fixture
def engine():  # type: ignore[no-untyped-def]
    return default_engine()
