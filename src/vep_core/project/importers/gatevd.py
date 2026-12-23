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
}

#: Gate VD'de sabit olan, platformda parametre olan değerler
_CONSTANTS: dict[str, tuple[float, str]] = {
    "environment.air_density": (1.2, "Gate VD sabiti RHO = 1,2 kg/m³"),
    "tests.corner_entry_deceleration": (0.5 * GATEVD_G, "Gate VD sabiti TRAIL_DECEL = 0,5 g"),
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
        if tire_asset:
            cs.set("tire.model_file", tire_asset, source=I, note="Gate VD 'tmod' = 1 (MF 6.1)")

    rep.unmapped = {k: x for k, x in v.items() if k not in _MAP}
    session.project.imported_raw = {
        "source": "Gate VD",
        "meta": meta,
        "note": "Katalogda karşılığı olmayan Gate VD girdileri (Gate VD birimleriyle) ve kilit durumları.",
        "values": rep.unmapped,
        "locked": locked,
    }
    session.save()
    return session, rep
