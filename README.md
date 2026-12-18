# Assumption Radar

Assumption Radar tracks project decisions, the assumptions behind them, and the impact chain when assumptions fail.

## Implemented Scope

Foundation, RBAC/org setup, core domain APIs, impact/risk logic, task automation, dashboard and impact UI, admin management flows, and deployment wiring are implemented.

## Stack

- Frontend: Next.js 14 + TypeScript + Tailwind CSS
- Backend: FastAPI + Pydantic v2
- Database/Auth: Supabase Postgres + Supabase Auth
- Package manager: pnpm
- Deployment: Vercel (Next.js + FastAPI `/api` + cron)

## Local Development Setup

1. Install dependencies:

```bash
pnpm install
```

2. Create local env file and fill values:

```bash
copy .env.example .env
```

3. Start the frontend:

```bash
pnpm --filter @assumption-radar/web dev
```

4. Start the API:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r api/requirements.txt
uvicorn app.main:app --app-dir api --reload --port 8000
```

5. Open API docs:

- `http://localhost:8000/api/docs`

## Environment Variables

Set these in local `.env` and in Vercel project settings:

- `NEXT_PUBLIC_SUPABASE_URL`
- `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `NEXT_PUBLIC_API_BASE_URL` (`/api` on Vercel)
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SUPABASE_JWT_SECRET`
- `CRON_SECRET`
- `ALLOWED_ORIGINS` (comma-separated, e.g. `http://localhost:3000,https://your-app.vercel.app`)

## Deployment on Vercel (Section 13)

### 1) Create a Supabase project

1. Create a new Supabase project.
2. Copy project values from **Project Settings → API**:
   - Project URL
   - anon key
   - service_role key
   - JWT secret

### 2) Run migrations and seed

Run these SQL files in Supabase SQL Editor, in this order:

1. `supabase/migrations/202612180001_phase1_foundation.sql`
2. `supabase/migrations/202612180002_phase2_rbac_and_org.sql`
3. `supabase/migrations/202612180003_fix_current_org_id_rls.sql`
4. `supabase/seed.sql`

### 3) Configure Supabase Auth

In **Authentication → URL Configuration**:

- **Site URL**:
  - Local: `http://localhost:3000`
  - Production: `https://<your-vercel-domain>`
- **Redirect URLs** (add both):
  - `http://localhost:3000/**`
  - `https://<your-vercel-domain>/**`

### 4) Create and promote the first admin user

1. Sign up once through the app (`/signup`) so a profile row is created.
2. Run this SQL (replace email/org values):

```sql
with target_user as (
  select id
  from auth.users
  where email = 'admin@acme.com'
  limit 1
),
target_org as (
  insert into public.organizations (name, slug)
  values ('Acme Delivery', 'acme-delivery')
  on conflict (slug) do update set name = excluded.name
  returning id
),
admin_role as (
  select id
  from public.roles
  where org_id = (select id from target_org)
    and name = 'admin'
  limit 1
)
update public.profiles p
set
  org_id = (select id from target_org),
  role_id = (select id from admin_role),
  status = 'active'
where p.id = (select id from target_user);
```

### 5) Deploy to Vercel

1. Import this repository into Vercel.
2. Set **Root Directory** to repository root (the folder containing `vercel.json`).
3. Add all environment variables listed above.
4. Ensure `NEXT_PUBLIC_API_BASE_URL=/api` in production.
5. Deploy.

`vercel.json` already configures:

- Rewrite: `/api/*` → `/api/index.py`
- Cron: `0 3 * * *` calling `/api/cron/daily`

### 6) Post-deploy smoke test

1. Open `https://<your-vercel-domain>/api/health`.
2. Log in as admin and load dashboard.
3. Create a decision + assumption.
4. Mark assumption failed and verify:
   - impact chain appears
   - decisions flip to `at_risk`
   - tasks are auto-created
5. Verify cron endpoint protection by sending `POST /api/cron/daily` without secret header (must reject).

## Quality Checks

```bash
pnpm lint
pnpm typecheck
pytest
```

## Demo Script (Section 16)

1. Log in as **Delivery Manager** and show a calm dashboard/radar.
2. Open hub assumption **“Vendor X delivers by Feb 15”** and click **Simulate** to preview impact.
3. Click **Fail**, enter reason, confirm, and show animated propagation across linked and downstream decisions.
4. Switch to **Team Lead** and show new **Review at-risk decision** tasks plus updated counters.
5. Switch to **Admin**, create a new custom role, approve a pending user, and show org chart hierarchy.
