#!/usr/bin/env bash
# Learnix AI - one-time setup after cloning (macOS / Linux):  bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"
PY=""
for c in python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,12) else 1)'; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "Python 3.10-3.12 is required (https://www.python.org/downloads/)"; exit 1; }
command -v node >/dev/null || { echo "Node.js 18+ is required (https://nodejs.org/)"; exit 1; }
echo "==> Backend packages ($($PY --version))"
[ -x backend/.venv/bin/python ] || "$PY" -m venv backend/.venv
backend/.venv/bin/python -m pip install -q --upgrade pip
backend/.venv/bin/python -m pip install -q -r backend/requirements.txt
echo "==> Frontend packages and build"
(cd frontend && { [ -f package-lock.json ] && npm ci --no-audit --no-fund || npm install --no-audit --no-fund; } && npm run build)
if [ ! -f .env ]; then
  KEY=$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')
  sed "s|^SECRET_KEY=.*|SECRET_KEY=$KEY|" .env.example > .env
  echo "==> Created .env with a new SECRET_KEY"
fi
(cd backend && .venv/bin/python -c "from app.core.database import init_db; init_db()")
echo
echo "Setup complete. Start with:  bash start.sh   then open http://localhost:8000"
echo "Create an admin:  cd backend && .venv/bin/python scripts/reset_admin.py --email you@example.com   (or just sign up first in the app)"
