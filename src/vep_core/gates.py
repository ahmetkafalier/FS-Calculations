"""Gate akışı: Gate VD'nin departman ve gate yapısı, kilit kuralları (K-017).

Bir gate KULLANILABİLİR olduğunda (departmanındaki önceki gate'lerin ve ``req`` listesindekilerin hepsi kilitli)
değerleri girilir; gereksinimlerinde "kaldı" ya da "değerlendirilemedi" yoksa KİLİTLENİR (uyarılar kabul edilerek).
Kilit bir tasarım onayıdır: kilitli gate'in parametresi ancak kilidi açılarak değişir. Kilit açılınca artık
kullanılabilir olmayan kilitli gate'ler de açılır (``settle``). Kurallar Gate VD ``gateEngine`` ile aynı.

Gate tanımları ve gate → parametre eşlemesi Gate VD ``domain/gates.ts``'ten (FS07C sürümü) alındı; Gate VD
anahtarları içe aktarıcının eşlemesiyle VEP kimliklerine çevrilir. Gate VD'de olmayan VEP parametreleri ``_EXTRA``
ile bir gate'e bağlanır; ortam sabitleri ve test koşulları hiçbir gate'e bağlı değildir.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

__all__ = [
    "DEPARTMENTS",
    "GATES",
    "GI",
    "Gate",
    "available",
    "dependents",
    "gate_of",
    "gate_params",
    "ordered",
    "settle",
]


@dataclass(frozen=True)
class Gate:
    id: str
    dept: str
    name: str
    full: str
    req: tuple[str, ...]
    why: str
    gatevd_keys: tuple[str, ...]


DEPARTMENTS: tuple[tuple[str, str], ...] = (
    ("VD", "Araç dinamiği"),
    ("S", "Şasi"),
    ("A", "Aero"),
    ("P", "Güç aktarma"),
)

GATES: tuple[Gate, ...] = (
    Gate(
        id="V0",
        dept="VD",
        name="Hedefler",
        full="Araç hedefleri",
        req=(),
        why="Aracın ne yapması gerektiğini sayıya dök. Diğer tüm departmanlar bu hedeflere göre değerlendirilir; VD hedefi ancak son çare olarak gevşetilir.",
        gatevd_keys=("ayT", "Kmin", "Kmax", "mgMin", "mgMax", "hp", "Rsk", "VT", "accT"),
    ),
    Gate(
        id="V1",
        dept="VD",
        name="Paket",
        full="Paket ve kütle hedefi",
        req=(),
        why="Dingil, izler, yerden yükseklik ve diğer departmanların tutturması gereken kütle, ağırlık dağılımı ve CG yüksekliği hedefleri.",
        gatevd_keys=("L", "tf", "tr", "m", "wfd", "h", "muf", "mur", "rh"),
    ),
    Gate(
        id="V2",
        dept="VD",
        name="Lastik",
        full="Lastik modeli",
        req=(),
        why="Yüke duyarlı sürtünme ve viraj katılığı: denge, aero izin aralıkları ve çekiş sınırlı ivmelenme buradan beslenir.",
        gatevd_keys=("mu0", "Fz0", "kmu", "ccf", "ccr", "cd", "kt", "rl", "pt", "tmod"),
    ),
    Gate(
        id="V3",
        dept="VD",
        name="Denge",
        full="Kararlı-durum denge",
        req=(),
        why="Lineer understeer gradyanı K ve limitte hangi aksın önce doyduğu. Ana karar: hedef ön yanal yük transferi payı (LLTD).",
        gatevd_keys=("lltd", "cf", "cr"),
    ),
    Gate(
        id="V4",
        dept="VD",
        name="Kinematik",
        full="Süspansiyon kinematiği",
        req=(),
        why="Roll center yükseklikleri yük transferini geometrik ve elastik kısımlara böler; kamber kazancı yalpada lastiği yere dik tutar.",
        gatevd_keys=("rcf", "rcr", "gnf", "gnr", "cbf", "cbr"),
    ),
    Gate(
        id="V5",
        dept="VD",
        name="Yay & ARB",
        full="Sürüş ve yalpa katılıkları",
        req=(),
        why="Sürüş frekanslarından yaylar, hedef yalpa gradyanından toplam yalpa katılığı, LLTD hedefinden viraj demirleri. Aero sıkışması ve şasi burulma ihtiyacı buradan türetilir.",
        gatevd_keys=("ff", "fr", "mrf", "mrr", "rg", "z"),
    ),
    Gate(
        id="V6",
        dept="VD",
        name="Direksiyon",
        full="Direksiyon geometrisi",
        req=(),
        why="Direksiyon hedefleri: Ackermann yüzdesi, azami kilit açısı ve direksiyon oranı; dönüş çapı ve sürücü ergonomisiyle kontrol edilir. Bu hedefleri gerçekleştiren kremayer–rot–kol bağlantısı V8'de tasarlanır.",
        gatevd_keys=("ack", "dimax", "sr", "ovh", "wv"),
    ),
    Gate(
        id="V7",
        dept="VD",
        name="Teker içi",
        full="Teker içi geometri (direksiyon ekseni)",
        req=(),
        why="Direksiyon ekseninin (kingpin) tekerlek içindeki konumu: kingpin eğimi, caster, spindle uzunluğu ve yan görünüş ofseti. Scrub yarıçapı ve mekanik iz bunlardan türetilir; direksiyon eforu, kopma hissi, direksiyonla kamber değişimi ve fren tepmesi buradan gelir. Jant iç yarıçapı, şasi departmanının fren kaliperi için paket sınırıdır.",
        gatevd_keys=("kpi", "cas", "sl", "ko", "tp0", "rimr"),
    ),
    Gate(
        id="V8",
        dept="VD",
        name="Dir. kinematiği",
        full="Direksiyon kinematiği ve eforu",
        req=(),
        why="Kremayer–rot–direksiyon kolu bağlantısı V6 hedeflerini (Ackermann, kilit açısı, oran) gerçekleştirmeli. Bağlantı üstten görünüşte tam olarak çözülür; simit torku, teker içi geometrideki momentlerden (Gillespie 8.4–8.7) ve gerçekleşen direksiyon oranlarından hesaplanır.",
        gatevd_keys=("cfac", "arm", "armb", "rx", "ry", "rtr", "etas", "Tsw"),
    ),
    Gate(
        id="V9",
        dept="VD",
        name="Süspansiyon noktaları",
        full="Ön süspansiyon noktaları: 3B kinematik ve yükler",
        req=(),
        why="Sol ön köşenin çift salıncak bağlantı noktaları (x ileri, y sola, z yerden; araç statik yükte). Uygulama süspansiyonu üç boyutta çözer: bump steer ve roll steer, kamber kazancı, roll center, direksiyon ekseni (KPI, caster, spindle, ofset) ve direksiyon kolu. Bunlar V4, V7 ve V8 hedefleriyle karşılaştırılır. Altı çubuğun (dört salıncak kolu, rot, pushrod) eksenel kuvvetleri ve rotil yükleri viraj, fren ve tümsek durumları için hesaplanır.",
        gatevd_keys=(
            "a1x",
            "a1y",
            "a1z",
            "a2x",
            "a2y",
            "a2z",
            "a3x",
            "a3y",
            "a3z",
            "b1x",
            "b1y",
            "b1z",
            "b2x",
            "b2y",
            "b2z",
            "b3x",
            "b3y",
            "b3z",
            "t1x",
            "t1y",
            "t1z",
            "t2x",
            "t2y",
            "t2z",
            "p1x",
            "p1y",
            "p1z",
            "p2x",
            "p2y",
            "p2z",
        ),
    ),
    Gate(
        id="S1",
        dept="S",
        name="Kütle yerleşimi",
        full="Şasi: kütle yerleşimi",
        req=("V1",),
        why="Şasi, sürücü ve diğer sistemlerin kütle ve konumları. Aero ve powertrain kütleleriyle toplanıp VD'nin kütle, ağırlık dağılımı ve CG hedefleriyle karşılaştırılır. x ön akstan geriye, z yerden ölçülür.",
        gatevd_keys=("mF", "xF", "zF", "mD", "xD", "zD", "mM", "xM", "zM"),
    ),
    Gate(
        id="S2",
        dept="S",
        name="Burulma",
        full="Şasi: burulma katılığı",
        req=("V5",),
        why="Şasi ön ve arka süspansiyon arasında seri bir yaydır. Yeterince katı değilse VD'nin ARB ile kurduğu LLTD gerçekte kaymaz. Gereken en düşük katılık VD yalpa katılıklarından türetilir.",
        gatevd_keys=("kc",),
    ),
    Gate(
        id="S3",
        dept="S",
        name="Fren",
        full="Şasi: fren sistemi",
        req=("V2", "V7"),
        why="Pedal, ana merkez, kaliper ve disk seçimi. İdeal fren dağılımı ve ulaşılabilir azami yavaşlama VD'nin lastik, ağırlık dağılımı ve CG hedeflerinden türetilir: önce ön aks kilitlenmeli, FS fren testinde dört tekerlek de kilitlenmeli.",
        gatevd_keys=(
            "pr",
            "bb",
            "mcf",
            "mcr",
            "acf",
            "acr",
            "rdf",
            "rdr",
            "mup",
            "Fpd",
            "rcal",
            "bbLo",
            "bbHi",
            "mwet",
            "mcs",
            "pclr",
            "hcomp",
            "mdf",
            "mdr",
            "cdisc",
        ),
    ),
    Gate(
        id="A1",
        dept="A",
        name="Downforce & denge",
        full="Aero: downforce ve denge",
        req=("V5",),
        why="VD hedeflerinin tutması için CL·A ve aero dengesine izin aralığı verilir: skidpad hedefi, yüksek hızda K bandı, limit dengesi ve yerden yükseklik.",
        gatevd_keys=("cla", "ab"),
    ),
    Gate(
        id="A2",
        dept="A",
        name="Sürükleme & paket",
        full="Aero: sürükleme ve paket",
        req=("V1",),
        why="CD·A azami hızı powertrain gücüyle birlikte belirler. Aero paketinin kütlesi ve konumu araç CG'sine girer.",
        gatevd_keys=("cda", "mA", "xA", "zA"),
    ),
    Gate(
        id="P1",
        dept="P",
        name="Motor",
        full="Powertrain: motor (CV)",
        req=("V0",),
        why="FS07C içten yanmalı: tork eğrisi, devir sınırı ve FS hava giriş restriktörü. Restriktörün boğulmuş akışı motorun ulaşabileceği gücü sınırlar.",
        gatevd_keys=("cc", "rs", "Ppk", "nP", "Tpk", "nT", "nmax", "nl", "Ie"),
    ),
    Gate(
        id="P2",
        dept="P",
        name="Şanzıman",
        full="Powertrain: şanzıman ve son aktarma",
        req=("V2", "P1"),
        why="Primer, vites oranları ve zincir/son aktarma oranı 75 m ivmelenmeyi ve azami hızı belirler. Çekiş sınırı VD'nin ağırlık dağılımı, CG yüksekliği ve lastik μ'sünden gelir (arkadan itiş). Kullanmadığın vitesi 0 yap.",
        gatevd_keys=("prim", "g1", "g2", "g3", "g4", "g5", "g6", "fd", "eta", "tsh"),
    ),
    Gate(
        id="P3",
        dept="P",
        name="Kütle & yakıt",
        full="Powertrain: kütle ve yakıt",
        req=("V1",),
        why="Motor, şanzıman, egzoz, soğutma ve yakıt sisteminin kütlesi ve konumu araç CG'sine girer. Endurance yakıt ihtiyacı kaba bir çevrim katsayısı ve özgül yakıt tüketimiyle tahmin edilir; kendi verinle kalibre et.",
        gatevd_keys=("mP", "xP", "zP", "tank", "vavg", "kcyc", "bsfc"),
    ),
)
GI: dict[str, Gate] = {g.id: g for g in GATES}

# Gate VD'de olmayan VEP parametreleri (Gate VD'de kod içi sabit ya da VEP eklentisi).
_EXTRA: dict[str, str] = {
    "tire.model_file": "V2",  # Gate VD 'tmod' (lastik modeli seçimi) yerine .tir dosyası
    "tire.rolling_resistance_coefficient": "V2",
    "powertrain.torque_curve_low_speed": "P1",
    "powertrain.torque_curve_low_fraction": "P1",
    "powertrain.torque_curve_overrev_fraction": "P1",
    "powertrain.restrictor_discharge_coefficient": "P1",
    "powertrain.air_fuel_ratio": "P1",
    "powertrain.thermal_efficiency": "P1",
    "powertrain.wheel_driveline_inertia": "P2",
    "fuel.lower_heating_value": "P3",
    "fuel.density": "P3",
    **{
        f"hardpoints.rear_{k}": "V9"
        for k in (
            "lower_front_pivot",
            "lower_rear_pivot",
            "lower_ball_joint",
            "upper_front_pivot",
            "upper_rear_pivot",
            "upper_ball_joint",
            "toe_link_inner",
            "toe_link_outer",
            "pushrod_inner",
            "pushrod_outer",
        )
    },
    **{
        f"hardpoints.{ax}_{k}": "V9"
        for ax in ("front", "rear")
        for k in ("rocker_pivot", "rocker_axis_point", "damper_rocker", "damper_chassis", "pushrod_mount")
    },
}


def _param_gate() -> dict[str, str]:
    from .project.importers.gatevd import _MAP, _VEC

    out: dict[str, str] = {}
    for g in GATES:
        for k in g.gatevd_keys:
            if k in _MAP:
                out.setdefault(_MAP[k][0], g.id)
            elif k[:-1] in _VEC and k[-1] in "xyz":
                out.setdefault(_VEC[k[:-1]], g.id)
    for pid, gid in _EXTRA.items():
        out.setdefault(pid, gid)
    return out


_PG: dict[str, str] | None = None


def gate_of(param_id: str) -> str | None:
    """Parametrenin gate'i; ortam sabitleri ve test koşulları için None."""
    global _PG
    if _PG is None:
        _PG = _param_gate()
    return _PG.get(param_id)


def gate_params(gate_id: str) -> list[str]:
    gate_of("")
    assert _PG is not None
    return [p for p, g in _PG.items() if g == gate_id]


def _dept_gates(dept: str) -> list[Gate]:
    return [g for g in GATES if g.dept == dept]


def available(locked: Iterable[str], gate_id: str) -> bool:
    """Departmanındaki önceki gate'ler ve ``req`` listesi kilitliyse kullanılabilir."""
    lk = set(locked)
    g = GI[gate_id]
    for x in _dept_gates(g.dept):
        if x.id == gate_id:
            break
        if x.id not in lk:
            return False
    return all(r in lk for r in g.req)


def settle(locked: Iterable[str]) -> set[str]:
    """Artık kullanılabilir olmayan kilitli gate'leri, değişiklik kalmayana kadar açar."""
    lk = set(locked)
    changed = True
    while changed:
        changed = False
        for g in GATES:
            if g.id in lk and not available(lk, g.id):
                lk.discard(g.id)
                changed = True
    return lk


def dependents(locked: Iterable[str], gate_id: str) -> list[str]:
    """``gate_id`` açılırsa onunla birlikte açılacak kilitli gate'ler (kendisi hariç, gate sırasıyla)."""
    lk = set(locked)
    after = settle(lk - {gate_id})
    return [g.id for g in GATES if g.id in lk and g.id != gate_id and g.id not in after]


def ordered(ids: Iterable[str]) -> list[str]:
    s = set(ids)
    return [g.id for g in GATES if g.id in s]
