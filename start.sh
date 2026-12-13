#!/usr/bin/env bash
# Learnix AI - start on http://localhost:8000 (macOS / Linux):  bash start.sh
set -euo pipefail
cd "$(dirname "$0")"
[ -x backend/.venv/bin/python ] && [ -f frontend/dist/index.html ] || bash setup.sh
cd backend && exec .venv/bin/python -m uvicorn app.main:app --reload --port 8000
