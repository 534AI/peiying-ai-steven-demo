"use client";

import { useEffect, useState, type ReactNode } from "react";

/**
 * 确认对话框（design.md §6.4 ConfirmDialog）。
 * 危险操作（删除/发布等）用 danger 强调；onConfirm 可异步，处理中禁用按钮。
 */
export function ConfirmDialog({
  open,
  title,
  message,
  confirmText = "确认",
  cancelText = "取消",
  danger = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message?: ReactNode;
  confirmText?: string;
  cancelText?: string;
  danger?: boolean;
  onConfirm: () => void | Promise<void>;
  onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) setBusy(false);
  }, [open]);

  if (!open) return null;

  async function handle() {
    setBusy(true);
    try {
      await onConfirm();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[420px] max-w-full rounded-lg bg-panel border border-border p-6 grid gap-4">
        <h3 className="text-lg font-bold text-text m-0">{title}</h3>
        {message && <div className="text-sm text-muted">{message}</div>}
        <div className="flex justify-end gap-2">
          <button
            onClick={onCancel}
            className="border border-border rounded-md px-4 py-2 text-sm font-bold text-text"
          >
            {cancelText}
          </button>
          <button
            onClick={handle}
            disabled={busy}
            className={`rounded-md px-4 py-2 text-sm font-bold text-white disabled:opacity-60 ${
              danger ? "bg-danger" : "bg-brand"
            }`}
          >
            {busy ? "处理中…" : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
}
