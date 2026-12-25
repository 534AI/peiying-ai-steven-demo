"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { api, ApiError, type EnDraft, type TenderVersion } from "@/lib/api";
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

export default function EditDraftPage() {
  const params = useParams();
  const router = useRouter();
  const search = useSearchParams();
  if (!params || !search) return null;
  const id = Number(params.id);
  const vid = Number(params.vid);
  const lang = (search.get("lang") === "en" ? "en" : "zh") as "zh" | "en";
  const draftId = search.get("draft") ? Number(search.get("draft")) : undefined;

  const [version, setVersion] = useState<TenderVersion | null>(null);
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");

  function currentDraft(): EnDraft | undefined {
    if (!version) return undefined;
    const drafts = version.en_drafts || [];
    if (draftId != null) return drafts.find((d) => d.id === draftId);
    return drafts.find((d) => d.is_active) ?? drafts[0];
  }

  async function load() {
    try {
      const v = await api.get<TenderVersion>(`/steven/tenders/${id}/versions/${vid}`);
      setVersion(v);
      if (lang === "en") {
        setContent(currentDraft()?.text ?? v.en_version ?? "");
      } else {
        setContent(v.zh_draft ?? "");
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "加载失败");
    }
  }

  useEffect(() => {
    if (vid) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vid]);

  async function runReview() {
    setBusy("review");
    setError("");
    try {
      await api.reviewVersion(vid);
      await load();
      toast("AI 校对完成，批注已写入英文版");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "校对失败");
    } finally {
      setBusy(null);
    }
  }

  async function downloadWord() {
    setError("");
    try {
      const blob = await api.downloadDocx(id, vid, lang, lang === "en" ? draftId : undefined);
      const tag = lang === "en" ? `英文${draftId != null ? "_" + draftId : ""}` : "中文";
      downloadBlob(blob as Blob, `${(version?.supplier_name ?? "标书")}_${tag}.docx`);
      toast(lang === "en" ? "已下载英文 Word（含 AI 批注）" : "已下载中文 Word 范本");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "下载失败");
    }
  }

  const draft = currentDraft();
  const issues = (draft?.review?.issues ?? []) as Array<{
    location?: string;
    zh?: string;
    en?: string;
    problem?: string;
    suggestion?: string;
  }>;

  const paragraphs = content.split("\n").filter((p) => p.trim() !== "");

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <button
          onClick={() => router.push(`/dashboard/steven/tenders/${id}/drafts`)}
          className="text-sm text-brand font-bold hover:underline"
        >
          ← 返回草稿列表
        </button>
        <div className="flex items-center gap-2">
          {lang === "en" && (
            <button
              onClick={runReview}
              disabled={!!busy}
              className="border border-border bg-white text-text rounded-md px-3 py-2 text-sm font-bold disabled:opacity-60"
            >
              {busy === "review" ? "校对中…" : "AI 一致性校对"}
            </button>
          )}
          <button
            onClick={downloadWord}
            disabled={!!busy}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold hover:bg-brand-strong disabled:opacity-40"
          >
            {busy === "download"
              ? "下载中…"
              : lang === "en"
              ? "下载英文Word(带批注)"
              : "下载中文Word范本"}
          </button>
        </div>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-4">
        {/* 草稿预览（只读，编辑请下载 Word） */}
        <section className="grid gap-2">
          <div className="text-xs text-muted">
            {lang === "en"
              ? `英文草稿预览${draftId != null ? " #" + draftId : ""}`
              : "中文草稿预览"}
            {lang === "en" && draft?.is_active && "（当前激活）"}
            <span className="ml-2 text-danger">（请下载 Word 后在本地编辑）</span>
          </div>
          <div className="w-full min-h-[70vh] p-8 text-[15px] leading-7 text-[#1a1a1a] bg-white border border-border rounded-lg shadow-sm font-serif whitespace-pre-wrap">
            {paragraphs.length === 0 ? (
              <p className="text-muted">暂无内容</p>
            ) : (
              paragraphs.map((p, i) => (
                <p key={i} className="mb-4 last:mb-0">
                  {p}
                </p>
              ))
            )}
          </div>
        </section>

        {/* 侧栏：英文 AI 校对批注（§6.6 AI 结果确认区） */}
        {lang === "en" && (
          <aside className="border border-border rounded-lg bg-panel p-4 grid gap-3 self-start">
            <p className="text-sm font-bold text-text m-0">AI 校对批注（写入 Word 注解）</p>
            {issues.length === 0 ? (
              <p className="text-xs text-muted">
                暂无批注。点击「AI 一致性校对」后，中英不一致处会作为 Word 批注导出。
              </p>
            ) : (
              <div className="grid gap-2 max-h-[70vh] overflow-auto">
                {issues.map((it, i) => (
                  <div key={i} className="border border-border rounded-md bg-white p-3 grid gap-1">
                    {it.location && (
                      <p className="text-xs text-muted m-0">位置：{it.location}</p>
                    )}
                    {it.zh && <p className="text-xs m-0">中：{it.zh}</p>}
                    {it.en && <p className="text-xs m-0">英：{it.en}</p>}
                    {it.problem && (
                      <p className="text-xs text-danger m-0">问题：{it.problem}</p>
                    )}
                    {it.suggestion && (
                      <p className="text-xs text-good m-0">建议：{it.suggestion}</p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </aside>
        )}
      </div>

      <ToastHost />
    </div>
  );
}
