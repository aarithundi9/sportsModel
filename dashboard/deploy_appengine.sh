#!/usr/bin/env bash
# Deploy the dashboard to Google App Engine (standard environment).
#   SM_PASSWORD=... ./dashboard/deploy_appengine.sh
# Builds the UI, assembles a clean deploy folder (code, reports, box scores, model params),
# writes app.yaml there with the password, and runs `gcloud app deploy`. The password is never
# written inside the repository. Live recorder data is copied from the bucket by the app itself.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SM_PASSWORD:?set SM_PASSWORD}"
PROJECT=${PROJECT:-kalshi-bot-497018}
BUCKET_LIVE=${SM_GCS_LIVE:-gs://kalshi-bot-497018-sm-live/live}
OUT=$(mktemp -d)

(cd dashboard/frontend && npm ci --silent && npm run build >/dev/null)
mkdir -p "$OUT"/dashboard/frontend "$OUT"/reports "$OUT"/data/box "$OUT"/data/model
cp -r sportsmodel "$OUT"/
cp dashboard/__init__.py "$OUT"/dashboard/
cp -r dashboard/backend "$OUT"/dashboard/
cp -r dashboard/frontend/dist "$OUT"/dashboard/frontend/
cp reports/*.md "$OUT"/reports/
cp data/box/nba_*.parquet data/box/nfl_*.parquet "$OUT"/data/box/
cp data/model/nba_margin_params.json data/model/nfl_margin_params.json "$OUT"/data/model/
cp dashboard/requirements.txt "$OUT"/requirements.txt
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +

cat > "$OUT"/app.yaml <<EOF
runtime: python313
instance_class: F4_1G
entrypoint: uvicorn dashboard.backend.app.main:app --host 0.0.0.0 --port \$PORT
automatic_scaling:
  min_instances: 0
  max_instances: 1
env_variables:
  SM_ROOT: "."
  SM_LIVE: "/tmp/live"
  SM_GCS_LIVE: "$BUCKET_LIVE"
  SM_DUCKDB_THREADS: "2"
  SM_DUCKDB_MEMORY: "400MB"
  SM_PASSWORD: "$SM_PASSWORD"
EOF
printf '.git\n' > "$OUT"/.gcloudignore

(cd "$OUT" && gcloud --project "$PROJECT" app deploy app.yaml --quiet)
# remove versions that no longer serve traffic (each one is a full copy of the app)
OLD=$(gcloud --project "$PROJECT" app versions list --filter="traffic_split=0" --format="value(id)")
[ -n "$OLD" ] && gcloud --project "$PROJECT" app versions delete $OLD --quiet || true
rm -rf "$OUT"
echo "Deployed: https://$PROJECT.ue.r.appspot.com"
