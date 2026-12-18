# Decisions

## Phase 1

1. Used pnpm workspaces with a single Next.js app at apps/web and a Python API package at api.
2. Implemented Supabase JWT verification via HS256 secret (`SUPABASE_JWT_SECRET`) in FastAPI for predictable local/serverless behavior.
3. Added conservative baseline RLS policies that enforce org scoping and ownership constraints; stricter role/hierarchy constraints will be layered in Phase 2.
4. Added an app-level cycle prevention trigger for decision dependencies at the database layer for stronger integrity.
5. Added a minimal `/api/me` endpoint in Foundation to validate auth wiring before full RBAC endpoints in Phase 2.

## Phase 2

1. Implemented system permission keys and default system-role permission mapping in code and migration-based seed logic.
2. Expanded `/api/me` to return role details and manager chain for hierarchy-aware UI routing.
3. Implemented RBAC/org FastAPI endpoints for:
   - pending user listing and approval/assignment updates,
   - organization/team CRUD,
   - role CRUD with permission validation and protection against deleting system roles.
4. Added minimal Phase 2 frontend auth flow (email/password sign up + sign in), admin pending-approval screen, and admin user approval page wired to the new APIs.
5. Added middleware admin-route protection by role (`/admin/**` requires `admin`) in addition to existing pending/unauthenticated route guards.

## Phase 3

1. Implemented core domain API routers for decisions, assumptions, and audit log:
   - decisions CRUD with org/hierarchy scoping and permission checks,
   - assumption CRUD with org/hierarchy scoping and permission checks,
   - attach/detach assumptions to decisions and link decision dependencies with explicit cycle prevention.
2. Added assumption check workflow endpoint (`POST /assumptions/{id}/check`) that updates current status and writes immutable check history.
3. Added centralized audit writer service and integrated audit events for domain mutations.
4. Added validation-focused schemas for decisions and assumptions, including evidence URL scheme restrictions (`http/https`).

## Phase 4

1. Implemented the impact propagation engine in [impact.py](C:/Hackathon/Assumption%20Radar/Assumption-Radar/api/app/services/impact.py) with BFS depth calculation, cycle-safe traversal, and structured payload generation (nodes, edges, summary).
2. Added fail/restore assumption workflows that:
   - write check history entries,
   - update assumption failure/recovery state,
   - mark affected decisions at-risk on fail,
   - recompute impacted decision statuses on restore.
3. Added impact endpoints:
   - `GET /impact/{assumption_id}`
   - `GET /impact/preview/{assumption_id}`
4. Added `POST /assumptions/{id}/fail` and `POST /assumptions/{id}/restore` endpoints returning the impact payload.
5. Implemented risk-score service in [risk_score.py](C:/Hackathon/Assumption%20Radar/Assumption-Radar/api/app/services/risk_score.py) with explainable term-by-term breakdown.

## Phase 5

1. Implemented task/notification automation service in [task_engine.py](C:/Hackathon/Assumption%20Radar/Assumption-Radar/api/app/services/task_engine.py) for:
   - assumption-created check tasks,
   - assumption-failed review/replan tasks and notifications,
   - user-approval onboarding tasks,
   - daily due-soon/overdue/escalation task generation.
2. Added task APIs in [tasks.py](C:/Hackathon/Assumption%20Radar/Assumption-Radar/api/app/routers/tasks.py):
   - `GET /tasks?scope=mine|team`
   - `POST /tasks` (down-hierarchy assignment checks)
   - `PATCH /tasks/{id}`
3. Added notification APIs in [notifications.py](C:/Hackathon/Assumption%20Radar/Assumption-Radar/api/app/routers/notifications.py):
   - `GET /notifications`
   - `PATCH /notifications/{id}/read`
4. Added cron endpoint in [cron.py](C:/Hackathon/Assumption%20Radar/Assumption-Radar/api/app/routers/cron.py):
   - `POST /cron/daily` protected by `x-cron-secret`.

## Phase 6

1. Added a shared app shell with collapsible role-aware sidebar, top command launcher, and notification dropdown in [app-shell.tsx](C:/Hackathon/Assumption%20Radar/Assumption-Radar/apps/web/components/layout/app-shell.tsx).
2. Added client-state and data-stack foundations:
   - TanStack Query provider in [query-provider.tsx](C:/Hackathon/Assumption%20Radar/Assumption-Radar/apps/web/components/providers/query-provider.tsx),
   - Zustand UI store in [ui-store.ts](C:/Hackathon/Assumption%20Radar/Assumption-Radar/apps/web/store/ui-store.ts),
   - permissions hook and `<Can>` component for conditional UI.
3. Implemented Phase 6 screens:
   - Dashboard with animated stat cards, radar blips, weakest list, and Recharts trend,
   - Decisions list + detail mini graph,
   - Assumptions list with quick check/fail actions + detail,
   - Impact graph screen with simulation toggle and report export,
   - Tasks Kanban/list with drag-and-drop status updates and team scope,
   - Team health page,
   - Admin Roles, Organizations (with org chart manager reassignment), and Teams.
4. Added `GET /decisions/{id}/assumptions` backend endpoint to power decision-detail linked assumptions.
5. Introduced required frontend dependencies for Phase 6 (framer-motion, @xyflow/react, recharts, @tanstack/react-query, zustand, react-hook-form, zod, date-fns, sonner, lucide-react).

## Phase 7

1. Added accessibility and motion guardrails:
   - focus-visible styles and reduced-motion CSS fallback in [globals.css](C:/Hackathon/Assumption%20Radar/Assumption-Radar/apps/web/app/globals.css),
   - `useReducedMotion` handling for impact graph/animated sections.
2. Added reusable loading and empty-state components:
   - [skeleton.tsx](C:/Hackathon/Assumption%20Radar/Assumption-Radar/apps/web/components/ui/skeleton.tsx),
   - [empty-state.tsx](C:/Hackathon/Assumption%20Radar/Assumption-Radar/apps/web/components/ui/empty-state.tsx).
3. Improved responsive navigation and keyboard usability:
   - skip-to-content link in root layout,
   - mobile bottom navigation in app shell,
   - improved ARIA labels for icon-only action buttons.
4. Added loading skeletons and explicit empty states across key screens (dashboard, decisions, assumptions, tasks, impact) for smoother perceived performance and clearer UX in zero-data states.
