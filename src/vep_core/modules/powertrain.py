"""Kütle bütçesi, güç aktarma, restriktör, hızlanma ve dayanıklılık enerjisi.

Gate VD 'massIntegration' (S1), 'powertrain' (P1), 'acceleration' (P2) ve 'endurance' (P3) modüllerinden taşındı.
Gate VD'de koda gömülü sabitler (tork eğrisi biçimi, restriktör ve yakıt değerleri, test mesafeleri) burada
parametredir; içe aktarıcı onları Gate VD değerleriyle yazar. Bilinçli farklar docs/KARARLAR.md K-009'da.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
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
from ..units import Dimension as D
from .tire_balance import TIRE_INPUTS, load_tire

__all__ = ["Acceleration", "Endurance", "MassBudget", "Powertrain", "Restrictor"]

REF_GILLESPIE_PT = Reference(
    id="gillespie", citation="T. D. Gillespie, Fundamentals of Vehicle Dynamics, 1992", location="2. bölüm (hızlanma)"
)
REF_HEYWOOD = Reference(
    id="heywood",
    citation="J. B. Heywood, Internal Combustion Engine Fundamentals, 1988",
    location="Ek C (sıkıştırılabilir akış, boğulmuş akış)",
)
REF_FS_RULES = Reference(id="fs_rules", citation="Formula Student Rules", location="D5 (hızlanma), D7 (dayanıklılık)")
REF_STATICS = Reference(id="statics", citation="Kütle merkezi tanımı (ağırlıklı ortalama)")


def _p(pid: str, dim: D, desc: str = "") -> PortSpec:
    return PortSpec(id=pid, dimension=dim, description=desc)


# ---------------------------------------------------------------------------------------------------------- S1
_COMPONENTS = ("frame", "driver", "other_systems", "aero_package", "powertrain")


class MassBudget(CalculationModule):
    spec = ModuleSpec(
        id="mass_budget",
        version="1.0.0",
        title="Kütle bütçesi: bileşenlerden toplam kütle, ağırlık dağılımı ve CG yüksekliği",
        description=(
            "Askısız kütleler ve beş bileşen grubundan aracın gerçekleşen kütlesi, ön aks payı ve ağırlık merkezi "
            "yüksekliği; araç tasarım değerleriyle farkları."
        ),
        method="Kütle ağırlıklı ortalama; x ön akstan geriye, z zeminden.",
        inputs=(
            _p("suspension.unsprung_mass_front_corner", D.MASS),
            _p("suspension.unsprung_mass_rear_corner", D.MASS),
            _p("tire.loaded_radius", D.LENGTH),
            _p("vehicle.wheelbase", D.LENGTH),
            _p("vehicle.mass_total", D.MASS),
            _p("vehicle.front_mass_fraction", D.DIMENSIONLESS),
            _p("vehicle.cg_height", D.LENGTH),
            *(
                _p(f"mass.{c}{suf}", dim)
                for c in _COMPONENTS
                for suf, dim in (("", D.MASS), ("_x", D.LENGTH), ("_z", D.LENGTH))
            ),
        ),
        outputs=(
            _p("mass_budget.mass_total", D.MASS),
            _p("mass_budget.front_mass_fraction", D.DIMENSIONLESS),
            _p("mass_budget.cg_height", D.LENGTH),
            _p("mass_budget.mass_difference", D.MASS, "bütçe − tasarım değeri"),
            _p("mass_budget.front_mass_fraction_difference", D.DIMENSIONLESS, "bütçe − tasarım değeri"),
            _p("mass_budget.cg_height_difference", D.LENGTH, "bütçe − tasarım değeri"),
        ),
        equations=(
            Equation(
                id="cg",
                latex="m = \\sum m_k,\\ x_G = \\frac{\\sum m_k x_k}{m},\\ z_G = \\frac{\\sum m_k z_k}{m},\\ \\chi_f = 1 - x_G / L",
                description="Kütle merkezi ve ön aks payı",
                references=("statics",),
            ),
        ),
        assumptions=(
            Assumption(id="unsprung_at_axle", text="Askısız kütleler aks hattında, yüklü yarıçap yüksekliğinde."),
            Assumption(id="lumped", text="Her bileşen grubu tek nokta kütle."),
        ),
        references=(REF_STATICS,),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=("Analitik el hesabı: tests/unit/test_modules_phase1c.py",),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        L, rl = i["vehicle.wheelbase"], i["tire.loaded_radius"]
        comps = [
            (2 * i["suspension.unsprung_mass_front_corner"], 0.0, rl),
            (2 * i["suspension.unsprung_mass_rear_corner"], L, rl),
            *((i[f"mass.{c}"], i[f"mass.{c}_x"], i[f"mass.{c}_z"]) for c in _COMPONENTS),
        ]
        m = sum(c[0] for c in comps)
        if m <= 0:
            raise ValueError("Kütle bütçesi sıfır.")
        xg, zg = sum(c[0] * c[1] for c in comps) / m, sum(c[0] * c[2] for c in comps) / m
        wf = 1 - xg / L
        return ComputeResult(
            outputs={
                "mass_budget.mass_total": m,
                "mass_budget.front_mass_fraction": wf,
                "mass_budget.cg_height": zg,
                "mass_budget.mass_difference": m - i["vehicle.mass_total"],
                "mass_budget.front_mass_fraction_difference": wf - i["vehicle.front_mass_fraction"],
                "mass_budget.cg_height_difference": zg - i["vehicle.cg_height"],
            }
        )


# ---------------------------------------------------------------------------------------------------------- P1
DRIVE_INPUTS = (
    _p("powertrain.peak_power", D.POWER),
    _p("powertrain.peak_power_speed", D.ANGULAR_VELOCITY),
    _p("powertrain.peak_torque", D.TORQUE),
    _p("powertrain.peak_torque_speed", D.ANGULAR_VELOCITY),
    _p("powertrain.max_engine_speed", D.ANGULAR_VELOCITY),
    _p("powertrain.launch_engine_speed", D.ANGULAR_VELOCITY),
    _p("powertrain.torque_curve_low_speed", D.ANGULAR_VELOCITY),
    _p("powertrain.torque_curve_low_fraction", D.DIMENSIONLESS),
    _p("powertrain.torque_curve_overrev_fraction", D.DIMENSIONLESS),
    _p("powertrain.engine_inertia", D.MOMENT_OF_INERTIA),
    _p("powertrain.wheel_driveline_inertia", D.MOMENT_OF_INERTIA),
    _p("powertrain.primary_ratio", D.DIMENSIONLESS),
    *(_p(f"powertrain.gear_ratio_{n}", D.DIMENSIONLESS) for n in range(1, 7)),
    _p("powertrain.final_drive_ratio", D.DIMENSIONLESS),
    _p("powertrain.drivetrain_efficiency", D.DIMENSIONLESS),
    _p("vehicle.mass_total", D.MASS),
    _p("tire.loaded_radius", D.LENGTH),
    _p("static_loads.weight", D.FORCE),
    _p("aero.drag_area", D.AREA),
    _p("aero.lift_area", D.AREA),
    _p("environment.air_density", D.DENSITY),
    _p("tire.rolling_resistance_coefficient", D.DIMENSIONLESS),
)


class _Drive:
    """Gate VD 'powertrain' ile aynı tork eğrisi, vites ve kütle faktörü modeli (SI)."""

    ru: float
    m: float
    eta: float
    nmax: float
    nl: float
    nlow: float
    TP: float
    curve: list[tuple[float, float]]
    NN: list[float]
    km: list[float]

    def __init__(self, i: Mapping[str, Any]) -> None:
        self.ru, self.m, self.eta = (
            i["tire.loaded_radius"],
            i["vehicle.mass_total"],
            i["powertrain.drivetrain_efficiency"],
        )
        self.nmax, self.nl = i["powertrain.max_engine_speed"], i["powertrain.launch_engine_speed"]
        self.nlow = i["powertrain.torque_curve_low_speed"]
        Tpk, nP = i["powertrain.peak_torque"], i["powertrain.peak_power_speed"]
        self.TP = i["powertrain.peak_power"] / nP
        self.curve = sorted(
            [
                (self.nlow, i["powertrain.torque_curve_low_fraction"] * Tpk),
                (i["powertrain.peak_torque_speed"], Tpk),
                (nP, self.TP),
                (self.nmax, i["powertrain.torque_curve_overrev_fraction"] * self.TP),
            ]
        )
        gears = [i[f"powertrain.gear_ratio_{n}"] for n in range(1, 7)]
        gears = [g for g in gears if g > 0]
        k = i["powertrain.primary_ratio"] * i["powertrain.final_drive_ratio"]
        self.NN = [k * g for g in gears]
        Ie, Iw = i["powertrain.engine_inertia"], i["powertrain.wheel_driveline_inertia"]
        self.km = [1 + (Ie * N * N + Iw) / (self.m * self.ru**2) for N in self.NN]
        self.rho, self.cda, self.cla = i["environment.air_density"], i["aero.drag_area"], i["aero.lift_area"]
        self.crr, self.W = i["tire.rolling_resistance_coefficient"], i["static_loads.weight"]

    def res(self, V: float) -> float:
        """Yol yükü [N]."""
        q = 0.5 * self.rho * V * V
        return float(q * self.cda + self.crr * (self.W + q * self.cla))

    def torque(self, n: float) -> float:
        tc = self.curve
        if n <= tc[0][0]:
            return tc[0][1]
        for j in range(1, len(tc)):
            if n <= tc[j][0]:
                (a0, b0), (a1, b1) = tc[j - 1], tc[j]
                return b0 + (b1 - b0) * (n - a0) / max(a1 - a0, 1e-9)
        return tc[-1][1]

    def force(self, g: int, V: float) -> float:
        """g. vitesteki tekerlek itme kuvveti [N]; devir sınırının üstünde 0."""
        N = self.NN[g]
        n = V / self.ru * N
        if n > self.nmax:
            return 0.0
        n = max(n, self.nl) if g == 0 else max(n, self.nlow)
        return self.torque(n) * N * self.eta / self.ru

    def fmax(self, V: float) -> float:
        return max((self.force(g, V) for g in range(len(self.NN))), default=0.0)


class Powertrain(CalculationModule):
    spec = ModuleSpec(
        id="powertrain",
        version="1.0.0",
        title="Güç aktarma: tork eğrisi, vites oranları, kütle faktörü, azami hız",
        description=(
            "Dört noktalı yaklaşık tork eğrisi, toplam aktarma oranları ve kütle faktörü; tekerlek itme kuvvetinin "
            "yol yüküne eşit olduğu azami hız ve son viteste devir sınırı hızı."
        ),
        method=(
            "Tork eğrisi parçalı doğrusal; azami hız 0,05 m/s adımlı taramada son pozitif artık kuvvetten sonra Brent "
            "kök bulma ile."
        ),
        inputs=(*DRIVE_INPUTS, _p("targets.top_speed", D.VELOCITY)),
        outputs=(
            _p("powertrain.torque_at_peak_power", D.TORQUE),
            _p("powertrain.gear_count", D.DIMENSIONLESS),
            _p("powertrain.overall_ratio_first", D.DIMENSIONLESS),
            _p("powertrain.overall_ratio_top", D.DIMENSIONLESS),
            _p("powertrain.mass_factor_first", D.DIMENSIONLESS),
            _p("powertrain.mass_factor_top", D.DIMENSIONLESS),
            _p("powertrain.top_speed", D.VELOCITY, "İtme = yol yükü ya da devir sınırı"),
            _p("powertrain.rev_limited_speed_top_gear", D.VELOCITY),
            _p("powertrain.tractive_force_at_rest", D.FORCE, "Birinci vites, kalkış devrinde"),
        ),
        equations=(
            Equation(
                id="tractive_force",
                latex="F_x = \\frac{T_e(n)\\, N_g\\, \\eta}{r},\\ n = \\frac{V N_g}{r},\\ N_g = i_p\\, i_g\\, i_f",
                description="Tekerlek itme kuvveti",
                references=("gillespie",),
            ),
            Equation(
                id="mass_factor",
                latex="k_m = 1 + \\frac{I_e N_g^2 + I_w}{m r^2}",
                description="Dönen kütle faktörü",
                references=("gillespie",),
            ),
            Equation(
                id="road_load",
                latex="F_{yol} = \\tfrac12 \\rho C_DA V^2 + f_r (W + \\tfrac12 \\rho C_LA V^2)",
                description="Aero sürükleme ve yuvarlanma direnci; downforce teker yükünü artırır",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(
                id="torque_curve",
                text="Tork eğrisi dört noktadan (alt devir, azami tork, azami güç, devir sınırı) doğrusal; dinamometre "
                "eğrisi değil.",
            ),
            Assumption(id="flat_road", text="Düz yol, rüzgâr yok."),
        ),
        references=(REF_GILLESPIE_PT,),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        dr = _Drive(inputs)
        if not dr.NN:
            raise ValueError("Hiç vites oranı yok (tüm vites oranları 0).")

        def surplus(V: float) -> float:
            return dr.fmax(V) - dr.res(V)

        step, last = 0.05, math.nan
        V = 0.5
        while V < 150:
            if surplus(V) > 0:
                last = V
            V += step
        if not math.isfinite(last):
            raise ValueError("İtme kuvveti hiçbir hızda yol yükünü aşmıyor.")
        vtop = float(brentq(surplus, last, last + step, xtol=1e-9)) if surplus(last + step) < 0 else last
        vrev = dr.nmax * dr.ru / dr.NN[-1]
        target = inputs["targets.top_speed"]
        diags = []
        if vtop < target:
            diags.append(
                Diagnostic(
                    code="top_speed_below_target",
                    severity=Severity.WARNING,
                    message=f"Azami hız {vtop * 3.6:.1f} km/h hedefin ({target * 3.6:.1f} km/h) altında.",
                )
            )
        else:
            diags.append(
                Diagnostic(
                    code="top_speed_above_target",
                    severity=Severity.INFO,
                    message=f"Azami hız {vtop * 3.6:.1f} km/h; aero kontrolü ve disk ısınması hedef hızla "
                    f"({target * 3.6:.1f} km/h) hesaplanıyor (K-008).",
                )
            )
        return ComputeResult(
            outputs={
                "powertrain.torque_at_peak_power": dr.TP,
                "powertrain.gear_count": float(len(dr.NN)),
                "powertrain.overall_ratio_first": dr.NN[0],
                "powertrain.overall_ratio_top": dr.NN[-1],
                "powertrain.mass_factor_first": dr.km[0],
                "powertrain.mass_factor_top": dr.km[-1],
                "powertrain.top_speed": vtop,
                "powertrain.rev_limited_speed_top_gear": vrev,
                "powertrain.tractive_force_at_rest": dr.force(0, 0.0),
            },
            diagnostics=diags,
            solver={"top_speed": "0,05 m/s tarama + Brent xtol 1e-9 m/s"},
        )


class Restrictor(CalculationModule):
    spec = ModuleSpec(
        id="restrictor",
        version="1.0.0",
        title="Restriktör: boğulmuş akışta hava debisi ve güç sınırı",
        description="Hava girişi restriktöründen geçebilecek azami hava debisi ve bu debiyle elde edilebilecek güç.",
        method="İzentropik boğulmuş akış, kapalı form.",
        inputs=(
            _p("powertrain.restrictor_diameter", D.LENGTH),
            _p("powertrain.restrictor_discharge_coefficient", D.DIMENSIONLESS),
            _p("environment.ambient_pressure", D.PRESSURE),
            _p("environment.ambient_temperature", D.TEMPERATURE),
            _p("environment.air_heat_capacity_ratio", D.DIMENSIONLESS),
            _p("environment.air_gas_constant", D.SPECIFIC_HEAT),
            _p("powertrain.air_fuel_ratio", D.DIMENSIONLESS),
            _p("fuel.lower_heating_value", D.SPECIFIC_ENERGY),
            _p("powertrain.thermal_efficiency", D.DIMENSIONLESS),
            _p("powertrain.peak_power", D.POWER),
        ),
        outputs=(
            _p("restrictor.choked_mass_flow", D.MASS_FLOW),
            _p("restrictor.power_limit", D.POWER),
            _p("restrictor.power_margin", D.POWER, "güç sınırı − azami motor gücü"),
        ),
        equations=(
            Equation(
                id="choked",
                latex="\\dot m = C_d A p_0 \\sqrt{\\frac{\\gamma}{R T_0}} \\left(\\frac{2}{\\gamma+1}\\right)^{\\frac{\\gamma+1}{2(\\gamma-1)}}",
                description="Boğulmuş akış debisi",
                references=("heywood",),
            ),
            Equation(
                id="power",
                latex="P = \\frac{\\dot m}{AFR} Q_{LHV} \\eta_{th}",
                description="Debiyle sınırlı güç",
                references=("heywood",),
            ),
        ),
        assumptions=(
            Assumption(id="steady", text="Sürekli akış; pulsasyon ve ram etkisi yok."),
            Assumption(id="ambient", text="Durgunluk koşulları ortam koşulu."),
        ),
        references=(REF_HEYWOOD,),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=(
            "Heywood Ek C boğulmuş akış bağıntısı; γ = 1,4 için ψ = 0,5787 ve FS 20 mm restriktörde ≈ 0,071 kg/s "
            "(tests/unit/test_modules_phase1c.py)",
        ),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        gam, R, T0 = (
            i["environment.air_heat_capacity_ratio"],
            i["environment.air_gas_constant"],
            i["environment.ambient_temperature"],
        )
        A = math.pi / 4 * i["powertrain.restrictor_diameter"] ** 2
        psi = (2 / (gam + 1)) ** ((gam + 1) / (2 * (gam - 1)))
        mdot = (
            i["powertrain.restrictor_discharge_coefficient"]
            * A
            * i["environment.ambient_pressure"]
            * math.sqrt(gam / (R * T0))
            * psi
        )
        P = mdot / i["powertrain.air_fuel_ratio"] * i["fuel.lower_heating_value"] * i["powertrain.thermal_efficiency"]
        margin = P - i["powertrain.peak_power"]
        diags = []
        if margin < 0:
            diags.append(
                Diagnostic(
                    code="power_above_restrictor_limit",
                    severity=Severity.WARNING,
                    message=f"Azami motor gücü restriktör sınırını {-margin / 1e3:.1f} kW aşıyor; varsayımları "
                    "(η_th, AFR) ya da güç değerini kontrol et.",
                )
            )
        return ComputeResult(
            outputs={
                "restrictor.choked_mass_flow": mdot,
                "restrictor.power_limit": P,
                "restrictor.power_margin": margin,
            },
            diagnostics=diags,
        )


# ---------------------------------------------------------------------------------------------------------- P2
class Acceleration(CalculationModule):
    spec = ModuleSpec(
        id="acceleration",
        version="1.0.0",
        title="Hızlanma: çekiş sınırı ve 75 m hızlanma benzetimi",
        description=(
            "Arkadan itişte yük transferi ve arka aero yüküyle çekiş sınırı; vites değiştirme süresi dahil düz hatta "
            "hızlanma benzetimi; hızlanma süresi, bitiş hızı, çekişle sınırlı süre oranı."
        ),
        method="Açık Euler, Δt = 4 ms; çekiş sınırında yük transferi 8 sabit nokta yinelemesi.",
        inputs=(
            *DRIVE_INPUTS,
            *TIRE_INPUTS,
            _p("powertrain.shift_time", D.TIME),
            _p("static_loads.axle_load_rear", D.FORCE),
            _p("static_loads.corner_load_rear", D.FORCE),
            _p("vehicle.cg_height", D.LENGTH),
            _p("vehicle.wheelbase", D.LENGTH),
            _p("aero.balance_front", D.DIMENSIONLESS),
            _p("tests.acceleration_length", D.LENGTH),
            _p("tests.acceleration_rollout", D.LENGTH),
            _p("tests.acceleration_simulation_length", D.LENGTH),
        ),
        outputs=(
            _p("acceleration.drive_friction_rear", D.DIMENSIONLESS, "Statik arka köşe yükünde μ_x (çekiş)"),
            _p("acceleration.traction_limit_at_rest", D.FORCE),
            _p("acceleration.time", D.TIME, "Ölçüm mesafesi süresi"),
            _p("acceleration.finish_speed", D.VELOCITY),
            _p("acceleration.traction_limited_fraction", D.DIMENSIONLESS),
            _p("acceleration.shift_count", D.DIMENSIONLESS),
            _p("acceleration.speed_at_simulation_end", D.VELOCITY),
        ),
        equations=(
            Equation(
                id="traction",
                latex="F_{x,max} = \\mu_x(F_z/2)\\, F_z,\\ F_z = W_r + F_{aero,r} + F_x \\frac{h}{L}",
                description="Arkadan itişte çekiş sınırı",
                references=("gillespie",),
            ),
            Equation(
                id="motion",
                latex="k_m m \\dot V = \\min(F_{x,motor}, F_{x,max}) - F_{yol}",
                description="Boyuna hareket",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(id="rear_drive", text="Arkadan itiş, açık diferansiyel etkisi yok (iki teker eşit)."),
            Assumption(id="best_gear", text="Daha yüksek itme veren vitese hemen geçilir; geçişte itme sıfır."),
            Assumption(id="no_pitch", text="Yunuslama dinamiği yok; yük transferi anlık."),
        ),
        references=(REF_GILLESPIE_PT, REF_FS_RULES),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        dr = _Drive(i)
        if not dr.NN:
            raise ValueError("Hiç vites oranı yok (tüm vites oranları 0).")
        tire = load_tire(ctx.asset_path(i["tire.model_file"]))
        pr = i["tire.inflation_pressure"]
        Wr, h, L = i["static_loads.axle_load_rear"], i["vehicle.cg_height"], i["vehicle.wheelbase"]
        Fsr = i["static_loads.corner_load_rear"]
        kr = 0.5 * i["environment.air_density"] * i["aero.lift_area"] * (1 - i["aero.balance_front"])

        def mux(F: float) -> float:
            return tire.longitudinal_peak(F, False, 0.0, pr) / F if F > 1 else 0.0

        muR = mux(Fsr)

        def traction(V: float) -> float:
            Fx = muR * Wr
            for _ in range(8):
                Fz = Wr + kr * V * V + Fx * h / L
                Fx = mux(Fz / 2) * Fz
            return float(Fx)

        acc_l, st, sim_l, tsh = (
            i["tests.acceleration_length"],
            i["tests.acceleration_rollout"],
            i["tests.acceleration_simulation_length"],
            i["powertrain.shift_time"],
        )
        x, V, t, dt = -st, 0.0, 0.0, 0.004
        tl, g, sh, tg, ns = 0.0, 0, 0.0, 0, 0
        t0: float | None = None
        done: tuple[float, float, float, int] | None = None
        while x < sim_l - st and t < 20:
            b = g
            for k in range(g + 1, len(dr.NN)):
                if dr.force(k, V) > dr.force(b, V):
                    b = k
            if sh <= 0 and b > g:
                if tsh > 0:
                    sh, tg = tsh, b
                else:
                    g = b
                ns += 1
            F = 0.0
            if sh > 0:
                sh -= dt
                if sh <= 0:
                    g = tg
            else:
                Fd, Ft = dr.force(g, V), traction(V)
                F = min(Fd, Ft)
                if Ft < Fd:
                    tl += dt
            a = (F - dr.res(V)) / (dr.km[g] * dr.m)
            V = max(0.0, V + a * dt)
            x += V * dt
            t += dt
            if t0 is None and x >= 0:
                t0 = t
            if done is None and t0 is not None and x >= acc_l:
                done = (t - t0, V, tl, ns)
        diags = []
        if done is None:
            diags.append(
                Diagnostic(
                    code="acceleration_not_finished",
                    severity=Severity.ERROR,
                    message="Araç 20 s içinde ölçüm mesafesini tamamlamadı.",
                )
            )
            done = (math.nan, V, tl, ns)
        tA, vA, tlA, nsA = done
        return ComputeResult(
            outputs={
                "acceleration.drive_friction_rear": muR,
                "acceleration.traction_limit_at_rest": traction(0.0),
                "acceleration.time": tA,
                "acceleration.finish_speed": vA,
                "acceleration.traction_limited_fraction": tlA / max(tA, 1e-6) if math.isfinite(tA) else math.nan,
                "acceleration.shift_count": float(nsA),
                "acceleration.speed_at_simulation_end": V,
            },
            diagnostics=diags,
            solver={"integrator": "açık Euler, Δt = 0,004 s"},
        )


# ---------------------------------------------------------------------------------------------------------- P3
class Endurance(CalculationModule):
    spec = ModuleSpec(
        id="endurance",
        version="1.0.0",
        title="Dayanıklılık: enerji ihtiyacı ve yakıt hacmi",
        description=(
            "Ortalama hızda yol yükü × yarış mesafesi × çevrim katsayısı / aktarma verimi enerjisi; özgül yakıt "
            "tüketimiyle yakıt kütlesi ve hacmi."
        ),
        method="Kapalı form.",
        inputs=(
            _p("static_loads.weight", D.FORCE),
            _p("aero.lift_area", D.AREA),
            _p("aero.drag_area", D.AREA),
            _p("environment.air_density", D.DENSITY),
            _p("tire.rolling_resistance_coefficient", D.DIMENSIONLESS),
            _p("targets.endurance_average_speed", D.VELOCITY),
            _p("tests.endurance_length", D.LENGTH),
            _p("tests.endurance_cycle_factor", D.DIMENSIONLESS),
            _p("powertrain.drivetrain_efficiency", D.DIMENSIONLESS),
            _p("powertrain.brake_specific_fuel_consumption", D.SPECIFIC_FUEL_CONSUMPTION),
            _p("fuel.density", D.DENSITY),
        ),
        outputs=(
            _p("endurance.engine_energy", D.ENERGY, "Motor milinde"),
            _p("endurance.fuel_mass", D.MASS),
            _p("endurance.fuel_volume", D.VOLUME),
        ),
        equations=(
            Equation(
                id="energy",
                latex="E = \\frac{s\\, k_c\\, [f_r (W + \\tfrac12\\rho C_LA \\bar V^2) + \\tfrac12 \\rho C_DA \\bar V^2]}{\\eta}",
                description="Motor milinde enerji",
                references=("gillespie",),
            ),
            Equation(id="fuel", latex="m_f = E \\cdot BSFC,\\ V_f = m_f / \\rho_f", description="Yakıt"),
        ),
        assumptions=(
            Assumption(
                id="cycle_factor",
                text="Hızlan-fren çevriminin etkisi tek bir çarpanla (k_c); tur benzetimi değil.",
            ),
        ),
        references=(REF_GILLESPIE_PT, REF_FS_RULES),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        rho, V = i["environment.air_density"], i["targets.endurance_average_speed"]
        q = 0.5 * rho * V * V
        F = (
            i["tire.rolling_resistance_coefficient"] * (i["static_loads.weight"] + q * i["aero.lift_area"])
            + q * i["aero.drag_area"]
        )
        E = i["tests.endurance_length"] * F * i["tests.endurance_cycle_factor"] / i["powertrain.drivetrain_efficiency"]
        mfuel = E * i["powertrain.brake_specific_fuel_consumption"]
        return ComputeResult(
            outputs={
                "endurance.engine_energy": E,
                "endurance.fuel_mass": mfuel,
                "endurance.fuel_volume": mfuel / i["fuel.density"],
            }
        )
