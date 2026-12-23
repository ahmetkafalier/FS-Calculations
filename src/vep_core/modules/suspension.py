"""Süspansiyon katılıkları ve yalpa dağılımı (Gate VD 'roll' ve 'torsion' modüllerinden taşındı).

Hesap Gate VD'deki gibi "1 g başına" büyüklüklerle yapılır (moment = ağırlık × kol), çıktılar SI'a çevrilir.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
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

__all__ = ["ChassisTorsion", "RollStiffness"]

REF_MILLIKEN = Reference(
    id="milliken_rcvd",
    citation="W. F. Milliken, D. L. Milliken, Race Car Vehicle Dynamics, 1995",
    location="16.2, 18.2–18.4",
)


def _series(a: float, b: float) -> float:
    if not math.isfinite(a):
        return b
    if not math.isfinite(b):
        return a
    return a * b / (a + b)


def _unseries(total: float, other: float) -> float:
    """Seri bağlı iki yaydan toplam ve biri biliniyorsa diğeri; mümkün değilse sonsuz."""
    return 1 / (1 / total - 1 / other) if total < other else math.inf


class RollStiffness(CalculationModule):
    spec = ModuleSpec(
        id="roll_stiffness",
        version="1.0.0",
        title="Yay, ARB ve sönüm; gerçekleşen yalpa gradyanı ve LLTD",
        description=(
            "Sürüş frekansından yay ve tekerlek katılıkları, hedef yalpa gradyanı ve hedef LLTD'den gerekli aks yalpa "
            "katılıkları ve ARB ihtiyacı, kritik sönümün ζ katı sönüm; uygulanabilir katılıklarla gerçekleşen yalpa "
            "gradyanı, LLTD ve hedef yanal ivmede dış teker kamberi."
        ),
        method="Kapalı form; seri yay (süspansiyon + lastik).",
        inputs=(
            PortSpec(id="static_loads.weight", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_front", dimension=D.FORCE),
            PortSpec(id="static_loads.corner_load_rear", dimension=D.FORCE),
            PortSpec(id="roll_geometry.sprung_weight", dimension=D.FORCE),
            PortSpec(id="roll_geometry.sprung_cg_to_rear_axle", dimension=D.LENGTH),
            PortSpec(id="roll_geometry.roll_moment_arm", dimension=D.LENGTH),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="vehicle.track_front", dimension=D.LENGTH),
            PortSpec(id="vehicle.track_rear", dimension=D.LENGTH),
            PortSpec(id="suspension.unsprung_mass_front_corner", dimension=D.MASS),
            PortSpec(id="suspension.unsprung_mass_rear_corner", dimension=D.MASS),
            PortSpec(id="suspension.roll_center_height_front", dimension=D.LENGTH),
            PortSpec(id="suspension.ride_frequency_front", dimension=D.FREQUENCY),
            PortSpec(id="suspension.ride_frequency_rear", dimension=D.FREQUENCY),
            PortSpec(id="suspension.motion_ratio_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="suspension.motion_ratio_rear", dimension=D.DIMENSIONLESS),
            PortSpec(id="suspension.damping_ratio", dimension=D.DIMENSIONLESS),
            PortSpec(id="suspension.static_camber_front", dimension=D.ANGLE),
            PortSpec(id="suspension.static_camber_rear", dimension=D.ANGLE),
            PortSpec(id="suspension.camber_recovery_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="suspension.camber_recovery_rear", dimension=D.DIMENSIONLESS),
            PortSpec(id="tire.vertical_stiffness", dimension=D.LINEAR_STIFFNESS),
            PortSpec(id="tire.loaded_radius", dimension=D.LENGTH),
            PortSpec(id="targets.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="targets.lltd_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="targets.lateral_acceleration", dimension=D.ACCELERATION),
        ),
        outputs=(
            PortSpec(
                id="roll_stiffness.ride_rate_front", dimension=D.LINEAR_STIFFNESS, description="K_R, lastik dahil"
            ),
            PortSpec(id="roll_stiffness.ride_rate_rear", dimension=D.LINEAR_STIFFNESS, description="K_R, lastik dahil"),
            PortSpec(id="roll_stiffness.wheel_rate_front", dimension=D.LINEAR_STIFFNESS, description="K_W"),
            PortSpec(id="roll_stiffness.wheel_rate_rear", dimension=D.LINEAR_STIFFNESS, description="K_W"),
            PortSpec(id="roll_stiffness.spring_rate_front", dimension=D.LINEAR_STIFFNESS, description="yayda"),
            PortSpec(id="roll_stiffness.spring_rate_rear", dimension=D.LINEAR_STIFFNESS, description="yayda"),
            PortSpec(id="roll_stiffness.damping_front", dimension=D.LINEAR_DAMPING, description="yayda, ζ·c_kr"),
            PortSpec(id="roll_stiffness.damping_rear", dimension=D.LINEAR_DAMPING, description="yayda, ζ·c_kr"),
            PortSpec(id="roll_stiffness.spring_roll_stiffness_front", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(id="roll_stiffness.spring_roll_stiffness_rear", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(id="roll_stiffness.tire_roll_stiffness_front", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(id="roll_stiffness.tire_roll_stiffness_rear", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(
                id="roll_stiffness.arb_required_front",
                dimension=D.ROTATIONAL_STIFFNESS,
                description="negatif: yaylar tek başına gerekenden katı",
            ),
            PortSpec(
                id="roll_stiffness.arb_required_rear",
                dimension=D.ROTATIONAL_STIFFNESS,
                description="negatif: yaylar tek başına gerekenden katı",
            ),
            PortSpec(
                id="roll_stiffness.axle_roll_stiffness_front",
                dimension=D.ROTATIONAL_STIFFNESS,
                description="gerçekleşen, lastik dahil",
            ),
            PortSpec(
                id="roll_stiffness.axle_roll_stiffness_rear",
                dimension=D.ROTATIONAL_STIFFNESS,
                description="gerçekleşen, lastik dahil",
            ),
            PortSpec(
                id="roll_stiffness.elastic_front_share",
                dimension=D.DIMENSIONLESS,
                description="χ: elastik transferin ön payı (hedef)",
            ),
            PortSpec(id="roll_stiffness.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION, description="gerçekleşen"),
            PortSpec(id="roll_stiffness.lltd_front", dimension=D.DIMENSIONLESS, description="gerçekleşen"),
            PortSpec(
                id="roll_stiffness.overturning_moment_gradient",
                dimension=D.MASS_MOMENT,
                description="gerçekleşen yalpa gradyanıyla",
            ),
            PortSpec(
                id="roll_stiffness.fixed_transfer_front",
                dimension=D.MASS_MOMENT,
                description="askısız + geometrik transfer momenti, ön",
            ),
            PortSpec(id="roll_stiffness.body_roll_at_target", dimension=D.ANGLE),
            PortSpec(id="roll_stiffness.outer_camber_front_at_target", dimension=D.ANGLE),
            PortSpec(id="roll_stiffness.outer_camber_rear_at_target", dimension=D.ANGLE),
        ),
        equations=(
            Equation(
                id="ride_rate",
                latex="K_R = m_s (2\\pi f)^2,\\quad K_W = \\frac{K_R K_T}{K_T - K_R},\\quad K_{yay} = \\frac{K_W}{MR^2}",
                description="Köşe sürüş, tekerlek ve yay katılığı",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="damping", latex="c = \\zeta \\frac{2\\sqrt{K_R m_s}}{MR^2}", description="Yayda sönüm katsayısı"
            ),
            Equation(
                id="roll_rates",
                latex="K_{\\varphi,yay} = \\frac{K_W t^2}{2},\\quad K_{\\varphi,lastik} = \\frac{K_T t^2}{2}",
                description="Yay ve lastik yalpa katılığı",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="required_total",
                latex="K_{\\varphi,top} = W_s H \\left(\\frac{1}{\\varphi_g} + 1\\right)",
                description="Hedef yalpa gradyanı için toplam (lastik dahil)",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="chi",
                latex="\\chi = \\frac{\\lambda M_t - m_{Uf} - m_{Gf}}{W_s H (1 + \\varphi_g)}",
                description="Hedef LLTD için elastik transferin ön payı",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="realized",
                latex="\\varphi_g = \\frac{W_s H}{K_f + K_r - W_s H},\\ \\ \\mathrm{LLTD} = \\frac{m_{Uf} + m_{Gf} + \\chi_A W_s H (1+\\varphi_g)}{W h + W_s H \\varphi_g}",
                description="Gerçekleşen yalpa gradyanı ve LLTD",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(
            Assumption(id="linear", text="Doğrusal yay ve ARB; tampon (bump stop) yok."),
            Assumption(id="rc_static", text="Roll center yükseklikleri sabit."),
            Assumption(
                id="arb_clip", text="ARB ihtiyacı negatifse ARB yok sayılır; gerçekleşen katılık yaylardan gelir."
            ),
            Assumption(id="rigid_chassis", text="Rijit şasi (esneme etkisi chassis_torsion modülünde)."),
        ),
        references=(REF_MILLIKEN,),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        g, L, h = i["environment.gravity"], i["vehicle.wheelbase"], i["vehicle.cg_height"]
        tf, tr, ru = i["vehicle.track_front"], i["vehicle.track_rear"], i["tire.loaded_radius"]
        W, Ws, H, bs = (
            i["static_loads.weight"],
            i["roll_geometry.sprung_weight"],
            i["roll_geometry.roll_moment_arm"],
            i["roll_geometry.sprung_cg_to_rear_axle"],
        )
        Wuf = 2 * i["suspension.unsprung_mass_front_corner"] * g
        hf = i["suspension.roll_center_height_front"]
        Kt = i["tire.vertical_stiffness"]
        # 1 g başına momentler (N·m)
        M = W * h
        mUf, mGf = Wuf * ru, Ws * (bs / L) * hf
        mE = Ws * H
        diags: list[Diagnostic] = []

        def corner(F: float, mu: float, f: float, mr: float, t: float, name: str) -> dict[str, float]:
            ms = (F - mu * g) / g
            Kr = ms * (2 * math.pi * f) ** 2
            if Kr >= Kt:
                raise ValueError(
                    f"{name}: sürüş katılığı {Kr / 1e3:.1f} N/mm lastik katılığına ({Kt / 1e3:.1f} N/mm) "
                    "eşit ya da büyük; bu frekans bu lastikle elde edilemez"
                )
            Kw = Kr * Kt / (Kt - Kr)
            return {
                "Kr": Kr,
                "Kw": Kw,
                "Ks": Kw / mr**2,
                "Kp": Kw * t * t / 2,
                "c": i["suspension.damping_ratio"] * 2 * math.sqrt(Kr * ms) / mr**2,
            }

        cF = corner(
            i["static_loads.corner_load_front"],
            i["suspension.unsprung_mass_front_corner"],
            i["suspension.ride_frequency_front"],
            i["suspension.motion_ratio_front"],
            tf,
            "ön",
        )
        cR = corner(
            i["static_loads.corner_load_rear"],
            i["suspension.unsprung_mass_rear_corner"],
            i["suspension.ride_frequency_rear"],
            i["suspension.motion_ratio_rear"],
            tr,
            "arka",
        )
        KtF, KtR = Kt * tf * tf / 2, Kt * tr * tr / 2
        phg = i["targets.roll_gradient"] * g  # rad / g
        ll = i["targets.lltd_front"]
        Ktot = mE * (1 / phg + 1)
        Mt = M + mE * phg
        chi = (ll * Mt - mUf - mGf) / (mE * (1 + phg))
        if not 0 <= chi <= 1:
            diags.append(
                Diagnostic(
                    code="lltd_unreachable",
                    severity=Severity.WARNING,
                    port="targets.lltd_front",
                    message=f"Hedef LLTD için elastik ön pay χ = {chi:.3f}; 0–1 dışında, hedefe "
                    "yalpa katılığıyla ulaşılamaz (roll center'lar değişmeli).",
                )
            )
        chiC = min(1.0, max(0.0, chi))
        Kqf, Kqr = chiC * Ktot, (1 - chiC) * Ktot
        Ksf, Ksr = _unseries(Kqf, KtF), _unseries(Kqr, KtR)
        arbf, arbr = Ksf - cF["Kp"], Ksr - cR["Kp"]
        for name, arb in (("Ön", arbf), ("Arka", arbr)):
            if not math.isfinite(arb):
                diags.append(
                    Diagnostic(
                        code="roll_stiffness_unreachable",
                        severity=Severity.WARNING,
                        message=f"{name} aks: gerekli yalpa katılığı lastiğinkinden büyük; ulaşılamaz.",
                    )
                )
            elif arb < 0:
                diags.append(
                    Diagnostic(
                        code="arb_negative",
                        severity=Severity.WARNING,
                        message=f"{name} ARB ihtiyacı negatif ({arb * math.pi / 180:.0f} N·m/°): yaylar "
                        "tek başına gerekenden katı. ARB yok sayıldı.",
                    )
                )
        Kaf = _series(max(cF["Kp"], Ksf), KtF)
        Kar = _series(max(cR["Kp"], Ksr), KtR)
        if Kaf + Kar <= mE:
            raise ValueError("Toplam yalpa katılığı devrilme momentini taşımıyor (Kf + Kr ≤ W_s H)")
        chiA = Kaf / (Kaf + Kar)
        phA = mE / (Kaf + Kar - mE)  # rad / g
        MtA = M + mE * phA
        lltdA = (mUf + mGf + chiA * mE * (1 + phA)) / MtA
        ay_g = i["targets.lateral_acceleration"] / g
        phi = phA * ay_g
        phtF, phtR = lltdA * MtA * ay_g / KtF, (1 - lltdA) * MtA * ay_g / KtR
        camF = i["suspension.static_camber_front"] + (phi - phtF) * (1 - i["suspension.camber_recovery_front"]) + phtF
        camR = i["suspension.static_camber_rear"] + (phi - phtR) * (1 - i["suspension.camber_recovery_rear"]) + phtR
        if camF > 0 or camR > 0:
            diags.append(
                Diagnostic(
                    code="positive_outer_camber",
                    severity=Severity.WARNING,
                    message="Hedef yanal ivmede dış teker pozitif kambere geçiyor.",
                )
            )
        return ComputeResult(
            outputs={
                "roll_stiffness.ride_rate_front": cF["Kr"],
                "roll_stiffness.ride_rate_rear": cR["Kr"],
                "roll_stiffness.wheel_rate_front": cF["Kw"],
                "roll_stiffness.wheel_rate_rear": cR["Kw"],
                "roll_stiffness.spring_rate_front": cF["Ks"],
                "roll_stiffness.spring_rate_rear": cR["Ks"],
                "roll_stiffness.damping_front": cF["c"],
                "roll_stiffness.damping_rear": cR["c"],
                "roll_stiffness.spring_roll_stiffness_front": cF["Kp"],
                "roll_stiffness.spring_roll_stiffness_rear": cR["Kp"],
                "roll_stiffness.tire_roll_stiffness_front": KtF,
                "roll_stiffness.tire_roll_stiffness_rear": KtR,
                "roll_stiffness.arb_required_front": arbf if math.isfinite(arbf) else math.nan,
                "roll_stiffness.arb_required_rear": arbr if math.isfinite(arbr) else math.nan,
                "roll_stiffness.axle_roll_stiffness_front": Kaf,
                "roll_stiffness.axle_roll_stiffness_rear": Kar,
                "roll_stiffness.elastic_front_share": chi,
                "roll_stiffness.roll_gradient": phA / g,
                "roll_stiffness.lltd_front": lltdA,
                "roll_stiffness.overturning_moment_gradient": MtA / g,
                "roll_stiffness.fixed_transfer_front": (mUf + mGf) / g,
                "roll_stiffness.body_roll_at_target": phi,
                "roll_stiffness.outer_camber_front_at_target": camF,
                "roll_stiffness.outer_camber_rear_at_target": camR,
            },
            diagnostics=diags,
        )


class ChassisTorsion(CalculationModule):
    spec = ModuleSpec(
        id="chassis_torsion",
        version="1.0.0",
        title="Esnek şasiyle etkin LLTD",
        description="Şasi, ön ve arka aks yalpa katılıkları arasında seri bir burulma yayı; etkin LLTD ve katılık oranı.",
        method="İki serbestlik dereceli yalpa modeli (ön ve arka gövde yalpası), kapalı form.",
        inputs=(
            PortSpec(id="chassis.torsional_stiffness", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(id="roll_stiffness.axle_roll_stiffness_front", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(id="roll_stiffness.axle_roll_stiffness_rear", dimension=D.ROTATIONAL_STIFFNESS),
            PortSpec(id="roll_stiffness.overturning_moment_gradient", dimension=D.MASS_MOMENT),
            PortSpec(id="roll_stiffness.fixed_transfer_front", dimension=D.MASS_MOMENT),
            PortSpec(id="roll_stiffness.lltd_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="roll_geometry.sprung_weight", dimension=D.FORCE),
            PortSpec(id="roll_geometry.roll_moment_arm", dimension=D.LENGTH),
            PortSpec(id="roll_geometry.sprung_cg_to_rear_axle", dimension=D.LENGTH),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
        ),
        outputs=(
            PortSpec(id="chassis_torsion.effective_lltd_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="chassis_torsion.lltd_shift", dimension=D.DIMENSIONLESS, description="etkin − rijit"),
            PortSpec(
                id="chassis_torsion.stiffness_ratio",
                dimension=D.DIMENSIONLESS,
                description="şasi / toplam aks yalpa katılığı",
            ),
        ),
        equations=(
            Equation(
                id="torsion",
                latex="\\begin{bmatrix}K_f + K_c & -K_c\\\\ -K_c & K_r + K_c\\end{bmatrix}\\begin{bmatrix}\\varphi_f\\\\ \\varphi_r\\end{bmatrix} = \\begin{bmatrix}M_f\\\\ M_r\\end{bmatrix}",
                description="Ön ve arka gövde yalpası; M_f = W_s H b_s / L",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(Assumption(id="lumped", text="Askılı kütle ön/arka iki noktaya bölünür; şasi tek burulma yayı."),),
        references=(REF_MILLIKEN,),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        g, L = i["environment.gravity"], i["vehicle.wheelbase"]
        Kaf, Kar, Kc = (
            i["roll_stiffness.axle_roll_stiffness_front"],
            i["roll_stiffness.axle_roll_stiffness_rear"],
            i["chassis.torsional_stiffness"],
        )
        mE = i["roll_geometry.sprung_weight"] * i["roll_geometry.roll_moment_arm"]
        bs = i["roll_geometry.sprung_cg_to_rear_axle"]
        phA = mE / (Kaf + Kar - mE)
        Mf, Mr = mE * bs / L, mE * (L - bs) / L
        det = (Kaf + Kc) * (Kar + Kc) - Kc * Kc
        phf = (Mf * (Kar + Kc) + Kc * Mr) / det
        chiE = Kaf * phf / mE
        MtA = i["roll_stiffness.overturning_moment_gradient"] * g
        lltdE = (i["roll_stiffness.fixed_transfer_front"] * g + chiE * mE * (1 + phA)) / MtA
        return ComputeResult(
            outputs={
                "chassis_torsion.effective_lltd_front": lltdE,
                "chassis_torsion.lltd_shift": lltdE - i["roll_stiffness.lltd_front"],
                "chassis_torsion.stiffness_ratio": Kc / (Kaf + Kar),
            }
        )
