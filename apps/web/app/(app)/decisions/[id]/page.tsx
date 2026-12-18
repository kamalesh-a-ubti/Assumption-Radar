"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Background, Controls, Edge, MiniMap, Node, ReactFlow } from "@xyflow/react";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import type { Assumption, Decision } from "@/lib/api/types";
import { Can } from "@/components/auth/can";

import "@xyflow/react/dist/style.css";

export default function DecisionDetailPage() {
  const queryClient = useQueryClient();
  const params = useParams<{ id: string }>();
  const decisionId = params.id;
  const [selectedAssumptionId, setSelectedAssumptionId] = useState("");

  const decisionQuery = useQuery({
    queryKey: ["decision", decisionId],
    queryFn: () => apiFetch<Decision>(`/decisions/${decisionId}`),
  });
  const assumptionsQuery = useQuery({
    queryKey: ["decision-assumptions", decisionId],
    queryFn: () => apiFetch<Assumption[]>(`/decisions/${decisionId}/assumptions`),
  });
  const allAssumptionsQuery = useQuery({
    queryKey: ["assumptions"],
    queryFn: () => apiFetch<Assumption[]>("/assumptions"),
  });

  const attachMutation = useMutation({
    mutationFn: (assumptionId: string) =>
      apiFetch<Assumption>(`/decisions/${decisionId}/assumptions`, {
        method: "POST",
        body: JSON.stringify({ assumption_id: assumptionId }),
      }),
    onSuccess: () => {
      toast.success("Assumption linked to decision");
      void queryClient.invalidateQueries({ queryKey: ["decision-assumptions", decisionId] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Failed to link assumption"),
  });

  const decision = decisionQuery.data;
  const assumptions = assumptionsQuery.data ?? [];
  const availableAssumptions = useMemo(() => {
    const linkedIds = new Set(assumptions.map((item) => item.id));
    return (allAssumptionsQuery.data ?? []).filter((item) => !linkedIds.has(item.id));
  }, [allAssumptionsQuery.data, assumptions]);

  useEffect(() => {
    if (!selectedAssumptionId && availableAssumptions.length > 0) {
      setSelectedAssumptionId(availableAssumptions[0].id);
    }
    if (selectedAssumptionId && !availableAssumptions.some((item) => item.id === selectedAssumptionId)) {
      setSelectedAssumptionId(availableAssumptions[0]?.id ?? "");
    }
  }, [availableAssumptions, selectedAssumptionId]);

  const nodes: Node[] = [
    {
      id: decisionId,
      position: { x: 220, y: 120 },
      data: { label: decision?.title ?? "Decision" },
      style: { background: "#eff6ff", border: "1px solid #93c5fd", padding: 8, borderRadius: 8 },
    },
    ...assumptions.map((item, index) => ({
      id: item.id,
      position: { x: 20 + index * 190, y: 0 },
      data: { label: item.statement },
      style: { background: "#f8fafc", border: "1px solid #cbd5e1", padding: 8, borderRadius: 8, width: 170 },
    })),
  ];

  const edges: Edge[] = assumptions.map((item) => ({
    id: `${item.id}-${decisionId}`,
    source: item.id,
    target: decisionId,
    animated: true,
    label: "supports",
  }));

  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-semibold">{decision?.title ?? "Decision"}</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">{decision?.description ?? "No description"}</p>
        <p className="mt-1 text-xs text-slate-500">Status: {decision?.status ?? "-"}</p>
      </header>

      <div className="h-[320px] overflow-hidden rounded-xl border border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-900/70">
        <ReactFlow nodes={nodes} edges={edges} fitView>
          <MiniMap />
          <Controls />
          <Background />
        </ReactFlow>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
        <h2 className="mb-3 text-sm font-medium">Linked assumptions</h2>
        <Can permission="decision.edit">
          <div className="mb-4 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Link existing assumption</p>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={selectedAssumptionId}
                onChange={(event) => setSelectedAssumptionId(event.target.value)}
                className="min-w-[220px] rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                disabled={availableAssumptions.length === 0 || attachMutation.isPending}
              >
                {availableAssumptions.length === 0 ? (
                  <option value="">No unlinked assumptions available</option>
                ) : (
                  availableAssumptions.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.statement}
                    </option>
                  ))
                )}
              </select>
              <button
                type="button"
                onClick={() => attachMutation.mutate(selectedAssumptionId)}
                disabled={!selectedAssumptionId || attachMutation.isPending || availableAssumptions.length === 0}
                className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
              >
                {attachMutation.isPending ? "Linking..." : "Link assumption"}
              </button>
              <Link href="/assumptions" className="text-sm text-indigo-600 hover:underline">
                Manage assumptions
              </Link>
            </div>
          </div>
        </Can>
        <ul className="space-y-2">
          {assumptions.map((assumption) => (
            <li key={assumption.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
              <Link href={`/assumptions/${assumption.id}`} className="font-medium hover:underline">
                {assumption.statement}
              </Link>
              <p className="text-xs text-slate-500">Status: {assumption.status} · Next check: {assumption.next_check_on}</p>
            </li>
          ))}
          {assumptions.length === 0 ? <li className="text-sm text-slate-500">No assumptions linked.</li> : null}
        </ul>
      </div>
    </section>
  );
}
