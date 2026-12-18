-- Phase 2 RBAC/org migration: system role seeding and org bootstrap trigger.

create or replace function public.seed_system_roles_for_org(target_org_id uuid)
returns void
language plpgsql
as $$
declare
  role_admin uuid;
  role_delivery_manager uuid;
  role_team_lead uuid;
  role_team_member uuid;
  role_viewer uuid;
begin
  insert into public.roles (org_id, name, description, is_system)
  values
    (target_org_id, 'admin', 'System role: admin', true),
    (target_org_id, 'delivery_manager', 'System role: delivery manager', true),
    (target_org_id, 'team_lead', 'System role: team lead', true),
    (target_org_id, 'team_member', 'System role: team member', true),
    (target_org_id, 'viewer', 'System role: viewer', true)
  on conflict (org_id, name) do update
  set is_system = excluded.is_system;

  select id into role_admin from public.roles where org_id = target_org_id and name = 'admin';
  select id into role_delivery_manager from public.roles where org_id = target_org_id and name = 'delivery_manager';
  select id into role_team_lead from public.roles where org_id = target_org_id and name = 'team_lead';
  select id into role_team_member from public.roles where org_id = target_org_id and name = 'team_member';
  select id into role_viewer from public.roles where org_id = target_org_id and name = 'viewer';

  delete from public.role_permissions where role_id in (
    role_admin, role_delivery_manager, role_team_lead, role_team_member, role_viewer
  );

  insert into public.role_permissions (role_id, permission)
  select role_admin, permission from unnest(array[
    'decision.create', 'decision.edit', 'decision.delete', 'decision.view_all',
    'assumption.create', 'assumption.edit', 'assumption.check', 'assumption.fail', 'assumption.delete',
    'impact.view', 'dashboard.view_team', 'dashboard.view_org',
    'task.assign', 'task.view_team',
    'user.approve', 'user.assign_role',
    'role.manage', 'org.manage', 'team.manage',
    'audit.view'
  ]) permission;

  insert into public.role_permissions (role_id, permission)
  select role_delivery_manager, permission from unnest(array[
    'decision.create', 'decision.edit',
    'assumption.create', 'assumption.edit', 'assumption.check', 'assumption.fail',
    'impact.view', 'dashboard.view_team', 'dashboard.view_org',
    'task.assign', 'task.view_team'
  ]) permission;

  insert into public.role_permissions (role_id, permission)
  select role_team_lead, permission from unnest(array[
    'decision.create', 'decision.edit',
    'assumption.create', 'assumption.edit', 'assumption.check', 'assumption.fail',
    'impact.view', 'dashboard.view_team',
    'task.assign', 'task.view_team'
  ]) permission;

  insert into public.role_permissions (role_id, permission)
  select role_team_member, permission from unnest(array[
    'assumption.create', 'assumption.check'
  ]) permission;

  -- viewer intentionally has no write permissions
end;
$$;

create or replace function public.bootstrap_org_system_roles()
returns trigger
language plpgsql
as $$
begin
  perform public.seed_system_roles_for_org(new.id);
  return new;
end;
$$;

drop trigger if exists organizations_bootstrap_roles on public.organizations;
create trigger organizations_bootstrap_roles
after insert on public.organizations
for each row execute function public.bootstrap_org_system_roles();

do $$
declare
  org_row record;
begin
  for org_row in select id from public.organizations loop
    perform public.seed_system_roles_for_org(org_row.id);
  end loop;
end;
$$;
