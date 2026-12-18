"use client";

import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/lib/api/client";
import type { Assumption, Task } from "@/lib/api/types";
import { usePermissions } from "@/hooks/use-permissions";

export default function TeamPage() {
  const { can } = usePermissions();
  const teamTasksQuery = useQuery({
    queryKey: ["team-tasks"],
    queryFn: () => apiFetch<Task[]>("/tasks?scope=team"),
    enabled: can("task.view_team"),
  });
  const assumptionsQuery = useQuery({
    queryKey: ["team-assumptions"],
    queryFn: () => apiFetch<Assumption[]>("/assumptions"),
  });

  const teamTasks = teamTasksQuery.data ?? [];
  const assumptions = assumptionsQuery.data ?? [];

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">Team health</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">Role-scoped team summary and execution signals.</p>
      </header>

      <div className="grid gap-3 md:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <p className="text-xs text-slate-500">Team tasks</p>
          <p className="mt-2 text-3xl font-semibold">{teamTasks.length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <p className="text-xs text-slate-500">Critical tasks</p>
          <p className="mt-2 text-3xl font-semibold">{teamTasks.filter((item) => item.priority === "critical").length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <p className="text-xs text-slate-500">Failed assumptions</p>
          <p className="mt-2 text-3xl font-semibold">{assumptions.filter((item) => item.status === "failed").length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <p className="text-xs text-slate-500">At-risk indicators</p>
          <p className="mt-2 text-3xl font-semibold">{assumptions.filter((item) => item.status === "weak").length}</p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="mb-3 text-sm font-medium">Team tasks</h2>
        <ul className="space-y-2 text-sm">
          {teamTasks.slice(0, 12).map((task) => (
            <li key={task.id} className="rounded-lg border border-slate-200 p-2 dark:border-slate-700">
              <p className="font-medium">{task.title}</p>
              <p className="text-xs text-slate-500">
                {task.status} · {task.priority} · assignee {task.assignee_id}
              </p>
            </li>
          ))}
          {teamTasks.length === 0 ? <li className="text-slate-500">No team tasks in your scope.</li> : null}
        </ul>
      </div>
    </section>
  );
}
