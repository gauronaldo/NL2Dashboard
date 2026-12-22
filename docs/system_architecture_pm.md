# Kiến trúc hệ thống theo Folder / File (Góc nhìn PO/PM)

> **Dự án**: P-149 — DATA-16: Enterprise NL2Dashboard Agent  
> **Ngày khảo sát mã nguồn**: 2026-11-25  
> **Phạm vi kiểm chứng**: Đọc và đối chiếu trực tiếp từ mã nguồn (`src/`, `frontend/`, `docker-compose.yml`, `fixtures/`); chưa chạy kiểm chứng runtime end-to-end và chưa xác nhận deployment production ngoài local/Docker.

---

## 1. Mục tiêu sản phẩm, Actor và Phạm vi hiện tại

- **Mục tiêu nghiệp vụ**: Cho phép người dùng tạo, tinh chỉnh, kiểm tra SQL/schema, phê duyệt và xem dashboard KPI từ câu hỏi ngôn ngữ tự nhiên (NL2Dashboard), có kiểm soát quyền truy cập (RBAC), lọc theo vùng dữ liệu (RLS) và chặn truy vấn vượt ngưỡng chi phí trước khi thực thi.
- **Actor chính**:
  - **Admin** (Workspace): Tạo project, quản lý thành viên/vai trò/vùng (`Miền Bắc`, `Miền Trung`, `Miền Nam`), kết nối nguồn dữ liệu, chỉnh & duyệt dashboard.
  - **Editor / Builder**: Kết nối nguồn PostgreSQL, chỉnh sửa & xác nhận semantic model, chat tạo/tinh chỉnh bản nháp dashboard, duyệt phát hành (nếu được cấp cờ `approve=1`).
  - **Viewer**: Chỉ xem các dashboard đã phát hành (`published`) và tương tác bộ lọc trong phạm vi vùng (`member.region`) được cấp.
- **4 nhánh API đang cùng tồn tại trong `src/main.py` (L38–L42)**:
  1. **Authenticated Workspace (`/api/v1/workspace/*`)** — luồng sản phẩm chính, có đăng nhập cookie `workspace_session`, lưu trạng thái trong SQLite (`data/workspace.sqlite3`) và truy vấn PostgreSQL thật (mẫu hoặc nguồn ngoài). Giao diện ở `frontend/app/page.tsx`.
  2. **Review Lab (`/api/v1/lab/*`)** — môi trường thử nghiệm/đánh giá cố định trên fixture CSV/JSON (`fixtures/real_estate_v1/`), dùng actor mô phỏng (`builder`, `viewer_all`, `viewer_north`). Giao diện ở `/builder`, `/viewer`, `/lab`.
  3. **Dashboard MVP Trial (`/api/v1/dashboard/*`)** — API thử nghiệm nhẹ lưu trong RAM (`STORE`), role là input demo.
  4. **Template ReAct Agent (`/api/v1/chat`, `/api/v1/chat/resume`, `/api/v1/status`)** — khung LangGraph ReAct gốc của template (có guardrails + HITL `interrupt()`/`Command(resume=...)` với `MemorySaver`), kèm trang tĩnh `/demo` (`demo/index.html`).

---

## 2. Cấu trúc hệ thống theo Folder / File

### 2.1. Tầng Giao diện — `frontend/` (Next.js App Router, cổng `3000`)

| Đường dẫn | Vai trò / Trách nhiệm |
| --- | --- |
| [`frontend/next.config.ts`](../frontend/next.config.ts) | Reverse proxy `/backend/:path*` → `BACKEND_URL` (mặc định `http://127.0.0.1:8000`, trong Docker là `http://backend:8000`). |
| [`frontend/app/page.tsx`](../frontend/app/page.tsx) | Trang **Workspace** chính: đăng nhập/đăng ký, chọn project, chuyển tab (`Tổng quan`, `Dashboards`, `Nguồn dữ liệu`, `Schema & semantic`, `Thành viên`). |
| [`frontend/app/builder/page.tsx`](../frontend/app/builder/page.tsx) | Màn hình **Builder** của Review Lab (`/api/v1/lab/*`): tạo phiên, chat tinh chỉnh theo tình huống dữ liệu, duyệt bản nháp, xem trace. |
| [`frontend/app/viewer/page.tsx`](../frontend/app/viewer/page.tsx) | Màn hình **Viewer** của Review Lab: chọn dashboard đã duyệt, đổi vai trò demo (`viewer_north`, `viewer_all`), lọc vùng/quý, xuất HTML snapshot. |
| [`frontend/app/lab/page.tsx`](../frontend/app/lab/page.tsx) | Màn hình **Thử tình huống** của Review Lab: chạy bộ kịch bản cố định (`/evaluate`), xem tỷ lệ đạt theo nhóm và tải báo cáo JSON. |
| [`frontend/components/WorkspaceFrame.tsx`](../frontend/components/WorkspaceFrame.tsx) | Khung bố cục và điều hướng của Workspace. |
| [`frontend/components/WorkspaceDashboard.tsx`](../frontend/components/WorkspaceDashboard.tsx) | Giao diện chat tạo/chỉnh dashboard, hiển thị biểu đồ/SQL, phê duyệt và xem phiên bản trong Workspace. |
| [`frontend/components/SourceManager.tsx`](../frontend/components/SourceManager.tsx) | Giao diện kết nối nguồn PostgreSQL mẫu/ngoài, xem metadata và chỉnh/xác nhận semantic model. |
| [`frontend/components/Shell.tsx`](../frontend/components/Shell.tsx), [`Dashboard.tsx`](../frontend/components/Dashboard.tsx), [`TracePanel.tsx`](../frontend/components/TracePanel.tsx) | Khung Review Lab, render biểu đồ KPI và bảng trace từng bước pipeline/SQL. |
| [`frontend/lib/workspace.ts`](../frontend/lib/workspace.ts) | Hàm `workspaceRequest()` gọi `/backend/api/v1/workspace/*` với `credentials: "same-origin"`. |
| [`frontend/lib/api.ts`](../frontend/lib/api.ts) | Hàm `api()`, `post()` gọi `/backend/api/v1/lab/*`. |
| [`frontend/lib/types.ts`](../frontend/lib/types.ts), [`snapshot.ts`](../frontend/lib/snapshot.ts) | Kiểu dữ liệu TypeScript và dựng HTML snapshot khi xuất báo cáo. |

### 2.2. Tầng Backend API — `src/` (FastAPI, cổng `8000`)

| Đường dẫn | Vai trò / Trách nhiệm |
| --- | --- |
| [`src/main.py`](../src/main.py) | Entrypoint FastAPI: cấu hình CORS, gắn 4 router dưới `/api/v1`, mount `/demo`, endpoint `/health`. |
| [`src/config.py`](../src/config.py) | `Settings` (`pydantic_settings.BaseSettings` đọc `.env`, cache qua `get_settings()`). |
| [`src/models/schemas.py`](../src/models/schemas.py) | Pydantic schema cho API `/chat` và agent template. |
| [`src/api/workspace.py`](../src/api/workspace.py) | Toàn bộ API Workspace: auth scrypt + cookie, projects, RBAC members, kết nối PostgreSQL mẫu/ngoài, semantic draft/confirm/preview/chat-edit, dashboard messages/approve/view/delete và quản lý SQLite `data/workspace.sqlite3`. |
| [`src/api/dashboard_lab.py`](../src/api/dashboard_lab.py) | API Review Lab (`/api/v1/lab/*`: catalog, sessions, messages, approve, viewer, scenarios, evaluate, reports). |
| [`src/api/dashboard_mvp.py`](../src/api/dashboard_mvp.py) | API thử nghiệm MVP in-memory (`/api/v1/dashboard/*`). |
| [`src/api/routes.py`](../src/api/routes.py) | API template agent (`/api/v1/chat`, `/api/v1/chat/resume`, `/api/v1/status`). |

### 2.3. Tầng Agent / Điều phối — `src/agents/`

| Đường dẫn | Vai trò / Trách nhiệm |
| --- | --- |
| [`src/agents/semantic_dashboard.py`](../src/agents/semantic_dashboard.py) | LangGraph `StateGraph(SemanticTurn)` diễn giải yêu cầu theo `SemanticModel` đã xác nhận của nguồn dữ liệu, xuất `plan_semantic_turn()`. |
| [`src/agents/dashboard_graph.py`](../src/agents/dashboard_graph.py) | LangGraph `StateGraph(DashboardTurn)` cho catalog mặc định (`interpret` → `clarify` \| `check_plan` → `END`), xuất `plan_turn()`. |
| [`src/agents/semantic_edit.py`](../src/agents/semantic_edit.py) | `edit_semantic_model()` chỉnh sửa semantic draft qua tin nhắn hội thoại. |
| [`src/agents/graph.py`](../src/agents/graph.py), [`state.py`](../src/agents/state.py), [`guardrails.py`](../src/agents/guardrails.py), [`prompts.py`](../src/agents/prompts.py) | Agent ReAct v2 của template (`entry` → `guardrail_check` → `reason` → `act` → `assess` → `human_review`/`finalize`) dùng `MemorySaver`. |
| `src/agents/nodes/`, `src/agents/tools/` | Các node (`reason_node`, `act_node`, `assess_node`, `human_review_node`, `finalize_node`, …) và tools (`knowledge`, `mcp_tool`, `risky_tools`) cho template agent. |

### 2.4. Tầng Service & Truy vấn dữ liệu — `src/services/`

| Đường dẫn | Vai trò / Trách nhiệm |
| --- | --- |
| [`src/services/semantic_model.py`](../src/services/semantic_model.py) | Định nghĩa Pydantic `SemanticModel`, `Metric` và kiểm tra tính hợp lệ (`validate_model()`) so với metadata PostgreSQL. |
| [`src/services/semantic_query.py`](../src/services/semantic_query.py) | `aggregate_query()` dựng SQL tham số hóa theo quan hệ nhiều-một không mơ hồ; `preview_metric()` chạy PostgreSQL read-only, `REPEATABLE READ`, khóa `ACCESS SHARE`, kiểm tra drift schema, `EXPLAIN (FORMAT JSON)` chặn cost > `warehouse_max_cost`, giới hạn ≤ 100 nhóm. |
| [`src/services/dashboard_postgres.py`](../src/services/dashboard_postgres.py) | `execute_plan()` & `read_groups()` thực thi kế hoạch catalog mặc định trên PostgreSQL local read-only kèm `validate_sql()` + kiểm tra cost `EXPLAIN`. |
| [`src/services/postgres_metadata.py`](../src/services/postgres_metadata.py) | `inspect_schema()` / `inspect_connection()` đọc bảng, cột, khóa chính và khóa ngoại từ PostgreSQL. |
| [`src/services/source_credentials.py`](../src/services/source_credentials.py) | Mã hóa/giải mã thông tin kết nối PostgreSQL bằng `Fernet` (`SOURCE_ENCRYPTION_KEY`). |
| [`src/services/dashboard_lab.py`](../src/services/dashboard_lab.py), [`dashboard_mvp.py`](../src/services/dashboard_mvp.py) | Xử lý truy vấn/chính sách trên fixture CSV/JSON (Lab) và bộ nhớ tạm (MVP). |
| [`src/services/llm.py`](../src/services/llm.py) | Bộ định tuyến LLM cascade (`model_classify`, `model_generate`, `model_judge`) qua OpenAI (chủ yếu dùng cho template agent & eval). |

### 2.5. Dữ liệu, Hạ tầng, Kiểm thử, Logging & Tài liệu

| Thư mục / File | Vai trò / Trách nhiệm |
| --- | --- |
| `data/workspace.sqlite3` | Kho lưu trữ SQLite của Workspace (users, tokens, projects, members, sources mã hóa, semantic drafts/versions, dashboards draft/published, versions, clarifications, dashboard_messages). |
| `docker/postgres/init.sql`, `fixtures/real_estate_v1/` | Script seed dữ liệu mẫu Bất động sản vào PostgreSQL 17 với user read-only `dashboard_reader`; CSV/JSON kịch bản (`scenarios.json`, `variants.json`) cho Review Lab. |
| [`docker-compose.yml`](../docker-compose.yml), [`Dockerfile`](../Dockerfile), [`frontend/Dockerfile`](../frontend/Dockerfile) | Triển khai 3 container: `postgres` (55432), `backend` (8000), `frontend` (3000). |
| `prompts/` | Prompt ngoài (`system_prompt.md`, `safeguards.md`, `citation_rules.md`) cho template agent. |
| `tests/` | Pytest chia theo `test_agents/`, `test_api/`, `test_services/` + `test_config.py`, `test_eval_scripts.py`. |
| `eval/` | Bộ eval template (`run_eval.py`, `judge.py`, `cost_benchmark.py`, `datasets/golden_sample.jsonl`). |
| `scripts/`, `.ai-log/` | Bộ hook ghi và gửi AI usage log (`log_hook.py`, `log_antigravity.py`, `submit_log.py`, `_pyrun.sh`, `_pyrun.cmd`). |
| `docs/` | PRD, Product Brief, tài liệu Workspace/Review Lab/PostgreSQL, Technical Guidebook (`docs/guide/`), và skill `project-architecture-pm`. |

---

## 3. Ba lớp sơ đồ kiến trúc

### 3.1. Sơ đồ tổng thể hệ thống

> **Trigger**: Người dùng truy cập Web UI (`:3000`) hoặc gọi trực tiếp FastAPI (`:8000`).  
> **Ranh giới process**: Xác minh theo `docker-compose.yml` (chưa xác nhận deployment production ngoài local/Docker).

```mermaid
flowchart LR
    U["Người dùng (Admin / Editor / Viewer)"]

    subgraph P_FE["Process: Frontend Next.js (:3000)"]
        FE_WS["Workspace UI\nfrontend/app/page.tsx"]
        FE_LAB["Review Lab UI\n/builder, /viewer, /lab"]
        FE_PROXY["Next.js Rewrite\nfrontend/next.config.ts\n/backend/* -> :8000/*"]
    end

    subgraph P_BE["Process: Backend FastAPI (:8000)\nsrc/main.py"]
        R_WS["Workspace Router\nsrc/api/workspace.py\n/api/v1/workspace/*"]
        R_LAB["Lab & MVP Routers\ndashboard_lab.py, dashboard_mvp.py\n/api/v1/lab/*, /api/v1/dashboard/*"]
        R_CHAT["Template Agent Router\nsrc/api/routes.py\n/api/v1/chat*"]
        AG_DASH["Dashboard Agents (LangGraph)\nsemantic_dashboard.py\ndashboard_graph.py"]
        AG_REACT["Template ReAct Graph\nsrc/agents/graph.py\n(MemorySaver)"]
        SVC_PG["Query & Semantic Services\nsemantic_query.py, dashboard_postgres.py\npostgres_metadata.py, source_credentials.py"]
    end

    subgraph P_DATA["Kho dữ liệu & Tích hợp ngoài"]
        SQLITE["SQLite\ndata/workspace.sqlite3"]
        PG_LOCAL["PostgreSQL 17 Local (:55432)\ndashboard_reader (read-only)"]
        PG_EXT["PostgreSQL ngoài\n(TLS + Fernet credentials)"]
        FIX["Fixtures CSV/JSON\nfixtures/real_estate_v1/"]
        OAI["OpenAI API\nsrc/services/llm.py"]
    end

    U -- "HTTP Browser" --> FE_WS
    U -- "HTTP Browser" --> FE_LAB
    FE_WS -- "HTTP /backend/api/v1/workspace/*" --> FE_PROXY
    FE_LAB -- "HTTP /backend/api/v1/lab/*" --> FE_PROXY
    FE_PROXY -- "HTTP Proxy" --> R_WS
    FE_PROXY -- "HTTP Proxy" --> R_LAB

    R_WS -- "local SQLite" --> SQLITE
    R_WS -- "local call" --> AG_DASH
    R_WS -- "local call" --> SVC_PG
    SVC_PG -- "psycopg read-only" --> PG_LOCAL
    SVC_PG -- "psycopg read-only" --> PG_EXT

    R_LAB -- "local file read/write" --> FIX
    R_CHAT -- "local ainvoke" --> AG_REACT
    AG_REACT -- "HTTPS (khi có key)" --> OAI
```

### 3.2. Luồng xử lý theo File / Hàm (Luồng chính Workspace: Tạo & Tinh chỉnh Dashboard)

> **Trigger**: `POST /api/v1/workspace/projects/{project_id}/dashboards/{dashboard_id}/messages`.  
> **Kết quả**: Trả về bản xem trước `v+1`, câu hỏi làm rõ (`clarification`), hoặc lỗi có mã trạng thái rõ ràng.

```mermaid
flowchart TD
    subgraph M_FE["frontend/lib/workspace.ts"]
        FE_CALL["Gửi tin nhắn dashboard\nworkspaceRequest()"]
    end

    subgraph M_API["src/api/workspace.py"]
        AUTH["Xác thực cookie\nidentity()"]
        RBAC["Kiểm tra quyền edit\nmembership(edit=True)"]
        LOAD["Đọc dashboard, version,\nclarifications & source_context()"]
        BRANCH_CTX{"Có nguồn dữ liệu\n(source_context)?"}
        BRANCH_STATUS{"Trạng thái turn?"}
        EXEC_SRC["Chạy nguồn theo semantic\nexecute_source_dashboard()"]
        COMMIT_CLAR["Lưu câu hỏi làm rõ\nINSERT clarifications & messages"]
        COMMIT_VER["Tăng version, lưu draft\nUPDATE dashboards + INSERT versions"]
    end

    subgraph M_AG["src/agents/"]
        PLAN_SEM["Diễn giải theo SemanticModel\nsemantic_dashboard::plan_semantic_turn()"]
        PLAN_LEG["Diễn giải theo catalog mẫu\ndashboard_graph::plan_turn()"]
    end

    subgraph M_SVC["src/services/"]
        PREV_MET["Dựng SQL + EXPLAIN cost + RLS\nsemantic_query::preview_metric()"]
        EXEC_PG["Validate SQL + EXPLAIN cost + RLS\ndashboard_postgres::execute_plan()"]
    end

    FE_CALL -- "HTTP POST" --> AUTH
    AUTH --> RBAC --> LOAD --> BRANCH_CTX
    BRANCH_CTX -- "Có (nguồn mẫu mới / PG ngoài)" --> PLAN_SEM
    BRANCH_CTX -- "Không (legacy catalog v1)" --> PLAN_LEG
    PLAN_SEM --> BRANCH_STATUS
    PLAN_LEG --> BRANCH_STATUS

    BRANCH_STATUS -- "error" --> ERR["Trả ok=false, status=error"]
    BRANCH_STATUS -- "clarification" --> COMMIT_CLAR
    BRANCH_STATUS -- "ready (có context)" --> EXEC_SRC --> PREV_MET --> COMMIT_VER
    BRANCH_STATUS -- "ready (legacy)" --> EXEC_PG --> COMMIT_VER
```

### 3.3. Sequence Diagram — Hành trình chính (Builder tạo → Duyệt → Viewer xem)

> **Trigger**: Builder gửi yêu cầu tạo KPI, duyệt bản xem trước; Viewer mở dashboard đã phát hành kèm bộ lọc.

```mermaid
sequenceDiagram
    actor B as Editor / Builder
    actor V as Viewer
    participant UI as Next.js Workspace (frontend/app/page.tsx)
    participant API as FastAPI Workspace (src/api/workspace.py)
    participant AG as LangGraph Planner (semantic_dashboard.py)
    participant PG as PostgreSQL Executor (semantic_query.py)
    participant DB as SQLite (data/workspace.sqlite3)

    B->>UI: Nhập yêu cầu KPI ("Giá trị đặt mua Miền Bắc Q2")
    UI->>API: POST /api/v1/workspace/projects/{pid}/dashboards/{did}/messages
    API->>DB: identity() + membership(edit=True) + source_context()
    API->>AG: plan_semantic_turn(text, model, previous, pending)
    alt Thiếu KPI hoặc mơ hồ
        AG-->>API: status="clarification" (question, options)
        API->>DB: Lưu clarifications + dashboard_messages
        API-->>UI: {ok: false, status: "clarification"}
    else Hợp lệ (status="ready")
        AG-->>API: status="ready", plan
        API->>PG: execute_source_dashboard() -> preview_metric()
        PG->>PG: read_only + REPEATABLE READ + drift check + EXPLAIN cost
        alt Lỗi quyền / vượt cost / drift / timeout
            PG-->>API: ValueError / psycopg.Error
            API-->>UI: HTTP 403 / 422 / 503
        else Thành công
            PG-->>API: value, series, sql, estimated_cost
            API->>DB: BEGIN IMMEDIATE -> tăng version, lưu draft & versions
            API-->>UI: Bản xem trước vN (SQL, số liệu, biểu đồ)
        end
    end

    B->>UI: Bấm "Duyệt & phát hành" (version=N)
    UI->>API: POST .../dashboards/{did}/approve {version: N}
    API->>DB: membership(approve=True) + kiểm tra stale version & schema
    API->>DB: UPDATE dashboards SET published=draft + ghi approved_by
    API-->>UI: {ok: true}

    V->>UI: Mở dashboard đã phát hành + chọn bộ lọc
    UI->>API: GET .../dashboards/{did}?region=...&quarter=...
    API->>DB: membership() -> đọc row["published"] (chặn draft với viewer)
    API->>PG: Thực thi lại với member.region (RLS) + filter hợp lệ
    PG-->>API: Số liệu đúng phạm vi vùng
    API-->>UI: {output, published_version} (history/messages rỗng với viewer)
```

---

## 4. Bảng truy vết từ nghiệp vụ đến File / Hàm (Workspace chính)

| Bước nghiệp vụ | Trigger / Caller | `File::function` | Input → Output | State / Dữ liệu thay đổi | Nhánh lỗi | Bằng chứng |
| --- | --- | --- | --- | --- | --- | --- |
| Đăng ký / Đăng nhập | Form Auth ở `frontend/app/page.tsx` → `POST /api/v1/workspace/auth/{action}` | `src/api/workspace.py::auth()` | `Credentials(email, password, name)` → `{id, email, name}` + cookie `workspace_session` | Ghi bảng `users` (mật khẩu scrypt) & `tokens` (SHA-256, TTL 8h) trong SQLite | `409` trùng email, `401` sai mật khẩu, `404` sai action | `src/api/workspace.py` L157–L193 |
| Kết nối nguồn PG ngoài | `SourceManager.tsx` → `POST .../sources` | `src/api/workspace.py::connect_source()` → `source_credentials.py::encrypt_connection()` + `postgres_metadata.py::inspect_schema()` | `SourceConnection` → `{id, name, metadata}` | Lưu bảng `sources` (credentials mã hóa Fernet) & `semantic_drafts` (rev 0) | `403` thiếu quyền edit, `422` thiếu `SOURCE_ENCRYPTION_KEY` hoặc lỗi kết nối PG | `src/api/workspace.py` L347–L371; `src/services/source_credentials.py` L20–L21 |
| Xác nhận Semantic Model | `SourceManager.tsx` → `POST .../semantic/confirm` | `src/api/workspace.py::confirm_semantic()` | `SemanticApproval(revision)` → `{version, revision}` | Thêm bản immutable vào `semantic_versions`, xóa cờ `source_revalidation` | `409` lệch revision (optimistic lock), `422` chưa có KPI nào | `src/api/workspace.py` L447–L461 |
| Gửi yêu cầu NL tạo/sửa dashboard | `WorkspaceDashboard.tsx` → `POST .../dashboards/{id}/messages` | `src/api/workspace.py::message()` → `semantic_dashboard.py::plan_semantic_turn()` hoặc `dashboard_graph.py::plan_turn()` | `Message(text, expected_version)` → bản xem trước `v+1` hoặc `clarification` | Cập nhật `dashboards.draft`, `version`, thêm `versions` & `dashboard_messages`, xóa/ghi `clarifications` | `409` bản nháp/quyền/schema đã đổi; `403` vượt vùng RLS; `422`/`503` lỗi truy vấn PG | `src/api/workspace.py` L715–L782; `src/agents/semantic_dashboard.py` L12–L84 |
| Kiểm tra & thực thi SQL an toàn | Gọi nội bộ từ `execute_source_dashboard()` / `execute_plan()` | `src/services/semantic_query.py::preview_metric()` / `src/services/dashboard_postgres.py::read_groups()` | `(model, metric, region, quarter)` → `{value, series, sql, estimated_cost}` | Chỉ đọc PostgreSQL (`read_only=True`, `REPEATABLE READ`, `statement_timeout`) | Chặn nếu schema drift, đường nối bảng mơ hồ, `Total Cost > warehouse_max_cost`, > 100 nhóm, timeout | `src/services/semantic_query.py` L100–L156; `src/services/dashboard_postgres.py` L11–L32 |
| Duyệt & phát hành dashboard | `WorkspaceDashboard.tsx` → `POST .../dashboards/{id}/approve` | `src/api/workspace.py::approve_dashboard()` | `Approval(version)` → `{ok: true}` | Copy `draft` → `published`, ghi `approved_by`, `approved_at` trong `versions` | `403` không có quyền approve hoặc vượt vùng; `409` stale version hoặc schema nguồn chưa xác nhận lại | `src/api/workspace.py` L785–L809 |
| Viewer xem & lọc dashboard | `WorkspaceDashboard.tsx` → `GET .../dashboards/{id}?region=&quarter=&dimension_value=` | `src/api/workspace.py::dashboard()` | Query params + cookie → `{output, published_version, ...}` | Không ghi DB; chạy lại truy vấn PG nếu có filter hoặc `member.region` | `403` filter vượt phạm vi vùng/dashboard; `422` filter không hợp lệ; `503` PG lỗi | `src/api/workspace.py` L843–L905 |

---

## 5. Cấu hình Runtime & Phụ thuộc quan trọng

Xác minh từ `src/config.py` và `docker-compose.yml`:

| Biến cấu hình | Mặc định trong code | Ảnh hưởng thực tế |
| --- | --- | --- |
| `WAREHOUSE_DSN` | `postgresql://dashboard_reader:local_reader@127.0.0.1:55432/dashboard` | Kết nối PostgreSQL mẫu read-only (trong Docker đổi host thành `postgres:5432`). |
| `WAREHOUSE_MAX_COST` | `1000` | Ngưỡng `Total Cost` từ `EXPLAIN (FORMAT JSON)`; vượt ngưỡng sẽ hard-stop trước khi chạy query. |
| `WAREHOUSE_TIMEOUT_MS` | `5000` | `statement_timeout` trên PostgreSQL (5 giây). |
| `SOURCE_ENCRYPTION_KEY` | `""` (rỗng) | Bắt buộc là Fernet key hợp lệ mới kết nối/lưu được nguồn PostgreSQL ngoài (`connect_source`). |
| `CORS_ORIGINS` | `http://localhost:3000` | Danh sách origin cho phép gọi thẳng backend (frontend Next.js đi qua rewrite `/backend/*` nên cùng origin). |
| `OPENAI_API_KEY` | `""` (rỗng) | Chỉ dùng cho Template ReAct Agent (`/api/v1/chat`) và eval; luồng Workspace/Lab hiện tại chạy rule-based + LangGraph nội bộ, không phụ thuộc OpenAI key. |
| `BACKEND_URL` (Frontend) | `http://127.0.0.1:8000` | Đích proxy của `/backend/:path*` trong `frontend/next.config.ts` (L6). |

---

## 6. Điểm lệch giữa Tài liệu và Mã nguồn & Rủi ro / Phạm vi ảnh hưởng

### 6.1. Điểm lệch tài liệu vs. mã nguồn
1. **`PROJECT_CONTEXT.md` và `AGENTS.md` đã cũ so với code hiện tại**:
   - Hai tài liệu này vẫn mô tả repo đang ở mức "AI20K Agent Template, chưa có frontend, chưa có warehouse client". Thực tế repo **đã có** Next.js frontend (`frontend/`), Workspace xác thực đầy đủ (`src/api/workspace.py`), PostgreSQL read-only (`psycopg`), Semantic Layer nội bộ (`semantic_model.py`, `semantic_query.py`) và Docker Compose 3 service.
2. **So với PRD (`docs/product_requirements_document.md`)**:
   - **Khác hợp đồng API**: PRD đề xuất `/api/v1/agent/chat`, `/api/v1/dashboard/approve`, `/api/v1/lineage/inspect`; code thực tế triển khai `/api/v1/workspace/*` và `/api/v1/lab/*` (giữ nguyên `/api/v1/chat*` của template).
   - **Diễn giải NL hiện là rule-based/regex trong LangGraph**: `semantic_dashboard.py` và `dashboard_graph.py` khớp KPI/vùng/quý/biểu đồ bằng regex/từ khóa (không gọi LLM), đảm bảo deterministic nhưng chưa xử lý được câu hỏi phức tạp ngoài mẫu từ khóa.
   - **Thành phần PRD chưa có trong code**: Cube.dev, Vector DB (Chroma chỉ có biến `chroma_persist_dir` trong config), BigQuery/Snowflake, phân tích thống kê drift/outlier/variance driver tự động, và kéo-thả layout 12 cột (`react-grid-layout`).

### 6.2. Giới hạn đã biết & Phạm vi ảnh hưởng khi thay đổi
- **Khóa đồng thời & lưu trữ**: Workspace dùng SQLite cục bộ (`data/workspace.sqlite3`) với `BEGIN IMMEDIATE` — phù hợp demo/local, nhưng sẽ là điểm nghẽn nếu mở rộng nhiều instance backend.
- **Vùng RLS đang hardcode 3 giá trị**: `("Miền Bắc", "Miền Trung", "Miền Nam")` được kiểm tra cứng ở `src/api/workspace.py` (L538–L543) và `src/agents/semantic_dashboard.py` (L22). Nếu mở rộng sang domain/khu vực khác (retail, supply chain…), cần sửa đồng bộ ở `workspace.py`, `semantic_dashboard.py` và bộ lọc phía `frontend/`.
- **Giới hạn kiểm chứng**: Tài liệu này được lập từ việc đọc mã nguồn; nội dung chi tiết các component UI (`WorkspaceDashboard.tsx`, `SourceManager.tsx`), script `eval/`, và trạng thái thực thi thực tế khi dựng `docker compose up` chưa được chạy kiểm chứng.
