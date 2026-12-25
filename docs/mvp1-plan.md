# MVP-1 招标标书生成 — 实施方案

> 范围：仅做 MVP-1（招标标书生成）。库存(MVP-2)、采购比价(MVP-3) 放后面。
> 标书性质：招标标书（Invitation to Tender），非采购报价单。

## 1. 领域模型（新增，隔离在 steven 模块，不改动 Phase A 底座）

| 模型 | 字段要点 | 说明 |
|------|----------|------|
| `SchoolProfile` | name, address(地点), contact, updated_at | 默认地点来源；首次 seed 培英中学地址 |
| `TenderTemplate` | name, category, tags[], file_ref(上传范本), description, content, owner_id | 范本库，支持上传范本文件 |
| `Supplier` | name, contact, category, remark | 供应商；支持 Excel 导入 |
| `Tender` | title, category, template_id, location, tender_time, budget, spec, status, owner_id | 招标标书主记录 |
| `TenderSupplier` | tender_id, supplier_id | 选中的供应商（用于批量生成版本） |
| `TenderVersion` | tender_id, supplier_id, zh_draft, en_version, review_report, status | 每个供应商版本的草稿/译文/校对 |

状态机：`draft → in_review → approved → published`

## 2. 范本库匹配逻辑（确定性，默认不调 LLM）

1. 精确类别命中：`标书.category == 范本.category` → 候选集。
2. 标签重合度排序：候选集内按 `范本.tags ∩ 标书关键词` 计数降序取 Top1。
3. 兜底：无精确命中则全局按 tags 重合度排序取 Top1；仍无则回退通用范本。
4. 人工可覆盖：匹配结果仅为预选，创建时可手动改选。
5. 可选 AI 辅助匹配（调一次 LLM 分类），默认关闭。

## 3. 中英词典与校对

- 内置 `zh_en_glossary.json`（首期 ~120 条），来源：
  - FIDIC 2017 红/黄皮书标准合同术语英译
  - 世界银行《Procurement Regulations for IPF Borrowers》招标采购术语
  - 《中华人民共和国招标投标法》及实施条例官方英译
- 示例术语：招标=Invitation to Tender (ITT)；招标人=Employer/Tenderer；投标人=Bidder/Tenderer；
  评标=Evaluation of Tenders；中标=Award of Contract；中标通知书=Letter of Acceptance；
  履约保证金=Performance Security；投标保证金=Tender Security；工程量清单=Bill of Quantities (BoQ)；
  工期=Time for Completion；缺陷责任期=Defects Notification Period (DNP)；索赔=Claim；变更=Variation；
  暂列金额=Provisional Sum；技术规范=Specification；开工令=Notice to Commence；竣工=Completion；
  验收=Taking-Over；货物=Goods；服务=Services；工程=Works；承包商=Contractor；供应商=Supplier。
- 校对逻辑：中文草稿抽术语→术语映射表；英文版逐条核对词典推荐译法，标记偏差；可选调一次 LLM 整体润色。

## 4. LLM 接入（省点用）

- `llm_service` 抽象：`MockLLM`（默认，模板生成，零成本）+ `RealLLM`（接 ak/sk 网关）。
- 缓存：每次调用前按 `(场景key + 输入hash)` 查 `ai_jobs`，命中直接返回。
- 调用时机：生成中文草稿 1 次 / 翻译英文 1 次 / AI 校对 1 次（各步独立缓存）。
- ak/sk 仅存后端 `.env`，不进前端、不入库。

## 5. 输入 / 时间地点 / 供应商

- 时间：默认本地当前时间（`datetime.now()`），可改。
- 地点：默认 `SchoolProfile.address`，可改。
- 供应商：从 `Supplier` 表（Excel 导入）多选；支持上传 Excel 批量导入供应商。

## 6. 审批流 + 审计

- `draft → in_review → approved → published`。
- 提交审批记录 audit；审批人角色（演示用第二个种子用户 `approver`）。
- 各动作（生成/校对/审批/导出）写审计日志。

## 7. 批量导出打印

- 审核通过(approved)后，对每个选中供应商生成该供应商版本的招标标书：
  中文版 +（可选）英文版。
- 导出 Word（python-docx）和/或 PDF（reportlab / docx→pdf）。
- 批量：一次导出所有选中供应商（每供应商一文件或合并）；浏览器可打印 PDF。

## 8. 实现顺序

1. SchoolProfile + seed（默认地点）
2. 范本库（上传范本 + 元数据 + 列表 + 匹配 API）
3. 供应商管理（Excel 导入 + 列表选择）
4. 标书 CRUD + 范本匹配 + 草稿生成（mock/real）
5. 中英翻译 + 词典校对
6. 审批流 + 审计
7. 批量导出（docx/pdf）
8. 前端页面（标书列表/编辑/审批/导出）
9. LLM 真实接入（endpoint 确认后切换）

## 9. 待确认

- LLM 网关 endpoint（ak/sk 对应服务与调用方式）
- 导出格式偏好（docx / pdf / 两者）
- 范本匹配是否只需规则匹配（省点用）还是也要 AI 辅助

## 10. 实施状态（2026-07-23）

上述「待确认」均已确认并落地：

- **LLM endpoint**：TokenHub OpenAI 兼容 `https://tokenhub.tencentmaas.com/v1/chat/completions`，
  `Authorization: Bearer sk-...`，模型 `kimi-k2.7-code`。**仅用 sk**（ak 在本 OpenAI 兼容端点不需要）。
  该模型仅允许 `temperature=1`，MVP-1 调用统一用默认 1.0。密钥存于 `apps/api/.env`（已 gitignore）。
- **导出格式**：docx + pdf 两者皆导出，打包为 ZIP。
- **范本匹配**：按用户决定，**暂不做**自动匹配与 LLM 分类；seed 4 个默认范本 + 人工在创建标书时选择范本。
- 后端 16 项 pytest 全绿、真实 HTTP 冒烟全绿（含 Excel 导入、范本上传、生成/翻译/校对/审批/导出）。
- 前端 9 条路由 `next build` 通过；页面：标书列表/新建、标书详情、范本库、供应商、学校信息。
