"""Mekanizma tanımı: parçalar, noktalar, jointler, sürücüler, ölçümler (K-023).

Tanım saklanabilir (JSON) ve sert nokta parametrelerine kimlikle bağlanır: nokta koordinatları her çözümde parametre
değerlerinden okunur, böylece sert nokta değişince mekanizma kendiliğinden güncellenir.

Tüm koordinatlar taşıt ekseninde ve SI (m): x ileri, y sola, z yukarı.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

JointType = Literal["spherical", "revolute", "universal", "cylindrical", "translational", "fixed", "link"]

#: Her joint tipinin kaldırdığı serbestlik (kısıt denklemi sayısı)
JOINT_EQUATIONS: dict[str, int] = {
    "spherical": 3,
    "revolute": 5,
    "universal": 4,
    "cylindrical": 4,
    "translational": 5,
    "fixed": 6,
    "link": 1,
}

#: Joint tipinin Türkçe adı
JOINT_NAMES: dict[str, str] = {
    "spherical": "Küresel",
    "revolute": "Döner",
    "universal": "Kardan",
    "cylindrical": "Silindirik",
    "translational": "Kayar",
    "fixed": "Sabit",
    "link": "Bağlantı çubuğu",
}

#: Eksen isteyen tipler
NEEDS_AXIS = {"revolute", "universal", "cylindrical", "translational", "fixed"}


WheelPoint = Literal["front_center", "front_spin", "front_contact", "rear_center", "rear_spin", "rear_contact"]


class Point(BaseModel):
    """Mekanizma noktası. Koordinat kaynaklarından tam olarak biri:

    - ``param``: sert nokta parametresi (vector3); parametre değişince nokta da değişir.
    - ``xyz``: sabit koordinat (m).
    - ``offset_from`` + ``offset``: başka bir noktaya eklenen vektör (ör. kremayer ekseni için yön noktası).
    - ``wheel``: köşe geometrisinden türetilen teker merkezi, dönme ekseni noktası ya da temas noktası (statik
      kamber, iz, yüklü yarıçap; ön/arka köşe çözücüsüyle aynı tanım).
    """

    id: str
    name: str
    param: str | None = Field(None, description="Sert nokta parametre kimliği (vector3)")
    xyz: tuple[float, float, float] | None = Field(None, description="Sabit koordinat (m)")
    offset_from: str | None = None
    offset: tuple[float, float, float] | None = None
    wheel: WheelPoint | None = None
    note: str = ""

    @model_validator(mode="after")
    def _one_source(self) -> Point:
        n = sum(x is not None for x in (self.param, self.xyz, self.offset_from, self.wheel))
        if n != 1 or ((self.offset_from is None) != (self.offset is None)):
            raise ValueError(f"Nokta {self.id}: tek bir kaynak gerekli: param, xyz, offset_from+offset ya da wheel")
        return self


class Part(BaseModel):
    id: str
    name: str
    ground: bool = Field(False, description="Şasi (sabit gövde); mekanizmada tam olarak bir tane")


StiffSource = Literal["measured", "calculated", "estimated", "design_target", "imported", "placeholder"]


class Stiffness(BaseModel):
    """Esneklik analizinde jointi, çubuğu ya da yayı esnek yapan sertlikler (SI) ve kaynağı (K-025).

    Eksenli jointlerde ``axial`` eksen boyunca, ``radial`` eksene dik öteleme; ``torsional`` eksen etrafında,
    ``conical`` eksene dik dönme. Eksensiz (küresel) jointte ``radial`` her yönde öteleme sertliğidir. Bağlantı
    çubuğu ve yayda yalnız ``axial`` kullanılır. Verilmeyen bileşen o yönde serbesttir.
    """

    radial: float | None = Field(None, gt=0, description="N/m")
    axial: float | None = Field(None, gt=0, description="N/m")
    conical: float | None = Field(None, gt=0, description="N·m/rad")
    torsional: float | None = Field(None, gt=0, description="N·m/rad")
    source: StiffSource = "placeholder"
    note: str = ""
    axial_ref: str | None = Field(
        None,
        description="Eksenel sertliğin alındığı VEP çıktısı (roll_stiffness.spring_rate_front gibi), analizde okunur",
    )


class Joint(BaseModel):
    """İki parça arası joint. ``point`` jointin yeri; link için ``point`` i parçasında, ``point_j`` j parçasında.

    Eksen iki nokta kimliğiyle verilir (``axis[0]`` → ``axis[1]`` yönü). Kardan: ``axis`` i parçasındaki, ``axis_j``
    j parçasındaki çapraz mil (ikisi dik olmalı). Sabit joint ekseni yalnız yönelim için kullanılır.
    """

    id: str
    name: str
    type: JointType
    part_i: str
    part_j: str
    point: str
    point_j: str | None = None
    axis: tuple[str, str] | None = None
    axis_j: tuple[str, str] | None = None
    stiffness: Stiffness | None = Field(
        None, description="Esneklik analizinde rijit kısıt yerine bu sertliklerle esnek eleman (K-025)"
    )


class Driver(BaseModel):
    """Sürücü: bir serbestliği belirlenen değere getirir. Analizde ``start…stop`` aralığında süpürülür.

    - ``point_coord``: ``part`` üzerindeki ``point``in ``axis`` (x, y, z) koordinatının statik konuma göre değişimi.
    - ``joint_slide``: kayar ya da silindirik ``joint``in eksen boyunca yer değiştirmesi.
    """

    id: str
    name: str
    kind: Literal["point_coord", "joint_slide"]
    part: str | None = None
    point: str | None = None
    axis: Literal["x", "y", "z"] = "z"
    joint: str | None = None
    start: float = -0.03
    stop: float = 0.03
    step: float = 0.005


class Spring(BaseModel):
    """Yay elemanı (ör. yay-damper): iki parça arasında eksenel kuvvet taşır.

    Kinematikte kısıt değildir (mekanizma serbestçe hareket eder, boyu ölçülür). Yük çözümünde o konumdaki boyunda
    rijit kabul edilir ve tekerlek yolu sürücüsünün yerini alır; kuvveti yükü taşıyan yay kuvvetidir (K-024).
    """

    id: str
    name: str
    part_i: str
    point_i: str
    part_j: str
    point_j: str
    stiffness: Stiffness | None = Field(None, description="axial: yay sertliği (N/m), esneklik analizinde")


class Wheel(BaseModel):
    """Tekerin bağlı olduğu parça, merkezi ve dönme ekseni (merkez → eksen noktası, sola doğru)."""

    part: str
    center: str
    spin_axis_point: str


class Measure(BaseModel):
    """Çıktı: iki nokta arası mesafe (ör. yay-damper boyu) ya da bir noktanın konumu."""

    id: str
    name: str
    kind: Literal["distance", "position"]
    part_i: str
    point_i: str
    part_j: str | None = None
    point_j: str | None = None


class Mechanism(BaseModel):
    schema_: Literal["vep.mechanism/1"] = Field("vep.mechanism/1", alias="schema")
    id: str
    name: str
    description: str = ""
    points: list[Point]
    parts: list[Part]
    joints: list[Joint]
    drivers: list[Driver] = Field(default_factory=list)
    wheel: Wheel | None = None
    measures: list[Measure] = Field(default_factory=list)
    springs: list[Spring] = Field(default_factory=list)

    model_config = {"populate_by_name": True}

    def check(self) -> list[str]:
        """Yapısal hatalar (boş liste = tutarlı). Çözücü çalışmadan önce çağrılır."""
        errs: list[str] = []
        pids = {p.id for p in self.points}
        parts = {p.id for p in self.parts}
        for kind, ids in (("Nokta", [p.id for p in self.points]), ("Parça", [p.id for p in self.parts])):
            dup = {i for i in ids if ids.count(i) > 1}
            if dup:
                errs.append(f"{kind} kimliği tekrarlanıyor: {', '.join(sorted(dup))}")
        jids = [j.id for j in self.joints]
        if len(set(jids)) != len(jids):
            errs.append("Joint kimliği tekrarlanıyor")
        if sum(p.ground for p in self.parts) != 1:
            errs.append("Tam olarak bir parça şasi (ground) olmalı")

        for q in self.points:
            if q.offset_from is not None and q.offset_from not in pids:
                errs.append(f"Nokta {q.id}: bilinmeyen taban nokta {q.offset_from}")

        def pt(owner: str, p: str | None) -> None:
            if p is not None and p not in pids:
                errs.append(f"{owner}: bilinmeyen nokta {p}")

        for j in self.joints:
            o = f"Joint {j.id}"
            for p in (j.part_i, j.part_j):
                if p not in parts:
                    errs.append(f"{o}: bilinmeyen parça {p}")
            if j.part_i == j.part_j:
                errs.append(f"{o}: bir parça kendisine bağlanamaz")
            pt(o, j.point)
            if j.type == "link":
                if j.point_j is None:
                    errs.append(f"{o}: bağlantı çubuğu için j parçasındaki nokta (point_j) gerekli")
                pt(o, j.point_j)
            if j.type in NEEDS_AXIS:
                if j.axis is None:
                    errs.append(f"{o}: {JOINT_NAMES[j.type]} joint için eksen gerekli")
                else:
                    pt(o, j.axis[0])
                    pt(o, j.axis[1])
            if j.type == "universal":
                if j.axis_j is None:
                    errs.append(f"{o}: kardan için j parçasındaki eksen (axis_j) gerekli")
                else:
                    pt(o, j.axis_j[0])
                    pt(o, j.axis_j[1])
        jmap = {j.id: j for j in self.joints}
        for d in self.drivers:
            o = f"Sürücü {d.id}"
            if d.kind == "point_coord":
                if d.part not in parts:
                    errs.append(f"{o}: bilinmeyen parça {d.part}")
                pt(o, d.point)
                if d.point is None:
                    errs.append(f"{o}: nokta gerekli")
            else:
                jj = jmap.get(d.joint or "")
                if jj is None or jj.type not in ("translational", "cylindrical"):
                    errs.append(f"{o}: kayar ya da silindirik bir joint gerekli")
            if d.step <= 0 or d.stop < d.start:
                errs.append(f"{o}: aralık geçersiz (başlangıç ≤ bitiş, adım > 0)")
        if self.wheel:
            if self.wheel.part not in parts:
                errs.append(f"Teker: bilinmeyen parça {self.wheel.part}")
            pt("Teker", self.wheel.center)
            pt("Teker", self.wheel.spin_axis_point)
        for j in self.joints:
            st = j.stiffness
            if st is None:
                continue
            o = f"Joint {j.id} sertliği"
            if j.type == "link" and (
                st.axial is None or any(v is not None for v in (st.radial, st.conical, st.torsional))
            ):
                errs.append(f"{o}: bağlantı çubuğunda yalnız eksenel sertlik (axial) verilir")
            if j.type == "spherical" and (
                st.radial is None or any(v is not None for v in (st.axial, st.conical, st.torsional))
            ):
                errs.append(f"{o}: küresel jointte yalnız radyal (her yönde) sertlik verilir")
            if j.type != "link" and all(v is None for v in (st.radial, st.axial, st.conical, st.torsional)):
                errs.append(f"{o}: en az bir bileşen gerekli")
        sids = [x.id for x in self.springs]
        if len(set(sids)) != len(sids) or set(sids) & set(jids):
            errs.append("Yay kimliği tekrarlanıyor ya da bir joint kimliğiyle aynı")
        for sp in self.springs:
            o = f"Yay {sp.id}"
            for sp_part in (sp.part_i, sp.part_j):
                if sp_part not in parts:
                    errs.append(f"{o}: bilinmeyen parça {sp_part}")
            if sp.part_i == sp.part_j:
                errs.append(f"{o}: iki ucu aynı parçada")
            pt(o, sp.point_i)
            pt(o, sp.point_j)
        for m in self.measures:
            o = f"Ölçüm {m.id}"
            for pp in (m.part_i, m.part_j):
                if pp is not None and pp not in parts:
                    errs.append(f"{o}: bilinmeyen parça {pp}")
            pt(o, m.point_i)
            pt(o, m.point_j)
            if m.kind == "distance" and (m.part_j is None or m.point_j is None):
                errs.append(f"{o}: mesafe için ikinci parça ve nokta gerekli")
        return errs
