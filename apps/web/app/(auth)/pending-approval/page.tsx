"use client";

import { useRouter } from "next/navigation";

import { createClient } from "../../../lib/supabase/client";

export default function PendingApprovalPage() {
  const router = useRouter();
  const supabase = createClient();

  async function signOut() {
    await supabase.auth.signOut();
    router.push("/login");
    router.refresh();
  }

  async function checkStatus() {
    router.refresh();
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl items-center justify-center p-8">
      <section className="w-full rounded-2xl border border-indigo-300/50 bg-white/70 p-10 text-center shadow-xl backdrop-blur-md dark:border-indigo-500/40 dark:bg-slate-950/40">
        <h1 className="text-3xl font-semibold">Pending approval</h1>
        <p className="mt-3 text-sm text-slate-500 dark:text-slate-300">
          Your account is waiting for an administrator to assign your role and organization.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <button
            type="button"
            onClick={checkStatus}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500"
          >
            Refresh status
          </button>
          <button
            type="button"
            onClick={signOut}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium dark:border-slate-700"
          >
            Sign out
          </button>
        </div>
      </section>
    </main>
  );
}
