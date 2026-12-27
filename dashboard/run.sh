#!/usr/bin/env bash
# Start the dashboard: build the frontend if needed, then serve API + UI on http://localhost:8000
#   ./dashboard/run.sh            build (if missing) and serve
#   ./dashboard/run.sh --sync     first copy the latest recorder data from the bucket
#   ./dashboard/run.sh --dev      API on :8000 plus Vite hot-reload UI on :5173
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
BUCKET=${SM_BUCKET:-gs://kalshi-bot-497018-sm-live}

if [[ "${1:-}" == "--sync" ]]; then
  mkdir -p data/live
  gsutil -m rsync -r "$BUCKET" data/live
  shift
fi
$PY -c "import fastapi, duckdb, uvicorn" 2>/dev/null || $PY -m pip install -q fastapi "uvicorn[standard]" duckdb
if [[ ! -d dashboard/frontend/node_modules ]]; then (cd dashboard/frontend && npm ci); fi
if [[ "${1:-}" == "--dev" ]]; then
  (cd dashboard/frontend && npm run dev) &
  exec $PY -m uvicorn dashboard.backend.app.main:app --port 8000 --reload --reload-dir dashboard/backend
fi
[[ -d dashboard/frontend/dist ]] || (cd dashboard/frontend && npm run build)
echo "Dashboard on http://localhost:8000"
exec $PY -m uvicorn dashboard.backend.app.main:app --host 127.0.0.1 --port 8000
