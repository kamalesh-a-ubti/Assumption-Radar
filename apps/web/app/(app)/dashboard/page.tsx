"use client";

import { motion } from "framer-motion";
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { addDays, formatISO, isBefore, parseISO } from "date-fns";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { apiFetch } from "@/lib/api/client";
import type { Assumption, Decision, Task } from "@/lib/api/types";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

const statusColor: Record<string, string> = {
  valid: "bg-emerald-500",
  unchecked: "bg-slate-500",
  weak: "bg-amber-500",
  failed: "bg-red-500",
};

export default function DashboardPage() {
  const assumptionsQuery = useQuery({
    queryKey: ["dashboard-assumptions"],
    queryFn: () => apiFetch<Assumption[]>("/assumptions"),
  });
  const decisionsQuery = useQuery({
    queryKey: ["dashboard-decisions"],
    queryFn: () => apiFetch<Decision[]>("/decisions"),
  });
  const tasksQuery = useQuery({
    queryKey: ["dashboard-tasks"],
    queryFn: () => apiFetch<Task[]>("/tasks?scope=mine"),
  });

  const stats = useMemo(() => {
    const assumptions = assumptionsQuery.data ?? [];
    const decisions = decisionsQuery.data ?? [];
    const today = new Date();
    const dueSoon = addDays(today, 3);

    const overdueOrUnchecked = assumptions.filter(
      (item) => item.status === "unchecked" || isBefore(parseISO(item.next_check_on), today),
    ).length;
    return {
      totalAssumptions: assumptions.length,
      overdueOrUnchecked,
      weak: assumptions.filter((item) => item.status === "weak").length,
      failed: assumptions.filter((item) => item.status === "failed").length,
      atRiskDecisions: decisions.filter((item) => item.status === "at_risk").length,
      needsChecking: assumptions
        .filter((item) => isBefore(parseISO(item.next_check_on), dueSoon))
        .sort((a, b) => a.next_check_on.localeCompare(b.next_check_on))
        .slice(0, 6),
      weakest: [...assumptions]
        .sort((a, b) => (a.confidence ?? 3) - (b.confidence ?? 3))
        .slice(0, 5),
    };
  }, [assumptionsQuery.data, decisionsQuery.data]);

  const trendData = useMemo(() => {
    const assumptions = assumptionsQuery.data ?? [];
    return Array.from({ length: 7 }, (_, index) => {
      const date = addDays(new Date(), -index);
      const day = formatISO(date, { representation: "date" });
      return {
        day,
        valid: assumptions.filter((item) => item.status === "valid").length,
        weak: assumptions.filter((item) => item.status === "weak").length,
        failed: assumptions.filter((item) => item.status === "failed").length,
      };
    }).reverse();
  }, [assumptionsQuery.data]);

  if (assumptionsQuery.isLoading || decisionsQuery.isLoading || tasksQuery.isLoading) {
    return (
      <section className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-3 md:grid-cols-5">
          {Array.from({ length: 5 }).map((_, index) => (
            <Skeleton key={index} className="h-24 w-full rounded-xl" />
          ))}
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Skeleton className="h-80 w-full rounded-xl lg:col-span-2" />
          <Skeleton className="h-80 w-full rounded-xl" />
        </div>
      </section>
    );
  }

  if ((assumptionsQuery.data ?? []).length === 0 && (decisionsQuery.data ?? []).length === 0) {
    return (
      <section>
        <EmptyState
          title="No decision data yet"
          description="Create decisions and assumptions to populate the dashboard radar and trends."
        />
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          risk = (6 - confidence) + (3 if overdue else 0) + (2 if no evidence else 0) + (2 if unchecked else 0) +
          1.5 * transitive_decision_count
        </p>
      </header>

      <div className="grid gap-3 md:grid-cols-5">
        {[
          { label: "Total", value: stats.totalAssumptions },
          { label: "Unchecked/Overdue", value: stats.overdueOrUnchecked },
          { label: "Weak", value: stats.weak },
          { label: "Failed", value: stats.failed },
          { label: "At-Risk Decisions", value: stats.atRiskDecisions },
        ].map((item, index) => (
          <motion.div
            key={item.label}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.05 }}
            className="rounded-xl border border-slate-200 bg-white/80 p-4 shadow-sm backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/70"
          >
            <p className="text-xs text-slate-500">{item.label}</p>
            <p className="mt-2 text-3xl font-semibold">{item.value}</p>
          </motion.div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">Radar</h2>
          <div className="relative mt-3 h-64 rounded-xl border border-dashed border-slate-300 p-4 dark:border-slate-700">
            {[100, 70, 40].map((size) => (
              <div
                key={size}
                className="absolute left-1/2 top-1/2 rounded-full border border-slate-300/70 dark:border-slate-700/70"
                style={{
                  width: `${size}%`,
                  height: `${size}%`,
                  transform: "translate(-50%, -50%)",
                }}
              />
            ))}
            {(assumptionsQuery.data ?? []).slice(0, 18).map((item, index) => (
              <motion.div
                key={item.id}
                className={`absolute h-3 w-3 rounded-full ${statusColor[item.status] ?? "bg-slate-500"}`}
                style={{
                  left: `${15 + ((index * 19) % 70)}%`,
                  top: `${10 + ((index * 13) % 80)}%`,
                }}
                animate={item.status === "failed" ? { scale: [1, 1.25, 1] } : undefined}
                transition={item.status === "failed" ? { repeat: Infinity, duration: 1.4 } : undefined}
                title={`${item.statement} (${item.status})`}
              />
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">Needs checking</h2>
          <ul className="mt-3 space-y-2">
            {stats.needsChecking.map((item) => (
              <li key={item.id} className="rounded-lg border border-slate-200 p-2 text-sm dark:border-slate-700">
                <p className="font-medium">{item.statement}</p>
                <p className="text-xs text-slate-500">Due {item.next_check_on}</p>
              </li>
            ))}
            {stats.needsChecking.length === 0 ? <li className="text-sm text-slate-500">All checks are up to date.</li> : null}
          </ul>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">Weakest assumptions</h2>
          <ul className="mt-3 space-y-2">
            {stats.weakest.map((item) => (
              <li key={item.id} className="rounded-lg border border-slate-200 p-2 text-sm dark:border-slate-700">
                <p className="font-medium">{item.statement}</p>
                <p className="text-xs text-slate-500" title="Lower confidence and missing evidence increase risk.">
                  Confidence: {item.confidence ?? "n/a"} · status: {item.status}
                </p>
              </li>
            ))}
            {stats.weakest.length === 0 ? <li className="text-sm text-slate-500">No assumptions yet.</li> : null}
          </ul>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70 lg:col-span-2">
          <h2 className="mb-3 text-sm font-medium">Assumption health trend</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData}>
                <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area type="monotone" dataKey="valid" stackId="1" stroke="#10b981" fill="#10b98155" />
                <Area type="monotone" dataKey="weak" stackId="1" stroke="#f59e0b" fill="#f59e0b55" />
                <Area type="monotone" dataKey="failed" stackId="1" stroke="#ef4444" fill="#ef444455" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">My tasks</h2>
          <ul className="mt-3 space-y-2">
            {(tasksQuery.data ?? []).slice(0, 6).map((task) => (
              <li key={task.id} className="rounded-lg border border-slate-200 p-2 text-sm dark:border-slate-700">
                <p className="font-medium">{task.title}</p>
                <p className="text-xs text-slate-500">{task.priority} · {task.status}</p>
              </li>
            ))}
            {(tasksQuery.data ?? []).length === 0 ? <li className="text-sm text-slate-500">No tasks assigned.</li> : null}
          </ul>
        </div>
      </div>
    </section>
  );
}
