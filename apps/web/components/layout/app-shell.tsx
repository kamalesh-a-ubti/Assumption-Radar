"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Bell, ChevronLeft, Command, LayoutDashboard, Network, Shield, Target, Users } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";

import { useMe } from "@/hooks/use-me";
import { useUiStore } from "@/store/ui-store";
import { apiFetch } from "@/lib/api/client";
import { createClient } from "@/lib/supabase/client";
import type { NotificationItem } from "@/lib/api/types";
import { Can } from "@/components/auth/can";
import { CommandPalette } from "@/components/layout/command-palette";

type AppShellProps = {
  children: ReactNode;
};

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/decisions", label: "Decisions", icon: Network },
  { href: "/assumptions", label: "Assumptions", icon: Target },
  { href: "/tasks", label: "Tasks", icon: Command },
  { href: "/team", label: "Team", icon: Users },
];

const ADMIN_ITEMS = [
  { href: "/admin/users", label: "Users" },
  { href: "/admin/roles", label: "Roles" },
  { href: "/admin/organizations", label: "Organizations" },
  { href: "/admin/teams", label: "Teams" },
];

export function AppShell({ children }: AppShellProps) {
  const reduceMotion = useReducedMotion();
  const router = useRouter();
  const pathname = usePathname();
  const { data: me } = useMe();
  const supabase = useMemo(() => createClient(), []);
  const sidebarCollapsed = useUiStore((state) => state.sidebarCollapsed);
  const toggleSidebar = useUiStore((state) => state.toggleSidebar);
  const setCommandPaletteOpen = useUiStore((state) => state.setCommandPaletteOpen);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  const sessionProfileQuery = useQuery({
    queryKey: ["session-profile"],
    queryFn: async () => {
      const {
        data: { user },
      } = await supabase.auth.getUser();
      if (!user) {
        return null;
      }

      return {
        email: user.email ?? null,
        fullName: null,
        roleName: null,
      };
    },
    staleTime: 30_000,
  });

  const notificationsQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiFetch<NotificationItem[]>("/notifications"),
    refetchInterval: 30_000,
  });

  const unreadCount = useMemo(
    () => (notificationsQuery.data ?? []).filter((item) => !item.read).length,
    [notificationsQuery.data],
  );

  const displayName =
    me?.profile?.full_name ??
    me?.email ??
    sessionProfileQuery.data?.fullName ??
    sessionProfileQuery.data?.email ??
    "Unknown";
  const displayRole = me?.role?.name ?? sessionProfileQuery.data?.roleName ?? "unassigned";

  async function signOut() {
    await supabase.auth.signOut();
    router.push("/login");
    router.refresh();
  }

  return (
    <div className="flex min-h-screen pb-16 md:pb-0">
      <CommandPalette />
      <motion.aside
        layout
        className="hidden border-r border-slate-200/80 bg-white/70 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/60 md:block"
        animate={{ width: sidebarCollapsed ? 80 : 260 }}
        transition={reduceMotion ? { duration: 0 } : undefined}
      >
        <div className="flex items-center justify-between p-4">
          {!sidebarCollapsed ? <span className="text-sm font-semibold">Assumption Radar</span> : null}
          <button
            type="button"
            className="rounded-md border border-slate-300 p-1 text-slate-700 dark:border-slate-700 dark:text-slate-300"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <ChevronLeft className={`h-4 w-4 transition ${sidebarCollapsed ? "rotate-180" : ""}`} />
          </button>
        </div>
        <nav className="space-y-1 px-2">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm transition ${
                  active
                    ? "bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-200"
                    : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                <Icon className="h-4 w-4" />
                {!sidebarCollapsed ? item.label : null}
              </Link>
            );
          })}
          <Can permission="role.manage">
            <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-800">
              {!sidebarCollapsed ? <p className="px-3 text-xs text-slate-500">Admin</p> : null}
              {ADMIN_ITEMS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`mt-1 flex items-center gap-2 rounded-lg px-3 py-2 text-sm transition ${
                    pathname.startsWith(item.href)
                      ? "bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-200"
                      : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  <Shield className="h-4 w-4" />
                  {!sidebarCollapsed ? item.label : null}
                </Link>
              ))}
            </div>
          </Can>
        </nav>
      </motion.aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/80 px-4 py-3 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/80">
          <div className="flex items-center justify-between gap-4">
            <button
              type="button"
              onClick={() => setCommandPaletteOpen(true)}
              className="pressable flex w-full max-w-xl items-center justify-between rounded-lg border border-slate-300 bg-white px-3 py-2 text-left text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
              aria-label="Open command palette"
            >
              <span className="inline-flex items-center gap-2">
                <Command className="h-4 w-4" />
                Jump to decisions or assumptions...
              </span>
              <span className="text-xs">⌘K</span>
            </button>

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotificationsOpen((value) => !value)}
                className="pressable relative rounded-lg border border-slate-300 bg-white p-2 dark:border-slate-700 dark:bg-slate-900"
                aria-label="Open notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 ? (
                  <span className="absolute -right-1 -top-1 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] text-white">
                    {unreadCount}
                  </span>
                ) : null}
              </button>
              <AnimatePresence>
                {notificationsOpen ? (
                  <motion.div
                    initial={reduceMotion ? undefined : { opacity: 0, y: -8 }}
                    animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
                    exit={reduceMotion ? undefined : { opacity: 0, y: -8 }}
                    className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-xl dark:border-slate-800 dark:bg-slate-900"
                    role="dialog"
                    aria-label="Notifications panel"
                  >
                    <p className="mb-2 text-sm font-medium">Notifications</p>
                    <div className="max-h-72 space-y-2 overflow-auto">
                      {(notificationsQuery.data ?? []).map((item) => (
                        <div
                          key={item.id}
                          className={`rounded-lg border p-2 text-xs ${
                            item.read
                              ? "border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950"
                              : "border-indigo-200 bg-indigo-50 dark:border-indigo-500/40 dark:bg-indigo-500/10"
                          }`}
                        >
                          <p className="font-medium">{item.title}</p>
                          <p className="mt-1 text-slate-600 dark:text-slate-300">{item.body}</p>
                        </div>
                      ))}
                      {notificationsQuery.data?.length === 0 ? (
                        <p className="text-xs text-slate-500">No notifications yet.</p>
                      ) : null}
                    </div>
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>
            <button
              type="button"
              onClick={signOut}
              className="pressable rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
              aria-label="Logout"
            >
              Logout
            </button>
          </div>
          <div className="mt-2 text-xs text-slate-500">
            Signed in as {displayName} ({displayRole})
          </div>
        </header>

        <motion.main
          key={pathname}
          initial={reduceMotion ? undefined : { opacity: 0, y: 6 }}
          animate={reduceMotion ? undefined : { opacity: 1, y: 0 }}
          transition={reduceMotion ? { duration: 0 } : { duration: 0.18 }}
          className="flex-1 p-4 md:p-6"
          id="main-content"
        >
          {children}
        </motion.main>
      </div>

      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 px-2 py-1 backdrop-blur md:hidden dark:border-slate-800 dark:bg-slate-950/95">
        <ul className="grid grid-cols-5 gap-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname.startsWith(item.href);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  className={`flex flex-col items-center rounded-md px-2 py-2 text-[11px] ${
                    active
                      ? "bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-200"
                      : "text-slate-600 dark:text-slate-300"
                  }`}
                  aria-label={item.label}
                >
                  <Icon className="h-4 w-4" />
                  <span>{item.label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
