// Steven 子系统前端共享 API 客户端
// 约定：后端统一响应包络 { data, pagination, request_id }；鉴权令牌存于 localStorage.steven_token

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000/api/v1";

const TOKEN_KEY = "steven_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(t: string) {
  localStorage.setItem(TOKEN_KEY, t);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

interface Envelope<T> {
  data: T;
  pagination?: { page: number; page_size: number; total: number };
  request_id?: string;
}

async function request<T>(
  method: string,
  path: string,
  opts: {
    body?: unknown;
    isForm?: boolean;
    raw?: boolean;
  } = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let payload: BodyInit | undefined;
  if (opts.body !== undefined) {
    if (opts.isForm) {
      payload = opts.body as FormData;
    } else {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(opts.body);
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: payload,
  });

  if (opts.raw) {
    if (!res.ok) {
      throw new ApiError(res.status, `请求失败 ${res.status}`);
    }
    return (await res.blob()) as unknown as T;
  }

  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      (json as any)?.error?.message ??
      (json as any)?.detail ??
      (json as any)?.message ??
      `请求失败 ${res.status}`;
    throw new ApiError(res.status, String(msg), json);
  }

  // 后端包络：列表在 data，分页在 pagination
  const env = json as Envelope<T>;
  return env.data;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) =>
    request<T>("POST", path, { body }),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>("PATCH", path, { body }),
  delete: <T>(path: string) => request<T>("DELETE", path),
  // 文件上传（multipart）
  upload: <T>(path: string, form: FormData) =>
    request<T>("POST", path, { body: form, isForm: true }),
  // 二进制下载（返回 Blob）
  download: (path: string, body?: unknown) =>
    request<Blob>("POST", path, { body, raw: true }),
  // 按语言提交审核 / 审批
  submit: <T>(id: number, language: string) =>
    request<T>("POST", `/steven/tenders/${id}/submit`, { body: { language } }),
  approve: <T>(id: number, language: string) =>
    request<T>("POST", `/steven/tenders/${id}/approve`, { body: { language } }),
  // 按语言批量导出 ZIP（language: "zh" | "en" | "" 两者）
  exportTender: <T>(
    id: number,
    body: { formats: string[]; language?: string }
  ) => request<T>("POST", `/steven/tenders/${id}/export`, { body }),
  // 生成中文草稿（标书级）
  generate: <T>(id: number) =>
    request<T>("POST", `/steven/tenders/${id}/generate`),
  // 保存某语言草稿文本
  updateDraft: <T>(
    vid: number,
    body: { language: string; draft_id?: number | null; content: string }
  ) => request<T>("PUT", `/steven/versions/${vid}`, { body }),
  // 生成/覆盖英文草稿：mode=new 新建并存；overwrite 覆盖指定 draft_id（缺省激活份）
  translateVersion: <T>(vid: number, mode: "new" | "overwrite", draftId?: number) =>
    request<T>(
      "POST",
      `/steven/versions/${vid}/translate?mode=${mode}${draftId != null ? `&draft_id=${draftId}` : ""}`
    ),
  // 单版本 AI 中英一致性校对
  reviewVersion: <T>(vid: number) =>
    request<T>("POST", `/steven/versions/${vid}/review`),
  // 将指定英文草稿设为当前（激活）
  setActive: <T>(vid: number, draftId: number) =>
    request<T>("POST", `/steven/versions/${vid}/activate?draft_id=${draftId}`),
  // 按勾选批量导出（点开即用 / 交上级书面审核）
  exportSelected: (
    id: number,
    body: {
      items: Array<{ vid: number; language: string; draft_id?: number | null }>;
      formats: string[];
    }
  ) => request<Blob>("POST", `/steven/tenders/${id}/export-selected`, { body, raw: true }),
  // 下载某版本的单语言 Word（点开即用 Word 编辑）；英文可指定 draft_id
  downloadDocx: (id: number, vid: number, language: string, draftId?: number) =>
    request<Blob>(
      "GET",
      `/steven/tenders/${id}/versions/${vid}/docx?language=${language}${draftId != null ? `&draft_id=${draftId}` : ""}`,
      { raw: true }
    ),
  // 删除某语言草稿：language=zh 清空中文；en 删除指定 draft_id（§9.3 后端写审计）
  deleteDraft: <T>(vid: number, opts: { language: string; draft_id?: number | null }) =>
    request<T>(
      "DELETE",
      `/steven/versions/${vid}?language=${opts.language}${opts.draft_id != null ? `&draft_id=${opts.draft_id}` : ""}`
    ),
  // 删除供应商（§9.3 后端写审计）
  deleteSupplier: <T>(id: number) => request<T>("DELETE", `/steven/suppliers/${id}`),
  // 采购需求登记（校长/上级通知入口，方案 A）
  listRequests: <T>() => request<T>("GET", `/steven/requests`),
  createRequest: <T>(body: unknown) => request<T>("POST", `/steven/requests`, { body }),
  updateRequest: <T>(id: number, body: unknown) =>
    request<T>("PATCH", `/steven/requests/${id}`, { body }),
  deleteRequest: <T>(id: number) => request<T>("DELETE", `/steven/requests/${id}`),
  // 从需求一键生成标书（自动带入关键信息并关联需求）
  createTenderFromRequest: <T>(id: number) =>
    request<T>("POST", `/steven/requests/${id}/create-tender`),

  // ---------------- MVP-3 消耗品库存 ----------------
  listStockItems: <T>() => request<T>("GET", `/steven/stock-items`),
  createStockItem: <T>(body: unknown) => request<T>("POST", `/steven/stock-items`, { body }),
  updateStockItem: <T>(id: number, body: unknown) =>
    request<T>("PATCH", `/steven/stock-items/${id}`, { body }),
  deleteStockItem: <T>(id: number) => request<T>("DELETE", `/steven/stock-items/${id}`),
  addStockRecord: <T>(id: number, body: unknown) =>
    request<T>("POST", `/steven/stock-items/${id}/records`, { body }),
  listStockRecords: <T>(id: number) =>
    request<T>("GET", `/steven/stock-items/${id}/records`),
  stockToPurchase: <T>(body: unknown) => request<T>("POST", `/steven/stock/create-purchase`, { body }),
  exportStock: () => request<Blob>("POST", `/steven/stock/export`, { raw: true }),

  // ---------------- MVP-2 采购比价 ----------------
  listPurchases: <T>() => request<T>("GET", `/steven/purchases`),
  createPurchase: <T>(body: unknown) => request<T>("POST", `/steven/purchases`, { body }),
  getPurchase: <T>(id: number) => request<T>("GET", `/steven/purchases/${id}`),
  updatePurchase: <T>(id: number, body: unknown) =>
    request<T>("PATCH", `/steven/purchases/${id}`, { body }),
  deletePurchase: <T>(id: number) => request<T>("DELETE", `/steven/purchases/${id}`),
  genInquiryLetter: <T>(id: number) =>
    request<T>("POST", `/steven/purchases/${id}/inquiry-letter`),
  extractQuote: <T>(id: number, body: unknown) =>
    request<T>("POST", `/steven/purchases/${id}/extract-quote`, { body }),
  addQuote: <T>(id: number, body: unknown) =>
    request<T>("POST", `/steven/purchases/${id}/quotes`, { body }),
  deleteQuote: <T>(id: number, qid: number) =>
    request<T>("DELETE", `/steven/purchases/${id}/quotes/${qid}`),
  recommendPurchase: <T>(id: number) =>
    request<T>("POST", `/steven/purchases/${id}/recommend`),
  changePurchaseStatus: <T>(id: number, body: unknown) =>
    request<T>("POST", `/steven/purchases/${id}/status`, { body }),
  exportPurchase: (id: number) =>
    request<Blob>("POST", `/steven/purchases/${id}/export`, { raw: true }),
  supplierQuotes: <T>(sid: number) =>
    request<T>("GET", `/steven/suppliers/${sid}/quotes`),
  // 工作台看板聚合数据
  getDashboardSummary: <T>() => request<T>("GET", `/steven/dashboard/summary`),
};

// 列表端点：返回 { items, pagination }
async function requestList<T>(path: string): Promise<Paged<T>> {
  const token = getToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, { method: "GET", headers });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      (json as any)?.error?.message ??
      (json as any)?.detail ??
      (json as any)?.message ??
      `請求失敗 ${res.status}`;
    throw new ApiError(res.status, String(msg), json);
  }
  return {
    items: (json as any).data ?? [],
    pagination: (json as any).pagination ?? {
      page: 1,
      page_size: (json as any).data?.length ?? 0,
      total: (json as any).data?.length ?? 0,
    },
  };
}

export const apiList = {
  get: <T>(path: string) => requestList<T>(path),
};

// ---------------- 类型（对齐后端 schemas）----------------

export interface SchoolProfile {
  id: number;
  name: string;
  address: string;
  contact: string;
}

export interface TenderTemplate {
  id: number;
  name: string;
  category: string;
  tags: string[];
  description: string;
  content: string;
  file_id: number | null;
  word_file_id: number | null;
  is_default: boolean;
}

export interface Supplier {
  id: number;
  name: string;
  contact: string;
  category: string;
  address: string;
  remark: string;
}

export interface ProcurementRequest {
  id: number;
  title: string;
  source: string; // 校長通知/上級通知/手動錄入
  source_detail: string;
  requested_by: string;
  notify_date: string;
  budget_estimate: string;
  urgency: string; // 普通/緊急
  spec: string;
  category: string;
  tender_id: number | null;
  status: string; // pending/in_review/completed/rejected
  created_at: string | null;
  created_by: number | null;
  updated_by: number | null;
}

export interface EnDraft {
  id: number;
  text: string;
  created_at: string;
  review?: {
    issues?: Array<{
      location?: string;
      zh?: string;
      en?: string;
      problem?: string;
      suggestion?: string;
    }>;
    [k: string]: unknown;
  } | null;
  is_active?: boolean;
}

export interface TenderVersion {
  id: number;
  tender_id: number;
  supplier_id: number;
  supplier_name: string;
  zh_draft: string;
  en_version: string;
  en_drafts: EnDraft[];
  review_report: Record<string, unknown> | null;
  zh_status: string;
  en_status: string;
  updated_at: string | null;
}

export type Lang = "zh" | "en";

export interface Tender {
  id: number;
  title: string;
  category: string;
  template_id: number | null;
  location: string;
  tender_time: string | null;
  budget: string;
  spec: string;
  status: string;
  supplier_ids: number[];
  created_at: string | null;
}

export interface Paged<T> {
  items: T[];
  pagination: { page: number; page_size: number; total: number };
}

export const TENDER_STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  in_review: "審核中",
  approved: "已審批",
  rejected: "已駁回",
  published: "已發布",
};

export const REQUEST_STATUS_LABEL: Record<string, string> = {
  pending: "待完成",
  in_review: "待審核",
  completed: "已完成",
  rejected: "已駁回",
};

export function canEditTender(status: string): boolean {
  return status === "draft" || status === "rejected";
}

export const VERSION_STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  generated: "已生成",
  translated: "已翻譯",
  in_review: "審核中",
  approved: "已審批",
};

export const LANG_STATUS_LABEL: Record<string, string> = {
  zh: "中文",
  en: "英文",
};

// ---------------- MVP-3 消耗品库存类型 ----------------
export interface StockItem {
  id: number;
  name: string;
  category: string;
  unit: string;
  current_qty: number;
  threshold: number;
  monthly_usage: number;
  note: string;
  created_by: number | null;
  updated_by: number | null;
  usage_est: number;
  suggest_qty: number;
  is_low: boolean;
}

export interface StockRecord {
  id: number;
  item_id: number;
  record_type: string; // check/in/out
  qty: number;
  delta: number;
  note: string;
  created_at: string | null;
}

export const STOCK_RECORD_LABEL: Record<string, string> = {
  check: "盘点",
  in: "入库",
  out: "领用",
};

// ---------------- MVP-2 采购比价类型 ----------------
export interface PurchaseItem {
  name: string;
  spec: string;
  qty: number;
  unit: string;
}

export interface PurchaseQuote {
  id: number;
  purchase_id: number;
  supplier_id: number;
  supplier_name: string;
  total_price: number | null;
  delivery_days: number | null;
  items_json: PurchaseItem[];
  note: string;
  entry_mode: string; // manual/ai
  raw_text: string;
  created_by: number | null;
  updated_by: number | null;
}

export interface PurchaseOrder {
  id: number;
  title: string;
  items_json: PurchaseItem[];
  status: string; // draft/in_review/approved/rejected/ordered/received
  inquiry_letter: string;
  recommend_json: Record<string, unknown> | null;
  selected_quote_id: number | null;
  note: string;
  quote_count?: number;
  quotes?: PurchaseQuote[];
  created_by: number | null;
  updated_by: number | null;
}

export const PURCHASE_STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  in_review: "比价審核中",
  approved: "已批准",
  rejected: "已駁回",
  ordered: "已下單",
  received: "已收貨",
};

// ---------------- 工作台看板类型 ----------------
export interface LowStockItem {
  id: number;
  name: string;
  category: string;
  unit: string;
  current_qty: number;
  threshold: number;
  monthly_usage: number;
  suggest_qty: number;
}

export interface RecentTender {
  id: number;
  title: string;
  status: string;
  category: string;
  updated_at: string | null;
}

export interface DashboardSummary {
  counts: {
    tenders: number;
    suppliers: number;
    templates: number;
    stock_items: number;
    stock_low: number;
    purchases: number;
    quotes: number;
    requests: number;
  };
  tenders_by_status: Record<string, number>;
  purchases_by_status: Record<string, number>;
  requests_by_status: Record<string, number>;
  low_stock: LowStockItem[];
  recent_tenders: RecentTender[];
}

