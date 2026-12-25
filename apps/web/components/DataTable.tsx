"use client";

import type { ReactNode } from "react";

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  className?: string;
  align?: "left" | "right" | "center";
}

const ALIGN: Record<string, string> = {
  left: "text-left",
  right: "text-right",
  center: "text-center",
};

/**
 * 通用数据表（design.md §6.4 DataTable）。
 * 与 PageHeader / TaskStatusBadge / EmptyState 搭配使用，避免各子系统重复实现。
 */
export function DataTable<T extends { id: number | string }>({
  columns,
  data,
  rowKey,
  empty,
  loading,
}: {
  columns: Column<T>[];
  data: T[];
  rowKey?: (row: T) => string | number;
  empty?: ReactNode;
  loading?: boolean;
}) {
  return (
    <div className="border border-border rounded-lg bg-panel overflow-hidden">
      <table className="w-full text-sm">
        <thead className="bg-panel-soft text-muted">
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                className={`px-4 py-2 font-bold ${ALIGN[c.align ?? "left"]} ${c.className ?? ""}`}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((row) => {
            const key = rowKey ? rowKey(row) : row.id;
            return (
              <tr key={key} className="border-t border-border hover:bg-panel-soft">
                {columns.map((c) => (
                  <td
                    key={c.key}
                    className={`px-4 py-2 ${c.className ?? "text-text"} ${
                      ALIGN[c.align ?? "left"]
                    }`}
                  >
                    {c.render ? c.render(row) : (row as Record<string, ReactNode>)[c.key]}
                  </td>
                ))}
              </tr>
            );
          })}
          {!loading && data.length === 0 && (
            <tr>
              <td
                colSpan={columns.length}
                className="px-4 py-8 text-center text-muted"
              >
                {empty ?? "暂无数据"}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
