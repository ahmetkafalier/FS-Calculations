"""Sunucu giriş noktası: API + derlenmiş arayüz tek uygulamada (K-018).

Ortam değişkenleri:
- ``VEP_WORKSPACE``: projelerin klasörü (kalıcı disk).
- ``VEP_UI_DIR``: derlenmiş arayüz (``ui/dist``); yoksa yalnız API.
- ``VEP_TEAM_PASSWORD``: takım şifresi; dışarıya açık kurulumda zorunlu say.
- ``VEP_SECRET``: oturum imza anahtarı (isteğe bağlı; yoksa şifreden türetilir).

Docker/VPS: ``uvicorn vep_api.asgi:app --proxy-headers --forwarded-allow-ips '*'``.
cPanel: ``deploy/passenger_wsgi.py``.
"""

from __future__ import annotations

import os
from pathlib import Path

from vep_api.app import app, mount_ui

__all__ = ["app"]

_ui = Path(os.environ.get("VEP_UI_DIR", Path(__file__).resolve().parents[2] / "ui" / "dist"))
if (_ui / "index.html").exists():
    mount_ui(_ui)
