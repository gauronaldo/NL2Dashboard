# Kế hoạch Sprint 48 giờ — Team P-149 (DATA-16)

> **Đội hình:** Tùng (Tech Lead) · Nam (PO + DB/Data) · Hoàng (AI Engineer) · Đạt (AI Engineer)  
> **Mục tiêu:** Hoàn thiện luồng 2 role (`Admin` / `User DA`), mở rộng dữ liệu & KPI đa chiều (`real_estate_v2`), nối Schema RAG + Insights + Eval, và Deploy (Vercel + Railway + NeonDB) trong 48 giờ.

---

## 1. Quy tắc sắt cho 48 giờ tới (Chống vỡ tiến độ)

1. **Khóa Schema DB vào cuối Ngày 1 (chậm nhất 18:00 hôm nay):** Nam chỉ được **THÊM** bảng/cột/dữ liệu (`customers`, `project_costs`, `inventory_status`...), **tuyệt đối không đổi tên hoặc xóa 5 bảng cũ** (`regions`, `projects`, `units`, `bookings`, `payments`) để không làm gãy các API/test đang xanh.
2. **Cắt bớt phần chưa cần thiết để kịp mốc:** Không đập lại cấu trúc backend 4 role thành 2 role ở DB — **chỉ gom/ẩn UI ở Frontend** để giữ đúng luồng `Admin` vs `User (DA)`, tiết kiệm 1 ngày sửa API & test.
3. **Làm việc theo nhánh & merge gọn:** Mỗi người làm trên nhánh riêng, merge qua PR ngắn vào `dev` cuối mỗi ngày.

---

## 2. Phân công chi tiết theo từng người (48h)

| Thành viên | Trách nhiệm chính | Ngày 1 (Hôm nay — Xây & Khóa nền tảng) | Ngày 2 (Ngày mai — Ghép, Test & Chốt mốc) |
|---|---|---|---|
| **Nam (PO)** | **DB Schema (`real_estate_v2`), Seed Data & Kịch bản Demo** | - Chốt & mở rộng `docker/postgres/init.sql` + CSV (`customers`, `project_costs`, cột `inventory_status`, ~150–200 dòng có cài 1–2 điểm biến động bất thường).<br>- Viết **kịch bản 5–6 câu hỏi Demo** (Doanh thu, Chi phí, Lợi nhuận, Tồn kho, Khách hàng) kèm đáp án SQL chuẩn để team đối chiếu. | - Chạy test trực tiếp trên web với kịch bản đã viết.<br>- Kiểm tra lại tài liệu (`README.md`, `WORKLOG.md`, `docs/database_eda.md`) & chuẩn bị nội dung trình bày mốc. |
| **Tùng (Tech Lead)** | **Luồng UI 2 Role, Fork Dashboard & Hạ tầng Deploy** | - Chỉnh UI (`frontend/app/page.tsx`, `WorkspaceFrame.tsx`) theo luồng thẳng: **Login → Chọn Project → Chọn Dashboard → Chat → Xuất** (ẩn tab kỹ thuật với DA/User thường).<br>- Làm nút **"Lưu thành Dashboard mới (Fork)"** khi user chỉnh sửa dashboard của người khác. | - Đẩy DB `real_estate_v2` lên **NeonDB**, deploy Backend lên **Railway**, Frontend lên **Vercel**.<br>- Review & merge code của Nam, Hoàng, Đạt; chạy smoke test E2E. |
| **Hoàng (AI Eng)** | **Semantic Layer & Derived Metrics** | - Ngay khi Nam chốt bảng mới: cập nhật `sample_model()` trong `src/api/workspace.py` và `semantic_model.py` / `semantic_query.py` để map đủ KPI mới (**Lợi nhuận = Doanh thu − Chi phí**, **Tỷ lệ tồn kho**, **Số khách hàng**, **Chi phí**). | - Chạy test toàn bộ KPI mới trên Postgres thật (`pytest`), đảm bảo `EXPLAIN` cost & query `ratio` (`NULLIF`) không lỗi khi lọc vùng/quý. |
| **Đạt (AI Eng)** | **Agent Prompt, Schema RAG & Eval** | - Nối `schema_rag.retrieve_schema_context()` vào `src/agents/semantic_dashboard.py`.<br>- Tinh chỉnh prompt LLM hiểu tự nhiên các từ khóa mới (*lợi nhuận, chi phí, tồn kho, khách hàng*). | - Bổ sung 10–15 case mới theo DB của Nam vào `eval/run_chart_eval.py` (đo **Numeric Accuracy** & **Chart Appropriateness**).<br>- Đảm bảo `analytics_insights.py` sinh câu giải thích biến động khớp 100% số liệu. |

---

## 3. Lịch đồng bộ (2 mốc Check-in bắt buộc)

- **18:00 Ngày 1:** Nam push `init.sql` + CSV mới lên repo → Hoàng & Đạt kéo về map Semantic & Agent. Tùng hoàn tất luồng UI & Fork trên nhánh.
- **14:00 Ngày 2:** Đóng băng code tính năng (**Code Freeze**). Chạy full `ruff`, `pytest`, `eval`, `next build` và test trực tiếp trên link Deploy (Vercel + Railway + NeonDB).
