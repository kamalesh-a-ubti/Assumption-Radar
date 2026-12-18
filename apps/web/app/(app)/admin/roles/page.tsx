"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import { PERMISSION_KEYS } from "@/lib/permissions";

type Role = {
  id: string;
  org_id: string;
  name: string;
  description: string | null;
  is_system: boolean;
  permissions: string[];
};

export default function AdminRolesPage() {
  const queryClient = useQueryClient();
  const rolesQuery = useQuery({
    queryKey: ["roles"],
    queryFn: () => apiFetch<Role[]>("/roles"),
  });
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [selectedPermissions, setSelectedPermissions] = useState<string[]>([]);

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<Role>("/roles", {
        method: "POST",
        body: JSON.stringify({
          name,
          description: description || null,
          permissions: selectedPermissions,
        }),
      }),
    onSuccess: () => {
      toast.success("Role created");
      setName("");
      setDescription("");
      setSelectedPermissions([]);
      void queryClient.invalidateQueries({ queryKey: ["roles"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Role creation failed"),
  });

  const systemRoles = useMemo(() => (rolesQuery.data ?? []).filter((item) => item.is_system), [rolesQuery.data]);
  const customRoles = useMemo(() => (rolesQuery.data ?? []).filter((item) => !item.is_system), [rolesQuery.data]);

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">Roles</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">Create and manage dynamic roles via permission matrix.</p>
      </header>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="mb-3 text-sm font-medium">Create role</h2>
        <div className="grid gap-3 md:grid-cols-2">
          <input
            placeholder="Role name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            placeholder="Description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
        </div>
        <div className="mt-3 grid gap-2 md:grid-cols-3">
          {PERMISSION_KEYS.map((permission) => {
            const checked = selectedPermissions.includes(permission);
            return (
              <label key={permission} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-2 py-1 text-xs dark:border-slate-700">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(event) =>
                    setSelectedPermissions((current) =>
                      event.target.checked ? [...current, permission] : current.filter((value) => value !== permission),
                    )
                  }
                />
                {permission}
              </label>
            );
          })}
        </div>
        <button
          type="button"
          onClick={() => createMutation.mutate()}
          disabled={createMutation.isPending || !name.trim()}
          className="mt-3 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
        >
          Create role
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">System roles</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {systemRoles.map((role) => (
              <li key={role.id} className="rounded-lg border border-slate-200 p-2 dark:border-slate-700">
                <p className="font-medium">{role.name}</p>
                <p className="mt-1 text-xs text-slate-500">{role.permissions.length} permissions</p>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">Custom roles</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {customRoles.map((role) => (
              <li key={role.id} className="rounded-lg border border-slate-200 p-2 dark:border-slate-700">
                <p className="font-medium">{role.name}</p>
                <p className="mt-1 text-xs text-slate-500">{role.permissions.length} permissions</p>
              </li>
            ))}
            {customRoles.length === 0 ? <li className="text-slate-500">No custom roles yet.</li> : null}
          </ul>
        </div>
      </div>
    </section>
  );
}
