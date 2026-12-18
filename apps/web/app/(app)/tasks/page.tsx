"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import type { Task } from "@/lib/api/types";
import { usePermissions } from "@/hooks/use-permissions";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

const COLUMNS: Task["status"][] = ["todo", "in_progress", "done"];

export default function TasksPage() {
  const queryClient = useQueryClient();
  const { can } = usePermissions();
  const [view, setView] = useState<"kanban" | "list">("kanban");
  const [scope, setScope] = useState<"mine" | "team">("mine");

  const tasksQuery = useQuery({
    queryKey: ["tasks", scope],
    queryFn: () => apiFetch<Task[]>(`/tasks?scope=${scope}`),
  });

  const updateTaskMutation = useMutation({
    mutationFn: (input: { id: string; status: Task["status"] }) =>
      apiFetch<Task>(`/tasks/${input.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: input.status }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Task update failed"),
  });

  const grouped = useMemo(() => {
    const byStatus: Record<string, Task[]> = { todo: [], in_progress: [], done: [] };
    for (const task of tasksQuery.data ?? []) {
      if (task.status in byStatus) {
        byStatus[task.status].push(task);
      }
    }
    return byStatus;
  }, [tasksQuery.data]);

  function onDrop(taskId: string, status: Task["status"]) {
    updateTaskMutation.mutate({ id: taskId, status });
  }

  if (tasksQuery.isLoading) {
    return (
      <section className="space-y-4">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-16 w-full rounded-xl" />
        <div className="grid gap-3 md:grid-cols-3">
          <Skeleton className="h-72 w-full rounded-xl" />
          <Skeleton className="h-72 w-full rounded-xl" />
          <Skeleton className="h-72 w-full rounded-xl" />
        </div>
      </section>
    );
  }

  return (
    <section className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Tasks</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">Track personal and team execution.</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            className={`rounded-lg border px-3 py-2 text-sm ${view === "kanban" ? "bg-indigo-100 dark:bg-indigo-500/20" : ""}`}
            onClick={() => setView("kanban")}
          >
            Kanban
          </button>
          <button
            type="button"
            className={`rounded-lg border px-3 py-2 text-sm ${view === "list" ? "bg-indigo-100 dark:bg-indigo-500/20" : ""}`}
            onClick={() => setView("list")}
          >
            List
          </button>
          <select
            value={scope}
            onChange={(event) => setScope(event.target.value as "mine" | "team")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
          >
            <option value="mine">My tasks</option>
            {can("task.view_team") ? <option value="team">Team tasks</option> : null}
          </select>
        </div>
      </header>

      {view === "kanban" ? (
        <div className="grid gap-3 md:grid-cols-3">
          {COLUMNS.map((status) => (
            <div
              key={status}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                const taskId = event.dataTransfer.getData("text/task-id");
                if (taskId) {
                  onDrop(taskId, status);
                }
              }}
              className="rounded-xl border border-slate-200 bg-white/80 p-3 dark:border-slate-800 dark:bg-slate-900/70"
            >
              <h2 className="mb-2 text-sm font-medium capitalize">{status.replace("_", " ")}</h2>
              <div className="space-y-2">
                {(grouped[status] ?? []).map((task) => (
                  <article
                    key={task.id}
                    draggable
                    onDragStart={(event) => event.dataTransfer.setData("text/task-id", task.id)}
                    className="cursor-grab rounded-lg border border-slate-200 bg-white p-3 text-sm shadow-sm dark:border-slate-700 dark:bg-slate-950"
                  >
                    <p className="font-medium">{task.title}</p>
                    <p className="mt-1 text-xs text-slate-500">{task.priority} · {task.type}</p>
                  </article>
                ))}
                {(grouped[status] ?? []).length === 0 ? <p className="text-xs text-slate-500">No tasks</p> : null}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-900/70">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-100 text-xs uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">Title</th>
                <th className="px-3 py-2">Priority</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Due</th>
              </tr>
            </thead>
            <tbody>
              {(tasksQuery.data ?? []).map((task) => (
                <tr key={task.id} className="border-t border-slate-200 dark:border-slate-800">
                  <td className="px-3 py-2">{task.title}</td>
                  <td className="px-3 py-2">{task.priority}</td>
                  <td className="px-3 py-2">{task.status}</td>
                  <td className="px-3 py-2">{task.due_on ?? "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {(tasksQuery.data ?? []).length === 0 ? (
        <EmptyState title="No tasks available" description="Tasks will appear here after assignments and automation events." />
      ) : null}
    </section>
  );
}
