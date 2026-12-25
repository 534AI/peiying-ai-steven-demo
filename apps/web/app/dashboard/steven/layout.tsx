"use client";

import { useRouter, usePathname } from "next/navigation";
import { clearToken } from "@/lib/api";

const NAV = [
  { key: "overview", label: "工作台", href: "/dashboard/steven/overview" },
  { key: "tenders", label: "标书列表", href: "/dashboard/steven" },
  { key: "requests", label: "采购需求", href: "/dashboard/steven/requests" },
  { key: "purchases", label: "采购比价", href: "/dashboard/steven/purchases" },
  { key: "stock", label: "消耗品库存", href: "/dashboard/steven/stock" },
  { key: "templates", label: "范本库", href: "/dashboard/steven/templates" },
  { key: "suppliers", label: "供应商", href: "/dashboard/steven/suppliers" },
  { key: "school", label: "学校信息", href: "/dashboard/steven/school" },
];

export default function StevenLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();

  function logout() {
    clearToken();
    router.push("/login");
  }

  function isActive(href: string) {
    if (!pathname) return false;
    if (href === "/dashboard/steven") {
      return pathname === "/dashboard/steven";
    }
    return pathname.startsWith(href);
  }

  return (
    <div className="min-h-screen grid grid-cols-[224px_1fr] bg-bg">
      {/* 侧边栏 */}
      <aside className="bg-sidebar text-[#eef7f5] p-4 flex flex-col gap-4">
        <div className="grid grid-cols-[40px_1fr] gap-2 items-center">
          <div className="w-10 h-10 rounded-md bg-[#d9ebe7] text-[#123a36] grid place-items-center font-bold">
            PY
          </div>
          <div>
            <h1 className="text-base font-bold m-0">培英 AI 行政平台</h1>
            <p className="text-xs text-[#a7c3bd] m-0">Steven 專屬工作台</p>
          </div>
        </div>

        <nav className="grid gap-1">
          {NAV.map((item) => (
            <button
              key={item.key}
              onClick={() => router.push(item.href)}
              className={`text-left px-3 py-2 rounded-md text-sm ${
                isActive(item.href)
                  ? "bg-white/10 text-white"
                  : "text-[#dcecea] hover:bg-white/10"
              }`}
            >
              {item.label}
            </button>
          ))}
        </nav>

        <div className="mt-auto p-3 rounded-md bg-white/10 border border-white/10 text-xs leading-relaxed text-[#cfe0dc]">
          <strong>目前身份：Steven</strong>
          <br />
          工作台 · 招标标书 · 采购比价 · 消耗品库存。
        </div>
      </aside>

      {/* 主区 */}
      <main className="p-4 grid gap-3 content-start">
        <div className="flex justify-between items-center">
          <div>
            <p className="text-[#a55b2a] font-bold text-sm m-0">STEVEN / 行政平台</p>
            <h2 className="text-2xl font-bold text-text m-0">培英中學 AI 行政平台</h2>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted">Steven（行政文员）</span>
            <button
              onClick={logout}
              className="border border-border bg-white rounded-md px-3 py-2 text-sm font-bold text-text"
            >
              退出
            </button>
          </div>
        </div>

        {children}
      </main>
    </div>
  );
}
