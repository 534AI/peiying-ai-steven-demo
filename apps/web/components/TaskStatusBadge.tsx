"use client";

import type { ReactNode } from "react";

/**
 * 统一状态徽章（design.md §6.4 TaskStatusBadge）。
 * 覆盖：标书状态(draft/in_review/approved/published)、各语言版本状态
 * (draft/generated/translated/in_review/approved) 与异步任务状态
 * (pending/running/succeeded/failed)。
 */
const STATUS_STYLE: Record<string, string> = {
  draft: "bg-panel-soft text-muted",
  generated: "bg-panel-soft text-muted",
  translated: "bg-panel-soft text-muted",
  in_review: "bg-warning/10 text-warning",
  approved: "bg-good/10 text-good",
  rejected: "bg-danger/10 text-danger",
  published: "bg-info/10 text-info",
  ordered: "bg-info/10 text-info",
  received: "bg-good/10 text-good",
  completed: "bg-good/10 text-good",
  pending: "bg-panel-soft text-muted",
  running: "bg-warning/10 text-warning",
  succeeded: "bg-good/10 text-good",
  failed: "bg-danger/10 text-danger",
};

const STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  generated: "已生成",
  translated: "已翻譯",
  in_review: "審核中",
  approved: "已審批",
  rejected: "已駁回",
  published: "已發布",
  ordered: "已下單",
  received: "已收貨",
  completed: "已完成",
  pending: "排隊中",
  running: "執行中",
  succeeded: "成功",
  failed: "失敗",
};

export function TaskStatusBadge({
  status,
  label,
  className,
}: {
  status: string;
  label?: ReactNode;
  className?: string;
}) {
  const style = STATUS_STYLE[status] ?? "bg-panel-soft text-muted";
  const text = label ?? STATUS_LABEL[status] ?? status;
  return (
    <span
      className={`px-2 py-1 rounded-md text-xs font-bold ${style} ${className ?? ""}`}
    >
      {text}
    </span>
  );
}
