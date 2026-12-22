# Báo cáo cập nhật tiến độ & triển khai (02–04/12/2026)

**Trạng thái:** Hệ thống **đã deploy thành công**; ba nhánh `itsuki`, `dev`, `main` đang đồng bộ tại commit `9a845d9`.

---

## 1. Bộ dữ liệu `real_estate_v2` & cải thiện phân tích (`ef53e66`, `19b7192`)
- Nâng cấp toàn bộ schema, script seed (`scripts/seed_real_estate_v2.py --demo-sample`), semantic model, Schema RAG và CI workflow sang bộ dữ liệu Bất động sản Việt Nam **`real_estate_v2`** (6 bảng, 63 tỉnh thành, 06/2025–12/2025).
- Sửa logic gợi ý biểu đồ và nhận định cho các KPI không cộng gộp (`ratio`/`avg`).
- Chuẩn hóa định dạng số tiếng Việt (`.` hàng nghìn, `,` thập phân) trong insight và bộ kiểm tra số `verify_insight_numbers`.

## 2. Bảo mật tài khoản, Rate Limit & LLM Quota (`f4d4e28`)
- Bổ sung xác minh email (`/verify-email`), đặt lại mật khẩu (`/reset-password`), gửi mail SMTP (`src/services/account_mail.py`), và token tài khoản (`src/services/account_tokens.py`).
  - **Lưu ý:** Hiện chưa cấu hình SMTP thực tế nên luồng gửi email xác minh / đặt lại mật khẩu **chưa hoạt động được**.
- Thêm rate limiting theo bucket (`src/services/account_rate_limit.py`) và quota gọi LLM lưu bền vững trên DB (`src/services/llm_quota.py`).
- Bổ sung lớp bảo vệ cho môi trường `production` (kiểm tra Origin, tắt route debug/lab, cấu hình timeout/retry riêng).

## 3. Nâng cấp giao diện Frontend (`d1c0820`, `4eea6b1`, `9a845d9`)
- Thiết kế lại giao diện Workspace, Dashboard, TracePanel, SourceManager và Share modal.
- Bổ sung **Dark/Light Theme Toggle** (`frontend/components/ThemeToggle.tsx`), **ContentModal** (`frontend/components/ContentModal.tsx`) và tinh chỉnh layout/UX trên toàn bộ ứng dụng.

## 4. Evaluation & Tài liệu (`1a40f01`, `96c6c8a`, `5046f0c`)
- Thêm 6 bộ eval cho `real_estate_v2` (`core`, `golden`, `alternatives`, `edge_cases`, `refinement`, `safety`), cập nhật scorer và lưu các kết quả benchmark mới nhất trong `eval/results/`.
- Cập nhật `README.md`, `JOURNAL.md`, `WORKLOG.md`, `docs/feedback_tracking.md`, `docs/real_estate_v2_validation_protocol.md` và kịch bản quay demo live (`artifacts/demo/real-estate-v2-live-recording-plan.md`).

---

## Lưu ý cấu hình môi trường chạy với Beeknoee API (`.env`)
Khi cấu hình `LLM_PROVIDER=beeknoee` cùng `BEEKNOEE_API_KEY`:
- `MODEL_CLASSIFY=bee-tok/gemini-3.5-flash` và `MODEL_GENERATE=bee-tok/gemini-3.5-flash` (không dùng bản `lite` cho `MODEL_CLASSIFY` vì `with_structured_output` cần tuân thủ schema chặt).
- `MODEL_JUDGE=bee/gemini-3.5-flash-lite` (hoặc model khác `MODEL_GENERATE` theo ràng buộc chống self-preference bias của `src/services/llm.py`).
- Sau khi sửa `.env`, chạy `docker compose up -d backend` để container nạp cấu hình mới.
