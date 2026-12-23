"""Parametre kataloğu: platformun tanıdığı bütün parametre tanımları.

1. aşamada yalnızca pilot modüllerin kullandığı parametreler tanımlıdır. Gate VD'den gelen diğer değerler
içe aktarılırken kaybolmaz; projede ``imported_raw`` altında ham hâliyle saklanır.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ..units import Dimension as D
from .model import Limits, ParameterDefinition, ParameterValue, ValueKind

__all__ = ["CATALOG", "Catalog", "UnknownParameterError"]


class UnknownParameterError(KeyError):
    pass


class Catalog:
    def __init__(self, defs: Iterable[ParameterDefinition]) -> None:
        self._defs: dict[str, ParameterDefinition] = {}
        for d in defs:
            if d.id in self._defs:
                raise ValueError(f"Parametre iki kez tanımlandı: {d.id}")
            self._defs[d.id] = d

    def __contains__(self, pid: object) -> bool:
        return pid in self._defs

    def __iter__(self) -> Iterator[ParameterDefinition]:
        return iter(self._defs.values())

    def __len__(self) -> int:
        return len(self._defs)

    def get(self, pid: str) -> ParameterDefinition:
        try:
            return self._defs[pid]
        except KeyError:
            raise UnknownParameterError(f"Katalogda olmayan parametre: {pid}") from None

    def validate(self, value: ParameterValue) -> list[str]:
        if value.param_id not in self._defs:
            return [f"Katalogda olmayan parametre: {value.param_id}"]
        return value.check_against(self._defs[value.param_id])


def _p(
    pid: str,
    name: str,
    dim: D,
    desc: str,
    lo: float | None = None,
    hi: float | None = None,
    unit: str | None = None,
    **kw: object,
) -> ParameterDefinition:
    return ParameterDefinition(
        id=pid, name=name, dimension=dim, description=desc, display_unit=unit, limits=Limits(min=lo, max=hi), **kw
    )


CATALOG = Catalog(
    [
        _p(
            "environment.gravity",
            "Yerçekimi ivmesi",
            D.ACCELERATION,
            "Ağırlık hesabında kullanılan yerçekimi ivmesi. Standart değer 9,80665 m/s².",
            9.7,
            9.9,
            "m/s**2",
        ),
        # --- Araç kütlesi ve paket
        _p("vehicle.mass_total", "Toplam kütle (sürücülü)", D.MASS, "Sürücü dahil araç kütlesi.", 50, 1500, "kg"),
        _p(
            "vehicle.front_mass_fraction",
            "Ön aks kütle payı",
            D.DIMENSIONLESS,
            "Statik ön aks yükünün toplam ağırlığa oranı.",
            0.2,
            0.8,
            "percent",
        ),
        _p(
            "vehicle.cg_height", "Ağırlık merkezi yüksekliği", D.LENGTH, "Yerden toplam CG yüksekliği.", 0.05, 1.0, "mm"
        ),
        _p("vehicle.wheelbase", "Dingil mesafesi", D.LENGTH, "Ön ve arka aks arası mesafe.", 1.0, 4.0, "mm"),
        _p("vehicle.track_front", "Ön iz genişliği", D.LENGTH, "Ön lastik temas merkezleri arası.", 0.6, 2.5, "mm"),
        _p("vehicle.track_rear", "Arka iz genişliği", D.LENGTH, "Arka lastik temas merkezleri arası.", 0.6, 2.5, "mm"),
        # --- Süspansiyon
        _p(
            "suspension.unsprung_mass_front_corner",
            "Ön askısız kütle (köşe)",
            D.MASS,
            "Bir ön köşenin askısız kütlesi.",
            1,
            80,
            "kg",
        ),
        _p(
            "suspension.unsprung_mass_rear_corner",
            "Arka askısız kütle (köşe)",
            D.MASS,
            "Bir arka köşenin askısız kütlesi.",
            1,
            80,
            "kg",
        ),
        _p(
            "suspension.roll_center_height_front",
            "Ön roll center yüksekliği",
            D.LENGTH,
            "Statik konumda ön yalpa merkezinin yerden yüksekliği.",
            -0.3,
            0.6,
            "mm",
        ),
        _p(
            "suspension.roll_center_height_rear",
            "Arka roll center yüksekliği",
            D.LENGTH,
            "Statik konumda arka yalpa merkezinin yerden yüksekliği.",
            -0.3,
            0.6,
            "mm",
        ),
        _p(
            "suspension.static_camber_front",
            "Ön statik kamber",
            D.ANGLE,
            "Negatif: tekerin üstü araç merkezine doğru.",
            -0.2,
            0.2,
            "deg",
        ),
        _p(
            "suspension.static_camber_rear",
            "Arka statik kamber",
            D.ANGLE,
            "Negatif: tekerin üstü araç merkezine doğru.",
            -0.2,
            0.2,
            "deg",
        ),
        _p(
            "suspension.camber_recovery_front",
            "Ön kamber geri kazanımı",
            D.DIMENSIONLESS,
            "Gövde yalpasının kamberle geri kazanılan oranı (0 = hiç, 1 = tam).",
            0.0,
            1.5,
            "dimensionless",
        ),
        _p(
            "suspension.camber_recovery_rear",
            "Arka kamber geri kazanımı",
            D.DIMENSIONLESS,
            "Gövde yalpasının kamberle geri kazanılan oranı (0 = hiç, 1 = tam).",
            0.0,
            1.5,
            "dimensionless",
        ),
        _p(
            "suspension.compliance_steer_front",
            "Ön elastik / roll steer etkisi",
            D.ANGLE_PER_ACCELERATION,
            "Ön aksın yanal ivmeyle ek slip açısı; pozitif değer understeer ekler.",
            -0.01,
            0.01,
            "deg/gn",
        ),
        _p(
            "suspension.compliance_steer_rear",
            "Arka elastik / roll steer etkisi",
            D.ANGLE_PER_ACCELERATION,
            "Arka aksın yanal ivmeyle ek slip açısı; pozitif değer oversteer ekler.",
            -0.01,
            0.01,
            "deg/gn",
        ),
        # --- Tasarım hedefleri
        _p(
            "targets.roll_gradient",
            "Hedef yalpa gradyanı",
            D.ANGLE_PER_ACCELERATION,
            "Gövde yalpa açısının yanal ivmeye oranı (lastik esnemesi dahil).",
            0.0,
            0.01,
            "deg/gn",
        ),
        _p(
            "targets.lltd_front",
            "Hedef ön LLTD",
            D.DIMENSIONLESS,
            "Toplam yanal yük transferinin ön aksa düşen payı.",
            0.2,
            0.8,
            "percent",
        ),
        _p("tests.skidpad_radius", "Skidpad yarıçapı", D.LENGTH, "Skidpad orta çizgi yarıçapı.", 3.0, 50.0, "m"),
        # --- Lastik
        ParameterDefinition(
            id="tire.model_file",
            name="Lastik modeli dosyası",
            dimension=D.DIMENSIONLESS,
            kind=ValueKind.ASSET,
            asset_kinds=("tir",),
            description="Projedeki MF 6.1 .tir dosyasının varlık kimliği.",
        ),
        _p("tire.inflation_pressure", "Lastik basıncı (sıcak)", D.PRESSURE, "Çalışma basıncı.", 2e4, 5e5, "bar"),
        _p(
            "tire.loaded_radius", "Yüklü yarıçap", D.LENGTH, "Statik yükte tekerlek merkezi yüksekliği.", 0.1, 0.5, "mm"
        ),
        _p(
            "tire.vertical_stiffness",
            "Lastik dikey katılığı",
            D.LINEAR_STIFFNESS,
            "Lastiğin radyal yay katılığı.",
            1e4,
            2e6,
            "N/mm",
        ),
    ]
)
