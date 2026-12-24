"""K-023: joint çözücüsü; analitik çözümü bilinen mekanizmalar."""

import math

import numpy as np
import pytest

from vep_core.mbs import Driver, Joint, Measure, Mechanism, MechanismError, Part, Point, System, sweep


def P(i: str, x: float, y: float, z: float) -> Point:
    return Point(id=i, name=i, xyz=(x, y, z))


def fourbar(revolute_only: bool = True) -> tuple[Mechanism, dict[str, tuple[float, float, float]]]:
    """xz düzleminde dört çubuk: O (0,0) – A krank – B kol – C (0,4; 0) sabit. Eksenler y yönünde."""
    pts = [
        P("O", 0, 0, 0),
        P("A", 0, 0, 0.1),
        P("B", 0.3, 0, 0.25),
        P("C", 0.4, 0, 0),
        P("Oy", 0, 0.1, 0),
        P("Ay", 0, 0.1, 0.1),
        P("By", 0.3, 0.1, 0.25),
        P("Cy", 0.4, 0.1, 0),
    ]
    mid = "revolute" if revolute_only else "spherical"
    m = Mechanism(
        id="fb",
        name="dört çubuk",
        points=pts,
        parts=[
            Part(id="g", name="şasi", ground=True),
            Part(id="crank", name="krank"),
            Part(id="coupler", name="biyel"),
            Part(id="rocker", name="sarkaç"),
        ],
        joints=[
            Joint(id="j1", name="O", type="revolute", part_i="crank", part_j="g", point="O", axis=("O", "Oy")),
            Joint(id="j2", name="A", type="revolute", part_i="coupler", part_j="crank", point="A", axis=("A", "Ay")),
            Joint(
                id="j3",
                name="B",
                type=mid,
                part_i="coupler",
                part_j="rocker",
                point="B",
                axis=("B", "By") if revolute_only else None,
            ),
            Joint(id="j4", name="C", type="revolute", part_i="rocker", part_j="g", point="C", axis=("C", "Cy")),
        ],
        drivers=[Driver(id="ax", name="A'nın x'i", kind="point_coord", part="crank", point="A", axis="x")],
    )
    return m, {p.id: p.xyz for p in pts}  # type: ignore[misc]


def coords(m: Mechanism) -> dict[str, tuple[float, float, float]]:
    return {p.id: p.xyz for p in m.points}  # type: ignore[misc]


def test_fourbar_matches_closed_form() -> None:
    m, c = fourbar()
    s = System(m, c)
    a = s.analyse()
    # düzlemsel dört çubuk uzayda: Grübler 6·3 − 4·5 = −2, gerçek serbestlik 1, 3 gereksiz kısıt
    assert (a.gruebler, a.dof, a.redundant) == (-2, 1, 3)
    assert any("gereksiz" in x for x in a.messages)
    l1, l2, l3 = 0.1, math.hypot(0.3, 0.15), math.hypot(0.1, 0.25)
    for ax in (-0.06, -0.02, 0.0, 0.03, 0.07):
        assert s.solve({"ax": ax})
        phi = math.asin(ax / l1)  # A = (l1 sin φ, l1 cos φ)
        A = np.array([l1 * math.sin(phi), 0, l1 * math.cos(phi)])
        Cp = np.array([0.4, 0, 0])
        # B: |B − A| = l2, |B − C| = l3, statik dala yakın kesişim
        d = float(np.linalg.norm(Cp - A))
        aa = (l2**2 - l3**2 + d**2) / (2 * d)
        h = math.sqrt(l2**2 - aa**2)
        e = (Cp - A) / d
        n = np.array([-e[2], 0, e[0]])
        cands = [A + aa * e + h * n, A + aa * e - h * n]
        B_exp = min(cands, key=lambda b: float(np.linalg.norm(b - np.array([0.3, 0, 0.25]))))
        assert np.allclose(s.pos("coupler", "B"), B_exp, atol=1e-10)
        assert np.allclose(s.pos("rocker", "B"), B_exp, atol=1e-10)


def test_slider_crank_matches_closed_form() -> None:
    # krank statikte dik (A yukarıda): ölü noktalardan (krank ve biyel aynı doğrultuda) uzak
    pts = [P("O", 0, 0, 0), P("Oy", 0, 0.1, 0), P("A", 0, 0, 0.05), P("S", 0.25, 0, 0), P("Sx", 0.35, 0, 0)]
    m = Mechanism(
        id="sc",
        name="krank-biyel",
        points=pts,
        parts=[
            Part(id="g", name="şasi", ground=True),
            Part(id="crank", name="krank"),
            Part(id="slider", name="piston"),
        ],
        joints=[
            Joint(
                id="rev", name="krank yatağı", type="revolute", part_i="crank", part_j="g", point="O", axis=("O", "Oy")
            ),
            Joint(
                id="tr", name="piston", type="translational", part_i="slider", part_j="g", point="S", axis=("S", "Sx")
            ),
            Joint(id="rod", name="biyel", type="link", part_i="crank", part_j="slider", point="A", point_j="S"),
        ],
        drivers=[Driver(id="s", name="piston yolu", kind="joint_slide", joint="tr", start=-0.08, stop=0.0, step=0.01)],
        measures=[Measure(id="az", name="krank pimi z", kind="position", part_i="crank", point_i="A")],
    )
    s = System(m, coords(m))
    a = s.analyse()
    assert a.dof == 1 and a.redundant == 0 and a.gruebler == 1
    r, L = 0.05, math.hypot(0.25, 0.05)
    xs = [-0.04, -0.02, 0.0, 0.02, 0.04]  # L − r ≤ X ≤ L + r içinde
    res = sweep(s, "s", xs)
    for x, st in zip(xs, res, strict=True):
        assert st is not None
        X = 0.25 + x  # piston konumu
        # r² + X² − 2rX cos θ = L², A = (r cos θ, 0, r sin θ); z > 0 dalı statikten süreklilikle
        cth = (r * r + X * X - L * L) / (2 * r * X)
        A = st["points"]["crank"]["A"]
        assert A[0] == pytest.approx(r * cth, abs=1e-10) and A[2] > 0
        assert math.hypot(A[0], A[2]) == pytest.approx(r, abs=1e-12)
        assert math.dist(A, st["points"]["slider"]["S"]) == pytest.approx(L, abs=1e-12)


def test_spherical_spherical_rod_has_idle_spin() -> None:
    """İki ucu şasiye küresel bağlı çubuk: kendi ekseni etrafında dönme sürücüsüz serbestlik, 1 gereksiz kısıt."""
    pts = [P("A", 0, 0, 0), P("B", 0.3, 0, 0)]
    m = Mechanism(
        id="ss",
        name="çubuk",
        points=pts,
        parts=[Part(id="g", name="şasi", ground=True), Part(id="rod", name="çubuk")],
        joints=[
            Joint(id="a", name="A", type="spherical", part_i="rod", part_j="g", point="A"),
            Joint(id="b", name="B", type="spherical", part_i="rod", part_j="g", point="B"),
        ],
    )
    a = System(m, coords(m)).analyse()
    # iki uç şasiye küresel: 6 denklem ama uçlar arası mesafe iki kez sayılıyor → 1 gereksiz; kalan serbestlik dönme
    assert (a.gruebler, a.dof, a.redundant) == (0, 1, 1)
    assert any("sürücüsüz" in x for x in a.messages)


def test_structural_errors_are_reported() -> None:
    m, c = fourbar()
    bad = m.model_copy(update={"joints": [*m.joints[:-1], m.joints[-1].model_copy(update={"part_j": "yok"})]})
    with pytest.raises(MechanismError, match="bilinmeyen parça yok"):
        System(bad, c)
    with pytest.raises(MechanismError, match="koordinat yok"):
        System(m, {k: v for k, v in c.items() if k != "B"})
    two_ground = m.model_copy(update={"parts": [*m.parts, Part(id="g2", name="ikinci", ground=True)]})
    with pytest.raises(MechanismError, match="bir parça şasi"):
        System(two_ground, c)


def test_mechanism_roundtrips_as_json() -> None:
    m, _ = fourbar()
    again = Mechanism.model_validate_json(m.model_dump_json(by_alias=True))
    assert again == m
