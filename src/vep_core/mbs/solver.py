"""Joint tabanlı kinematik çözücü (K-023).

Her hareketli gövdenin durumu (R, r): gövdedeki bir noktanın taşıt koordinatı x = R·X₀ + r; X₀ noktanın statik
(tanımdaki) koordinatı. Statik konumda tüm gövdeler R = I, r = 0'dadır; böylece işaretçi noktaların yerel
koordinatları doğrudan tanımdaki koordinatlardır. Şasi (ground) sabittir.

Kısıt denklemleri (Haug, *Computer-Aided Kinematics and Dynamics of Mechanical Systems*, 1989, bölüm 3):
- küresel: xᵢ(P) − xⱼ(P) = 0 (3)
- döner: küresel + (Rᵢa)·(Rⱼb₁) = 0, (Rᵢa)·(Rⱼb₂) = 0 (5); b₁, b₂ ⟂ a
- kardan: küresel + (Rᵢa)·(Rⱼc) = 0 (4); a ⟂ c statikte
- silindirik: eksen paralelliği (2) + (xᵢ(P) − xⱼ(P))·(Rⱼb₁,₂) = 0 (2)
- kayar: silindirik + (Rᵢb₁)·(Rⱼb₂) = 0 (5)
- sabit: küresel + üç yönelim denklemi (6)
- bağlantı çubuğu: |xᵢ(P) − xⱼ(Q)| − L₀ = 0 (1)
Sürücüler birer denklem ekler. Newton: bilinmeyenler gövde başına 6 artım (dönme vektörü ω ile R ← exp(ω)·R,
öteleme ile r ← r + δ); Jacobian sayısal (ileri fark), adım en küçük kareler (gereksiz kısıtlara dayanıklı).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .model import JOINT_EQUATIONS, Mechanism

TOL = 1e-12  # m; kısıt kalıntısı
MAX_IT = 60


def _exp(w: np.ndarray) -> np.ndarray:
    """Dönme vektörü → dönme matrisi (Rodrigues)."""
    th = float(np.linalg.norm(w))
    if th < 1e-15:
        return np.eye(3)
    k = w / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    out: np.ndarray = np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * (K @ K)
    return out


def _perp(a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """a'ya dik iki birim vektör."""
    t = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    b1 = np.cross(a, t)
    b1 /= np.linalg.norm(b1)
    return b1, np.cross(a, b1)


class MechanismError(ValueError):
    """Mekanizma tanımı çözülemez (eksik nokta, yapısal hata, tekil geometri)."""


@dataclass
class Analysis:
    """Statik konumda serbestlik analizi."""

    bodies: int
    equations: int
    gruebler: int  # 6·n − Σ denklem
    rank: int
    dof: int  # 6·n − rank (gerçek serbestlik)
    redundant: int  # denklem − rank
    drivers: int
    messages: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "bodies": self.bodies,
            "equations": self.equations,
            "gruebler": self.gruebler,
            "rank": self.rank,
            "dof": self.dof,
            "redundant": self.redundant,
            "drivers": self.drivers,
            "messages": self.messages,
        }


class System:
    """Bir mekanizmanın sayısal hali. ``coords``: nokta kimliği → statik koordinat (m)."""

    def __init__(self, mech: Mechanism, coords: Mapping[str, Any]) -> None:
        errs = mech.check()
        if errs:
            raise MechanismError("; ".join(errs))
        self.mech = mech
        self.X: dict[str, np.ndarray] = {}
        for p in mech.points:
            v = coords.get(p.id)
            if v is None:
                raise MechanismError(f"Nokta {p.id} ({p.name}) için koordinat yok")
            self.X[p.id] = np.asarray(v, dtype=float)
        self.ground = next(p.id for p in mech.parts if p.ground)
        self.bodies = [p.id for p in mech.parts if not p.ground]
        self.idx = {b: k for k, b in enumerate(self.bodies)}
        self.n = len(self.bodies)
        self._prep()
        self.R = [np.eye(3) for _ in self.bodies]
        self.r = [np.zeros(3) for _ in self.bodies]

    # -- hazırlık: eksenler ve sabit boylar
    def _axis(self, ab: tuple[str, str], what: str) -> np.ndarray:
        d = self.X[ab[1]] - self.X[ab[0]]
        n = float(np.linalg.norm(d))
        if n < 1e-6:
            raise MechanismError(f"{what}: eksen noktaları çakışıyor ({ab[0]}, {ab[1]})")
        out: np.ndarray = d / n
        return out

    def _prep(self) -> None:
        self.jd: list[dict[str, Any]] = []
        for j in self.mech.joints:
            d: dict[str, Any] = {"j": j}
            if j.axis is not None:
                a = self._axis(j.axis, f"Joint {j.id}")
                d["a"] = a
                d["b1"], d["b2"] = _perp(a)
            if j.type == "universal":
                assert j.axis_j is not None
                c = self._axis(j.axis_j, f"Joint {j.id}")
                if abs(float(d["a"] @ c)) > 1e-6:
                    raise MechanismError(f"Joint {j.id}: kardan eksenleri statikte dik olmalı")
                d["c"] = c
            if j.type == "link":
                assert j.point_j is not None
                L0 = float(np.linalg.norm(self.X[j.point] - self.X[j.point_j]))
                if L0 < 1e-6:
                    raise MechanismError(f"Joint {j.id}: bağlantı çubuğu uçları çakışıyor")
                d["L0"] = L0
            self.jd.append(d)
        jmap = {j.id: k for k, j in enumerate(self.mech.joints)}
        self.dd: list[dict[str, Any]] = []
        for dr in self.mech.drivers:
            e: dict[str, Any] = {"d": dr}
            if dr.kind == "joint_slide":
                e["jd"] = self.jd[jmap[dr.joint or ""]]
            self.dd.append(e)

    # -- durum
    def _Rr(self, part: str, R: list[np.ndarray], r: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        if part == self.ground:
            return np.eye(3), np.zeros(3)
        k = self.idx[part]
        return R[k], r[k]

    def pos(
        self, part: str, point: str, R: list[np.ndarray] | None = None, r: list[np.ndarray] | None = None
    ) -> np.ndarray:
        Rk, rk = self._Rr(part, R if R is not None else self.R, r if r is not None else self.r)
        out: np.ndarray = Rk @ self.X[point] + rk
        return out

    # -- denklemler
    def _constraints(self, R: list[np.ndarray], r: list[np.ndarray]) -> list[float]:
        out: list[float] = []
        for d in self.jd:
            out.extend(self._joint_eqs(d, R, r))
        return out

    def _joint_eqs(self, d: dict[str, Any], R: list[np.ndarray], r: list[np.ndarray]) -> list[float]:
        """Bir jointin kısıt denklemleri (JOINT_EQUATIONS sırasıyla)."""
        j = d["j"]
        Ri, ri = self._Rr(j.part_i, R, r)
        Rj, rj = self._Rr(j.part_j, R, r)
        if j.type == "link":
            xi = Ri @ self.X[j.point] + ri
            xj = Rj @ self.X[j.point_j] + rj
            return [float(np.linalg.norm(xi - xj)) - d["L0"]]
        out: list[float] = []
        xi = Ri @ self.X[j.point] + ri
        xj = Rj @ self.X[j.point] + rj
        t = j.type
        if t in ("spherical", "revolute", "universal", "fixed"):
            out.extend((xi - xj).tolist())
        if t in ("revolute", "cylindrical", "translational", "fixed"):
            ai = Ri @ d["a"]
            out.append(float(ai @ (Rj @ d["b1"])))
            out.append(float(ai @ (Rj @ d["b2"])))
        if t in ("cylindrical", "translational"):
            dx = xi - xj
            out.append(float(dx @ (Rj @ d["b1"])))
            out.append(float(dx @ (Rj @ d["b2"])))
        if t in ("translational", "fixed"):
            out.append(float((Ri @ d["b1"]) @ (Rj @ d["b2"])))
        if t == "universal":
            out.append(float((Ri @ d["a"]) @ (Rj @ d["c"])))
        return out

    def _drivers(self, R: list[np.ndarray], r: list[np.ndarray], s: Mapping[str, float]) -> list[float]:
        out: list[float] = []
        for e in self.dd:
            dr = e["d"]
            v = float(s.get(dr.id, 0.0))
            if dr.kind == "point_coord":
                k = "xyz".index(dr.axis)
                x = self.pos(dr.part, dr.point, R, r)
                out.append(float(x[k] - self.X[dr.point][k]) - v)
            else:
                jd = e["jd"]
                j = jd["j"]
                xi = self.pos(j.part_i, j.point, R, r)
                xj = self.pos(j.part_j, j.point, R, r)
                Rj, _ = self._Rr(j.part_j, R, r)
                out.append(float((xi - xj) @ (Rj @ jd["a"])) - v)
        return out

    def _residual(self, R: list[np.ndarray], r: list[np.ndarray], s: Mapping[str, float] | None) -> np.ndarray:
        f = self._constraints(R, r)
        if s is not None:
            f += self._drivers(R, r, s)
        return np.asarray(f, dtype=float)

    @staticmethod
    def _apply(R: list[np.ndarray], r: list[np.ndarray], dq: np.ndarray) -> tuple[list[np.ndarray], list[np.ndarray]]:
        R2 = [_exp(dq[6 * k : 6 * k + 3]) @ R[k] for k in range(len(R))]
        r2 = [r[k] + dq[6 * k + 3 : 6 * k + 6] for k in range(len(r))]
        return R2, r2

    def _jac(
        self, R: list[np.ndarray], r: list[np.ndarray], s: Mapping[str, float] | None, f0: np.ndarray
    ) -> np.ndarray:
        h = 1e-7
        J = np.zeros((f0.size, 6 * self.n))
        for c in range(6 * self.n):
            dq = np.zeros(6 * self.n)
            dq[c] = h
            R2, r2 = self._apply(R, r, dq)
            J[:, c] = (self._residual(R2, r2, s) - f0) / h
        return J

    # -- analiz
    def analyse(self) -> Analysis:
        R = [np.eye(3) for _ in self.bodies]
        r = [np.zeros(3) for _ in self.bodies]
        f0 = self._residual(R, r, None)
        m = int(sum(JOINT_EQUATIONS[j.type] for j in self.mech.joints))
        if self.n == 0:
            return Analysis(0, m, -m, 0, 0, m, len(self.dd), ["Hareketli parça yok"])
        J = self._jac(R, r, None, f0) if m else np.zeros((0, 6 * self.n))
        sv = np.linalg.svd(J, compute_uv=False) if m else np.zeros(0)
        rank = int(np.sum(sv > 1e-6 * (sv[0] if sv.size else 1.0))) if m else 0
        a = Analysis(
            bodies=self.n,
            equations=m,
            gruebler=6 * self.n - m,
            rank=rank,
            dof=6 * self.n - rank,
            redundant=m - rank,
            drivers=len(self.dd),
        )
        if float(np.max(np.abs(f0))) > 1e-9 if f0.size else False:
            a.messages.append("Statik konum kısıtları sağlamıyor (tanımdaki noktalar tutarsız)")
        if a.redundant:
            a.messages.append(
                f"{a.redundant} gereksiz kısıt: bazı denklemler birbirini tekrar ediyor. Kinematik çözülür; "
                "yük çözümünde reaksiyonlar belirsiz olur."
            )
        if a.dof > a.drivers:
            a.messages.append(
                f"{a.dof - a.drivers} serbestlik sürücüsüz. Çözücü en küçük hareketi seçer; ör. iki küresel mafsallı "
                "bir çubuğun kendi ekseni etrafında dönmesi zararsızdır, değilse sürücü ekle."
            )
        if a.drivers > a.dof:
            a.messages.append(f"Sürücü sayısı ({a.drivers}) serbestlikten ({a.dof}) fazla: mekanizma aşırı sürülmüş")
        return a

    # -- çözüm
    def solve(self, s: Mapping[str, float]) -> bool:
        """Sürücü değerleri ``s`` için kısıtları çözer; başlangıç mevcut durum (süreklilik). Başarıda True."""
        R, r = self.R, self.r
        J: np.ndarray | None = None
        prev = math.inf
        for _ in range(MAX_IT):
            f = self._residual(R, r, s)
            err = float(np.max(np.abs(f))) if f.size else 0.0
            if err < TOL:
                self.R, self.r = R, r
                return True
            # Jacobian'ı yalnız yakınsama yavaşlayınca yenile (değiştirilmiş Newton); kalıntı ölçütü aynı
            if J is None or err > 0.25 * prev:
                J = self._jac(R, r, s, f)
            prev = err
            dq, *_ = np.linalg.lstsq(J, -f, rcond=None)
            R, r = self._apply(R, r, dq)
            if not np.all(np.isfinite(dq)) or float(np.max(np.abs(dq))) > 1.0:
                return False
        f = self._residual(R, r, s)
        if float(np.max(np.abs(f))) < 1e-10:
            self.R, self.r = R, r
            return True
        return False

    def reset(self) -> None:
        self.R = [np.eye(3) for _ in self.bodies]
        self.r = [np.zeros(3) for _ in self.bodies]

    # -- çıktılar
    def part_points(self) -> dict[str, list[str]]:
        """Her parçanın taşıdığı noktalar (joint, ölçüm, teker ve sürücülerden)."""
        out: dict[str, list[str]] = {p.id: [] for p in self.mech.parts}

        def add(part: str | None, pt: str | None) -> None:
            if part is not None and pt is not None and pt not in out[part]:
                out[part].append(pt)

        for j in self.mech.joints:
            add(j.part_i, j.point)
            add(j.part_j, j.point_j if j.type == "link" else j.point)
            if j.axis:
                add(j.part_j if j.type != "universal" else j.part_i, j.axis[1])
        for m in self.mech.measures:
            add(m.part_i, m.point_i)
            add(m.part_j, m.point_j)
        if self.mech.wheel:
            add(self.mech.wheel.part, self.mech.wheel.center)
        for d in self.mech.drivers:
            add(d.part, d.point)
        return out

    def state(self) -> dict[str, Any]:
        """Mevcut konumda parçaların noktaları, teker açıları ve ölçümler."""
        pts = {part: {p: self.pos(part, p).tolist() for p in ps} for part, ps in self.part_points().items()}
        out: dict[str, Any] = {"points": pts, "measures": {}}
        w = self.mech.wheel
        if w is not None:
            Rk, _ = self._Rr(w.part, self.R, self.r)
            s0 = self.X[w.spin_axis_point] - self.X[w.center]
            S = Rk @ (s0 / np.linalg.norm(s0))
            W = self.pos(w.part, w.center)
            out["wheel"] = {
                "center": W.tolist(),
                "spin_axis": S.tolist(),
                "toe": math.atan2(-S[0], S[1]),
                "camber": math.asin(max(-1.0, min(1.0, -S[2]))),
            }
        for m in self.mech.measures:
            xi = self.pos(m.part_i, m.point_i)
            if m.kind == "distance":
                assert m.part_j is not None and m.point_j is not None
                out["measures"][m.id] = float(np.linalg.norm(xi - self.pos(m.part_j, m.point_j)))
            else:
                out["measures"][m.id] = xi.tolist()
        return out


def sweep(
    sys: System, driver: str, values: list[float], fixed: Mapping[str, float] | None = None
) -> list[dict[str, Any] | None]:
    """Bir sürücüyü ``values`` boyunca süpürür (diğerleri ``fixed``ta). Statikten iki yöne süreklilikle ilerler."""
    fixed = dict(fixed or {})
    out: list[dict[str, Any] | None] = [None] * len(values)
    order = sorted(range(len(values)), key=lambda k: abs(values[k]))
    start = order[0]
    sys.reset()
    if not sys.solve({**fixed, driver: values[start]}):
        return out
    base_R, base_r = sys.R, sys.r
    out[start] = sys.state()
    for direction in (1, -1):
        sys.R, sys.r = base_R, base_r
        k = start + direction
        while 0 <= k < len(values):
            if not sys.solve({**fixed, driver: values[k]}):
                break
            out[k] = sys.state()
            k += direction
    return out


@dataclass
class LoadResult:
    """Yük çözümü (K-024). Kuvvetler N, momentler N·m, taşıt ekseninde.

    - joints: her joint için ``force`` ve ``moment``: j parçasının i parçasına uyguladığı kuvvet ve joint noktasında
      moment; bağlantı çubuğunda ayrıca ``axial`` (+ çekme).
    - springs: yay elemanlarının eksenel kuvveti (+ çekme).
    - drivers: tutulan sürücülerin taşıdığı genelleştirilmiş kuvvet (kayar sürücüde eksen boyunca N).
    """

    joints: list[dict[str, Any]]
    springs: list[dict[str, Any]]
    drivers: list[dict[str, Any]]
    residual: float
    redundant: int
    messages: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "joints": self.joints,
            "springs": self.springs,
            "drivers": self.drivers,
            "residual": self.residual,
            "redundant": self.redundant,
            "messages": self.messages,
        }


def _loads(
    sys: System,
    position: Mapping[str, float],
    forces: list[tuple[str, str, tuple[float, float, float]]],
    held: list[str],
) -> LoadResult:
    """Statik denge: konum ``position`` sürücüleriyle çözülür; yay elemanları o konumdaki boylarında rijit, ``held``
    sürücüler kısıt olarak kalır, diğer sürücüler kalkar. Jᵀλ = Q en küçük karelerle çözülür (Haug 1989, bölüm 6).

    ``forces``: (parça, nokta, kuvvet N) — parçadaki noktaya uygulanan dış kuvvet.
    """
    if not sys.solve(position):
        raise MechanismError("Yük çözümü için konum çözülemedi")
    springs = sys.mech.springs
    Ls = [float(np.linalg.norm(sys.pos(s.part_i, s.point_i) - sys.pos(s.part_j, s.point_j))) for s in springs]
    keep = [e for e in sys.dd if e["d"].id in held]

    def eqs(R: list[np.ndarray], r: list[np.ndarray]) -> np.ndarray:
        f = sys._constraints(R, r)
        for sp, L0 in zip(springs, Ls, strict=True):
            xi = sys.pos(sp.part_i, sp.point_i, R, r)
            xj = sys.pos(sp.part_j, sp.point_j, R, r)
            f.append(float(np.linalg.norm(xi - xj)) - L0)
        saved = sys.dd
        sys.dd = keep
        try:
            f += sys._drivers(R, r, position)
        finally:
            sys.dd = saved
        return np.asarray(f, dtype=float)

    R0, r0 = sys.R, sys.r
    n6 = 6 * sys.n
    m = eqs(R0, r0).size
    J = np.zeros((m, n6))
    h = 1e-6
    for c in range(n6):
        dq = np.zeros(n6)
        dq[c] = h
        Rp, rp = sys._apply(R0, r0, dq)
        Rm, rm = sys._apply(R0, r0, -dq)
        J[:, c] = (eqs(Rp, rp) - eqs(Rm, rm)) / (2 * h)
    # dış kuvvetlerin genelleştirilmiş karşılığı: δx = ω × (x − r) + δr → Q = [(x − r) × F; F]
    Q = np.zeros(n6)
    for part, point, F in forces:
        if part == sys.ground:
            continue
        k = sys.idx[part]
        x = sys.pos(part, point)
        Fv = np.asarray(F, dtype=float)
        Q[6 * k : 6 * k + 3] += np.cross(x - r0[k], Fv)
        Q[6 * k + 3 : 6 * k + 6] += Fv
    lam, *_ = np.linalg.lstsq(J.T, Q, rcond=None)
    res = float(np.linalg.norm(J.T @ lam - Q))
    sv = np.linalg.svd(J, compute_uv=False)
    rank = int(np.sum(sv > 1e-9 * (sv[0] if sv.size else 1.0)))
    msgs: list[str] = []
    scale = max(1.0, float(np.linalg.norm(Q)))
    if res > 1e-6 * scale:
        msgs.append(
            "Mekanizma bu yükü taşıyamıyor: yüke karşı koyan eleman yok (serbestlik kaldı). Tekerlek yolunu taşıyacak "
            "bir yay elemanı (ör. yay-damper ya da pushrod) gerekli."
        )
    redundant = m - rank
    if redundant:
        msgs.append(
            f"{redundant} gereksiz kısıt: joint reaksiyonları tek değil; gösterilen, en küçük normlu çözüm. "
            "Gerçek paylaşım eleman esnekliğine bağlıdır."
        )

    def reaction(rows: slice, part_i: str, part_j: str, P: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """j'nin i'ye uyguladığı kuvvet ve P noktasında moment."""
        sign, part = (1.0, part_i) if part_i != sys.ground else (-1.0, part_j)
        k = sys.idx[part]
        Qc = -J[rows, 6 * k : 6 * k + 6].T @ lam[rows]
        Mo, F = Qc[:3], Qc[3:]
        M = Mo - np.cross(P - r0[k], F)
        return sign * F, sign * M

    joints_out: list[dict[str, Any]] = []
    row = 0
    for j in sys.mech.joints:
        n = JOINT_EQUATIONS[j.type]
        rows = slice(row, row + n)
        P = sys.pos(j.part_i, j.point)
        Fj, M = reaction(rows, j.part_i, j.part_j, P)
        e: dict[str, Any] = {
            "id": j.id,
            "name": j.name,
            "type": j.type,
            "part_i": j.part_i,
            "part_j": j.part_j,
            "force": Fj.tolist(),
            "moment": M.tolist(),
            "force_magnitude": float(np.linalg.norm(Fj)),
        }
        if j.type == "link":
            e["axial"] = float(lam[row])
        joints_out.append(e)
        row += n
    springs_out = []
    for sp, L0 in zip(springs, Ls, strict=True):
        springs_out.append({"id": sp.id, "name": sp.name, "axial": float(lam[row]), "length": L0})
        row += 1
    drivers_out = []
    for e in keep:
        drivers_out.append({"id": e["d"].id, "name": e["d"].name, "force": float(lam[row])})
        row += 1
    return LoadResult(joints_out, springs_out, drivers_out, res, redundant, msgs)


def static_loads(
    sys: System,
    position: Mapping[str, float],
    forces: list[tuple[str, str, tuple[float, float, float]]],
    held: list[str] | None = None,
) -> LoadResult:
    """Genel giriş: konum sürücüleri, dış kuvvetler, kısıt olarak tutulacak sürücüler (varsayılan: hiçbiri)."""
    sys.reset()
    return _loads(sys, position, forces, list(held or []))
