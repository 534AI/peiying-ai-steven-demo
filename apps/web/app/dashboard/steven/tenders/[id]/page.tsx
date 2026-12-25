"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api, apiList, ApiError, canEditTender, TENDER_STATUS_LABEL, VERSION_STATUS_LABEL, type Lang, type Supplier, type Tender, type TenderVersion } from "@/lib/api";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { DraftWorkbench } from "@/components/DraftWorkbench";

const STATUS_STYLE: Record<string, string> = {
  draft: "bg-panel-soft text-muted",
  generated: "bg-panel-soft text-muted",
  translated: "bg-panel-soft text-muted",
  in_review: "bg-[#fff4e5] text-warning",
  approved: "bg-[#e7f7ef] text-good",
  published: "bg-[#e8f0fe] text-info",
};

// 匯總某语言在所有版本中的状态
function aggLang(versions: TenderVersion[], lang: Lang): string {
  if (versions.length === 0) return "draft";
  const states = versions.map((v) => (lang === "zh" ? v.zh_status : v.en_status));
  if (states.every((s) => s === "approved")) return "approved";
  if (states.every((s) => s === "in_review")) return "in_review";
  if (states.some((s) => s === "in_review")) return "in_review";
  if (states.some((s) => s === "approved")) return "in_review";
  const ok = lang === "zh" ? "generated" : "translated";
  if (states.every((s) => s === ok)) return ok;
  return "draft";
}

export default function TenderDetailPage() {
  const params = useParams();
  const router = useRouter();
  if (!params) return null;
  const id = Number(params.id);

  const [tender, setTender] = useState<Tender | null>(null);
  const [versions, setVersions] = useState<TenderVersion[]>([]);
  const [allSuppliers, setAllSuppliers] = useState<Supplier[]>([]);
  const [selectedSupplierIds, setSelectedSupplierIds] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [pendingDelete, setPendingDelete] = useState(false);

  async function load() {
    try {
      const [t, v, s] = await Promise.all([
        api.get<Tender>(`/steven/tenders/${id}`),
        api.get<TenderVersion[]>(`/steven/tenders/${id}/versions`),
        apiList.get<Supplier>("/steven/suppliers"),
      ]);
      setTender(t);
      setVersions(v);
      setAllSuppliers(s.items);
      setSelectedSupplierIds(t.supplier_ids ?? []);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "載入失敗");
    }
  }

  async function saveSuppliers() {
    if (!tender) return;
    setBusy("suppliers");
    setError("");
    try {
      await api.patch(`/steven/tenders/${tender.id}`, {
        supplier_ids: selectedSupplierIds,
      });
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "保存供應商失敗");
    } finally {
      setBusy("");
    }
  }

  async function changeStatus(action: string) {
    if (!tender) return;
    setBusy(action);
    setError("");
    try {
      const updated = await api.post<Tender>(`/steven/tenders/${tender.id}/status`, { action });
      setTender(updated);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "狀態變更失敗");
    } finally {
      setBusy("");
    }
  }

  async function handleDelete() {
    if (!tender) return;
    setBusy("delete");
    setError("");
    try {
      await api.delete(`/steven/tenders/${tender.id}`);
      router.push("/dashboard/steven");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "刪除失敗");
      setPendingDelete(false);
    } finally {
      setBusy("");
    }
  }

  useEffect(() => {
    if (id) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  if (!tender) {
    return <p className="text-sm text-muted">載入中…</p>;
  }

  const zhState = aggLang(versions, "zh");
  const enState = aggLang(versions, "en");
  const hasZhDraft = versions.some((v) => v.zh_draft);
  const hasEnDraft = versions.some((v) => (v.en_drafts || []).length > 0);
  const hasAnyDraft = hasZhDraft || hasEnDraft;

  return (
    <div className="grid gap-4">
      <button
        onClick={() => router.push("/dashboard/steven")}
        className="text-sm text-brand font-bold hover:underline w-fit"
      >
        ← 返回標書列表
      </button>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      {/* 標書概要 */}
      <section className="border border-border rounded-lg bg-panel p-4 grid gap-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h3 className="text-lg font-bold text-text m-0">{tender.title}</h3>
          <div className="flex items-center gap-2">
            <span className={`px-2 py-1 rounded-md text-xs font-bold ${STATUS_STYLE[tender.status] ?? "bg-panel-soft text-muted"}`}>
              {TENDER_STATUS_LABEL[tender.status] ?? tender.status}
            </span>
            {tender.status === "draft" || tender.status === "rejected" ? (
              <button
                onClick={() => changeStatus("submit")}
                disabled={!!busy}
                className="text-xs bg-brand-strong text-white rounded px-2 py-1 font-bold disabled:opacity-60"
              >
                {tender.status === "rejected" ? "重新提交審核" : "提交審核"}
              </button>
            ) : null}
            {tender.status === "in_review" && (
              <>
                <button
                  onClick={() => changeStatus("approve")}
                  disabled={!!busy}
                  className="text-xs bg-good text-white rounded px-2 py-1 font-bold disabled:opacity-60"
                >
                  通過
                </button>
                <button
                  onClick={() => changeStatus("reject")}
                  disabled={!!busy}
                  className="text-xs bg-danger text-white rounded px-2 py-1 font-bold disabled:opacity-60"
                >
                  駁回
                </button>
              </>
            )}
            {canEditTender(tender.status) && (
              <button
                onClick={() => setPendingDelete(true)}
                disabled={!!busy}
                className="text-xs bg-danger text-white rounded px-2 py-1 font-bold disabled:opacity-60"
              >
                刪除
              </button>
            )}
          </div>
        </div>
        <div className="grid grid-cols-3 gap-3 text-sm">
          <Info label="類別" value={tender.category} />
          <Info label="地點" value={tender.location || "—"} />
          <Info label="預算" value={tender.budget || "—"} />
        </div>
        {tender.spec && (
          <p className="text-sm text-muted m-0">
            <strong className="text-text">規格：</strong>
            {tender.spec}
          </p>
        )}

        {/* 參與供應商 */}
        <div className="pt-1">
          <p className="text-xs text-muted m-0 mb-1">參與供應商</p>
          {allSuppliers.length === 0 ? (
            <p className="text-sm text-muted m-0">暫無供應商可選，請先到「供應商」頁面添加。</p>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              {allSuppliers.map((s) => {
                const checked = selectedSupplierIds.includes(s.id);
                return (
                  <label
                    key={s.id}
                    className={`flex items-center gap-1 text-sm px-2 py-1 rounded border cursor-pointer ${
                      checked ? "border-brand bg-brand/5 text-text" : "border-border text-muted"
                    } ${!canEditTender(tender.status) ? "opacity-60 cursor-not-allowed" : ""}`}
                  >
                    <input
                      type="checkbox"
                      className="cursor-pointer"
                      checked={checked}
                      disabled={!canEditTender(tender.status) || busy === "suppliers"}
                      onChange={(e) => {
                        if (!canEditTender(tender.status)) return;
                        setSelectedSupplierIds((prev) =>
                          e.target.checked ? [...prev, s.id] : prev.filter((id) => id !== s.id)
                        );
                      }}
                    />
                    {s.name}
                  </label>
                );
              })}
              {canEditTender(tender.status) && (
                <button
                  onClick={saveSuppliers}
                  disabled={busy === "suppliers"}
                  className="text-xs bg-brand text-white rounded px-2 py-1 font-bold disabled:opacity-60"
                >
                  {busy === "suppliers" ? "保存中…" : "保存供應商"}
                </button>
              )}
            </div>
          )}
        </div>

        {hasAnyDraft && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {hasZhDraft && (
              <>
                <span className="text-xs text-muted">中文狀態：</span>
                <span className={`px-2 py-0.5 rounded-md text-xs font-bold ${STATUS_STYLE[zhState]}`}>
                  {VERSION_STATUS_LABEL[zhState] ?? zhState}
                </span>
              </>
            )}
            {hasEnDraft && (
              <>
                <span className="text-xs text-muted ml-2">英文狀態：</span>
                <span className={`px-2 py-0.5 rounded-md text-xs font-bold ${STATUS_STYLE[enState]}`}>
                  {VERSION_STATUS_LABEL[enState] ?? enState}
                </span>
              </>
            )}
          </div>
        )}
      </section>

      {/* 草稿工作台：直接替代舊版草稿列表 */}
      <DraftWorkbench tenderId={id} tender={tender} showGenerate />

      {pendingDelete && (
        <ConfirmDialog
          open
          title="刪除標書"
          message={`確定刪除標書「${tender.title}」？草稿或已駁回狀態可刪除，此操作不可恢復。`}
          confirmText="刪除"
          danger
          onCancel={() => setPendingDelete(false)}
          onConfirm={handleDelete}
        />
      )}
    </div>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-muted m-0">{label}</p>
      <p className="text-text font-bold m-0">{value}</p>
    </div>
  );
}
