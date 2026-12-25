"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  api,
  ApiError,
  PURCHASE_STATUS_LABEL,
  type PurchaseOrder,
  type PurchaseItem,
} from "@/lib/api";
import { TaskStatusBadge } from "@/components/TaskStatusBadge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { toast, ToastHost } from "@/components/Toast";

export default function PurchasesPage() {
  const router = useRouter();
  const [items, setItems] = useState<PurchaseOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<PurchaseOrder | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await api.listPurchases<PurchaseOrder[]>();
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

  async function doDelete() {
    if (!deleteTarget) return;
    setBusy(true);
    try {
      await api.deletePurchase(deleteTarget.id);
      toast(`已删除采购单：${deleteTarget.title}`);
      setDeleteTarget(null);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "删除失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted m-0">
          {loading ? "加载中…" : `共 ${items.length} 张采购单`}
        </p>
        <button
          onClick={() => setShowCreate(true)}
          className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold"
        >
          + 新建采购单
        </button>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      <div className="border border-border rounded-lg bg-panel overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-panel-soft text-muted">
            <tr>
              <th className="text-left px-4 py-2 font-bold">采购标题</th>
              <th className="text-right px-4 py-2 font-bold">品项数</th>
              <th className="text-right px-4 py-2 font-bold">报价数</th>
              <th className="text-left px-4 py-2 font-bold">状态</th>
              <th className="text-right px-4 py-2 font-bold">操作</th>
            </tr>
          </thead>
          <tbody>
            {items.map((p) => (
              <tr key={p.id} className="border-t border-border">
                <td className="px-4 py-2 font-bold text-text">
                  <button
                    className="text-left hover:underline"
                    onClick={() => router.push(`/dashboard/steven/purchases/${p.id}`)}
                  >
                    {p.title}
                  </button>
                </td>
                <td className="px-4 py-2 text-right text-muted">{p.items_json?.length ?? 0}</td>
                <td className="px-4 py-2 text-right text-muted">{p.quote_count ?? 0}</td>
                <td className="px-4 py-2">
                  <TaskStatusBadge status={p.status} label={PURCHASE_STATUS_LABEL[p.status] ?? p.status} />
                </td>
                <td className="px-4 py-2 text-right">
                  <div className="flex justify-end gap-2">
                    <button
                      onClick={() => router.push(`/dashboard/steven/purchases/${p.id}`)}
                      className="text-xs text-brand font-bold border border-brand rounded px-2 py-1 hover:bg-brand hover:text-white"
                    >
                      打开
                    </button>
                    <button
                      onClick={() => setDeleteTarget(p)}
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
                <td colSpan={5} className="px-4 py-8 text-center text-muted">
                  暂无采购单。新建一张，录入品项后可 AI 生成询价函并比价。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <CreatePurchaseDialog
          onClose={() => setShowCreate(false)}
          onCreated={(id) => {
            setShowCreate(false);
            router.push(`/dashboard/steven/purchases/${id}`);
          }}
        />
      )}

      <ConfirmDialog
        open={!!deleteTarget}
        danger
        title="删除采购单"
        message={
          deleteTarget ? (
            <>
              确定要删除采购单 <strong>{deleteTarget.title}</strong> 吗？（仅草稿/已驳回可删）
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

function CreatePurchaseDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (id: number) => void;
}) {
  const [title, setTitle] = useState("");
  const [rows, setRows] = useState<PurchaseItem[]>([
    { name: "", spec: "", qty: 1, unit: "件" },
  ]);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  function updateRow(idx: number, patch: Partial<PurchaseItem>) {
    setRows((rs) => rs.map((r, i) => (i === idx ? { ...r, ...patch } : r)));
  }

  async function submit() {
    const items = rows.filter((r) => r.name.trim());
    if (!title.trim()) {
      setErr("请填写采购标题");
      return;
    }
    if (items.length === 0) {
      setErr("请至少填写一个品项名称");
      return;
    }
    setSaving(true);
    setErr("");
    try {
      const po = await api.createPurchase<{ id: number }>({
        title: title.trim(),
        items: items.map((r) => ({
          name: r.name.trim(),
          spec: r.spec,
          qty: Number(r.qty) || 1,
          unit: r.unit || "件",
        })),
        note: note.trim(),
      });
      onCreated(po.id);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "创建失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[640px] max-h-[88vh] overflow-auto rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">新建采购单</h3>
        <div className="grid gap-4">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">采购标题 *</label>
            <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="如：2026年9月清洁用品采购" />
          </div>
          <div className="grid gap-2">
            <label className="text-sm font-bold text-text">采购品项</label>
            {rows.map((r, idx) => (
              <div key={idx} className="grid grid-cols-[1fr_1fr_80px_80px_auto] gap-2 items-center">
                <input className="input" value={r.name} onChange={(e) => updateRow(idx, { name: e.target.value })} placeholder="品名" />
                <input className="input" value={r.spec} onChange={(e) => updateRow(idx, { spec: e.target.value })} placeholder="规格" />
                <input className="input" type="number" value={r.qty} onChange={(e) => updateRow(idx, { qty: Number(e.target.value) })} />
                <input className="input" value={r.unit} onChange={(e) => updateRow(idx, { unit: e.target.value })} placeholder="单位" />
                <button
                  onClick={() => setRows((rs) => rs.filter((_, i) => i !== idx))}
                  className="text-danger text-xs font-bold px-2"
                >
                  删
                </button>
              </div>
            ))}
            <button
              onClick={() => setRows((rs) => [...rs, { name: "", spec: "", qty: 1, unit: "件" }])}
              className="text-brand text-sm font-bold text-left"
            >
              + 增加品项
            </button>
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
