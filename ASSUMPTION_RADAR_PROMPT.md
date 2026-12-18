# PROMPT: Build "Assumption Radar", a Role-Based Decision and Assumption Tracking Platform

You are a senior full-stack engineer. Build the complete application described below, end to end, in a monorepo. Work in phases (see Section 15), commit after each phase, and make sure every phase runs before moving on. Ask no clarifying questions. Where something is unspecified, choose a sensible default and note it in `DECISIONS.md`.

---

## 1. Product Overview

**Problem:** Project plans rest on assumptions. When an assumption stops being true, nobody knows which decisions are now wrong.

**Solution:** Assumption Radar lets teams record **decisions**, attach the **assumptions** each decision depends on, give every assumption an **owner, evidence, and check date**, and, when an assumption **fails**, instantly show **every affected decision** (including downstream decisions) as an animated impact chain.

**Primary users:** project leads, delivery managers, team leads, and team members inside one or more organizations.

**Demo check (must work flawlessly):** Fail one assumption, and the chain of affected decisions appears with an animated propagation, decision statuses flip to *At Risk*, tasks are auto-created for the right people, and the dashboard updates.

---

## 2. Tech Stack (mandatory)

| Layer | Choice |
|---|---|
| Frontend | **Next.js 14+ (App Router) with TypeScript** |
| Styling/UI | Tailwind CSS, shadcn/ui, Radix primitives, lucide-react icons |
| Animation | **Framer Motion** (page transitions, list stagger, number count-up, status morphs), optional Lottie for empty states |
| Graph visualization | **React Flow (@xyflow/react)** with custom nodes and animated edges |
| Charts | Recharts |
| Client state/data | TanStack Query (server state), Zustand (UI state), React Hook Form + Zod (forms) |
| Backend | **FastAPI (Python 3.11)**, Pydantic v2, `supabase-py`, `python-jose` or `PyJWT` |
| Database | **Supabase Postgres** with Row Level Security |
| Auth | **Supabase Auth** (email/password plus optional Google OAuth). FastAPI verifies Supabase JWTs |
| Deployment | **Vercel**: Next.js frontend and FastAPI backend (as Python serverless functions) in the same monorepo |
| Tooling | pnpm, ESLint, Prettier, Ruff, pytest, GitHub Actions (lint + test) |

---

## 3. Monorepo Structure

```
assumption-radar/
├── apps/
│   └── web/                      # Next.js app
│       ├── app/
│       │   ├── (auth)/login, signup, pending-approval
│       │   ├── (app)/dashboard
│       │   ├── (app)/decisions, decisions/[id]
│       │   ├── (app)/assumptions, assumptions/[id]
│       │   ├── (app)/impact/[assumptionId]
│       │   ├── (app)/tasks
│       │   ├── (app)/team            # managers/leads: view reports
│       │   ├── (app)/admin/users, roles, organizations, teams
│       │   └── layout.tsx, globals.css
│       ├── components/ (ui, charts, graph, animations, layout)
│       ├── lib/ (api client, supabase client, auth helpers, permissions)
│       └── hooks/
├── api/                          # FastAPI (Vercel serverless entry)
│   ├── index.py                  # exports `app`
│   ├── app/
│   │   ├── main.py, config.py, deps.py (auth + permission deps)
│   │   ├── routers/ (auth, users, roles, orgs, teams, decisions, assumptions, impact, tasks, dashboard, audit)
│   │   ├── services/ (impact.py, risk_score.py, task_engine.py, audit.py)
│   │   ├── schemas/ (pydantic models)
│   │   └── db.py (supabase client)
│   └── requirements.txt
├── supabase/
│   ├── migrations/               # SQL migrations
│   └── seed.sql
├── vercel.json
├── .env.example
├── DECISIONS.md
└── README.md
```

---

## 4. Roles, Permissions and Hierarchy

### 4.1 Requirements
- **Roles are created dynamically from the frontend** (not hardcoded). An admin can create a role (e.g. "Delivery Manager", "Team Lead", "QA Lead", "Stakeholder"), and tick a **permission matrix** for it.
- **Only an Admin can assign roles to users.** New signups land in a `pending` state until an admin approves them and assigns an organization, role, and (if applicable) manager.
- Ship **system roles** seeded by default: `admin` (full access, non-deletable), `delivery_manager`, `team_lead`, `team_member`, `viewer`.
- Users belong to an **organization**, optionally a **team**, and have a **reports-to manager** (`manager_id`). Team leads must be linked to a delivery manager, and members to a team lead.
- **Data visibility follows the hierarchy:** a delivery manager sees their whole subtree (their leads and those leads' members); a team lead sees their team; a member sees their own items plus items shared with the team; admin sees everything in the org. Users never see other organizations' data (multi-tenant isolation).

### 4.2 Permission keys (granular, stored per role)
```
decision.create | decision.edit | decision.delete | decision.view_all
assumption.create | assumption.edit | assumption.check | assumption.fail | assumption.delete
impact.view | dashboard.view_team | dashboard.view_org
task.assign | task.view_team
user.approve | user.assign_role | role.manage | org.manage | team.manage
audit.view
```

### 4.3 Default permission mapping
| Role | Key abilities |
|---|---|
| Admin | everything |
| Delivery Manager | create/edit decisions, fail assumptions, view subtree dashboard, assign tasks |
| Team Lead | create decisions/assumptions in own team, mark checks, fail assumptions, assign tasks to members |
| Team Member | create assumptions, perform checks on assigned ones, view own tasks |
| Viewer | read-only |

### 4.4 Enforcement (defense in depth)
1. **FastAPI dependency** `require_permission("assumption.fail")` reads the user's role permissions and rejects with 403.
2. **Hierarchy scoping** helper `get_visible_user_ids(user)` filters every query.
3. **Supabase RLS** on all tables (org isolation at minimum) as the safety net.
4. **Next.js middleware** guards routes by session and role, and the UI hides actions the user can't perform (never rely on UI alone).

---

## 5. Database Schema (Supabase Postgres)

Create as SQL migrations. Use `uuid` PKs (`gen_random_uuid()`), `timestamptz`, and `created_at/updated_at` triggers.

```sql
organizations(id, name, slug, created_at)

teams(id, org_id→organizations, name, lead_id→profiles null, created_at)

roles(id, org_id→organizations, name, description, is_system bool, created_at)

role_permissions(role_id→roles, permission text, primary key(role_id, permission))

profiles(                       -- 1:1 with auth.users
  id uuid pk references auth.users,
  email, full_name, avatar_url,
  org_id→organizations null,
  team_id→teams null,
  role_id→roles null,
  manager_id→profiles null,     -- reports-to
  status text check in ('pending','active','suspended') default 'pending',
  created_at
)

decisions(
  id, org_id, team_id, title, description,
  owner_id→profiles, made_on date,
  status text check in ('active','at_risk','needs_review','reversed') default 'active',
  created_by, created_at, updated_at
)

assumptions(
  id, org_id, team_id, statement,
  owner_id→profiles not null,             -- mandatory
  evidence_text, evidence_url,
  confidence int check between 1 and 5,
  status text check in ('unchecked','valid','weak','failed') default 'unchecked',
  last_checked_at timestamptz,
  next_check_on date not null,            -- mandatory
  failed_at timestamptz, failed_reason text,
  created_by, created_at, updated_at
)

decision_assumptions(decision_id, assumption_id, primary key(decision_id, assumption_id))   -- many-to-many

decision_dependencies(decision_id, depends_on_decision_id, primary key(...),
  check (decision_id <> depends_on_decision_id))   -- decision → decision, enables transitive ripple

assumption_checks(id, assumption_id, checked_by, result ('valid','weak','failed'), note, evidence_url, checked_at)  -- history

tasks(
  id, org_id, title, description,
  type text check in ('check_assumption','review_decision','replan','custom'),
  assignee_id→profiles, assigned_by→profiles null,
  related_assumption_id null, related_decision_id null,
  priority text ('low','medium','high','critical'),
  status text ('todo','in_progress','done','dismissed') default 'todo',
  due_on date, created_at, completed_at
)

audit_log(id, org_id, actor_id, action, entity_type, entity_id, metadata jsonb, created_at)

notifications(id, user_id, title, body, link, read bool default false, created_at)
```

**Add:** indexes on FK columns and `assumptions(next_check_on, status)`. Add a DB trigger that creates a `profiles` row (status `pending`) when a user signs up in `auth.users`. Add a DB-level cycle check (or application-level) so `decision_dependencies` cannot form a cycle.

**RLS:** enable on every table, with policies scoping rows by `org_id = (select org_id from profiles where id = auth.uid())`. The FastAPI service uses the service-role key server-side only (never exposed to the browser).

---

## 6. Core Business Logic (FastAPI services)

### 6.1 Impact propagation (`services/impact.py`), the demo centerpiece
When an assumption is marked **failed**:
1. Set `status='failed'`, `failed_at`, `failed_reason`; write `assumption_checks` and `audit_log` rows.
2. Find all decisions linked via `decision_assumptions` (**depth 1**).
3. Run **BFS** over `decision_dependencies` (reverse direction: decisions that depend on affected decisions) to find **downstream decisions** (depth 2, 3, ...). Guard against cycles with a visited set.
4. Set all affected decisions to `at_risk` (store the depth of each).
5. Return a structured payload:
```json
{
  "assumption": {...},
  "nodes": [{"id","type":"assumption|decision","title","status","depth","owner"}],
  "edges": [{"source","target","kind":"supports|depends_on"}],
  "summary": {"decisions_affected": 5, "owners_to_notify": 3, "max_depth": 3}
}
```
6. Trigger the **Task Engine** (6.3) and create notifications.

Also provide a **`GET /impact/preview/{assumption_id}`** "what-if" endpoint that computes the same payload **without committing** any change, and a **recovery path**: re-marking an assumption `valid` recomputes decision statuses (a decision returns to `active` only if no linked assumption is still failed).

### 6.2 Risk score (`services/risk_score.py`)
```
risk = (6 - confidence)
     + (3 if overdue else 0)
     + (2 if no evidence else 0)
     + (2 if status == 'unchecked' else 0)
     + 1.5 * number_of_decisions_depending_on_it   # including transitive
```
Return the score with a **breakdown** so the UI can explain "why is this weak?" in a tooltip. Show the formula on the dashboard.

### 6.3 Task Engine (`services/task_engine.py`)
Tasks are generated automatically **based on roles and events**:
| Event | Task created | Assigned to |
|---|---|---|
| Assumption created | "Check: <statement>" due on `next_check_on` | assumption owner |
| Check date within 3 days / overdue | escalated priority; overdue creates a "Overdue check" task, and a copy goes to the owner's manager when more than 7 days late | owner, then manager |
| Assumption failed | "Review at-risk decision: <title>" | each affected decision's owner |
| Assumption failed | "Re-plan around failed assumption: <statement>" | the team lead and delivery manager up the `manager_id` chain |
| User approved by admin | "Complete your profile / review your assigned assumptions" | the new user |

Users can also create manual tasks and assign them *down* their hierarchy only (requires `task.assign`). Each user's **My Tasks** page shows only tasks assigned to them; managers additionally get a **Team Tasks** view of their subtree.

Include a **scheduled job** (Vercel Cron hitting `POST /api/cron/daily`, protected by a secret header) that flags overdue assumptions, creates escalation tasks, and sends notifications.

---

## 7. API Design (FastAPI, all under `/api`)

Auth: `Authorization: Bearer <supabase access token>`; verify the JWT (HS256 with `SUPABASE_JWT_SECRET`, or JWKS), then load the profile and role permissions.

```
GET    /me                                   current user + role + permissions + manager chain
POST   /auth/complete-signup                 (optional) extra signup info

# Admin
GET    /admin/users?status=pending           list users
PATCH  /admin/users/{id}                     approve, set role/org/team/manager, suspend
GET/POST/PATCH/DELETE /roles                 role CRUD + permission set
GET/POST/PATCH /organizations, /teams        org and team CRUD, set team lead

# Core
GET/POST/PATCH/DELETE /decisions             filters: status, owner, team
POST   /decisions/{id}/assumptions           attach existing or create new
DELETE /decisions/{id}/assumptions/{aid}
POST   /decisions/{id}/dependencies          link decision → decision (cycle-checked)
GET/POST/PATCH/DELETE /assumptions
POST   /assumptions/{id}/check               {result, note, evidence_url}, updates dates and history
POST   /assumptions/{id}/fail                {reason}, runs impact propagation, returns payload
POST   /assumptions/{id}/restore             re-validate and recompute
GET    /impact/{assumption_id}               current impact chain
GET    /impact/preview/{assumption_id}       what-if, no commit

# Work
GET    /tasks?scope=mine|team                PATCH /tasks/{id}   POST /tasks
GET    /dashboard/summary                    counts, overdue, weakest (scoped by role)
GET    /dashboard/weakest?limit=10           with score breakdown
GET    /notifications   PATCH /notifications/{id}/read
GET    /audit?entity=...                     requires audit.view
POST   /cron/daily                           secret-protected
```

Return consistent error envelopes `{error: {code, message}}`, validate with Pydantic, enable CORS for the Vercel domain, and auto-generate OpenAPI docs at `/api/docs`.

---

## 8. Workflows (implement exactly)

### 8.1 Onboarding and role assignment
1. User signs up → profile created with `status='pending'`, no role.
2. User is redirected to **/pending-approval** (animated waiting screen).
3. Admin sees the user in **Admin → Users → Pending** (badge count), picks **organization, team, role, manager** → approves.
4. User gets a notification, is routed to their role-appropriate dashboard, and the Task Engine generates onboarding tasks.

### 8.2 Role and organization setup (admin)
Admin creates organizations → teams → roles (with permission matrix) → links team leads to delivery managers and members to leads. Include an **interactive org chart** (React Flow tree) showing the hierarchy, with drag to reassign a manager (confirm dialog).

### 8.3 Decision and assumption lifecycle
1. Create a decision → add assumptions inline (new or reuse via searchable combobox).
2. Each assumption requires **owner, next check date**, plus evidence and confidence.
3. Owners perform checks (valid / weak / failed) → history recorded, next date set.
4. **Fail** → confirmation modal showing the **what-if preview** → confirm → impact animation plays → tasks and notifications fire.
5. Restore path described in 6.1.

### 8.4 Daily work
Each user lands on a dashboard tailored to their role, with **My Tasks**, **Assumptions I own**, and (for leads and managers) **Team health**.

---

## 9. UI/UX Requirements (elegant and advanced)

**Design language:** modern, calm, premium. Use a dark and light theme toggle (default to system), an indigo-to-violet primary accent, glassmorphism cards (subtle blur and borders), generous spacing, Inter or Geist font, and a consistent status palette:
`valid=emerald, unchecked=slate, weak=amber, failed=red, at_risk=orange, active=blue`.

**Layout:** collapsible sidebar (role-aware nav), top bar with global **command palette (⌘K)** for jumping to decisions and assumptions, notification bell with dropdown, and breadcrumbs.

**Screens:**
1. **Dashboard**: animated stat cards with count-up numbers (Total, Unchecked/Overdue, Weak, Failed, At-Risk Decisions); a **"Radar" visualization** (concentric rings, with assumptions plotted as blips by risk score; failed blips pulse red); "Needs checking" list; "Weakest assumptions" ranked with a score-breakdown tooltip; a recharts trend of assumption health over time.
2. **Decisions**: card/table toggle, filters (status, owner, team), health badge per decision, detail page with its assumptions and a mini graph.
3. **Assumptions**: table with inline status chips, overdue highlighting, owner avatars, quick **Check** and **Fail** actions.
4. **Impact view** (the hero screen): full-screen React Flow graph. The failed assumption is the root node; on load, **edges animate outward level by level** (staggered, ~250 ms per depth) with red ripple pulses; nodes shake once, then settle into the *At Risk* orange state. A side panel lists affected decisions, owners to notify, and created tasks. Include a **"Simulate (what-if)"** toggle and an **Export report (PDF/Markdown)** button.
5. **Tasks**: Kanban (To do / In progress / Done) with drag-and-drop, plus list view. Managers get a **Team** tab.
6. **Admin**: Users (pending queue with approve and assign dialog), Roles (permission matrix with toggle switches), Organizations and Teams, interactive org chart, Audit log.
7. **Auth screens**: split layout with an animated radar or gradient background.

**Animations (Framer Motion), required:**
- Page transitions (fade and slide), and staggered list and card entrance.
- Number count-up on stat cards; progress ring animations.
- Layout animations when statuses change (status chip morph and color transition).
- Impact chain propagation animation (see above), with `prefers-reduced-motion` respected.
- Skeleton loaders, optimistic updates with toast feedback (sonner), animated empty states.
- Micro-interactions: button press scale, hover lift on cards, animated sidebar collapse.

**Quality bar:** fully responsive (mobile-first sidebar to bottom sheet), accessible (keyboard nav, focus rings, ARIA labels, AA contrast), no layout shift.

---

## 10. Frontend Implementation Notes
- Use `@supabase/ssr` for session handling in Next.js, with a `middleware.ts` that redirects unauthenticated users to `/login` and `pending` users to `/pending-approval`.
- Build an `apiClient` that attaches the Supabase access token and handles 401/403 globally.
- Create a `usePermissions()` hook and a `<Can permission="assumption.fail">` component for conditional UI.
- Validate all forms with Zod; show inline errors; disable buttons while submitting.
- Dates: use `date-fns`; highlight overdue in red and due-soon in amber.

---

## 11. Seed Data (`supabase/seed.sql` plus a Python seed script)
- 1 organization ("Acme Delivery"), 2 teams.
- Users and hierarchy: 1 admin, 1 delivery manager, 2 team leads (reporting to the DM), 4 members (reporting to leads).
- 6 decisions and 10 assumptions with **overlapping links**, including one **hub assumption** ("Vendor X delivers by Feb 15") supporting **4 decisions**, and a **decision → decision chain** (A → B → C) so propagation reaches depth 3.
- A mix of statuses: some overdue, some without evidence, some low confidence.

---

## 12. Security Checklist
- Service-role key and JWT secret only in server env; never in the client bundle.
- Validate and authorize **every** endpoint (permission plus hierarchy scope plus org).
- Rate-limit auth-sensitive and cron endpoints; verify the cron secret header.
- Sanitize user text; restrict evidence URLs to http/https.
- RLS enabled on all tables; write a few tests proving cross-org access is denied.

---

## 13. Deployment on Vercel

- Single repo, **two Vercel concerns**: Next.js app (`apps/web`) and FastAPI under `/api`.
- `api/index.py` exposes `app` (ASGI); `vercel.json`:
```json
{
  "rewrites": [{ "source": "/api/(.*)", "destination": "/api/index.py" }],
  "crons": [{ "path": "/api/cron/daily", "schedule": "0 3 * * *" }]
}
```
- `api/requirements.txt` pins fastapi, pydantic, supabase, pyjwt, python-multipart, httpx.
- Environment variables (document in `.env.example`):
```
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_API_BASE_URL=/api
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_JWT_SECRET=
CRON_SECRET=
ALLOWED_ORIGINS=
```
- README must include step-by-step: create the Supabase project, run migrations and seed, configure Auth (site URL and redirect URLs for the Vercel domain), create the first admin (SQL snippet to promote a user), set Vercel env vars, deploy, and smoke test.

---

## 14. Testing and Acceptance Criteria

**Backend tests (pytest):** impact BFS (including cycles and depth), risk score breakdown, permission enforcement (403 cases), hierarchy scoping, task generation on fail.

**Done when all of the following are true:**
1. A new user signs up, sees the pending screen, and the admin approves and assigns a role, organization, and manager.
2. Admin creates a custom role from the UI with chosen permissions, and the permissions are enforced immediately.
3. Decisions can be created with multiple assumptions; assumptions have mandatory owner and check date plus evidence.
4. **Failing the hub assumption shows all affected decisions, including downstream ones, in an animated graph, flips statuses to At Risk, and auto-creates tasks for the right owners and managers.**
5. The dashboard shows unchecked/overdue and weakest assumptions with an explainable score.
6. Each user sees only their own tasks (managers also see their subtree), and cross-org data is inaccessible.
7. The app is deployed on Vercel and works end to end with Supabase.
8. UI is polished: animated, responsive, dark/light themed, with no console errors.

---

## 15. Build Phases (commit after each)

1. **Foundation**: monorepo, Supabase migrations, RLS, auth trigger, FastAPI skeleton with JWT verification, Next.js with Supabase auth and middleware.
2. **RBAC and org**: roles, permission matrix, organizations, teams, hierarchy, admin approval flow, `/me`.
3. **Core domain**: decisions, assumptions, linking, checks, history, audit log.
4. **Impact engine**: BFS propagation, what-if preview, restore, risk score, tests.
5. **Task engine and notifications**: auto tasks, My Tasks and Team Tasks, cron.
6. **UI build-out**: design system, dashboard and radar, decisions and assumptions pages, impact graph, Kanban, admin screens and org chart.
7. **Animation and polish pass**: motion, skeletons, empty states, accessibility, responsive checks.
8. **Seed, README, deploy**: seed data, deployment docs, Vercel deploy, smoke test, record the demo script.

---

## 16. Demo Script (include in README)
1. Log in as the **Delivery Manager**: the dashboard is all green and amber, and the radar is calm.
2. Open the hub assumption "Vendor X delivers by Feb 15" and click **Simulate**, which shows the what-if chain.
3. Click **Fail**, enter a reason, and confirm. The impact graph animates outward through 4 decisions plus downstream ones.
4. Switch to the **Team Lead** account: new "Review at-risk decision" tasks appear. The dashboard counters have updated.
5. As **Admin**, create a new role, approve a pending user, and show the org chart.

Begin with Phase 1 now. After each phase, summarize what was built and what is next.
