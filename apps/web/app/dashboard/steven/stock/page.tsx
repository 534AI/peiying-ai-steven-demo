"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  ApiError,
  STOCK_RECORD_LABEL,
  type StockItem,
  type StockRecord,
} from "@/lib/api";
import { TaskStatusBadge } from "@/components/TaskStatusBadge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { toast, ToastHost } from "@/components/Toast";

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export default function StockPage() {
  const router = useRouter();
  const [items, setItems] = useState<StockItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<StockItem | null>(null);
  const [recordTarget, setRecordTarget] = useState<StockItem | null>(null);
  const [historyTarget, setHistoryTarget] = useState<StockItem | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await api.listStockItems<StockItem[]>();
      setItems(data);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const lowItems = items.filter((i) => i.is_low);

  async function doDelete() {
    if (!deleteTarget) return;
    setBusy(true);
    try {
      await api.deleteStockItem(deleteTarget.id);
      toast(`已删除物品：${deleteTarget.name}`);
      setDeleteTarget(null);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "删除失败");
    } finally {
      setBusy(false);
    }
  }

  async function doExport() {
    try {
      const blob = await api.exportStock();
      downloadBlob(blob as Blob, `库存表_${new Date().toISOString().slice(0, 10)}.xlsx`);
      toast("库存表已导出");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "导出失败");
    }
  }

  async function genPurchase() {
    if (lowItems.length === 0) return;
    setBusy(true);
    try {
      const po = await api.stockToPurchase<{ id: number }>({
        item_ids: lowItems.map((i) => i.id),
        title: "",
      });
      toast("已根据低库存物品生成采购单");
      router.push(`/dashboard/steven/purchases/${po.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "生成采购单失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted m-0">
          {loading ? "加载中…" : `共 ${items.length} 项物品，其中 ${lowItems.length} 项需补货`}
        </p>
        <div className="flex gap-2">
          <button
            onClick={doExport}
            className="border border-border bg-white rounded-md px-4 py-2 text-sm font-bold text-text"
          >
            导出库存表
          </button>
          <button
            onClick={() => setShowAdd(true)}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold"
          >
            + 新建物品
          </button>
        </div>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      {lowItems.length > 0 && (
        <div className="flex items-center justify-between gap-3 rounded-md border border-warning/40 bg-warning/10 px-4 py-3">
          <p className="text-sm text-warning m-0 font-bold">
            ⚠ 有 {lowItems.length} 项物品低于预警线，建议补货：
            {lowItems.map((i) => i.name).join("、")}
          </p>
          <button
            onClick={genPurchase}
            disabled={busy}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold whitespace-nowrap disabled:opacity-60"
          >
            一键生成采购单
          </button>
        </div>
      )}

      <div className="border border-border rounded-lg bg-panel overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-panel-soft text-muted">
            <tr>
              <th className="text-left px-4 py-2 font-bold">名称</th>
              <th className="text-left px-4 py-2 font-bold">类别</th>
              <th className="text-left px-4 py-2 font-bold">单位</th>
              <th className="text-right px-4 py-2 font-bold">现存</th>
              <th className="text-right px-4 py-2 font-bold">预警线</th>
              <th className="text-right px-4 py-2 font-bold">月耗(估)</th>
              <th className="text-right px-4 py-2 font-bold">建议补货</th>
              <th className="text-left px-4 py-2 font-bold">状态</th>
              <th className="text-right px-4 py-2 font-bold">操作</th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id} className="border-t border-border">
                <td className="px-4 py-2 font-bold text-text">
                  <div className="grid gap-0.5">
                    <span>{i.name}</span>
                    {i.note && <span className="text-xs text-muted font-normal">{i.note}</span>}
                  </div>
                </td>
                <td className="px-4 py-2 text-muted">{i.category || "—"}</td>
                <td className="px-4 py-2 text-muted">{i.unit || "—"}</td>
                <td className="px-4 py-2 text-right text-text font-bold">{i.current_qty}</td>
                <td className="px-4 py-2 text-right text-muted">{i.threshold}</td>
                <td className="px-4 py-2 text-right text-muted">{i.usage_est}</td>
                <td className="px-4 py-2 text-right text-muted">
                  {i.is_low ? i.suggest_qty : "—"}
                </td>
                <td className="px-4 py-2">
                  {i.is_low ? (
                    <TaskStatusBadge status="rejected" label="需补货" />
                  ) : (
                    <TaskStatusBadge status="approved" label="正常" />
                  )}
                </td>
                <td className="px-4 py-2 text-right">
                  <div className="flex justify-end gap-1.5 flex-wrap">
                    <button
                      onClick={() => setRecordTarget(i)}
                      className="text-xs text-brand font-bold border border-brand rounded px-2 py-1 hover:bg-brand hover:text-white"
                    >
                      出入库
                    </button>
                    <button
                      onClick={() => setHistoryTarget(i)}
                      className="text-xs text-muted font-bold border border-border rounded px-2 py-1 hover:bg-panel-soft"
                    >
                      流水
                    </button>
                    <button
                      onClick={() => setDeleteTarget(i)}
                      disabled={busy}
                      className="text-xs text-danger font-bold border border-danger rounded px-2 py-1 hover:bg-danger hover:text-white disabled:opacity-40"
                    >
                      删除
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {!loading && items.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-muted">
                  暂无物品，点击「新建物品」登记清洁用品/文具等消耗品。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {showAdd && (
        <AddItemDialog
          onClose={() => setShowAdd(false)}
          onCreated={() => {
            setShowAdd(false);
            load();
          }}
        />
      )}

      {recordTarget && (
        <RecordDialog
          item={recordTarget}
          onClose={() => setRecordTarget(null)}
          onSaved={() => {
            setRecordTarget(null);
            load();
          }}
        />
      )}

      {historyTarget && (
        <HistoryDialog item={historyTarget} onClose={() => setHistoryTarget(null)} />
      )}

      <ConfirmDialog
        open={!!deleteTarget}
        danger
        title="删除物品"
        message={
          deleteTarget ? (
            <>
              确定要删除 <strong>{deleteTarget.name}</strong> 吗？其出入库流水将一并删除。
            </>
          ) : null
        }
        confirmText="删除"
        cancelText="取消"
        onConfirm={doDelete}
        onCancel={() => setDeleteTarget(null)}
      />

      <ToastHost />
    </div>
  );
}

function AddItemDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: () => void;
}) {
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [unit, setUnit] = useState("");
  const [currentQty, setCurrentQty] = useState("0");
  const [threshold, setThreshold] = useState("0");
  const [monthlyUsage, setMonthlyUsage] = useState("0");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    if (!name.trim()) {
      setErr("请填写名称");
      return;
    }
    setSaving(true);
    setErr("");
    try {
      await api.createStockItem({
        name: name.trim(),
        category: category.trim(),
        unit: unit.trim() || "件",
        current_qty: Number(currentQty) || 0,
        threshold: Number(threshold) || 0,
        monthly_usage: Number(monthlyUsage) || 0,
        note: note.trim(),
      });
      onCreated();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "创建失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[480px] rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">新建物品</h3>
        <div className="grid gap-4">
          <div className="grid grid-cols-2 gap-4">
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">名称 *</label>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">类别</label>
              <input className="input" value={category} onChange={(e) => setCategory(e.target.value)} placeholder="清洁用品/文具" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">单位</label>
              <input className="input" value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="瓶" />
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">当前数量</label>
              <input className="input" type="number" value={currentQty} onChange={(e) => setCurrentQty(e.target.value)} />
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">预警线</label>
              <input className="input" type="number" value={threshold} onChange={(e) => setThreshold(e.target.value)} />
            </div>
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">月耗量(估)</label>
            <input className="input" type="number" value={monthlyUsage} onChange={(e) => setMonthlyUsage(e.target.value)} placeholder="无流水时用于推算补货量" />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">备注</label>
            <input className="input" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          {err && <p className="text-sm text-danger m-0">{err}</p>}
          <div className="flex justify-end gap-2">
            <button onClick={onClose} className="border border-border rounded-md px-4 py-2 text-sm font-bold text-text">
              取消
            </button>
            <button onClick={submit} disabled={saving} className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60">
              {saving ? "保存中…" : "保存"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function RecordDialog({
  item,
  onClose,
  onSaved,
}: {
  item: StockItem;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [type, setType] = useState<"in" | "out" | "check">("in");
  const [qty, setQty] = useState("1");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    setSaving(true);
    setErr("");
    try {
      await api.addStockRecord(item.id, {
        record_type: type,
        qty: Number(qty) || 0,
        note: note.trim(),
      });
      toast(`${item.name}：${STOCK_RECORD_LABEL[type]} ${qty}`);
      onSaved();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "操作失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[440px] rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-1">出入库 — {item.name}</h3>
        <p className="text-xs text-muted m-0 mb-4">当前现存：{item.current_qty} {item.unit}</p>
        <div className="grid gap-4">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">操作类型</label>
            <select className="input" value={type} onChange={(e) => setType(e.target.value as "in" | "out" | "check")}>
              <option value="in">入库（+）</option>
              <option value="out">领用（-）</option>
              <option value="check">盘点（记为现存）</option>
            </select>
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">
              {type === "check" ? "盘后现存数量" : "数量"}
            </label>
            <input className="input" type="number" value={qty} onChange={(e) => setQty(e.target.value)} />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">备注</label>
            <input className="input" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          {err && <p className="text-sm text-danger m-0">{err}</p>}
          <div className="flex justify-end gap-2">
            <button onClick={onClose} className="border border-border rounded-md px-4 py-2 text-sm font-bold text-text">
              取消
            </button>
            <button onClick={submit} disabled={saving} className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60">
              {saving ? "保存中…" : "确定"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function HistoryDialog({
  item,
  onClose,
}: {
  item: StockItem;
  onClose: () => void;
}) {
  const [records, setRecords] = useState<StockRecord[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .listStockRecords<StockRecord[]>(item.id)
      .then(setRecords)
      .catch(() => setRecords([]))
      .finally(() => setLoading(false));
  }, [item.id]);

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[520px] max-h-[80vh] overflow-auto rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">出入库流水 — {item.name}</h3>
        {loading ? (
          <p className="text-sm text-muted">加载中…</p>
        ) : records.length === 0 ? (
          <p className="text-sm text-muted">暂无流水记录。</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-panel-soft text-muted">
              <tr>
                <th className="text-left px-3 py-2 font-bold">类型</th>
                <th className="text-right px-3 py-2 font-bold">变化</th>
                <th className="text-right px-3 py-2 font-bold">数量</th>
                <th className="text-left px-3 py-2 font-bold">备注</th>
                <th className="text-left px-3 py-2 font-bold">时间</th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => (
                <tr key={r.id} className="border-t border-border">
                  <td className="px-3 py-2 text-muted">{STOCK_RECORD_LABEL[r.record_type] ?? r.record_type}</td>
                  <td className="px-3 py-2 text-right font-bold text-text">
                    {r.delta >= 0 ? `+${r.delta}` : r.delta}
                  </td>
                  <td className="px-3 py-2 text-right text-muted">{r.qty}</td>
                  <td className="px-3 py-2 text-muted">{r.note || "—"}</td>
                  <td className="px-3 py-2 text-xs text-muted">{r.created_at ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <div className="flex justify-end mt-4">
          <button onClick={onClose} className="border border-border rounded-md px-4 py-2 text-sm font-bold text-text">
            关闭
          </button>
        </div>
      </div>
    </div>
  );
}
