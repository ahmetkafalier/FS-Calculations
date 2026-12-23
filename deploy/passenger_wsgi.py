"""cPanel "Setup Python App" (Phusion Passenger) giriş noktası.

Passenger WSGI bekler, VEP ASGI'dir (FastAPI): a2wsgi köprüsü kullanılır. Kurulum adımları docs/KURULUM.md'de.
Bu dosya uygulama kök klasörüne (Application root) kopyalanır.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("VEP_WORKSPACE", str(ROOT / "workspace"))
os.environ.setdefault("VEP_UI_DIR", str(ROOT / "ui" / "dist"))

from a2wsgi import ASGIMiddleware  # noqa: E402

from vep_api.asgi import app  # noqa: E402

application = ASGIMiddleware(app)
