"use client";

import { useMemo } from "react";

import { useMe } from "@/hooks/use-me";

export function usePermissions() {
  const { data } = useMe();
  const permissionSet = useMemo(() => new Set(data?.permissions ?? []), [data?.permissions]);

  return {
    roleName: data?.role?.name ?? null,
    can: (permission: string) => permissionSet.has(permission),
    permissions: data?.permissions ?? [],
    isLoaded: Boolean(data),
  };
}
