-- Avoid RLS recursion when policies on profiles call current_org_id().
create or replace function public.current_org_id()
returns uuid
language sql
stable
security definer
set search_path = public
as $$
  select org_id
  from public.profiles
  where id = auth.uid()
  limit 1
$$;

revoke all on function public.current_org_id() from public;
grant execute on function public.current_org_id() to authenticated;
