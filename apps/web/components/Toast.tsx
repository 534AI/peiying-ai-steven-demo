"use client";

import { useEffect, useState } from "react";

/**
 * 轻提示（对齐参考(1).html 的 .toast）：右下角深色浮层、白色文字、自动消失。
 * 用法：import { toast, ToastHost } from "@/components/Toast";
 * 在页面渲染 <ToastHost />，任意位置调用 toast("已保存")。
 */

type ToastMsg = { id: number; text: string };

let listeners: Array<(m: ToastMsg) => void> = [];
let counter = 0;

export function toast(text: string) {
  const m: ToastMsg = { id: ++counter, text };
  listeners.forEach((l) => l(m));
}

export function ToastHost() {
  const [items, setItems] = useState<ToastMsg[]>([]);

  useEffect(() => {
    const handler = (m: ToastMsg) => {
      setItems((prev) => [...prev, m]);
      window.setTimeout(() => {
        setItems((prev) => prev.filter((x) => x.id !== m.id));
      }, 2200);
    };
    listeners.push(handler);
    return () => {
      listeners = listeners.filter((l) => l !== handler);
    };
  }, []);

  return (
    <div className="fixed right-6 bottom-6 z-[60] flex flex-col gap-2 pointer-events-none">
      {items.map((m) => (
        <div
          key={m.id}
          className="rounded-lg bg-sidebar text-white px-4 py-2 text-sm shadow-lg"
        >
          {m.text}
        </div>
      ))}
    </div>
  );
}
