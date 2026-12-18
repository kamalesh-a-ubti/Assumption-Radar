# Assumption Radar

Assumption Radar tracks project decisions, the assumptions behind them, and the risk/impact when assumptions fail.

## Phase 1 Status

Foundation is implemented:

- Monorepo structure for `apps/web`, `api`, and `supabase`.
- Next.js 14 App Router app with Tailwind and Supabase SSR middleware.
- FastAPI skeleton with JWT verification wiring and `/api/me`, `/api/health`.
- Supabase SQL migration with core schema, indexes, profile signup trigger, cycle guard trigger, and baseline RLS policies.
- Vercel rewrite + cron configuration and `.env.example` template.

## Stack

- Frontend: Next.js 14 + TypeScript + Tailwind CSS
- Backend: FastAPI + Pydantic v2
- Database/Auth: Supabase Postgres + Supabase Auth
- Package manager: pnpm

## Local Setup

1. Install dependencies:

```bash
pnpm install
```

2. Create local env file from `.env.example` and fill values:

```bash
cp .env.example .env
```

Required values:

- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `NEXT_PUBLIC_API_BASE_URL`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_JWT_SECRET`
- `CRON_SECRET`
- `ALLOWED_ORIGINS`

3. Apply SQL migration in your Supabase project:

- Run `supabase/migrations/202612180001_phase1_foundation.sql` in the SQL editor.

4. Run the web app:

```bash
pnpm --filter @assumption-radar/web dev
```

5. Run the API locally:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r api/requirements.txt
uvicorn app.main:app --app-dir api --reload --port 8000
```

6. API docs:

- `http://localhost:8000/api/docs`

## Quality Checks

```bash
pnpm lint
pnpm typecheck
pytest
```

## Next

Phase 2 will implement RBAC, organization/team hierarchy endpoints, admin approval flow, and `/api/me` expansion.
