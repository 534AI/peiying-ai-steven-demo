"use client";

import { useEffect, useState } from "react";
import { api, apiList, ApiError } from "@/lib/api";
import type { TenderTemplate } from "@/lib/api";

export default function TemplatesPage() {
  const [templates, setTemplates] = useState<TenderTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const t = await api.get<TenderTemplate[]>("/steven/templates");
      setTemplates(t);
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

  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted m-0">
          {loading ? "加载中…" : `共 ${templates.length} 个范本`}
        </p>
        <button
          onClick={() => setShowCreate(true)}
          className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold"
        >
          + 新建 / 上传范本
        </button>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      <div className="grid grid-cols-2 gap-3">
        {templates.map((t) => (
          <div key={t.id} className="border border-border rounded-lg bg-panel p-4 grid gap-2">
            <div className="flex items-center justify-between">
              <h4 className="text-base font-bold text-text m-0">{t.name}</h4>
              {t.is_default && (
                <span className="px-2 py-1 rounded-md text-xs font-bold bg-[#e7f7ef] text-good">
                  系统默认
                </span>
              )}
            </div>
            <p className="text-xs text-muted m-0">类别：{t.category}</p>
            {t.tags.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {t.tags.map((tag) => (
                  <span key={tag} className="px-2 py-0.5 rounded-md text-xs bg-panel-soft text-muted">
                    {tag}
                  </span>
                ))}
              </div>
            )}
            {t.description && <p className="text-sm text-muted m-0">{t.description}</p>}
            <p className="text-xs text-muted m-0">
              {t.file_id
                ? t.word_file_id
                  ? "已上傳範本文件 ✓（自動轉為 Word 版本）"
                  : "已上傳範本文件 ✓"
                : t.content
                ? "含內嵌內容"
                : "無附件"}
            </p>
          </div>
        ))}
      </div>

      {showCreate && (
        <CreateTemplateDialog
          onClose={() => setShowCreate(false)}
          onCreated={() => {
            setShowCreate(false);
            load();
          }}
        />
      )}
    </div>
  );
}

function CreateTemplateDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: () => void;
}) {
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [content, setContent] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function submit() {
    if (!name.trim()) {
      setErr("請填寫範本名稱");
      return;
    }
    setSaving(true);
    setErr("");
    try {
      const form = new FormData();
      form.append("name", name.trim());
      form.append("category", category.trim());
      form.append("description", description);
      form.append("content", content);
      form.append("tags", JSON.stringify([]));
      if (file) form.append("file", file);
      await api.upload("/steven/templates", form);
      onCreated();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "創建失敗");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/30 grid place-items-center z-50 p-4">
      <div className="w-[560px] max-h-[88vh] overflow-auto rounded-lg bg-panel border border-border p-6">
        <h3 className="text-lg font-bold text-text m-0 mb-4">新建 / 上傳範本</h3>
        <div className="grid gap-4">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">名稱</label>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">類別（自由填寫，如：清潔服務 / 空調維修 / 報價表）</label>
            <input
              className="input"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="例如：工程採購 / 報價表"
            />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">说明</label>
            <input className="input" value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">内嵌内容（可选）</label>
            <textarea
              className="input min-h-[80px]"
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="若不上传文件，可在此填写范本正文"
            />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">上传范本文件（可选）</label>
            <input
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="text-sm"
            />
            <p className="text-xs text-muted m-0">
              支持 pdf / doc / docx / txt（招標標書或報價表等範本正文）；系統會自動提取正文並統一轉為 Word 版本。
            </p>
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
