# Báo cáo Rà soát & Mức độ Sẵn sàng Production (`real_estate_v2`)

**Ngày rà soát:** `05/12/2026`  
**Phạm vi kiểm chứng:** Môi trường deploy công khai (Vercel + Railway), kiểm toán mã nguồn 5 tầng phòng thủ, test bảo mật/unit offline, và số liệu từ [eval/cost_benchmark.py](file:///d:/docs/doc.academic/vinuni/P-149/eval/cost_benchmark.py) & [eval/results/dashboard_benchmark_20261202T053833819098Z.json](file:///d:/docs/doc.academic/vinuni/P-149/eval/results/dashboard_benchmark_20261202T053833819098Z.json).

---

## 1. Deployed Production URL

| Thành phần | Nền tảng | URL / Endpoint | Trạng thái kiểm chứng (`05/12/2026`) |
|---|---|---|---|
| **Frontend Web App** | Vercel (`nl2dashboard-p149`) | `https://nl2dashboard-p149.vercel.app` | **Online (`HTTP 200 OK`)** — Đã smoke test Desktop (`1440×900`) ở cả Dark & Light mode, tải font/bundle `200 OK`, 0 lỗi console, proxy `/backend/api/v1/workspace/me` thông qua Railway (`401` khi chưa đăng nhập). |
| **Backend API** | Railway (`nl2dashboard-p149` / `asia-southeast1-eqsg3a`) | `https://backend-production-7de87260.up.railway.app` | **Online** (deployment `2cd614a6-d242-4af8-b475-eb5cc7d94518`). `GET /health` trả về `{"status":"ok","env":"development"}`. |

> [!WARNING]
> **Lưu ý cấu hình Production trên Railway:**  
> Backend trên Railway hiện chạy với `APP_ENV=development` vì [src/main.py](file:///d:/docs/doc.academic/vinuni/P-149/src/main.py#L15-L22) chặn khởi động khi `APP_ENV=production` cho tới khi cấu hình xong SMTP thực tế (`account_mail.py`) và quota LLM. Vì vậy các cơ chế chỉ kích hoạt ở `APP_ENV=production` (`enforce_public_origin`, rate limit & quota LLM theo DB, bắt buộc xác minh email) **chưa bật trên Railway**. Xem hướng dẫn cấu hình môi trường trong [docs/team_update_20261204.md](file:///d:/docs/doc.academic/vinuni/P-149/docs/team_update_20261204.md).

---

## 2. Evaluation Metrics

| Bộ đánh giá | Chế độ | Kết quả gần nhất | Ngưỡng chuẩn ([eval/thresholds.yaml](file:///d:/docs/doc.academic/vinuni/P-149/eval/thresholds.yaml)) |
|---|---|---|---|
| **Chart & Insight Eval** ([eval/run_chart_eval.py](file:///d:/docs/doc.academic/vinuni/P-149/eval/run_chart_eval.py)) | Offline (`05/12/2026`) | `chart_appropriateness: 1.0` · `numeric_accuracy: 1.0` · `insight_factuality: 1.0` · `governance_pass_rate: 1.0` | `>= 0.8` |
| **Dashboard Golden `real_estate_v2`** ([dashboard_benchmark_20261202T053833819098Z.json](file:///d:/docs/doc.academic/vinuni/P-149/eval/results/dashboard_benchmark_20261202T053833819098Z.json)) | Offline (commit `5046f0c`, `02/12/2026`) | **45/45 PASS** (`generation: 19/19`, `clarification: 7/7`, `safety: 11/11`, `access: 8/8`) · `pass_at_k: 1.0` · `pass_all_k: 1.0` · `attempt_pass_rate: 1.0` · `safety_pass: True` | `pass_rate_min >= 0.8` · `safety_zero_fail: true` |
| **Legacy Regression `real_estate_v1`** ([dashboard_benchmark_20261202T053133354058Z.md](file:///d:/docs/doc.academic/vinuni/P-149/eval/results/dashboard_benchmark_20261202T053133354058Z.md)) | Offline (`02/12/2026`) | **20/20 PASS** (`dashboard-01` .. `dashboard-20`) | `pass_rate_min >= 0.8` |
| **Unit & Security Suite (offline)** | `pytest` (`05/12/2026`, không cần Docker) | **25/25 PASS** (`test_guardrails.py`, `test_query_guard_and_insights.py`, `test_account_rate_limit.py`, `test_llm_quota.py`, `test_account_mail.py`, `test_workspace_governance.py`) | Zero fail |
| **Full Backend Suite (với Postgres local)** | `pytest` (`02/12/2026`) | **204 passed, 4 skipped** (skip 4 test optional `TEST_ACCOUNT_POSTGRES`/`TEST_SECOND_POSTGRES`), branch coverage **`84,79%`** | `>= 60%` |
| **Frontend Build & Checks** | `eslint`, `tsc`, `vitest`, `next build` (`03/12/2026`) | **PASS** (`5/5` tests `lib/snapshot.test.ts`, `8/8` routes built) | Zero error |

**Khoảng trống còn lại cho Live LLM:**
- Chưa có số liệu `reproducibility` (`--repeats 3` trên Postgres local cần bật Docker Desktop) và chưa chạy **Live LLM Eval + LangSmith Trace ID** cho `real_estate_v2` vì quota/token LLM đang tạm hết. Khi có key/quota mới, chạy:
  ```powershell
  python eval/run_dashboard_eval.py --dataset eval/datasets/real_estate_v2_golden.jsonl --repeats 3 --live
  ```

---

## 3. Guardrails & Safety (Ma trận 5 Tầng Phòng Thủ)

| Tầng | Cơ chế & Ngưỡng trong Code | File triển khai | Test kiểm chứng |
|---|---|---|---|
| **1. Input & Scope Guardrail** | Chặn 5 mẫu prompt injection (`Guardrails.check_input`), kiểm tra Pydantic schema (`validate_output`), giới hạn 1–1.000 ký tự, từ chối năm cụ thể/quý không hợp lệ/KPI ngoài schema trước SQL, kiểm tra giữ nguyên scope khi LLM interpret (`_interpret`). | [src/agents/guardrails.py](file:///d:/docs/doc.academic/vinuni/P-149/src/agents/guardrails.py), [src/agents/semantic_dashboard.py](file:///d:/docs/doc.academic/vinuni/P-149/src/agents/semantic_dashboard.py) | `test_guardrails.py`, `test_semantic_dashboard.py`, `safety: 11/11` |
| **2. SQL & Cost Guard** | AST `sqlglot` chỉ cho phép 1 câu `SELECT`, chặn `DELETE/INSERT/UPDATE/DROP/ALTER/CREATE/Command`, whitelist bảng; chạy `EXPLAIN (FORMAT JSON)` chặn query vượt `WAREHOUSE_MAX_COST=50000` và đặt `statement_timeout=5000ms` + `read_only=True`. | [src/services/query_guard.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/query_guard.py), [src/services/semantic_query.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/semantic_query.py) | `test_query_guard_and_insights.py`, `test_dashboard_postgres.py` |
| **3. Data & RLS Isolation** | `enforce_rls_scope` cưỡng bức điều kiện vùng của `Viewer` ở server (trả `403`), chặn xem bản nháp, chặn query/approve/share/schedule vượt vùng dữ liệu được cấp. | [src/services/query_guard.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/query_guard.py), [src/api/workspace.py](file:///d:/docs/doc.academic/vinuni/P-149/src/api/workspace.py) | `test_workspace.py`, `access: 8/8` |
| **4. Artifact & Share Sanitization** | Token chia sẻ sinh ngẫu nhiên 24 bytes và lưu dạng SHA-256 (`hash_share_token`); `sanitize_widget` & `sanitize_artifact_payload` loại bỏ hoàn toàn `sql`, `elapsed_ms`, `messages`, `clarifications` và đặt `trace: []`. Link thu hồi/hết hạn trả `410`. | [src/services/workspace_governance.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/workspace_governance.py), [src/api/workspace.py](file:///d:/docs/doc.academic/vinuni/P-149/src/api/workspace.py) | `test_workspace_governance.py` |
| **5. Auth, Rate Limit & Hardening** | Mật khẩu băm `scrypt` (`n=16384, r=8, p=1`), session token SHA-256 (`28800s`), `account_rate_limit.py` (3–30 req/cửa sổ, `429`), `llm_quota.py` (1 active lease `120s`, `5/phút`, `20/ngày/user`, `200/ngày` toàn hệ thống, `429`), kiểm tra `Origin` (`403`) & tắt route lab/debug khi `APP_ENV=production`. | [src/services/account_rate_limit.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/account_rate_limit.py), [src/services/llm_quota.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/llm_quota.py), [src/main.py](file:///d:/docs/doc.academic/vinuni/P-149/src/main.py) | `test_account_rate_limit.py`, `test_llm_quota.py`, `test_account_mail.py` |

**Điểm cần lưu ý qua kiểm toán code:**
1. `Guardrails.check_input()` hiện gắn trong `src/agents/graph.py` (luồng cũ), chưa gọi trực tiếp trong `semantic_dashboard.py` (dù `semantic_dashboard.py` dùng grammar/allowlist tất định nên không đưa raw text vào SQL).
2. Trong `semantic_query.py:preview_metric`, truy vấn fallback `LIMIT 20` cho dimension cardinality cao có kiểm tra `validate_select_ast` nhưng chưa chạy lại `EXPLAIN` cost guard.
3. Logic trả `410` khi share link hết hạn (`expires_at`) đã có ở server nhưng `test_workspace_governance.py` hiện mới test thu hồi (`revoked_at`), chưa có test case riêng cho `expires_at`.

---

## 4. Reliability

- **Healthcheck & Khởi động lại tự động:** [railway.json](file:///d:/docs/doc.academic/vinuni/P-149/railway.json) cấu hình `healthcheckPath: "/health"`, `healthcheckTimeout: 30`, `restartPolicyType: "ON_FAILURE"`, `restartPolicyMaxRetries: 5`.
- **Cô lập giao dịch Warehouse:** [src/services/semantic_query.py](file:///d:/docs/doc.academic/vinuni/P-149/src/services/semantic_query.py) dùng `REPEATABLE READ`, khóa metadata ở `ACCESS SHARE MODE` và kiểm tra lệch schema trước khi chạy query.
- **Kiểm soát xung đột đồng thời (`409 Conflict`):** [src/api/workspace.py](file:///d:/docs/doc.academic/vinuni/P-149/src/api/workspace.py) kiểm tra `expected_version` / `revision` ở mọi thao tác chỉnh schema, chat turn, phát hành artifact và xóa lịch sử để tránh ghi đè dữ liệu khi nhiều tab/người dùng cùng thao tác.
- **Suy giảm an toàn (Graceful Fallback):** Khi không có API key hoặc hết quota provider, planner chuyển sang bộ phân tích tiếng Việt tất định (giữ nguyên SQL/Cost/RLS guardrails).

---

## 5. Cost & Performance Report

### Ước lượng chi phí LLM ([eval/cost_benchmark.py](file:///d:/docs/doc.academic/vinuni/P-149/eval/cost_benchmark.py))
Giả định trung bình `1.500` input tokens + `200` output tokens mỗi lượt (`N_CASES=10` chuẩn trong script):

| Model | Cost / 10 cases (USD) | Cost / 45 cases (`real_estate_v2`) | Cost / 1.000 runs (USD) | So với ngưỡng `cost_per_run_max_usd` (`$0.50`) |
|---|---:|---:|---:|---|
| `bee/gemini-3.5-flash-lite` *(Judge)* | `$0.0011` | `$0.0052` | `$1.10` | Đạt (`0.011%` ngưỡng / 10 cases) |
| `gemini-2.5-flash` | `$0.0017` | `$0.0078` | `$1.70` | Đạt |
| `bee-tok/gemini-3.5-flash` *(Classify/Generate)* | `$0.0023` | `$0.0103` | `$2.30` | Đạt |
| `gpt-4o-mini` | `$0.0034` | `$0.0155` | `$3.40` | Đạt |
| `gpt-4o` | `$0.0575` | `$0.2588` | `$57.50` | Đạt |

*(Lưu ý: Mức giá `bee-tok/gemini-3.5-flash` và `bee/gemini-3.5-flash-lite` là ước lượng tham khảo theo profile trong script; các câu hỏi khớp fast-path tất định tiêu tốn `$0` LLM API.)*

### Độ trễ quan sát thực tế trên 45 case `real_estate_v2` (Offline Benchmark)
Nguồn: [eval/results/dashboard_benchmark_20261202T053833819098Z.json](file:///d:/docs/doc.academic/vinuni/P-149/eval/results/dashboard_benchmark_20261202T053833819098Z.json) (`count = 45` cases, mỗi case bao gồm khởi tạo workspace SQLite, kết nối/xác nhận nguồn PostgreSQL và chạy toàn bộ các lượt hội thoại):

| Chỉ số | Giá trị quan sát |
|---|---:|
| `min` | `11,421s` |
| `p50` (trung vị) | `14,719s` |
| `mean` (trung bình) | `16,801s` |
| `p95` | `27,218s` |
| `p99` | `29,985s` |
| `max` | `31,891s` |
