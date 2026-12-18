"use client";

import { useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Background, Controls, Edge, MiniMap, Node, ReactFlow } from "@xyflow/react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Download, PlayCircle } from "lucide-react";
import { toast } from "sonner";

import { apiFetch } from "@/lib/api/client";
import type { ImpactPayload } from "@/lib/api/types";
import { Can } from "@/components/auth/can";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

import "@xyflow/react/dist/style.css";

export default function ImpactPage() {
  const reduceMotion = useReducedMotion();
  const queryClient = useQueryClient();
  const params = useParams<{ assumptionId: string }>();
  const assumptionId = params.assumptionId;
  const [simulate, setSimulate] = useState(true);
  const [reason, setReason] = useState("Assumption has failed validation.");

  const impactQuery = useQuery({
    queryKey: ["impact-view", assumptionId, simulate],
    queryFn: () =>
      apiFetch<ImpactPayload>(simulate ? `/impact/preview/${assumptionId}` : `/impact/${assumptionId}`),
  });

  const failMutation = useMutation({
    mutationFn: () =>
      apiFetch<ImpactPayload>(`/assumptions/${assumptionId}/fail`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      }),
    onSuccess: () => {
      toast.success("Assumption failed and impact propagated");
      setSimulate(false);
      void queryClient.invalidateQueries({ queryKey: ["impact-view", assumptionId] });
      void queryClient.invalidateQueries({ queryKey: ["assumptions"] });
      void queryClient.invalidateQueries({ queryKey: ["decisions"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (error) => toast.error(error instanceof Error ? error.message : "Fail action failed"),
  });

  const payload = impactQuery.data;
  const maxDepth = payload?.summary.max_depth ?? 1;

  const nodes: Node[] = useMemo(
    () =>
      (payload?.nodes ?? []).map((item, index) => {
        const x = item.depth * 280 + 40;
        const y = 80 + (index % 4) * 150;
        return {
          id: item.id,
          position: { x, y },
          data: { label: item.title },
          style: {
            borderRadius: 10,
            border: "1px solid #cbd5e1",
            padding: 8,
            width: 220,
            background: item.type === "assumption" ? "#fee2e2" : item.status === "at_risk" ? "#ffedd5" : "#f8fafc",
          },
        };
      }),
    [payload?.nodes],
  );

  const edges: Edge[] = useMemo(
    () =>
      (payload?.edges ?? []).map((edge, index) => ({
        id: `${edge.source}-${edge.target}-${index}`,
        source: edge.source,
        target: edge.target,
        animated: !reduceMotion,
        label: edge.kind,
      })),
    [payload?.edges, reduceMotion],
  );

  function exportMarkdown() {
    if (!payload) {
      return;
    }
    const markdown = [
      `# Impact report`,
      ``,
      `Assumption: ${payload.assumption.statement}`,
      `Status: ${payload.assumption.status}`,
      ``,
      `## Summary`,
      `- Decisions affected: ${payload.summary.decisions_affected}`,
      `- Owners to notify: ${payload.summary.owners_to_notify}`,
      `- Max depth: ${payload.summary.max_depth}`,
      ``,
      `## Nodes`,
      ...payload.nodes.map((node) => `- [${node.type}] ${node.title} (depth ${node.depth})`),
    ].join("\n");
    const blob = new Blob([markdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `impact-${assumptionId}.md`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="space-y-4">
      {impactQuery.isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-8 w-56" />
          <div className="grid gap-4 xl:grid-cols-4">
            <Skeleton className="h-[620px] w-full rounded-xl xl:col-span-3" />
            <Skeleton className="h-[620px] w-full rounded-xl" />
          </div>
        </div>
      ) : null}

      {!impactQuery.isLoading && !payload ? (
        <EmptyState title="Impact data unavailable" description="Try reloading this page or re-running a simulation." />
      ) : null}

      {!impactQuery.isLoading && payload ? (
      <>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Impact chain</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {simulate ? "Simulation mode" : "Current impact"} · Max depth {maxDepth}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="inline-flex items-center gap-2 text-sm">
            <input type="checkbox" checked={simulate} onChange={(event) => setSimulate(event.target.checked)} />
            Simulate (what-if)
          </label>
          <button
            type="button"
            onClick={exportMarkdown}
            className="inline-flex items-center gap-1 rounded-lg border px-3 py-2 text-sm"
          >
            <Download className="h-4 w-4" /> Export report
          </button>
        </div>
      </header>

      <div className="grid gap-4 xl:grid-cols-4">
        <div className="h-[620px] overflow-hidden rounded-xl border border-slate-200 bg-white/80 dark:border-slate-800 dark:bg-slate-900/70 xl:col-span-3">
          <ReactFlow nodes={nodes} edges={edges} fitView>
            <Background />
            <MiniMap />
            <Controls />
          </ReactFlow>
        </div>

        <aside className="rounded-xl border border-slate-200 bg-white/80 p-4 dark:border-slate-800 dark:bg-slate-900/70">
          <h2 className="text-sm font-medium">Impact summary</h2>
          <ul className="mt-2 text-sm">
            <li>Decisions affected: {payload?.summary.decisions_affected ?? 0}</li>
            <li>Owners to notify: {payload?.summary.owners_to_notify ?? 0}</li>
            <li>Max depth: {payload?.summary.max_depth ?? 0}</li>
          </ul>

          <Can permission="assumption.fail">
            <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
              <p className="mb-2 text-sm font-medium">Fail assumption</p>
              <textarea
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                aria-label="Failure reason"
                className="h-24 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
              <button
                type="button"
                onClick={() => failMutation.mutate()}
                disabled={failMutation.isPending || !reason.trim()}
                className="mt-2 inline-flex w-full items-center justify-center gap-1 rounded-lg bg-red-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-70"
              >
                <PlayCircle className="h-4 w-4" />
                {failMutation.isPending ? "Failing..." : "Fail and propagate"}
              </button>
            </div>
          </Can>

          <AnimatePresence>
            <motion.div
              key={`${payload?.summary.decisions_affected ?? 0}-${payload?.summary.max_depth ?? 0}`}
              initial={reduceMotion ? undefined : { opacity: 0, y: 6 }}
              animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
              className="mt-4 rounded-lg border border-orange-200 bg-orange-50 p-3 text-xs text-orange-800 dark:border-orange-500/30 dark:bg-orange-500/10 dark:text-orange-200"
            >
              Animated propagation is represented with staged edges and highlighted at-risk nodes.
            </motion.div>
          </AnimatePresence>
        </aside>
      </div>
      </>
      ) : null}
    </section>
  );
}
