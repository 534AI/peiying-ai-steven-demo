"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, type DashboardSummary, type LowStockItem, type RecentTender } from "@/lib/api";
import { ApiError } from "@/lib/api";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import {
  TENDER_STATUS_LABEL,
  REQUEST_STATUS_LABEL,
  PURCHASE_STATUS_LABEL,
} from "@/lib/api";

const STATUS_COLOR: Record<string, string> = {
  draft: "#94a3b8",
  in_review: "#f59e0b",
  approved: "#23675F",
  rejected: "#ef4444",
  published: "#10b981",
  pending: "#f59e0b",
  completed: "#10b981",
  ordered: "#3b82f6",
  received: "#8b5cf6",
};

const STATUS_ORDER = [
  "draft", "in_review", "approved", "rejected", "published",
  "pending", "completed", "ordered", "received",
];

function labelOf(kind: "tender" | "request" | "purchase", s: string): string {
  if (kind === "tender") return TENDER_STATUS_LABEL[s] ?? s;
  if (kind === "request") return REQUEST_STATUS_LABEL[s] ?? s;
  return PURCHASE_STATUS_LABEL[s] ?? s;
}

function StatCard({
  label, value, sub, accent,
}: { label: string; value: number; sub?: string; accent?: string }) {
  return (
    <div className="bg-panel border border-border rounded-lg p-4 flex flex-col gap-1">
      <span className="text-sm text-muted">{label}</span>
      <span className="text-3xl font-bold" style={{ color: accent ?? "#123a36" }}>
        {value}
      </span>
      {sub && <span className="text-xs text-muted">{sub}</span>}
    </div>
  );
}

function Donut({ data }: { data: { label: string; value: number; color: string }[] }) {
  const total = data.reduce((s, d) => s + d.value, 0);
  const r = 52;
  const circ = 2 * Math.PI * r;
  let offset = 0;
  return (
    <svg viewBox="0 0 140 140" className="w-40 h-40">
      <circle cx="70" cy="70" r={r} fill="none" stroke="#eef2f1" strokeWidth="16" />
      {total > 0 &&
        data.map((d) => {
          const len = (d.value / total) * circ;
          const seg = (
            <circle
              key={d.label}
              cx="70"
              cy="70"
              r={r}
              fill="none"
              stroke={d.color}
              strokeWidth="16"
              strokeDasharray={`${len} ${circ - len}`}
              strokeDashoffset={-offset}
              transform="rotate(-90 70 70)"
            />
          );
          offset += len;
          return seg;
        })}
      <text x="70" y="66" textAnchor="middle" style={{ fontSize: 22, fontWeight: 700, fill: "#123a36" }}>
        {total}
      </text>
      <text x="70" y="84" textAnchor="middle" style={{ fontSize: 11, fill: "#6b7c78" }}>
        總計
      </text>
    </svg>
  );
}

function BarList({ data }: { data: { label: string; value: number; color: string }[] }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  if (data.length === 0)
    return <p className="text-sm text-muted m-0">暫無數據</p>;
  return (
    <div className="grid gap-2">
      {data.map((d) => (
        <div key={d.label} className="grid gap-1">
          <div className="flex justify-between text-sm">
            <span className="text-text">{d.label}</span>
            <span className="text-muted font-bold">{d.value}</span>
          </div>
          <div className="h-2 bg-[#eef2f1] rounded overflow-hidden">
            <div
              className="h-2 rounded"
              style={{ width: `${(d.value / max) * 100}%`, background: d.color }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

function toChartData(
  map: Record<string, number>,
  kind: "tender" | "request" | "purchase"
): { label: string; value: number; color: string }[] {
  return STATUS_ORDER.filter((s) => (map[s] ?? 0) > 0).map((s) => ({
    label: labelOf(kind, s),
    value: map[s],
    color: STATUS_COLOR[s] ?? "#94a3b8",
  }));
}

export default function OverviewPage() {
  const router = useRouter();
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    api
      .getDashboardSummary<DashboardSummary>()
      .then((d) => setData(d))
      .catch((e) =>
        setError(e instanceof ApiError ? e.message : "載入失敗")
      )
      .finally(() => setLoading(false));
  }, []);

  const c = data?.counts;
  const tendersDist = data ? toChartData(data.tenders_by_status, "tender") : [];
  const purchasesDist = data ? toChartData(data.purchases_by_status, "purchase") : [];
  const requestsDist = data ? toChartData(data.requests_by_status, "request") : [];

  return (
    <div className="grid gap-3">
      <PageHeader
        title="工作台"
        description={
          loading
            ? "載入中…"
            : c
            ? `標書 ${c.tenders} · 供應商 ${c.suppliers} · 庫存 ${c.stock_items}（預警 ${c.stock_low}）· 採購 ${c.purchases} · 需求 ${c.requests}`
            : "概覽"
        }
      />

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      {loading ? (
        <EmptyState title="載入中…" description="正在匯總各模塊數據" />
      ) : !data ? (
        <EmptyState title="無數據" description="請稍後再試" />
      ) : (
        <>
          {/* 统计卡片 */}
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            <StatCard label="招標標書" value={c!.tenders} sub="總數" accent="#23675F" />
            <StatCard
              label="庫存預警"
              value={c!.stock_low}
              sub={`共 ${c!.stock_items} 項物品`}
              accent={c!.stock_low > 0 ? "#ef4444" : "#10b981"}
            />
            <StatCard
              label="待審批採購"
              value={(data.purchases_by_status["in_review"] ?? 0) + (data.purchases_by_status["approved"] ?? 0)}
              sub="比價/已批准"
              accent="#f59e0b"
            />
            <StatCard
              label="需求待處理"
              value={(data.requests_by_status["pending"] ?? 0) + (data.requests_by_status["in_review"] ?? 0)}
              sub="待完成/待審核"
              accent="#f59e0b"
            />
            <StatCard label="供應商" value={c!.suppliers} sub="檔案庫" />
            <StatCard label="範本庫" value={c!.templates} sub="招標範本" />
          </div>

          {/* 图表区 */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
            <div className="bg-panel border border-border rounded-lg p-4">
              <h3 className="text-sm font-bold text-text m-0 mb-3">標書狀態分佈</h3>
              <div className="flex items-center gap-4">
                <Donut data={tendersDist} />
                <div className="grid gap-1.5">
                  {tendersDist.map((d) => (
                    <div key={d.label} className="flex items-center gap-2 text-sm">
                      <span className="w-3 h-3 rounded-sm" style={{ background: d.color }} />
                      <span className="text-text">{d.label}</span>
                      <span className="text-muted">{d.value}</span>
                    </div>
                  ))}
                  {tendersDist.length === 0 && (
                    <span className="text-sm text-muted">暫無標書</span>
                  )}
                </div>
              </div>
            </div>

            <div className="bg-panel border border-border rounded-lg p-4">
              <h3 className="text-sm font-bold text-text m-0 mb-3">採購單狀態分佈</h3>
              <BarList data={purchasesDist} />
            </div>

            <div className="bg-panel border border-border rounded-lg p-4">
              <h3 className="text-sm font-bold text-text m-0 mb-3">採購需求狀態分佈</h3>
              <BarList data={requestsDist} />
            </div>
          </div>

          {/* 库存预警 + 最近标书 */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <div className="bg-panel border border-border rounded-lg p-4">
              <div className="flex justify-between items-center mb-3">
                <h3 className="text-sm font-bold text-text m-0">庫存預警（低於閾值）</h3>
                <button
                  onClick={() => router.push("/dashboard/steven/stock")}
                  className="text-xs text-brand font-bold hover:underline"
                >
                  前往庫存 →
                </button>
              </div>
              {data.low_stock.length === 0 ? (
                <p className="text-sm text-muted m-0">目前無庫存預警 ✓</p>
              ) : (
                <div className="grid gap-2">
                  {data.low_stock.map((it: LowStockItem) => (
                    <div
                      key={it.id}
                      className="flex items-center justify-between border border-border rounded-md px-3 py-2"
                    >
                      <div>
                        <p className="text-sm font-bold text-text m-0">{it.name}</p>
                        <p className="text-xs text-muted m-0">
                          {it.category || "—"} · 現存 {it.current_qty}/{it.threshold} {it.unit}
                        </p>
                      </div>
                      <span className="text-xs bg-danger/10 text-danger rounded px-2 py-1 font-bold">
                        建議補 {it.suggest_qty} {it.unit}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-panel border border-border rounded-lg p-4">
              <div className="flex justify-between items-center mb-3">
                <h3 className="text-sm font-bold text-text m-0">最近標書</h3>
                <button
                  onClick={() => router.push("/dashboard/steven")}
                  className="text-xs text-brand font-bold hover:underline"
                >
                  全部標書 →
                </button>
              </div>
              {data.recent_tenders.length === 0 ? (
                <p className="text-sm text-muted m-0">暫無標書</p>
              ) : (
                <div className="grid gap-2">
                  {data.recent_tenders.map((t: RecentTender) => (
                    <button
                      key={t.id}
                      onClick={() => router.push(`/dashboard/steven/tenders/${t.id}`)}
                      className="flex items-center justify-between border border-border rounded-md px-3 py-2 text-left hover:bg-[#f3f7f6]"
                    >
                      <div>
                        <p className="text-sm font-bold text-text m-0">{t.title}</p>
                        <p className="text-xs text-muted m-0">{t.category || "—"}</p>
                      </div>
                      <span
                        className="text-xs rounded px-2 py-1 font-bold text-white"
                        style={{ background: STATUS_COLOR[t.status] ?? "#94a3b8" }}
                      >
                        {labelOf("tender", t.status)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
