"use client";

import { useEffect, useMemo, useState } from "react";
import {
  api,
  ApiError,
  type EnDraft,
  type Tender,
  type TenderVersion,
} from "@/lib/api";
import { EmptyState } from "@/components/EmptyState";
import { TaskStatusBadge } from "@/components/TaskStatusBadge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { toast, ToastHost } from "@/components/Toast";

interface Row {
  key: string;
  vid: number;
  language: "zh" | "en";
  draftId?: number;
  label: string;
  isActive?: boolean;
  status: string;
}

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

interface DraftWorkbenchProps {
  tenderId: number;
  /** 調用方已生成的 tender 數據（可選，組件內部也會刷新） */
  tender?: Tender | null;
  /** 是否顯示頂部的「生成中文草稿」按鈕 */
  showGenerate?: boolean;
  /** 是否顯示返回按鈕（用於 drafts 獨立頁） */
  onBack?: () => void;
}

export function DraftWorkbench({
  tenderId,
  tender: initialTender,
  showGenerate = false,
  onBack,
}: DraftWorkbenchProps) {
  const [tender, setTender] = useState<Tender | null>(initialTender ?? null);
  const [versions, setVersions] = useState<TenderVersion[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [fmtDocx, setFmtDocx] = useState(true);
  const [fmtPdf, setFmtPdf] = useState(true);

  const [translateChoice, setTranslateChoice] = useState<{
    vid: number;
    activeDraftId: number | null;
  } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<{
    vid: number;
    language: string;
    draftId?: number;
    label: string;
  } | null>(null);

  const nonEmptyVersions = useMemo(
    () =>
      versions.filter((v) => {
        const enList = v.en_drafts || [];
        return !!v.zh_draft || enList.length > 0;
      }),
    [versions]
  );

  async function load() {
    try {
      const [t, v] = await Promise.all([
        api.get<Tender>(`/steven/tenders/${tenderId}`),
        api.get<TenderVersion[]>(`/steven/tenders/${tenderId}/versions`),
      ]);
      setTender(t);
      setVersions(v);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "載入失敗");
    }
  }

  useEffect(() => {
    if (tenderId) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenderId]);

  const rows: Row[] = useMemo(() => {
    const out: Row[] = [];
    for (const v of versions) {
      out.push({
        key: `${v.id}:zh`,
        vid: v.id,
        language: "zh",
        label: "中文草稿",
        status: v.zh_status,
      });
      (v.en_drafts || []).forEach((d: EnDraft) => {
        out.push({
          key: `${v.id}:en:${d.id}`,
          vid: v.id,
          language: "en",
          draftId: d.id,
          label: `英文草稿 #${d.id}`,
          isActive: !!d.is_active,
          status: v.en_status,
        });
      });
    }
    return out;
  }, [versions]);

  function toggle(key: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function toggleAll() {
    setSelected((prev) =>
      prev.size === rows.length ? new Set() : new Set(rows.map((r) => r.key))
    );
  }

  async function generate() {
    setBusy("generate");
    setError("");
    try {
      const result = await api.generate<TenderVersion[]>(tenderId);
      await load();
      if (!result || result.length === 0) {
        toast("未生成任何草稿，請檢查是否已選擇供應商");
      } else {
        toast("中文草稿已生成");
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "生成失敗");
    } finally {
      setBusy(null);
    }
  }

  function onTranslateClick(v: TenderVersion) {
    const enList = v.en_drafts || [];
    if (enList.length === 0) {
      doTranslateNew(v.id);
    } else {
      const active = enList.find((d) => d.is_active) ?? enList[0];
      setTranslateChoice({ vid: v.id, activeDraftId: active ? active.id : null });
    }
  }

  async function doTranslateNew(vid: number) {
    setBusy(`tr:${vid}`);
    setError("");
    try {
      await api.translateVersion(vid, "new");
      await load();
      toast("已生成英文版，並附 AI 校對批註（Word 備註）");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "生成英文失敗");
    } finally {
      setBusy(null);
    }
  }

  async function doTranslateOverwrite(vid: number, draftId: number | null) {
    setBusy(`tr:${vid}`);
    setError("");
    try {
      await api.translateVersion(vid, "overwrite", draftId ?? undefined);
      await load();
      toast("已覆蓋原英文版，並附 AI 校對批註（Word 備註）");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "覆蓋翻譯失敗");
    } finally {
      setBusy(null);
    }
  }

  async function setActive(vid: number, draftId: number) {
    setBusy(`act:${vid}:${draftId}`);
    setError("");
    try {
      await api.setActive(vid, draftId);
      await load();
      toast("已設為當前英文版");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "設為當前失敗");
    } finally {
      setBusy(null);
    }
  }

  async function exportSelected() {
    if (selected.size === 0) return;
    setBusy("export");
    setError("");
    try {
      const formats = [fmtDocx && "docx", fmtPdf && "pdf"].filter(Boolean) as string[];
      if (formats.length === 0) formats.push("docx");
      const items = rows
        .filter((r) => selected.has(r.key))
        .map((r) => ({ vid: r.vid, language: r.language, draft_id: r.draftId ?? null }));
      const blob = await api.exportSelected(tenderId, { items, formats });
      downloadBlob(blob as Blob, `${(tender?.title ?? "標書")}_選中草稿.zip`);
      toast("已匯出選中草稿");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "匯出失敗");
    } finally {
      setBusy(null);
    }
  }

  async function downloadOne(r: Row) {
    setError("");
    try {
      const blob = await api.downloadDocx(tenderId, r.vid, r.language, r.draftId);
      const tag = r.language === "en" ? `英文${r.draftId != null ? "_" + r.draftId : ""}` : "中文";
      downloadBlob(blob as Blob, `${(tender?.title ?? "標書")}_${tag}.docx`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "下載失敗");
    }
  }

  async function doDelete() {
    if (!deleteTarget) return;
    const key = `del:${deleteTarget.vid}:${deleteTarget.language}:${deleteTarget.draftId ?? ""}`;
    setBusy(key);
    setError("");
    try {
      await api.deleteDraft(deleteTarget.vid, {
        language: deleteTarget.language,
        draft_id: deleteTarget.draftId ?? null,
      });
      await load();
      toast(`已刪除：${deleteTarget.label}`);
      setDeleteTarget(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "刪除失敗");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="grid gap-4">
      {error && <p className="text-sm text-danger m-0">{error}</p>}

      {/* 操作工具條：生成 + 匯出 */}
      <section className="flex flex-wrap items-center gap-3 border border-border rounded-lg bg-panel p-3">
        {showGenerate && (
          <button
            onClick={generate}
            disabled={!!busy}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60"
          >
            {busy === "generate" ? "生成中…" : "① 生成中文草稿"}
          </button>
        )}

        <label className="text-sm text-text flex items-center gap-1">
          <input
            type="checkbox"
            checked={rows.length > 0 && selected.size === rows.length}
            onChange={toggleAll}
            disabled={rows.length === 0}
          />
          全選
        </label>
        <span className="text-xs text-muted">已選 {selected.size} 項</span>
        <div className="flex-1" />
        <span className="text-xs text-muted">匯出格式：</span>
        <label className="text-sm text-text flex items-center gap-1">
          <input type="checkbox" checked={fmtDocx} onChange={(e) => setFmtDocx(e.target.checked)} /> docx
        </label>
        <label className="text-sm text-text flex items-center gap-1">
          <input type="checkbox" checked={fmtPdf} onChange={(e) => setFmtPdf(e.target.checked)} /> pdf
        </label>
        <button
          onClick={exportSelected}
          disabled={!!busy || selected.size === 0}
          className="bg-brand-strong text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-40"
        >
          {busy === "export" ? "匯出中…" : `匯出選中 (${selected.size})`}
        </button>
        {onBack && (
          <button
            onClick={onBack}
            className="border border-brand text-brand rounded-md px-4 py-2 text-sm font-bold hover:bg-brand hover:text-white"
          >
            返回
          </button>
        )}
      </section>

      {/* 草稿列表（單層平鋪） */}
      {nonEmptyVersions.length === 0 ? (
        <EmptyState
          title="暫無草稿"
          description={
            showGenerate
              ? "點擊「① 生成中文草稿」按所選供應商生成標書草稿。"
              : "該標書尚未生成草稿。"
          }
        />
      ) : (
        <section className="grid gap-4">
          {nonEmptyVersions.map((v) => {
            const enList = v.en_drafts || [];
            return (
              <div key={v.id} className="grid gap-2">
                {/* 中文行（有內容才顯示；刪除後隱藏該行） */}
                {v.zh_draft ? (
                  <RowLine
                    row={{
                      key: `${v.id}:zh`,
                      vid: v.id,
                      language: "zh",
                      label: "中文草稿",
                      status: v.zh_status,
                    }}
                    checked={selected.has(`${v.id}:zh`)}
                    onToggle={() => toggle(`${v.id}:zh`)}
                    busy={busy}
                    onDownload={() =>
                      downloadOne({
                        key: `${v.id}:zh`,
                        vid: v.id,
                        language: "zh",
                        label: "中文草稿",
                        status: v.zh_status,
                      })
                    }
                    onTranslate={() => onTranslateClick(v)}
                    canTranslate={!!v.zh_draft}
                    onDelete={() =>
                      setDeleteTarget({
                        vid: v.id,
                        language: "zh",
                        label: `${v.supplier_name || "供應商"} 中文草稿`,
                      })
                    }
                  />
                ) : enList.length > 0 ? (
                  <p className="text-xs text-muted px-1">該供應商尚無中文草稿。</p>
                ) : null}

                {/* 英文行 */}
                {enList.map((d: EnDraft) => {
                  const key = `${v.id}:en:${d.id}`;
                  return (
                    <RowLine
                      key={key}
                      row={{
                        key,
                        vid: v.id,
                        language: "en",
                        draftId: d.id,
                        label: `英文草稿 #${d.id}${d.is_active ? "（當前）" : ""}`,
                        isActive: !!d.is_active,
                        status: v.en_status,
                      }}
                      checked={selected.has(key)}
                      onToggle={() => toggle(key)}
                      busy={busy}
                      onDownload={() =>
                        downloadOne({
                          key,
                          vid: v.id,
                          language: "en",
                          draftId: d.id,
                          label: `英文草稿 #${d.id}`,
                          status: v.en_status,
                        })
                      }
                      onSetActive={!d.is_active ? () => setActive(v.id, d.id) : undefined}
                      onDelete={() =>
                        setDeleteTarget({
                          vid: v.id,
                          language: "en",
                          draftId: d.id,
                          label: `${v.supplier_name || "供應商"} 英文草稿 #${d.id}`,
                        })
                      }
                    />
                  );
                })}

                {v.zh_draft && enList.length === 0 && (
                  <p className="text-xs text-muted px-1">
                    該供應商尚無英文草稿，點擊中文行右側「翻譯英文版」。
                  </p>
                )}
              </div>
            );
          })}
        </section>
      )}

      {/* 翻譯選擇彈窗 */}
      {translateChoice && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-panel rounded-lg p-6 grid gap-4 w-[440px] max-w-[90vw] border border-border">
            <p className="text-base font-bold text-text m-0">該供應商已有英文草稿</p>
            <p className="text-sm text-muted m-0">
              若需調整英文版的大邏輯，請回到中文版修改後重新翻譯。請選擇本次操作：
            </p>
            <div className="grid gap-2">
              <button
                onClick={() => {
                  const vid = translateChoice.vid;
                  setTranslateChoice(null);
                  doTranslateNew(vid);
                }}
                disabled={!!busy}
                className="border border-brand text-brand rounded-md px-4 py-2 text-sm font-bold hover:bg-brand hover:text-white disabled:opacity-60"
              >
                新生成一份英文版（與原有並存）
              </button>
              <button
                onClick={() => {
                  const { vid, activeDraftId } = translateChoice;
                  setTranslateChoice(null);
                  doTranslateOverwrite(vid, activeDraftId);
                }}
                disabled={!!busy}
                className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60"
              >
                覆蓋原英文版
              </button>
              <button onClick={() => setTranslateChoice(null)} className="text-sm text-muted hover:underline">
                取消
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 刪除確認（§9.3） */}
      <ConfirmDialog
        open={!!deleteTarget}
        danger
        title="刪除草稿"
        message={
          deleteTarget ? (
            <>
              確定要刪除 <strong>{deleteTarget.label}</strong> 嗎？此操作會寫入審計日誌，且不可恢復。
            </>
          ) : null
        }
        confirmText="刪除"
        cancelText="取消"
        onConfirm={doDelete}
        onCancel={() => setDeleteTarget(null)}
      />

      <ToastHost />
    </div>
  );
}

function RowLine({
  row,
  checked,
  onToggle,
  busy,
  onDownload,
  onTranslate,
  canTranslate,
  onSetActive,
  onDelete,
}: {
  row: Row;
  checked: boolean;
  onToggle: () => void;
  busy: string | null;
  onDownload: () => void;
  onTranslate?: () => void;
  canTranslate?: boolean;
  onSetActive?: () => void;
  onDelete?: () => void;
}) {
  const isEn = row.language === "en";
  const delKey = `del:${row.vid}:${row.language}:${row.draftId ?? ""}`;
  const actKey = `act:${row.vid}:${row.draftId}`;
  const trKey = `tr:${row.vid}`;
  const isBusy = (k: string) => busy === k;

  return (
    <div className="flex items-center gap-3 border border-border rounded-md bg-white px-3 py-2">
      <input type="checkbox" checked={checked} onChange={onToggle} />
      <span
        className={`px-2 py-0.5 rounded text-xs font-bold ${
          isEn ? "bg-info/10 text-info" : "bg-danger/10 text-danger"
        }`}
      >
        {row.language === "en" ? "EN" : "中"}
      </span>
      <span className="text-sm font-bold text-text">{row.label}</span>
      <TaskStatusBadge status={row.status} />
      <div className="flex-1" />
      <div className="flex items-center gap-2">
        {onTranslate && (
          <button
            onClick={onTranslate}
            disabled={!!busy || !canTranslate}
            className="text-xs text-brand font-bold border border-brand rounded px-2 py-1 hover:bg-brand hover:text-white disabled:opacity-40"
            title={canTranslate ? "基於中文生成/重翻英文版（自動附 AI 校對批註）" : "請先生成中文草稿"}
          >
            {isBusy(trKey) ? "翻譯中…" : "翻譯英文版"}
          </button>
        )}
        <button
          onClick={onDownload}
          disabled={!!busy}
          className="text-xs text-brand font-bold border border-brand rounded px-2 py-1 hover:bg-brand hover:text-white disabled:opacity-40"
          title={isEn ? "下載英文 Word，AI 校對批註已寫入 Word 備註" : "下載中文 Word 範本，用本地 Word 填寫"}
        >
          {isEn ? "下載英文Word(帶批註)" : "下載中文Word範本"}
        </button>
        {onSetActive && (
          <button
            onClick={onSetActive}
            disabled={!!busy}
            className="text-xs text-text font-bold border border-border rounded px-2 py-1 hover:bg-panel-soft disabled:opacity-40"
          >
            {isBusy(actKey) ? "處理中…" : "設為當前"}
          </button>
        )}
        {onDelete && (
          <button
            onClick={onDelete}
            disabled={!!busy}
            className="text-xs text-danger font-bold border border-danger rounded px-2 py-1 hover:bg-danger hover:text-white disabled:opacity-40"
          >
            {isBusy(delKey) ? "刪除中…" : "刪除"}
          </button>
        )}
      </div>
    </div>
  );
}
