"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, apiList, ApiError, canEditTender } from "@/lib/api";
import type {
  SchoolProfile,
  Supplier,
  Tender,
  TenderTemplate,
} from "@/lib/api";
import { PageHeader } from "@/components/PageHeader";
import { DataTable, type Column } from "@/components/DataTable";
import { TaskStatusBadge } from "@/components/TaskStatusBadge";
import { EmptyState } from "@/components/EmptyState";
import { ConfirmDialog } from "@/components/ConfirmDialog";

const CATEGORIES = ["貨物採購", "服務採購", "工程採購", "其他"];

export default function TendersPage() {
  const router = useRouter();
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [templates, setTemplates] = useState<TenderTemplate[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [school, setSchool] = useState<SchoolProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [editTender, setEditTender] = useState<Tender | null>(null);
  const [deleteTender, setDeleteTender] = useState<Tender | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [t, tpl, sup, sp] = await Promise.all([
        apiList.get<Tender>("/steven/tenders"),
        api.get<TenderTemplate[]>("/steven/templates"),
        apiList.get<Supplier>("/steven/suppliers"),
        api.get<SchoolProfile>("/steven/school-profile"),
      ]);
      setTenders(t.items);
      setTemplates(tpl);
      setSuppliers(sup.items);
      setSchool(sp);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "載入失敗");
    } finally {
      setLoading(false);
    }
  }

  async function changeStatus(id: number, action: string) {
    setBusy(`status-${id}`);
    setError("");
    try {
      await api.post(`/steven/tenders/${id}/status`, { action });
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "狀態變更失敗");
    } finally {
      setBusy(null);
    }
  }

  async function doDelete() {
    if (!deleteTender) return;
    setBusy(`delete-${deleteTender.id}`);
    setError("");
    try {
      await api.delete(`/steven/tenders/${deleteTender.id}`);
      setDeleteTender(null);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "刪除失敗");
    } finally {
      setBusy(null);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const columns: Column<Tender>[] = [
    { key: "title", header: "標題", className: "font-bold text-text" },
    { key: "category", header: "類別", className: "text-muted" },
    {
      key: "location",
      header: "地點",
      className: "text-muted",
      render: (t) => t.location || "—",
    },
    {
      key: "status",
      header: "狀態",
      render: (t) => <TaskStatusBadge status={t.status} />,
    },
    {
      key: "suppliers",
      header: "供應商數",
      className: "text-muted",
      render: (t) => t.supplier_ids.length,
    },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (t) => (
        <div className="flex items-center justify-end gap-2 flex-wrap">
          <button
            onClick={() => router.push(`/dashboard/steven/tenders/${t.id}`)}
            className="text-brand font-bold hover:underline text-sm"
          >
            打開
          </button>
          {canEditTender(t.status) && (
            <>
              <button
                onClick={() => setEditTender(t)}
                className="text-brand font-bold hover:underline text-sm"
              >
                編輯
              </button>
              <button
                onClick={() => setDeleteTender(t)}
                className="text-danger font-bold hover:underline text-sm"
              >
                刪除
              </button>
            </>
          )}
          {(t.status === "draft" || t.status === "rejected") && (
            <button
              onClick={() => changeStatus(t.id, "submit")}
              disabled={busy === `status-${t.id}`}
              className="text-xs bg-brand-strong text-white rounded px-2 py-1 font-bold disabled:opacity-60"
            >
              {t.status === "rejected" ? "重新提交審核" : "提交審核"}
            </button>
          )}
          {t.status === "in_review" && (
            <>
              <button
                onClick={() => changeStatus(t.id, "approve")}
                disabled={busy === `status-${t.id}`}
                className="text-xs bg-good text-white rounded px-2 py-1 font-bold disabled:opacity-60"
              >
                通過
              </button>
              <button
                onClick={() => changeStatus(t.id, "reject")}
                disabled={busy === `status-${t.id}`}
                className="text-xs bg-danger text-white rounded px-2 py-1 font-bold disabled:opacity-60"
              >
                駁回
              </button>
            </>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="grid gap-3">
      <PageHeader
        title="招標標書"
        description={loading ? "載入中…" : `共 ${tenders.length} 份標書`}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold"
          >
            + 新建標書
          </button>
        }
      />

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      <DataTable
        columns={columns}
        data={tenders}
        empty={
          <EmptyState
            title="暫無標書"
            description="點擊「新建標書」開始。"
          />
        }
      />

      {showCreate && (
        <CreateDialog
          templates={templates}
          suppliers={suppliers}
          defaultLocation={school?.address ?? ""}
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false);
            load();
          }}
        />
      )}

      {editTender && (
        <EditDialog
          tender={editTender}
          templates={templates}
          suppliers={suppliers}
          defaultLocation={school?.address ?? ""}
          onClose={() => setEditTender(null)}
          onSaved={() => {
            setEditTender(null);
            load();
          }}
        />
      )}

      {deleteTender && (
        <ConfirmDialog
          open
          title="刪除標書"
          message={`確定刪除標書「${deleteTender.title}」？草稿或已駁回狀態可刪除，此操作不可恢復。`}
          confirmText="刪除"
          danger
          onCancel={() => setDeleteTender(null)}
          onConfirm={doDelete}
        />
      )}
    </div>
  );
}

function CreateDialog({
  templates,
  suppliers,
  defaultLocation,
  onClose,
  onCreated,
}: {
  templates: TenderTemplate[];
  suppliers: Supplier[];
  defaultLocation: string;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [form, setForm] = useState({
    title: "",
    category: "服務採購",
    template_id: "" as string,
    spec: "",
    budget: "",
    tender_time: "",
    location: defaultLocation,
    supplier_ids: [] as number[],
  });
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    if (!form.title.trim()) {
      setErr("請填寫標書標題");
      return;
    }
    setSaving(true);
    setErr("");
    try {
      await api.post("/steven/tenders", {
        title: form.title.trim(),
        category: form.category,
        template_id: form.template_id ? Number(form.template_id) : null,
        spec: form.spec,
        budget: form.budget,
        tender_time: form.tender_time || null,
        location: form.location || defaultLocation,
        supplier_ids: form.supplier_ids,
      });
      onCreated();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "創建失敗");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[640px] max-h-[88vh] overflow-auto rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">新建招標標書</h3>

        <div className="grid gap-4">
          <Field label="標題">
            <input
              className="input"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="如：校園清潔服務招標"
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="類別">
              <select
                className="input"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </Field>
            <Field label="範本（可選）">
              <select
                className="input"
                value={form.template_id}
                onChange={(e) => setForm({ ...form, template_id: e.target.value })}
              >
                <option value="">— 不指定 —</option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </Field>
          </div>

          <Field label="規格 / 要求">
            <textarea
              className="input min-h-[80px]"
              value={form.spec}
              onChange={(e) => setForm({ ...form, spec: e.target.value })}
              placeholder="項目內容與規格說明"
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="預算">
              <input
                className="input"
                value={form.budget}
                onChange={(e) => setForm({ ...form, budget: e.target.value })}
                placeholder="如 HKD 120,000"
              />
            </Field>
            <Field label="開標時間（默認現在，可改）">
              <input
                type="datetime-local"
                className="input"
                value={form.tender_time}
                onChange={(e) => setForm({ ...form, tender_time: e.target.value })}
              />
            </Field>
          </div>

          <Field label="地點（默認學校地址，可編輯）">
            <input
              className="input"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
            />
          </Field>

          <Field label="參與供應商（生成草稿時會為每個供應商生成一份）">
            <div className="flex flex-wrap gap-3 border border-border rounded-md p-3">
              {suppliers.length === 0 ? (
                <span className="text-sm text-muted">暫無供應商，可創建後再編輯添加。</span>
              ) : (
                suppliers.map((s) => (
                  <label
                    key={s.id}
                    className={`flex items-center gap-1 text-sm px-2 py-1 rounded border cursor-pointer ${
                      form.supplier_ids.includes(s.id)
                        ? "border-brand bg-brand/5 text-text"
                        : "border-border text-muted"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={form.supplier_ids.includes(s.id)}
                      onChange={(e) =>
                        setForm((prev) => ({
                          ...prev,
                          supplier_ids: e.target.checked
                            ? [...prev.supplier_ids, s.id]
                            : prev.supplier_ids.filter((id) => id !== s.id),
                        }))
                      }
                    />
                    {s.name}
                  </label>
                ))
              )}
            </div>
          </Field>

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
              {saving ? "保存中…" : "創建"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function EditDialog({
  tender,
  templates,
  suppliers,
  defaultLocation,
  onClose,
  onSaved,
}: {
  tender: Tender;
  templates: TenderTemplate[];
  suppliers: Supplier[];
  defaultLocation: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const fmt = (dt: string | null) =>
    dt ? new Date(dt).toISOString().slice(0, 16) : "";
  const [form, setForm] = useState({
    title: tender.title,
    category: tender.category,
    template_id: tender.template_id ? String(tender.template_id) : ("" as string),
    spec: tender.spec,
    budget: tender.budget,
    tender_time: fmt(tender.tender_time),
    location: tender.location || defaultLocation,
    supplier_ids: tender.supplier_ids ?? ([] as number[]),
  });
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    if (!form.title.trim()) {
      setErr("請填寫標書標題");
      return;
    }
    setSaving(true);
    setErr("");
    try {
      await api.patch(`/steven/tenders/${tender.id}`, {
        title: form.title.trim(),
        category: form.category,
        template_id: form.template_id ? Number(form.template_id) : null,
        spec: form.spec,
        budget: form.budget,
        tender_time: form.tender_time || null,
        location: form.location || defaultLocation,
        supplier_ids: form.supplier_ids,
      });
      onSaved();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "保存失敗");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[640px] max-h-[88vh] overflow-auto rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">編輯招標標書</h3>

        <div className="grid gap-4">
          <Field label="標題">
            <input
              className="input"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="如：校園清潔服務招標"
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="類別">
              <select
                className="input"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </Field>
            <Field label="範本（可選）">
              <select
                className="input"
                value={form.template_id}
                onChange={(e) => setForm({ ...form, template_id: e.target.value })}
              >
                <option value="">— 不指定 —</option>
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </Field>
          </div>

          <Field label="規格 / 要求">
            <textarea
              className="input min-h-[80px]"
              value={form.spec}
              onChange={(e) => setForm({ ...form, spec: e.target.value })}
              placeholder="項目內容與規格說明"
            />
          </Field>

          <div className="grid grid-cols-2 gap-4">
            <Field label="預算">
              <input
                className="input"
                value={form.budget}
                onChange={(e) => setForm({ ...form, budget: e.target.value })}
                placeholder="如 HKD 120,000"
              />
            </Field>
            <Field label="開標時間">
              <input
                type="datetime-local"
                className="input"
                value={form.tender_time}
                onChange={(e) => setForm({ ...form, tender_time: e.target.value })}
              />
            </Field>
          </div>

          <Field label="地點（默認學校地址，可編輯）">
            <input
              className="input"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
            />
          </Field>

          <Field label="參與供應商（生成草稿時會為每個供應商生成一份）">
            <div className="flex flex-wrap gap-3 border border-border rounded-md p-3">
              {suppliers.length === 0 ? (
                <span className="text-sm text-muted">暫無供應商，可創建後再編輯添加。</span>
              ) : (
                suppliers.map((s) => (
                  <label
                    key={s.id}
                    className={`flex items-center gap-1 text-sm px-2 py-1 rounded border cursor-pointer ${
                      form.supplier_ids.includes(s.id)
                        ? "border-brand bg-brand/5 text-text"
                        : "border-border text-muted"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={form.supplier_ids.includes(s.id)}
                      onChange={(e) =>
                        setForm((prev) => ({
                          ...prev,
                          supplier_ids: e.target.checked
                            ? [...prev.supplier_ids, s.id]
                            : prev.supplier_ids.filter((id) => id !== s.id),
                        }))
                      }
                    />
                    {s.name}
                  </label>
                ))
              )}
            </div>
          </Field>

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

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1">
      <label className="text-sm font-bold text-text">{label}</label>
      {children}
    </div>
  );
}
