# Scale-first + React migration — Build Order

Migrate the SRE dashboard from monolithic `app/web/static/index.html` to a
Vite + React + TypeScript SPA. **No diagnosis/engine feature work** in this track.

| Phase | Deliverable | Gate |
|-------|-------------|------|
| **UX0** | Build order + design tokens | Docs only |
| **UX1** | Vite scaffold + FastAPI `/` + `/legacy` | pytest green; both UIs 200 |
| **UX2** | Enterprise shell + Dashboard/Chat nav + timing strip | Nav works; pytest |
| **UX3** | Summary-first virtualized table + `listMs` | 100-row scroll; pytest |
| **UX4** | Investigation drawer (`/api/apps/flows/app`) + `detailMs` | Detail on demand; pytest |
| **UX5** | Ingress, banners, cluster tab, chat stream | Parity checklist; pytest |
| **UX6** | Docker multi-stage, full regression, deploy | Ready to test |

## Locked decisions

- Default list: `GET /api/apps/flows?view=summary`
- Detail: `GET /api/apps/flows/app`
- Build output: `app/web/static/ui/`
- Rollback: `/legacy` → legacy `index.html`
- Accent: teal `#2dd4bf` (not purple)

## Design tokens

See [phases/UX-react/DESIGN-TOKENS.md](./phases/UX-react/DESIGN-TOKENS.md).

## UI checklist

See [phases/UX-react/UI-CHECKLIST.md](./phases/UX-react/UI-CHECKLIST.md).
