"""K-025: esneklik analizi (burç, çubuk, yay esnemesi)."""

import math

import pytest

from vep_core.mbs import Joint, Measure, Mechanism, Part, Point, Spring, Stiffness, System
from vep_core.mbs.compliance import compliance
from vep_core.mbs.template import corner_template, resolve_coords, with_placeholder_stiffness
from vep_core.project import ProjectSession
from vep_core.project.placeholders import load_placeholders

ROCK = load_placeholders("fs07c_rockers")["values"]


def P(i: str, x: float, y: float, z: float) -> Point:
    return Point(id=i, name=i, xyz=(x, y, z))


def _pos(res, part: str, pt: str) -> list[float]:  # type: ignore[no-untyped-def]
    return res[part][pt]


def test_lever_on_spring() -> None:
    """Rijit mafsallı kaldıraç, 0,1 m'de yay (k), uçta (0,3 m) F: yay T = 3F, uç sehimi 9F/k (küçük açı)."""
    k, F = 1.0e6, -100.0
    m = Mechanism(
        id="lev",
        name="kaldıraç",
        points=[P("O", 0, 0, 0), P("Oy", 0, 0.1, 0), P("S", 0.1, 0, 0), P("G", 0.1, 0, -0.2), P("T", 0.3, 0, 0)],
        parts=[Part(id="g", name="şasi", ground=True), Part(id="lev", name="kaldıraç")],
        joints=[Joint(id="pin", name="mafsal", type="revolute", part_i="lev", part_j="g", point="O", axis=("O", "Oy"))],
        springs=[
            Spring(id="k", name="yay", part_i="lev", point_i="S", part_j="g", point_j="G", stiffness=Stiffness(axial=k))
        ],
        measures=[Measure(id="tip", name="uç", kind="position", part_i="lev", point_i="T")],
    )
    sys = System(m, {p.id: p.xyz for p in m.points})  # type: ignore[misc]
    r = compliance(sys, {}, [("lev", "T", (0.0, 0.0, F))], [])
    el = {e["id"]: e for e in r.elements}
    assert el["k"]["axial"] == pytest.approx(3 * F, rel=1e-3)
    dz = r.deflected["measures"]["tip"][2] - r.rigid["measures"]["tip"][2]
    assert dz == pytest.approx(9 * F / k, rel=1e-3)


def test_elastic_revolute_translation_and_conical() -> None:
    """Esnek döner mafsal (eksen y): radyal ve eksenel öteleme F/k; kuvvet çifti → konik dönme θ = M/k_c."""
    kr, ka, kc = 2.0e6, 1.0e6, 5.0e3
    m = Mechanism(
        id="bush",
        name="burç",
        points=[P("O", 0, 0, 0), P("Oy", 0, 0.1, 0), P("A", 0, 0.1, 0), P("B", 0, -0.1, 0)],
        parts=[Part(id="g", name="şasi", ground=True), Part(id="b", name="gövde")],
        joints=[
            Joint(
                id="j",
                name="burç",
                type="revolute",
                part_i="b",
                part_j="g",
                point="O",
                axis=("O", "Oy"),
                stiffness=Stiffness(radial=kr, axial=ka, conical=kc),
            )
        ],
        measures=[
            Measure(id="o", name="O", kind="position", part_i="b", point_i="O"),
            Measure(id="a", name="A", kind="position", part_i="b", point_i="A"),
        ],
    )
    sys = System(m, {p.id: p.xyz for p in m.points})  # type: ignore[misc]
    r = compliance(sys, {}, [("b", "O", (100.0, 50.0, 200.0))], [])
    o = r.deflected["measures"]["o"]
    assert o[0] == pytest.approx(100 / kr, rel=1e-6) and o[2] == pytest.approx(200 / kr, rel=1e-6)
    assert o[1] == pytest.approx(50 / ka, rel=1e-6)
    Fc = 10.0
    r2 = compliance(sys, {}, [("b", "A", (Fc, 0.0, 0.0)), ("b", "B", (-Fc, 0.0, 0.0))], [])
    th = -0.2 * Fc / kc  # z etrafında moment −0,2F
    ax = r2.deflected["measures"]["a"][0]
    assert ax == pytest.approx(-0.1 * math.sin(th), rel=1e-3)


def _fs07c(fs07c: ProjectSession, scale: float = 1.0) -> tuple[System, list[str]]:
    v: dict[str, object] = {
        k: (list(p.value) if isinstance(p.value, tuple) else p.value) for k, p in fs07c.resolve().items()
    }
    v.update(ROCK)
    v["hardpoints.front_pushrod_mount"] = "lower_arm"
    m = corner_template("front", v)
    c = resolve_coords(m, v)
    m = with_placeholder_stiffness(m, c, 30000.0)
    if scale != 1.0:
        js = [
            j.model_copy(
                update={
                    "stiffness": j.stiffness.model_copy(
                        update={
                            k: (getattr(j.stiffness, k) * scale if getattr(j.stiffness, k) else None)
                            for k in ("radial", "axial", "conical", "torsional")
                        }
                    )
                    if j.stiffness
                    else None
                }
            )
            for j in m.joints
        ]
        m = m.model_copy(update={"joints": js})
    return System(m, c), ["wheel_travel", "rack_travel"]


def _dtoe(fs07c: ProjectSession, F: tuple[float, float, float], scale: float = 1.0) -> dict[str, object]:
    sys, held = _fs07c(fs07c, scale)
    r = compliance(sys, {"wheel_travel": 0.0, "rack_travel": 0.0}, [("upright", "contact_patch", F)], held)
    return r.as_dict()


def test_fs07c_compliance_is_linear_and_scales_with_stiffness(fs07c: ProjectSession) -> None:
    F = (0.0, -1500.0, 0.0)  # sağa viraj, dış teker: yerden içe yanal kuvvet
    a = _dtoe(fs07c, F)["wheel_delta"]
    b = _dtoe(fs07c, (0.0, -3000.0, 0.0))["wheel_delta"]
    c = _dtoe(fs07c, F, scale=2.0)["wheel_delta"]
    assert abs(a["toe"]) > 1e-6 and abs(a["camber"]) > 1e-6  # type: ignore[index]
    assert b["toe"] == pytest.approx(2 * a["toe"], rel=0.02)  # type: ignore[index]
    assert b["camber"] == pytest.approx(2 * a["camber"], rel=0.02)  # type: ignore[index]
    assert c["toe"] == pytest.approx(a["toe"] / 2, rel=0.02)  # type: ignore[index]
    # teker merkezi kriko ile tutuluyor: düşey yer değiştirme yok
    assert abs(a["center"][2]) < 1e-9  # type: ignore[index]
    stiff = _dtoe(fs07c, F, scale=1e5)["wheel_delta"]
    assert abs(stiff["toe"]) < abs(a["toe"]) * 1e-4  # type: ignore[index]


def test_calculated_spring_rate_follows_current_output(fs07c: ProjectSession) -> None:
    """K-026: hesaplanan yay sertliği (axial_ref) kayıtlı sayıyla değil güncel çıktıyla kullanılır."""
    from vep_core.mbs import views as mv
    from vep_core.project.placeholders import fill_placeholders

    fill_placeholders(fs07c, "fs07c_rockers", "test", unlock=True)
    m = mv.stiffness_placeholders(fs07c, "front")
    damper = next(x for x in m["springs"] if x["id"] == "damper")
    st = damper["stiffness"]
    assert st["axial_ref"] == "roll_stiffness.spring_rate_front" and st["source"] == "calculated"
    current = st["axial"]
    st["axial"] = current * 0.5  # eskimiş kayıt
    r_old = mv.mechanism_compliance(fs07c, "front", "cornering", draft=m)
    assert any("güncel roll_stiffness.spring_rate_front" in x for x in r_old["messages"])
    st["axial"] = current
    r_new = mv.mechanism_compliance(fs07c, "front", "cornering", draft=m)
    assert not any("spring_rate_front" in x for x in r_new["messages"])
    assert r_old["wheel_delta"]["toe"] == pytest.approx(r_new["wheel_delta"]["toe"], rel=1e-9)
    # elle girilen değer (ref yok) olduğu gibi kullanılır
    st["axial"], st["axial_ref"] = current * 0.5, None
    r_manual = mv.mechanism_compliance(fs07c, "front", "cornering", draft=m)
    assert r_manual["wheel_delta"]["toe"] != pytest.approx(r_new["wheel_delta"]["toe"], rel=1e-3)


def test_template_drift_reports_mount_change() -> None:
    """K-026: pushrod bağlantısı değişince kayıtlı tanım şablondan sapar ve bu raporlanır."""
    from vep_core.mbs.views import template_drift

    up = corner_template("front", {**ROCK, "hardpoints.front_pushrod_mount": "upright"})
    arm = corner_template("front", {**ROCK, "hardpoints.front_pushrod_mount": "lower_arm"})
    assert template_drift(up, up) == []
    d = template_drift(up, arm)
    assert d and all("pushrod" in x.lower() for x in d), d
