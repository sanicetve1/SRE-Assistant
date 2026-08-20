# Multi-stage: build React UI, then Python runtime.
FROM node:22-bookworm-slim AS ui
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
# vite outDir is ../app/web/static/ui → /src/app/web/static/ui
RUN npm run build

FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY app/ app/
COPY RCA-engine/catalog/ RCA-engine/catalog/
COPY scripts/ scripts/
COPY tests/ tests/
COPY --from=ui /src/app/web/static/ui /app/app/web/static/ui

ENV SESSION_DB_PATH=/data/checkpoints.db
VOLUME /data

EXPOSE 8000

CMD ["uvicorn", "app.web.server:app", "--host", "0.0.0.0", "--port", "8000"]
