"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  api,
  apiList,
  ApiError,
  PURCHASE_STATUS_LABEL,
  type PurchaseOrder,
  type PurchaseQuote,
  type Supplier,
} from "@/lib/api";
import { TaskStatusBadge } from "@/components/TaskStatusBadge";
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

function parseNum(v: unknown): number | null {
  if (v == null || v === "") return null;
  if (typeof v === "number") return v;
  const m = String(v).replace(/,/g, "").match(/-?\d+(\.\d+)?/);
  return m ? Number(m[0]) : null;
}

function fmtMoney(v: number | null | undefined) {
  return v == null ? "未報" : `HK$${Number(v).toLocaleString()}`;
}

export default function PurchaseDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = Number(params?.id);

  const [po, setPo] = useState<PurchaseOrder | null>(null);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const p = await api.getPurchase<PurchaseOrder>(id);
      setPo(p);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!id) return;
    load();
    apiList
      .get<Supplier>("/steven/suppliers")
      .then((r) => setSuppliers(r.items))
      .catch(() => setSuppliers([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  if (id == null || Number.isNaN(id)) return null;

  const quotes = po?.quotes ?? [];
  const canSubmit = quotes.length >= 2;

  async function run<T>(fn: () => Promise<T>, okMsg?: string) {
    setBusy(true);
    setError("");
    try {
      const r = await fn();
      if (okMsg) toast(okMsg);
      await load();
      return r;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "操作失败");
      return null;
    } finally {
      setBusy(false);
    }
  }

  function copyLetter() {
    if (!po?.inquiry_letter) return;
    navigator.clipboard.writeText(po.inquiry_letter).then(
      () => toast("询价函已复制到剪贴板，可粘贴到微信/电邮发出"),
      () => toast("复制失败，请手动选择文本复制")
    );
  }

  async function doExport() {
    try {
      const blob = await api.exportPurchase(id);
      downloadBlob(blob as Blob, `${po?.title ?? "采购单"}_比价表.xlsx`);
      toast("比价表已导出");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "导出失败");
    }
  }

  async function doStatus(action: string, extra?: Record<string, unknown>) {
    await run(
      () => api.changePurchaseStatus(id, { action, ...extra }),
      `操作成功：${action}`
    );
  }

  async function selectWinning(qid: number) {
    await run(() => api.updatePurchase(id, { selected_quote_id: qid }), "已设为中标报价");
  }

  async function deleteQuote(qid: number) {
    await run(() => api.deleteQuote(id, qid), "已删除报价");
  }

  // ---- 询价函 + 报价录入 子组件需要 po / suppliers ----
  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between">
        <button
          onClick={() => router.push("/dashboard/steven/purchases")}
          className="text-sm text-brand font-bold hover:underline"
        >
          ← 返回采购比价列表
        </button>
        <button
          onClick={doExport}
          className="border border-border bg-white rounded-md px-4 py-2 text-sm font-bold text-text"
        >
          导出比价表
        </button>
      </div>

      {error && <p className="text-sm text-danger m-0">{error}</p>}

      {loading ? (
        <p className="text-sm text-muted">加载中…</p>
      ) : !po ? (
        <p className="text-sm text-muted">采购单不存在。</p>
      ) : (
        <>
          {/* 头部状态 */}
          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-panel p-4">
            <div className="grid gap-1">
              <h3 className="text-lg font-bold text-text m-0">{po.title}</h3>
              <p className="text-xs text-muted m-0">
                共 {po.items_json?.length ?? 0} 个品项 · {quotes.length} 家报价
                {po.selected_quote_id ? ` · 中标报价#${po.selected_quote_id}` : ""}
              </p>
            </div>
            <TaskStatusBadge status={po.status} label={PURCHASE_STATUS_LABEL[po.status] ?? po.status} />
          </div>

          {/* 品项清单 */}
          <Section title="一、采购品项">
            <table className="w-full text-sm">
              <thead className="bg-panel-soft text-muted">
                <tr>
                  <th className="text-left px-3 py-2 font-bold">品名</th>
                  <th className="text-left px-3 py-2 font-bold">规格</th>
                  <th className="text-right px-3 py-2 font-bold">数量</th>
                  <th className="text-left px-3 py-2 font-bold">单位</th>
                </tr>
              </thead>
              <tbody>
                {(po.items_json ?? []).map((it, i) => (
                  <tr key={i} className="border-t border-border">
                    <td className="px-3 py-2 text-text font-bold">{it.name}</td>
                    <td className="px-3 py-2 text-muted">{it.spec || "—"}</td>
                    <td className="px-3 py-2 text-right text-muted">{it.qty}</td>
                    <td className="px-3 py-2 text-muted">{it.unit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>

          {/* 询价函 */}
          <Section title="二、AI 询价函">
            <div className="flex gap-2 mb-2">
              <button
                onClick={() => run(() => api.genInquiryLetter(id), "已生成询价函")}
                disabled={busy || (po.items_json?.length ?? 0) === 0}
                className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
              >
                {po.inquiry_letter ? "重新生成" : "生成询价函"}
              </button>
              {po.inquiry_letter && (
                <button
                  onClick={copyLetter}
                  className="border border-border bg-white rounded-md px-4 py-2 text-sm font-bold text-text"
                >
                  复制（发微信/电邮）
                </button>
              )}
            </div>
            {po.inquiry_letter ? (
              <textarea readOnly value={po.inquiry_letter} className="input min-h-[160px] font-mono text-xs" />
            ) : (
              <p className="text-sm text-muted">点击「生成询价函」，AI 会按品项清单起草正式询价函，复制后发出给供应商。</p>
            )}
          </Section>

          {/* 报价录入 */}
          <Section title="三、供应商报价（需 ≥2 家比价）">
            <QuoteEntry
              purchaseId={id}
              suppliers={suppliers}
              disabled={po.status !== "draft" && po.status !== "rejected"}
              onAdded={() => load()}
              setError={setError}
            />
            <div className="mt-3 border border-border rounded-lg overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-panel-soft text-muted">
                  <tr>
                    <th className="text-left px-3 py-2 font-bold">供应商</th>
                    <th className="text-right px-3 py-2 font-bold">总价</th>
                    <th className="text-right px-3 py-2 font-bold">供货周期</th>
                    <th className="text-left px-3 py-2 font-bold">录入方式</th>
                    <th className="text-left px-3 py-2 font-bold">备注</th>
                    <th className="text-right px-3 py-2 font-bold">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {quotes.map((q) => (
                    <tr key={q.id} className={`border-t border-border ${po.selected_quote_id === q.id ? "bg-good/5" : ""}`}>
                      <td className="px-3 py-2 font-bold text-text">
                        {q.supplier_name}
                        {po.selected_quote_id === q.id && (
                          <span className="ml-2 text-xs text-good font-bold">★ 中标</span>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right text-text">{fmtMoney(q.total_price)}</td>
                      <td className="px-3 py-2 text-right text-muted">{q.delivery_days != null ? `${q.delivery_days}天` : "未報"}</td>
                      <td className="px-3 py-2 text-muted">
                        <TaskStatusBadge
                          status={q.entry_mode === "ai" ? "in_review" : "draft"}
                          label={q.entry_mode === "ai" ? "AI提取" : "手动"}
                        />
                      </td>
                      <td className="px-3 py-2 text-muted">{q.note || "—"}</td>
                      <td className="px-3 py-2 text-right">
                        <div className="flex justify-end gap-2">
                          {po.selected_quote_id !== q.id && (
                            <button
                              onClick={() => selectWinning(q.id)}
                              disabled={busy}
                              className="text-xs text-good font-bold border border-good rounded px-2 py-1 hover:bg-good hover:text-white disabled:opacity-40"
                            >
                              选为中标
                            </button>
                          )}
                          <button
                            onClick={() => deleteQuote(q.id)}
                            disabled={busy || (po.status !== "draft" && po.status !== "rejected")}
                            className="text-xs text-danger font-bold border border-danger rounded px-2 py-1 hover:bg-danger hover:text-white disabled:opacity-40"
                          >
                            删除
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {quotes.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-3 py-6 text-center text-muted">
                        暂无报价，请在上方录入或 AI 提取（至少 2 家后可比价与提交审批）。
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </Section>

          {/* AI 比价推荐 */}
          <Section title="四、AI 比价推荐">
            <div className="flex items-center gap-2 mb-2">
              <button
                onClick={() => run(() => api.recommendPurchase(id), "已生成比价推荐")}
                disabled={busy || !canSubmit}
                className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
              >
                生成比价推荐
              </button>
              {!canSubmit && <span className="text-xs text-muted">需至少 2 家报价</span>}
            </div>
            {po.recommend_json && (
              <div className="rounded-md border border-border bg-panel-soft p-3 text-sm">
                <p className="m-0">
                  <strong>推荐报价#：</strong>
                  {String((po.recommend_json as any).recommend_quote_id ?? "—")}
                </p>
                <p className="m-0 mt-1">
                  <strong>理由：</strong>
                  {String((po.recommend_json as any).reason ?? "—")}
                </p>
                <p className="m-0 mt-1">
                  <strong>摘要：</strong>
                  {String((po.recommend_json as any).summary ?? "—")}
                </p>
                <p className="text-xs text-muted m-0 mt-2">（仅供参考，最终以审批为准）</p>
              </div>
            )}
          </Section>

          {/* 状态机操作 */}
          <Section title="五、审批与下单">
            <div className="flex flex-wrap gap-2">
              {(po.status === "draft" || po.status === "rejected") && (
                <button
                  onClick={() => doStatus("submit")}
                  disabled={busy || !canSubmit}
                  className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
                >
                  提交审批
                </button>
              )}
              {po.status === "in_review" && (
                <>
                  <button
                    onClick={() => doStatus("approve")}
                    disabled={busy}
                    className="bg-good text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
                  >
                    批准
                  </button>
                  <button
                    onClick={() => doStatus("reject")}
                    disabled={busy}
                    className="bg-danger text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
                  >
                    驳回
                  </button>
                </>
              )}
              {po.status === "approved" && (
                <button
                  onClick={() => doStatus("order", { quote_id: po.selected_quote_id ?? undefined })}
                  disabled={busy || !po.selected_quote_id}
                  className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
                >
                  下单（选定中标后）
                </button>
              )}
              {po.status === "ordered" && (
                <button
                  onClick={() => doStatus("receive")}
                  disabled={busy}
                  className="bg-info text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-50"
                >
                  标记收货
                </button>
              )}
              {(po.status === "draft" || po.status === "rejected") && (
                <button
                  onClick={async () => {
                    if (confirm(`确定删除采购单「${po.title}」？`)) {
                      await run(() => api.deletePurchase(id));
                      router.push("/dashboard/steven/purchases");
                    }
                  }}
                  disabled={busy}
                  className="text-danger border border-danger rounded-md px-4 py-2 text-sm font-bold hover:bg-danger hover:text-white disabled:opacity-40"
                >
                  删除采购单
                </button>
              )}
            </div>
            {po.status === "approved" && !po.selected_quote_id && (
              <p className="text-xs text-warning m-0 mt-2">提示：下单前请先在上方「选为中标」指定一家供应商报价。</p>
            )}
          </Section>
        </>
      )}

      <ToastHost />
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="border border-border rounded-lg bg-panel p-4">
      <h4 className="text-base font-bold text-text m-0 mb-3">{title}</h4>
      {children}
    </div>
  );
}

function QuoteEntry({
  purchaseId,
  suppliers,
  disabled,
  onAdded,
  setError,
}: {
  purchaseId: number;
  suppliers: Supplier[];
  disabled: boolean;
  onAdded: () => void;
  setError: (m: string) => void;
}) {
  const [mode, setMode] = useState<"manual" | "ai">("manual");
  const [supplierId, setSupplierId] = useState<number | "">("");
  const [totalPrice, setTotalPrice] = useState("");
  const [deliveryDays, setDeliveryDays] = useState("");
  const [note, setNote] = useState("");
  const [rawText, setRawText] = useState("");
  const [extracted, setExtracted] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);

  async function addQuote(body: Record<string, unknown>) {
    if (supplierId === "") {
      setError("请先选择供应商");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.addQuote(purchaseId, { supplier_id: Number(supplierId), ...body });
      toast("已录入报价");
      setTotalPrice("");
      setDeliveryDays("");
      setNote("");
      setRawText("");
      setExtracted(null);
      onAdded();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "录入失败");
    } finally {
      setBusy(false);
    }
  }

  async function doExtract() {
    if (!rawText.trim()) {
      setError("请粘贴供应商报价原文");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await api.extractQuote<{ extracted: Record<string, unknown> }>(purchaseId, { raw_text: rawText });
      setExtracted(res.extracted);
      // 预填便于确认
      setTotalPrice(String(parseNum(res.extracted?.total_price) ?? ""));
      setDeliveryDays(String(parseNum(res.extracted?.delivery_days) ?? ""));
      setNote(String(res.extracted?.note ?? ""));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "提取失败");
    } finally {
      setBusy(false);
    }
  }

  if (disabled) {
    return <p className="text-sm text-muted">当前状态不可录入报价（仅草稿/已驳回可录入）。</p>;
  }

  return (
    <div className="grid gap-3">
      <div className="flex gap-2">
        <button
          onClick={() => setMode("manual")}
          className={`rounded-md px-3 py-1 text-sm font-bold ${mode === "manual" ? "bg-brand text-white" : "border border-border text-text"}`}
        >
          手动录入
        </button>
        <button
          onClick={() => setMode("ai")}
          className={`rounded-md px-3 py-1 text-sm font-bold ${mode === "ai" ? "bg-brand text-white" : "border border-border text-text"}`}
        >
          AI 提取（粘贴原文）
        </button>
      </div>

      <div className="grid gap-1">
        <label className="text-sm font-bold text-text">供应商 *</label>
        <select className="input" value={supplierId} onChange={(e) => setSupplierId(Number(e.target.value))} disabled={suppliers.length === 0}>
          <option value="">— 选择供应商 —</option>
          {suppliers.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        {suppliers.length === 0 && (
          <span className="text-xs text-warning">供应商库为空，请先到「供应商」页添加。</span>
        )}
      </div>

      {mode === "manual" ? (
        <div className="grid grid-cols-2 gap-3">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">总价(HK$)</label>
            <input className="input" type="number" value={totalPrice} onChange={(e) => setTotalPrice(e.target.value)} />
          </div>
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">供货周期(天)</label>
            <input className="input" type="number" value={deliveryDays} onChange={(e) => setDeliveryDays(e.target.value)} />
          </div>
          <div className="grid gap-1 col-span-2">
            <label className="text-sm font-bold text-text">备注</label>
            <input className="input" value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <button
            onClick={() =>
              addQuote({
                total_price: totalPrice,
                delivery_days: deliveryDays,
                note,
                items: [],
                entry_mode: "manual",
                raw_text: "",
              })
            }
            disabled={busy}
            className="col-span-2 bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60"
          >
            录入报价
          </button>
        </div>
      ) : (
        <div className="grid gap-3">
          <div className="grid gap-1">
            <label className="text-sm font-bold text-text">粘贴供应商报价原文（微信/电邮）</label>
            <textarea
              className="input min-h-[120px]"
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="例：本公司就贵校清洁用品报价如下：洗手液 HK$100/瓶……"
            />
          </div>
          <div className="flex gap-2">
            <button onClick={doExtract} disabled={busy} className="bg-brand text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60">
              AI 提取字段
            </button>
            {extracted && (
              <button
                onClick={() =>
                  addQuote({
                    total_price: totalPrice,
                    delivery_days: deliveryDays,
                    note,
                    items: extracted.items ?? [],
                    entry_mode: "ai",
                    raw_text: rawText,
                  })
                }
                disabled={busy}
                className="bg-good text-white rounded-md px-4 py-2 text-sm font-bold disabled:opacity-60"
              >
                确认录入（AI提取）
              </button>
            )}
          </div>
          {extracted && (
            <div className="rounded-md border border-border bg-panel-soft p-3 text-xs">
              <p className="m-0"><strong>提取结果（请核对后确认）：</strong></p>
              <p className="m-0">总价：{String(extracted.total_price ?? "—")}</p>
              <p className="m-0">供货周期：{String(extracted.delivery_days ?? "—")}</p>
              <p className="m-0">备注：{String(extracted.note ?? "—")}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
