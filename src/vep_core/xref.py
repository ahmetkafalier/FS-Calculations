"""Bknz: varlıklar arası çapraz referans dizini (K-026).

Parametre, modül, çıktı, gereksinim, gate ve mekanizma birer düğümdür. İlişkiler kodun kendi meta verisinden
türetilir (modül girdileri/çıktıları, gereksinimlerin ``uses``/``levers``/``gate`` alanları, gate'lerin
parametreleri); elle tutulan bir eşleme yoktur, bu yüzden dizin kodla birlikte kendiliğinden güncel kalır.

Düğüm kimliği ``tür:anahtar`` biçimindedir: ``param:vehicle.mass_total``, ``output:roll_stiffness.lltd_front``,
``module:roll_stiffness``, ``req:fs.track_ratio``, ``gate:V5``, ``mech:front``.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .calc.engine import Engine
from .gates import GATES, gate_of
from .params.catalog import CATALOG
from .requirements.catalog import REQUIREMENTS

XREF_SCHEMA = "vep.xref/1"

KIND_NAMES = {
    "param": "Parametre",
    "output": "Çıktı",
    "module": "Modül",
    "req": "Gereksinim",
    "gate": "Gate",
    "mech": "Mekanizma",
}

# Mekanizma sayfasının yerleşik hesaplarla karşılaştırıldığı modüller ve yay sertliği kaynağı
_MECH_MODULES = {
    "front": ("suspension_kinematics", "rocker_kinematics", "link_loads", "roll_stiffness"),
    "rear": ("rear_suspension_kinematics", "rear_rocker_kinematics", "rear_link_loads", "roll_stiffness"),
}
_MECH_OUTPUTS = {"front": ("roll_stiffness.spring_rate_front",), "rear": ("roll_stiffness.spring_rate_rear",)}


def _short(text: str, n: int = 160) -> str:
    t = " ".join(text.split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _mech_axle(pid: str) -> str | None:
    if not pid.startswith("hardpoints."):
        return None
    return "rear" if pid.startswith("hardpoints.rear_") else "front"


def build_xref(engine: Engine) -> dict[str, Any]:
    """Tüm düğümler ve ilişki grupları. Her ilişki iki uçtan da görünür (ör. modül → girdi ve girdi → modül)."""
    nodes: dict[str, dict[str, Any]] = {}
    rel: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

    def link(a: str, label_ab: str, b: str, label_ba: str) -> None:
        if a not in nodes or b not in nodes or a == b:
            return
        if b not in rel[a][label_ab]:
            rel[a][label_ab].append(b)
        if a not in rel[b][label_ba]:
            rel[b][label_ba].append(a)

    for d in CATALOG:
        nodes[f"param:{d.id}"] = {
            "kind": "param",
            "key": d.id,
            "title": d.name,
            "sub": _short(d.description),
            "page": "parameters",
            "q": {"id": d.id},
        }
    for mid, mod in engine.modules.items():
        sp = mod.spec
        nodes[f"module:{mid}"] = {
            "kind": "module",
            "key": mid,
            "title": sp.title,
            "sub": _short(sp.description),
            "page": "results",
            "q": {"module": mid},
            "facts": [
                f"{len(sp.equations)} denklem",
                f"{len(sp.assumptions)} varsayım",
                f"{len(sp.references)} kaynak",
                f"sürüm {sp.version}",
            ],
        }
        for o in sp.outputs:
            nodes[f"output:{o.id}"] = {
                "kind": "output",
                "key": o.id,
                "title": o.id.split(".", 1)[1],
                "sub": f"{o.description} · {sp.title}" if o.description else sp.title,
                "page": "results",
                "q": {"module": mid, "id": o.id},
            }
    for r in REQUIREMENTS:
        nodes[f"req:{r.id}"] = {
            "kind": "req",
            "key": r.id,
            "title": r.title,
            "sub": _short(r.rationale),
            "page": "requirements",
            "q": {"id": r.id},
        }
    for g in GATES:
        nodes[f"gate:{g.id}"] = {
            "kind": "gate",
            "key": g.id,
            "title": f"{g.id} · {g.name}",
            "sub": _short(g.why),
            "page": "gates",
            "q": {"gate": g.id},
        }
    for axle, name in (("front", "Ön köşe mekanizması"), ("rear", "Arka köşe mekanizması")):
        nodes[f"mech:{axle}"] = {
            "kind": "mech",
            "key": axle,
            "title": name,
            "sub": "Joint tanımı, serbestlik, kinematik, yükler ve esneklik",
            "page": "mechanism",
            "q": {"axle": axle},
        }

    def ref(x: str) -> str:
        """Bir girdi/kullanım kimliği parametre mi çıktı mı."""
        return f"output:{x}" if x in engine.producer else f"param:{x}"

    for mid, mod in engine.modules.items():
        m = f"module:{mid}"
        for p in mod.spec.inputs:
            src = ref(p.id)
            link(src, "Kullanan modüller", m, "Girdiler")
            if p.id in engine.producer:
                link(f"module:{engine.producer[p.id]}", "Sonraki modüller", m, "Önceki modüller")
        for o in mod.spec.outputs:
            link(m, "Çıktılar", f"output:{o.id}", "Üreten modül")
    for r in REQUIREMENTS:
        q = f"req:{r.id}"
        for u in r.uses:
            link(q, "Kullandığı büyüklükler", ref(u), "Denetleyen gereksinimler")
        for lv in r.levers:
            link(q, "Kaldıraçlar", ref(lv), "Kaldıracı olduğu gereksinimler")
        link(q, "Gate", f"gate:{r.gate}", "Gereksinimler")
        for rg in r.related_gates:
            link(q, "İlgili gate'ler", f"gate:{rg}", "İlgili gereksinimler")
    for d in CATALOG:
        gid = gate_of(d.id)
        if gid:
            link(f"param:{d.id}", "Kilitleyen gate", f"gate:{gid}", "Kilitlediği parametreler")
        hp_axle = _mech_axle(d.id)
        if hp_axle:
            link(f"param:{d.id}", "Mekanizma", f"mech:{hp_axle}", "Sert noktalar")
    for axle, mods in _MECH_MODULES.items():
        for mid in mods:
            link(f"mech:{axle}", "Karşılaştırılan modüller", f"module:{mid}", "Mekanizma")
        for oid in _MECH_OUTPUTS[axle]:
            link(f"mech:{axle}", "Yay sertliği kaynağı", f"output:{oid}", "Mekanizma")

    for nid, groups in rel.items():
        nodes[nid]["rel"] = [{"label": k, "ids": v} for k, v in groups.items()]
    for n in nodes.values():
        n.setdefault("rel", [])
    return {"schema": XREF_SCHEMA, "kinds": KIND_NAMES, "nodes": nodes}


_CACHE: dict[int, dict[str, Any]] = {}


def xref_index(engine: Engine) -> dict[str, Any]:
    """Motor başına bir kez kurulur (dizin yalnız koda bağlı, proje verisine değil)."""
    k = id(engine)
    if k not in _CACHE:
        _CACHE[k] = build_xref(engine)
    return _CACHE[k]
