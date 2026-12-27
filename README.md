# VentureX Business Intelligence Platform

## Overview
VentureX is a FastAPI + React business intelligence platform with analytics, ML, decision intelligence, reporting, auth, RBAC, backups, AI assistant and anomaly detection.

## Architecture
- Frontend: React + Vite
- Backend: FastAPI
- Database: SQLite (dev) / PostgreSQL (prod)
- Reports: local or cloud storage

## Local setup
Backend:
cd venturex/backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.database.init_db init
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

Frontend:
cd venturex/frontend
npm install
npm run dev

## Env vars
See `venturex/.env.example`. Copy it to `venturex/.env` for Docker, or to `venturex/backend/.env` for a local backend.

Sessions use an HttpOnly cookie plus a CSRF cookie. Set `VENTUREX_COOKIE_SECRET` to a long random value, and set `VENTUREX_COOKIE_SECURE=true` when the site is served over HTTPS. Public registration only creates `viewer` or `analyst` accounts. Create the first super admin with `VENTUREX_BOOTSTRAP_ADMIN_USERNAME` and `VENTUREX_BOOTSTRAP_ADMIN_PASSWORD`; no default password exists.

## Docker
cp .env.example .env   # fill in strong database, cookie and admin values
docker compose up --build

The API is reachable through the frontend proxy at `http://localhost:5173/api`.

### HTTPS (production)
Put valid `fullchain.pem` and `privkey.pem` in `venturex/certs/`, then:

```
VENTUREX_PUBLIC_ORIGIN=https://your-domain \
  docker compose -f docker-compose.yml -f docker-compose.tls.yml up -d --build
```

HTTP redirects to HTTPS, cookies become Secure, and the backend runs in production
mode (it refuses weak secrets or insecure cookies). See `docs/DEPLOYMENT.md` for
certificate renewal, backup/restore recovery and the production checklist.

## Tests
Backend (Python 3.11, as in Docker):
`pytest -p no:warnings` in `venturex/backend`.

Frontend: `npm test -- --run`, `npm run build` in `venturex/frontend`.

Browser tests against a running stack (Playwright from the project root):

```
VX_ADMIN_USERNAME=admin VX_ADMIN_PASSWORD=<password> \
  npx playwright test --config venturex/e2e/playwright.config.ts
```

PostgreSQL backup/restore check on throwaway databases:
`docker compose exec backend python scripts/verify_pg_backup.py`.

## Health
GET /api/health
GET /api/ready

## Deployment
Frontend: Vercel
Backend: Render/Docker
Database: Managed PostgreSQL
Set env vars in host dashboard. No secrets in repo.
