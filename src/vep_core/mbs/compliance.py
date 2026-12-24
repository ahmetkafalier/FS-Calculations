"""Esneklik (compliance) analizi: yük altında burç, çubuk ve yay esnemesiyle statik denge (K-025).

ADAMS/Car statik yük testine benzer kurulum: konum sürücüleriyle rijit konum çözülür; ``held`` sürücüler (ör. teker
merkezi yüksekliği = kriko, kremayer) kısıt olarak kalır. Sertliği tanımlı jointler, bağlantı çubukları ve yaylar
rijit kısıt yerine esnek eleman olur; referans konumları rijit çözümdür (bu konumda esnek elemanlarda kuvvet yok,
yani sonuçlar uygulanan yüke karşı **ek** esnemedir).

Denge: dış kuvvetler + esnek kuvvetler − Jᵀλ = 0, kalan rijit kısıtlar Φ = 0. KKT sistemi Newton ile çözülür;
esnek kuvvetlerin türevi sayısal (merkezi fark), kısıt kuvvetlerinin geometrik sertliği ihmal edilir (yakınsama
doğrusal olur, sonuç kalıntı ölçütüyle denetlenir).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from .model import JOINT_EQUATIONS
from .solver import MechanismError, System

MAX_IT = 80


def _log(Rm: np.ndarray) -> np.ndarray:
    """Dönme matrisi → dönme vektörü."""
    c = max(-1.0, min(1.0, (float(np.trace(Rm)) - 1.0) / 2.0))
    th = math.acos(c)
    v = np.array([Rm[2, 1] - Rm[1, 2], Rm[0, 2] - Rm[2, 0], Rm[1, 0] - Rm[0, 1]])
    if th < 1e-7:
        out: np.ndarray = 0.5 * v
        return out
    out = th / (2.0 * math.sin(th)) * v
    return out


@dataclass
class ComplianceResult:
    rigid: dict[str, Any]
    deflected: dict[str, Any]
    elements: list[dict[str, Any]]
    reactions: list[dict[str, Any]]
    drivers: list[dict[str, Any]]
    iterations: int
    residual: float
    messages: list[str]

    def as_dict(self) -> dict[str, Any]:
        dw: dict[str, Any] = {}
        a, b = self.rigid.get("wheel"), self.deflected.get("wheel")
        if a and b:
            dw = {
                "toe": b["toe"] - a["toe"],
                "camber": b["camber"] - a["camber"],
                "center": [y - x for x, y in zip(a["center"], b["center"], strict=True)],
            }
        return {
            "wheel_delta": dw,
            "rigid": self.rigid,
            "deflected": self.deflected,
            "elements": self.elements,
            "reactions": self.reactions,
            "drivers": self.drivers,
            "iterations": self.iterations,
            "residual": self.residual,
            "messages": self.messages,
        }


def compliance(
    sys: System,
    position: Mapping[str, float],
    forces: list[tuple[str, str, tuple[float, float, float]]],
    held: list[str],
) -> ComplianceResult:
    """Esnek statik denge. ``forces``: (parça, nokta, kuvvet N); ``held``: kısıt olarak tutulan sürücüler."""
    sys.reset()
    if not sys.solve(position):
        raise MechanismError("Esneklik analizi için rijit konum çözülemedi")
    R0 = [x.copy() for x in sys.R]
    r0 = [x.copy() for x in sys.r]
    rigid_state = sys.state()
    mech = sys.mech
    rigid_jd = [d for d in sys.jd if d["j"].stiffness is None]
    elastic_jd = [d for d in sys.jd if d["j"].stiffness is not None]
    springs = [s for s in mech.springs if s.stiffness is not None and s.stiffness.axial is not None]
    keep = [e for e in sys.dd if e["d"].id in held]
    if not elastic_jd and not springs:
        raise MechanismError("Sertliği tanımlı eleman yok: önce jointlere, çubuklara ya da yaylara sertlik gir")

    def Rr(part: str, R: list[np.ndarray], r: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        return sys._Rr(part, R, r)

    # referanslar (rijit çözüm): çubuk ve yay boyları, jointlerde göreli yönelim
    ref: dict[int, Any] = {}
    for k, d in enumerate(elastic_jd):
        j = d["j"]
        if j.type == "link":
            ref[k] = d["L0"]
        else:
            Ri, _ = Rr(j.part_i, R0, r0)
            Rj, _ = Rr(j.part_j, R0, r0)
            ref[k] = Rj.T @ Ri
    Ls = [
        float(np.linalg.norm(sys.pos(s.part_i, s.point_i, R0, r0) - sys.pos(s.part_j, s.point_j, R0, r0)))
        for s in springs
    ]

    n6 = 6 * sys.n
    Fext = [(p, pt, np.asarray(F, dtype=float)) for p, pt, F in forces]

    def generalized(R: list[np.ndarray], r: list[np.ndarray], record: list[dict[str, Any]] | None = None) -> np.ndarray:
        Q = np.zeros(n6)

        def add_f(part: str, x: np.ndarray, f: np.ndarray) -> None:
            if part == sys.ground:
                return
            k = sys.idx[part]
            Q[6 * k : 6 * k + 3] += np.cross(x - r[k], f)
            Q[6 * k + 3 : 6 * k + 6] += f

        def add_m(part: str, m: np.ndarray) -> None:
            if part != sys.ground:
                k = sys.idx[part]
                Q[6 * k : 6 * k + 3] += m

        for part, pt, F in Fext:
            add_f(part, sys.pos(part, pt, R, r), F)
        for k, d in enumerate(elastic_jd):
            j, st = d["j"], d["j"].stiffness
            if j.type == "link":
                xa, xb = sys.pos(j.part_i, j.point, R, r), sys.pos(j.part_j, j.point_j, R, r)
                L = float(np.linalg.norm(xa - xb))
                u = (xa - xb) / L
                T = st.axial * (L - ref[k])
                add_f(j.part_i, xa, -T * u)
                add_f(j.part_j, xb, T * u)
                if record is not None:
                    record.append({"id": j.id, "name": j.name, "kind": "link", "axial": T, "deflection": L - ref[k]})
                continue
            Ri, _ = Rr(j.part_i, R, r)
            Rj, _ = Rr(j.part_j, R, r)
            xi, xj = sys.pos(j.part_i, j.point, R, r), sys.pos(j.part_j, j.point, R, r)
            dv = xi - xj
            if "a" in d:
                ea, e1, e2 = Rj @ d["a"], Rj @ d["b1"], Rj @ d["b2"]
            else:
                ea, e1, e2 = np.array([0.0, 0.0, 1.0]), np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])
            if j.type == "spherical" or "a" not in d:
                f = -float(st.radial or 0.0) * dv
            else:
                f = -(
                    float(st.axial or 0.0) * float(dv @ ea) * ea
                    + float(st.radial or 0.0) * (float(dv @ e1) * e1 + float(dv @ e2) * e2)
                )
            add_f(j.part_i, xi, f)
            add_f(j.part_j, xj, -f)
            th = Rj @ _log((Rj.T @ Ri) @ ref[k].T)
            m = -(
                float(st.torsional or 0.0) * float(th @ ea) * ea
                + float(st.conical or 0.0) * (float(th @ e1) * e1 + float(th @ e2) * e2)
            )
            add_m(j.part_i, m)
            add_m(j.part_j, -m)
            if record is not None:
                e: dict[str, Any] = {
                    "id": j.id,
                    "name": j.name,
                    "kind": "bushing",
                    "force": f.tolist(),  # elemanın i parçasına uyguladığı kuvvet (esnemeye karşı)
                    "force_magnitude": float(np.linalg.norm(f)),
                    "deflection": dv.tolist(),
                    "deflection_magnitude": float(np.linalg.norm(dv)),
                }
                # yalnız sertliği olan dönme bileşenleri (serbest dönme, ör. salıncağın ekseni etrafında, esneme değil)
                rot = np.zeros(3)
                if st.torsional:
                    rot += float(th @ ea) * ea
                if st.conical:
                    rot += float(th @ e1) * e1 + float(th @ e2) * e2
                if st.torsional or st.conical:
                    e["rotation"] = rot.tolist()
                    e["moment_magnitude"] = float(np.linalg.norm(m))
                record.append(e)
        for sp, L0 in zip(springs, Ls, strict=True):
            xa, xb = sys.pos(sp.part_i, sp.point_i, R, r), sys.pos(sp.part_j, sp.point_j, R, r)
            L = float(np.linalg.norm(xa - xb))
            u = (xa - xb) / L
            assert sp.stiffness is not None and sp.stiffness.axial is not None
            T = sp.stiffness.axial * (L - L0)
            add_f(sp.part_i, xa, -T * u)
            add_f(sp.part_j, xb, T * u)
            if record is not None:
                record.append({"id": sp.id, "name": sp.name, "kind": "spring", "axial": T, "deflection": L - L0})
        return Q

    def phi(R: list[np.ndarray], r: list[np.ndarray]) -> np.ndarray:
        f: list[float] = []
        for d in rigid_jd:
            f.extend(sys._joint_eqs(d, R, r))
        saved = sys.dd
        sys.dd = keep
        try:
            f += sys._drivers(R, r, position)
        finally:
            sys.dd = saved
        return np.asarray(f, dtype=float)

    R, r = R0, r0
    m = phi(R, r).size
    lam = np.zeros(m)
    scale = max(1.0, sum(float(np.linalg.norm(F)) for _, _, F in Fext))
    it = 0
    res = math.inf
    h = 1e-7
    for step in range(1, MAX_IT + 1):
        it = step
        G = generalized(R, r)
        P = phi(R, r)
        J = np.zeros((m, n6))
        A = np.zeros((n6, n6))
        for c in range(n6):
            dq = np.zeros(n6)
            dq[c] = h
            Rp, rp = sys._apply(R, r, dq)
            Rm, rm = sys._apply(R, r, -dq)
            if m:
                J[:, c] = (phi(Rp, rp) - phi(Rm, rm)) / (2 * h)
            A[:, c] = (generalized(Rp, rp) - generalized(Rm, rm)) / (2 * h)
        Rres = G - J.T @ lam
        res = float(np.max(np.abs(Rres))) if Rres.size else 0.0
        perr = float(np.max(np.abs(P))) if P.size else 0.0
        # kuvvet ölçütü: yükün 1e-7'si; çok sert elemanlarda kuvvetin sayısal çözünürlüğü (k · 1e-14 m) payı
        stiff = float(np.max(np.abs(A))) if A.size else 0.0
        if res < 1e-7 * scale + 1e-14 * stiff and perr < 1e-11:
            break
        # kısıt satırlarını sertlik büyüklüğüne ölçekle: aksi halde çok sert elemanlarda (1e9+) kısıtlar
        # en küçük kareler çözümünde sayısal olarak kaybolur
        sA = max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)
        K = np.block([[A, -sA * J.T], [sA * J, np.zeros((m, m))]])
        rhs = np.concatenate([-Rres, -sA * P])
        x, *_ = np.linalg.lstsq(K, rhs, rcond=None)
        dq, dl = x[:n6], sA * x[n6:]
        if not np.all(np.isfinite(dq)) or float(np.max(np.abs(dq))) > 0.5:
            raise MechanismError(
                "Esneklik çözümü ıraksadı: bir serbestliğe karşı koyan sertlik ya da kısıt yok (ör. yay sertliği eksik)"
            )
        R, r = sys._apply(R, r, dq)
        lam = lam + dl
    else:
        raise MechanismError(f"Esneklik çözümü {MAX_IT} adımda yakınsamadı (kalıntı {res:.3g} N)")
    sys.R, sys.r = R, r
    deflected = sys.state()
    elements: list[dict[str, Any]] = []
    generalized(R, r, elements)
    # rijit jointlerin reaksiyonları ve tutulan sürücüler
    J = np.zeros((m, n6))
    for c in range(n6):
        dq = np.zeros(n6)
        dq[c] = h
        Rp, rp = sys._apply(R, r, dq)
        Rm, rm = sys._apply(R, r, -dq)
        if m:
            J[:, c] = (phi(Rp, rp) - phi(Rm, rm)) / (2 * h)
    reactions: list[dict[str, Any]] = []
    row = 0
    for d in rigid_jd:
        j = d["j"]
        n = JOINT_EQUATIONS[j.type]
        sign, part = (1.0, j.part_i) if j.part_i != sys.ground else (-1.0, j.part_j)
        k = sys.idx[part]
        Qc = -J[row : row + n, 6 * k : 6 * k + 6].T @ lam[row : row + n]
        x = sys.pos(j.part_i, j.point)
        Fj = sign * Qc[3:]
        Mj = sign * (Qc[:3] - np.cross(x - r[k], Qc[3:]))
        e: dict[str, Any] = {
            "id": j.id,
            "name": j.name,
            "type": j.type,
            "force": Fj.tolist(),
            "force_magnitude": float(np.linalg.norm(Fj)),
            "moment": Mj.tolist(),
        }
        if j.type == "link":
            e["axial"] = float(lam[row])
        reactions.append(e)
        row += n
    drivers = []
    for e2 in keep:
        drivers.append({"id": e2["d"].id, "name": e2["d"].name, "force": float(lam[row])})
        row += 1
    msgs = []
    if not springs and any(s.stiffness is None for s in mech.springs):
        msgs.append("Yay elemanlarının sertliği yok: esneklik analizinde serbest kabul edildi")
    return ComplianceResult(rigid_state, deflected, elements, reactions, drivers, it, res, msgs)
