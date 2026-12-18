"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import type { Assumption, ImpactPayload } from "@/lib/api/types";
import { Can } from "@/components/auth/can";

export default function AssumptionDetailPage() {
  const queryClient = useQueryClient();
  const params = useParams<{ id: string }>();
  const assumptionId = params.id;
  const assumptionQuery = useQuery({
    queryKey: ["assumption", assumptionId],
    queryFn: () => apiFetch<Assumption>(`/assumptions/${assumptionId}`),
  });
  const impactPreviewQuery = useQuery({
    queryKey: ["impact-preview", assumptionId],
    queryFn: () => apiFetch<ImpactPayload>(`/impact/preview/${assumptionId}`),
  });

  const restoreMutation = useMutation({
    mutationFn: () =>
      apiFetch<ImpactPayload>(`/assumptions/${assumptionId}/restore`, {
        method: "POST",
        body: JSON.stringify({ note: "Restored from detail page" }),
      }),
    onSuccess: () => {
      toast.success("Assumption restored and impact recomputed");
      void queryClient.invalidateQueries({ queryKey: ["assumption", assumptionId] });
      void queryClient.invalidateQueries({ queryKey: ["impact-preview", assumptionId] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Restore failed"),
  });

  const assumption = assumptionQuery.data;
  const preview = impactPreviewQuery.data;

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">{assumption?.statement ?? "Assumption"}</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Status: {assumption?.status} · Next check: {assumption?.next_check_on}
        </p>
      </header>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70 lg:col-span-2">
          <h2 className="text-sm font-medium">Evidence and confidence</h2>
          <p className="mt-2 text-sm text-slate-700 dark:text-slate-200">
            {assumption?.evidence_text ?? "No evidence text provided."}
          </p>
          {assumption?.evidence_url ? (
            <a href={assumption.evidence_url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-sm text-indigo-600 underline">
              Open evidence URL
            </a>
          ) : null}
          <p className="mt-3 text-xs text-slate-500">Confidence: {assumption?.confidence ?? "n/a"} / 5</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">Actions</h2>
          <div className="mt-3 space-y-2">
            <Link href={`/impact/${assumptionId}`} className="block rounded-lg border px-3 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800">
              Open impact graph
            </Link>
            <Can permission="assumption.fail">
              <button
                type="button"
                onClick={() => restoreMutation.mutate()}
                className="w-full rounded-lg bg-emerald-600 px-3 py-2 text-sm font-medium text-white"
              >
                Restore assumption
              </button>
            </Can>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="text-sm font-medium">What-if impact preview</h2>
        <p className="mt-2 text-sm">
          Decisions affected: {preview?.summary.decisions_affected ?? 0} · Max depth: {preview?.summary.max_depth ?? 0}
        </p>
      </div>
    </section>
  );
}
