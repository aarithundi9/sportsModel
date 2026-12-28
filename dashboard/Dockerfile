# Hosted dashboard image. Build from the repository root:
#   gcloud builds submit --config dashboard/cloudbuild.yaml
# Live recorder data is not baked in: the app copies it from the bucket (SM_GCS_LIVE) at start
# and every 5 minutes. Box scores, model parameters and reports are baked in at build time.
FROM node:22-slim AS ui
WORKDIR /ui
COPY dashboard/frontend/package.json dashboard/frontend/package-lock.json ./
RUN npm ci
COPY dashboard/frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY dashboard/requirements.txt dashboard/requirements.txt
RUN pip install --no-cache-dir -r dashboard/requirements.txt
COPY sportsmodel/ sportsmodel/
COPY reports/*.md reports/
COPY dashboard/__init__.py dashboard/__init__.py
COPY dashboard/backend/ dashboard/backend/
COPY --from=ui /ui/dist dashboard/frontend/dist
COPY data/box/*.parquet data/box/
COPY data/model/nba_margin_params.json data/model/nfl_margin_params.json data/model/
ENV SM_ROOT=/app SM_LIVE=/tmp/live PYTHONUNBUFFERED=1
CMD exec uvicorn dashboard.backend.app.main:app --host 0.0.0.0 --port ${PORT:-8080}
