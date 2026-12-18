# Decisions

## Phase 1

1. Used pnpm workspaces with a single Next.js app at apps/web and a Python API package at api.
2. Implemented Supabase JWT verification via HS256 secret (`SUPABASE_JWT_SECRET`) in FastAPI for predictable local/serverless behavior.
3. Added conservative baseline RLS policies that enforce org scoping and ownership constraints; stricter role/hierarchy constraints will be layered in Phase 2.
4. Added an app-level cycle prevention trigger for decision dependencies at the database layer for stronger integrity.
5. Added a minimal `/api/me` endpoint in Foundation to validate auth wiring before full RBAC endpoints in Phase 2.
