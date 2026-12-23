"""Aero performans, frenleme, fren hidroliği ve frenle viraja giriş dengesi.

Gate VD 'lateral', 'aeroBalance', 'skidpad', 'brakes', 'brakeDetail' ve 'tireMF' modüllerinden taşındı.
Bilinçli farklar docs/KARARLAR.md K-008'de.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from typing import Any

from scipy.optimize import brentq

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
from ..tire import MF61Tire
from ..units import Dimension as D
from .tire_balance import REF_MILLIKEN, REF_PACEJKA, TIRE_INPUTS, _Axle, load_tire

__all__ = ["AeroPerformance", "BrakeHydraulics", "Braking", "CornerEntry"]

REF_GILLESPIE_BR = Reference(
    id="gillespie", citation="T. D. Gillespie, Fundamentals of Vehicle Dynamics, 1992", location="3. bölüm (frenleme)"
)
REF_LIMPERT = Reference(
    id="limpert",
    citation="R. Limpert, Brake Design and Safety, 3rd ed., SAE, 2011",
    location="7. bölüm (fren dağılımı)",
)


def _root(f: Callable[[float], float], lo: float, hi: float) -> float:
    """[lo, hi] içinde f'nin işaret değiştirdiği yer; işaret değişmiyorsa NaN."""
    a, b = f(lo), f(hi)
    if a == 0:
        return lo
    if a * b > 0:
        return math.nan
    return float(brentq(f, lo, hi, xtol=1e-10))


AXLE_INPUTS = (
    *TIRE_INPUTS,
    PortSpec(id="static_loads.axle_load_front", dimension=D.FORCE),
    PortSpec(id="static_loads.axle_load_rear", dimension=D.FORCE),
    PortSpec(id="static_loads.corner_load_front", dimension=D.FORCE),
    PortSpec(id="static_loads.corner_load_rear", dimension=D.FORCE),
    PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
    PortSpec(id="vehicle.track_front", dimension=D.LENGTH),
    PortSpec(id="vehicle.track_rear", dimension=D.LENGTH),
    PortSpec(id="suspension.static_camber_front", dimension=D.ANGLE),
    PortSpec(id="suspension.static_camber_rear", dimension=D.ANGLE),
    PortSpec(id="suspension.camber_recovery_front", dimension=D.DIMENSIONLESS),
    PortSpec(id="suspension.camber_recovery_rear", dimension=D.DIMENSIONLESS),
    PortSpec(id="targets.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION),
    PortSpec(id="tire.vertical_stiffness", dimension=D.LINEAR_STIFFNESS),
)


def _axles(
    i: Mapping[str, Any], tire: MF61Tire, lltd: float, Mt: float, aF: float = 0.0, aR: float = 0.0
) -> tuple[_Axle, _Axle]:
    g, p = i["environment.gravity"], i["tire.inflation_pressure"]
    mf, mr = i["static_loads.axle_load_front"] / g, i["static_loads.axle_load_rear"] / g
    kz, phg = i["tire.vertical_stiffness"], i["targets.roll_gradient"]
    f = _Axle(
        tire,
        p,
        i["static_loads.corner_load_front"],
        mf,
        lltd * Mt,
        i["vehicle.track_front"],
        i["suspension.static_camber_front"],
        i["suspension.camber_recovery_front"],
        phg,
        kz,
        aF,
    )
    r = _Axle(
        tire,
        p,
        i["static_loads.corner_load_rear"],
        mr,
        (1 - lltd) * Mt,
        i["vehicle.track_rear"],
        i["suspension.static_camber_rear"],
        i["suspension.camber_recovery_rear"],
        phg,
        kz,
        aR,
    )
    return f, r


class AeroPerformance(CalculationModule):
    spec = ModuleSpec(
        id="aero_performance",
        version="1.0.0",
        title="Aero: hıza bağlı yanal limit, yüksek hızda denge, skidpad, aero çöküşü",
        description=(
            "Downforce ve sürüklemenin aks yüklerine etkisi; kontrol hızında (hedef azami hız) aks limitleri, limit "
            "dengesi ve understeer gradyanı; aero dahil skidpad hızı, ivmesi ve tur süresi; sürüş katılığıyla çöküş."
        ),
        method="Aks limiti tire_balance ile aynı (max_α Σ F); skidpad V²/R = a_lim(V) kökü (Brent).",
        inputs=(
            *AXLE_INPUTS,
            PortSpec(id="environment.air_density", dimension=D.DENSITY),
            PortSpec(id="aero.lift_area", dimension=D.AREA),
            PortSpec(id="aero.drag_area", dimension=D.AREA),
            PortSpec(id="aero.balance_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="targets.top_speed", dimension=D.VELOCITY),
            PortSpec(id="tests.skidpad_radius", dimension=D.LENGTH),
            PortSpec(id="suspension.compliance_steer_front", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="suspension.compliance_steer_rear", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="roll_stiffness.lltd_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="roll_stiffness.overturning_moment_gradient", dimension=D.MASS_MOMENT),
            PortSpec(id="roll_stiffness.ride_rate_front", dimension=D.LINEAR_STIFFNESS),
            PortSpec(id="roll_stiffness.ride_rate_rear", dimension=D.LINEAR_STIFFNESS),
        ),
        outputs=(
            PortSpec(id="aero_performance.downforce_at_check_speed", dimension=D.FORCE),
            PortSpec(id="aero_performance.drag_at_check_speed", dimension=D.FORCE),
            PortSpec(id="aero_performance.understeer_gradient_at_check_speed", dimension=D.ANGLE_PER_ACCELERATION),
            PortSpec(id="aero_performance.axle_limit_front_at_check_speed", dimension=D.ACCELERATION),
            PortSpec(id="aero_performance.axle_limit_rear_at_check_speed", dimension=D.ACCELERATION),
            PortSpec(
                id="aero_performance.limit_balance_at_check_speed",
                dimension=D.ACCELERATION,
                description="arka − ön; negatif = arka önce doyar",
            ),
            PortSpec(id="aero_performance.skidpad_speed", dimension=D.VELOCITY),
            PortSpec(id="aero_performance.skidpad_lateral_acceleration", dimension=D.ACCELERATION),
            PortSpec(id="aero_performance.skidpad_lap_time", dimension=D.TIME),
            PortSpec(id="aero_performance.ride_height_drop_front", dimension=D.LENGTH),
            PortSpec(id="aero_performance.ride_height_drop_rear", dimension=D.LENGTH),
        ),
        equations=(
            Equation(
                id="aero_loads",
                latex="F_L = \\tfrac{1}{2}\\rho\\, C_L A\\, V^2,\\ F_{L,ön} = a_b F_L,\\ F_D = \\tfrac{1}{2}\\rho\\, C_D A\\, V^2",
                description="Downforce, aks payı ve sürükleme",
            ),
            Equation(
                id="axle_limit_aero",
                latex="\\max_\\alpha \\sum F_y(\\alpha, F_{z0} + F_{L,aks}/2 \\pm \\Delta F_z) = m_{aks} a_y",
                description="Aero yüklü aks limiti",
                references=("milliken_rcvd", "pacejka2012"),
            ),
            Equation(
                id="skidpad",
                latex="\\frac{V^2}{R} = a_{lim}(V),\\quad t = \\frac{2\\pi R}{V}",
                description="Aero dahil skidpad",
            ),
            Equation(
                id="drop", latex="\\Delta z = \\frac{F_{L,aks}/2}{K_R}", description="Aero çöküşü (sürüş katılığıyla)"
            ),
        ),
        assumptions=(
            Assumption(
                id="const_coeffs",
                text="CL·A, CD·A ve aero dengesi hızdan, yerden yükseklikten ve yunuslamadan bağımsız.",
            ),
            Assumption(
                id="check_speed", text="Kontrol hızı hedef azami hızdır (Gate VD: hedef ve azami hızın küçüğü)."
            ),
            Assumption(id="realized_roll", text="Yük transferi gerçekleşen LLTD ve gerçekleşen yalpa gradyanıyla."),
        ),
        references=(REF_MILLIKEN, REF_PACEJKA),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        rho, cla, cda, ab = (
            i["environment.air_density"],
            i["aero.lift_area"],
            i["aero.drag_area"],
            i["aero.balance_front"],
        )
        lt, Mt, g, p = (
            i["roll_stiffness.lltd_front"],
            i["roll_stiffness.overturning_moment_gradient"],
            i["environment.gravity"],
            i["tire.inflation_pressure"],
        )

        def loads(V: float) -> tuple[float, float]:
            F = 0.5 * rho * cla * V * V
            return F * ab, F * (1 - ab)

        def limits(V: float) -> tuple[float, float]:
            f, r = _axles(i, tire, lt, Mt, *loads(V))
            return f.limit(), r.limit()

        V = i["targets.top_speed"]
        aF, aR = loads(V)
        ayF, ayR = limits(V)
        mf, mr = i["static_loads.axle_load_front"] / g, i["static_loads.axle_load_rear"] / g
        Ff, Fr = i["static_loads.corner_load_front"] + aF / 2, i["static_loads.corner_load_rear"] + aR / 2
        Cf = 2 * tire.cornering_stiffness(Ff, i["suspension.static_camber_front"], p)
        Cr = 2 * tire.cornering_stiffness(Fr, i["suspension.static_camber_rear"], p)
        KV = mf / Cf - mr / Cr + i["suspension.compliance_steer_front"] - i["suspension.compliance_steer_rear"]
        R = i["tests.skidpad_radius"]
        Vsk = _root(lambda v: v * v / R - min(limits(v)), 1.0, 45.0)
        diags: list[Diagnostic] = []
        if math.isnan(Vsk):
            diags.append(
                Diagnostic(
                    code="skidpad_unsolved",
                    severity=Severity.WARNING,
                    message="Skidpad hızı 1–45 m/s aralığında bulunamadı.",
                )
            )
        return ComputeResult(
            outputs={
                "aero_performance.downforce_at_check_speed": aF + aR,
                "aero_performance.drag_at_check_speed": 0.5 * rho * cda * V * V,
                "aero_performance.understeer_gradient_at_check_speed": KV,
                "aero_performance.axle_limit_front_at_check_speed": ayF,
                "aero_performance.axle_limit_rear_at_check_speed": ayR,
                "aero_performance.limit_balance_at_check_speed": ayR - ayF,
                "aero_performance.skidpad_speed": Vsk,
                "aero_performance.skidpad_lateral_acceleration": Vsk * Vsk / R,
                "aero_performance.skidpad_lap_time": 2 * math.pi * R / Vsk,
                "aero_performance.ride_height_drop_front": aF / 2 / i["roll_stiffness.ride_rate_front"],
                "aero_performance.ride_height_drop_rear": aR / 2 / i["roll_stiffness.ride_rate_rear"],
            },
            diagnostics=diags,
            solver={"skidpad": "brentq xtol 1e-10 m/s, V ∈ [1, 45] m/s", "check_speed_m_s": V},
        )


BRAKE_PARAMS = (
    PortSpec(id="brakes.pedal_ratio", dimension=D.DIMENSIONLESS),
    PortSpec(id="brakes.balance_bar_front", dimension=D.DIMENSIONLESS),
    PortSpec(id="brakes.master_cylinder_bore_front", dimension=D.LENGTH),
    PortSpec(id="brakes.master_cylinder_bore_rear", dimension=D.LENGTH),
    PortSpec(id="brakes.caliper_piston_area_front", dimension=D.AREA),
    PortSpec(id="brakes.caliper_piston_area_rear", dimension=D.AREA),
    PortSpec(id="brakes.disc_effective_radius_front", dimension=D.LENGTH),
    PortSpec(id="brakes.disc_effective_radius_rear", dimension=D.LENGTH),
    PortSpec(id="brakes.pad_friction", dimension=D.DIMENSIONLESS),
)


def _brake_gains(i: Mapping[str, Any]) -> tuple[float, float, float, float]:
    """(k_f, k_r, A_mf, A_mr): pedal kuvveti başına aks fren kuvveti [N/N] ve ana merkez alanları."""
    ru = i["tire.loaded_radius"]
    Amf = math.pi / 4 * i["brakes.master_cylinder_bore_front"] ** 2
    Amr = math.pi / 4 * i["brakes.master_cylinder_bore_rear"] ** 2
    pr, bb, mup = i["brakes.pedal_ratio"], i["brakes.balance_bar_front"], i["brakes.pad_friction"]
    kf = (
        pr * bb * 4 * mup * i["brakes.caliper_piston_area_front"] * i["brakes.disc_effective_radius_front"] / (Amf * ru)
    )
    kr = (
        pr
        * (1 - bb)
        * 4
        * mup
        * i["brakes.caliper_piston_area_rear"]
        * i["brakes.disc_effective_radius_rear"]
        / (Amr * ru)
    )
    return kf, kr, Amf, Amr


class Braking(CalculationModule):
    spec = ModuleSpec(
        id="braking",
        version="1.0.0",
        title="Frenleme: ideal dağılım, sistem dağılımı, kilitlenme sırası, pedal kuvveti, hat basıncı",
        description=(
            "Dinamik yük transferi ve MF 6.1 frenleme tepe kuvvetiyle aks kilitlenme kapasiteleri; azami yavaşlama ve "
            "ideal ön fren payı; donanımdan sistemin ön fren payı, önce kilitlenen aks ve verim; tam kilit için pedal "
            "kuvveti ve hat basıncı; balans çubuğu ayar aralığının verdiği paylar; ıslak zemin."
        ),
        method="Kapasite eşitliklerinin kökleri (Brent); aerosuz, düşük hız.",
        inputs=(
            *TIRE_INPUTS,
            PortSpec(id="static_loads.weight", dimension=D.FORCE),
            PortSpec(id="static_loads.axle_load_front", dimension=D.FORCE),
            PortSpec(id="static_loads.axle_load_rear", dimension=D.FORCE),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="tire.loaded_radius", dimension=D.LENGTH),
            *BRAKE_PARAMS,
            PortSpec(id="brakes.balance_bar_min", dimension=D.DIMENSIONLESS),
            PortSpec(id="brakes.balance_bar_max", dimension=D.DIMENSIONLESS),
            PortSpec(id="brakes.max_pedal_force", dimension=D.FORCE),
            PortSpec(id="environment.wet_friction_ratio", dimension=D.DIMENSIONLESS),
        ),
        outputs=(
            PortSpec(id="braking.max_deceleration", dimension=D.ACCELERATION),
            PortSpec(id="braking.ideal_front_share", dimension=D.DIMENSIONLESS, description="azami yavaşlamada"),
            PortSpec(id="braking.system_front_share", dimension=D.DIMENSIONLESS),
            PortSpec(id="braking.deceleration_before_lock", dimension=D.ACCELERATION),
            PortSpec(id="braking.front_locks_first", dimension=D.DIMENSIONLESS, description="1 = ön, 0 = arka"),
            PortSpec(id="braking.efficiency", dimension=D.DIMENSIONLESS),
            PortSpec(
                id="braking.crossover_deceleration",
                dimension=D.ACCELERATION,
                description="sabit sistem payının ideal eğriyi kestiği yavaşlama; yoksa NaN",
            ),
            PortSpec(id="braking.pedal_force_front_lock", dimension=D.FORCE),
            PortSpec(id="braking.pedal_force_rear_lock", dimension=D.FORCE),
            PortSpec(id="braking.line_pressure_front", dimension=D.PRESSURE, description="dört tekerlek kilidinde"),
            PortSpec(id="braking.line_pressure_rear", dimension=D.PRESSURE, description="dört tekerlek kilidinde"),
            PortSpec(
                id="braking.pedal_force_for_1g", dimension=D.FORCE, description="kilitlenmeden, g = proje yerçekimi"
            ),
            PortSpec(id="braking.front_share_at_bar_min", dimension=D.DIMENSIONLESS),
            PortSpec(id="braking.front_share_at_bar_max", dimension=D.DIMENSIONLESS),
            PortSpec(id="braking.wet_max_deceleration", dimension=D.ACCELERATION),
            PortSpec(id="braking.wet_ideal_front_share", dimension=D.DIMENSIONLESS),
        ),
        equations=(
            Equation(
                id="capacity",
                latex="F^{max}_{x,ön}(D) = 2\\, F^{pk}_{x,fren}\\!\\left(\\frac{W_f + m D h / L}{2}\\right)",
                description="Aks kilitlenme kapasitesi; arka için −m D h / L",
                references=("gillespie", "pacejka2012"),
            ),
            Equation(id="dmax", latex="F^{max}_{x,ön}(D) + F^{max}_{x,arka}(D) = m D", description="Azami yavaşlama"),
            Equation(
                id="gain",
                latex="k_f = \\frac{i_p\\, b\\, 4 \\mu_p A_{c,f} r_{d,f}}{A_{mc,f} r_l}",
                description="Pedal kuvveti başına ön aks fren kuvveti",
                references=("limpert",),
            ),
            Equation(
                id="share",
                latex="s = \\frac{k_f}{k_f + k_r}",
                description="Sistemin ön fren payı",
                references=("limpert",),
            ),
            Equation(id="pressure", latex="p_f = \\frac{F_p i_p b}{A_{mc,f}}", description="Hat basıncı"),
        ),
        assumptions=(
            Assumption(id="no_aero", text="Aero yükü ve sürükleme yok (düşük hızda en kötü durum)."),
            Assumption(id="mu_x_zero_camber", text="Fren tepe kuvveti 0° kamberde (p_Dx3 γ² etkisi < 1e-5)."),
            Assumption(id="opposed", text="Karşılıklı pistonlu kaliper; 4 = 2 kaliper × 2 balata yüzeyi."),
            Assumption(id="rigid_bar", text="Balans çubuğu rijit; pedal ve hortum esnemesi kuvveti değiştirmez."),
            Assumption(id="wet_uniform", text="Islak zemin: lastik μ'sü her yükte aynı oranla ölçeklenir."),
        ),
        references=(REF_GILLESPIE_BR, REF_LIMPERT, REF_PACEJKA),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        p, g = i["tire.inflation_pressure"], i["environment.gravity"]
        W, Wf, Wr = i["static_loads.weight"], i["static_loads.axle_load_front"], i["static_loads.axle_load_rear"]
        m, h, L = W / g, i["vehicle.cg_height"], i["vehicle.wheelbase"]

        def cap(Wax: float, D: float, sgn: int, scale: float = 1.0) -> float:
            Fw = max(0.0, (Wax + sgn * m * D * h / L) / 2)
            return 2 * scale * tire.longitudinal_peak(Fw, True, 0.0, p)

        def capF(D: float, sc: float = 1.0) -> float:
            return cap(Wf, D, 1, sc)

        def capR(D: float, sc: float = 1.0) -> float:
            return cap(Wr, D, -1, sc)

        def ideal(D: float, sc: float = 1.0) -> float:
            return capF(D, sc) / (capF(D, sc) + capR(D, sc))

        Dmax = _root(lambda D: capF(D) + capR(D) - m * D, 0.5, 60.0)
        kf, kr, Amf, Amr = _brake_gains(i)
        share = kf / (kf + kr)
        DF = _root(lambda D: capF(D) - share * m * D, 0.05, 60.0)
        DR = _root(lambda D: capR(D) - (1 - share) * m * D, 0.05, 60.0)
        DF, DR = (60.0 if math.isnan(DF) else DF), (60.0 if math.isnan(DR) else DR)
        Dach = min(DF, DR)
        FpF, FpR = capF(Dmax) / kf, capR(Dmax) / kr
        Fp = max(FpF, FpR)
        pr, bb = i["brakes.pedal_ratio"], i["brakes.balance_bar_front"]
        a, c = kf / bb, kr / (1 - bb)

        def at_bar(b: float) -> float:
            return float(b * a / (b * a + (1 - b) * c))

        wet = i["environment.wet_friction_ratio"]
        Dwet = _root(lambda D: capF(D, wet) + capR(D, wet) - m * D, 0.1, 60.0)
        cross = _root(lambda D: ideal(D) - share, 0.1, 60.0)
        diags: list[Diagnostic] = []
        id_share = ideal(Dmax)
        if share < id_share:
            diags.append(
                Diagnostic(
                    code="rear_locks_first",
                    severity=Severity.WARNING,
                    message=f"Sistem ön payı %{share * 100:.1f} < ideal %{id_share * 100:.1f}: azami "
                    "frenlemede arka önce kilitlenir.",
                )
            )
        if Fp > i["brakes.max_pedal_force"]:
            diags.append(
                Diagnostic(
                    code="pedal_force",
                    severity=Severity.WARNING,
                    message=f"Dört teker kilidi {Fp:.0f} N pedal kuvveti istiyor; sınır "
                    f"{i['brakes.max_pedal_force']:.0f} N.",
                )
            )
        if math.isnan(cross):
            diags.append(
                Diagnostic(
                    code="no_crossover", severity=Severity.INFO, message="Sabit sistem payı ideal eğriyi kesmiyor."
                )
            )
        return ComputeResult(
            outputs={
                "braking.max_deceleration": Dmax,
                "braking.ideal_front_share": id_share,
                "braking.system_front_share": share,
                "braking.deceleration_before_lock": Dach,
                "braking.front_locks_first": 1.0 if DF <= DR else 0.0,
                "braking.efficiency": Dach / Dmax,
                "braking.crossover_deceleration": cross,
                "braking.pedal_force_front_lock": FpF,
                "braking.pedal_force_rear_lock": FpR,
                "braking.line_pressure_front": Fp * pr * bb / Amf,
                "braking.line_pressure_rear": Fp * pr * (1 - bb) / Amr,
                "braking.pedal_force_for_1g": W / (kf + kr),
                "braking.front_share_at_bar_min": at_bar(i["brakes.balance_bar_min"]),
                "braking.front_share_at_bar_max": at_bar(i["brakes.balance_bar_max"]),
                "braking.wet_max_deceleration": Dwet,
                "braking.wet_ideal_front_share": ideal(Dwet, wet),
            },
            diagnostics=diags,
            solver={"roots": "brentq xtol 1e-10 m/s², D ∈ [0,05, 60] m/s²"},
        )


class BrakeHydraulics(CalculationModule):
    spec = ModuleSpec(
        id="brake_hydraulics",
        version="1.0.0",
        title="Fren hidroliği ve ısıl yük",
        description="Tam kilitte devre hacmi, ana merkez stroku ve kullanım oranı, pedal yolu; tek duruşta disk sıcaklık artışı.",
        method="Kapalı form.",
        inputs=(
            PortSpec(id="braking.line_pressure_front", dimension=D.PRESSURE),
            PortSpec(id="braking.line_pressure_rear", dimension=D.PRESSURE),
            PortSpec(id="braking.system_front_share", dimension=D.DIMENSIONLESS),
            PortSpec(id="brakes.caliper_piston_area_front", dimension=D.AREA),
            PortSpec(id="brakes.caliper_piston_area_rear", dimension=D.AREA),
            PortSpec(id="brakes.master_cylinder_bore_front", dimension=D.LENGTH),
            PortSpec(id="brakes.master_cylinder_bore_rear", dimension=D.LENGTH),
            PortSpec(id="brakes.master_cylinder_stroke", dimension=D.LENGTH),
            PortSpec(id="brakes.pedal_ratio", dimension=D.DIMENSIONLESS),
            PortSpec(id="brakes.pad_clearance", dimension=D.LENGTH),
            PortSpec(id="brakes.hydraulic_compliance", dimension=D.VOLUME_COMPLIANCE),
            PortSpec(id="brakes.disc_mass_front", dimension=D.MASS),
            PortSpec(id="brakes.disc_mass_rear", dimension=D.MASS),
            PortSpec(id="brakes.disc_specific_heat", dimension=D.SPECIFIC_HEAT),
            PortSpec(id="vehicle.mass_total", dimension=D.MASS),
            PortSpec(id="targets.top_speed", dimension=D.VELOCITY),
        ),
        outputs=(
            PortSpec(id="brake_hydraulics.fluid_volume_front", dimension=D.VOLUME),
            PortSpec(id="brake_hydraulics.fluid_volume_rear", dimension=D.VOLUME),
            PortSpec(id="brake_hydraulics.master_stroke_front", dimension=D.LENGTH),
            PortSpec(id="brake_hydraulics.master_stroke_rear", dimension=D.LENGTH),
            PortSpec(id="brake_hydraulics.master_stroke_usage", dimension=D.DIMENSIONLESS),
            PortSpec(id="brake_hydraulics.pedal_travel", dimension=D.LENGTH),
            PortSpec(id="brake_hydraulics.stop_energy", dimension=D.ENERGY),
            PortSpec(id="brake_hydraulics.disc_temperature_rise_front", dimension=D.TEMPERATURE_DIFFERENCE),
            PortSpec(id="brake_hydraulics.disc_temperature_rise_rear", dimension=D.TEMPERATURE_DIFFERENCE),
        ),
        equations=(
            Equation(
                id="volume", latex="V = 4 A_c\\, s_{balata} + C_h\\, p", description="Devre hacmi (2 kaliper × 2 taraf)"
            ),
            Equation(
                id="stroke",
                latex="x_{mc} = V / A_{mc},\\quad x_{pedal} = i_p \\max(x_{mc,f}, x_{mc,r})",
                description="Strok ve pedal yolu",
            ),
            Equation(
                id="disc_temp",
                latex="\\Delta T = \\frac{\\tfrac{1}{2} m V^2\\, s}{2\\, m_{disk}\\, c}",
                description="Tek duruşta disk ısınması (ön için s, arka için 1 − s)",
            ),
        ),
        assumptions=(
            Assumption(
                id="all_heat_disc",
                text="Fren enerjisinin tamamı disklere gider; balata, kaliper ve havaya ısı geçişi yok.",
            ),
            Assumption(id="stop_speed", text="Duruş hedef azami hızdan başlar (Gate VD: hesaplanan azami hız)."),
            Assumption(id="rigid_pedal", text="Balans çubuğu ve pedal rijit."),
        ),
        references=(REF_LIMPERT,),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        Amf = math.pi / 4 * i["brakes.master_cylinder_bore_front"] ** 2
        Amr = math.pi / 4 * i["brakes.master_cylinder_bore_rear"] ** 2
        clr, ch = i["brakes.pad_clearance"], i["brakes.hydraulic_compliance"]
        vF = 4 * i["brakes.caliper_piston_area_front"] * clr + ch * i["braking.line_pressure_front"]
        vR = 4 * i["brakes.caliper_piston_area_rear"] * clr + ch * i["braking.line_pressure_rear"]
        xF, xR = vF / Amf, vR / Amr
        usage = max(xF, xR) / i["brakes.master_cylinder_stroke"]
        E = 0.5 * i["vehicle.mass_total"] * i["targets.top_speed"] ** 2
        s, c = i["braking.system_front_share"], i["brakes.disc_specific_heat"]
        diags = []
        if usage > 0.8:
            diags.append(
                Diagnostic(
                    code="stroke",
                    severity=Severity.WARNING,
                    message=f"Ana merkez strokunun %{usage * 100:.0f}'i kullanılıyor (sınır %80).",
                )
            )
        return ComputeResult(
            outputs={
                "brake_hydraulics.fluid_volume_front": vF,
                "brake_hydraulics.fluid_volume_rear": vR,
                "brake_hydraulics.master_stroke_front": xF,
                "brake_hydraulics.master_stroke_rear": xR,
                "brake_hydraulics.master_stroke_usage": usage,
                "brake_hydraulics.pedal_travel": i["brakes.pedal_ratio"] * max(xF, xR),
                "brake_hydraulics.stop_energy": E,
                "brake_hydraulics.disc_temperature_rise_front": E * s / 2 / (i["brakes.disc_mass_front"] * c),
                "brake_hydraulics.disc_temperature_rise_rear": E * (1 - s) / 2 / (i["brakes.disc_mass_rear"] * c),
            },
            diagnostics=diags,
        )


class CornerEntry(CalculationModule):
    spec = ModuleSpec(
        id="corner_entry",
        version="1.0.0",
        title="Frenle viraja giriş dengesi",
        description=(
            "Belirlenen yavaşlamada, sistemin ön fren payıyla frenlerken ön ve arka aksın yanal limitleri ve farkı. "
            "Negatif fark: girişte arka önden önce bırakır."
        ),
        method="Tekerlek başına sürtünme elipsi; aks limiti Σ F_y,max √(1 − (F_x/F_x,max)²) = m_aks a_y kökü (Brent).",
        inputs=(
            *AXLE_INPUTS,
            PortSpec(id="static_loads.weight", dimension=D.FORCE),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="targets.lltd_front", dimension=D.DIMENSIONLESS),
            PortSpec(id="roll_geometry.overturning_moment_gradient", dimension=D.MASS_MOMENT),
            PortSpec(id="braking.system_front_share", dimension=D.DIMENSIONLESS),
            PortSpec(id="tests.corner_entry_deceleration", dimension=D.ACCELERATION),
        ),
        outputs=(
            PortSpec(id="corner_entry.axle_limit_front", dimension=D.ACCELERATION),
            PortSpec(id="corner_entry.axle_limit_rear", dimension=D.ACCELERATION),
            PortSpec(id="corner_entry.limit_balance", dimension=D.ACCELERATION, description="arka − ön"),
        ),
        equations=(
            Equation(
                id="ellipse",
                latex="F_{y,mevcut} = F_{y,max}(F_z, \\gamma) \\sqrt{1 - (F_x / F_{x,max}(F_z))^2}",
                description="Tekerlek başına sürtünme elipsi",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="long_transfer",
                latex="\\Delta F_{z,x} = \\pm \\frac{m D h}{2 L}",
                description="Tekerlek başına boyuna yük transferi",
            ),
            Equation(
                id="brake_split",
                latex="F_{x,teker} = \\frac{m D\\, s}{2}\\ (\\text{ön}),\\ \\frac{m D (1-s)}{2}\\ (\\text{arka})",
                description="Fren kuvveti aks içinde eşit",
            ),
        ),
        assumptions=(
            Assumption(id="ellipse", text="MF 6.1 birleşik kayma denklemleri yerine sürtünme elipsi."),
            Assumption(id="peak_per_wheel", text="Her tekerin kendi tepe yanal kuvveti (aynı slip açısı şartı yok)."),
            Assumption(id="target_roll", text="Yanal yük transferi hedef LLTD ve hedef yalpa gradyanıyla."),
        ),
        references=(REF_MILLIKEN, REF_PACEJKA),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        p, g = i["tire.inflation_pressure"], i["environment.gravity"]
        m = i["static_loads.weight"] / g
        D, s = i["tests.corner_entry_deceleration"], i["braking.system_front_share"]
        dFx = m * D * i["vehicle.cg_height"] / i["vehicle.wheelbase"] / 2
        front, rear = _axles(i, tire, i["targets.lltd_front"], i["roll_geometry.overturning_moment_gradient"])
        diags: list[Diagnostic] = []

        def limit(ax: _Axle, Fxw: float, dz: float) -> float:
            def f(ay: float) -> float:
                capy = 0.0
                for Fz, lean in ax.wheels(ay):
                    Fz += dz
                    if Fz <= 1:
                        continue
                    xm = tire.longitudinal_peak(Fz, True, 0.0, p)
                    if Fxw >= xm:
                        return -ax.mass * ay - 1.0  # teker kilitli
                    capy += tire.lateral_peak_mirrored(Fz, lean, p) * math.sqrt(1 - (Fxw / xm) ** 2)
                return capy - ax.mass * ay

            if f(0.01) <= 0:
                return 0.0
            r = _root(f, 0.01, 40.0)
            return 40.0 if math.isnan(r) else r

        aF = limit(front, m * D * s / 2, dFx)
        aR = limit(rear, m * D * (1 - s) / 2, -dFx)
        if aR < aF:
            diags.append(
                Diagnostic(
                    code="rear_first_on_entry",
                    severity=Severity.WARNING,
                    message="Frenle girişte arka önden önce bırakıyor (spin riski).",
                )
            )
        return ComputeResult(
            outputs={
                "corner_entry.axle_limit_front": aF,
                "corner_entry.axle_limit_rear": aR,
                "corner_entry.limit_balance": aR - aF,
            },
            diagnostics=diags,
            solver={"root": "brentq xtol 1e-10 m/s²", "deceleration_m_s2": D},
        )
