# UX React — test results

Date: 2026-08-13

## Full regression

```text
505 passed
```

## Frontend

```text
npm run build — ok
npm test — 1 passed
```

## Serving

- `/` → React SPA (`app/web/static/ui`)
- `/legacy` → monolithic HTML
- `/ui/assets/*` → Vite assets
- `/chat` → SPA fallback

## Deploy

- Docker Desktop was not running during this pass; image build is ready via multi-stage `Dockerfile`.
- Local API with built UI: `python -m uvicorn app.web.server:app --host 127.0.0.1 --port 8000`
- Open http://127.0.0.1:8000/ for React; http://127.0.0.1:8000/legacy for rollback.
