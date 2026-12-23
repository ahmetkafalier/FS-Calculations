#!/bin/sh
# VEP'i yerelde başlatır (macOS/Linux): ilk çalıştırmada sanal ortamı kurar, sonra tarayıcıda açar.
# Gerekli: Python 3.12+. Node.js gerekmez.
set -eu
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' || { echo "Python 3.12+ gerekli"; exit 1; }
  echo "İlk kurulum: sanal ortam oluşturuluyor..."
  "$PY" -m venv .venv
  .venv/bin/python -m pip install -q --upgrade pip
fi
.venv/bin/python -m pip install -q -e ".[api]"
exec .venv/bin/vep serve --workspace calisma_alani --port "${PORT:-8000}" --open
