"use client";

import { useEffect, useState } from "react";
import { api, apiList, ApiError } from "@/lib/api";
import type { Supplier } from "@/lib/api";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { toast, ToastHost } from "@/components/Toast";

export default function SuppliersPage() {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Supplier | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const s = await apiList.get<Supplier>("/steven/suppliers");
      setSuppliers(s.items);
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
      await api.deleteSupplier(deleteTarget.id);
      await load();
      toast(`已删除供应商：${deleteTarget.name}`);
      setDeleteTarget(null);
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
          {loading ? "加载中…" : `共 ${suppliers.length} 家供应商`}
        </p>
        <div className="flex gap-2">
          <ImportButton onImported={load} onError={setError} />
          <button
            onClick={() => setShowAdd(true)}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold"
          >
            + 手动添加
          </button>
        </div>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      <div className="border border-border rounded-lg bg-panel overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-panel-soft text-muted">
            <tr>
              <th className="text-left px-4 py-2 font-bold">名称</th>
              <th className="text-left px-4 py-2 font-bold">联络人</th>
              <th className="text-left px-4 py-2 font-bold">类别</th>
              <th className="text-left px-4 py-2 font-bold">地址</th>
              <th className="text-left px-4 py-2 font-bold">备注</th>
              <th className="text-right px-4 py-2 font-bold">操作</th>
            </tr>
          </thead>
          <tbody>
            {suppliers.map((s) => (
              <tr key={s.id} className="border-t border-border">
                <td className="px-4 py-2 font-bold text-text">{s.name}</td>
                <td className="px-4 py-2 text-muted">{s.contact || "—"}</td>
                <td className="px-4 py-2 text-muted">{s.category || "—"}</td>
                <td className="px-4 py-2 text-muted">{s.address || "—"}</td>
                <td className="px-4 py-2 text-muted">{s.remark || "—"}</td>
                <td className="px-4 py-2 text-right">
                  <button
                    onClick={() => setDeleteTarget(s)}
                    disabled={busy}
                    className="text-xs text-danger font-bold border border-danger rounded px-2 py-1 hover:bg-danger hover:text-white disabled:opacity-40"
                  >
                    删除
                  </button>
                </td>
              </tr>
            ))}
            {!loading && suppliers.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-muted">
                  暂无供应商，可手动添加或从 Excel 批量导入。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {showAdd && (
        <AddDialog
          onClose={() => setShowAdd(false)}
          onAdded={() => {
            setShowAdd(false);
            load();
          }}
        />
      )}

      <ConfirmDialog
        open={!!deleteTarget}
        danger
        title="删除供应商"
        message={
          deleteTarget ? (
            <>
              确定要删除供应商 <strong>{deleteTarget.name}</strong> 吗？
              <br />
              若该供应商已被标书引用，系统将拒绝删除。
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

function ImportButton({
  onImported,
  onError,
}: {
  onImported: () => void;
  onError: (m: string) => void;
}) {
  const [busy, setBusy] = useState(false);

  async function onFile(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (!f) return;
    setBusy(true);
    onError("");
    try {
      const form = new FormData();
      form.append("file", f);
      const res = await api.upload<{ created: number }>("/steven/suppliers/import", form);
      onImported();
      alert(`成功导入 ${res.created} 家供应商`);
    } catch (err) {
      onError(err instanceof ApiError ? err.message : "导入失败");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  return (
    <label className="border border-border bg-white rounded-md px-4 py-2 text-sm font-bold text-text cursor-pointer hover:bg-panel-soft">
      {busy ? "导入中…" : "导入 Excel"}
      <input
        type="file"
        accept=".xlsx,.xls"
        className="hidden"
        onChange={onFile}
        disabled={busy}
      />
    </label>
  );
}

function AddDialog({
  onClose,
  onAdded,
}: {
  onClose: () => void;
  onAdded: () => void;
}) {
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [category, setCategory] = useState("");
  const [address, setAddress] = useState("");
  const [remark, setRemark] = useState("");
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
      await api.post("/steven/suppliers", {
        name: name.trim(),
        contact,
        category,
        address,
        remark,
      });
      onAdded();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "添加失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[480px] rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">添加供应商</h3>
        <div className="grid gap-4">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">名称</label>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">联络人</label>
              <input className="input" value={contact} onChange={(e) => setContact(e.target.value)} />
            </div>
            <div className="grid gap-1">
              <label className="text-sm font-bold text-text">类别</label>
              <input className="input" value={category} onChange={(e) => setCategory(e.target.value)} />
            </div>
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">地址</label>
            <input className="input" value={address} onChange={(e) => setAddress(e.target.value)} placeholder="用于邮寄核对清单" />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">备注</label>
            <input className="input" value={remark} onChange={(e) => setRemark(e.target.value)} />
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
