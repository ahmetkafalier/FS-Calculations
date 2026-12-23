"""Takım şifresi: kullanıcı sistemi yok, takımın tek bir ortak şifresi var (K-018).

``VEP_TEAM_PASSWORD`` tanımlıysa API uçları oturum çerezi ister; tanımlı değilse koruma kapalıdır (yerel kullanım).
Çerez durumsuzdur: ``<son geçerlilik zamanı>.<HMAC-SHA256>``. İmza anahtarı ``VEP_SECRET`` (yoksa şifreden türetilir;
şifre değişince bütün oturumlar düşer). Şifre denemeleri IP başına sınırlıdır.

Kim değişiklik yaptığını kullanıcı hesabı değil, revizyondaki "Yapan" alanı söyler: herkes aynı şifreyle girer.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time

from fastapi import Request

__all__ = [
    "COOKIE",
    "check_password",
    "enabled",
    "is_data_path",
    "is_protected_path",
    "issue",
    "rate_limited",
    "record_failure",
    "valid",
]

COOKIE = "vep_session"
SESSION_S = 30 * 24 * 3600
# Arayüz dosyaları ve sağlık kontrolü açık; veri taşıyan bütün uçlar korunur.
_PROTECTED = ("/projects", "/view", "/catalog", "/modules", "/requirements", "/tires", "/placeholder-sets")
_MAX_FAIL, _WINDOW_S = 8, 15 * 60
_fails: dict[str, list[float]] = {}
_lock = threading.Lock()


def _password() -> str | None:
    p = os.environ.get("VEP_TEAM_PASSWORD", "")
    return p or None


def enabled() -> bool:
    return _password() is not None


def _key() -> bytes:
    s = os.environ.get("VEP_SECRET") or ("vep:" + (_password() or ""))
    return hashlib.sha256(s.encode()).digest()


def _sign(exp: int) -> str:
    return hmac.new(_key(), str(exp).encode(), hashlib.sha256).hexdigest()


def issue(now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + SESSION_S)
    return f"{exp}.{_sign(exp)}"


def valid(token: str | None, now: float | None = None) -> bool:
    if not enabled():
        return True
    if not token or "." not in token:
        return False
    exp_s, sig = token.split(".", 1)
    try:
        exp = int(exp_s)
    except ValueError:
        return False
    return exp > (time.time() if now is None else now) and hmac.compare_digest(sig, _sign(exp))


def check_password(given: str) -> bool:
    p = _password()
    return p is not None and hmac.compare_digest(given.encode(), p.encode())


def is_data_path(path: str) -> bool:
    return path.startswith(_PROTECTED)


def is_protected_path(path: str) -> bool:
    return enabled() and is_data_path(path)


def _client(req: Request) -> str:
    # Ters vekil arkasında gerçek IP; vekil yoksa bağlantının IP'si
    fwd = req.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (req.client.host if req.client else "?")


def rate_limited(req: Request, now: float | None = None) -> bool:
    t = time.time() if now is None else now
    with _lock:
        recent = [x for x in _fails.get(_client(req), []) if t - x < _WINDOW_S]
        _fails[_client(req)] = recent
        return len(recent) >= _MAX_FAIL


def record_failure(req: Request, now: float | None = None) -> None:
    with _lock:
        _fails.setdefault(_client(req), []).append(time.time() if now is None else now)


def reset_failures() -> None:
    with _lock:
        _fails.clear()
