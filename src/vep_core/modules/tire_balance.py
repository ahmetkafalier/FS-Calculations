"""Lastik statik özellikleri ve kararlı-durum denge (Gate VD 'base', 'balance' ve 'tireMF' modüllerinden taşındı).

Gate VD'ye göre bilinçli farklar (docs/KARARLAR.md, K-006):
  1. Aks limiti, iki tekerin aynı slip açısındaki toplam kuvvetinin en büyüğüdür (max_α Σ F). Gate VD tekerlerin ayrı
     ayrı tepe değerlerini topluyordu; tekerler tepeye farklı açılarda ulaştığı için bu biraz iyimserdir.
  2. Direksiyon açısı eğrisi aks limitiyle aynı devrilme momentini (yalpa terimi dahil) kullanır; Gate VD eğride
     yalnız W·h kullanıyordu.
  3. Viraj katılığı statik kamberde hesaplanır (Gate VD 0° kamberde).
  4. Kayma açısı MF 6.1 tanımına uygun olarak α* = tan(α) ile girer (Gate VD α).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from scipy.optimize import brentq, minimize_scalar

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
    Validity,
)
from ..params import ValidationStatus, ValueKind
from ..tire import MF61Tire
from ..units import Dimension as D

__all__ = ["SteadyStateBalance", "TireStatic", "load_tire"]

REF_PACEJKA = Reference(
    id="pacejka2012", citation="H. B. Pacejka, Tire and Vehicle Dynamics, 3rd ed., 2012", location="4.3.2 (MF 6.1)"
)
REF_MILLIKEN = Reference(
    id="milliken_rcvd",
    citation="W. F. Milliken, D. L. Milliken, Race Car Vehicle Dynamics, 1995",
    location="5. ve 18. bölümler",
)
REF_GILLESPIE = Reference(
    id="gillespie", citation="T. D. Gillespie, Fundamentals of Vehicle Dynamics, 1992", location="6. bölüm"
)

ALPHA_MAX = math.radians(35.0)  # aks tepe kuvveti aranan üst sınır


@lru_cache(maxsize=16)
def _load(path: str, mtime_ns: int) -> MF61Tire:
    return MF61Tire.from_tir(path)


def load_tire(path: Path | str) -> MF61Tire:
    p = Path(path)
    return _load(str(p.resolve()), p.stat().st_mtime_ns)


TIRE_INPUTS = (
    PortSpec(id="tire.model_file", dimension=D.DIMENSIONLESS, kind=ValueKind.ASSET, description="MF 6.1 .tir"),
    PortSpec(id="tire.inflation_pressure", dimension=D.PRESSURE),
)


class TireStatic(CalculationModule):
    spec = ModuleSpec(
        id="tire_static",
        version="1.0.0",
        title="Lastik: statik yükte sürtünme ve viraj katılığı",
        description=(
            "MF 6.1 lastik modelinden statik köşe yüklerinde yanal tepe sürtünmesi, viraj katılığı ve frenleme "
            "sürtünmesi; projedeki lastik dikey katılığı ve yüklü yarıçapın dosyayla tutarlılığı."
        ),
        method="MF 6.1 saf kayma, kapalı form tepe değerleri.",
        inputs=(
            *TIRE_INPUTS,
            PortSpec(id="static_loads.corner_load_front", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_rear", dimension=D.FORCE),
            PortSpec(id="suspension.static_camber_front", dimension=D.ANGLE),
            PortSpec(id="suspension.static_camber_rear", dimension=D.ANGLE),
            PortSpec(id="tire.vertical_stiffness", dimension=D.LINEAR_STIFFNESS),
            PortSpec(id="tire.loaded_radius", dimension=D.LENGTH),
        ),
        outputs=(
            PortSpec(id="tire_static.lateral_friction_front", dimension=D.DIMENSIONLESS, description="μ_y, 0° kamber"),
            PortSpec(id="tire_static.lateral_friction_rear", dimension=D.DIMENSIONLESS, description="μ_y, 0° kamber"),
            PortSpec(
                id="tire_static.cornering_stiffness_front",
                dimension=D.CORNERING_STIFFNESS,
                description="Lastik başına K_yα, statik kamberde",
            ),
            PortSpec(
                id="tire_static.cornering_stiffness_rear",
                dimension=D.CORNERING_STIFFNESS,
                description="Lastik başına K_yα, statik kamberde",
            ),
            PortSpec(id="tire_static.braking_friction_front", dimension=D.DIMENSIONLESS, description="μ_x fren"),
            PortSpec(id="tire_static.braking_friction_rear", dimension=D.DIMENSIONLESS, description="μ_x fren"),
            PortSpec(
                id="tire_static.loaded_radius_from_file",
                dimension=D.LENGTH,
                description="R0 − ortalama statik yük / k_z",
            ),
        ),
        equations=(
            Equation(
                id="mu_y",
                latex="\\mu_y = (p_{Dy1} + p_{Dy2} df_z)(1 + p_{py3} dp_i + p_{py4} dp_i^2)(1 - p_{Dy3}\\gamma^{*2})",
                description="Yanal tepe sürtünmesi (4.E23)",
                references=("pacejka2012",),
            ),
            Equation(
                id="k_ya",
                latex="K_{y\\alpha} = p_{Ky1} F_{z0}(1+p_{py1}dp_i)(1-p_{Ky3}|\\gamma^*|)\\sin\\left[p_{Ky4}\\arctan\\frac{F_z}{(p_{Ky2}+p_{Ky5}\\gamma^{*2})(1+p_{py2}dp_i)F_{z0}}\\right]",
                description="Viraj katılığı (4.E25)",
                references=("pacejka2012",),
            ),
            Equation(
                id="mu_x_brake",
                latex="\\mu_{x,fren} = (D_x - S_{Vx})/F_z",
                description="Fren tepe kuvveti (4.E9–4.E18)",
                references=("pacejka2012",),
            ),
        ),
        assumptions=(
            Assumption(id="pure_slip", text="Saf kayma; birleşik kayma yok."),
            Assumption(id="mirrored", text="Sol ve sağ lastik ayna simetrik; yanal sürtünme iki yönün ortalaması."),
        ),
        references=(REF_PACEJKA,),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=(
            "MF 6.1 tepe kuvveti, kullanıcının MF 6.1 direksiyon çalışma kitabıyla (Excel, 1000 N'da 0°, ±2° kamber) 0,1 N içinde",
            "Kapalı form tepe değerinin eğrinin sayısal maksimumuyla tutarlılığı",
        ),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        tire = load_tire(ctx.asset_path(inputs["tire.model_file"]))
        p = inputs["tire.inflation_pressure"]
        Ff, Fr = inputs["static_loads.corner_load_front"], inputs["static_loads.corner_load_rear"]
        gf, gr = inputs["suspension.static_camber_front"], inputs["suspension.static_camber_rear"]
        diags: list[Diagnostic] = []
        for name, fz, g in (("ön", Ff, gf), ("arka", Fr, gr)):
            for issue in tire.validity(fz, g, p):
                diags.append(
                    Diagnostic(code="tire_validity", severity=Severity.WARNING, message=f"{name}: {issue.message()}")
                )
        kz = tire.vertical_stiffness
        r_file = tire.unloaded_radius - (Ff + Fr) / 2 / kz
        kt = inputs["tire.vertical_stiffness"]
        if abs(kt - kz) / kz > 0.05:
            diags.append(
                Diagnostic(
                    code="tire_stiffness_mismatch",
                    severity=Severity.WARNING,
                    port="tire.vertical_stiffness",
                    message=f"Lastik dikey katılığı {kt / 1e3:.1f} N/mm, dosyada {kz / 1e3:.1f} N/mm. "
                    "Değer değiştirilmedi; tutarlı olması gerekir.",
                )
            )
        rl = inputs["tire.loaded_radius"]
        if abs(rl - r_file) > 0.003:
            diags.append(
                Diagnostic(
                    code="tire_radius_mismatch",
                    severity=Severity.WARNING,
                    port="tire.loaded_radius",
                    message=f"Yüklü yarıçap {rl * 1e3:.1f} mm, dosyadan {r_file * 1e3:.1f} mm.",
                )
            )
        return ComputeResult(
            outputs={
                "tire_static.lateral_friction_front": tire.lateral_peak_mirrored(Ff, 0.0, p) / Ff,
                "tire_static.lateral_friction_rear": tire.lateral_peak_mirrored(Fr, 0.0, p) / Fr,
                "tire_static.cornering_stiffness_front": tire.cornering_stiffness(Ff, gf, p),
                "tire_static.cornering_stiffness_rear": tire.cornering_stiffness(Fr, gr, p),
                "tire_static.braking_friction_front": tire.longitudinal_peak(Ff, True, 0.0, p) / Ff,
                "tire_static.braking_friction_rear": tire.longitudinal_peak(Fr, True, 0.0, p) / Fr,
                "tire_static.loaded_radius_from_file": r_file,
            },
            diagnostics=diags,
            solver={"tire": tire.name},
        )


class _Axle:
    """Bir aksın yanal kuvvet kapasitesi: yük transferi ve yalpa kaynaklı kamberle."""

    def __init__(
        self,
        tire: MF61Tire,
        pressure: float,
        Fs: float,
        mass: float,
        dM: float,
        t: float,
        camber0: float,
        recovery: float,
        roll_grad: float,
        kt: float,
        aero: float = 0.0,
    ) -> None:
        self.tire, self.p, self.Fs, self.mass, self.dM, self.t = tire, pressure, Fs, mass, dM, t
        self.g0, self.rec, self.phi_g, self.kt = camber0, recovery, roll_grad, kt
        self.aero = aero  # aks aero yükü [N]
        self.evals = 0

    def wheels(self, ay: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """((Fz_dış, lean_dış), (Fz_iç, lean_iç)); lean: virajın merkezine doğru yatma [rad]."""
        dF = self.dM * ay / self.t
        phi = self.phi_g * ay
        pt = 2 * dF / (self.kt * self.t)
        co = self.g0 + (phi - pt) * (1 - self.rec) + pt
        ci = self.g0 - (phi - pt) * (1 - self.rec) - pt
        F0 = self.Fs + self.aero / 2
        return (F0 + dF, -co), (max(0.0, F0 - dF), ci)

    def force(self, alpha: float, ay: float) -> float:
        self.evals += 1
        (fo, lo), (fi, li) = self.wheels(ay)
        return self.tire.lateral_mirrored(alpha, fo, lo, self.p) + self.tire.lateral_mirrored(alpha, fi, li, self.p)

    def peak(self, ay: float) -> tuple[float, float]:
        r = minimize_scalar(
            lambda a: -self.force(a, ay), bounds=(0.0, ALPHA_MAX), method="bounded", options={"xatol": 1e-7}
        )
        return float(-r.fun), float(r.x)

    def limit(self) -> float:
        def f(ay: float) -> float:
            return self.peak(ay)[0] - self.mass * ay

        hi = 100.0
        if f(hi) > 0:
            raise ValueError("Aks limiti 100 m/s² üzerinde; girdi tutarsız")
        return float(brentq(f, 0.5, hi, xtol=1e-9))

    def slip(self, ay: float) -> float:
        req = self.mass * ay
        pk, ap = self.peak(ay)
        if req > pk:
            return math.nan
        return float(brentq(lambda a: self.force(a, ay) - req, 0.0, ap, xtol=1e-12))


class SteadyStateBalance(CalculationModule):
    spec = ModuleSpec(
        id="steady_state_balance",
        version="1.0.0",
        title="Kararlı-durum denge: understeer gradyanı, aks limitleri, limite yakın davranış",
        description=(
            "Doğrusal understeer gradyanı ve kritik hız; MF 6.1 lastikle yük transferi ve yalpa kamberi dahil ön ve "
            "arka aks yanal limitleri; skidpad yarıçapında direksiyon açısı eğrisinden limitin %75–85'inde "
            "yerel understeer gradyanı."
        ),
        method=(
            "Aks limiti: max_α Σ F_y(α) = m_aks a_y kökü (Brent); tepe: sınırlı tek boyutlu en büyükleme. Slip açısı: "
            "Brent kök bulma."
        ),
        inputs=(
            *TIRE_INPUTS,
            PortSpec(id="static_loads.axle_load_front", dimension=D.FORCE),
            PortSpec(id="static_loads.axle_load_rear", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_front", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_rear", dimension=D.FORCE),
            PortSpec(id="tire_static.cornering_stiffness_front", dimension=D.CORNERING_STIFFNESS),
            PortSpec(id="tire_static.cornering_stiffness_rear", dimension=D.CORNERING_STIFFNESS),
            PortSpec(id="roll_geometry.overturning_moment_gradient", dimension=D.MASS_MOMENT),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="vehicle.track_front", dimension=D.LENGTH),
            PortSpec(id="vehicle.track_rear", dimension=D.LENGTH),
            PortSpec(
                id="targets.lltd_front",
                dimension=D.DIMENSIONLESS,
                validity=Validity(min=0.3, max=0.7, note="Yük transferi dağılımı bu aralığın dışında olağan değil."),
            ),
            PortSpec(id="targets.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="suspension.static_camber_front", dimension=D.ANGLE),
            PortSpec(id="suspension.static_camber_rear", dimension=D.ANGLE),
            PortSpec(id="suspension.camber_recovery_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="suspension.camber_recovery_rear", dimension=D.DIMENSIONLESS),
            PortSpec(id="suspension.compliance_steer_front", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="suspension.compliance_steer_rear", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="tire.vertical_stiffness", dimension=D.LINEAR_STIFFNESS),
            PortSpec(id="tests.skidpad_radius", dimension=D.LENGTH),
        ),
        outputs=(
            PortSpec(
                id="steady_state_balance.understeer_gradient",
                dimension=D.ANGLE_PER_ACCELERATION,
                description="K; negatif = oversteer",
            ),
            PortSpec(
                id="steady_state_balance.critical_speed",
                dimension=D.VELOCITY,
                description="K < 0 ise kritik hız; değilse tanımsız (NaN)",
            ),
            PortSpec(id="steady_state_balance.axle_limit_front", dimension=D.ACCELERATION),
            PortSpec(id="steady_state_balance.axle_limit_rear", dimension=D.ACCELERATION),
            PortSpec(id="steady_state_balance.lateral_limit", dimension=D.ACCELERATION),
            PortSpec(
                id="steady_state_balance.limit_balance",
                dimension=D.ACCELERATION,
                description="arka − ön aks limiti; negatif = arka önce doyar",
            ),
            PortSpec(
                id="steady_state_balance.local_understeer_gradient_near_limit",
                dimension=D.ANGLE_PER_ACCELERATION,
                description="Limitin %75–85'i arasında dδ/da_y",
            ),
        ),
        equations=(
            Equation(
                id="understeer_gradient",
                latex="K = \\frac{m_f}{C_{\\alpha f}} - \\frac{m_r}{C_{\\alpha r}} + c_f - c_r",
                description="Doğrusal understeer gradyanı; C aks viraj katılığı",
                references=("gillespie",),
            ),
            Equation(
                id="critical_speed",
                latex="V_{kr} = \\sqrt{L / |K|}\\ \\ (K < 0)",
                description="Kritik hız",
                references=("gillespie",),
            ),
            Equation(
                id="load_transfer",
                latex="\\Delta F_{z} = \\lambda \\frac{dM_t}{da_y} \\frac{a_y}{t}",
                description="Aks başına yanal yük transferi; λ aksın LLTD payı",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="camber_in_roll",
                latex="\\gamma_{dış} = \\gamma_0 + (\\varphi - \\varphi_t)(1 - k) + \\varphi_t,\\ \\varphi = \\varphi' a_y,\\ \\varphi_t = \\frac{2\\Delta F_z}{k_z t}",
                description="Yalpa ve lastik esnemesinden kamber",
            ),
            Equation(
                id="axle_limit",
                latex="\\max_{\\alpha} \\sum_{dış,iç} F_y(\\alpha, F_z, \\gamma) = m_{aks} a_y",
                description="Aks yanal limiti",
                references=("milliken_rcvd", "pacejka2012"),
            ),
            Equation(
                id="steer_angle",
                latex="\\delta = \\frac{L}{R} + \\alpha_f - \\alpha_r + (c_f - c_r) a_y",
                description="Kararlı dairesel harekette tekerlek açısı",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(id="quasi_static", text="Kararlı durum; yaw ve yalpa dinamiği yok."),
            Assumption(id="same_slip", text="Bir aksın iki tekeri aynı slip açısında; Ackermann ve toe etkisi yok."),
            Assumption(id="roll_target", text="Gövde yalpası hedef yalpa gradyanıyla doğrusal."),
            Assumption(id="no_aero", text="Aero yükü yok (düşük hız)."),
            Assumption(id="mass_split", text="Aksın gereken yanal kuvveti statik aks kütlesiyle orantılı (m_aks a_y)."),
        ),
        references=(REF_GILLESPIE, REF_MILLIKEN, REF_PACEJKA),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        p, g = i["tire.inflation_pressure"], i["environment.gravity"]
        mf, mr = i["static_loads.axle_load_front"] / g, i["static_loads.axle_load_rear"] / g
        L, R = i["vehicle.wheelbase"], i["tests.skidpad_radius"]
        cf, cr = i["suspension.compliance_steer_front"], i["suspension.compliance_steer_rear"]
        Cf, Cr = 2 * i["tire_static.cornering_stiffness_front"], 2 * i["tire_static.cornering_stiffness_rear"]
        K = mf / Cf - mr / Cr + cf - cr
        diags: list[Diagnostic] = []
        vcrit = math.sqrt(L / abs(K)) if K < 0 else math.nan
        if K >= 0:
            diags.append(
                Diagnostic(
                    code="no_critical_speed",
                    severity=Severity.INFO,
                    message="K ≥ 0 (understeer/nötr): kritik hız tanımsız.",
                )
            )
        lt, Mt = i["targets.lltd_front"], i["roll_geometry.overturning_moment_gradient"]
        kz, phg = i["tire.vertical_stiffness"], i["targets.roll_gradient"]
        front = _Axle(
            tire,
            p,
            i["static_loads.corner_load_front"],
            mf,
            lt * Mt,
            i["vehicle.track_front"],
            i["suspension.static_camber_front"],
            i["suspension.camber_recovery_front"],
            phg,
            kz,
        )
        rear = _Axle(
            tire,
            p,
            i["static_loads.corner_load_rear"],
            mr,
            (1 - lt) * Mt,
            i["vehicle.track_rear"],
            i["suspension.static_camber_rear"],
            i["suspension.camber_recovery_rear"],
            phg,
            kz,
        )
        ayF, ayR = front.limit(), rear.limit()
        lim = min(ayF, ayR)
        for name, ax, ay in (("ön", front, ayF), ("arka", rear, ayR)):
            (fo, lo), (fi, li) = ax.wheels(ay)
            for issue in tire.validity(fo, -lo, p) + tire.validity(fi, li, p):
                diags.append(
                    Diagnostic(
                        code="tire_validity_at_limit",
                        severity=Severity.WARNING,
                        message=f"{name} aks limitinde: {issue.message()}",
                    )
                )

        def delta(ay: float) -> float:
            return float(L / R + front.slip(ay) - rear.slip(ay) + (cf - cr) * ay)

        a1, a2 = 0.75 * lim, 0.85 * lim
        k_loc = (delta(a2) - delta(a1)) / (a2 - a1)
        return ComputeResult(
            outputs={
                "steady_state_balance.understeer_gradient": K,
                "steady_state_balance.critical_speed": vcrit,
                "steady_state_balance.axle_limit_front": ayF,
                "steady_state_balance.axle_limit_rear": ayR,
                "steady_state_balance.lateral_limit": lim,
                "steady_state_balance.limit_balance": ayR - ayF,
                "steady_state_balance.local_understeer_gradient_near_limit": k_loc,
            },
            diagnostics=diags,
            solver={
                "axle_limit": "brentq, xtol 1e-9 m/s²",
                "axle_peak": "minimize_scalar bounded, xatol 1e-7 rad, α ∈ [0, 35°]",
                "slip": "brentq, xtol 1e-12 rad",
                "tire_force_evaluations": front.evals + rear.evals,
            },
        )
