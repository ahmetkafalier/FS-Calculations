"""Direksiyon: Ackermann hedefleri, üstten bakış direksiyon mekanizması, teker geometrisi, direksiyon kuvveti.

Gate VD 'steeringTargets' (V6), 'wheelGeometry' (V7), 'steeringKinematics' ve 'steeringEffort' (V8) modüllerinden
taşındı. Sert noktalı 3B süspansiyon (V9) ayrı fazda. Bilinçli farklar docs/KARARLAR.md K-009'da.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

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
from ..params import ValidationStatus
from ..units import Dimension as D
from .tire_balance import TIRE_INPUTS, _Axle, load_tire

__all__ = ["SteeringEffort", "SteeringKinematics", "SteeringTargets", "WheelGeometry", "steer_camber"]

REF_JAZAR = Reference(
    id="jazar", citation="R. N. Jazar, Vehicle Dynamics: Theory and Application, 3rd ed., 2017", location="7. bölüm"
)
REF_MILLIKEN_STEER = Reference(
    id="milliken_rcvd",
    citation="W. F. Milliken, D. L. Milliken, Race Car Vehicle Dynamics, 1995",
    location="19. bölüm (direksiyon sistemi), s. 710",
)
REF_GILLESPIE_STEER = Reference(
    id="gillespie", citation="T. D. Gillespie, Fundamentals of Vehicle Dynamics, 1992", location="8. bölüm"
)
REF_PACEJKA_BRUSH = Reference(
    id="pacejka2012", citation="H. B. Pacejka, Tire and Vehicle Dynamics, 3rd ed., 2012", location="3.2 (fırça modeli)"
)


def _p(pid: str, dim: D, desc: str = "") -> PortSpec:
    return PortSpec(id=pid, dimension=dim, description=desc)


# ---------------------------------------------------------------------------------------------------------- V6
class SteeringTargets(CalculationModule):
    spec = ModuleSpec(
        id="steering_targets",
        version="1.0.0",
        title="Direksiyon hedefleri: Ackermann dış teker açısı, dönüş çapı, direksiyon simidi açısı",
        description=(
            "Hedef iç teker açısı ve Ackermann oranından dış teker açısı; dönüş yarıçapları, en dış köşenin süpürdüğü "
            "dönüş çapı ve hedef direksiyon oranıyla tam kilitte simit açısı. Mekanizmadan bağımsız hedef hesabı."
        ),
        method="Kapalı form; dönüş merkezi arka aks doğrultusunda (kaymasız düşük hız).",
        inputs=(
            _p("steering.max_inner_angle_target", D.ANGLE),
            _p("steering.ackermann_target", D.DIMENSIONLESS),
            _p("steering.ratio_target", D.DIMENSIONLESS),
            _p("vehicle.wheelbase", D.LENGTH),
            _p("vehicle.track_front", D.LENGTH),
            _p("vehicle.overall_width", D.LENGTH),
            _p("vehicle.front_overhang", D.LENGTH),
            _p("static_loads.cg_to_rear_axle", D.LENGTH),
        ),
        outputs=(
            _p("steering_targets.ideal_outer_angle", D.ANGLE, "Tam Ackermann dış teker açısı"),
            _p("steering_targets.outer_angle", D.ANGLE, "Hedef Ackermann oranıyla dış teker açısı"),
            _p("steering_targets.outer_wheel_radius", D.LENGTH, "Dış ön tekerin dönüş yarıçapı"),
            _p("steering_targets.rear_axle_center_radius", D.LENGTH, "Arka aks ortasının dönüş yarıçapı"),
            _p("steering_targets.inner_rear_wheel_radius", D.LENGTH),
            _p("steering_targets.max_swept_radius", D.LENGTH, "En dış ön köşenin yarıçapı"),
            _p("steering_targets.turning_diameter", D.LENGTH, "Duvardan duvara dönüş çapı"),
            _p("steering_targets.cg_radius", D.LENGTH),
            _p("steering_targets.steering_wheel_angle_at_lock", D.ANGLE),
        ),
        equations=(
            Equation(
                id="ackermann",
                latex="\\cot\\delta_{o,A} = \\cot\\delta_i + \\frac{t_f}{L},\\ \\delta_o = \\delta_i - A(\\delta_i - \\delta_{o,A})",
                description="Ackermann dış teker açısı ve yüzde Ackermann tanımı",
                references=("jazar",),
            ),
            Equation(
                id="radius",
                latex="R_1 = L \\frac{\\cot\\delta_i + \\cot\\delta_o}{2},\\ R_{max} = \\sqrt{(R_1 + w/2)^2 + (L + g)^2}",
                description="Arka aks ortası ve en dış köşe yarıçapı",
                references=("jazar",),
            ),
        ),
        assumptions=(
            Assumption(id="kinematic", text="Kaymasız düşük hız dönüşü; dönüş merkezi arka aks doğrultusunda."),
            Assumption(id="symmetric_body", text="Araç genişliği merkez hattına simetrik."),
        ),
        references=(REF_JAZAR,),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=(
            "Jazar 7. bölüm Ackermann ve dönüş yarıçapı bağıntılarıyla el hesabı: tests/unit/test_modules_phase1c.py",
        ),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        L, tf, b = i["vehicle.wheelbase"], i["vehicle.track_front"], i["static_loads.cg_to_rear_axle"]
        di, A = i["steering.max_inner_angle_target"], i["steering.ackermann_target"]
        doA = math.atan(1 / (1 / math.tan(di) + tf / L))
        dO = di - A * (di - doA)
        cot = (1 / math.tan(di) + 1 / math.tan(dO)) / 2
        R1 = L * cot
        Rmax = math.hypot(R1 + i["vehicle.overall_width"] / 2, L + i["vehicle.front_overhang"])
        return ComputeResult(
            outputs={
                "steering_targets.ideal_outer_angle": doA,
                "steering_targets.outer_angle": dO,
                "steering_targets.outer_wheel_radius": L / math.sin(dO),
                "steering_targets.rear_axle_center_radius": R1,
                "steering_targets.inner_rear_wheel_radius": R1 - tf / 2,
                "steering_targets.max_swept_radius": Rmax,
                "steering_targets.turning_diameter": 2 * Rmax,
                "steering_targets.cg_radius": math.hypot(b, L * cot),
                "steering_targets.steering_wheel_angle_at_lock": i["steering.ratio_target"] * (di + dO) / 2,
            }
        )


# ---------------------------------------------------------------------------------------------------------- V8
@dataclass(frozen=True)
class _Row:
    s: float  # kremayer yolu [m]
    di: float  # iç teker açısı [rad]
    do: float  # dış teker açısı [rad]
    ti: float  # iç taraf iletim açısı [rad]
    to: float  # dış taraf iletim açısı [rad]


@dataclass(frozen=True)
class _At:
    s: float
    di: float
    do: float
    ddi: float  # dδ_i/ds [rad/m]
    ddo: float


class _Linkage:
    """Üstten bakış dört çubuk (kremayer–rot–direksiyon kolu); Gate VD 'steeringKinematics' ile aynı çözüm.

    Koordinatlar: x ileri, y sola, orijin ön aks ortası. Kremayer sola (+y) gidince araç sağa döner: sağ teker iç.
    """

    N = 120

    def __init__(self, i: Mapping[str, Any]) -> None:
        self.yk = i["vehicle.track_front"] / 2 - i["steering.kingpin_offset_at_hub"]
        self.a = i["steering.arm_length"]
        b = i["steering.arm_angle"]
        self.KL, self.KR = (0.0, self.yk), (0.0, -self.yk)
        self.dL, self.dR = (-math.cos(b), -math.sin(b)), (-math.cos(b), math.sin(b))
        rx, ry = i["steering.rack_inner_joint_x"], i["steering.rack_inner_joint_y"]
        self.IL, self.IR = (-rx, ry), (-rx, -ry)
        OL = (self.a * self.dL[0], self.yk + self.a * self.dL[1])
        self.lt = math.hypot(OL[0] - self.IL[0], OL[1] - self.IL[1])
        self.travel = i["steering.rack_travel"]
        self.rows: list[_Row] = []
        self.ok = True
        gl = gr = 0.0
        for j in range(self.N + 1):
            sx = self.travel * j / self.N
            gl = self._solve(sx, self.KL, self.dL, self.IL, gl)
            gr = self._solve(sx, self.KR, self.dR, self.IR, gr)
            if not (math.isfinite(gl) and math.isfinite(gr)):
                self.ok = False
                self.fail_at = sx
                break
            self.rows.append(
                _Row(
                    sx,
                    -gr,
                    -gl,
                    self._tang(self.KR, self.dR, gr, sx, self.IR),
                    self._tang(self.KL, self.dL, gl, sx, self.IL),
                )
            )

    def _O(self, K: tuple[float, float], d: tuple[float, float], t: float) -> tuple[float, float]:
        c, s = math.cos(t), math.sin(t)
        return K[0] + self.a * (c * d[0] - s * d[1]), K[1] + self.a * (s * d[0] + c * d[1])

    def _solve(
        self, sx: float, K: tuple[float, float], d: tuple[float, float], I0: tuple[float, float], g: float
    ) -> float:
        t, a = g, self.a
        Ix, Iy = I0[0], I0[1] + sx
        for _ in range(40):
            Px, Py = self._O(K, d, t)
            f = (Px - Ix) ** 2 + (Py - Iy) ** 2 - self.lt**2
            dPx = a * (-math.sin(t) * d[0] - math.cos(t) * d[1])
            dPy = a * (math.cos(t) * d[0] - math.sin(t) * d[1])
            df = 2 * ((Px - Ix) * dPx + (Py - Iy) * dPy)
            if abs(df) < 1e-15:
                return math.nan
            st = f / df
            t -= st
            if abs(st) < 1e-12:
                break
        Px, Py = self._O(K, d, t)
        return t if abs(math.hypot(Px - Ix, Py - Iy) - self.lt) < 1e-9 else math.nan

    def _tang(
        self, K: tuple[float, float], d: tuple[float, float], t: float, sx: float, I0: tuple[float, float]
    ) -> float:
        Px, Py = self._O(K, d, t)
        u = (Px - K[0], Py - K[1])
        w = (I0[0] - Px, I0[1] + sx - Py)
        c = abs(u[0] * w[0] + u[1] * w[1]) / (math.hypot(*u) * math.hypot(*w))
        return math.acos(min(1.0, c))

    def at(self, avg: float) -> _At | None:
        """Ortalama teker açısı avg [rad] için doğrusal ara değer ve eğimler."""
        tb = self.rows
        for j in range(1, len(tb)):
            a0, a1 = (tb[j - 1].di + tb[j - 1].do) / 2, (tb[j].di + tb[j].do) / 2
            if a1 >= avg:
                f = (avg - a0) / ((a1 - a0) or 1.0)

                def m(x: float, y: float, f: float = f) -> float:
                    return x + (y - x) * f

                ds = tb[j].s - tb[j - 1].s
                return _At(
                    m(tb[j - 1].s, tb[j].s),
                    m(tb[j - 1].di, tb[j].di),
                    m(tb[j - 1].do, tb[j].do),
                    (tb[j].di - tb[j - 1].di) / ds,
                    (tb[j].do - tb[j - 1].do) / ds,
                )
        return None


LINKAGE_INPUTS = (
    _p("vehicle.track_front", D.LENGTH),
    _p("steering.kingpin_offset_at_hub", D.LENGTH),
    _p("steering.arm_length", D.LENGTH),
    _p("steering.arm_angle", D.ANGLE),
    _p("steering.rack_inner_joint_x", D.LENGTH),
    _p("steering.rack_inner_joint_y", D.LENGTH),
    _p("steering.rack_travel", D.LENGTH),
    _p("steering.rack_travel_per_revolution", D.LENGTH),
)


def _linkage(i: Mapping[str, Any]) -> _Linkage:
    k = _Linkage(i)
    if not k.ok:
        raise ValueError(
            f"Direksiyon mekanizması kremayer yolunun {k.fail_at * 1e3:.1f} mm'sinde çözülemiyor "
            "(rot boyu kola erişemiyor ya da ölü nokta). Kol boyu, kol açısı veya kremayer konumunu değiştir."
        )
    return k


class SteeringKinematics(CalculationModule):
    spec = ModuleSpec(
        id="steering_kinematics",
        version="1.0.0",
        title="Direksiyon mekanizması: kremayer yoluna göre teker açıları, Ackermann, dönüş çapı, iletim açısı",
        description=(
            "Üstten bakışta kremayer–rot–direksiyon kolu dört çubuk mekanizması; iki teker için kremayer yolu boyunca "
            "açılar, tam kilitte Ackermann oranı, merkezde direksiyon oranı, dönüş çapı ve en küçük iletim açısı."
        ),
        method=(
            "Kremayer yolu 120 adıma bölünür; her adımda kol açısı, rot boyu kısıtından Newton yöntemiyle çözülür "
            "(bir önceki adım başlangıç)."
        ),
        inputs=(
            *LINKAGE_INPUTS,
            _p("vehicle.wheelbase", D.LENGTH),
            _p("vehicle.overall_width", D.LENGTH),
            _p("vehicle.front_overhang", D.LENGTH),
        ),
        outputs=(
            _p("steering_kinematics.tie_rod_length", D.LENGTH, "Statik konumdan türetilen rot boyu"),
            _p("steering_kinematics.inner_angle_at_lock", D.ANGLE),
            _p("steering_kinematics.outer_angle_at_lock", D.ANGLE),
            _p("steering_kinematics.ackermann_at_lock", D.DIMENSIONLESS, "(δi − δo)/(δi − δo,A)"),
            _p("steering_kinematics.on_center_ratio", D.DIMENSIONLESS, "Merkezde simit açısı / ortalama teker açısı"),
            _p("steering_kinematics.steering_wheel_angle_at_lock", D.ANGLE),
            _p("steering_kinematics.turning_diameter", D.LENGTH),
            _p("steering_kinematics.min_transmission_angle", D.ANGLE),
            _p("steering_kinematics.transmission_angle_at_center", D.ANGLE),
        ),
        equations=(
            Equation(
                id="constraint",
                latex="\\lVert \\mathbf{O}(\\theta) - (\\mathbf{I}_0 + s\\,\\hat{y}) \\rVert = l_{rot}",
                description="Kol ucu O, kremayer ucu I; θ kol dönüşü, s kremayer yolu",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="ratio",
                latex="i_0 = \\frac{360° \\cdot s_1 / c}{(\\delta_i + \\delta_o)/2}",
                description="Merkezde direksiyon oranı; c pinyon devri başına kremayer yolu",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(
            Assumption(id="planar", text="Üstten bakış düzlemsel mekanizma; KPI, kaster ve süspansiyon hareketi yok."),
            Assumption(id="symmetric", text="Sol ve sağ mekanizma ayna simetrik."),
        ),
        references=(REF_MILLIKEN_STEER, REF_JAZAR),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        k = _linkage(i)
        L, tf = i["vehicle.wheelbase"], i["vehicle.track_front"]
        last, k0 = k.rows[-1], k.rows[1]
        di, dO = last.di, last.do
        doA = math.atan(1 / (1 / math.tan(di) + tf / L))
        R1 = L * (1 / math.tan(di) + 1 / math.tan(dO)) / 2
        c = i["steering.rack_travel_per_revolution"]
        tmin = min(min(r.ti, r.to) for r in k.rows)
        diags = []
        if tmin < math.radians(40):
            diags.append(
                Diagnostic(
                    code="low_transmission_angle",
                    severity=Severity.WARNING,
                    message=f"En küçük iletim açısı {math.degrees(tmin):.1f}° (< 40°): kuvvet iletimi zayıf, boşluk "
                    "ve sürtünme hissedilir.",
                )
            )
        return ComputeResult(
            outputs={
                "steering_kinematics.tie_rod_length": k.lt,
                "steering_kinematics.inner_angle_at_lock": di,
                "steering_kinematics.outer_angle_at_lock": dO,
                "steering_kinematics.ackermann_at_lock": (di - dO) / (di - doA),
                "steering_kinematics.on_center_ratio": (2 * math.pi * k0.s / c) / ((k0.di + k0.do) / 2),
                "steering_kinematics.steering_wheel_angle_at_lock": 2 * math.pi * k.travel / c,
                "steering_kinematics.turning_diameter": 2
                * math.hypot(R1 + i["vehicle.overall_width"] / 2, L + i["vehicle.front_overhang"]),
                "steering_kinematics.min_transmission_angle": tmin,
                "steering_kinematics.transmission_angle_at_center": k.rows[0].ti,
            },
            diagnostics=diags,
            solver={"linkage": f"{k.N} adım, Newton |Δθ| < 1e-12 rad"},
        )


# ---------------------------------------------------------------------------------------------------------- V7
def steer_camber(kpi: float, caster: float, steer: float) -> float:
    """Sol tekerin direksiyon ekseni etrafında ``steer`` [rad] döndüğünde kamber değişimi [rad] (dış üst pozitif).

    Teker dönüş ekseni Rodrigues formülüyle direksiyon ekseni etrafında döndürülür; yer düzlemindeki açı ``steer``'e
    eşit olacak dönüş Newton ile bulunur. Pozitif ``steer`` sola dönüş (sol teker iç teker).
    """
    x, y, z = -math.tan(caster), -math.tan(kpi), 1.0
    n = math.sqrt(x * x + y * y + z * z)
    u = (x / n, y / n, z / n)

    def rot(t: float) -> tuple[float, float, float]:
        # p = (0, 1, 0)
        c, s = math.cos(t), math.sin(t)
        d = u[1]
        cr = (-u[2], 0.0, u[0])  # u × p
        return (cr[0] * s + u[0] * d * (1 - c), c + u[1] * d * (1 - c), cr[2] * s + u[2] * d * (1 - c))

    def wheel(t: float) -> tuple[float, float]:
        sp = rot(t)
        return math.atan2(-sp[0], sp[1]), -math.asin(sp[2])

    t = steer
    for _ in range(30):
        st, _c = wheel(t)
        e = st - steer
        if abs(e) < 1e-12:
            break
        t -= e / ((wheel(t + 1e-7)[0] - st) / 1e-7)
    return wheel(t)[1]


class WheelGeometry(CalculationModule):
    spec = ModuleSpec(
        id="wheel_geometry",
        version="1.0.0",
        title="Teker geometrisi: scrub yarıçapı, mekanik iz, direksiyonla kamber değişimi",
        description=(
            "Zeminde direksiyon ekseni ile teker temas merkezi arasındaki yanal (scrub) ve boyuna (mekanik iz) "
            "mesafeler; KPI ve kasterin tam kilitte iç ve dış tekere getirdiği kamber değişimi."
        ),
        method="Kapalı form; kamber değişimi için direksiyon ekseni etrafında tam dönüş (Rodrigues) ve Newton.",
        inputs=(
            _p("steering.kingpin_inclination", D.ANGLE),
            _p("steering.caster", D.ANGLE),
            _p("steering.kingpin_offset_at_hub", D.LENGTH),
            _p("steering.caster_offset_at_hub", D.LENGTH),
            _p("tire.loaded_radius", D.LENGTH),
            _p("steering_kinematics.inner_angle_at_lock", D.ANGLE),
            _p("steering_kinematics.outer_angle_at_lock", D.ANGLE),
        ),
        outputs=(
            _p("wheel_geometry.scrub_radius", D.LENGTH, "Pozitif: eksen zemini temas merkezinin içinde"),
            _p("wheel_geometry.mechanical_trail", D.LENGTH),
            _p("wheel_geometry.steer_camber_outer_at_lock", D.ANGLE, "Dış teker; negatif = üst içe"),
            _p("wheel_geometry.steer_camber_inner_at_lock", D.ANGLE),
        ),
        equations=(
            Equation(
                id="scrub",
                latex="d = s_l - r_l \\tan\\lambda,\\ t_m = r_l \\tan\\nu + k_o",
                description="Scrub yarıçapı ve mekanik iz; λ KPI, ν kaster",
                references=("milliken_rcvd", "gillespie"),
            ),
            Equation(
                id="steer_camber",
                latex="\\mathbf{s}' = R(\\hat{\\mathbf{k}}, \\theta)\\,\\hat{\\mathbf{y}},\\ \\gamma = -\\arcsin s'_z",
                description="Dönüş ekseninin direksiyon ekseni k etrafında dönmesi",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(
            Assumption(id="static_camber_zero", text="Kamber değişimi sıfır statik kamberden; statik kamber eklenir."),
            Assumption(id="rigid_tyre", text="Lastik deformasyonu ve yükle temas noktası kayması yok."),
        ),
        references=(REF_MILLIKEN_STEER, REF_GILLESPIE_STEER),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=(
            "Scrub ve iz: Milliken 19.1 bağıntısıyla el hesabı; direksiyon kamberi: küçük açı yaklaşımı "
            "Δγ ≈ ν sin δ + λ(1 − cos δ) ile karşılaştırma (tests/unit/test_modules_phase1c.py)",
        ),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        lam, nu, rl = i["steering.kingpin_inclination"], i["steering.caster"], i["tire.loaded_radius"]
        return ComputeResult(
            outputs={
                "wheel_geometry.scrub_radius": i["steering.kingpin_offset_at_hub"] - rl * math.tan(lam),
                "wheel_geometry.mechanical_trail": rl * math.tan(nu) + i["steering.caster_offset_at_hub"],
                "wheel_geometry.steer_camber_outer_at_lock": steer_camber(
                    lam, nu, -i["steering_kinematics.outer_angle_at_lock"]
                ),
                "wheel_geometry.steer_camber_inner_at_lock": steer_camber(
                    lam, nu, i["steering_kinematics.inner_angle_at_lock"]
                ),
            }
        )


# ---------------------------------------------------------------------------------------------------------- effort
def pneumatic_trail(tp0: float, u: float) -> float:
    """Fırça modeli (parabolik basınç): F/F_max = 1 − (1 − λ)³, t_p = t_p0 (1 − λ)³ / (1 − λ + λ²/3)."""
    if u >= 1:
        return 0.0
    lam = 1 - float((1 - max(0.0, u)) ** (1 / 3))
    return tp0 * (1 - lam) ** 3 / (1 - lam + lam * lam / 3)


def parking_moment(
    Fz: float, pressure: float, mu: float, trail: float, scrub: float, rolling: bool
) -> tuple[float, float]:
    """Duran araçta dairesel temas yüzeyinin direksiyon ekseni zemin noktası etrafındaki tam kayma sürtünme momenti.

    Dönüş: (M [N·m], temas yarıçapı [m]). Yüzey basıncı şişirme basıncına eşit (R_c = √(F_z / π p)), 40 × 40 hücre.
    ``rolling``: araç yavaşça yuvarlanıyor (teker kendi ekseninde dönüyor), temasın merkez hızı çıkarılır.
    """
    Rc = math.sqrt(Fz / (math.pi * pressure))
    t, d, n = trail, scrub, 40
    h = 2 * Rc / n
    q = Fz / (math.pi * Rc * Rc)
    M = 0.0
    for a in range(n):
        ex = -Rc + (a + 0.5) * h
        for b in range(n):
            ey = -Rc + (b + 0.5) * h
            if ex * ex + ey * ey > Rc * Rc:
                continue
            rx, ry = ex - t, ey + d
            vx, vy = -ry, rx
            if rolling:
                vx += d
            vm = math.hypot(vx, vy)
            if vm < 1e-15:
                continue
            fx, fy = -mu * q * h * h * vx / vm, -mu * q * h * h * vy / vm
            M += rx * fy - ry * fx
    return -M, Rc


class SteeringEffort(CalculationModule):
    spec = ModuleSpec(
        id="steering_effort",
        version="1.0.0",
        title="Direksiyon kuvveti: hedef yanal ivmede simit torku, kilitte tork, fren geri tepmesi, park torku",
        description=(
            "Skidpad yarıçapında hedef yanal ivmede ön tekerlerin direksiyon ekseni etrafındaki momentleri (mekanik iz, "
            "pnömatik iz, KPI ve kaster kaldırma momentleri) mekanizma oranlarıyla simide aktarılır. Ayrıca tam kilitte "
            "statik tork, azami frende %10 ön fren farkının geri tepmesi, direksiyonla dış teker kamberi ve duran araçta "
            "park torku."
        ),
        method=(
            "Direksiyon açısı kararlı dairesel hareketten (MF 6.1 aks kayma açıları); teker açıları ve dδ/dθ "
            "mekanizma tablosundan ara değerle; park momenti 40 × 40 hücrede tam kayma sürtünmesi toplamı."
        ),
        inputs=(
            *TIRE_INPUTS,
            *LINKAGE_INPUTS,
            _p("steering.kingpin_inclination", D.ANGLE),
            _p("steering.caster", D.ANGLE),
            _p("steering.efficiency", D.DIMENSIONLESS),
            _p("tire.pneumatic_trail_initial", D.LENGTH),
            _p("wheel_geometry.scrub_radius", D.LENGTH),
            _p("wheel_geometry.mechanical_trail", D.LENGTH),
            _p("steering_kinematics.on_center_ratio", D.DIMENSIONLESS),
            _p("static_loads.weight", D.FORCE),
            _p("static_loads.axle_load_front", D.FORCE),
            _p("static_loads.axle_load_rear", D.FORCE),
            _p("static_loads.corner_load_front", D.FORCE),
            _p("static_loads.corner_load_rear", D.FORCE),
            _p("roll_stiffness.lltd_front", D.DIMENSIONLESS),
            _p("roll_stiffness.overturning_moment_gradient", D.MASS_MOMENT),
            _p("roll_stiffness.outer_camber_front_at_target", D.ANGLE),
            _p("tire_static.lateral_friction_front", D.DIMENSIONLESS),
            _p("braking.max_deceleration", D.ACCELERATION),
            _p("braking.ideal_front_share", D.DIMENSIONLESS),
            _p("vehicle.wheelbase", D.LENGTH),
            _p("vehicle.track_rear", D.LENGTH),
            _p("suspension.static_camber_front", D.ANGLE),
            _p("suspension.static_camber_rear", D.ANGLE),
            _p("suspension.camber_recovery_front", D.DIMENSIONLESS),
            _p("suspension.camber_recovery_rear", D.DIMENSIONLESS),
            _p("suspension.compliance_steer_front", D.ANGLE_PER_ACCELERATION),
            _p("suspension.compliance_steer_rear", D.ANGLE_PER_ACCELERATION),
            _p("targets.roll_gradient", D.ANGLE_PER_ACCELERATION),
            _p("tire.vertical_stiffness", D.LINEAR_STIFFNESS),
            _p("targets.lateral_acceleration", D.ACCELERATION),
            _p("tests.skidpad_radius", D.LENGTH),
            _p("aero.lift_area", D.AREA),
            _p("aero.balance_front", D.DIMENSIONLESS),
            _p("environment.air_density", D.DENSITY),
            _p("environment.gravity", D.ACCELERATION),
        ),
        outputs=(
            _p("steering_effort.steering_wheel_torque", D.TORQUE, "Hedef yanal ivmede simit torku"),
            _p("steering_effort.torque_mechanical_trail", D.TORQUE),
            _p("steering_effort.torque_pneumatic_trail", D.TORQUE),
            _p("steering_effort.torque_kingpin", D.TORQUE, "KPI kaldırma momenti payı"),
            _p("steering_effort.torque_caster", D.TORQUE, "Kaster kaldırma momenti payı"),
            _p("steering_effort.front_tire_utilization", D.DIMENSIONLESS, "Gereken / mevcut ön aks yanal kuvveti"),
            _p("steering_effort.pneumatic_trail", D.LENGTH),
            _p("steering_effort.mean_wheel_angle", D.ANGLE, "Hedef ivmede ortalama ön teker açısı"),
            _p("steering_effort.outer_wheel_load", D.FORCE),
            _p("steering_effort.inner_wheel_load", D.FORCE),
            _p("steering_effort.steering_wheel_torque_at_lock", D.TORQUE, "Tam kilitte, yanal kuvvet yok"),
            _p("steering_effort.brake_kickback_torque", D.TORQUE, "Azami frende %10 ön fren kuvveti farkıyla"),
            _p("steering_effort.outer_camber_with_steer", D.ANGLE, "Yalpa + direksiyon, hedef ivmede"),
            _p("steering_effort.parking_torque_rolling", D.TORQUE),
            _p("steering_effort.parking_torque_stationary", D.TORQUE),
            _p("steering_effort.contact_patch_radius", D.LENGTH),
        ),
        equations=(
            Equation(
                id="kingpin_moment",
                latex="M_k = F_y t_m + F_y t_p \\cos\\sqrt{\\lambda^2+\\nu^2} + F_z d \\sin\\lambda \\sin\\delta \\mp F_z d \\sin\\nu \\cos\\delta",
                description="Bir tekerin direksiyon ekseni etrafındaki momenti; − dış teker",
                references=("milliken_rcvd", "gillespie"),
            ),
            Equation(
                id="wheel_torque",
                latex="T_{sw} = \\frac{M_{k,o} \\frac{d\\delta_o}{d\\theta} + M_{k,i} \\frac{d\\delta_i}{d\\theta}}{\\eta_s},\\ \\frac{d\\delta}{d\\theta} = \\frac{d\\delta}{ds} \\frac{c}{2\\pi}",
                description="Simit torku; θ simit açısı",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="brush",
                latex="\\frac{F_y}{F_{max}} = 1 - (1-\\lambda)^3,\\ t_p = t_{p0} \\frac{(1-\\lambda)^3}{1 - \\lambda + \\lambda^2/3}",
                description="Fırça modelinde kullanım oranına göre pnömatik iz",
                references=("pacejka2012",),
            ),
            Equation(
                id="kickback",
                latex="T_{kb} = \\frac{0{,}1\\, F_{x,f}(D_{max})/2 \\cdot d}{i_0 \\eta_s}",
                description="İki ön teker arasında %10 fren kuvveti farkı",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(id="no_aligning_mf", text="Hizalama momenti MF Mz yerine fırça modeli pnömatik iziyle."),
            Assumption(
                id="force_split",
                text="Ön aks yanal kuvveti iç ve dış tekere tepe kapasiteleri oranında bölünür; kamber yok sayılır.",
            ),
            Assumption(id="patch_pressure", text="Park torkunda temas basıncı düzgün ve şişirme basıncına eşit."),
            Assumption(id="kickback_10", text="Fren geri tepmesinde ön tekerler arası %10 fren kuvveti farkı."),
        ),
        references=(REF_MILLIKEN_STEER, REF_GILLESPIE_STEER, REF_PACEJKA_BRUSH),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        p, g = i["tire.inflation_pressure"], i["environment.gravity"]
        k = _linkage(i)
        lam, nu, eta = i["steering.kingpin_inclination"], i["steering.caster"], i["steering.efficiency"]
        d, tm = i["wheel_geometry.scrub_radius"], i["wheel_geometry.mechanical_trail"]
        tf, L, Rsk, ay = (
            i["vehicle.track_front"],
            i["vehicle.wheelbase"],
            i["tests.skidpad_radius"],
            i["targets.lateral_acceleration"],
        )
        lt, Mt = i["roll_stiffness.lltd_front"], i["roll_stiffness.overturning_moment_gradient"]
        Fsf = i["static_loads.corner_load_front"]
        mf, mr = i["static_loads.axle_load_front"] / g, i["static_loads.axle_load_rear"] / g
        kz, phg = i["tire.vertical_stiffness"], i["targets.roll_gradient"]
        c = i["steering.rack_travel_per_revolution"] / (2 * math.pi)  # dδ/dθ = dδ/ds · c [m/rad]

        def mu(F: float) -> float:
            return tire.lateral_peak_mirrored(F, 0.0, p) / F if F > 1 else 0.0

        def kpm(Fz: float, Fy: float, tp: float, dw: float, outer: bool) -> tuple[float, float, float, float]:
            ck = math.cos(math.hypot(lam, nu))
            return (
                Fy * tm,
                Fy * tp * ck,
                Fz * d * math.sin(lam) * math.sin(dw),
                (-1 if outer else 1) * Fz * d * math.sin(nu) * math.cos(dw),
            )

        # hedef ivmede ortalama teker açısı: δ = L/R + α_f − α_r + (c_f − c_r) a_y
        axle = [
            _Axle(
                tire,
                p,
                i[f"static_loads.corner_load_{s}"],
                m,
                sh * Mt,
                t,
                i[f"suspension.static_camber_{s}"],
                i[f"suspension.camber_recovery_{s}"],
                phg,
                kz,
            )
            for s, m, sh, t in (("front", mf, lt, tf), ("rear", mr, 1 - lt, i["vehicle.track_rear"]))
        ]
        af, ar = axle[0].slip(ay), axle[1].slip(ay)
        if not (math.isfinite(af) and math.isfinite(ar)):
            raise ValueError("Hedef yanal ivme aks limitinin üstünde; direksiyon kuvveti hesaplanamaz.")
        dav = L / Rsk + af - ar + (i["suspension.compliance_steer_front"] - i["suspension.compliance_steer_rear"]) * ay
        pt = k.at(max(math.radians(0.01), dav))
        if pt is None:
            raise ValueError("Hedef ivmedeki direksiyon açısı mekanizmanın kilit açısının üstünde.")
        V = math.sqrt(ay * Rsk)
        aF = 0.5 * i["environment.air_density"] * i["aero.lift_area"] * V * V * i["aero.balance_front"]
        Fs, dW = Fsf + aF / 2, lt * Mt * ay / tf
        Fo, Fi = Fs + dW, max(0.0, Fs - dW)
        co, ci = mu(Fo) * Fo, mu(Fi) * Fi
        cap, req = co + ci, mf * ay
        u = min(1.0, req / cap)
        tp = pneumatic_trail(i["tire.pneumatic_trail_initial"], u)
        Fyo, Fyi = min(req, cap) * co / cap, min(req, cap) * ci / cap
        mo, mi = kpm(Fo, Fyo, tp, pt.do, True), kpm(Fi, Fyi, tp, pt.di, False)
        wo, wi = pt.ddo * c, pt.ddi * c
        parts = [(mo[j] * wo + mi[j] * wi) / eta for j in range(4)]
        # tam kilit, statik
        t1, t0 = k.rows[-1], k.rows[-2]
        ddi, ddo = (t1.di - t0.di) / (t1.s - t0.s) * c, (t1.do - t0.do) / (t1.s - t0.s) * c
        lo, li = kpm(Fsf, 0, 0, t1.do, True), kpm(Fsf, 0, 0, t1.di, False)
        lock = ((lo[2] + lo[3]) * ddo + (li[2] + li[3]) * ddi) / eta
        sr0 = i["steering_kinematics.on_center_ratio"]
        capF = i["braking.ideal_front_share"] * i["static_loads.weight"] / g * i["braking.max_deceleration"]
        kick = 0.1 * capF / 2 * d / (sr0 * eta)
        muS = i["tire_static.lateral_friction_front"]
        Mroll, Rc = parking_moment(Fsf, p, muS, tm, d, True)
        Mlock, _ = parking_moment(Fsf, p, muS, tm, d, False)
        diags = []
        if Fi < tire.p.get("FZMIN", 0.0):
            diags.append(
                Diagnostic(
                    code="tire_validity",
                    severity=Severity.WARNING,
                    message=f"İç ön teker yükü {Fi:.0f} N lastik dosyasının FZMIN değerinin altında.",
                )
            )
        return ComputeResult(
            outputs={
                "steering_effort.steering_wheel_torque": sum(parts),
                "steering_effort.torque_mechanical_trail": parts[0],
                "steering_effort.torque_pneumatic_trail": parts[1],
                "steering_effort.torque_kingpin": parts[2],
                "steering_effort.torque_caster": parts[3],
                "steering_effort.front_tire_utilization": u,
                "steering_effort.pneumatic_trail": tp,
                "steering_effort.mean_wheel_angle": dav,
                "steering_effort.outer_wheel_load": Fo,
                "steering_effort.inner_wheel_load": Fi,
                "steering_effort.steering_wheel_torque_at_lock": lock,
                "steering_effort.brake_kickback_torque": kick,
                "steering_effort.outer_camber_with_steer": i["roll_stiffness.outer_camber_front_at_target"]
                + steer_camber(lam, nu, -pt.do),
                "steering_effort.parking_torque_rolling": 2 * Mroll / (sr0 * eta),
                "steering_effort.parking_torque_stationary": 2 * Mlock / (sr0 * eta),
                "steering_effort.contact_patch_radius": Rc,
            },
            diagnostics=diags,
        )
