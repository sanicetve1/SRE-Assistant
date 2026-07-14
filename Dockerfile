FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY app/ app/
COPY scripts/ scripts/
COPY tests/ tests/

ENV SESSION_DB_PATH=/data/checkpoints.db
VOLUME /data

EXPOSE 8000

# Default: serve the dev UI. Run tests with:
#   docker compose run --rm agent pytest tests/ -v
CMD ["uvicorn", "app.web.server:app", "--host", "0.0.0.0", "--port", "8000"]
