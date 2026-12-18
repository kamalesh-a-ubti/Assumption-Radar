"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";

import { apiFetch } from "@/lib/api/client";
import type { Assumption, Decision } from "@/lib/api/types";
import { useUiStore } from "@/store/ui-store";

export function CommandPalette() {
  const commandPaletteOpen = useUiStore((state) => state.commandPaletteOpen);
  const setCommandPaletteOpen = useUiStore((state) => state.setCommandPaletteOpen);
  const [query, setQuery] = useState("");

  const decisionsQuery = useQuery({
    queryKey: ["command-decisions"],
    queryFn: () => apiFetch<Decision[]>("/decisions"),
    enabled: commandPaletteOpen,
  });
  const assumptionsQuery = useQuery({
    queryKey: ["command-assumptions"],
    queryFn: () => apiFetch<Assumption[]>("/assumptions"),
    enabled: commandPaletteOpen,
  });

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandPaletteOpen(true);
      }
      if (event.key === "Escape") {
        setCommandPaletteOpen(false);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setCommandPaletteOpen]);

  const options = useMemo(() => {
    const text = query.trim().toLowerCase();
    const decisionItems = (decisionsQuery.data ?? []).map((item) => ({
      id: item.id,
      label: item.title,
      href: `/decisions/${item.id}`,
      kind: "Decision",
    }));
    const assumptionItems = (assumptionsQuery.data ?? []).map((item) => ({
      id: item.id,
      label: item.statement,
      href: `/assumptions/${item.id}`,
      kind: "Assumption",
    }));
    const merged = [...decisionItems, ...assumptionItems];
    if (!text) {
      return merged.slice(0, 10);
    }
    return merged.filter((item) => item.label.toLowerCase().includes(text)).slice(0, 10);
  }, [assumptionsQuery.data, decisionsQuery.data, query]);

  return (
    <AnimatePresence>
      {commandPaletteOpen ? (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 bg-slate-950/60 p-4"
          onClick={() => setCommandPaletteOpen(false)}
        >
          <motion.div
            initial={{ y: -16, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: -16, opacity: 0 }}
            className="mx-auto mt-20 w-full max-w-2xl rounded-xl border border-slate-200 bg-white p-3 shadow-2xl dark:border-slate-800 dark:bg-slate-900"
            onClick={(event) => event.stopPropagation()}
          >
            <input
              autoFocus
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search decisions and assumptions..."
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            <div className="mt-3 space-y-1">
              {options.map((option) => (
                <Link
                  key={`${option.kind}-${option.id}`}
                  href={option.href}
                  onClick={() => setCommandPaletteOpen(false)}
                  className="flex items-center justify-between rounded-lg px-3 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <span>{option.label}</span>
                  <span className="text-xs text-slate-500">{option.kind}</span>
                </Link>
              ))}
              {options.length === 0 ? <p className="px-3 py-2 text-sm text-slate-500">No results.</p> : null}
            </div>
          </motion.div>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
