"""Statik yükler ve üç kütleli yalpa geometrisi (Gate VD 'base' ve 'roll' modüllerinden taşındı)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ..calc.spec import (
    Assumption,
    CalculationModule,
    ComputeContext,
    ComputeResult,
    Equation,
    ModuleSpec,
    PortSpec,
    Reference,
)
from ..params import ValidationStatus
from ..units import Dimension as D

__all__ = ["RollGeometry", "StaticLoads", "StaticStability"]

REF_MILLIKEN = Reference(
    id="milliken_rcvd", citation="W. F. Milliken, D. L. Milliken, Race Car Vehicle Dynamics, SAE, 1995"
)
REF_GILLESPIE = Reference(id="gillespie", citation="T. D. Gillespie, Fundamentals of Vehicle Dynamics, SAE, 1992")


class StaticLoads(CalculationModule):
    spec = ModuleSpec(
        id="static_loads",
        version="1.0.0",
        title="Statik aks ve köşe yükleri",
        description="Toplam kütle ve ön kütle payından ağırlık, aks yükleri, köşe yükleri ve CG'nin boyuna konumu.",
        method="Kapalı form; düz yol, sol-sağ simetrik araç.",
        inputs=(
            PortSpec(id="vehicle.mass_total", dimension=D.MASS),
            PortSpec(id="vehicle.front_mass_fraction", dimension=D.DIMENSIONLESS),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
        ),
        outputs=(
            PortSpec(id="static_loads.weight", dimension=D.FORCE, description="Ağırlık W"),
            PortSpec(id="static_loads.axle_load_front", dimension=D.FORCE, description="Ön aks yükü W_f"),
            PortSpec(id="static_loads.axle_load_rear", dimension=D.FORCE, description="Arka aks yükü W_r"),
            PortSpec(id="static_loads.corner_load_front", dimension=D.FORCE, description="Ön köşe yükü"),
            PortSpec(id="static_loads.corner_load_rear", dimension=D.FORCE, description="Arka köşe yükü"),
            PortSpec(id="static_loads.cg_to_front_axle", dimension=D.LENGTH, description="a: ön akstan CG'ye"),
            PortSpec(id="static_loads.cg_to_rear_axle", dimension=D.LENGTH, description="b: CG'den arka aksa"),
        ),
        equations=(
            Equation(id="weight", latex="W = m g", description="Ağırlık"),
            Equation(id="axle_loads", latex="W_f = w_f W,\\quad W_r = W - W_f", description="Aks yükleri"),
            Equation(
                id="cg_position",
                latex="a = L (1 - w_f),\\quad b = L\\, w_f",
                description="Ön aks etrafında moment dengesi",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(id="symmetric", text="Araç sol-sağ simetrik; köşe yükü aks yükünün yarısı."),
            Assumption(id="flat_road", text="Düz ve yatay yol, aero yükü yok."),
        ),
        references=(REF_GILLESPIE,),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=("Analitik el hesabı: tests/unit/test_modules_static.py",),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        m, wf = inputs["vehicle.mass_total"], inputs["vehicle.front_mass_fraction"]
        L, g = inputs["vehicle.wheelbase"], inputs["environment.gravity"]
        W = m * g
        Wf = W * wf
        Wr = W - Wf
        return ComputeResult(
            outputs={
                "static_loads.weight": W,
                "static_loads.axle_load_front": Wf,
                "static_loads.axle_load_rear": Wr,
                "static_loads.corner_load_front": Wf / 2,
                "static_loads.corner_load_rear": Wr / 2,
                "static_loads.cg_to_front_axle": L * (1 - wf),
                "static_loads.cg_to_rear_axle": L * wf,
            }
        )


class RollGeometry(CalculationModule):
    spec = ModuleSpec(
        id="roll_geometry",
        version="1.0.0",
        title="Askılı kütle ve yalpa ekseni geometrisi",
        description=(
            "Askılı kütlenin ağırlığı ve CG'si, CG istasyonunda yalpa ekseni yüksekliği, yalpa moment kolu ve "
            "hedef yalpa gradyanıyla birim yanal ivme başına toplam devrilme momenti."
        ),
        method="Kapalı form, üç kütleli model (ön/arka askısız + askılı).",
        inputs=(
            PortSpec(id="static_loads.weight", dimension=D.FORCE),
            PortSpec(id="static_loads.cg_to_rear_axle", dimension=D.LENGTH),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="environment.gravity", dimension=D.ACCELERATION),
            PortSpec(id="suspension.unsprung_mass_front_corner", dimension=D.MASS),
            PortSpec(id="suspension.unsprung_mass_rear_corner", dimension=D.MASS),
            PortSpec(id="tire.loaded_radius", dimension=D.LENGTH),
            PortSpec(id="suspension.roll_center_height_front", dimension=D.LENGTH),
            PortSpec(id="suspension.roll_center_height_rear", dimension=D.LENGTH),
            PortSpec(id="targets.roll_gradient", dimension=D.ANGLE_PER_ACCELERATION),
        ),
        outputs=(
            PortSpec(id="roll_geometry.sprung_weight", dimension=D.FORCE, description="W_s"),
            PortSpec(id="roll_geometry.sprung_cg_height", dimension=D.LENGTH, description="h_s"),
            PortSpec(id="roll_geometry.sprung_cg_to_rear_axle", dimension=D.LENGTH, description="b_s"),
            PortSpec(id="roll_geometry.roll_axis_height_at_cg", dimension=D.LENGTH, description="h_RA"),
            PortSpec(id="roll_geometry.roll_moment_arm", dimension=D.LENGTH, description="H = h_s − h_RA"),
            PortSpec(
                id="roll_geometry.overturning_moment_gradient",
                dimension=D.MASS_MOMENT,
                description="dM_t/da_y = m h + W_s H φ' (φ' hedef yalpa gradyanı)",
            ),
        ),
        equations=(
            Equation(id="sprung_weight", latex="W_s = W - 2 g (m_{uf} + m_{ur})", description="Askılı ağırlık"),
            Equation(
                id="sprung_cg",
                latex="h_s = \\frac{W h - W_u r_l}{W_s},\\quad b_s = \\frac{W b - W_{uf} L}{W_s}",
                description="Askılı kütle CG'si; askısız kütle CG'si tekerlek merkezinde",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="roll_axis",
                latex="h_{RA} = h_f + (h_r - h_f)\\frac{L - b_s}{L},\\quad H = h_s - h_{RA}",
                description="Yalpa ekseni CG istasyonunda",
                references=("milliken_rcvd",),
            ),
            Equation(
                id="overturning",
                latex="\\frac{dM_t}{da_y} = m h + W_s H \\varphi'",
                description="Gövde yalpasıyla CG'nin yana kayması dahil devrilme momenti",
                references=("milliken_rcvd",),
            ),
        ),
        assumptions=(
            Assumption(
                id="unsprung_cg", text="Askısız kütlelerin CG'si tekerlek merkezi yüksekliğinde (yüklü yarıçap)."
            ),
            Assumption(id="rc_static", text="Roll center yükseklikleri statik değerlerinde sabit (yalpayla göç yok)."),
            Assumption(id="roll_target", text="Devrilme momentindeki yalpa terimi hedef yalpa gradyanını kullanır."),
        ),
        references=(REF_MILLIKEN,),
        validation=ValidationStatus.UNVERIFIED,
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        W, b, L = inputs["static_loads.weight"], inputs["static_loads.cg_to_rear_axle"], inputs["vehicle.wheelbase"]
        h, g, rl = inputs["vehicle.cg_height"], inputs["environment.gravity"], inputs["tire.loaded_radius"]
        Wuf = 2 * inputs["suspension.unsprung_mass_front_corner"] * g
        Wur = 2 * inputs["suspension.unsprung_mass_rear_corner"] * g
        Ws = W - Wuf - Wur
        if Ws <= 0:
            raise ValueError("Askısız kütle toplam kütleden büyük")
        hs = (W * h - (Wuf + Wur) * rl) / Ws
        bs = (W * b - Wuf * L) / Ws
        hf, hr = inputs["suspension.roll_center_height_front"], inputs["suspension.roll_center_height_rear"]
        hra = hf + (hr - hf) * (L - bs) / L
        H = hs - hra
        m = W / g
        return ComputeResult(
            outputs={
                "roll_geometry.sprung_weight": Ws,
                "roll_geometry.sprung_cg_height": hs,
                "roll_geometry.sprung_cg_to_rear_axle": bs,
                "roll_geometry.roll_axis_height_at_cg": hra,
                "roll_geometry.roll_moment_arm": H,
                "roll_geometry.overturning_moment_gradient": m * h + Ws * H * inputs["targets.roll_gradient"],
            }
        )


class StaticStability(CalculationModule):
    spec = ModuleSpec(
        id="static_stability",
        version="1.0.0",
        title="Statik devrilme: iz oranı ve rijit eğim testi açısı",
        description=(
            "Küçük izin büyük ize oranı ve aracın, dış ön ve arka temas noktalarını birleştiren eksen etrafında "
            "devrilmeden önce dayanabileceği eğim açısı (rijit araç)."
        ),
        method="Kapalı form.",
        inputs=(
            PortSpec(id="vehicle.track_front", dimension=D.LENGTH),
            PortSpec(id="vehicle.track_rear", dimension=D.LENGTH),
            PortSpec(id="vehicle.wheelbase", dimension=D.LENGTH),
            PortSpec(id="vehicle.cg_height", dimension=D.LENGTH),
            PortSpec(id="static_loads.cg_to_front_axle", dimension=D.LENGTH),
        ),
        outputs=(
            PortSpec(id="static_stability.track_ratio", dimension=D.DIMENSIONLESS, description="küçük iz / büyük iz"),
            PortSpec(
                id="static_stability.tipping_width_at_cg",
                dimension=D.LENGTH,
                description="Devrilme ekseninin CG hizasındaki genişliği",
            ),
            PortSpec(id="static_stability.tilt_angle", dimension=D.ANGLE, description="Rijit araç devrilme açısı"),
        ),
        equations=(
            Equation(
                id="tilt",
                latex="t_{CG} = t_f + (t_r - t_f)\\frac{a}{L},\\ \\theta = \\arctan\\frac{t_{CG}}{2h}",
                description="Rijit araç devrilme açısı",
                references=("gillespie",),
            ),
        ),
        assumptions=(
            Assumption(
                id="rigid",
                text="Süspansiyon ve lastik esnemesi yok; gerçek araçta CG dışa kayar ve açı düşer (Gillespie 9).",
            ),
        ),
        references=(REF_GILLESPIE,),
        validation=ValidationStatus.REFERENCE_VERIFIED,
        validation_evidence=("Analitik el hesabı: tests/unit/test_requirements.py",),
    )

    def compute(self, inputs: Mapping[str, Any], ctx: ComputeContext) -> ComputeResult:
        i = inputs
        tf, tr, L = i["vehicle.track_front"], i["vehicle.track_rear"], i["vehicle.wheelbase"]
        tcg = tf + (tr - tf) * i["static_loads.cg_to_front_axle"] / L
        return ComputeResult(
            outputs={
                "static_stability.track_ratio": min(tf, tr) / max(tf, tr),
                "static_stability.tipping_width_at_cg": tcg,
                "static_stability.tilt_angle": math.atan(tcg / (2 * i["vehicle.cg_height"])),
            }
        )
