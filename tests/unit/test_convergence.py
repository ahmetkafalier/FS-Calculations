"""Sayısal yakınsama: aks limiti ve slip çözümü, kaba kuvvet aramayla ve tolerans daraltmayla tutarlı."""

import math

import pytest

from tests.conftest import TIR
from vep_core.modules.tire_balance import _Axle, load_tire

T = load_tire(TIR)


def axle() -> _Axle:
    # FS07C ön aksı, LLTD %52
    return _Axle(
        T,
        125e3,
        595.9575,
        1191.915 / 9.81,
        0.52 * 73.343,
        1.25,
        math.radians(-1.5),
        0.55,
        0.5 * math.pi / 180 / 9.81,
        76e3,
    )


def test_peak_matches_dense_grid() -> None:
    a, ay = axle(), 15.0
    pk, _ = a.peak(ay)
    grid = max(a.force(math.radians(x / 50), ay) for x in range(1, 50 * 35))
    assert pk >= grid - 1e-6
    assert pk == pytest.approx(grid, rel=1e-6)


def test_limit_is_a_root_and_stable() -> None:
    a = axle()
    lim = a.limit()
    assert a.peak(lim)[0] == pytest.approx(a.mass * lim, rel=1e-8)
    # limitin hemen altında çözüm var, hemen üstünde yok
    assert not math.isnan(a.slip(lim * (1 - 1e-4)))
    assert math.isnan(a.slip(lim * (1 + 1e-4)))


def test_slip_residual() -> None:
    a = axle()
    for ay in (2.0, 8.0, 14.0):
        s = a.slip(ay)
        assert a.force(s, ay) == pytest.approx(a.mass * ay, rel=1e-10)


def test_local_gradient_converges_with_window() -> None:
    """Yerel K'nın pencere genişliğine duyarlılığı: %75–85 ile %77,5–82,5 arasında fark küçük."""
    f, r = (
        axle(),
        _Axle(
            T,
            125e3,
            728.3925,
            1456.785 / 9.81,
            0.48 * 73.343,
            1.16,
            math.radians(-1.0),
            0.45,
            0.5 * math.pi / 180 / 9.81,
            76e3,
        ),
    )
    lim = min(f.limit(), r.limit())

    def k(lo: float, hi: float) -> float:
        d = lambda x: f.slip(x) - r.slip(x)  # noqa: E731
        return (d(hi * lim) - d(lo * lim)) / ((hi - lo) * lim)

    assert k(0.775, 0.825) == pytest.approx(k(0.75, 0.85), rel=0.05)
