-- Phase 1 foundation migration: schema, triggers, constraints, indexes, and baseline RLS.

create extension if not exists pgcrypto;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = timezone('utc', now());
  return new;
end;
$$;

create table if not exists public.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text not null unique,
  created_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.teams (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  name text not null,
  lead_id uuid null,
  created_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.roles (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  name text not null,
  description text,
  is_system boolean not null default false,
  created_at timestamptz not null default timezone('utc', now()),
  unique (org_id, name)
);

create table if not exists public.role_permissions (
  role_id uuid not null references public.roles(id) on delete cascade,
  permission text not null,
  primary key (role_id, permission)
);

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text,
  full_name text,
  avatar_url text,
  org_id uuid null references public.organizations(id) on delete set null,
  team_id uuid null references public.teams(id) on delete set null,
  role_id uuid null references public.roles(id) on delete set null,
  manager_id uuid null references public.profiles(id) on delete set null,
  status text not null default 'pending' check (status in ('pending', 'active', 'suspended')),
  created_at timestamptz not null default timezone('utc', now())
);

alter table public.teams
  add constraint teams_lead_id_fkey
  foreign key (lead_id) references public.profiles(id) on delete set null;

create table if not exists public.decisions (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  team_id uuid null references public.teams(id) on delete set null,
  title text not null,
  description text,
  owner_id uuid not null references public.profiles(id),
  made_on date,
  status text not null default 'active' check (status in ('active', 'at_risk', 'needs_review', 'reversed')),
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.assumptions (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  team_id uuid null references public.teams(id) on delete set null,
  statement text not null,
  owner_id uuid not null references public.profiles(id),
  evidence_text text,
  evidence_url text,
  confidence integer check (confidence between 1 and 5),
  status text not null default 'unchecked' check (status in ('unchecked', 'valid', 'weak', 'failed')),
  last_checked_at timestamptz,
  next_check_on date not null,
  failed_at timestamptz,
  failed_reason text,
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.decision_assumptions (
  decision_id uuid not null references public.decisions(id) on delete cascade,
  assumption_id uuid not null references public.assumptions(id) on delete cascade,
  primary key (decision_id, assumption_id)
);

create table if not exists public.decision_dependencies (
  decision_id uuid not null references public.decisions(id) on delete cascade,
  depends_on_decision_id uuid not null references public.decisions(id) on delete cascade,
  primary key (decision_id, depends_on_decision_id),
  check (decision_id <> depends_on_decision_id)
);

create table if not exists public.assumption_checks (
  id uuid primary key default gen_random_uuid(),
  assumption_id uuid not null references public.assumptions(id) on delete cascade,
  checked_by uuid not null references public.profiles(id),
  result text not null check (result in ('valid', 'weak', 'failed')),
  note text,
  evidence_url text,
  checked_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.tasks (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  title text not null,
  description text,
  type text not null check (type in ('check_assumption', 'review_decision', 'replan', 'custom')),
  assignee_id uuid not null references public.profiles(id),
  assigned_by uuid references public.profiles(id),
  related_assumption_id uuid references public.assumptions(id),
  related_decision_id uuid references public.decisions(id),
  priority text not null default 'medium' check (priority in ('low', 'medium', 'high', 'critical')),
  status text not null default 'todo' check (status in ('todo', 'in_progress', 'done', 'dismissed')),
  due_on date,
  created_at timestamptz not null default timezone('utc', now()),
  completed_at timestamptz
);

create table if not exists public.audit_log (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  actor_id uuid references public.profiles(id),
  action text not null,
  entity_type text not null,
  entity_id uuid,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  title text not null,
  body text not null,
  link text,
  read boolean not null default false,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_teams_org_id on public.teams(org_id);
create index if not exists idx_roles_org_id on public.roles(org_id);
create index if not exists idx_profiles_org_id on public.profiles(org_id);
create index if not exists idx_profiles_team_id on public.profiles(team_id);
create index if not exists idx_profiles_role_id on public.profiles(role_id);
create index if not exists idx_profiles_manager_id on public.profiles(manager_id);

create index if not exists idx_decisions_org_id on public.decisions(org_id);
create index if not exists idx_decisions_team_id on public.decisions(team_id);
create index if not exists idx_decisions_owner_id on public.decisions(owner_id);

create index if not exists idx_assumptions_org_id on public.assumptions(org_id);
create index if not exists idx_assumptions_team_id on public.assumptions(team_id);
create index if not exists idx_assumptions_owner_id on public.assumptions(owner_id);
create index if not exists idx_assumptions_next_check_status on public.assumptions(next_check_on, status);

create index if not exists idx_decision_assumptions_decision_id on public.decision_assumptions(decision_id);
create index if not exists idx_decision_assumptions_assumption_id on public.decision_assumptions(assumption_id);
create index if not exists idx_decision_dependencies_depends_on on public.decision_dependencies(depends_on_decision_id);

create index if not exists idx_assumption_checks_assumption_id on public.assumption_checks(assumption_id);
create index if not exists idx_assumption_checks_checked_by on public.assumption_checks(checked_by);

create index if not exists idx_tasks_org_id on public.tasks(org_id);
create index if not exists idx_tasks_assignee_id on public.tasks(assignee_id);
create index if not exists idx_tasks_related_assumption_id on public.tasks(related_assumption_id);
create index if not exists idx_tasks_related_decision_id on public.tasks(related_decision_id);

create index if not exists idx_audit_log_org_id on public.audit_log(org_id);
create index if not exists idx_audit_log_actor_id on public.audit_log(actor_id);

create index if not exists idx_notifications_user_id on public.notifications(user_id);

create trigger decisions_set_updated_at
before update on public.decisions
for each row execute function public.set_updated_at();

create trigger assumptions_set_updated_at
before update on public.assumptions
for each row execute function public.set_updated_at();

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, email, status)
  values (new.id, new.email, 'pending')
  on conflict (id) do update set
    email = excluded.email;

  return new;
end;
$$;

create trigger on_auth_user_created
after insert on auth.users
for each row execute procedure public.handle_new_auth_user();

create or replace function public.prevent_decision_dependency_cycle()
returns trigger
language plpgsql
as $$
declare
  cycle_found boolean;
begin
  with recursive walk as (
    select dd.depends_on_decision_id
    from public.decision_dependencies dd
    where dd.decision_id = new.depends_on_decision_id

    union all

    select dd.depends_on_decision_id
    from public.decision_dependencies dd
    join walk w on dd.decision_id = w.depends_on_decision_id
  )
  select exists (
    select 1
    from walk
    where depends_on_decision_id = new.decision_id
  ) into cycle_found;

  if cycle_found then
    raise exception 'decision dependency cycle detected';
  end if;

  return new;
end;
$$;

create trigger decision_dependencies_prevent_cycle
before insert on public.decision_dependencies
for each row execute function public.prevent_decision_dependency_cycle();

create or replace function public.current_org_id()
returns uuid
language sql
stable
as $$
  select org_id from public.profiles where id = auth.uid()
$$;

alter table public.organizations enable row level security;
alter table public.teams enable row level security;
alter table public.roles enable row level security;
alter table public.role_permissions enable row level security;
alter table public.profiles enable row level security;
alter table public.decisions enable row level security;
alter table public.assumptions enable row level security;
alter table public.decision_assumptions enable row level security;
alter table public.decision_dependencies enable row level security;
alter table public.assumption_checks enable row level security;
alter table public.tasks enable row level security;
alter table public.audit_log enable row level security;
alter table public.notifications enable row level security;

create policy orgs_select_by_membership on public.organizations
for select
using (id = public.current_org_id());

create policy teams_rw_by_org on public.teams
for all
using (org_id = public.current_org_id())
with check (org_id = public.current_org_id());

create policy roles_rw_by_org on public.roles
for all
using (org_id = public.current_org_id())
with check (org_id = public.current_org_id());

create policy role_permissions_rw_by_role_org on public.role_permissions
for all
using (
  exists (
    select 1
    from public.roles r
    where r.id = role_permissions.role_id
      and r.org_id = public.current_org_id()
  )
)
with check (
  exists (
    select 1
    from public.roles r
    where r.id = role_permissions.role_id
      and r.org_id = public.current_org_id()
  )
);

create policy profiles_select_same_org on public.profiles
for select
using (org_id = public.current_org_id() or id = auth.uid());

create policy profiles_update_self on public.profiles
for update
using (id = auth.uid())
with check (org_id = public.current_org_id() or org_id is null);

create policy decisions_rw_by_org on public.decisions
for all
using (org_id = public.current_org_id())
with check (org_id = public.current_org_id());

create policy assumptions_rw_by_org on public.assumptions
for all
using (org_id = public.current_org_id())
with check (org_id = public.current_org_id());

create policy decision_assumptions_rw_by_org on public.decision_assumptions
for all
using (
  exists (
    select 1
    from public.decisions d
    where d.id = decision_assumptions.decision_id
      and d.org_id = public.current_org_id()
  )
)
with check (
  exists (
    select 1
    from public.decisions d
    where d.id = decision_assumptions.decision_id
      and d.org_id = public.current_org_id()
  )
);

create policy decision_dependencies_rw_by_org on public.decision_dependencies
for all
using (
  exists (
    select 1
    from public.decisions d
    where d.id = decision_dependencies.decision_id
      and d.org_id = public.current_org_id()
  )
)
with check (
  exists (
    select 1
    from public.decisions d
    where d.id = decision_dependencies.decision_id
      and d.org_id = public.current_org_id()
  )
);

create policy assumption_checks_rw_by_org on public.assumption_checks
for all
using (
  exists (
    select 1
    from public.assumptions a
    where a.id = assumption_checks.assumption_id
      and a.org_id = public.current_org_id()
  )
)
with check (
  exists (
    select 1
    from public.assumptions a
    where a.id = assumption_checks.assumption_id
      and a.org_id = public.current_org_id()
  )
);

create policy tasks_rw_by_org on public.tasks
for all
using (org_id = public.current_org_id())
with check (org_id = public.current_org_id());

create policy audit_log_rw_by_org on public.audit_log
for all
using (org_id = public.current_org_id())
with check (org_id = public.current_org_id());

create policy notifications_rw_by_user on public.notifications
for all
using (user_id = auth.uid())
with check (user_id = auth.uid());
