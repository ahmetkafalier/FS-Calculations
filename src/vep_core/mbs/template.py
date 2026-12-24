"""Sert noktalardan köşe mekanizması şablonu ve nokta koordinatlarının çözümü (K-023).

Şablon, mevcut köşe çözücüsünün (``modules.kinematics._Corner``) ve rocker'ın (``modules.rocker``) birebir joint
karşılığıdır; eşdeğerlik testle denetlenir. Kullanıcı şablonu kaydedip joint tiplerini, bağlantıları ve parçaları
değiştirebilir.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from ..modules.kinematics import CORNER_POINTS, HARDPOINTS, REAR_HARDPOINTS, _corner, _rear_corner, pushrod_mount
from ..modules.rocker import ROCKER_POINTS
from .model import Driver, Joint, Measure, Mechanism, Part, Point, Spring, Stiffness, Wheel
from .solver import MechanismError

AXLE_NAME = {"front": "Ön", "rear": "Arka"}

#: Şablondaki noktaların Türkçe adları (köşe noktası adlarıyla)
POINT_NAMES = {
    "lower_front_pivot": "Alt salıncak ön iç mafsal",
    "lower_rear_pivot": "Alt salıncak arka iç mafsal",
    "lower_ball_joint": "Alt rotil",
    "upper_front_pivot": "Üst salıncak ön iç mafsal",
    "upper_rear_pivot": "Üst salıncak arka iç mafsal",
    "upper_ball_joint": "Üst rotil",
    "tie_rod_inner": "Rot iç ucu",
    "tie_rod_outer": "Rot dış ucu",
    "pushrod_inner": "Pushrod iç ucu (rocker)",
    "pushrod_outer": "Pushrod dış ucu",
    "rocker_pivot": "Rocker pivotu",
    "rocker_axis_point": "Rocker ekseni noktası",
    "damper_rocker": "Yay-damper rocker ucu",
    "damper_chassis": "Yay-damper şasi ucu",
}

MOUNT_PART = {"upright": "upright", "lower_arm": "lower_arm", "upper_arm": "upper_arm"}


def corner_template(axle: str, values: Mapping[str, Any]) -> Mechanism:
    """Bir köşenin mekanizması: çift salıncak, rot (ön: kremayere; arka: şasiye toe link), pushrod ve rocker.

    Rocker noktaları girilmemişse pushrod ve rocker şablona girmez (köşe yine çözülür). Pushrod dış ucu,
    ``hardpoints.{axle}_pushrod_mount`` parametresindeki parçaya bağlanır (girilmemişse upright, K-022).
    """
    if axle not in AXLE_NAME:
        raise MechanismError(f"Bilinmeyen aks {axle}")
    names = HARDPOINTS if axle == "front" else REAR_HARDPOINTS
    A = AXLE_NAME[axle]
    tie = "Rot" if axle == "front" else "Toe link"
    points = [
        Point(id=g, name=POINT_NAMES[g].replace("Rot", tie), param=f"hardpoints.{n}")
        for g, n in zip(CORNER_POINTS, names, strict=True)
    ]
    points += [
        Point(id="wheel_center", name="Teker merkezi", wheel=f"{axle}_center", note="statik kamber, iz, yüklü yarıçap"),
        Point(id="wheel_spin", name="Teker dönme ekseni noktası", wheel=f"{axle}_spin"),
        Point(id="contact_patch", name="Teker temas noktası", wheel=f"{axle}_contact"),
    ]
    has_rocker = all(f"hardpoints.{axle}_{n}" in values for n in ROCKER_POINTS)
    if has_rocker:
        points += [Point(id=n, name=POINT_NAMES[n], param=f"hardpoints.{axle}_{n}") for n in ROCKER_POINTS]
    parts = [
        Part(id="chassis", name="Şasi", ground=True),
        Part(id="lower_arm", name="Alt salıncak"),
        Part(id="upper_arm", name="Üst salıncak"),
        Part(id="upright", name="Upright"),
    ]
    joints = [
        Joint(
            id="lower_arm_pivot",
            name="Alt salıncak – şasi",
            type="revolute",
            part_i="lower_arm",
            part_j="chassis",
            point="lower_front_pivot",
            axis=("lower_front_pivot", "lower_rear_pivot"),
        ),
        Joint(
            id="upper_arm_pivot",
            name="Üst salıncak – şasi",
            type="revolute",
            part_i="upper_arm",
            part_j="chassis",
            point="upper_front_pivot",
            axis=("upper_front_pivot", "upper_rear_pivot"),
        ),
        Joint(
            id="lower_ball_joint",
            name="Alt rotil",
            type="spherical",
            part_i="upright",
            part_j="lower_arm",
            point="lower_ball_joint",
        ),
        Joint(
            id="upper_ball_joint",
            name="Üst rotil",
            type="spherical",
            part_i="upright",
            part_j="upper_arm",
            point="upper_ball_joint",
        ),
    ]
    drivers = [
        Driver(
            id="wheel_travel",
            name="Tekerlek yolu (teker merkezi z)",
            kind="point_coord",
            part="upright",
            point="wheel_center",
            axis="z",
            start=-0.03,
            stop=0.03,
            step=0.0025,
        )
    ]
    tie_target = "chassis"
    if axle == "front":
        parts.append(Part(id="rack", name="Kremayer"))
        points.append(
            Point(id="rack_axis", name="Kremayer ekseni yönü", offset_from="tie_rod_inner", offset=(0.0, 0.1, 0.0))
        )
        joints.append(
            Joint(
                id="rack_slide",
                name="Kremayer – şasi",
                type="translational",
                part_i="rack",
                part_j="chassis",
                point="tie_rod_inner",
                axis=("tie_rod_inner", "rack_axis"),
            )
        )
        drivers.append(
            Driver(
                id="rack_travel",
                name="Kremayer yolu (+ sola)",
                kind="joint_slide",
                joint="rack_slide",
                start=-0.02,
                stop=0.02,
                step=0.0025,
            )
        )
        tie_target = "rack"
    joints.append(
        Joint(
            id="tie_rod",
            name=tie,
            type="link",
            part_i="upright",
            part_j=tie_target,
            point="tie_rod_outer",
            point_j="tie_rod_inner",
        )
    )
    measures: list[Measure] = []
    mount = pushrod_mount(values, axle)
    springs: list[Spring] = []
    if has_rocker:
        parts.append(Part(id="rocker", name="Rocker"))
        joints += [
            Joint(
                id="rocker_pivot",
                name="Rocker – şasi",
                type="revolute",
                part_i="rocker",
                part_j="chassis",
                point="rocker_pivot",
                axis=("rocker_pivot", "rocker_axis_point"),
            ),
            Joint(
                id="pushrod",
                name="Pushrod",
                type="link",
                part_i=MOUNT_PART[mount],
                part_j="rocker",
                point="pushrod_outer",
                point_j="pushrod_inner",
            ),
        ]
        measures.append(
            Measure(
                id="damper_length",
                name="Yay-damper boyu",
                kind="distance",
                part_i="rocker",
                point_i="damper_rocker",
                part_j="chassis",
                point_j="damper_chassis",
            )
        )
        springs.append(
            Spring(
                id="damper",
                name="Yay-damper",
                part_i="rocker",
                point_i="damper_rocker",
                part_j="chassis",
                point_j="damper_chassis",
            )
        )
    else:
        # rocker yok: pushrod iç ucu şasiye dayanır (yerleşik 6×6 modeli); pushrod yük çözümünde yükü taşır
        springs.append(
            Spring(
                id="pushrod",
                name="Pushrod (şasiye dayalı)",
                part_i=MOUNT_PART[mount],
                point_i="pushrod_outer",
                part_j="chassis",
                point_j="pushrod_inner",
            )
        )
    return Mechanism(
        id=f"{axle}_corner",
        name=f"{A} köşe (çift salıncak{', pushrod, rocker' if has_rocker else ''})",
        description="Sert noktalardan şablon (K-023). Joint tiplerini ve bağlantıları değiştirip kaydedebilirsin.",
        points=points,
        parts=parts,
        joints=joints,
        drivers=drivers,
        wheel=Wheel(part="upright", center="wheel_center", spin_axis_point="wheel_spin"),
        measures=measures,
        springs=springs,
    )


def resolve_coords(mech: Mechanism, values: Mapping[str, Any]) -> dict[str, tuple[float, float, float]]:
    """Noktaların statik koordinatları (m). ``values``: parametre kimliği → SI değer (çözülmüş proje değerleri)."""
    out: dict[str, tuple[float, float, float]] = {}
    corners: dict[str, Any] = {}

    def corner(axle: str) -> Any:
        if axle not in corners:
            try:
                corners[axle] = _corner(values) if axle == "front" else _rear_corner(values)
            except KeyError as e:
                raise MechanismError(f"Teker noktası için {AXLE_NAME[axle].lower()} köşe girdisi eksik: {e}") from e
        return corners[axle]

    pending = list(mech.points)
    for _ in range(len(pending) + 1):
        rest = []
        for p in pending:
            if p.param is not None:
                v = values.get(p.param)
                if v is None:
                    raise MechanismError(f"Nokta {p.id} ({p.name}): {p.param} girilmedi")
                out[p.id] = (float(v[0]), float(v[1]), float(v[2]))
            elif p.xyz is not None:
                out[p.id] = p.xyz
            elif p.wheel is not None:
                axle, what = p.wheel.split("_")
                k = corner(axle)
                W = (k.W0[0] + k.x0, k.W0[1], k.W0[2])
                if what == "center":
                    out[p.id] = W
                elif what == "contact":
                    C = k.contact()
                    out[p.id] = (C[0] + k.x0, C[1], C[2])
                else:
                    out[p.id] = (W[0] + 0.1 * k.S0[0], W[1] + 0.1 * k.S0[1], W[2] + 0.1 * k.S0[2])
            elif p.offset_from in out:
                b, o = out[p.offset_from], p.offset
                assert o is not None
                out[p.id] = (b[0] + o[0], b[1] + o[1], b[2] + o[2])
            else:
                rest.append(p)
        if not rest:
            return out
        pending = rest
    raise MechanismError("Ofsetli noktalar döngüsel: " + ", ".join(p.id for p in pending))


#: Yer tutucu sertliklerin türetilişi (K-025): gerçek değil, ölçüm ya da katalog değeriyle değiştirilmeli
ROD_END_RADIAL = 1.0e7  # N/m, tek rod end + bağlantı kulağı
ROD_END_AXIAL = 5.0e6  # N/m
BALL_JOINT_RADIAL = 2.0e7  # N/m
TUBE_EA = 205e9 * (math.pi / 4) * (0.016**2 - 0.014**2)  # N; Ø16×1 4130 boru
PLACEHOLDER_NOTE = (
    "YER TUTUCU: rod end + kulak 1e7 N/m radyal, 5e6 N/m eksenel (pivotta iki adet; konik = k·s²/2), rotil "
    "2e7 N/m, çubuk Ø16×1 4130 boru EA/L (E = 205 GPa). Ölçüm ya da katalog değeriyle değiştir."
)


def with_placeholder_stiffness(
    mech: Mechanism,
    coords: Mapping[str, tuple[float, float, float]],
    spring_rate: float | None,
    spring_ref: str | None = None,
) -> Mechanism:
    """Şablon kimlikli elemanlara yer tutucu sertlik ekler (var olanlara dokunmaz). ``spring_rate`` (N/m, yayda)
    verilirse yay-damper yay elemanına hesaplanan kaynağıyla yazılır."""

    def dist(a: str, b: str) -> float:
        return math.dist(coords[a], coords[b])

    joints = []
    for j in mech.joints:
        st = j.stiffness
        if st is None:
            if (
                j.type == "revolute"
                and j.axis is not None
                and j.id in ("lower_arm_pivot", "upper_arm_pivot", "rocker_pivot")
            ):
                span = dist(*j.axis) if j.id != "rocker_pivot" else 0.03
                st = Stiffness(
                    radial=2 * ROD_END_RADIAL,
                    axial=2 * ROD_END_AXIAL,
                    conical=ROD_END_RADIAL * span**2 / 2,
                    note=PLACEHOLDER_NOTE
                    + (" Rocker yatağı açıklığı 30 mm varsayıldı." if j.id == "rocker_pivot" else ""),
                )
            elif j.type == "spherical" and j.id in ("lower_ball_joint", "upper_ball_joint"):
                st = Stiffness(radial=BALL_JOINT_RADIAL, note=PLACEHOLDER_NOTE)
            elif j.type == "link" and j.point_j is not None:
                st = Stiffness(axial=TUBE_EA / dist(j.point, j.point_j), note=PLACEHOLDER_NOTE)
        joints.append(j.model_copy(update={"stiffness": st}))
    springs = []
    for sp in mech.springs:
        if sp.stiffness is None and sp.id == "damper" and spring_rate:
            sp = sp.model_copy(
                update={
                    "stiffness": Stiffness(
                        axial=spring_rate,
                        source="calculated",
                        note="VEP roll_stiffness.spring_rate (yayda); her analizde güncel değerden alınır",
                        axial_ref=spring_ref,
                    )
                }
            )
        springs.append(sp)
    return mech.model_copy(update={"joints": joints, "springs": springs})
