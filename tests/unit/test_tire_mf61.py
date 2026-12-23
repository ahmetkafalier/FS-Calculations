"""MF 6.1 lastik modeli.

Referans: kullanıcının MF 6.1 direksiyon çalışma kitabı (FS_Slalom_Skidpad_Hairpin_Direksiyon_v5_MF61_Pirelli185.xlsx,
'Girdiler' sayfası, 1000 N'da tepe yanal kuvvet: 0° 1738,5 N; virajın içine 2° 1776,9 N; dışına 2° 1698,4 N).
Bu, aynı .tir dosyasını kullanan bağımsız bir uygulamadır; denklemler aynı kaynaktan geldiği için doğrulama sınırlıdır.
"""

import math
from pathlib import Path

import pytest

from tests.conftest import TIR
from vep_core.tire import MF61Tire, TirParseError, parse_tir

T = MF61Tire.from_tir(str(TIR))


def test_parser_reads_sections_and_strings() -> None:
    t = parse_tir(TIR)
    assert t.text("FILE_TYPE") == "tir"
    assert t.get("FNOMIN") == 1000
    assert t.sections["LATERAL_COEFFICIENTS"]["PDY1"] == 1.7385


def test_parser_rejects_garbage(tmp_path: Path) -> None:
    f = tmp_path / "x.tir"
    f.write_text("[MODEL]\nFOO = bar\n", encoding="utf-8")
    with pytest.raises(TirParseError):
        parse_tir(f)


@pytest.mark.parametrize(("lean_deg", "ref"), [(0.0, 1738.5), (2.0, 1776.9), (-2.0, 1698.4)])
def test_peak_lateral_force_matches_workbook(lean_deg: float, ref: float) -> None:
    assert T.lateral_peak_mirrored(1000, math.radians(lean_deg)) == pytest.approx(ref, abs=0.1)


@pytest.mark.parametrize("fz", [200, 600, 1000, 1500])
@pytest.mark.parametrize("lean_deg", [-3.0, 0.0, 2.0])
def test_closed_form_peak_bounds_the_mirrored_curve(fz: float, lean_deg: float) -> None:
    lean = math.radians(lean_deg)
    num = max(T.lateral_mirrored(math.radians(x / 20), fz, lean) for x in range(1, 900))
    peak = T.lateral_peak_mirrored(fz, lean)
    # iki yönün tepeleri farklı slip açısında: ortalama eğrinin tepesi kapalı formun en fazla %0,2 altında
    assert peak * 0.998 <= num <= peak + 1e-9


def test_cornering_stiffness_matches_gatevd_at_zero_camber() -> None:
    assert T.cornering_stiffness(595.9575) * math.pi / 180 == pytest.approx(901.9163829918879 / 2, rel=1e-12)


def test_cornering_stiffness_is_the_slope_at_origin() -> None:
    # K_yα, eğrinin kaydırılmış orijindeki eğimi: sayısal türev ile
    fz, h = 800.0, 1e-6
    shy = T._fy_terms(fz, 0.0, None)["shy"]
    a0 = math.atan(-shy)
    slope = (T.fy(a0 + h, fz) - T.fy(a0 - h, fz)) / (2 * h)
    assert abs(slope) == pytest.approx(T.cornering_stiffness(fz), rel=1e-4)


def test_braking_friction_load_sensitivity() -> None:
    # fren tepe sürtünmesi D_x − S_Vx: p_Dx2 küçük (−0,017) ama S_Vx yükle değiştiği için etkin eğim ≈ −0,11 / kN;
    # yanal sürtünmenin eğimi (−0,28 / kN) bunun yaklaşık 2,5 katı
    mu = [T.longitudinal_peak(f, True) / f for f in (300, 1100)]
    slope_x = (mu[1] - mu[0]) / 0.8
    mu_y = [T.lateral_peak_mirrored(f) / f for f in (300, 1100)]
    slope_y = (mu_y[1] - mu_y[0]) / 0.8
    assert slope_x == pytest.approx(-0.112, abs=0.005)
    assert slope_y == pytest.approx(-0.282, abs=0.005)
    assert T.longitudinal_peak(596, True) / 596 == pytest.approx(1.7837, abs=1e-4)


def test_nominal_pressure_equals_no_pressure_terms() -> None:
    assert T.fy(0.1, 700, 0.0, T.nominal_pressure) == T.fy(0.1, 700, 0.0, None)
    assert T.fy(0.1, 700, 0.0, 0.9 * T.nominal_pressure) != T.fy(0.1, 700, 0.0, None)


def test_boundaries() -> None:
    assert T.fy(0.1, 0.0) == 0.0
    assert T.lateral_peak_mirrored(0.0) == 0.0
    assert T.longitudinal_peak(-5.0, True) == 0.0
    assert T.validity(50) and not T.validity(700)
    assert T.validity(700, gamma=math.radians(15))
    assert T.validity(700, pressure=3e5)


def test_rejects_non_mf61(tmp_path: Path) -> None:
    f = tmp_path / "x.tir"
    f.write_text("[MDI_HEADER]\nFILE_TYPE = 'tir'\n[MODEL]\nFITTYP = 5\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"MF 6\.1"):
        MF61Tire.from_tir(str(f))
