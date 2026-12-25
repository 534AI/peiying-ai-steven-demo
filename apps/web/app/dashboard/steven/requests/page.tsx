"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, apiList, ApiError } from "@/lib/api";
import type { ProcurementRequest, Tender } from "@/lib/api";
import { REQUEST_STATUS_LABEL } from "@/lib/api";
import { TaskStatusBadge } from "@/components/TaskStatusBadge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { toast, ToastHost } from "@/components/Toast";

const SOURCE_OPTIONS = ["手动录入", "校长通知", "上级通知"];
const URGENCY_OPTIONS = ["普通", "紧急"];
const SOURCE_PLACEHOLDER: Record<string, string> = {
  校长通知: "例：校长口头通知 / 来文编号",
  上级通知: "例：上级来文编号 / 通知人",
  手动录入: "例：自行登记的原因/依据",
};

export default function RequestsPage() {
  const router = useRouter();
  const [items, setItems] = useState<ProcurementRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<ProcurementRequest | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const res = await apiList.get<ProcurementRequest>("/steven/requests");
      setItems(res.items);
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
    setError("");
    try {
      await api.deleteRequest(deleteTarget.id);
      await load();
      toast(`已删除需求：${deleteTarget.title}`);
      setDeleteTarget(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "删除失败");
    } finally {
      setBusy(false);
    }
  }

  async function generateTender(req: ProcurementRequest) {
    if (req.tender_id) {
      router.push(`/dashboard/steven/tenders/${req.tender_id}`);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const t = await api.createTenderFromRequest<Tender>(req.id);
      toast(`已生成标书（#${t.id}），进入生成流程`);
      router.push(`/dashboard/steven/tenders/${t.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "生成标书失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted m-0">
          {loading ? "加载中…" : `共 ${items.length} 条采购需求`}
        </p>
        <button
          onClick={() => setShowCreate(true)}
          className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold"
        >
          + 新建采购需求
        </button>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      <div className="border border-border rounded-lg bg-panel overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-panel-soft text-muted">
            <tr>
              <th className="text-left px-4 py-2 font-bold">需求标题</th>
              <th className="text-left px-4 py-2 font-bold">来源</th>
              <th className="text-left px-4 py-2 font-bold">紧急度</th>
              <th className="text-left px-4 py-2 font-bold">关联标书</th>
              <th className="text-left px-4 py-2 font-bold">状态</th>
              <th className="text-right px-4 py-2 font-bold">操作</th>
            </tr>
          </thead>
          <tbody>
            {items.map((r) => (
              <tr key={r.id} className="border-t border-border">
                <td className="px-4 py-2 font-bold text-text">
                  <div className="grid gap-0.5">
                    <span>{r.title}</span>
                    {r.category && <span className="text-xs text-muted font-normal">类别：{r.category}</span>}
                  </div>
                </td>
                <td className="px-4 py-2 text-muted">
                  {r.source_detail ? `${r.source}：${r.source_detail}` : r.source}
                </td>
                <td className="px-4 py-2 text-muted">{r.urgency || "普通"}</td>
                <td className="px-4 py-2 text-muted">
                  {r.tender_id ? (
                    <button
                      className="text-xs text-brand font-bold hover:underline"
                      onClick={() => router.push(`/dashboard/steven/tenders/${r.tender_id}`)}
                    >
                      标书 #{r.tender_id}
                    </button>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="px-4 py-2">
                  <TaskStatusBadge status={r.status} label={REQUEST_STATUS_LABEL[r.status] ?? r.status} />
                </td>
                <td className="px-4 py-2 text-right">
                  <div className="flex justify-end gap-2">
                    <button
                      onClick={() => generateTender(r)}
                      disabled={busy}
                      className="text-xs text-brand font-bold border border-brand rounded px-2 py-1 hover:bg-brand hover:text-white disabled:opacity-40"
                    >
                      {r.tender_id ? "查看标书" : "生成标书"}
                    </button>
                    <button
                      onClick={() => setDeleteTarget(r)}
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
                <td colSpan={6} className="px-4 py-8 text-center text-muted">
                  暂无采购需求。校长/上级通知可手动登记来源，或从通知一键生成标书。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <CreateRequestDialog
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false);
            load();
          }}
        />
      )}

      <ConfirmDialog
        open={!!deleteTarget}
        danger
        title="删除采购需求"
        message={
          deleteTarget ? (
            <>
              确定要删除需求 <strong>{deleteTarget.title}</strong> 吗？
              <br />
              {deleteTarget.tender_id
                ? "该需求已关联标书，删除需求不会影响标书，但将解除关联。"
                : "若已生成标书，删除后关联将被解除。"}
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

function CreateRequestDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: () => void;
}) {
  const [title, setTitle] = useState("");
  const [source, setSource] = useState("手动录入");
  const [sourceDetail, setSourceDetail] = useState("");
  const [requestedBy, setRequestedBy] = useState("");
  const [notifyDate, setNotifyDate] = useState("");
  const [budgetEstimate, setBudgetEstimate] = useState("");
  const [urgency, setUrgency] = useState("普通");
  const [spec, setSpec] = useState("");
  const [category, setCategory] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    if (!title.trim()) {
      setErr("请填写需求标题");
      return;
    }
    setSaving(true);
    setErr("");
    try {
      await api.createRequest({
        title: title.trim(),
        source,
        source_detail: sourceDetail,
        requested_by: requestedBy,
        notify_date: notifyDate,
        budget_estimate: budgetEstimate,
        urgency,
        spec,
        category,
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
      <div className="w-[560px] max-h-[88vh] overflow-auto rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">新建采购需求</h3>
        <div className="grid gap-4">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">需求标题 *</label>
            <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">来源说明</label>
              <div className="grid grid-cols-[120px_1fr] gap-2">
                <select className="input" value={source} onChange={(e) => setSource(e.target.value)}>
                  {SOURCE_OPTIONS.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
                <input
                  className="input"
                  value={sourceDetail}
                  onChange={(e) => setSourceDetail(e.target.value)}
                  placeholder={SOURCE_PLACEHOLDER[source] ?? "补充说明"}
                />
              </div>
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">紧急度</label>
              <select className="input" value={urgency} onChange={(e) => setUrgency(e.target.value)}>
                {URGENCY_OPTIONS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">提出人</label>
              <input className="input" value={requestedBy} onChange={(e) => setRequestedBy(e.target.value)} />
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">通知日期</label>
              <input
                type="date"
                className="input"
                value={notifyDate}
                onChange={(e) => setNotifyDate(e.target.value)}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">预算估算</label>
              <input className="input" value={budgetEstimate} onChange={(e) => setBudgetEstimate(e.target.value)} />
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">类别</label>
              <input className="input" value={category} onChange={(e) => setCategory(e.target.value)} />
            </div>
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">规格/要求说明</label>
            <textarea
              className="input min-h-[80px]"
              value={spec}
              onChange={(e) => setSpec(e.target.value)}
              placeholder="采购内容、技术规格、数量等"
            />
          </div>

          {err && <p className="text-sm text-danger m-0">{err}</p>}

          <div className="flex justify-end gap-2">
            <button
              onClick={onClose}
              className="border border-border rounded-md px-4 py-2 text-sm font-bold text-text"
            >
              取消
            </button>
            <button
              onClick={submit}
              disabled={saving}
              className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60"
            >
              {saving ? "保存中…" : "保存"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
