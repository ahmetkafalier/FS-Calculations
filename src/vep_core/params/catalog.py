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
        _p(
            "targets.lateral_acceleration",
            "Hedef yanal ivme",
            D.ACCELERATION,
            "Kararlı-durum skidpad hedefi; kamber ve yalpa kontrolleri bu ivmede yapılır.",
            5,
            30,
            "gn",
        ),
        _p(
            "targets.top_speed",
            "Hedef azami hız",
            D.VELOCITY,
            "Aero dengesinin kontrol edildiği hız ve fren ısıl yükünde duruş başlangıç hızı.",
            10,
            100,
            "km/h",
        ),
        _p(
            "tests.corner_entry_deceleration",
            "Frenle giriş analizi yavaşlaması",
            D.ACCELERATION,
            "Frenle viraja giriş dengesinin hesaplandığı yavaşlama.",
            0.5,
            20,
            "gn",
        ),
        _p("tests.skidpad_radius", "Skidpad yarıçapı", D.LENGTH, "Skidpad orta çizgi yarıçapı.", 3.0, 50.0, "m"),
        _p(
            "suspension.ride_frequency_front",
            "Ön sürüş frekansı",
            D.FREQUENCY,
            "Askılı kütlenin ön köşede doğal frekansı (lastik dahil).",
            0.5,
            10,
            "Hz",
        ),
        _p(
            "suspension.ride_frequency_rear",
            "Arka sürüş frekansı",
            D.FREQUENCY,
            "Askılı kütlenin arka köşede doğal frekansı (lastik dahil).",
            0.5,
            10,
            "Hz",
        ),
        _p(
            "suspension.motion_ratio_front",
            "Ön hareket oranı",
            D.DIMENSIONLESS,
            "Yay hareketi / tekerlek hareketi.",
            0.2,
            2.0,
            "dimensionless",
        ),
        _p(
            "suspension.motion_ratio_rear",
            "Arka hareket oranı",
            D.DIMENSIONLESS,
            "Yay hareketi / tekerlek hareketi.",
            0.2,
            2.0,
            "dimensionless",
        ),
        _p(
            "suspension.damping_ratio",
            "Sönüm oranı",
            D.DIMENSIONLESS,
            "Kritik sönüme oran (ζ).",
            0.05,
            2.0,
            "dimensionless",
        ),
        _p(
            "chassis.torsional_stiffness",
            "Şasi burulma katılığı",
            D.ROTATIONAL_STIFFNESS,
            "Ön ve arka aks arası burulma katılığı.",
            1e4,
            5e6,
            "N*m/deg",
        ),
        # --- Aero
        _p(
            "environment.air_density",
            "Hava yoğunluğu",
            D.DENSITY,
            "Aero kuvvetlerinde kullanılan yoğunluk.",
            0.8,
            1.4,
            "kg/m**3",
        ),
        _p(
            "aero.lift_area",
            "Downforce katsayısı · alan (CL·A)",
            D.AREA,
            "Pozitif değer bastırma kuvvetidir.",
            0.0,
            10.0,
            "m**2",
        ),
        _p("aero.drag_area", "Sürükleme katsayısı · alan (CD·A)", D.AREA, "", 0.1, 5.0, "m**2"),
        _p(
            "aero.balance_front",
            "Aero dengesi (ön pay)",
            D.DIMENSIONLESS,
            "Downforce'un ön aksa düşen payı.",
            0.0,
            1.0,
            "percent",
        ),
        # --- Fren
        _p("brakes.pedal_ratio", "Pedal oranı", D.DIMENSIONLESS, "", 1.5, 10, "dimensionless"),
        _p(
            "brakes.balance_bar_front",
            "Balans çubuğu ön payı",
            D.DIMENSIONLESS,
            "Pedal kuvvetinin ön ana merkeze giden payı.",
            0.2,
            0.8,
            "percent",
        ),
        _p("brakes.balance_bar_min", "Balans çubuğu ayarı: en az ön", D.DIMENSIONLESS, "", 0.2, 0.8, "percent"),
        _p("brakes.balance_bar_max", "Balans çubuğu ayarı: en çok ön", D.DIMENSIONLESS, "", 0.2, 0.8, "percent"),
        _p("brakes.master_cylinder_bore_front", "Ön ana merkez çapı", D.LENGTH, "", 0.008, 0.035, "mm"),
        _p("brakes.master_cylinder_bore_rear", "Arka ana merkez çapı", D.LENGTH, "", 0.008, 0.035, "mm"),
        _p(
            "brakes.master_cylinder_stroke",
            "Ana merkez stroku",
            D.LENGTH,
            "Üreticinin verdiği toplam strok.",
            0.005,
            0.06,
            "mm",
        ),
        _p(
            "brakes.caliper_piston_area_front",
            "Ön kaliper piston alanı (tek taraf)",
            D.AREA,
            "Karşılıklı pistonlu kaliperde bir taraftaki pistonların toplam alanı.",
            5e-5,
            5e-3,
            "mm**2",
        ),
        _p(
            "brakes.caliper_piston_area_rear",
            "Arka kaliper piston alanı (tek taraf)",
            D.AREA,
            "Karşılıklı pistonlu kaliperde bir taraftaki pistonların toplam alanı.",
            5e-5,
            5e-3,
            "mm**2",
        ),
        _p("brakes.disc_effective_radius_front", "Ön disk etkin yarıçapı", D.LENGTH, "", 0.03, 0.2, "mm"),
        _p("brakes.disc_effective_radius_rear", "Arka disk etkin yarıçapı", D.LENGTH, "", 0.03, 0.2, "mm"),
        _p("brakes.pad_friction", "Balata sürtünme katsayısı", D.DIMENSIONLESS, "", 0.1, 1.0, "dimensionless"),
        _p(
            "brakes.pad_clearance",
            "Balata boşluğu (taraf başına)",
            D.LENGTH,
            "Disk salgısı ve piston geri çekmesi dahil.",
            0.0,
            0.002,
            "mm",
        ),
        _p(
            "brakes.hydraulic_compliance",
            "Devre esnekliği (hortum + kaliper)",
            D.VOLUME_COMPLIANCE,
            "Devre başına, basınçla artan ek hacim.",
            0.0,
            1e-11,
            "mm**3/bar",
        ),
        _p("brakes.disc_mass_front", "Ön disk kütlesi (tek)", D.MASS, "", 0.1, 10, "kg"),
        _p("brakes.disc_mass_rear", "Arka disk kütlesi (tek)", D.MASS, "", 0.1, 10, "kg"),
        _p(
            "brakes.disc_specific_heat",
            "Disk özgül ısısı",
            D.SPECIFIC_HEAT,
            "Çelik ≈ 460, dökme demir ≈ 500.",
            200,
            1500,
            "J/(kg*K)",
        ),
        _p(
            "brakes.max_pedal_force",
            "Sürücünün rahat pedal kuvveti",
            D.FORCE,
            "Tam kilitleme bu kuvvetin altında olmalı.",
            100,
            3000,
            "N",
        ),
        _p(
            "environment.wet_friction_ratio",
            "Islak / kuru tutunma oranı",
            D.DIMENSIONLESS,
            "",
            0.2,
            1.0,
            "dimensionless",
        ),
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
