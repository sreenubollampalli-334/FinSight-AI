# FinSight AI frontend

Professional React and TypeScript financial research workspace with authenticated FastAPI integration.

Run the backend, then use:

```powershell
npm ci
npm run dev -- --host localhost --port 5173
```

Open http://localhost:5173. Set VITE_API_BASE_URL in .env.local if the backend is on a non-default port. Only the API base URL is public frontend configuration.

```powershell
npm run typecheck
npm run lint
npm run test
npm run build
```

See [Phase 11 integration documentation](../docs/phase-11-frontend-integration.md) for architecture, authentication, SSE, API routes, screenshots and browser smoke test instructions.
