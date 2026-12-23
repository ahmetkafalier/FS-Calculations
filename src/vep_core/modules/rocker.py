"""Rocker (bellcrank) ve yay-damper kinematiği: sert noktalardan hareket oranı (K-021).

Köşe çözücüsü (``kinematics._Corner``) her tekerlek yolunda pushrod dış ucunun konumunu verir. Pushrod boyu sabit;
rocker şasiye sabit bir eksen etrafında döner. Her z için rocker açısı φ, |R(φ)·P_iç − P_dış(z)| = L_p denkleminden
Newton ile bulunur; yay-damper boyu L_d(z) = |R(φ)·D_r − D_ş|. Hareket oranı katalogdaki tanımla aynı: yay hareketi /
tekerlek hareketi, MR = −dL_d/dz (basmada pozitif).

Statik kuvvet oranı rocker'ın eksen etrafındaki moment dengesinden: F_d / F_p = −m_p / m_d,
m = ((r − C) × û)·ê; virtual work ile aynı sonuç (testte denetlenir).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, ClassVar

from ..calc.spec import (
    Assumption,
    CalculationModule,
    ComputeContext,
    ComputeResult,
    Equation,
    ModuleSpec,
    PortSpec,
)
from ..params import ValidationStatus, ValueKind
from ..units import Dimension as D
from .kinematics import (
    CORNER_INPUTS,
    REAR_CORNER_INPUTS,
    REF_MILLIKEN_K,
    Vec,
    _Corner,
    _corner,
    _crs,
    _dot,
    _newton,
    _nrm,
    _rear_corner,
    _rot,
    _sub,
    _unit,
    mount_diagnostics,
    mount_port,
)

__all__ = ["ROCKER_POINTS", "RearRockerKinematics", "RockerKinematics", "rocker_from", "rocker_poses"]

ROCKER_POINTS = ("rocker_pivot", "rocker_axis_point", "damper_rocker", "damper_chassis")
BUMP = 0.025  # m, bump steer gereksinimiyle aynı ±25 mm
H = 5e-4  # m, merkezi fark adımı


class Rocker:
    """Bir köşenin rocker'ı; noktalar köşe çözücüsünün (aks merkezine taşınmış) koordinatlarında tutulur."""

    def __init__(self, k: _Corner, pts: Mapping[str, Vec]) -> None:
        def sh(v: Vec) -> Vec:
            return (v[0] - k.x0, v[1], v[2])

        self.k = k
        self.C = sh(pts["rocker_pivot"])
        ax = _sub(pts["rocker_axis_point"], pts["rocker_pivot"])
        if _nrm(ax) < 1e-3:
            raise ValueError("Rocker ekseni tanımsız: eksen noktası pivottan en az 1 mm uzak olmalı.")
        self.u = _unit(ax)
        self.P1, self.P20 = k.P1, k.P20
        self.D0, self.Dc = sh(pts["damper_rocker"]), sh(pts["damper_chassis"])
        self.Lp = _nrm(_sub(self.P1, self.P20))
        self.Ld0 = _nrm(_sub(self.D0, self.Dc))
        for name, p in (("Pushrod iç ucu", self.P1), ("Yay-damper rocker ucu", self.D0)):
            if self.arm(p) < 1e-3:
                raise ValueError(f"{name} rocker ekseninin üzerinde (kol < 1 mm): rocker döndürmez.")
        if self.Ld0 < 1e-3:
            raise ValueError("Yay-damper uçları çakışıyor.")
        self._phi: dict[float, float] = {}

    def arm(self, p: Vec) -> float:
        """Noktanın rocker ekseninden dik uzaklığı."""
        r = _sub(p, self.C)
        return _nrm(_sub(r, tuple(self.u[i] * _dot(r, self.u) for i in range(3))))

    def pushrod_outer(self, z: float) -> Vec | None:
        k = self.k
        t = k.theta_at(z)
        p = k.pose(t, 0.0) if t is not None else None
        if p is None:
            return None
        return k.pushrod_outer(p)

    def phi(self, z: float) -> float | None:
        """Rocker açısı (rad, ê etrafında sağ el); çözülemezse None."""
        if z in self._phi:
            return self._phi[z]
        P = self.pushrod_outer(z)
        if P is None:
            return None

        def f(a: float) -> float:
            return _nrm(_sub(_rot(self.P1, self.C, self.u, a), P)) - self.Lp

        a = _newton(f, 0.0)
        if a is None or abs(f(a)) > 1e-9 or abs(a) > math.pi / 2:
            return None
        self._phi[z] = a
        return a

    def damper_length(self, z: float) -> float | None:
        a = self.phi(z)
        return None if a is None else _nrm(_sub(_rot(self.D0, self.C, self.u, a), self.Dc))

    def motion_ratio(self, z: float) -> float | None:
        """MR = −dL_d/dz (yay hareketi / tekerlek hareketi, basmada +)."""
        a, b = self.damper_length(z + H), self.damper_length(z - H)
        return None if a is None or b is None else -(a - b) / (2 * H)

    def force_ratio(self) -> float:
        """Statik konumda yay-damper eksenel kuvveti / pushrod eksenel kuvveti (ikisi de + çekme)."""
        mp = _dot(_crs(_sub(self.P1, self.C), _unit(_sub(self.P20, self.P1))), self.u)
        md = _dot(_crs(_sub(self.D0, self.C), _unit(_sub(self.Dc, self.D0))), self.u)
        if abs(md) < 1e-9:
            raise ValueError("Yay-damper ekseni rocker ekseninden geçiyor: rocker'a moment uygulamaz.")
        return -mp / md


def _pts(i: Mapping[str, Any], axle: str) -> dict[str, Vec]:
    out: dict[str, Vec] = {}
    for n in ROCKER_POINTS:
        v = i[f"hardpoints.{axle}_{n}"]
        out[n] = (float(v[0]), float(v[1]), float(v[2]))
    return out


def rocker_from(i: Mapping[str, Any], axle: str) -> Rocker:
    k = _corner(i) if axle == "front" else _rear_corner(i)
    return Rocker(k, _pts(i, axle))


def rocker_geometry(r: Rocker) -> dict[str, float]:
    vals = {z: r.motion_ratio(z) for z in (-BUMP, 0.0, BUMP)}
    if any(v is None for v in vals.values()):
        raise ValueError("Rocker ±25 mm tekerlek yolunda çözülemiyor (pushrod boyu ve rocker kolunu kontrol et).")
    mr0, mrb, mrd = vals[0.0], vals[BUMP], vals[-BUMP]
    assert mr0 is not None and mrb is not None and mrd is not None
    l0, lb = r.damper_length(0.0), r.damper_length(BUMP)
    pb = r.phi(BUMP)
    assert l0 is not None and lb is not None and pb is not None
    return {
        "motion_ratio": mr0,
        "motion_ratio_bump_25": mrb,
        "motion_ratio_droop_25": mrd,
        "motion_ratio_progression": (mrb - mrd) / mr0 if abs(mr0) > 1e-9 else math.nan,
        "damper_length_static": l0,
        "damper_travel_bump_25": l0 - lb,
        "rocker_rotation_bump_25": pb,
        "damper_to_pushrod_force_ratio": r.force_ratio(),
        "pushrod_rocker_arm": r.arm(r.P1),
        "damper_rocker_arm": r.arm(r.D0),
    }


def rocker_poses(r: Rocker, z_mm: Sequence[float]) -> dict[float, dict[str, Any]]:
    """Tekerlek yolu (mm) → rocker'a bağlı hareketli noktalar (taşıt koordinatları, m) ve hareket oranı."""
    x0 = r.k.x0
    out: dict[float, dict[str, Any]] = {}
    for zmm in z_mm:
        a = r.phi(zmm / 1e3)
        if a is None:
            continue
        P = _rot(r.P1, r.C, r.u, a)
        Dr = _rot(r.D0, r.C, r.u, a)
        out[zmm] = {
            "pushrod_inner": [P[0] + x0, P[1], P[2]],
            "damper_rocker": [Dr[0] + x0, Dr[1], Dr[2]],
            "damper_length": _nrm(_sub(Dr, r.Dc)),
            "rocker_angle": a,
            "motion_ratio": r.motion_ratio(zmm / 1e3),
        }
    return out


def _rocker_ports(axle: str) -> tuple[PortSpec, ...]:
    return tuple(
        PortSpec(id=f"hardpoints.{axle}_{n}", dimension=D.LENGTH, kind=ValueKind.VECTOR3) for n in ROCKER_POINTS
    )


_OUT = (
    ("motion_ratio", D.DIMENSIONLESS, "Statik konumda yay hareketi / tekerlek hareketi (−dL_d/dz)"),
    ("motion_ratio_bump_25", D.DIMENSIONLESS, "+25 mm tekerlek yolunda hareket oranı"),
    ("motion_ratio_droop_25", D.DIMENSIONLESS, "−25 mm tekerlek yolunda hareket oranı"),
    (
        "motion_ratio_progression",
        D.DIMENSIONLESS,
        "(MR(+25) − MR(−25)) / MR(0); + progresif (basmada sertleşir), − degresif",
    ),
    ("damper_length_static", D.LENGTH, "Statik konumda yay-damper uçları arası"),
    ("damper_travel_bump_25", D.LENGTH, "+25 mm tekerlek yolunda yay-damper kısalması"),
    ("rocker_rotation_bump_25", D.ANGLE, "+25 mm tekerlek yolunda rocker dönüşü (eksen yönünde sağ el)"),
    ("damper_to_pushrod_force_ratio", D.DIMENSIONLESS, "Statik: yay-damper kuvveti / pushrod kuvveti"),
    ("pushrod_rocker_arm", D.LENGTH, "Pushrod iç ucunun rocker eksenine dik uzaklığı"),
    ("damper_rocker_arm", D.LENGTH, "Yay-damper rocker ucunun rocker eksenine dik uzaklığı"),
)

_EQUATIONS = (
    Equation(
        id="rocker_closure",
        latex="\\lVert R(\\hat e,\\varphi)\\,(P_{i}-C) + C - P_{o}(z) \\rVert = L_p",
        description="Pushrod boyu sabit; rocker C'den geçen ê ekseni etrafında φ döner (Rodrigues)",
    ),
    Equation(
        id="motion_ratio",
        latex="MR(z) = -\\frac{dL_d}{dz}",
        description="Yay hareketi / tekerlek hareketi; merkezi fark, h = 0,5 mm",
        references=("milliken_rcvd",),
    ),
    Equation(
        id="force_ratio",
        latex="\\frac{F_d}{F_p} = -\\frac{((P_i - C)\\times\\hat u_p)\\cdot\\hat e}{((D_r - C)\\times\\hat u_d)\\cdot\\hat e}",
        description="Rocker'ın eksen etrafında moment dengesi; û dıştan karşı uca birim vektör",
    ),
)

_ASSUMPTIONS = (
    Assumption(id="rigid", text="Rocker, pushrod ve mafsallar rijit; rocker yatağında boşluk yok."),
    Assumption(
        id="pushrod_mount",
        text="Pushrod dış ucu seçilen parçayla (upright, alt ya da üst salıncak) hareket eder; girilmezse upright (K-022).",
    ),
    Assumption(id="no_arb", text="Viraj denge çubuğu bağlantısı rocker hareketine katılmıyor."),
    Assumption(id="quasi_static", text="Kuvvet oranı statik konumda; atalet ve damper hızı yok."),
)


class RockerKinematics(CalculationModule):
    """Sol ön köşe rocker'ı: sert noktalardan hareket oranı ve yay-damper kuvvet oranı."""

    spec = ModuleSpec(
        id="rocker_kinematics",
        version="1.1.0",
        title="Ön rocker: sert noktalardan hareket oranı",
        description=(
            "Ön köşe çözücüsünden pushrod dış ucunun yolu, sabit pushrod boyu ve rocker ekseniyle rocker açısı; "
            "yay-damper boyu, ±25 mm'de hareket oranı ve progresyon, statik yay-damper/pushrod kuvvet oranı."
        ),
        method="Her z için rocker açısında Newton (|kısıt| < 1e-9 m); MR merkezi farkla, h = 0,5 mm.",
        inputs=(*CORNER_INPUTS, mount_port("front"), *_rocker_ports("front")),
        outputs=tuple(PortSpec(id=f"rocker_kinematics.{k}", dimension=d, description=t) for k, d, t in _OUT),
        equations=_EQUATIONS,
        assumptions=_ASSUMPTIONS,
        references=(REF_MILLIKEN_K,),
        validation=ValidationStatus.UNVERIFIED,
    )
    _AXLE: ClassVar[str] = "front"

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        g = rocker_geometry(rocker_from(inputs, self._AXLE))
        return ComputeResult(
            outputs={f"{self.spec.id}.{k}": g[k] for k, _, _ in _OUT},
            solver={"rocker": "Newton, |kısıt| < 1e-9 m", "motion_ratio": "merkezi fark, h = 0,5 mm"},
            diagnostics=mount_diagnostics(inputs, self._AXLE),
        )


class RearRockerKinematics(RockerKinematics):
    """Sol arka köşe rocker'ı; ön rocker'la aynı çözüm."""

    spec = ModuleSpec(
        id="rear_rocker_kinematics",
        version="1.1.0",
        title="Arka rocker: sert noktalardan hareket oranı",
        description=RockerKinematics.spec.description.replace("Ön köşe", "Arka köşe"),
        method=RockerKinematics.spec.method,
        inputs=(*REAR_CORNER_INPUTS, mount_port("rear"), *_rocker_ports("rear")),
        outputs=tuple(PortSpec(id=f"rear_rocker_kinematics.{k}", dimension=d, description=t) for k, d, t in _OUT),
        equations=_EQUATIONS,
        assumptions=_ASSUMPTIONS,
        references=(REF_MILLIKEN_K,),
        validation=ValidationStatus.UNVERIFIED,
    )
    _AXLE: ClassVar[str] = "rear"
