"""K-026: Bknz dizini kodun meta verisinden tutarlı türetilir."""

from vep_core.gates import GATES, gate_of
from vep_core.modules import default_engine
from vep_core.params.catalog import CATALOG
from vep_core.requirements.catalog import REQUIREMENTS
from vep_core.xref import build_xref

X = build_xref(default_engine())
N = X["nodes"]


def rel(nid: str, label: str) -> set[str]:
    return {i for g in N[nid]["rel"] if g["label"] == label for i in g["ids"]}


def test_every_entity_has_a_node_and_links_resolve() -> None:
    e = default_engine()
    assert {f"param:{d.id}" for d in CATALOG} <= N.keys()
    assert {f"module:{m}" for m in e.modules} <= N.keys()
    assert {f"output:{o}" for o in e.producer} <= N.keys()
    assert {f"req:{r.id}" for r in REQUIREMENTS} <= N.keys()
    assert {f"gate:{g.id}" for g in GATES} <= N.keys()
    for nid, n in N.items():
        assert n["kind"] == nid.split(":", 1)[0]
        assert n["page"] in {"parameters", "results", "requirements", "gates", "mechanism"}
        for g in n["rel"]:
            assert g["ids"], (nid, g["label"])
            assert all(i in N and i != nid for i in g["ids"]), (nid, g["label"])
            assert len(set(g["ids"])) == len(g["ids"])


def test_relations_are_two_sided() -> None:
    pairs = {
        "Kullanan modüller": "Girdiler",
        "Çıktılar": "Üreten modül",
        "Kullandığı büyüklükler": "Denetleyen gereksinimler",
        "Kaldıraçlar": "Kaldıracı olduğu gereksinimler",
        "Gate": "Gereksinimler",
        "Kilitleyen gate": "Kilitlediği parametreler",
        "Sonraki modüller": "Önceki modüller",
    }
    for nid, n in N.items():
        for g in n["rel"]:
            back = pairs.get(g["label"])
            if back:
                for other in g["ids"]:
                    assert nid in rel(other, back), (nid, g["label"], other)


def test_known_relations() -> None:
    e = default_engine()
    # modül girdisi ↔ parametre; çıktı ↔ üreten modül
    for mid, m in e.modules.items():
        for p in m.spec.inputs:
            src = f"output:{p.id}" if p.id in e.producer else f"param:{p.id}"
            assert f"module:{mid}" in rel(src, "Kullanan modüller")
        for o in m.spec.outputs:
            assert rel(f"output:{o.id}", "Üreten modül") == {f"module:{mid}"}
    # her gereksinim gate'ine ve kullandığı büyüklüklere bağlı
    for r in REQUIREMENTS:
        q = f"req:{r.id}"
        assert rel(q, "Gate") == {f"gate:{r.gate}"}
        assert len(rel(q, "Kullandığı büyüklükler")) == len(set(r.uses))
    tr = "req:fs.track_ratio"
    assert "output:static_stability.track_ratio" in rel(tr, "Kullandığı büyüklükler")
    assert "param:vehicle.track_front" in rel(tr, "Kaldıraçlar")
    # gate kilidi ve mekanizma
    g = gate_of("vehicle.track_front")
    assert g and rel("param:vehicle.track_front", "Kilitleyen gate") == {f"gate:{g}"}
    assert "param:hardpoints.front_lower_ball_joint" in rel("mech:front", "Sert noktalar")
    assert "param:hardpoints.rear_lower_ball_joint" in rel("mech:rear", "Sert noktalar")
    assert "output:roll_stiffness.spring_rate_front" in rel("mech:front", "Yay sertliği kaynağı")
