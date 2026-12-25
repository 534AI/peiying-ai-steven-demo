# 培英 AI 行政平台 · Steven 子系统（steven2.0）

校务处行政文员（Steven）工作台：标书生成、采购比价、消耗品库存、采购需求与邮寄核对的统一后台。

> **项目一句话**：面向中国香港培英中学教学管理 AI 数智化调研中校务处行政文员的 3 项核心痛点（标书 / 采购 / 库存），独立从 0 到 1 实现的全栈 Web 系统；AI 辅助编码 + 人工业务规则与验收兜底，支持一键启动、在新 Windows 机器双击即用。

**核心能力**

| 模块 | 功能 |
|----|----|
| 标书管理 | 范本库（多格式转 docx）、供应商 Excel 导入、中英草稿生成与术语校对、审批流、批量导出 docx+pdf ZIP 与《邮寄核对清单》 |
| 采购比价 | 库存出入库与低库存预警一键生成采购单、AI 询价函 / 报价提取 / 比价推荐、审批状态机、Excel 导出 |
| 采购需求 | 校长 / 上级通知登记，与标书状态自动联动 |
| 工作台看板 | 统计卡片、状态分布、库存预警、最近标书 |

**快速体验**：双击 `launch.bat`（或 `python launch.py`），首次自动建 `.venv`、装依赖、建 `.env`、`npm install`、`next build`；启动后访问 `http://localhost:3100`，演示账号 `steven / steven123`。AI 默认 `mock` 模式零成本跑通全流程；在 `apps/api/.env` 配置 `LLM_MODE=real` + `LLM_API_KEY=sk-...` 即切换真实模型（默认 `kimi-k2.8-preview`，已实测 TokenHub OpenAI 兼容端点）。

---

## 架构

前后端分离，按 design.md 落地：

| 层 | 技术 | 目录 |
|----|------|------|
| 前端 | Next.js (App Router) + TypeScript + Tailwind | `apps/web` |
| 后端 | FastAPI + SQLAlchemy + Pydantic | `apps/api` |
| 数据库 | PostgreSQL 16（生产）；开发/测试期用 SQLite（`dev.db`） | `infra/docker-compose.yml` |

- API 前缀：`/api/v1`；Steven 模块挂 `/api/v1/steven/...`
- 统一响应包络：`{ "data": ..., "meta": ... }`（无 `code` 字段，见 design.md §7.2）
- 权限：`require_permission(...)` 装饰器；审计：`write_audit(...)`（导出 / 删除 / AI 结果必须写审计，见 §9.3）
- AI 调用统一走 `app/modules/ai/llm_service`：`MockLLM`（默认，零成本）+ `RealLLM`（TokenHub OpenAI 兼容端点，Bearer `sk` 鉴权，默认模型 `kimi-k2.8-preview`），带 `ai_jobs` 输入哈希缓存省点用
- 设计 token：主色 `#23675F`、侧栏 `#102a2f`、背景 `#F6F7F9`（对齐 design.md §6.3）

端口约定：**后端 8100 / 前端 3100**（README 旧版写的 8000/3000 已废弃）。

---

## 目录结构

```
steven2.0/
├── infra/
│   └── docker-compose.yml        # PostgreSQL 16 容器（生产）
├── apps/
│   ├── api/                      # FastAPI 后端
│   │   ├── app/
│   │   │   ├── core/             # config / db / security / permissions / logging
│   │   │   ├── common/          # 统一返回/错误信封、分页
│   │   │   └── modules/
│   │   │       ├── accounts/    # 用户、角色、JWT 登录、seed steven
│   │   │       ├── audit/       # 审计日志表 + write_audit + 查询路由
│   │   │       ├── files/       # 文件上传 + files 表
│   │   │       ├── ai/          # ai_jobs 表 + 通用 llm_service（Mock/Real）
│   │   │       └── steven/      # 标书/采购/库存/需求/范本：模型/路由/服务/导出/术语库
│   │   ├── uploads/             # template_sources(原始) + template_word(统一docx)
│   │   ├── requirements.txt
│   │   └── .env / .env.example
│   └── web/                      # Next.js 前端
│       ├── app/dashboard/steven/ # 登录 + 各模块页面
│       └── .env.local.example
├── launch.py / launch.bat / start.ps1   # 一键启动器（见下）
├── verify_e2e.py                # 三模块（A/B/C）端到端验证
├── verify_mvp23.py              # MVP-2 采购比价 + MVP-3 库存 端到端验证
└── docs/                        # 设计基线 / 计划
```

---

## 快速启动（推荐：一键启动器）

> **全新环境也能直接跑**：把本项目解压到任意一台装了 Python 3.10+ 和 Node.js 18+ 的机器，双击 `launch.bat` 即可。`launch.py` 会自动完成以下全部步骤，无需你手动装任何东西（首次需联网拉依赖）：
> 1. 缺后端依赖 → 自动建 `.venv` 并 `pip install -r requirements.txt`（联网；若 `psycopg2` 编译失败会自动排除，本地用 SQLite 不受影响）
> 2. 缺 `.env` → 自动从 `.env.example` 复制并把 `DATABASE_URL` 设为 SQLite
> 3. 缺前端依赖 → 自动 `npm install`
> 4. 缺生产构建 → 自动 `next build`
> 5. 用**独立进程**拉起后端(uvicorn) + 前端(next start)，自动开浏览器
>
> 依赖的 Python/Node 解析优先级：`STEVEN_PYTHON`/`STEVEN_NODE` 环境变量 → 项目自带 `.venv` → 内置路径 → PATH 命令 → 当前解释器。会自动避开其他工具（如 hermes）自带的、没装本项目依赖的 venv。

直接双击 `launch.bat`，或在项目根目录执行：

```bash
python launch.py            # 全自动：装依赖 → 建配置 → 构建 → 起前后端 + 自动开浏览器
python launch.py --check    # 仅做环境自检（不启动、不安装）
python launch.py --nobrowser# 不自动开浏览器
python launch.py --clean    # 启动前清 .next 缓存，强制重建
```

`launch.py` 做的事：装 safe-delete 放行守卫 → 自动补齐后端 venv / `.env` / 前端依赖 → 缺生产构建时自动 `next build` → 用**独立进程**（`CREATE_NO_WINDOW`）拉起后端(uvicorn)与前端(next start) → 自动开浏览器。端口被占用则复用现有服务，可重复运行。

**为什么需要 `start.ps1`**：沙箱/会话在命令回合之间会回收普通后台进程，导致"网页用着用着掉线（ERR_CONNECTION_REFUSED）"。`start.ps1` 用 `Start-Process` 把 `launch.py` 拉成完全独立进程树，关掉窗口、跨会话都存活。用法：

```powershell
.\start.ps1
```

启动后访问 **http://localhost:3100**，演示账号 **steven / steven123**。

---

## 手动启动（开发调试）

> 仅当不用一键启动器时。注意 Windows + Next 14.2 的 `next dev` 已知崩溃（打开草稿页报 `Invariant: Missing ActionQueueContext`），**前端一律用生产模式**（`next build` + `next start`）。

后端：
```bash
cd apps/api
DATABASE_URL="sqlite:///./dev.db" UPLOAD_DIR="./uploads" \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8100
```
> 首次启动自动建表并 seed `steven / steven123`（角色 `steven`）。真实 LLM 见 `apps/api/.env`（`LLM_MODE=real` 启用，默认 `mock`）。

前端（生产模式）：
```bash
cd apps/web
NEXT_PUBLIC_API_BASE=http://localhost:8100/api/v1 \
  node node_modules/next/dist/bin/next build && \
  node node_modules/next/dist/bin/next start -p 3100
```

---

## 功能模块

### ✅ MVP-1 — 招标标书生成（已交付）
- 学校信息 `SchoolProfile`（默认地点/时间，可编辑）
- 范本库 `TenderTemplate`：seed 4 默认范本 + 上传范本
- 供应商 `Supplier`：列表 + 手动添加 + Excel 批量导入
- 标书 `Tender`：创建 + 选供应商
- 生成中文草稿 → 翻译英文 → **AI 中英术语一致性校对**（FIDIC/世行/招投标法术语库）
- 审批流 `draft → in_review → approved → published`
- 批量导出：每供应商 docx + pdf，打包 ZIP；含《郵寄核對清單》PDF/CSV（见模块 B）

### ✅ MVP-2 — 采购比价（已交付）
- 采购单建档（品项、数量、单位）
- **AI 询价函**生成（可复制发出）
- **AI 提取报价**（结构化返回，供人工核对）
- 录入 ≥2 家报价（手动 / AI 模式）
- **AI 比价推荐**（返回推荐 quote_id + 理由）
- 状态机：`draft → in_review → approved → ordered → received`（`order` 选定报价，`received` 后不可删）
- 导出比价 Excel；供应商历史报价查询

### ✅ MVP-3 — 消耗品库存（已交付）
- 库存品项建档（现存/阈值/月耗）
- 自动算 `suggest_qty = 月耗 + 阈值 − 现存`、`is_low` 低库存标记
- 出入库流水（`out` 领用 / `in` 入库 / `check` 盘点），可追溯
- **低库存一键生成采购单**（写入采购模块）
- 导出库存 Excel

### ✅ 三模块（A/B/C，已交付）
- **A 范本双文件夹**：`uploads/template_sources/`（原始上传）+ `uploads/template_word/`（统一 docx：`docx` 直接复制，`pdf/txt` 重建 docx，`.doc` 走 LibreOffice best-effort）。范本「类别」为自由文本。
- **B 供应商地址 + 邮寄核对清单**：`Supplier` 加 `address`；批量导出 ZIP 额外生成《郵寄核對清單》PDF + CSV（列：序号/供应商/地址/联系人/份数/☐是否已寄；CSV `utf-8-sig` 带 BOM）。
- **C 采购需求**（校长/上级通知入口）：`ProcurementRequest` 模型 + `/requests` 路由；状态联动映射——`draft→pending`、`in_review→in_review`、`approved/published→completed`、`rejected→rejected`。一键从需求生成标书。

---

## 验证脚本

两个脚本均用纯标准库（urllib，无第三方依赖），需后端在 `127.0.0.1:8100` 跑着。

```bash
# 三模块（A/B/C）端到端：采购需求状态联动 / 范本双文件夹 / 邮寄清单随包
python verify_e2e.py        # 14/14 通过（历史记录）

# MVP-2 采购比价 + MVP-3 库存 端到端：建档→AI→状态机→导出；附审计/包络合规自查
python verify_mvp23.py      # 30/30 通过（历史记录）；跑完直连 DB 清理自带测试数据
```

---

## 部署到其他机器（本地运行）

项目**不依赖本机专属路径，也无需手动装依赖**：`launch.py` 会自动探测并补齐一切（详见下方「全自动启动」）。搬到任意一台装了 Python 3.10+ 和 Node.js 18+ 的机器，解压后双击 `launch.bat` / `python launch.py` 即可，**不用改任何代码、不用手动 pip/npm**。

### 最简部署（全自动，推荐）
```bash
# 前置：机器上装好 Python 3.10+ 与 Node.js 18+（含 npm），并联网
# 解压本项目后，在项目根目录：
python launch.py        # 自动：建 .venv + 装后端依赖 → 建 .env → npm install → next build → 起前后端
```
- **首跑会自动**：建 `.venv` 并装后端依赖（联网；`psycopg2` 编译失败会自动排除，SQLite 不受影响）→ 复制 `.env` 并默认 SQLite → `npm install` → `next build` → 起服务。
- **之后的启动**只需几秒：`.venv`、`.env`、`node_modules`、`.next` 都已存在，直接起服务。
- 首次启动后端会**自动建全部表 + 创建演示账号 `steven / steven123`**（角色 `steven`，含全部权限）+ `SchoolProfile`（香港培英中學），新库直接能登录。
- 访问 **http://localhost:3100**。

### 手动部署（仅当要介入控制时）
```bash
# 1) 后端依赖（也可用 launch.py 自动建的 .venv）
cd apps/api
python -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt
#    本地用 SQLite 可去掉 psycopg2-binary；要用 PostgreSQL（生产）则保留并先建库

# 2) 前端依赖
cd ../web && npm install

# 3) 配置后端环境变量
cd ../api && cp .env.example .env
#    .env 里把 DATABASE_URL 改成：sqlite:///./dev.db（无 Docker 的零配置方案）
#    JWT_SECRET 改成一段随机长字符串
#    CORS 默认已含 localhost/127.0.0.1 的 3000 与 3100，无需改
```

### 数据库选择
| 场景 | DATABASE_URL | 说明 |
|------|--------------|------|
| 本地/演示（推荐） | `sqlite:///./dev.db` | 零配置，文件即数据库；迁移靠 `create_all` + `migrate_schema` 自动补齐列 |
| 生产 | `postgresql+psycopg2://...` | 用 `infra/docker-compose.yml` 起 PostgreSQL 16，需先建库 |

### AI 功能（可选）
- 默认 `LLM_MODE=mock`：**全部 AI 功能（生成/翻译/校对/询价/提取/比价）都能跑**，返回占位内容，零成本。
- 要接真实大模型：`.env` 设 `LLM_MODE=real` + `LLM_API_KEY=sk-...`（默认模型 `kimi-k2.8-preview`，可在 `LLM_MODEL` 更换；真实调用按输入哈希缓存到 `ai_jobs` 省配额）。

### 平台注意
- **Windows**：直接 `launch.bat` 或 `.\start.ps1`（独立进程，关窗口不掉线）。
- **Linux / macOS**：`python launch.py` 即可；`DETACH` 标志自动降级为 0，`--clean` 清理已改为跨平台 Python 删除，均兼容。
- **Python 探测**：优先用项目自带 `.venv`（最干净），避免误用其他 AI 工具（如 hermes）自带的、没装本项目依赖的 venv。若你有特定 Python，可设 `STEVEN_PYTHON` 环境变量指向它。
- **端口冲突**：8100（后端）/ 3100（前端）被占用时会复用现有服务，不会重复拉起；要换端口改 `launch.py` 顶部 `BACKEND_PORT` / `FRONTEND_PORT`。

### 填演示数据（可选）
```bash
python seed_demo.py     # 注入供应商/范本/标书/库存/采购/需求 等示例数据（以"演示-"前缀，可重复跑、幂等）
```

---

## 运行测试（后端单元）

```bash
cd apps/api
pip install pytest httpx
pytest     # 底座 11 + MVP-1 共 16 项全绿
```

---

## 已完成 / 待办

### ✅ 已交付
- [x] 共用底座：JWT 登录、统一包络、分页、审计、文件、通用 AI 服务（Mock/Real）
- [x] MVP-1 招标标书生成（含中英校对、审批、ZIP 导出）
- [x] MVP-2 采购比价（AI 询价/提取/比价、状态机、导出）
- [x] MVP-3 消耗品库存（补货建议、流水、低库存转采购单）
- [x] 三模块 A/B/C（范本双文件夹、邮寄核对清单、采购需求联动）
- [x] 一键启动器（launch.py / launch.bat / start.ps1，独立进程不掉线）
- [x] 端到端验证脚本（verify_e2e.py / verify_mvp23.py）

### 🔲 待办（按需再开）
- [ ] 范本库规则匹配 / AI 自动分类
- [ ] `viewer` / `approver` 角色演示页
- [ ] 前端异步任务轮询 UI（后端 `/steven/tasks` 已可用）
- [ ] 生产环境 Docker 化部署（当前 docker-compose 仅 DB）
