"use client";

import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Grid2X2, List, Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import type { Decision } from "@/lib/api/types";
import { useMe } from "@/hooks/use-me";
import { Can } from "@/components/auth/can";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

const createDecisionSchema = z.object({
  title: z.string().min(2),
  description: z.string().optional(),
  owner_id: z.string().uuid(),
});

type CreateDecisionInput = z.infer<typeof createDecisionSchema>;

export default function DecisionsPage() {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const decisionsQuery = useQuery({
    queryKey: ["decisions"],
    queryFn: () => apiFetch<Decision[]>("/decisions"),
  });
  const [view, setView] = useState<"table" | "card">("table");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [showCreate, setShowCreate] = useState(false);

  const form = useForm<CreateDecisionInput>({
    resolver: zodResolver(createDecisionSchema),
    defaultValues: {
      title: "",
      description: "",
      owner_id: me?.profile?.id ?? "",
    },
  });

  const createMutation = useMutation({
    mutationFn: (input: CreateDecisionInput) =>
      apiFetch<Decision>("/decisions", {
        method: "POST",
        body: JSON.stringify({
          ...input,
          owner_id: input.owner_id,
          status: "active",
        }),
      }),
    onSuccess: () => {
      toast.success("Decision created");
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
      form.reset({ title: "", description: "", owner_id: me?.profile?.id ?? "" });
      setShowCreate(false);
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : "Failed to create decision");
    },
  });

  const decisions = (decisionsQuery.data ?? []).filter((item) =>
    statusFilter === "all" ? true : item.status === statusFilter,
  );

  if (decisionsQuery.isLoading) {
    return (
      <section className="space-y-4">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-28 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </section>
    );
  }

  return (
    <section className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Decisions</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">Track decision health and linked assumptions.</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            className={`rounded-lg border px-3 py-2 text-sm ${view === "table" ? "bg-indigo-100 dark:bg-indigo-500/20" : ""}`}
            onClick={() => setView("table")}
            aria-label="Table view"
          >
            <List className="h-4 w-4" />
          </button>
          <button
            type="button"
            className={`rounded-lg border px-3 py-2 text-sm ${view === "card" ? "bg-indigo-100 dark:bg-indigo-500/20" : ""}`}
            onClick={() => setView("card")}
            aria-label="Card view"
          >
            <Grid2X2 className="h-4 w-4" />
          </button>
          <Can permission="decision.create">
            <button
              type="button"
              onClick={() => setShowCreate((value) => !value)}
              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white"
            >
              <Plus className="h-4 w-4" /> New
            </button>
          </Can>
        </div>
      </header>

      <div className="flex items-center gap-2">
        <label className="text-sm">Status:</label>
        <select
          value={statusFilter}
          onChange={(event) => setStatusFilter(event.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
        >
          <option value="all">All</option>
          <option value="active">Active</option>
          <option value="at_risk">At Risk</option>
          <option value="needs_review">Needs Review</option>
          <option value="reversed">Reversed</option>
        </select>
      </div>

      <AnimatePresence>
        {showCreate ? (
          <motion.form
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            onSubmit={form.handleSubmit((value) => createMutation.mutate(value))}
            className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70"
          >
            <h2 className="mb-3 text-sm font-medium">Create decision</h2>
            <div className="grid gap-3 md:grid-cols-3">
              <input
                placeholder="Title"
                {...form.register("title")}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                placeholder="Description"
                {...form.register("description")}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                placeholder="Owner id"
                {...form.register("owner_id")}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="mt-3">
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
              >
                {createMutation.isPending ? "Creating..." : "Create"}
              </button>
            </div>
          </motion.form>
        ) : null}
      </AnimatePresence>

      {view === "table" ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-900/70">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-100 text-xs uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              <tr>
                <th className="px-3 py-2">Title</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Owner</th>
                <th className="px-3 py-2">Updated</th>
              </tr>
            </thead>
            <tbody>
              {decisions.map((item) => (
                <tr key={item.id} className="border-t border-slate-200 dark:border-slate-800">
                  <td className="px-3 py-2">
                    <Link href={`/decisions/${item.id}`} className="font-medium hover:underline">
                      {item.title}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{item.status}</td>
                  <td className="px-3 py-2">{item.owner_id}</td>
                  <td className="px-3 py-2">{new Date(item.updated_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {decisions.map((item) => (
            <Link
              key={item.id}
              href={`/decisions/${item.id}`}
              className="rounded-xl border border-slate-200 bg-white/80 p-4 shadow-sm transition hover:-translate-y-0.5 dark:border-slate-800 dark:bg-slate-900/70"
            >
              <p className="font-medium">{item.title}</p>
              <p className="mt-1 text-xs text-slate-500">{item.status}</p>
              <p className="mt-3 text-xs text-slate-500">{item.description ?? "No description"}</p>
            </Link>
          ))}
        </div>
      )}

      {decisions.length === 0 ? (
        <EmptyState
          title="No decisions found"
          description="Try changing filters or create a new decision to start tracking assumption-backed outcomes."
        />
      ) : null}
    </section>
  );
}
