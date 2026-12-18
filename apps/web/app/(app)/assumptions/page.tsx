"use client";

import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDistanceToNowStrict, parseISO } from "date-fns";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import type { Assumption } from "@/lib/api/types";
import { useMe } from "@/hooks/use-me";
import { Can } from "@/components/auth/can";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

const createAssumptionSchema = z.object({
  statement: z.string().min(3),
  owner_id: z.string().uuid(),
  next_check_on: z.string().min(1),
  evidence_text: z.string().optional(),
  confidence: z.string().regex(/^[1-5]$/),
});

type CreateAssumptionInput = z.infer<typeof createAssumptionSchema>;

export default function AssumptionsPage() {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const assumptionsQuery = useQuery({
    queryKey: ["assumptions"],
    queryFn: () => apiFetch<Assumption[]>("/assumptions"),
  });

  const form = useForm<CreateAssumptionInput>({
    resolver: zodResolver(createAssumptionSchema),
    defaultValues: {
      statement: "",
      owner_id: me?.profile?.id ?? "",
      next_check_on: "",
      evidence_text: "",
      confidence: "3",
    },
  });

  const createMutation = useMutation({
    mutationFn: (input: CreateAssumptionInput) =>
      apiFetch<Assumption>("/assumptions", {
        method: "POST",
        body: JSON.stringify({
          statement: input.statement,
          owner_id: input.owner_id,
          next_check_on: input.next_check_on,
          confidence: Number(input.confidence),
          evidence_text: input.evidence_text || null,
        }),
      }),
    onSuccess: () => {
      toast.success("Assumption created");
      void queryClient.invalidateQueries({ queryKey: ["assumptions"] });
      form.reset({
        statement: "",
        owner_id: me?.profile?.id ?? "",
        next_check_on: "",
        evidence_text: "",
        confidence: "3",
      });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Failed to create assumption"),
  });

  const checkMutation = useMutation({
    mutationFn: (input: { id: string; result: "valid" | "weak" | "failed" }) =>
      apiFetch(`/assumptions/${input.id}/check`, {
        method: "POST",
        body: JSON.stringify({ result: input.result, note: `Marked as ${input.result} from assumptions table` }),
      }),
    onSuccess: () => {
      toast.success("Assumption updated");
      void queryClient.invalidateQueries({ queryKey: ["assumptions"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Failed to check assumption"),
  });

  const failMutation = useMutation({
    mutationFn: (input: { id: string; reason: string }) =>
      apiFetch(`/assumptions/${input.id}/fail`, {
        method: "POST",
        body: JSON.stringify({ reason: input.reason }),
      }),
    onSuccess: () => {
      toast.success("Assumption failed; impact propagated");
      void queryClient.invalidateQueries({ queryKey: ["assumptions"] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Failed to mark assumption failed"),
  });

  if (assumptionsQuery.isLoading) {
    return (
      <section className="space-y-4">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </section>
    );
  }

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">Assumptions</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">Monitor confidence, due checks, and impact risk.</p>
      </header>

      <Can permission="assumption.create">
        <form
          onSubmit={form.handleSubmit((value) => createMutation.mutate(value))}
          className="grid gap-3 rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70 md:grid-cols-5"
        >
          <input
            placeholder="Statement"
            {...form.register("statement")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950 md:col-span-2"
          />
          <input
            type="date"
            {...form.register("next_check_on")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="number"
            min={1}
            max={5}
            {...form.register("confidence")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="submit"
            disabled={createMutation.isPending}
            className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
          >
            Add assumption
          </button>
        </form>
      </Can>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-900/70">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-100 text-xs uppercase text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            <tr>
              <th className="px-3 py-2">Statement</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">Owner</th>
              <th className="px-3 py-2">Next Check</th>
              <th className="px-3 py-2">Actions</th>
            </tr>
          </thead>
          <tbody>
            {(assumptionsQuery.data ?? []).map((item) => {
              const nextCheckDate = parseISO(item.next_check_on);
              const isOverdue = nextCheckDate < new Date();
              return (
                <tr key={item.id} className="border-t border-slate-200 dark:border-slate-800">
                  <td className="px-3 py-2">
                    <Link href={`/assumptions/${item.id}`} className="font-medium hover:underline">
                      {item.statement}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{item.status}</td>
                  <td className="px-3 py-2">{item.owner_id}</td>
                  <td className={`px-3 py-2 ${isOverdue ? "text-red-600 dark:text-red-400" : ""}`}>
                    {item.next_check_on} ({formatDistanceToNowStrict(nextCheckDate, { addSuffix: true })})
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => checkMutation.mutate({ id: item.id, result: "valid" })}
                        className="rounded-md border border-emerald-300 px-2 py-1 text-emerald-700 dark:border-emerald-500/60 dark:text-emerald-300"
                        aria-label={`Mark ${item.statement} as valid`}
                      >
                        <CheckCircle2 className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => checkMutation.mutate({ id: item.id, result: "weak" })}
                        className="rounded-md border border-amber-300 px-2 py-1 text-amber-700 dark:border-amber-500/60 dark:text-amber-300"
                        aria-label={`Mark ${item.statement} as weak`}
                      >
                        <AlertTriangle className="h-4 w-4" />
                      </button>
                      <Can permission="assumption.fail">
                        <button
                          type="button"
                          onClick={() => failMutation.mutate({ id: item.id, reason: "Failed from assumptions table quick action" })}
                          className="rounded-md border border-red-300 px-2 py-1 text-red-700 dark:border-red-500/60 dark:text-red-300"
                          aria-label={`Fail assumption ${item.statement}`}
                        >
                          <XCircle className="h-4 w-4" />
                        </button>
                      </Can>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {(assumptionsQuery.data ?? []).length === 0 ? (
        <EmptyState
          title="No assumptions recorded"
          description="Add assumptions with owners and check dates to begin monitoring risk."
        />
      ) : null}
    </section>
  );
}
