"use client";

import type { ReactNode } from "react";

/**
 * 空状态占位（design.md §6.4 EmptyState）。
 */
export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="border border-border rounded-lg bg-panel p-6 text-center grid gap-2 place-items-center">
      <p className="text-sm font-bold text-text m-0">{title}</p>
      {description && <div className="text-xs text-muted">{description}</div>}
      {action}
    </div>
  );
}
