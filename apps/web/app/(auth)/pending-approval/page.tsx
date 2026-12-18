export default function PendingApprovalPage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl items-center justify-center p-8">
      <section className="w-full rounded-2xl border border-indigo-300/50 bg-white/70 p-10 text-center shadow-xl backdrop-blur-md dark:border-indigo-500/40 dark:bg-slate-950/40">
        <h1 className="text-3xl font-semibold">Pending approval</h1>
        <p className="mt-3 text-sm text-slate-500 dark:text-slate-300">
          Your account is waiting for an administrator to assign your role and organization.
        </p>
      </section>
    </main>
  );
}
