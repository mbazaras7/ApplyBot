# ApplyBot desktop UI

React + TypeScript (Vite), shadcn/ui (Tailwind), TanStack Query. It runs inside the
desktop window that `applybot app` opens, and talks to ApplyBot's local API.

```bash
npm install
npm run dev          # with `uv run applybot serve` running: http://localhost:5173
npm run build        # then `uv run applybot app` shows the built UI in its window
npm run lint && npm run typecheck && npm test
```

After changing the API: `uv run python scripts/export_openapi.py` (from the repo root),
then `npm run gen:api` here, so `src/api/schema.d.ts` matches the backend's models.
