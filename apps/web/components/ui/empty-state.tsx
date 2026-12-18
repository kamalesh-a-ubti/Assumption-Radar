"use client";

import { motion } from "framer-motion";
import { type ReactNode } from "react";

type EmptyStateProps = {
  title: string;
  description: string;
  icon?: ReactNode;
};

export function EmptyState({ title, description, icon }: EmptyStateProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className="rounded-xl border border-dashed border-slate-300/80 bg-white/70 p-6 text-center dark:border-slate-700 dark:bg-slate-900/50"
    >
      {icon ? <div className="mb-2 inline-flex text-slate-500">{icon}</div> : null}
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-xs text-slate-500">{description}</p>
    </motion.div>
  );
}
