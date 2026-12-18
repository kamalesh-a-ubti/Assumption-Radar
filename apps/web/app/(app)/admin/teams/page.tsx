"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";

type Organization = {
  id: string;
  name: string;
  slug: string;
};

type Team = {
  id: string;
  org_id: string;
  name: string;
  lead_id: string | null;
};

type AdminUser = {
  id: string;
  full_name: string | null;
  email: string | null;
  role_name: string | null;
};

export default function TeamsAdminPage() {
  const queryClient = useQueryClient();
  const organizationsQuery = useQuery({
    queryKey: ["organizations"],
    queryFn: () => apiFetch<Organization[]>("/organizations"),
  });
  const teamsQuery = useQuery({
    queryKey: ["teams"],
    queryFn: () => apiFetch<Team[]>("/teams"),
  });
  const usersQuery = useQuery({
    queryKey: ["admin-users-all"],
    queryFn: () => apiFetch<AdminUser[]>("/admin/users"),
  });

  const [name, setName] = useState("");
  const [orgId, setOrgId] = useState("");
  const [leadId, setLeadId] = useState("");

  const eligibleLeads = useMemo(
    () => (usersQuery.data ?? []).filter((user) => user.role_name === "team_lead" || user.role_name === "delivery_manager"),
    [usersQuery.data],
  );

  const createTeamMutation = useMutation({
    mutationFn: () =>
      apiFetch<Team>("/teams", {
        method: "POST",
        body: JSON.stringify({
          name,
          org_id: orgId,
          lead_id: leadId || null,
        }),
      }),
    onSuccess: () => {
      toast.success("Team created");
      setName("");
      setLeadId("");
      void queryClient.invalidateQueries({ queryKey: ["teams"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Team creation failed"),
  });

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">Teams</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">Configure teams and leads.</p>
      </header>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="mb-3 text-sm font-medium">Create team</h2>
        <div className="grid gap-3 md:grid-cols-4">
          <input
            placeholder="Team name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            value={orgId}
            onChange={(event) => setOrgId(event.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">Select organization</option>
            {(organizationsQuery.data ?? []).map((org) => (
              <option key={org.id} value={org.id}>
                {org.name}
              </option>
            ))}
          </select>
          <select
            value={leadId}
            onChange={(event) => setLeadId(event.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">No lead</option>
            {eligibleLeads.map((user) => (
              <option key={user.id} value={user.id}>
                {user.full_name ?? user.email ?? user.id}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => createTeamMutation.mutate()}
            disabled={createTeamMutation.isPending || !name.trim() || !orgId}
            className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
          >
            Create team
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="mb-3 text-sm font-medium">Current teams</h2>
        <ul className="grid gap-2 text-sm md:grid-cols-2">
          {(teamsQuery.data ?? []).map((team) => (
            <li key={team.id} className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
              <p className="font-medium">{team.name}</p>
              <p className="text-xs text-slate-500">Org: {team.org_id}</p>
              <p className="text-xs text-slate-500">Lead: {team.lead_id ?? "unassigned"}</p>
            </li>
          ))}
          {(teamsQuery.data ?? []).length === 0 ? <li className="text-slate-500">No teams configured yet.</li> : null}
        </ul>
      </div>
    </section>
  );
}
