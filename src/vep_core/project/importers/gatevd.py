"""Gate VD (FS07C Gate VD tasarım asistanı) proje dosyasından içe aktarma.

Kabul edilen biçimler:
  - Tasarım dışa aktarımı: ``{"app": "gatevd3", "v": {...}, "locked": {...}}``
  - Tam proje dışa aktarımı: ``{"schema": ..., "scenarios": [{"v": ..., "locked": ...}], "activeScenarioId": ...}``

Kayıpsızlık: katalogda karşılığı olan değerler SI'a çevrilip parametre olur; geri kalan her şey (diğer girdiler,
kilit durumları, Gate VD revizyon sayısı) ``imported_raw`` altında ham hâliyle saklanır.

Birim notu: Gate VD'de "g" birimi sabit G = 9,81 m/s²'dir (standart 9,80665 değil). "°/g" ve "g" cinsinden değerler
bu yüzden 9,81 ile çevrilir ve projeye ``environment.gravity = 9,81`` (içe aktarılmış) yazılır. Böylece Gate VD
hesapları birebir yeniden üretilebilir.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...params import DataSource
from ..model import VehicleInfo
from ..store import ProjectError, ProjectSession

__all__ = ["GATEVD_G", "ImportReport", "MappedValue", "import_gatevd"]

GATEVD_G = 9.81
_RPM = 2 * math.pi / 60
_RAD = math.pi / 180

Conv = Callable[[float], float]
T = DataSource.DESIGN_TARGET
I = DataSource.IMPORTED  # noqa: E741

# Gate VD anahtarı → (parametre, Gate VD birimi, SI'a dönüşüm, veri kaynağı)
_MAP: dict[str, tuple[str, str, Conv, DataSource]] = {
    "m": ("vehicle.mass_total", "kg", float, I),
    "wfd": ("vehicle.front_mass_fraction", "%", lambda x: x / 100, I),
    "h": ("vehicle.cg_height", "mm", lambda x: x / 1e3, I),
    "L": ("vehicle.wheelbase", "mm", lambda x: x / 1e3, I),
    "tf": ("vehicle.track_front", "mm", lambda x: x / 1e3, I),
    "tr": ("vehicle.track_rear", "mm", lambda x: x / 1e3, I),
    "muf": ("suspension.unsprung_mass_front_corner", "kg", float, I),
    "mur": ("suspension.unsprung_mass_rear_corner", "kg", float, I),
    "rcf": ("suspension.roll_center_height_front", "mm", lambda x: x / 1e3, I),
    "rcr": ("suspension.roll_center_height_rear", "mm", lambda x: x / 1e3, I),
    "cbf": ("suspension.static_camber_front", "°", lambda x: x * _RAD, I),
    "cbr": ("suspension.static_camber_rear", "°", lambda x: x * _RAD, I),
    "gnf": ("suspension.camber_recovery_front", "-", float, I),
    "gnr": ("suspension.camber_recovery_rear", "-", float, I),
    "cf": ("suspension.compliance_steer_front", "°/g (g=9,81)", lambda x: x * _RAD / GATEVD_G, I),
    "cr": ("suspension.compliance_steer_rear", "°/g (g=9,81)", lambda x: x * _RAD / GATEVD_G, I),
    "rg": ("targets.roll_gradient", "°/g (g=9,81)", lambda x: x * _RAD / GATEVD_G, T),
    "lltd": ("targets.lltd_front", "%", lambda x: x / 100, T),
    "Rsk": ("tests.skidpad_radius", "m", float, I),
    "pt": ("tire.inflation_pressure", "bar", lambda x: x * 1e5, I),
    "rl": ("tire.loaded_radius", "mm", lambda x: x / 1e3, I),
    "kt": ("tire.vertical_stiffness", "N/mm", lambda x: x * 1e3, I),
    # Faz 1b
    "ayT": ("targets.lateral_acceleration", "g (g=9,81)", lambda x: x * GATEVD_G, T),
    "VT": ("targets.top_speed", "km/h", lambda x: x / 3.6, T),
    "ff": ("suspension.ride_frequency_front", "Hz", float, T),
    "fr": ("suspension.ride_frequency_rear", "Hz", float, T),
    "mrf": ("suspension.motion_ratio_front", "-", float, I),
    "mrr": ("suspension.motion_ratio_rear", "-", float, I),
    "z": ("suspension.damping_ratio", "-", float, T),
    "kc": ("chassis.torsional_stiffness", "kN·m/°", lambda x: x * 1e3 / _RAD, I),
    "cla": ("aero.lift_area", "m²", float, I),
    "cda": ("aero.drag_area", "m²", float, I),
    "ab": ("aero.balance_front", "%", lambda x: x / 100, I),
    "pr": ("brakes.pedal_ratio", "-", float, I),
    "bb": ("brakes.balance_bar_front", "%", lambda x: x / 100, I),
    "bbLo": ("brakes.balance_bar_min", "%", lambda x: x / 100, I),
    "bbHi": ("brakes.balance_bar_max", "%", lambda x: x / 100, I),
    "mcf": ("brakes.master_cylinder_bore_front", "mm", lambda x: x / 1e3, I),
    "mcr": ("brakes.master_cylinder_bore_rear", "mm", lambda x: x / 1e3, I),
    "mcs": ("brakes.master_cylinder_stroke", "mm", lambda x: x / 1e3, I),
    "acf": ("brakes.caliper_piston_area_front", "mm²", lambda x: x * 1e-6, I),
    "acr": ("brakes.caliper_piston_area_rear", "mm²", lambda x: x * 1e-6, I),
    "rdf": ("brakes.disc_effective_radius_front", "mm", lambda x: x / 1e3, I),
    "rdr": ("brakes.disc_effective_radius_rear", "mm", lambda x: x / 1e3, I),
    "mup": ("brakes.pad_friction", "-", float, I),
    "pclr": ("brakes.pad_clearance", "mm", lambda x: x / 1e3, I),
    "hcomp": ("brakes.hydraulic_compliance", "mm³/bar", lambda x: x * 1e-9 / 1e5, I),
    "mdf": ("brakes.disc_mass_front", "kg", float, I),
    "mdr": ("brakes.disc_mass_rear", "kg", float, I),
    "cdisc": ("brakes.disc_specific_heat", "J/(kg·K)", float, I),
    "Fpd": ("brakes.max_pedal_force", "N", float, I),
    "mwet": ("environment.wet_friction_ratio", "-", float, I),
    # Faz 1c: direksiyon
    "dimax": ("steering.max_inner_angle_target", "°", lambda x: x * _RAD, T),
    "ack": ("steering.ackermann_target", "%", lambda x: x / 100, T),
    "sr": ("steering.ratio_target", "-", float, T),
    "wv": ("vehicle.overall_width", "mm", lambda x: x / 1e3, I),
    "ovh": ("vehicle.front_overhang", "mm", lambda x: x / 1e3, I),
    "kpi": ("steering.kingpin_inclination", "°", lambda x: x * _RAD, I),
    "cas": ("steering.caster", "°", lambda x: x * _RAD, I),
    "sl": ("steering.kingpin_offset_at_hub", "mm", lambda x: x / 1e3, I),
    "ko": ("steering.caster_offset_at_hub", "mm", lambda x: x / 1e3, I),
    "arm": ("steering.arm_length", "mm", lambda x: x / 1e3, I),
    "armb": ("steering.arm_angle", "°", lambda x: x * _RAD, I),
    "rx": ("steering.rack_inner_joint_x", "mm", lambda x: x / 1e3, I),
    "ry": ("steering.rack_inner_joint_y", "mm", lambda x: x / 1e3, I),
    "rtr": ("steering.rack_travel", "mm", lambda x: x / 1e3, I),
    "cfac": ("steering.rack_travel_per_revolution", "mm/tur", lambda x: x / 1e3, I),
    "etas": ("steering.efficiency", "-", float, I),
    "tp0": ("tire.pneumatic_trail_initial", "mm", lambda x: x / 1e3, I),
    # Faz 1c: kütle bütçesi
    "mF": ("mass.frame", "kg", float, I),
    "xF": ("mass.frame_x", "mm", lambda x: x / 1e3, I),
    "zF": ("mass.frame_z", "mm", lambda x: x / 1e3, I),
    "mD": ("mass.driver", "kg", float, I),
    "xD": ("mass.driver_x", "mm", lambda x: x / 1e3, I),
    "zD": ("mass.driver_z", "mm", lambda x: x / 1e3, I),
    "mM": ("mass.other_systems", "kg", float, I),
    "xM": ("mass.other_systems_x", "mm", lambda x: x / 1e3, I),
    "zM": ("mass.other_systems_z", "mm", lambda x: x / 1e3, I),
    "mA": ("mass.aero_package", "kg", float, I),
    "xA": ("mass.aero_package_x", "mm", lambda x: x / 1e3, I),
    "zA": ("mass.aero_package_z", "mm", lambda x: x / 1e3, I),
    "mP": ("mass.powertrain", "kg", float, I),
    "xP": ("mass.powertrain_x", "mm", lambda x: x / 1e3, I),
    "zP": ("mass.powertrain_z", "mm", lambda x: x / 1e3, I),
    # Faz 1c: güç aktarma ve dayanıklılık
    "Ppk": ("powertrain.peak_power", "kW", lambda x: x * 1e3, I),
    "nP": ("powertrain.peak_power_speed", "rpm", lambda x: x * _RPM, I),
    "Tpk": ("powertrain.peak_torque", "N·m", float, I),
    "nT": ("powertrain.peak_torque_speed", "rpm", lambda x: x * _RPM, I),
    "nmax": ("powertrain.max_engine_speed", "rpm", lambda x: x * _RPM, I),
    "nl": ("powertrain.launch_engine_speed", "rpm", lambda x: x * _RPM, I),
    "Ie": ("powertrain.engine_inertia", "kg·m²", float, I),
    "prim": ("powertrain.primary_ratio", "-", float, I),
    "g1": ("powertrain.gear_ratio_1", "-", float, I),
    "g2": ("powertrain.gear_ratio_2", "-", float, I),
    "g3": ("powertrain.gear_ratio_3", "-", float, I),
    "g4": ("powertrain.gear_ratio_4", "-", float, I),
    "g5": ("powertrain.gear_ratio_5", "-", float, I),
    "g6": ("powertrain.gear_ratio_6", "-", float, I),
    "fd": ("powertrain.final_drive_ratio", "-", float, I),
    "eta": ("powertrain.drivetrain_efficiency", "-", float, I),
    "tsh": ("powertrain.shift_time", "s", float, I),
    "rs": ("powertrain.restrictor_diameter", "mm", lambda x: x / 1e3, I),
    "bsfc": ("powertrain.brake_specific_fuel_consumption", "g/kWh", lambda x: x * 1e-3 / 3.6e6, I),
    "vavg": ("targets.endurance_average_speed", "km/h", lambda x: x / 3.6, T),
    "kcyc": ("tests.endurance_cycle_factor", "-", float, I),
    # Gereksinim hedefleri ve donanım ölçüleri
    "Kmin": ("targets.understeer_gradient_min", "°/g (g=9,81)", lambda x: x * _RAD / GATEVD_G, T),
    "Kmax": ("targets.understeer_gradient_max", "°/g (g=9,81)", lambda x: x * _RAD / GATEVD_G, T),
    "mgMin": ("targets.limit_balance_min", "g (g=9,81)", lambda x: x * GATEVD_G, T),
    "mgMax": ("targets.limit_balance_max", "g (g=9,81)", lambda x: x * GATEVD_G, T),
    "accT": ("targets.acceleration_time", "s", float, T),
    "Tsw": ("targets.max_steering_torque", "N·m", float, T),
    "hp": ("tests.hairpin_diameter", "m", float, I),
    "rh": ("vehicle.ride_height", "mm", lambda x: x / 1e3, I),
    "cc": ("powertrain.displacement", "cm³", lambda x: x * 1e-6, I),
    "tank": ("powertrain.fuel_tank_volume", "L", lambda x: x * 1e-3, I),
    "rimr": ("wheel.rim_inner_radius", "mm", lambda x: x / 1e3, I),
    "rcal": ("brakes.caliper_outer_radius", "mm", lambda x: x / 1e3, I),
}

#: Sert noktalar: Gate VD'de üç ayrı anahtar (``a1x``, ``a1y``, ``a1z``), platformda bir vektör (mm → m)
_VEC: dict[str, str] = {
    "a1": "hardpoints.front_lower_front_pivot",
    "a2": "hardpoints.front_lower_rear_pivot",
    "a3": "hardpoints.front_lower_ball_joint",
    "b1": "hardpoints.front_upper_front_pivot",
    "b2": "hardpoints.front_upper_rear_pivot",
    "b3": "hardpoints.front_upper_ball_joint",
    "t1": "hardpoints.front_tie_rod_inner",
    "t2": "hardpoints.front_tie_rod_outer",
    "p1": "hardpoints.front_pushrod_inner",
    "p2": "hardpoints.front_pushrod_outer",
}

#: Gate VD'de sabit olan, platformda parametre olan değerler
_CONSTANTS: dict[str, tuple[float, str]] = {
    "environment.air_density": (1.2, "Gate VD sabiti RHO = 1,2 kg/m³"),
    "tests.corner_entry_deceleration": (0.5 * GATEVD_G, "Gate VD sabiti TRAIL_DECEL = 0,5 g"),
    # Faz 1c
    "tire.rolling_resistance_coefficient": (0.015, "Gate VD sabiti CRR = 0,015"),
    "powertrain.torque_curve_low_speed": (
        1500 * _RPM,
        "Gate VD tork eğrisi varsayımı: 1500 rpm (dyno eğrisiyle değiştir)",
    ),
    "powertrain.torque_curve_low_fraction": (0.45, "Gate VD tork eğrisi varsayımı: 1500 rpm'de 0,45 × azami tork"),
    "powertrain.torque_curve_overrev_fraction": (
        0.85,
        "Gate VD varsayımı: devir sınırında 0,85 × azami güç torku",
    ),
    "powertrain.wheel_driveline_inertia": (0.6, "Gate VD kütle faktöründeki 0,6 kg·m² terimi"),
    "powertrain.restrictor_discharge_coefficient": (0.95, "Gate VD restriktör varsayımı Cd = 0,95"),
    "powertrain.air_fuel_ratio": (13.0, "Gate VD restriktör varsayımı AFR = 13"),
    "powertrain.thermal_efficiency": (0.28, "Gate VD restriktör varsayımı η_th = 0,28"),
    "fuel.lower_heating_value": (43e6, "Gate VD varsayımı LHV = 43 MJ/kg"),
    "fuel.density": (745.0, "Gate VD varsayımı 0,745 kg/L"),
    "environment.ambient_pressure": (101325.0, "Gate VD restriktör varsayımı 101,325 kPa"),
    "environment.ambient_temperature": (293.0, "Gate VD restriktör varsayımı 293 K"),
    "environment.air_heat_capacity_ratio": (1.4, "Gate VD restriktör varsayımı γ = 1,4"),
    "environment.air_gas_constant": (287.0, "Gate VD restriktör varsayımı R = 287 J/(kg·K)"),
    "tests.acceleration_length": (75.0, "Gate VD sabiti ACC_L = 75 m"),
    "tests.acceleration_rollout": (0.3, "Gate VD sabiti ACC_ST = 0,3 m"),
    "tests.acceleration_simulation_length": (80.0, "Gate VD sabiti STR_L = 80 m"),
    "tests.endurance_length": (22000.0, "Gate VD sabiti END_L = 22 km"),
}


@dataclass
class MappedValue:
    key: str
    param_id: str
    gatevd_value: float
    gatevd_unit: str
    si_value: float
    source: DataSource


@dataclass
class ImportReport:
    mapped: list[MappedValue] = field(default_factory=list)
    unmapped: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _extract(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """(v, locked, meta) döndürür."""
    if data.get("app") == "gatevd3" and isinstance(data.get("v"), dict):
        return data["v"], data.get("locked", {}), {"format": "gatevd3-design", "car": data.get("car")}
    if isinstance(data.get("scenarios"), list) and data["scenarios"]:
        act = data.get("activeScenarioId")
        sc = next((s for s in data["scenarios"] if s.get("id") == act), data["scenarios"][0])
        meta = {
            "format": "gatevd-project",
            "car": data.get("car"),
            "scenario": sc.get("name"),
            "gatevd_revisions": len(data.get("revisions", [])),
        }
        return sc["v"], sc.get("locked", {}), meta
    raise ProjectError("Tanınmayan Gate VD dosyası: 'app: gatevd3' ya da 'scenarios' bekleniyor")


def import_gatevd(
    source: Path | str | dict[str, Any],
    folder: Path,
    *,
    name: str,
    author: str,
    tire_file: Path | None = None,
    vehicle: VehicleInfo | None = None,
) -> tuple[ProjectSession, ImportReport]:
    data = source if isinstance(source, dict) else json.loads(Path(source).read_text(encoding="utf-8"))
    v, locked, meta = _extract(data)
    rep = ImportReport()
    session = ProjectSession.create(folder, name, vehicle or VehicleInfo(name=str(meta.get("car") or name)))

    tmod = v.get("tmod", 0)
    tire_asset: str | None = None
    if tmod == 1:
        if tire_file is None:
            rep.warnings.append(
                "Gate VD projesi MF 6.1 lastik modeli kullanıyor ama .tir dosyası verilmedi; "
                "tire.model_file boş bırakıldı."
            )
        else:
            a = session.add_asset(
                Path(tire_file),
                "tir",
                description="MF 6.1 lastik modeli",
                source_note="Gate VD içe aktarımıyla eklendi",
            )
            tire_asset = a.id
    else:
        rep.warnings.append(
            "Gate VD doğrusal lastik modeli platformda henüz yok; μ ve Cα katsayıları ham veride "
            "saklandı, lastik modeli atanmadı."
        )

    note = "Gate VD içe aktarımı, anahtar {k} = {x} {u}"
    with session.change(reason="Gate VD projesinden içe aktarma", author=author) as cs:
        cs.set("environment.gravity", GATEVD_G, source=I, note="Gate VD sabiti G = 9,81 m/s²")
        for pid, (val, why) in _CONSTANTS.items():
            cs.set(pid, val, source=I, note=why)
        for k, (pid, unit, conv, src) in _MAP.items():
            if k not in v:
                rep.warnings.append(f"Gate VD dosyasında '{k}' yok; {pid} atanmadı")
                continue
            x = float(v[k])
            si = conv(x)
            cs.set(pid, si, source=src, note=note.format(k=k, x=x, u=unit))
            rep.mapped.append(MappedValue(k, pid, x, unit, si, src))
        for k, pid in _VEC.items():
            keys = [k + ax for ax in "xyz"]
            if not all(kk in v for kk in keys):
                rep.warnings.append(f"Gate VD dosyasında '{k}' sert noktası eksik; {pid} atanmadı")
                continue
            xs = [float(v[kk]) for kk in keys]
            cs.set(
                pid,
                [x / 1e3 for x in xs],
                source=I,
                note=f"Gate VD içe aktarımı, anahtarlar {k}x/y/z = ({xs[0]}, {xs[1]}, {xs[2]}) mm",
            )
            for kk, x in zip(keys, xs, strict=True):
                rep.mapped.append(MappedValue(kk, pid, x, "mm", x / 1e3, I))
        if tire_asset:
            cs.set("tire.model_file", tire_asset, source=I, note="Gate VD 'tmod' = 1 (MF 6.1)")
        # Gate VD'deki onaylar (kilitler) olduğu gibi gelir; kural dışı kalan (ön koşulu açık) kilit düşer (K-017).
        from ...gates import GI, settle

        lk = {g for g, on in locked.items() if on and g in GI}
        kept = settle(lk)
        if lk - kept:
            rep.warnings.append(
                "Ön koşulu kilitli olmadığı için alınmayan Gate VD kilitleri: " + ", ".join(sorted(lk - kept))
            )
        cs.set_locks(kept)

    vec_keys = {k + ax for k in _VEC for ax in "xyz"}
    rep.unmapped = {k: x for k, x in v.items() if k not in _MAP and k not in vec_keys}
    session.project.imported_raw = {
        "source": "Gate VD",
        "meta": meta,
        "note": "Katalogda karşılığı olmayan Gate VD girdileri (Gate VD birimleriyle) ve Gate VD'deki kilit durumları.",
        "values": rep.unmapped,
        "locked": locked,
    }
    session.save()
    return session, rep
