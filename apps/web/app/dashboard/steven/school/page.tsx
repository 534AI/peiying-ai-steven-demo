"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { SchoolProfile } from "@/lib/api";

export default function SchoolPage() {
  const [profile, setProfile] = useState<SchoolProfile | null>(null);
  const [form, setForm] = useState({ name: "", address: "", contact: "" });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const sp = await api.get<SchoolProfile>("/steven/school-profile");
        setProfile(sp);
        setForm({ name: sp.name, address: sp.address, contact: sp.contact });
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "加载失败");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  async function save() {
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      const sp = await api.put<SchoolProfile>("/steven/school-profile", form);
      setProfile(sp);
      setSaved(true);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-sm text-muted">加载中…</p>;

  return (
    <div className="grid gap-3 max-w-[560px]">
      <p className="text-sm text-muted m-0">
        学校地址将作为新建标书「地点」字段的默认值（可在标书创建时修改）。
      </p>

      {error && <p className="text-sm text-danger m-0">{error}</p>}
      {saved && <p className="text-sm text-good m-0">已保存</p>}

      <div className="border border-border rounded-lg bg-panel p-4 grid gap-4">
        <div className="grid gap-1">
          <label className="text-sm font-bold text-text">学校名称</label>
          <input
            className="input"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
        </div>
        <div className="grid gap-1">
          <label className="text-sm font-bold text-text">地址（默认标书地点）</label>
          <input
            className="input"
            value={form.address}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
          />
        </div>
        <div className="grid gap-1">
          <label className="text-sm font-bold text-text">联络方式</label>
          <input
            className="input"
            value={form.contact}
            onChange={(e) => setForm({ ...form, contact: e.target.value })}
            placeholder="电话 / 邮箱"
          />
        </div>

        <div className="flex justify-end">
          <button
            onClick={save}
            disabled={saving}
            className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60"
          >
            {saving ? "保存中…" : "保存"}
          </button>
        </div>
      </div>
    </div>
  );
}
