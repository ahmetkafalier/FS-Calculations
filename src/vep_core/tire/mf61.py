"""Pacejka Magic Formula 6.1, saf kayma (pure slip) yanal ve boyuna kuvvet.

Kaynak: H. B. Pacejka, *Tire and Vehicle Dynamics*, 3. baskı (2012), bölüm 4.3.2, denklemler (4.E1)–(4.E30);
MF-Tyre/MF-Swift 6.1 parametre adlandırması (.tir).

Kapsam ve varsayımlar
  - Saf kayma: birleşik kayma (combined slip) ve dönüş kayması (turn slip) yok, ζ0..ζ8 = 1.
  - Kararlı durum; hız etkisi ve gevşeme uzunluğu yok.
  - Birimler SI: kuvvet N, açı rad, basınç Pa. Kayma açısı tanımı α* = tan(α) (Vcx > 0).
  - Eksen takımı dosyanınkiyle aynıdır (TYDEX/ISO-W uyarlaması); işaret yorumu ``fy`` belgesinde.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .tir import TirFile, parse_tir

__all__ = ["MF61Tire", "ValidityIssue"]

_EPS = 1e-9


@dataclass(frozen=True)
class ValidityIssue:
    quantity: str
    value: float
    lo: float
    hi: float

    def message(self) -> str:
        rng = f"{self.lo:.4g} … {self.hi:.4g}"
        return f"{self.quantity} = {self.value:.4g}, lastik modelinin geçerlilik aralığı dışında ({rng})"


@dataclass(frozen=True)
class MF61Tire:
    """Bir .tir dosyasından kurulan MF 6.1 lastik. Değiştirilemez."""

    p: dict[str, float]
    name: str = ""
    lean_sign: int = field(default=0, compare=False)

    # ------------------------------------------------------------------ kurulum
    @classmethod
    def from_tir(cls, tir: TirFile | str) -> MF61Tire:
        t = parse_tir(tir) if isinstance(tir, str) else tir
        ftype = t.text("FILE_TYPE")
        fittyp = t.get("FITTYP", 0)
        if ftype != "tir" or int(fittyp) not in (61, 62):
            raise ValueError(f"MF 6.1 .tir dosyası bekleniyor (FILE_TYPE='tir', FITTYP=61); bulunan {ftype}, {fittyp}")
        p: dict[str, float] = {}
        for sec in t.sections.values():
            for k, v in sec.items():
                if isinstance(v, float):
                    p[k] = v
        # ölçekleme katsayıları dosyada yoksa 1
        for lam in (
            "LFZO",
            "LMUX",
            "LMUY",
            "LKX",
            "LKY",
            "LKYC",
            "LCX",
            "LCY",
            "LEX",
            "LEY",
            "LHX",
            "LHY",
            "LVX",
            "LVY",
        ):
            p.setdefault(lam, 1.0)
        name = next((c.split(":", 1)[1].strip() for c in t.comments if c.upper().startswith("FILE_NAME")), "")
        tire = cls(p=p, name=name)
        # "virajın merkezine doğru yatma" işaretini veriden belirle (bkz. lateral_mirrored)
        a, fz, g = math.radians(10), tire.fz0, math.radians(2)
        s = 1 if tire._mirror(a, fz, g) > tire._mirror(a, fz, -g) else -1
        object.__setattr__(tire, "lean_sign", s)
        return tire

    # ------------------------------------------------------------------ yardımcılar
    @property
    def fz0(self) -> float:
        return self.p["FNOMIN"] * self.p["LFZO"]

    @property
    def vertical_stiffness(self) -> float:
        return self.p["VERTICAL_STIFFNESS"]

    @property
    def unloaded_radius(self) -> float:
        return self.p["UNLOADED_RADIUS"]

    @property
    def nominal_pressure(self) -> float:
        return self.p["NOMPRES"]

    def _d(self, fz: float, pressure: float | None) -> tuple[float, float]:
        dfz = (fz - self.fz0) / self.fz0
        dpi = 0.0 if pressure is None else (pressure - self.p["NOMPRES"]) / self.p["NOMPRES"]
        return dfz, dpi

    @staticmethod
    def _lam_prime(lam_star: float, amu: float = 10.0) -> float:
        # (4.E8) λ'μ = Aμ λ*μ / (1 + (Aμ − 1) λ*μ)
        return amu * lam_star / (1 + (amu - 1) * lam_star)

    def validity(
        self, fz: float, gamma: float = 0.0, pressure: float | None = None, alpha: float | None = None
    ) -> list[ValidityIssue]:
        p, out = self.p, []
        if "FZMIN" in p and not (p["FZMIN"] <= fz <= p["FZMAX"]):
            out.append(ValidityIssue("Fz [N]", fz, p["FZMIN"], p["FZMAX"]))
        if "CAMMIN" in p and not (p["CAMMIN"] <= gamma <= p["CAMMAX"]):
            out.append(ValidityIssue("kamber [rad]", gamma, p["CAMMIN"], p["CAMMAX"]))
        if pressure is not None and "PRESMIN" in p and not (p["PRESMIN"] <= pressure <= p["PRESMAX"]):
            out.append(ValidityIssue("basınç [Pa]", pressure, p["PRESMIN"], p["PRESMAX"]))
        if alpha is not None and "ALPMIN" in p and not (p["ALPMIN"] <= alpha <= p["ALPMAX"]):
            out.append(ValidityIssue("kayma açısı [rad]", alpha, p["ALPMIN"], p["ALPMAX"]))
        return out

    # ------------------------------------------------------------------ yanal kuvvet
    def cornering_stiffness(self, fz: float, gamma: float = 0.0, pressure: float | None = None) -> float:
        """K_yα [N/rad] (4.E25), işareti pozitif. Viraj katılığı: Fy–α eğrisinin kaydırılmış orijindeki eğimi."""
        p = self.p
        _, dpi = self._d(fz, pressure)
        gs = math.sin(gamma)
        k = (
            p["PKY1"]
            * self.fz0
            * (1 + p["PPY1"] * dpi)
            * (1 - p["PKY3"] * abs(gs))
            * math.sin(
                p["PKY4"] * math.atan(fz / ((p["PKY2"] + p["PKY5"] * gs * gs) * (1 + p["PPY2"] * dpi) * self.fz0))
            )
            * p["LKY"]
        )
        return abs(k)

    def _fy_terms(self, fz: float, gamma: float, pressure: float | None) -> dict[str, float]:
        p = self.p
        dfz, dpi = self._d(fz, pressure)
        gs = math.sin(gamma)
        lmu_y = self._lam_prime(p["LMUY"])
        mu_y = (
            (p["PDY1"] + p["PDY2"] * dfz)
            * (1 + p["PPY3"] * dpi + p["PPY4"] * dpi * dpi)
            * (1 - p["PDY3"] * gs * gs)
            * p["LMUY"]
        )
        kya = (
            p["PKY1"]
            * self.fz0
            * (1 + p["PPY1"] * dpi)
            * (1 - p["PKY3"] * abs(gs))
            * math.sin(
                p["PKY4"] * math.atan(fz / ((p["PKY2"] + p["PKY5"] * gs * gs) * (1 + p["PPY2"] * dpi) * self.fz0))
            )
            * p["LKY"]
        )
        kyg0 = fz * (p["PKY6"] + p["PKY7"] * dfz) * (1 + p["PPY5"] * dpi) * p["LKYC"]
        svyg = fz * (p["PVY3"] + p["PVY4"] * dfz) * gs * p["LKYC"] * lmu_y
        svy = fz * (p["PVY1"] + p["PVY2"] * dfz) * p["LVY"] * lmu_y + svyg
        shy = (p["PHY1"] + p["PHY2"] * dfz) * p["LHY"] + (kyg0 * gs - svyg) / (kya if abs(kya) > _EPS else _EPS)
        cy = p["PCY1"] * p["LCY"]
        dy = mu_y * fz
        return {"dfz": dfz, "gs": gs, "mu": mu_y, "kya": kya, "svy": svy, "svyg": svyg, "shy": shy, "cy": cy, "dy": dy}

    def fy(self, alpha: float, fz: float, gamma: float = 0.0, pressure: float | None = None) -> float:
        """Saf kayma yanal kuvvet F_y0 [N] (4.E19). Dosyanın eksen takımında, işaretli."""
        if fz <= 0:
            return 0.0
        p, t = self.p, self._fy_terms(fz, gamma, pressure)
        ay = math.tan(alpha) + t["shy"]
        ey = min(
            1.0,
            (p["PEY1"] + p["PEY2"] * t["dfz"])
            * (1 + p["PEY5"] * t["gs"] ** 2 - (p["PEY3"] + p["PEY4"] * t["gs"]) * math.copysign(1.0, ay))
            * p["LEY"],
        )
        by = t["kya"] / (t["cy"] * t["dy"] + _EPS)
        return t["dy"] * math.sin(t["cy"] * math.atan(by * ay - ey * (by * ay - math.atan(by * ay)))) + t["svy"]

    def _mirror(self, alpha: float, fz: float, gamma: float, pressure: float | None = None) -> float:
        return 0.5 * (abs(self.fy(-alpha, fz, gamma, pressure)) + abs(self.fy(alpha, fz, -gamma, pressure)))

    def lateral_mirrored(self, alpha: float, fz: float, lean: float = 0.0, pressure: float | None = None) -> float:
        """Sol ve sağ lastiğin ortalaması olarak yanal kuvvet büyüklüğü [N].

        Bir araçta sol ve sağ lastik birbirinin ayna görüntüsüdür; iki yöne dönüşün ortalaması konisite ve ply-steer
        kaymalarını götürür, kamber etkisini korur. ``lean``: tekerin virajın merkezine doğru yatıklığı [rad]
        (dış tekerde negatif kamber = pozitif lean).
        """
        if fz <= 0:
            return 0.0
        return self._mirror(abs(alpha), fz, self.lean_sign * lean, pressure)

    def lateral_peak_mirrored(self, fz: float, lean: float = 0.0, pressure: float | None = None) -> float:
        """``lateral_mirrored``'ın tepe değeri [N], kapalı biçimde.

        C_y ≥ 1 ve E_y ≤ 1 iken sin(·) ±1'e ulaşır, tepe D_y + S_Vy olur. İki yönün ortalamasında S_Vy'nin kamberden
        bağımsız kısmı götürülür, kamber kaynaklı kısmı (S_Vyγ) kalır.
        """
        if fz <= 0:
            return 0.0
        g = self.lean_sign * lean
        t = self._fy_terms(fz, g, pressure)
        if t["cy"] < 1.0:  # tepe analitik değil; sayısal ara
            return max(self.lateral_mirrored(math.radians(x / 4), fz, lean, pressure) for x in range(1, 240))
        # α < 0 için tepe −σ·D + S_Vy(g); ayna lastikte (α > 0, −g) tepe σ·D + S_Vy(−g); σ = işaret(K_yα)
        sig = math.copysign(1.0, t["kya"])
        t2 = self._fy_terms(fz, -g, pressure)
        return 0.5 * (abs(-sig * t["dy"] + t["svy"]) + abs(sig * t2["dy"] + t2["svy"]))

    # ------------------------------------------------------------------ boyuna kuvvet
    def _fx_terms(self, fz: float, gamma: float, pressure: float | None) -> dict[str, float]:
        p = self.p
        dfz, dpi = self._d(fz, pressure)
        mu_x = (
            (p["PDX1"] + p["PDX2"] * dfz)
            * (1 + p["PPX3"] * dpi + p["PPX4"] * dpi * dpi)
            * (1 - p["PDX3"] * gamma * gamma)
            * p["LMUX"]
        )
        kxk = (
            fz
            * (p["PKX1"] + p["PKX2"] * dfz)
            * math.exp(p["PKX3"] * dfz)
            * (1 + p["PPX1"] * dpi + p["PPX2"] * dpi * dpi)
            * p["LKX"]
        )
        svx = fz * (p["PVX1"] + p["PVX2"] * dfz) * p["LVX"] * self._lam_prime(p["LMUX"])
        return {
            "dfz": dfz,
            "mu": mu_x,
            "kxk": kxk,
            "svx": svx,
            "dx": mu_x * fz,
            "cx": p["PCX1"] * p["LCX"],
            "shx": (p["PHX1"] + p["PHX2"] * dfz) * p["LHX"],
        }

    def fx(self, kappa: float, fz: float, gamma: float = 0.0, pressure: float | None = None) -> float:
        """Saf kayma boyuna kuvvet F_x0 [N] (4.E9). κ > 0 çekiş, κ < 0 fren."""
        if fz <= 0:
            return 0.0
        p, t = self.p, self._fx_terms(fz, gamma, pressure)
        kx = kappa + t["shx"]
        ex = min(
            1.0,
            (p["PEX1"] + p["PEX2"] * t["dfz"] + p["PEX3"] * t["dfz"] ** 2)
            * (1 - p["PEX4"] * math.copysign(1.0, kx))
            * p["LEX"],
        )
        bx = t["kxk"] / (t["cx"] * t["dx"] + _EPS)
        return t["dx"] * math.sin(t["cx"] * math.atan(bx * kx - ex * (bx * kx - math.atan(bx * kx)))) + t["svx"]

    def longitudinal_peak(self, fz: float, braking: bool, gamma: float = 0.0, pressure: float | None = None) -> float:
        """Tepe boyuna kuvvet büyüklüğü [N]: fren D_x − S_Vx, çekiş D_x + S_Vx (C_x ≥ 1 iken)."""
        if fz <= 0:
            return 0.0
        t = self._fx_terms(fz, gamma, pressure)
        if t["cx"] < 1.0:
            ks = [x / 400 for x in range(1, 400)]
            return max(abs(self.fx(-k if braking else k, fz, gamma, pressure)) for k in ks)
        return max(0.0, t["dx"] - t["svx"] if braking else t["dx"] + t["svx"])
