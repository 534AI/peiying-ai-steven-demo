"use client";

import type { ReactNode } from "react";

/**
 * 统一页面头部（design.md §6.4 PageHeader）。
 * 左侧：可选返回按钮 + 标题 + 描述；右侧：操作区（按钮等）。
 */
export function PageHeader({
  title,
  description,
  actions,
  onBack,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  onBack?: () => void;
}) {
  return (
    <section className="border border-border rounded-lg bg-panel p-4 grid gap-3">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          {onBack && (
            <button
              onClick={onBack}
              className="text-sm text-brand font-bold hover:underline mb-1 block w-fit"
            >
              ← 返回
            </button>
          )}
          <h3 className="text-lg font-bold text-text m-0">{title}</h3>
          {description && (
            <p className="text-xs text-muted m-0 mt-1">{description}</p>
          )}
        </div>
        {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
      </div>
    </section>
  );
}
