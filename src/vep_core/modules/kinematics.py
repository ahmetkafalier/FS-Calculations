"""Sert noktalardan ön süspansiyon kinematiği ve bağlantı yükleri (sol ön köşe).

Gate VD 'suspension3d' ve 'linkLoads' (V9) modüllerinden taşındı. Koordinatlar: x ileri, y sola, z yukarı; orijin ön
aks merkezinin zemindeki izdüşümü; SI (m). Çift salıncak, push rod, ön rotlu direksiyon. Bilinçli farklar
docs/KARARLAR.md K-015'te.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from ..calc.spec import (
    Assumption,
    CalculationModule,
    ComputeContext,
    ComputeResult,
    Diagnostic,
    Equation,
    ModuleSpec,
    PortSpec,
    Reference,
    Severity,
)
from ..params import ValidationStatus, ValueKind
from ..units import Dimension as D
from .tire_balance import TIRE_INPUTS, load_tire

__all__ = [
    "HARDPOINTS",
    "REAR_HARDPOINTS",
    "LinkLoads",
    "RearLinkLoads",
    "RearSuspensionKinematics",
    "SuspensionKinematics",
    "corner_curves",
    "corner_geometry",
    "corner_poses",
    "rear_corner_geometry",
]

Vec = tuple[float, float, float]

# Köşe içinde genel adlar; ön köşede "tie_rod" ön rot, arka köşede toe link.
CORNER_POINTS = (
    "lower_front_pivot",
    "lower_rear_pivot",
    "lower_ball_joint",
    "upper_front_pivot",
    "upper_rear_pivot",
    "upper_ball_joint",
    "tie_rod_inner",
    "tie_rod_outer",
    "pushrod_inner",
    "pushrod_outer",
)
REAR_HARDPOINTS = tuple("rear_" + k.replace("tie_rod", "toe_link") for k in CORNER_POINTS)
HARDPOINTS = (
    "front_lower_front_pivot",
    "front_lower_rear_pivot",
    "front_lower_ball_joint",
    "front_upper_front_pivot",
    "front_upper_rear_pivot",
    "front_upper_ball_joint",
    "front_tie_rod_inner",
    "front_tie_rod_outer",
    "front_pushrod_inner",
    "front_pushrod_outer",
)
MEMBERS = ("lower_front", "lower_rear", "upper_front", "upper_rear", "tie_rod", "pushrod")
MEMBER_NAMES = (
    "Alt salıncak ön kolu",
    "Alt salıncak arka kolu",
    "Üst salıncak ön kolu",
    "Üst salıncak arka kolu",
    "Rot",
    "Pushrod",
)

REF_MILLIKEN_K = Reference(
    id="milliken_rcvd",
    citation="W. F. Milliken, D. L. Milliken, Race Car Vehicle Dynamics, 1995",
    location="17. bölüm (süspansiyon geometrisi), 19. bölüm (direksiyon)",
)
REF_GILLESPIE_K = Reference(
    id="gillespie", citation="T. D. Gillespie, Fundamentals of Vehicle Dynamics, 1992", location="8.3 (roll steer)"
)


# ---------------------------------------------------------------------------------------------------------- vektör
def _sub(a: Sequence[float], b: Sequence[float]) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a: Sequence[float], b: Sequence[float]) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a: Sequence[float], k: float) -> Vec:
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _crs(a: Sequence[float], b: Sequence[float]) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _nrm(a: Sequence[float]) -> float:
    return math.sqrt(_dot(a, a))


def _unit(a: Sequence[float]) -> Vec:
    return _mul(a, 1 / _nrm(a))


def _rot(p: Vec, c: Vec, u: Vec, t: float) -> Vec:
    """p noktasını c'den geçen u ekseni etrafında t döndür (Rodrigues)."""
    q = _sub(p, c)
    cs, sn = math.cos(t), math.sin(t)
    d = _dot(u, q)
    cr = _crs(u, q)
    return _add(c, tuple(q[i] * cs + cr[i] * sn + u[i] * d * (1 - cs) for i in range(3)))


def _newton(f: Any, x: float = 0.0, iters: int = 40, h: float = 1e-6, tol: float = 1e-12) -> float | None:
    for _ in range(iters):
        fx = f(x)
        df = (f(x + h) - fx) / h
        if not math.isfinite(df) or abs(df) < 1e-15:
            return None
        st = fx / df
        x -= st
        if abs(st) < tol:
            break
    return x


# ---------------------------------------------------------------------------------------------------------- köşe
@dataclass
class _Pose:
    L: Vec
    U: Vec
    T: Vec
    W: Vec
    S: Vec
    th: float = 0.0  # alt salıncak dönüşü (uL ekseninde)
    ph: float = 0.0  # üst salıncak dönüşü (uU ekseninde)


MOUNTS = ("upright", "lower_arm", "upper_arm")


class _Corner:
    """Gate VD suspension3d ile aynı çözüm: alt salıncak açısı θ ve kremayer kayması s → upright konumu."""

    def __init__(
        self,
        hp: Mapping[str, Vec],
        camber: float,
        track: float,
        rl: float,
        x0: float = 0.0,
        mount: str = "upright",
    ) -> None:
        """hp: CORNER_POINTS adlarıyla taşıt koordinatlarında noktalar; x0: bu aksın x konumu (ön aks 0, arka −L).

        Çözüm aks merkezine taşınmış koordinatlarda yapılır (x' = x − x0); ön akste taşıma yoktur.
        mount: pushrod dış ucunun bağlı olduğu parça (K-022): upright, lower_arm ya da upper_arm.
        """
        if mount not in MOUNTS:
            raise ValueError(f"Bilinmeyen pushrod bağlantısı: {mount!r} ({', '.join(MOUNTS)})")
        self.x0 = x0
        self.mount = mount
        if x0:
            hp = {k: (v[0] - x0, v[1], v[2]) for k, v in hp.items()}
        self.A1, self.A2, self.L0 = hp["lower_front_pivot"], hp["lower_rear_pivot"], hp["lower_ball_joint"]
        self.B1, self.B2, self.U0 = hp["upper_front_pivot"], hp["upper_rear_pivot"], hp["upper_ball_joint"]
        self.T1, self.T20 = hp["tie_rod_inner"], hp["tie_rod_outer"]
        self.P1, self.P20 = hp["pushrod_inner"], hp["pushrod_outer"]
        ga = -camber  # negatif kamber: dönüş ekseni yukarı bakar
        self.W0: Vec = (0.0, track / 2, rl)
        self.S0: Vec = (0.0, math.cos(ga), math.sin(ga))
        self.rl, self.track = rl, track
        self.uL, self.uU = _unit(_sub(self.A2, self.A1)), _unit(_sub(self.B2, self.B1))
        self.kLU, self.lTR = _nrm(_sub(self.U0, self.L0)), _nrm(_sub(self.T20, self.T1))
        self.F0 = self._frame(self.L0, self.U0, self.T20)
        self.qW = self._local(self.W0)
        self.qP = self._local(self.P20)  # mount == "upright" iken pushrod dış ucunun upright'taki yeri
        self.qS = tuple(_dot(e, self.S0) for e in self.F0)
        self.axT = _dot(_sub(self.T20, self.L0), self.F0[0])
        self.rT = _sub(_sub(self.T20, self.L0), _mul(self.F0[0], self.axT))

    @staticmethod
    def _frame(L: Vec, U: Vec, T: Vec) -> tuple[Vec, Vec, Vec]:
        e1 = _unit(_sub(U, L))
        w = _sub(T, L)
        e2 = _unit(_sub(w, _mul(e1, _dot(w, e1))))
        return e1, e2, _crs(e1, e2)

    def _local(self, p: Vec) -> Vec:
        q = _sub(p, self.L0)
        return (_dot(self.F0[0], q), _dot(self.F0[1], q), _dot(self.F0[2], q))

    @staticmethod
    def _from(F: tuple[Vec, Vec, Vec], L: Vec, q: Sequence[float]) -> Vec:
        return _add(L, _add(_add(_mul(F[0], q[0]), _mul(F[1], q[1])), _mul(F[2], q[2])))

    def pose(self, th: float, s: float) -> _Pose | None:
        L = _rot(self.L0, self.A1, self.uL, th)

        def fU(x: float) -> float:
            return _nrm(_sub(_rot(self.U0, self.B1, self.uU, x), L)) - self.kLU

        ph = _newton(fU)
        if ph is None or abs(fU(ph)) > 1e-9:
            return None
        U = _rot(self.U0, self.B1, self.uU, ph)
        e1 = _unit(_sub(U, L))
        c = _add(L, _mul(e1, self.axT))
        ax = _crs(self.F0[0], e1)
        sa = _nrm(ax)
        r0 = self.rT
        if sa > 1e-12:
            r0 = _sub(_rot(_add(self.L0, self.rT), self.L0, _unit(ax), math.asin(min(1.0, sa))), self.L0)
        Ti: Vec = (self.T1[0], self.T1[1] + s, self.T1[2])

        def fT(x: float) -> float:
            return _nrm(_sub(_rot(_add(c, r0), c, e1, x), Ti)) - self.lTR

        ps = _newton(fT)
        if ps is None or abs(fT(ps)) > 1e-9:
            return None
        T = _rot(_add(c, r0), c, e1, ps)
        F = self._frame(L, U, T)
        W = self._from(F, L, self.qW)
        S = _unit(_add(_add(_mul(F[0], self.qS[0]), _mul(F[1], self.qS[1])), _mul(F[2], self.qS[2])))
        return _Pose(L, U, T, W, S, th, ph)

    def pushrod_outer(self, p: _Pose) -> Vec:
        """Pushrod dış ucu bu konumda; bağlandığı parçayla hareket eder (K-022)."""
        if self.mount == "lower_arm":
            return _rot(self.P20, self.A1, self.uL, p.th)
        if self.mount == "upper_arm":
            return _rot(self.P20, self.B1, self.uU, p.ph)
        return self._from(self._frame(p.L, p.U, p.T), p.L, self.qP)

    @staticmethod
    def angles(p: _Pose) -> tuple[float, float]:
        """(toe, kamber) [rad]; toe +: ön kenar sola, kamber +: üst dışa."""
        return math.atan2(-p.S[0], p.S[1]), math.asin(-p.S[2])

    def theta_at(self, z: float) -> float | None:
        def f(t: float) -> float:
            p = self.pose(t, 0.0)
            return (p.W[2] - self.W0[2]) - z if p else math.nan

        t = 0.0
        for _ in range(30):
            ft = f(t)
            df = (f(t + 1e-6) - ft) / 1e-6
            if not (math.isfinite(ft) and math.isfinite(df)) or abs(df) < 1e-15:
                return None
            st = ft / df
            t -= st
            if abs(st) < 1e-12:
                break
        return t

    def axis_at(self, z: float) -> Vec:
        ax = _sub(self.U0, self.L0)
        return _add(self.L0, _mul(ax, (z - self.L0[2]) / ax[2]))

    def contact(self) -> Vec:
        dn = _unit(_sub((0.0, 0.0, -1.0), _mul(self.S0, _dot((0.0, 0.0, -1.0), self.S0))))
        return _add(self.W0, _mul(dn, self.rl))

    def members(self) -> list[tuple[Vec, Vec]]:
        return [
            (self.L0, self.A1),
            (self.L0, self.A2),
            (self.U0, self.B1),
            (self.U0, self.B2),
            (self.T20, self.T1),
            (self.P20, self.P1),
        ]

    def solve_loads(self, Fc: Vec) -> tuple[list[float], float, float] | None:
        """Eleman eksenel kuvvetleri (+ çekme) ve rotil bileşkeleri; temas noktasında Fc kuvveti.

        Sıra MEMBERS ile aynı: alt ön, alt arka, üst ön, üst arka, rot, pushrod. Pushrod salıncağa bağlıysa o salıncak
        eğilme taşıyan gövdedir; çözüm ``_solve_loads_arm`` (K-022).
        """
        if self.mount != "upright":
            return self._solve_loads_arm(Fc)
        C = self.contact()
        mem = self.members()
        us = [_unit(_sub(b, a)) for a, b in mem]
        A = [[0.0] * 7 for _ in range(6)]
        for j, ((a, _), u) in enumerate(zip(mem, us, strict=True)):
            mo = _crs(a, u)
            for r in range(3):
                A[r][j] = u[r]
                A[r + 3][j] = mo[r]
        Mc = _crs(C, Fc)
        for r in range(3):
            A[r][6] = -Fc[r]
            A[r + 3][6] = -Mc[r]
        for c in range(6):
            piv = max(range(c, 6), key=lambda r: abs(A[r][c]))
            if abs(A[piv][c]) < 1e-12:
                return None
            A[c], A[piv] = A[piv], A[c]
            for r in range(6):
                if r != c:
                    k = A[r][c] / A[c][c]
                    for q in range(c, 7):
                        A[r][q] -= k * A[c][q]
        f = [A[i][6] / A[i][i] for i in range(6)]
        lbj = _nrm(_add(_mul(us[0], f[0]), _mul(us[1], f[1])))
        ubj = _nrm(_add(_mul(us[2], f[2]), _mul(us[3], f[3])))
        return f, lbj, ubj

    def arm_reactions(self, Fc: Vec) -> dict[str, Any] | None:
        """Pushrod salıncağa bağlıyken tam çözüm (K-022); rotil, pivot ve pushrod kuvvetleri vektör olarak.

        1) Upright: taşıyan salıncağın rotil kuvveti F_b (3 bileşen), diğer salıncağın iki bacağı ve rot (6 bilinmeyen).
        2) Taşıyan salıncak: pushrod kuvveti pivot ekseni etrafında moment dengesinden (tam); pivot reaksiyonlarının
           eksene dik bileşenleri moment dengesinden (tam), eksen boyunca bileşen iki burca eşit (statik belirsizlik).
        """
        lower = self.mount == "lower_arm"
        Bj, P1a, P2a, uA = (self.L0, self.A1, self.A2, self.uL) if lower else (self.U0, self.B1, self.B2, self.uU)
        Ob, Ob1, Ob2 = (self.U0, self.B1, self.B2) if lower else (self.L0, self.A1, self.A2)
        C = self.contact()
        # upright bilinmeyenleri: F_b (x, y, z), diğer salıncak ön/arka bacak, rot
        cols: list[tuple[Vec, Vec]] = []  # (kuvvet birim, moment)
        for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
            cols.append((e, _crs(Bj, e)))
        links = [(Ob, Ob1), (Ob, Ob2), (self.T20, self.T1)]
        us = [_unit(_sub(b, a)) for a, b in links]
        for (a, _), u in zip(links, us, strict=True):
            cols.append((u, _crs(a, u)))
        A = [[0.0] * 7 for _ in range(6)]
        for j, (u, mo) in enumerate(cols):
            for r in range(3):
                A[r][j] = u[r]
                A[r + 3][j] = mo[r]
        Mc = _crs(C, Fc)
        for r in range(3):
            A[r][6] = -Fc[r]
            A[r + 3][6] = -Mc[r]
        x = _gauss6(A)
        if x is None:
            return None
        Fb: Vec = (x[0], x[1], x[2])  # salıncağın upright'a uyguladığı kuvvet
        fO1, fO2, fT = x[3], x[4], x[5]
        # taşıyan salıncak: üzerinde −F_b (rotilde), pushrod F_p·e (dış uçta), R1, R2 (pivotlarda)
        e = _unit(_sub(self.P1, self.P20))  # çekmede pushrod salıncağı iç uca doğru çeker
        den = _dot(_crs(_sub(self.P20, P1a), e), uA)
        if abs(den) < 1e-12:
            return None  # pushrod salıncak eksenine moment uygulamıyor
        Fp = _dot(_crs(_sub(Bj, P1a), Fb), uA) / den
        ext = _add(_mul(Fb, -1.0), _mul(e, Fp))  # dış kuvvetlerin toplamı (pivotlar hariç)
        Mext = _add(_crs(_sub(Bj, P1a), _mul(Fb, -1.0)), _crs(_sub(self.P20, P1a), _mul(e, Fp)))
        d = _sub(P2a, P1a)
        dd = _dot(d, d)
        M = _mul(Mext, -1.0)  # d × R2 = M
        R2p = _mul(_crs(M, d), 1.0 / dd)
        tot = _mul(ext, -1.0)  # R1 + R2
        ax = _dot(tot, uA)
        R2 = _add(R2p, _mul(uA, ax / 2 - _dot(R2p, uA)))
        R1 = _sub(tot, R2)
        return {"Fb": Fb, "R1": R1, "R2": R2, "Fp": Fp, "other": (fO1, fO2), "tie": fT, "lower": lower}

    def _solve_loads_arm(self, Fc: Vec) -> tuple[list[float], float, float] | None:
        r = self.arm_reactions(Fc)
        if r is None:
            return None
        lower = r["lower"]
        Bj, P1a, P2a = (self.L0, self.A1, self.A2) if lower else (self.U0, self.B1, self.B2)
        Ob = self.U0 if lower else self.L0
        Ob1, Ob2 = (self.B1, self.B2) if lower else (self.A1, self.A2)
        # taşıyan salıncak bacakları için eşdeğer eksenel kuvvet: pivot reaksiyonunun bacak yönündeki bileşeni
        # (+ çekme). Salıncak eğilme de taşır; bu sayı tek başına bacak gerilmesini vermez.
        leg1 = -_dot(r["R1"], _unit(_sub(Bj, P1a)))
        leg2 = -_dot(r["R2"], _unit(_sub(Bj, P2a)))
        fO1, fO2 = r["other"]
        other_bj = _nrm(_add(_mul(_unit(_sub(Ob1, Ob)), fO1), _mul(_unit(_sub(Ob2, Ob)), fO2)))
        bj = _nrm(r["Fb"])
        if lower:
            return [leg1, leg2, fO1, fO2, r["tie"], r["Fp"]], bj, other_bj
        return [fO1, fO2, leg1, leg2, r["tie"], r["Fp"]], other_bj, bj


def _gauss6(A: list[list[float]]) -> list[float] | None:
    """6×6 doğrusal sistem (son sütun sağ taraf), kısmi pivotlu Gauss-Jordan; tekilse None."""
    for c in range(6):
        piv = max(range(c, 6), key=lambda r: abs(A[r][c]))
        if abs(A[piv][c]) < 1e-12:
            return None
        A[c], A[piv] = A[piv], A[c]
        for r in range(6):
            if r != c:
                k = A[r][c] / A[c][c]
                for q in range(c, 7):
                    A[r][q] -= k * A[c][q]
    return [A[i][6] / A[i][i] for i in range(6)]


def _hp(i: Mapping[str, Any], names: Sequence[str] = HARDPOINTS) -> dict[str, Vec]:
    """Parametrelerden köşe noktaları; anahtarlar CORNER_POINTS adlarıdır."""
    out: dict[str, Vec] = {}
    for g, n in zip(CORNER_POINTS, names, strict=True):
        v = i[f"hardpoints.{n}"]
        out[g] = (float(v[0]), float(v[1]), float(v[2]))
    return out


HP_INPUTS = tuple(PortSpec(id=f"hardpoints.{k}", dimension=D.LENGTH, kind=ValueKind.VECTOR3) for k in HARDPOINTS)
CORNER_INPUTS = (
    *HP_INPUTS,
    PortSpec(id="suspension.static_camber_front", dimension=D.ANGLE),
    PortSpec(id="vehicle.track_front", dimension=D.LENGTH),
    PortSpec(id="tire.loaded_radius", dimension=D.LENGTH),
)


def mount_port(axle: str) -> PortSpec:
    return PortSpec(
        id=f"hardpoints.{axle}_pushrod_mount",
        dimension=D.DIMENSIONLESS,
        kind=ValueKind.CHOICE,
        required=False,
        description="Pushrod dış ucunun bağlı olduğu parça; girilmezse upright (uyarıyla)",
    )


def mount_diagnostics(i: Mapping[str, Any], axle: str) -> list[Diagnostic]:
    if i.get(f"hardpoints.{axle}_pushrod_mount"):
        return []
    side = "Ön" if axle == "front" else "Arka"
    return [
        Diagnostic(
            code="pushrod_mount_assumed",
            severity=Severity.WARNING,
            port=f"hardpoints.{axle}_pushrod_mount",
            message=f"{side} pushrod dış ucu bağlantısı girilmedi; upright kabul edildi (Gate VD modeli). "
            "Pushrod salıncağa bağlıysa hareket oranı ve bağlantı yükleri farklı çıkar.",
        )
    ]


def pushrod_mount(i: Mapping[str, Any], axle: str) -> str:
    """Girdilerden pushrod bağlantısı; girilmemişse Gate VD modeli (upright). Uyarıyı modül üretir (K-022)."""
    v = i.get(f"hardpoints.{axle}_pushrod_mount")
    return str(v) if v else "upright"


def _corner(i: Mapping[str, Any]) -> _Corner:
    k = _Corner(
        _hp(i),
        i["suspension.static_camber_front"],
        i["vehicle.track_front"],
        i["tire.loaded_radius"],
        mount=pushrod_mount(i, "front"),
    )
    if k.pose(0.0, 0.0) is None:
        raise ValueError(
            "Süspansiyon mekanizması statik konumda kapanmıyor (salıncak ya da rot boylarını ve sert noktaları kontrol et)."
        )
    return k


def _rear_corner(i: Mapping[str, Any]) -> _Corner:
    k = _Corner(
        _hp(i, REAR_HARDPOINTS),
        i["suspension.static_camber_rear"],
        i["vehicle.track_rear"],
        i["tire.loaded_radius"],
        x0=-i["vehicle.wheelbase"],
        mount=pushrod_mount(i, "rear"),
    )
    if k.pose(0.0, 0.0) is None:
        raise ValueError(
            "Arka süspansiyon mekanizması statik konumda kapanmıyor (salıncak ya da toe link boylarını ve sert "
            "noktaları kontrol et)."
        )
    return k


def rear_corner_geometry(i: Mapping[str, Any], roll_gradient: float) -> dict[str, float]:
    """Arka köşe; roll steer katkısı ön akstakinin tersi işaretle (dış arka teker toe-out → oversteer)."""
    g = _geometry(_rear_corner(i), roll_gradient)
    g["roll_steer_understeer"] = -g["roll_steer_understeer"]
    return g


def corner_poses(k: _Corner, z_mm: Sequence[float]) -> list[dict[str, Any]]:
    """Tekerlek yolu boyunca hareketli noktalar (taşıt koordinatları, m). Çözülemeyen konum atlanır."""
    out: list[dict[str, Any]] = []

    def g(p: Vec) -> list[float]:
        return [p[0] + k.x0, p[1], p[2]]

    for zmm in z_mm:
        t = k.theta_at(zmm / 1e3)
        p = k.pose(t, 0.0) if t is not None else None
        if p is None:
            continue
        P = k.pushrod_outer(p)
        toe, cam = k.angles(p)
        out.append(
            {
                "z_mm": zmm,
                "lower_ball_joint": g(p.L),
                "upper_ball_joint": g(p.U),
                "tie_rod_outer": g(p.T),
                "pushrod_outer": g(P),
                "wheel_center": g(p.W),
                "spin_axis": list(p.S),
                "toe": toe,
                "camber": cam,
            }
        )
    return out


def corner_curves(k: _Corner, z_mm: Sequence[float]) -> dict[str, list[float | None]]:
    """Tekerlek yoluna göre toe ve kamber (statiğe göre değil, mutlak; rad). Çözülemeyen noktada None."""
    p0 = k.pose(0.0, 0.0)
    assert p0 is not None
    toe: list[float | None] = []
    cam: list[float | None] = []
    for zmm in z_mm:
        t = k.theta_at(zmm / 1e3)
        p = k.pose(t, 0.0) if t is not None else None
        if p is None:
            toe.append(None)
            cam.append(None)
            continue
        a = k.angles(p)
        toe.append(a[0])
        cam.append(a[1])
    return {"toe": toe, "camber": cam}


def corner_geometry(i: Mapping[str, Any], roll_gradient: float) -> dict[str, float]:
    """Ön köşe: statik geometri ve tekerlek yolu süpürmesi; çıktı sözlüğü (SI)."""
    return _geometry(_corner(i), roll_gradient)


def _geometry(k: _Corner, roll_gradient: float) -> dict[str, float]:
    """Bir köşenin statik geometrisi ve süpürmesi. roll_steer_understeer ön aks işaretiyledir (arka için −)."""
    p0 = k.pose(0.0, 0.0)
    assert p0 is not None
    toe0, cam0 = k.angles(p0)
    sweep: dict[float, tuple[float, float]] = {}
    for zmm in (-30, -20, -10, -5, 0, 5, 10, 20, 30):
        z = zmm / 1e3
        t = k.theta_at(z)
        p = k.pose(t, 0.0) if t is not None else None
        if p is None:
            raise ValueError(f"Süspansiyon mekanizması tekerlek yolunun {zmm:+d} mm konumunda kapanmıyor.")
        toe, cam = k.angles(p)
        sweep[z] = (toe - toe0, cam - cam0)
    k1 = (sweep[0.005][0] - sweep[-0.005][0]) / 0.010  # rad/m
    c1 = (sweep[0.005][1] - sweep[-0.005][1]) / 0.010
    bump = max(abs(v[0]) for z, v in sweep.items() if abs(z) <= 0.025)
    ax = _sub(k.U0, k.L0)
    kpi, cas = math.atan(-ax[1] / ax[2]), math.atan(-ax[0] / ax[2])
    Ah = k.axis_at(k.W0[2])
    C, Ag = k.contact(), k.axis_at(0.0)
    At = k.axis_at(k.T20[2])
    hv = _sub(k.T20, At)
    mL, mU = _mul(_add(k.A1, k.A2), 0.5), _mul(_add(k.B1, k.B2), 0.5)

    def isect(p1: Vec, p2: Vec, p3: Vec, p4: Vec) -> tuple[float, float] | None:
        d1 = (p2[1] - p1[1], p2[2] - p1[2])
        d2 = (p4[1] - p3[1], p4[2] - p3[2])
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-15:
            return None
        t = ((p3[1] - p1[1]) * d2[1] - (p3[2] - p1[2]) * d2[0]) / den
        return p1[1] + d1[0] * t, p1[2] + d1[1] * t

    IC = isect(k.L0, mL, k.U0, mU)
    rc = fvsa = icy = icz = math.nan
    if IC:
        icy, icz = IC
        fvsa = C[1] - IC[0]
        rc = C[2] + (IC[1] - C[2]) * ((0 - C[1]) / (IC[0] - C[1]))

    def rad(p: Vec) -> float:
        q = _sub(p, k.W0)
        return _nrm(_sub(q, _mul(k.S0, _dot(q, k.S0))))

    upr = _unit(_sub(k.P1, k.P20))
    return {
        "bump_steer_gradient": k1,
        "bump_camber_gradient": c1,
        "max_bump_steer": bump,
        "toe_at_bump_20": sweep[0.020][0],
        "kingpin_inclination": kpi,
        "caster": cas,
        "kingpin_offset_at_hub": k.W0[1] - Ah[1],
        "caster_offset_at_hub": Ah[0] - k.W0[0],
        "scrub_radius": C[1] - Ag[1],
        "mechanical_trail": Ag[0] - C[0],
        "steering_arm_length": math.hypot(hv[0], hv[1]),
        "steering_arm_angle": math.atan2(-hv[1], -hv[0]),
        "rack_inner_joint_x": -k.T1[0],
        "rack_inner_joint_y": k.T1[1],
        "tie_rod_outer_height": k.T20[2],
        "instant_center_y": icy,
        "instant_center_z": icz,
        "roll_center_height": rc,
        "front_view_swing_arm": fvsa,
        "camber_recovery": -c1 * (k.track / 2),
        "roll_steer_understeer": k1 * (k.track / 2) * roll_gradient,
        "lower_ball_joint_radius": rad(k.L0),
        "upper_ball_joint_radius": rad(k.U0),
        "tie_rod_outer_radius": rad(k.T20),
        "pushrod_angle_from_horizontal": math.asin(min(1.0, abs(upr[2]))),
        "static_toe": toe0,
        "static_camber": cam0,
    }


class SuspensionKinematics(CalculationModule):
    _OUT = (
        ("bump_steer_gradient", D.ANGLE_PER_LENGTH, "Tekerlek yolunun ortasında dtoe/dz; + toe-out"),
        ("bump_camber_gradient", D.ANGLE_PER_LENGTH, "dγ/dz, ortada"),
        ("max_bump_steer", D.ANGLE, "±25 mm tekerlek yolunda en büyük toe değişimi"),
        ("toe_at_bump_20", D.ANGLE, "+20 mm tekerlek yolunda toe değişimi"),
        ("kingpin_inclination", D.ANGLE, "Sert noktalardan KPI"),
        ("caster", D.ANGLE, "Sert noktalardan kaster"),
        ("kingpin_offset_at_hub", D.LENGTH, "Göbek yüksekliğinde eksenden teker düzlemine"),
        ("caster_offset_at_hub", D.LENGTH, "Göbek yüksekliğinde eksenin boyuna konumu"),
        ("scrub_radius", D.LENGTH, "Kamber dahil temas noktasından"),
        ("mechanical_trail", D.LENGTH, "Kamber dahil temas noktasından"),
        ("steering_arm_length", D.LENGTH, "Rot dış mafsalının eksene yatay uzaklığı"),
        ("steering_arm_angle", D.ANGLE, "Üstten; arkaya ve içe"),
        ("rack_inner_joint_x", D.LENGTH, "Rot iç mafsalının ön aks gerisindeki konumu"),
        ("rack_inner_joint_y", D.LENGTH, "Araç ekseninden rot iç mafsalına"),
        ("tie_rod_outer_height", D.LENGTH, "Rot dış mafsalı yüksekliği"),
        ("instant_center_y", D.LENGTH, "Önden görünüş anlık merkez, yanal (paralel salıncakta tanımsız)"),
        ("instant_center_z", D.LENGTH, "Önden görünüş anlık merkez, yükseklik"),
        ("roll_center_height", D.LENGTH, "Ön roll center yüksekliği"),
        ("front_view_swing_arm", D.LENGTH, "Temas noktasından anlık merkeze yanal uzaklık"),
        ("camber_recovery", D.DIMENSIONLESS, "Gövde yalpası başına kamber kazancı, −(dγ/dz)·t/2"),
        ("roll_steer_understeer", D.ANGLE_PER_ACCELERATION, "Ön roll steer'in K'ya katkısı"),
        ("lower_ball_joint_radius", D.LENGTH, "Alt rotilin teker ekseninden radyal uzaklığı"),
        ("upper_ball_joint_radius", D.LENGTH, "Üst rotilin teker ekseninden radyal uzaklığı"),
        ("tie_rod_outer_radius", D.LENGTH, "Rot dış mafsalının teker ekseninden radyal uzaklığı"),
        ("pushrod_angle_from_horizontal", D.ANGLE, "Pushrod ekseninin yatay düzlemle açısı"),
        ("static_toe", D.ANGLE, "Sert noktalardan statik toe"),
        ("static_camber", D.ANGLE, "Sert noktalardan statik kamber (girdiyle aynı olmalı)"),
    )
    spec = ModuleSpec(
        id="suspension_kinematics",
        version="1.0.0",
        title="Ön süspansiyon kinematiği: sert noktalardan eksen, roll center, bump steer, kamber kazancı",
        description=(
            "Çift salıncaklı sol ön köşenin sert noktalarından direksiyon ekseni (KPI, kaster, göbek ofsetleri, "
            "kamber dahil scrub ve iz), direksiyon kolu, önden görünüş anlık merkezi ve roll center; ±30 mm tekerlek "
            "yolunda toe ve kamber değişimi, roll steer'in understeer gradyanına katkısı, rotillerin teker ekseninden "
            "uzaklığı ve pushrod açısı."
        ),
        method=(
            "Alt salıncak açısı θ'dan üst salıncak açısı (rotil mesafesi kısıtı) ve upright dönüşü (rot boyu kısıtı) "
            "Newton yöntemiyle çözülür; tekerlek yolu konumu θ'ya Newton ile çevrilir. Gradyanlar ±5 mm merkezî fark."
        ),
        inputs=(*CORNER_INPUTS, PortSpec(id="targets.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION)),
        outputs=tuple(PortSpec(id=f"suspension_kinematics.{k}", dimension=d, description=t) for k, d, t in _OUT),
        equations=(
            Equation(
                id="axis",
                latex="\\lambda = \\arctan\\frac{-\\Delta y}{\\Delta z},\\ \\nu = \\arctan\\frac{-\\Delta x}{\\Delta z},\\ \\Delta = U - L",
                description="Direksiyon ekseni alt ve üst rotili birleştiren doğru",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="roll_center",
                latex="h_{RC} = z_C + (z_{IC} - z_C)\\frac{0 - y_C}{y_{IC} - y_C}",
                description="Temas noktasından anlık merkeze çizilen doğrunun araç eksenini kestiği yükseklik",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="roll_steer",
                latex="K_{rs} = \\frac{d\\delta}{dz}\\,\\frac{t}{2}\\,\\varphi'",
                description="Ön roll steer katkısı; φ' hedef yalpa gradyanı",
                references=("gillespie",),
            ),
            Equation(
                id="camber_recovery",
                latex="k_\\gamma = -\\frac{d\\gamma}{dz}\\,\\frac{t}{2}",
                description="Gövde yalpası başına kamber kazancı",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(
            Assumption(id="rigid_links", text="Bağlantılar rijit, mafsallar ideal küresel; burç esnemesi yok."),
            Assumption(id="symmetric", text="Sağ köşe sol köşenin aynası; yalpada iki köşe zıt yönde aynı yolu yapar."),
            Assumption(id="tyre_contact", text="Temas noktası yüklü yarıçap kadar aşağıda; lastik deformasyonu yok."),
        ),
        references=(REF_MILLIKEN_K, REF_GILLESPIE_K),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        g = corner_geometry(inputs, inputs["targets.roll_gradient"])
        return ComputeResult(
            outputs={f"suspension_kinematics.{k}": g[k] for k, _, _ in self._OUT},
            solver={"pose": "Newton, |kısıt| < 1e-9 m", "sweep": "z ∈ {±30, ±20, ±10, ±5, 0} mm"},
        )


CASES = (
    ("cornering", "Viraj, dış teker, hedef ivmede"),
    ("braking", "Azami fren"),
    ("bump", "Tümsek (3 × statik yük)"),
)

#: Temas kuvveti bileşenleri (K-024): mekanizma yük çözümü aynı yük durumlarını kullanır
CONTACT_AXES = (("x", "boyuna (+ ileri)"), ("y", "yanal (+ sola)"), ("z", "düşey (+ yukarı)"))


def contact_ports(module_id: str) -> tuple[PortSpec, ...]:
    return tuple(
        PortSpec(
            id=f"{module_id}.{c}_contact_f{a}",
            dimension=D.FORCE,
            description=f"{cn}: temas noktasında yerden tekere kuvvet, {an}",
        )
        for c, cn in CASES
        for a, an in CONTACT_AXES
    )


class LinkLoads(CalculationModule):
    spec = ModuleSpec(
        id="link_loads",
        version="1.2.0",
        title="Ön süspansiyon bağlantı ve rotil yükleri (statik)",
        description=(
            "Temas noktasındaki kuvvetten altı iki kuvvet elemanının (dört salıncak kolu, rot, pushrod) eksenel "
            "kuvvetleri ve rotil bileşkeleri; üç yük durumu: hedef ivmede viraj dış tekeri, azami fren, 3 × statik "
            "yük tümsek."
        ),
        method=(
            "Pushrod upright'a bağlıysa 6 × 6 denge (altı iki kuvvet elemanı). Salıncağa bağlıysa önce upright "
            "(rotil kuvveti 3 bileşen, diğer salıncak, rot), sonra salıncak: pushrod kuvveti pivot ekseni etrafında "
            "moment dengesinden (K-022). Kısmi pivotlu Gauss eleme."
        ),
        inputs=(
            *CORNER_INPUTS,
            mount_port("front"),
            *TIRE_INPUTS,
            PortSpec(id="steering_effort.outer_wheel_load", dimension=D.FORCE),
            PortSpec(id="steering_effort.outer_lateral_force", dimension=D.FORCE),
            PortSpec(id="braking.max_deceleration", dimension=D.ACCELERATION),
            PortSpec(id="static_loads.weight", dimension=D.FORCE),
            PortSpec(id="static_loads.axle_load_front", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_front", dimension=D.FORCE),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
        ),
        outputs=tuple(
            PortSpec(id=f"link_loads.{c}_{m}", dimension=D.FORCE, description=f"{cn}: {mn}; + çekme, − basma")
            for c, cn in CASES
            for m, mn in zip(MEMBERS, MEMBER_NAMES, strict=True)
        )
        + tuple(
            PortSpec(id=f"link_loads.{c}_{bj}", dimension=D.FORCE, description=f"{cn}: {bn} bileşke kuvveti")
            for c, cn in CASES
            for bj, bn in (("lower_ball_joint", "alt rotil"), ("upper_ball_joint", "üst rotil"))
        )
        + contact_ports("link_loads"),
        equations=(
            Equation(
                id="equilibrium",
                latex="\\sum_k f_k \\hat{u}_k + F_C = 0,\\quad \\sum_k \\mathbf{r}_k \\times f_k \\hat{u}_k + \\mathbf{r}_C \\times F_C = 0",
                description="Upright dengesi; f_k eleman kuvveti, û_k dıştan içe birim vektör",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="braking_load",
                latex="F_z = \\frac{W_f + W D h / (g L)}{2},\\ F_x = \\mu_x(F_z) F_z",
                description="Azami frende ön köşe yükü ve fren kuvveti (temas noktasında)",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(id="static", text="Statik denge; atalet, darbe ve yorulma katsayıları yok."),
            Assumption(id="contact_force", text="Kuvvetler temas noktasında; fren momenti upright'tan karşılanır."),
            Assumption(
                id="pushrod_mount",
                text="Pushrod dış ucu seçilen parçaya bağlı (girilmezse upright, Gate VD modeli). Salıncağa bağlıysa "
                "o salıncağın bacak kuvvetleri pivot reaksiyonunun bacak yönündeki bileşenidir (salıncak eğilme de "
                "taşır); pivot reaksiyonunun salıncak ekseni boyunca bileşeni iki burca eşit paylaştırılır.",
            ),
        ),
        references=(REF_MILLIKEN_K, REF_GILLESPIE_K),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        k = _corner(i)
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        W, g = i["static_loads.weight"], i["environment.gravity"]
        Db = i["braking.max_deceleration"]
        Fzb = (i["static_loads.axle_load_front"] + W * (Db / g) * i["vehicle.cg_height"] / i["vehicle.wheelbase"]) / 2
        Fxb = tire.longitudinal_peak(Fzb, True, 0.0, i["tire.inflation_pressure"])
        cases: dict[str, Vec] = {
            "cornering": (0.0, -i["steering_effort.outer_lateral_force"], i["steering_effort.outer_wheel_load"]),
            "braking": (-Fxb, 0.0, Fzb),
            "bump": (0.0, 0.0, 3 * i["static_loads.corner_load_front"]),
        }
        out: dict[str, float] = {}
        for c, F in cases.items():
            r = k.solve_loads(F)
            if r is None:
                raise ValueError(
                    "Bağlantı sistemi tekil: iki eleman aynı doğrultuda ya da sert noktalar upright'ı taşımıyor."
                )
            f, lbj, ubj = r
            for a, v in zip("xyz", F, strict=True):
                out[f"link_loads.{c}_contact_f{a}"] = v
            for m, v in zip(MEMBERS, f, strict=True):
                out[f"link_loads.{c}_{m}"] = v
            out[f"link_loads.{c}_lower_ball_joint"] = lbj
            out[f"link_loads.{c}_upper_ball_joint"] = ubj
        return ComputeResult(outputs=out, diagnostics=mount_diagnostics(i, "front"))


REAR_CORNER_INPUTS = (
    *(PortSpec(id=f"hardpoints.{k}", dimension=D.LENGTH, kind=ValueKind.VECTOR3) for k in REAR_HARDPOINTS),
    PortSpec(id="suspension.static_camber_rear", dimension=D.ANGLE),
    PortSpec(id="vehicle.track_rear", dimension=D.LENGTH),
    PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
    PortSpec(id="tire.loaded_radius", dimension=D.LENGTH),
)


class RearSuspensionKinematics(CalculationModule):
    """Sol arka köşe; ön köşeyle aynı çözücü, rot yerine sabit toe link (direksiyon yok)."""

    _OUT = (
        ("bump_steer_gradient", D.ANGLE_PER_LENGTH, "Tekerlek yolunun ortasında dtoe/dz; + toe-out"),
        ("bump_camber_gradient", D.ANGLE_PER_LENGTH, "dγ/dz, ortada"),
        ("max_bump_steer", D.ANGLE, "±25 mm tekerlek yolunda en büyük toe değişimi"),
        ("toe_at_bump_20", D.ANGLE, "+20 mm tekerlek yolunda toe değişimi"),
        ("kingpin_inclination", D.ANGLE, "Upright ekseninin önden eğimi (alt–üst rotil)"),
        ("caster", D.ANGLE, "Upright ekseninin yandan eğimi"),
        ("scrub_radius", D.LENGTH, "Kamber dahil temas noktasından"),
        ("instant_center_y", D.LENGTH, "Önden görünüş anlık merkez, yanal"),
        ("instant_center_z", D.LENGTH, "Önden görünüş anlık merkez, yükseklik"),
        ("roll_center_height", D.LENGTH, "Arka roll center yüksekliği"),
        ("front_view_swing_arm", D.LENGTH, "Temas noktasından anlık merkeze yanal uzaklık"),
        ("camber_recovery", D.DIMENSIONLESS, "Gövde yalpası başına kamber kazancı, −(dγ/dz)·t/2"),
        ("roll_steer_understeer", D.ANGLE_PER_ACCELERATION, "Arka roll steer'in K'ya katkısı (dış teker toe-out → −)"),
        ("lower_ball_joint_radius", D.LENGTH, "Alt rotilin teker ekseninden radyal uzaklığı"),
        ("upper_ball_joint_radius", D.LENGTH, "Üst rotilin teker ekseninden radyal uzaklığı"),
        ("toe_link_outer_radius", D.LENGTH, "Toe link dış mafsalının teker ekseninden radyal uzaklığı"),
        ("pushrod_angle_from_horizontal", D.ANGLE, "Pushrod ekseninin yatay düzlemle açısı"),
        ("static_toe", D.ANGLE, "Sert noktalardan statik toe"),
        ("static_camber", D.ANGLE, "Sert noktalardan statik kamber (girdiyle aynı olmalı)"),
    )
    _FROM: ClassVar[dict[str, str]] = {"toe_link_outer_radius": "tie_rod_outer_radius"}
    spec = ModuleSpec(
        id="rear_suspension_kinematics",
        version="1.0.0",
        title="Arka süspansiyon kinematiği: sert noktalardan roll center, bump steer, kamber kazancı",
        description=(
            "Çift salıncaklı, toe linkli sol arka köşenin sert noktalarından önden görünüş anlık merkezi ve roll "
            "center; ±30 mm tekerlek yolunda toe ve kamber değişimi; arka roll steer'in understeer gradyanına "
            "katkısı; rotillerin teker ekseninden uzaklığı ve pushrod açısı."
        ),
        method=(
            "Ön köşeyle aynı çözücü (suspension_kinematics), noktalar arka aks merkezine taşınmış koordinatlarda; "
            "toe link iç ucu sabit."
        ),
        inputs=(*REAR_CORNER_INPUTS, PortSpec(id="targets.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION)),
        outputs=tuple(PortSpec(id=f"rear_suspension_kinematics.{k}", dimension=d, description=t) for k, d, t in _OUT),
        equations=(
            Equation(
                id="roll_center",
                latex="h_{RC} = z_C + (z_{IC} - z_C)\\frac{0 - y_C}{y_{IC} - y_C}",
                description="Temas noktasından anlık merkeze çizilen doğrunun araç eksenini kestiği yükseklik",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="roll_steer_rear",
                latex="K_{rs,r} = -\\frac{d\\delta_r}{dz}\\,\\frac{t_r}{2}\\,\\varphi'",
                description="Arka roll steer katkısı; dış arka tekerin toe-out'u arka aksı dönüşün dışına çevirir "
                "(oversteer). Gillespie 8.3: K_rs = (ε_f − ε_r)·φ'.",
                references=("gillespie",),
            ),
            Equation(
                id="camber_recovery",
                latex="k_\\gamma = -\\frac{d\\gamma}{dz}\\,\\frac{t_r}{2}",
                description="Gövde yalpası başına kamber kazancı",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(
            Assumption(id="rigid_links", text="Bağlantılar rijit, mafsallar ideal küresel; burç esnemesi yok."),
            Assumption(id="symmetric", text="Sağ köşe sol köşenin aynası; yalpada iki köşe zıt yönde aynı yolu yapar."),
            Assumption(id="tyre_contact", text="Temas noktası yüklü yarıçap kadar aşağıda; lastik deformasyonu yok."),
            Assumption(id="same_tyre", text="Arka yüklü yarıçap öndekiyle aynı (ayrı parametre yok)."),
        ),
        references=(REF_MILLIKEN_K, REF_GILLESPIE_K),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        g = rear_corner_geometry(inputs, inputs["targets.roll_gradient"])
        return ComputeResult(
            outputs={f"rear_suspension_kinematics.{k}": g[self._FROM.get(k, k)] for k, _, _ in self._OUT},
            solver={"pose": "Newton, |kısıt| < 1e-9 m", "sweep": "z ∈ {±30, ±20, ±10, ±5, 0} mm"},
        )


REAR_MEMBERS = ("lower_front", "lower_rear", "upper_front", "upper_rear", "toe_link", "pushrod")
REAR_MEMBER_NAMES = (
    "Alt salıncak ön kolu",
    "Alt salıncak arka kolu",
    "Üst salıncak ön kolu",
    "Üst salıncak arka kolu",
    "Toe link",
    "Pushrod",
)


class RearLinkLoads(CalculationModule):
    """Arka köşe bağlantı yükleri; ön köşedeki ``link_loads`` ile aynı denge çözümü (K-019).

    Yük durumları ön köşenin karşılığıdır. Viraj: dış arka teker, hedef yanal ivmede skidpad hızında; yük = statik
    köşe yükü + arka aero payının yarısı + arka elastik/geometrik transfer (1 − LLTD)·M'·a_y / t_r; yanal kuvvet arka
    aks ihtiyacı m_r·a_y'nin dış/iç teker kapasitesi oranında payı (``steering_effort``'taki ön köşe yöntemiyle aynı).
    Fren: azami yavaşlamada arka köşe yükü ve o yükteki lastik tepe fren kuvveti. Tümsek: 3 × statik köşe yükü.
    """

    spec = ModuleSpec(
        id="rear_link_loads",
        version="1.2.0",
        title="Arka süspansiyon bağlantı ve rotil yükleri (statik)",
        description=(
            "Arka temas noktasındaki kuvvetten altı iki kuvvet elemanının (dört salıncak kolu, toe link, pushrod) "
            "eksenel kuvvetleri ve rotil bileşkeleri; üç yük durumu: hedef ivmede viraj dış tekeri, azami fren, "
            "3 × statik yük tümsek."
        ),
        method="6 × 6 denge denklem sistemi (kuvvet ve moment), kısmi pivotlu Gauss eleme; ön köşeyle aynı çözücü.",
        inputs=(
            *REAR_CORNER_INPUTS,
            mount_port("rear"),
            *TIRE_INPUTS,
            PortSpec(id="static_loads.weight", dimension=D.FORCE),
            PortSpec(id="static_loads.axle_load_rear", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_rear", dimension=D.FORCE),
            PortSpec(id="roll_stiffness.lltd_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="roll_stiffness.overturning_moment_gradient", dimension=D.MASS_MOMENT),
            PortSpec(id="braking.max_deceleration", dimension=D.ACCELERATION),
            PortSpec(id="targets.lateral_acceleration", dimension=D.ACCELERATION),
            PortSpec(id="tests.skidpad_radius", dimension=D.LENGTH),
            PortSpec(id="aero.lift_area", dimension=D.AREA),
            PortSpec(id="aero.balance_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="environment.air_density", dimension=D.DENSITY),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
        ),
        outputs=tuple(
            PortSpec(id=f"rear_link_loads.{c}_{m}", dimension=D.FORCE, description=f"{cn}: {mn}; + çekme, − basma")
            for c, cn in CASES
            for m, mn in zip(REAR_MEMBERS, REAR_MEMBER_NAMES, strict=True)
        )
        + tuple(
            PortSpec(id=f"rear_link_loads.{c}_{bj}", dimension=D.FORCE, description=f"{cn}: {bn} bileşke kuvveti")
            for c, cn in CASES
            for bj, bn in (("lower_ball_joint", "alt rotil"), ("upper_ball_joint", "üst rotil"))
        )
        + (
            PortSpec(
                id="rear_link_loads.cornering_wheel_load", dimension=D.FORCE, description="Virajda dış arka teker yükü"
            ),
            PortSpec(
                id="rear_link_loads.cornering_lateral_force",
                dimension=D.FORCE,
                description="Virajda dış arka teker yanal kuvveti",
            ),
            PortSpec(
                id="rear_link_loads.braking_wheel_load", dimension=D.FORCE, description="Azami frende arka köşe yükü"
            ),
            PortSpec(
                id="rear_link_loads.braking_force",
                dimension=D.FORCE,
                description="Azami frende arka teker fren kuvveti",
            ),
        )
        + contact_ports("rear_link_loads"),
        equations=(
            Equation(
                id="equilibrium",
                latex="\\sum_k f_k \\hat{u}_k + F_C = 0,\\quad \\sum_k \\mathbf{r}_k \\times f_k \\hat{u}_k + \\mathbf{r}_C \\times F_C = 0",
                description="Upright dengesi; f_k eleman kuvveti, û_k dıştan içe birim vektör",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="rear_outer_load",
                latex="F_{z,o} = \\frac{W_r}{2} + \\frac{L_{aero,r}}{2} + (1 - \\chi_f)\\frac{M' a_y}{t_r}",
                description="Dış arka teker yükü; χ_f ön LLTD, M' devirme momenti gradyanı, skidpad hızında aero",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="rear_braking_load",
                latex="F_z = \\frac{W_r - W D h / (g L)}{2},\\ F_x = \\mu_x(F_z) F_z",
                description="Azami frende arka köşe yükü ve fren kuvveti (temas noktasında)",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(id="static", text="Statik denge; atalet, darbe ve yorulma katsayıları yok."),
            Assumption(
                id="contact_force", text="Kuvvetler temas noktasında; fren ve çekiş momenti upright'tan karşılanır."
            ),
            Assumption(
                id="pushrod_mount",
                text="Pushrod dış ucu seçilen parçaya bağlı (girilmezse upright); ön köşeyle aynı yöntem (K-022).",
            ),
            Assumption(
                id="axle_peak_braking",
                text="Azami frende arka teker kendi yükündeki tepe fren kuvvetinde (ideal balans); gerçek balansla daha düşük.",
            ),
            Assumption(
                id="no_traction", text="Çekiş (ivmelenme) yük durumu yok; diferansiyel ve aks momenti modellenmedi."
            ),
        ),
        references=(REF_MILLIKEN_K, REF_GILLESPIE_K),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        k = _rear_corner(i)
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        p = i["tire.inflation_pressure"]
        W, g, L, h = i["static_loads.weight"], i["environment.gravity"], i["vehicle.wheelbase"], i["vehicle.cg_height"]
        Wr, Fsr, tr = i["static_loads.axle_load_rear"], i["static_loads.corner_load_rear"], i["vehicle.track_rear"]
        ay = i["targets.lateral_acceleration"]
        V2 = ay * i["tests.skidpad_radius"]
        aR = 0.5 * i["environment.air_density"] * i["aero.lift_area"] * V2 * (1 - i["aero.balance_front"])
        dW = (1 - i["roll_stiffness.lltd_front"]) * i["roll_stiffness.overturning_moment_gradient"] * ay / tr
        Fs = Fsr + aR / 2
        Fo, Fi = Fs + dW, max(0.0, Fs - dW)

        def cap(F: float) -> float:
            return tire.lateral_peak_mirrored(F, 0.0, p) if F > 1 else 0.0

        co, ci = cap(Fo), cap(Fi)
        req = Wr / g * ay
        Fyo = min(req, co + ci) * co / (co + ci) if co + ci > 0 else 0.0
        Db = i["braking.max_deceleration"]
        Fzb = (Wr - W * (Db / g) * h / L) / 2
        if Fzb <= 0:
            raise ValueError("Azami frende arka köşe yükü sıfırın altında (arka teker kalkıyor); fren yük durumu yok.")
        Fxb = tire.longitudinal_peak(Fzb, True, 0.0, p)
        cases: dict[str, Vec] = {
            "cornering": (0.0, -Fyo, Fo),
            "braking": (-Fxb, 0.0, Fzb),
            "bump": (0.0, 0.0, 3 * Fsr),
        }
        out: dict[str, float] = {
            "rear_link_loads.cornering_wheel_load": Fo,
            "rear_link_loads.cornering_lateral_force": Fyo,
            "rear_link_loads.braking_wheel_load": Fzb,
            "rear_link_loads.braking_force": Fxb,
        }
        for c, F in cases.items():
            r = k.solve_loads(F)
            if r is None:
                raise ValueError(
                    "Arka bağlantı sistemi tekil: iki eleman aynı doğrultuda ya da sert noktalar upright'ı taşımıyor."
                )
            f, lbj, ubj = r
            for a, v in zip("xyz", F, strict=True):
                out[f"rear_link_loads.{c}_contact_f{a}"] = v
            for m, v in zip(REAR_MEMBERS, f, strict=True):
                out[f"rear_link_loads.{c}_{m}"] = v
            out[f"rear_link_loads.{c}_lower_ball_joint"] = lbj
            out[f"rear_link_loads.{c}_upper_ball_joint"] = ubj
        return ComputeResult(outputs=out, diagnostics=mount_diagnostics(i, "rear"))
