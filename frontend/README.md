# React SRE UI

## Develop

```powershell
cd frontend
npm install
npm run dev
```

Vite proxies `/api` to `http://127.0.0.1:8000`. Run the API separately.

## Production build (into FastAPI static)

```powershell
cd frontend
npm install
npm run build
```

Output: `app/web/static/ui/` (served at `/` + assets under `/ui/`).

Legacy HTML: `/legacy`
