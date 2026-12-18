"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Background, Controls, Edge, MiniMap, Node, OnConnect, ReactFlow } from "@xyflow/react";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";

import "@xyflow/react/dist/style.css";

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
  email: string | null;
  full_name: string | null;
  status: "pending" | "active" | "suspended";
  org_id: string | null;
  team_id: string | null;
  role_id: string | null;
  role_name: string | null;
  manager_id: string | null;
};

export default function OrganizationsPage() {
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

  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("");

  const createOrgMutation = useMutation({
    mutationFn: () =>
      apiFetch<Organization>("/organizations", {
        method: "POST",
        body: JSON.stringify({ name: orgName, slug: orgSlug }),
      }),
    onSuccess: () => {
      toast.success("Organization created");
      setOrgName("");
      setOrgSlug("");
      void queryClient.invalidateQueries({ queryKey: ["organizations"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Organization creation failed"),
  });

  const reassignMutation = useMutation({
    mutationFn: (input: { userId: string; managerId: string }) =>
      apiFetch(`/admin/users/${input.userId}`, {
        method: "PATCH",
        body: JSON.stringify({ manager_id: input.managerId }),
      }),
    onSuccess: () => {
      toast.success("Manager reassigned");
      void queryClient.invalidateQueries({ queryKey: ["admin-users-all"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Reassignment failed"),
  });

  const nodes: Node[] = useMemo(
    () =>
      (usersQuery.data ?? []).map((user, index) => ({
        id: user.id,
        position: { x: (index % 4) * 260 + 40, y: Math.floor(index / 4) * 130 + 40 },
        data: { label: `${user.full_name ?? user.email ?? user.id} (${user.role_name ?? "unassigned"})` },
        style: {
          borderRadius: 8,
          border: "1px solid #cbd5e1",
          background: "#ffffff",
          width: 220,
          padding: 8,
        },
      })),
    [usersQuery.data],
  );
  const edges: Edge[] = useMemo(
    () =>
      (usersQuery.data ?? [])
        .filter((user) => user.manager_id)
        .map((user) => ({
          id: `${user.manager_id}-${user.id}`,
          source: user.manager_id!,
          target: user.id,
          animated: true,
        })),
    [usersQuery.data],
  );

  const onConnect: OnConnect = (connection) => {
    if (!connection.source || !connection.target) {
      return;
    }
    if (connection.source === connection.target) {
      return;
    }
    if (!window.confirm("Reassign this user to the selected manager?")) {
      return;
    }
    reassignMutation.mutate({ userId: connection.target, managerId: connection.source });
  };

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">Organizations</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">Manage org entities and hierarchy graph.</p>
      </header>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="mb-2 text-sm font-medium">Create organization</h2>
          <input
            placeholder="Name"
            value={orgName}
            onChange={(event) => setOrgName(event.target.value)}
            className="mb-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            placeholder="Slug"
            value={orgSlug}
            onChange={(event) => setOrgSlug(event.target.value)}
            className="mb-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="button"
            onClick={() => createOrgMutation.mutate()}
            disabled={createOrgMutation.isPending || !orgName.trim() || !orgSlug.trim()}
            className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
          >
            Create
          </button>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70 lg:col-span-2">
          <h2 className="mb-2 text-sm font-medium">Organizations</h2>
          <ul className="grid gap-2 text-sm md:grid-cols-2">
            {(organizationsQuery.data ?? []).map((org) => (
              <li key={org.id} className="rounded-lg border border-slate-200 p-2 dark:border-slate-700">
                <p className="font-medium">{org.name}</p>
                <p className="text-xs text-slate-500">{org.slug}</p>
              </li>
            ))}
          </ul>
          <h3 className="mt-4 mb-2 text-sm font-medium">Teams ({teamsQuery.data?.length ?? 0})</h3>
          <ul className="grid gap-2 text-sm md:grid-cols-2">
            {(teamsQuery.data ?? []).map((team) => (
              <li key={team.id} className="rounded-lg border border-slate-200 p-2 dark:border-slate-700">
                <p className="font-medium">{team.name}</p>
                <p className="text-xs text-slate-500">Lead: {team.lead_id ?? "unassigned"}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="mb-2 text-sm font-medium">Org chart (drag connection to reassign manager)</h2>
        <div className="h-[520px] overflow-hidden rounded-lg border border-slate-200 dark:border-slate-700">
          <ReactFlow nodes={nodes} edges={edges} fitView onConnect={onConnect}>
            <Background />
            <MiniMap />
            <Controls />
          </ReactFlow>
        </div>
      </div>
    </section>
  );
}
