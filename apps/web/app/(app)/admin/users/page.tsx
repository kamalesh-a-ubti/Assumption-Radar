"use client";

import { useEffect, useMemo, useState } from "react";

import { apiFetch } from "../../../../lib/api/client";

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
  manager_email: string | null;
};

type Role = {
  id: string;
  name: string;
};

type Team = {
  id: string;
  name: string;
};

export default function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const managers = useMemo(
    () => users.filter((user) => user.role_name === "delivery_manager" || user.role_name === "team_lead"),
    [users],
  );

  async function loadData() {
    setLoading(true);
    setError(null);
    try {
      const [pendingUsers, availableRoles, availableTeams] = await Promise.all([
        apiFetch<AdminUser[]>("/admin/users?status=pending"),
        apiFetch<Role[]>("/roles"),
        apiFetch<Team[]>("/teams"),
      ]);
      setUsers(pendingUsers);
      setRoles(availableRoles);
      setTeams(availableTeams);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function approveUser(user: AdminUser, form: FormData) {
    const roleId = form.get("role_id")?.toString() ?? "";
    const teamId = form.get("team_id")?.toString() ?? "";
    const managerId = form.get("manager_id")?.toString() ?? "";

    try {
      await apiFetch(`/admin/users/${user.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: "active",
          org_id: user.org_id,
          role_id: roleId || null,
          team_id: teamId || null,
          manager_id: managerId || null,
        }),
      });
      await loadData();
    } catch (approveError) {
      setError(approveError instanceof Error ? approveError.message : "Approval failed");
    }
  }

  return (
    <section>
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">Pending approvals</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
          Approve users and assign role, team, and manager.
        </p>
      </header>

      {loading ? <p className="text-sm">Loading...</p> : null}
      {error ? <p className="mb-4 text-sm text-red-600 dark:text-red-400">{error}</p> : null}

      <div className="space-y-4">
        {!loading && users.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm dark:border-slate-800 dark:bg-slate-900">
            No pending users.
          </div>
        ) : null}

        {users.map((user) => (
          <form
            key={user.id}
            className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            action={(formData) => approveUser(user, formData)}
          >
            <div className="mb-4">
              <p className="font-medium">{user.full_name ?? "Unnamed user"}</p>
              <p className="text-sm text-slate-600 dark:text-slate-300">{user.email ?? "No email"}</p>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <label className="text-sm">
                <span className="mb-1 block">Role</span>
                <select
                  required
                  name="role_id"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                  defaultValue=""
                >
                  <option value="" disabled>
                    Select role
                  </option>
                  {roles.map((role) => (
                    <option key={role.id} value={role.id}>
                      {role.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="text-sm">
                <span className="mb-1 block">Team</span>
                <select
                  name="team_id"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                  defaultValue=""
                >
                  <option value="">No team</option>
                  {teams.map((team) => (
                    <option key={team.id} value={team.id}>
                      {team.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="text-sm">
                <span className="mb-1 block">Manager</span>
                <select
                  name="manager_id"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                  defaultValue=""
                >
                  <option value="">No manager</option>
                  {managers.map((manager) => (
                    <option key={manager.id} value={manager.id}>
                      {manager.full_name ?? manager.email ?? manager.id}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <button
              type="submit"
              className="mt-4 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500"
            >
              Approve user
            </button>
          </form>
        ))}
      </div>
    </section>
  );
}
