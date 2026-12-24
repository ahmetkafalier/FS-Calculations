"""Mühendislik raporu: tek dosyalık, yazdırılabilir HTML (tarayıcıdan PDF'e).

İçerik ``vep_core.views`` ve ``vep_core.advisor`` çıktılarından gelir; rapor hesap yapmaz. Her sayı raporun başındaki
analiz kimliği, proje revizyonu ve parametre seti özetiyle izlenebilir. Denklemler KaTeX ile çizilir; KaTeX
yüklenemezse LaTeX kaynağı okunur biçimde kalır.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import UTC, datetime
from html import escape
from typing import Any

from . import __version__
from .calc import Engine
from .project import ProjectSession
from .views import (
    GROUPS,
    compare,
    display_outputs,
    evaluate_project,
    parameter_rows,
    project_summary,
    revision_rows,
    scenario_rows,
)

__all__ = ["DEFAULT_SWEEPS", "build_report"]

DEFAULT_SWEEPS = (
    "targets.lltd_front",
    "brakes.balance_bar_front",
    "aero.balance_front",
    "steering.rack_travel_per_revolution",
)

STATUS = {
    "pass": ("Geçti", "pass"),
    "info": ("Bilgi", "info"),
    "warn": ("Uyarı", "warn"),
    "fail": ("Kaldı", "fail"),
    "not_applicable": ("Uygulanmaz", "muted"),
    "not_evaluated": ("Değerlendirilemedi", "ne"),
}
MODULE_STATUS = {
    "success": ("Başarılı", "pass"),
    "warning": ("Uyarılı", "warn"),
    "failed": ("Hata", "fail"),
    "blocked": ("Bloke", "ne"),
}
BASIS = {
    "fs_rule": "FS kuralı",
    "design_target": "Tasarım hedefi",
    "literature": "Kaynak",
    "rule_of_thumb": "Başlangıç kuralı",
    "consistency": "Tutarlılık",
}


def _prov(r: Any) -> str:
    return ' <span class="b fail">GEÇİCİ</span>' if r.provisional else ""


SOURCE = {
    "measured": "Ölçülmüş",
    "calculated": "Hesaplanmış",
    "estimated": "Tahmini",
    "design_target": "Tasarım hedefi",
    "imported": "İçe aktarılmış",
    "placeholder": "Yer tutucu",
}
VALIDATION = {
    "unverified": "Doğrulanmamış",
    "reference_verified": "Referansla",
    "independent_software_verified": "Bağımsız yazılımla",
    "experimentally_verified": "Deneysel",
}
GATES = [
    ("Araç dinamiği", ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "V9"]),
    ("Şasi", ["S1", "S2", "S3"]),
    ("Aero", ["A1", "A2"]),
    ("Güç aktarma", ["P1", "P2", "P3"]),
]
GATE_NAME = {
    "V0": "Hedefler",
    "V1": "Paket",
    "V2": "Lastik",
    "V3": "Denge",
    "V4": "Yalpa geometrisi",
    "V5": "Yay, ARB, kamber",
    "V6": "Direksiyon hedefleri",
    "V7": "Teker geometrisi",
    "V8": "Direksiyon mekanizması",
    "V9": "Sert noktalar",
    "S1": "Kütle bütçesi",
    "S2": "Burulma",
    "S3": "Fren",
    "A1": "Aero denge",
    "A2": "Paket ve verim",
    "P1": "Motor",
    "P2": "Performans",
    "P3": "Dayanıklılık",
}
KEY_OUTPUTS = [
    ("steady_state_balance.understeer_gradient", "Understeer gradyanı K"),
    ("steady_state_balance.limit_balance", "Limit dengesi (arka − ön)"),
    ("steady_state_balance.lateral_limit", "Mekanik yanal limit"),
    ("aero_performance.skidpad_lateral_acceleration", "Skidpad yanal ivmesi (aero dahil)"),
    ("aero_performance.skidpad_lap_time", "Skidpad tur süresi"),
    ("acceleration.time", "75 m hızlanma"),
    ("powertrain.top_speed", "Azami hız"),
    ("braking.max_deceleration", "Azami yavaşlama"),
    ("corner_entry.limit_balance", "Frenle giriş dengesi (0,5 g)"),
    ("steering_effort.steering_wheel_torque", "Simit torku (hedef ivmede)"),
    ("mass_budget.mass_total", "Entegre kütle"),
    ("endurance.fuel_volume", "Dayanıklılık yakıtı"),
]
_RANK = {"pass": 0, "not_applicable": 0, "info": 1, "warn": 2, "not_evaluated": 3, "fail": 4}


def _e(x: Any) -> str:
    return escape(str(x), quote=True)


def _n(x: Any, digits: int = 4) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "—"
    if isinstance(x, (list, tuple)):
        return "(" + "; ".join(_n(v, digits) for v in x) + ")"
    if isinstance(x, str):
        return _e(x)
    a = abs(float(x))
    if a != 0 and (a >= 1e6 or a < 1e-3):
        return f"{x:.2e}".replace(".", ",")
    s = f"{float(x):.{digits}g}"
    if "e" in s:
        s = f"{float(x):.{digits}f}".rstrip("0").rstrip(".")
    ip, _, fp = s.partition(".")
    neg = ip.startswith("-")
    ip = ip.lstrip("-")
    grouped = f"{int(ip):,}".replace(",", ".") if len(ip) > 4 else ip
    return ("−" if neg else "") + grouped + ("," + fp if fp else "")


def _u(value: Any, unit: str) -> str:
    u = "" if unit in ("", "dimensionless") else unit
    sep = "" if u in ("%", "°") else "\u202f"
    return f'{_n(value)}<span class="u">{sep}{_e(u)}</span>' if u else _n(value)


def _badge(key: str, table: dict[str, tuple[str, str]]) -> str:
    label, tone = table.get(key, (key, "muted"))
    return f'<span class="b {tone}">{_e(label)}</span>'


def _table(head: Iterable[str], rows: Iterable[Iterable[str]], cls: str = "") -> str:
    h = "".join(f"<th>{c}</th>" for c in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>'


def _mechanism_section(s: ProjectSession, scenario: str) -> list[str]:
    """Joint tanımı, serbestlik, şablondan sapma ve (sertlik tanımlıysa) esneklik; hata raporu durdurmaz."""
    from .mbs import MechanismError
    from .mbs.views import CASE_NAMES, mechanism_compliance, mechanism_view

    out = [
        "<p class='small'>Joint çözücüsüyle tanımdan hesaplanır; analiz kaydına girmez. Gereksinim kontrolleri yerleşik "
        "köşe çözücüsünü kullanır; iki çözücü şablonda 1e-10 içinde aynıdır (DOGRULAMA.md).</p>"
    ]
    rows, comp = [], []
    for axle, name in (("front", "Ön"), ("rear", "Arka")):
        try:
            v = mechanism_view(s, axle, scenario)
        except (MechanismError, KeyError, ValueError) as e:
            rows.append([name, "—", "—", "—", _e(str(e))])
            continue
        an = v["analysis"]
        note = "; ".join(v["errors"] + v["drift"]) or "—"
        rows.append(
            [
                name,
                "kayıtlı" if v["stored"] else "şablon",
                str(an["dof"]) if an else "—",
                str(an["redundant"]) if an else "—",
                _e(note),
            ]
        )
        mech = v["mechanism"]
        if v["errors"] or not (
            any(j.get("stiffness") for j in mech["joints"]) or any(x.get("stiffness") for x in mech.get("springs", []))
        ):
            continue
        for case, cname in CASE_NAMES.items():
            try:
                r = mechanism_compliance(s, axle, case, scenario=scenario)
            except (MechanismError, KeyError, ValueError) as e:
                comp.append([name, _e(cname), "—", "—", _e(str(e))])
                continue
            w = r["wheel_delta"]
            comp.append(
                [
                    name,
                    _e(cname),
                    _n(math.degrees(w["toe"]), 3),
                    _n(math.degrees(w["camber"]), 3),
                    "yer tutucu sertlik" if r["placeholder"] else "—",
                ]
            )
    out.append(_table(["Köşe", "Tanım", "Serbestlik", "Gereksiz kısıt", "Hata / şablondan fark"], rows))
    if comp:
        out.append("<h3>Esneklik (kriko: teker merkezi ve kremayer tutulur)</h3>")
        out.append(_table(["Köşe", "Yük durumu", "Δtoe (°)", "Δkamber (°)", "Not"], comp))
    else:
        out.append("<p class='small'>Kayıtlı tanımlarda sertlik yok: esneklik analizi raporlanmadı.</p>")
    return out


def _worst(sts: list[str]) -> str:
    return max(sts, key=lambda s: _RANK[s], default="pass")


CSS = """
:root{--fg:#141a22;--fg2:#4b5563;--fg3:#7b8494;--line:#dfe3e9;--bg2:#f3f5f8;--acc:#1f5fd6;
--pass:#127a4b;--pass2:#e3f4ec;--warn:#9a5800;--warn2:#fdf1de;--fail:#c42b2b;--fail2:#fde8e7;--info:#1d6fa3;
--info2:#e2f1fa;--ne:#6b45b8;--ne2:#efe9fb;--muted:#7b8494;--muted2:#eef0f3}
*{box-sizing:border-box}
body{margin:0;font:13px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--fg);
font-feature-settings:"tnum" 1}
main{max-width:1040px;margin:0 auto;padding:40px 36px 80px}
h1{font-size:26px;margin:0 0 4px;letter-spacing:-.01em}
h2{font-size:18px;margin:40px 0 10px;padding-top:12px;border-top:2px solid var(--fg);break-after:avoid}
h3{font-size:14px;margin:22px 0 6px;break-after:avoid}
p{margin:6px 0}.sub{color:var(--fg2)}.small{font-size:11.5px;color:var(--fg3)}
code,.mono{font-family:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;color:var(--fg3)}
table{width:100%;border-collapse:collapse;margin:8px 0 4px;font-size:12px}
th{text-align:left;font-weight:600;color:var(--fg2);background:var(--bg2);border-bottom:1px solid var(--line);
padding:5px 8px;font-size:11px}
td{border-bottom:1px solid var(--line);padding:5px 8px;vertical-align:top}
tr{break-inside:avoid}
td.r,th.r{text-align:right;white-space:nowrap}
.u{color:var(--fg3);font-size:.92em}
.b{display:inline-block;border-radius:5px;padding:0 6px;font-size:10.5px;font-weight:600;line-height:17px;white-space:nowrap}
.pass{background:var(--pass2);color:var(--pass)}.warn{background:var(--warn2);color:var(--warn)}
.fail{background:var(--fail2);color:var(--fail)}.warnbox{border:1px solid var(--fail);background:var(--fail2);padding:8px 10px;border-radius:6px}.info{background:var(--info2);color:var(--info)}
.ne{background:var(--ne2);color:var(--ne)}.muted{background:var(--muted2);color:var(--muted)}
.acc{background:#e8f0fe;color:var(--acc)}
.meta{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border:1px solid var(--line);
border-radius:8px;overflow:hidden;margin:18px 0}
.meta div{background:#fff;padding:8px 10px}.meta b{display:block;font-size:10.5px;color:var(--fg3);font-weight:500}
.counts{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin:10px 0}
.counts div{border:1px solid var(--line);border-radius:8px;padding:8px 10px}
.counts b{display:block;font-size:22px}
.gates{display:grid;grid-template-columns:repeat(10,1fr);gap:4px;margin:4px 0 10px}
.gates div{border-radius:6px;padding:5px 6px;font-size:10.5px;line-height:1.3}
.gates strong{font-family:ui-monospace,monospace;font-size:11px;display:block}
.note{border-left:3px solid var(--acc);background:#f5f8ff;padding:8px 12px;margin:10px 0;font-size:12px}
.strip{display:flex;height:12px;border-radius:3px;overflow:hidden;min-width:200px}
.strip span{flex:1;border-right:1px solid #fff}.strip span:last-child{border-right:0}
.s-pass{background:#3f9b6e}.s-warn{background:#d39436}.s-fail{background:#d25a55}.s-info{background:#5aa2d0}
.s-ne{background:#8d6bd0}.s-muted{background:#b8bec8}
.eq{margin:4px 0;overflow-x:auto}.eq .tex{font-family:ui-monospace,monospace;font-size:11px}
.toc{columns:2;font-size:12px;margin:8px 0}.toc a{color:var(--fg);text-decoration:none}
.mod{break-inside:avoid-page;border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:12px 0}
.mod h3{margin:0 0 4px}
footer{margin-top:50px;font-size:11px;color:var(--fg3);border-top:1px solid var(--line);padding-top:10px}
@media print{main{padding:0 6mm;max-width:none}h2{break-before:page;border-top:0;padding-top:0}
h2.keep{break-before:auto}.noprint{display:none}a{color:inherit;text-decoration:none}@page{size:A4;margin:14mm 12mm}}
"""

KATEX = """
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script>
window.addEventListener('load',function(){if(!window.katex)return;
document.querySelectorAll('.tex').forEach(function(el){try{katex.render(el.textContent,el,{displayMode:true,
throwOnError:false})}catch(e){}})});
</script>
"""


def build_report(
    s: ProjectSession,
    engine: Engine,
    scenario: str = "base",
    units: str = "fs_engineering",
    compare_with: list[str] | None = None,
    sweeps: Iterable[str] = DEFAULT_SWEEPS,
    author: str = "",
    title: str | None = None,
) -> str:
    """Raporun HTML metni. ``compare_with``: karşılaştırmaya eklenecek senaryolar (``scenario`` her zaman ilk)."""
    from .advisor import AdvisorError, sweep

    summ = project_summary(s)
    scen_names = {r["id"]: r["name"] for r in scenario_rows(s)}
    rec, rep = evaluate_project(s, engine, scenario, units)
    mods = display_outputs(rec, engine, units)
    params = parameter_rows(s, scenario, units)
    outs = {o["id"]: o for m in mods for o in m["outputs"]}
    now = datetime.now(UTC)
    scen_label = "Temel set" if scenario == "base" else f"Senaryo: {scen_names[scenario]}"
    ttl = title or f"{summ['name']} araç mühendisliği raporu"
    counts = rep.counts
    res = rep.results
    by_gate: dict[str, list[Any]] = {}
    for r in res:
        by_gate.setdefault(r.gate, []).append(r)

    parts: list[str] = []
    a = parts.append
    a(f"<h1>{_e(ttl)}</h1>")
    a(f'<p class="sub">{_e(scen_label)} · KOU Formula Vehicle Engineering Platform {__version__}</p>')
    a('<div class="meta">')
    for k, v in (
        ("Proje", summ["name"]),
        ("Proje revizyonu", summ["revision"]),
        ("Analiz", rec.analysis_id[:8]),
        ("Parametre seti", rec.parameter_set_hash[:12]),
        ("Oluşturma", now.strftime("%Y-%m-%d %H:%M UTC")),
        ("Hazırlayan", author or "—"),
        ("Birimler", "FS mühendislik" if units == "fs_engineering" else "SI"),
        ("Modül / gereksinim", f"{len(mods)} / {len(res)}"),
    ):
        a(f"<div><b>{_e(k)}</b>{_e(v)}</div>")
    a("</div>")
    a(
        '<div class="note">Bu rapordaki her sayı yukarıdaki analiz kimliği ve parametre setiyle üretildi. '
        "Doğrulama düzeyi ve veri kaynakları ilgili bölümlerde belirtilmiştir; doğrulanmamış modül ve tahmini/içe "
        "aktarılmış girdiler mühendislik kararı öncesinde kontrol edilmelidir.</div>"
    )
    toc = [("ozet", "Özet"), ("sonuc", "Temel sonuçlar"), ("gereksinim", "Gereksinimler")]
    if compare_with:
        toc.append(("senaryo", "Senaryo karşılaştırması"))
    toc += [
        ("aralik", "Uygun aralıklar"),
        ("moduller", "Hesap modülleri"),
        ("mekanizma", "Köşe mekanizmaları"),
        ("parametre", "Parametreler"),
        ("veri", "Veri kaynakları ve doğrulama"),
        ("revizyon", "Revizyon geçmişi"),
    ]
    a(
        '<div class="toc noprint">'
        + "".join(f'<div>{i + 1}. <a href="#{k}">{_e(t)}</a></div>' for i, (k, t) in enumerate(toc))
        + "</div>"
    )

    # 1. özet
    a('<h2 id="ozet" class="keep">1. Özet</h2>')
    prov = [r for r in res if r.provisional]
    if prov:
        phs = sorted({p for r in prov for p in r.provisional})
        a(
            f'<p class="warnbox"><b>{len(prov)} sonuç geçici.</b> {len(phs)} parametre yer tutucu değer taşıyor '
            "(gerçek veri değil, akışı çalıştırmak için kondu): "
            + ", ".join(f"<code>{_e(p)}</code>" for p in phs)
            + ". Bu parametrelere dayanan sonuçlar tasarım kararına dayanak olmaz; tablolarda “GEÇİCİ” işaretli.</p>"
        )
    a(
        '<div class="counts">'
        + "".join(
            f'<div><span class="b {STATUS[k][1]}">{STATUS[k][0]}</span><b>{counts.get(k, 0)}</b></div>'
            for k in ("pass", "warn", "fail", "info", "not_evaluated", "not_applicable")
        )
        + "</div>"
    )
    locked = set(s.locks(scenario))
    a(
        f"<p>Gate onayı (kilit): {len(locked)}/18. Kilit bir tasarım onayıdır; kilitli gate'in değeri ancak kilit "
        "açılarak değişir (K-017).</p>"
    )
    for dept, gates in GATES:
        a(f'<h3>{_e(dept)}</h3><div class="gates">')
        for g in gates:
            rs = by_gate.get(g, [])
            w = _worst([r.status.value for r in rs]) if rs else None
            tone = STATUS[w][1] if w else "muted"
            npass = sum(r.status.value == "pass" for r in rs)
            txt = f"{npass}/{len(rs)} geçti" if rs else "kapsam dışı"
            txt += " · kilitli" if g in locked else " · onay bekliyor"
            a(f'<div class="{tone}"><strong>{g}</strong>{_e(GATE_NAME[g])}<br>{txt}</div>')
        a("</div>")
    bad = [r for r in res if r.status.value in ("fail", "not_evaluated", "warn", "info")]
    bad.sort(key=lambda r: -_RANK[r.status.value])
    a("<h3>Dikkat gerekenler</h3>")
    if not bad:
        a("<p>Kalan, uyarı veren ya da değerlendirilemeyen gereksinim yok.</p>")
    else:
        a(
            _table(
                ["Durum", "Gate", "Gereksinim", "Değer ve sınır", "Dayanak"],
                [
                    [
                        _badge(r.status.value, STATUS),
                        r.gate,
                        _e(r.title) + _prov(r),
                        _e(r.message),
                        BASIS[r.basis.value],
                    ]
                    for r in bad
                ],
            )
        )

    # 2. temel sonuçlar
    a('<h2 id="sonuc">2. Temel sonuçlar</h2>')
    rows = []
    for oid, label in KEY_OUTPUTS:
        o = outs.get(oid)
        rows.append(
            [
                _e(label),
                f'<span class="r">{_u(o["display_value"], o["unit_label"]) if o else "—"}</span>',
                f"<code>{_e(oid)}</code>",
            ]
        )
    a(_table(["Büyüklük", "Değer", "Kaynak çıktı"], rows))

    # 3. gereksinimler
    a('<h2 id="gereksinim">3. Gereksinimler</h2>')
    a(
        '<p class="small">Pay: sınırın güvenli tarafında pozitif. Dayanak: FS kuralı her sezon güncel kural kitabından '
        "doğrulanmalı; başlangıç kuralları veriyle ayarlanmalı.</p>"
    )
    for dept, gates in GATES:
        for g in gates:
            rs = by_gate.get(g, [])
            if not rs:
                continue
            a(f"<h3>{g} · {_e(GATE_NAME[g])} <span class='small'>({_e(dept)})</span></h3>")
            trs = []
            for r in rs:
                bounds = "<br>".join(
                    f"{'✓' if b.holds else '✗'} {_e(b.op.replace('<=', '≤').replace('>=', '≥'))} "
                    f"{_u(b.display_limit, r.unit_label)} · pay {_u(b.display_margin, r.unit_label)}"
                    for b in r.bounds
                ) or _e(r.message)
                trs.append(
                    [
                        _badge(r.status.value, STATUS),
                        _e(r.title) + _prov(r) + f"<br><code>{_e(r.id)}</code>",
                        f'<span class="r">{_u(r.display_value, r.unit_label)}</span>',
                        bounds,
                        BASIS[r.basis.value]
                        + (
                            "<br><span class='small'>" + _e("; ".join(r.references)) + "</span>" if r.references else ""
                        ),
                    ]
                )
            a(_table(["Durum", "Gereksinim", "Değer", "Sınırlar", "Dayanak ve kaynak"], trs))

    # 4. senaryolar
    sec = 4
    if compare_with:
        ids = [scenario] + [x for x in compare_with if x != scenario]
        c = compare(s, engine, ids[:6], units)
        names = [("Temel" if x["id"] == "base" else x["name"]) for x in c["scenarios"]]
        a(f'<h2 id="senaryo">{sec}. Senaryo karşılaştırması</h2>')
        a(f"<p class='small'>Referans: {_e(names[0])}. Her senaryo ayrı analizden geçti.</p>")
        a(
            _table(
                ["Senaryo", "Fark", "Geçti", "Uyarı", "Kaldı", "Değerlendirilemedi", "Analiz"],
                [
                    [
                        _e(nm),
                        str(x["overrides"]),
                        str(x["counts"]["pass"]),
                        str(x["counts"]["warn"]),
                        str(x["counts"]["fail"]),
                        str(x["counts"]["not_evaluated"]),
                        f"<code>{x['analysis_id'][:8]}</code>",
                    ]
                    for nm, x in zip(names, c["scenarios"], strict=True)
                ],
            )
        )
        a("<h3>Parametre farkları</h3>")
        a(
            _table(
                ["Parametre", *names],
                [
                    [
                        _e(p["name"]) + f"<br><code>{_e(p['id'])}</code>",
                        *(
                            f'<span class="r">{"<b>" if v["overridden"] else ""}{_u(v["display_value"], p["unit_label"])}'
                            f"{'</b>' if v['overridden'] else ''}</span>"
                            for v in p["values"]
                        ),
                    ]
                    for p in c["parameters"]
                ],
            )
            if c["parameters"]
            else "<p>Parametre farkı yok.</p>"
        )
        changed = [r for r in c["requirements"] if r["status_differs"]]
        a("<h3>Durumu değişen gereksinimler</h3>")
        a(
            _table(
                ["Gereksinim", *names],
                [
                    [
                        f"{r['gate']} · {_e(r['title'])}",
                        *(
                            f"{_badge(x['status'], STATUS)} {_u(x['display_value'], r['unit_label'])}"
                            for x in r["cells"]
                        ),
                    ]
                    for r in changed
                ],
            )
            if changed
            else "<p>Hiçbir gereksinimin durumu değişmiyor.</p>"
        )
        sec += 1

    # 5. aralıklar
    a(f'<h2 id="aralik">{sec}. Uygun aralıklar</h2>')
    a(
        "<p class='small'>Parametre tek başına taranır, diğerleri sabit kalır. \"Hepsi geçiyor\": bu parametreyle durumu "
        'değişen bütün gereksinimler geçiyor. "Hiçbiri kalmıyor": hiçbiri kalmıyor (uyarı olabilir). Şerit: taranan '
        "aralık boyunca gereksinim durumu.</p>"
    )
    sw_rows = []
    details = []
    for pid in sweeps:
        try:
            sw = sweep(s, engine, pid, scenario, units)
        except AdvisorError as e:
            sw_rows.append([_e(pid), "—", "—", "—", _e(str(e))])
            continue

        def iv(ivs: list[list[float]], unit: str) -> str:
            if not ivs:
                return "taranan aralıkta yok"
            return " ve ".join(f"{_n(x[0])} … {_n(x[1])}" + (" *" if x[2] or x[3] else "") for x in ivs) + (
                f" {_e(unit)}"
            )

        sw_rows.append(
            [
                _e(sw["name"]) + f"<br><code>{_e(pid)}</code>",
                f'<span class="srow">{_u(sw["current"], sw["unit_label"])}</span>',
                iv(sw["all_pass"], sw["unit_label"]),
                iv(sw["no_fail"], sw["unit_label"]),
                f"{_n(sw['xs'][0])} … {_n(sw['xs'][-1])} {_e(sw['unit_label'])}",
            ]
        )
        strips = []
        for srow in sw["rows"]:
            if not srow["varies"]:
                continue
            cells = "".join(
                f'<span class="s-{STATUS[x][1]}" title="{_n(sw["xs"][i])}"></span>'
                for i, x in enumerate(srow["statuses"])
            )
            strips.append([f"{srow['gate']} · {_e(srow['title'])}", f'<div class="strip">{cells}</div>'])
        if strips:
            details.append(
                f"<h3>{_e(sw['name'])} ({_n(sw['xs'][0])} → {_n(sw['xs'][-1])} {_e(sw['unit_label'])}, "
                f"mevcut {_n(sw['current'])})</h3>" + _table(["Gereksinim", "Durum boyunca"], strips)
            )
    a(_table(["Parametre", "Mevcut", "Hepsi geçiyor", "Hiçbiri kalmıyor", "Taranan"], sw_rows))
    a("<p class='small'>* Aralık taramanın kenarına dayanıyor; gerçek sınır daha ötede olabilir.</p>")
    a("".join(details))
    sec += 1

    # 6. modüller
    a(f'<h2 id="moduller">{sec}. Hesap modülleri</h2>')
    vcount: dict[str, int] = {}
    for m in mods:
        vcount[m["validation"]] = vcount.get(m["validation"], 0) + 1
    a("<p>" + ", ".join(f"{VALIDATION[k]}: {v}" for k, v in vcount.items()) + " modül.</p>")
    for m in mods:
        a('<div class="mod">')
        a(f"<h3>{_e(m['title'])}</h3>")
        a(
            f"<p><code>{_e(m['module_id'])} {_e(m['version'])}</code> {_badge(m['status'], MODULE_STATUS)} "
            f"<span class='b {'muted' if m['validation'] == 'unverified' else 'pass'}'>"
            f"{VALIDATION[m['validation']]}</span></p>"
        )
        a(
            f"<p class='small'>{_e(m['method'])}"
            + (f" Doğrulama kanıtı: {_e('; '.join(m['evidence']))}." if m["evidence"] else "")
            + "</p>"
        )
        for d in m["diagnostics"]:
            a(
                f"<p><span class='b {dict(info='info', warning='warn', error='fail')[d['severity']]}'>"
                f"{_e(d['severity'])}</span> {_e(d['message'])}</p>"
            )
        if m["outputs"]:
            a(
                _table(
                    ["Çıktı", "Değer", "Açıklama"],
                    [
                        [
                            f"<code>{_e(o['id'].split('.', 1)[1])}</code>",
                            f'<span class="r">{_u(o["display_value"], o["unit_label"])}</span>',
                            _e(o["description"]),
                        ]
                        for o in m["outputs"]
                    ],
                )
            )
        if m["equations"]:
            a(
                "".join(
                    f'<div class="eq"><div class="tex">{_e(eq["latex"])}</div>'
                    f'<div class="small">{_e(eq["description"])}</div></div>'
                    for eq in m["equations"]
                )
            )
        if m["assumptions"]:
            a("<p class='small'><b>Varsayımlar:</b> " + _e(" · ".join(m["assumptions"])) + "</p>")
        if m["references"]:
            a("<p class='small'><b>Kaynaklar:</b> " + _e(" · ".join(m["references"])) + "</p>")
        a("</div>")
    sec += 1

    # mekanizmalar (K-023…K-026): analiz kaydının dışında, tanımdan raporlama anında hesaplanır
    a(f'<h2 id="mekanizma">{sec}. Köşe mekanizmaları</h2>')
    a("".join(_mechanism_section(s, scenario)))
    sec += 1

    # 7. parametreler
    a(f'<h2 id="parametre">{sec}. Parametreler</h2>')
    a(f"<p class='small'>{len(params)} parametre, {_e(scen_label)}. Kalın: bu senaryonun temel setten farkı.</p>")
    grp = None
    rows = []
    for p in params:
        if p["group"] != grp:
            grp = p["group"]
            rows.append([f"<b>{_e(GROUPS.get(grp, grp))}</b>", "", "", "", ""])
        val = _u(p.get("display_value", p["si_value"]), p.get("unit_label", ""))
        if p.get("overridden"):
            val = f"<b>{val}</b>"
        rows.append(
            [
                _e(p["name"]) + f"<br><code>{_e(p['id'])}</code>",
                f'<span class="r">{val}</span>',
                SOURCE.get(p["source"], p["source"]),
                VALIDATION.get(p["validation"], p["validation"]),
                f"rev {p['revision']}" + (f"<br><span class='small'>{_e(p['note'])}</span>" if p["note"] else ""),
            ]
        )
    a(_table(["Parametre", "Değer", "Kaynak", "Doğrulama", "Revizyon ve not"], rows))
    sec += 1

    # 8. veri kaynakları
    a(f'<h2 id="veri">{sec}. Veri kaynakları ve doğrulama</h2>')
    src: dict[str, int] = {}
    for p in params:
        src[p["source"]] = src.get(p["source"], 0) + 1
    a(_table(["Kaynak", "Parametre sayısı"], [[SOURCE.get(k, k), str(v)] for k, v in sorted(src.items())]))
    if not src.get("measured"):
        a(
            '<div class="note">Ölçülmüş parametre yok. Sonuçlar tasarım değerleri, tahminler ve içe aktarılmış değerlerle '
            "üretildi; ağırlık merkezi, kütle dağılımı, yay ve lastik verileri ölçüldükçe güncellenmelidir.</div>"
        )
    unv = [m["module_id"] for m in mods if m["validation"] == "unverified"]
    if unv:
        a(
            f"<p>Doğrulanmamış modüller ({len(unv)}): <code>{_e(', '.join(unv))}</code>. Bu modüllerin sonuçları "
            "bağımsız yazılım ya da deneyle karşılaştırılmadı (Gate VD ile regresyon bağımsız doğrulama sayılmaz).</p>"
        )
    if summ["unmapped_raw"]:
        a(
            f"<p class='small'>İçe aktarılan projede platform kataloğunda karşılığı olmayan {summ['unmapped_raw']} ham "
            "değer saklı (ör. sert noktalar); bu rapordaki hesaplara girmedi.</p>"
        )
    sec += 1

    # 9. revizyonlar
    a(f'<h2 id="revizyon">{sec}. Revizyon geçmişi</h2>')
    revs = revision_rows(s, units)
    a(
        _table(
            ["#", "Zaman", "Yapan", "Kapsam", "Sebep", "Değişiklik"],
            [
                [
                    str(r["number"]),
                    _e(r["timestamp"][:16].replace("T", " ")),
                    _e(r["author"]),
                    _e("temel" if r["scope"] == "base" else scen_names.get(r["scope"], r["scope"])),
                    _e(r["reason"]),
                    str(r["count"]),
                ]
                for r in revs[:40]
            ],
        )
    )
    if len(revs) > 40:
        a(f"<p class='small'>En son 40 revizyon gösterildi (toplam {len(revs)}).</p>")

    a(
        f"<footer>{_e(ttl)} · analiz {rec.analysis_id} · parametre seti {rec.parameter_set_hash} · proje revizyonu "
        f"{summ['revision']} · {now.strftime('%Y-%m-%d %H:%M UTC')} · VEP {__version__}</footer>"
    )

    return (
        '<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{_e(ttl)}</title><style>{CSS}</style>{KATEX}</head><body><main>"
        + "".join(parts)
        + "</main></body></html>"
    )
