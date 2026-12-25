"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000/api/v1";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("steven");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!res.ok) {
        setError("用户名或密码错误");
        return;
      }
      const data = await res.json();
      const token = data?.data?.access_token ?? data?.access_token;
      if (!token) {
        setError("登录成功但未返回令牌");
        return;
      }
      localStorage.setItem("steven_token", token);
      router.push("/dashboard/steven");
    } catch {
      setError("无法连接后端，请确认 API 已启动");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-bg">
      <div className="w-[360px] rounded-lg border border-border bg-panel shadow-sm p-6">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-md bg-brand-strong text-white grid place-items-center font-bold">
            PY
          </div>
          <div>
            <h1 className="text-lg font-bold text-text m-0">培英 AI 行政平台</h1>
            <p className="text-xs text-muted m-0">Steven 行政文员工作台</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="grid gap-4">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">用户名</label>
            <input
              className="border border-border rounded-md px-3 py-2 bg-white text-text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
            />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">密码</label>
            <input
              type="password"
              className="border border-border rounded-md px-3 py-2 bg-white text-text"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
            />
          </div>

          {error && <p className="text-sm text-danger m-0">{error}</p>}

          <button
            type="submit"
            disabled={loading}
            className="bg-brand text-white rounded-md px-3 py-2 font-bold disabled:opacity-60"
          >
            {loading ? "登录中…" : "登录"}
          </button>
        </form>

        <p className="text-xs text-muted mt-4 m-0">
          演示账号：steven / steven123
        </p>
      </div>
    </main>
  );
}
