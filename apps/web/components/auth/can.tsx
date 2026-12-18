"use client";

import { PropsWithChildren, type ReactNode } from "react";

import { usePermissions } from "@/hooks/use-permissions";

type CanProps = PropsWithChildren<{
  permission: string;
  fallback?: ReactNode;
}>;

export function Can({ permission, fallback = null, children }: CanProps) {
  const { can } = usePermissions();
  return <>{can(permission) ? children : fallback}</>;
}
