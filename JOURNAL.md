# Weekly Journal — Team 149

> Ghi lại mỗi tuần: học được gì, khó khăn gì, quyết định gì, kế hoạch tiếp.

---

## Week 1: Chưa xác định - Chưa xác định

### Mục tiêu tuần này

- [x] Xác định bài toán dashboard bằng ngôn ngữ tự nhiên cho lĩnh vực bất động sản.
- [x] Chuẩn bị brief, PRD, luồng giao diện và prototype cho G1.
- [x] Phân biệt vai trò của AI với các kiểm soát xác định trong thiết kế.

### Đã hoàn thành

- Xây dựng tài liệu sản phẩm, sơ đồ luồng giao diện và prototype tương tác.
- Nhận đánh giá G1 tích cực về phạm vi sản phẩm, các guardrail, giao diện và cấu trúc repository.

### Khó khăn & Giải pháp

| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| Cần làm rõ giới hạn giữa prototype và hệ thống dự kiến. | Nêu riêng các thành phần AI, guardrail xác định và giới hạn hiện tại trong tài liệu. | Người đọc có thể đối chiếu khả năng hiện có với mục tiêu sản phẩm. |

### Bài học

- Mô tả rõ giới hạn của prototype giúp đánh giá đúng tiến độ.
- Các kiểm soát truy vấn, phân quyền và phê duyệt cần được thiết kế như logic xác định.

### Kế hoạch tuần sau

- [ ] Cải thiện tài liệu repository và cấu hình ghi log AI theo góp ý G1.
- [ ] Ưu tiên tích hợp LLM vào luồng tạo và chỉnh sửa dashboard, hoàn thiện kiến trúc và đánh giá.

---

## Week 2: Chưa xác định - Chưa xác định

### Mục tiêu tuần này

- [x] Bắt đầu cải thiện tài liệu repository và cập nhật kiến trúc.
- [x] Tích hợp model vào luồng dashboard và chuẩn bị đánh giá thực tế.
- [x] Hoàn thiện lượt đánh giá offline/live ngày 23/11/2026 và ghi nhận bằng chứng hiện tại.

### Đã hoàn thành

- Bổ sung workspace, semantic dashboard và tài liệu hướng dẫn; cập nhật PRD và sơ đồ kiến trúc.
- Tích hợp lựa chọn nhà cung cấp: OpenAI là mặc định, Beeknoee có thể được cấu hình thay thế qua môi trường.
- Chạy đánh giá model Gemini qua Beeknoee với dữ liệu tổng hợp và đối chiếu kết quả PostgreSQL; xác minh sự kiện ghi log tổng hợp trên Phoenix.
- Ngày 23/11/2026: backend đạt 154 kiểm thử, 3 kiểm thử nguồn thứ hai được bỏ qua; đánh giá dashboard đạt 47 trường hợp offline và 6 trường hợp live. Đọc lại 7 trace model thành công; xem [bằng chứng G2](docs/g2_readiness.md).

- Kiểm thử nguồn PostgreSQL thứ hai: 3/3 đạt; toàn bộ backend đạt 157/157, không bỏ qua. Xem [báo cáo](eval/results/second_postgres_20261123.md).

### Khó khăn & Giải pháp

| Khó khăn | Giải pháp | Kết quả |
|----------|-----------|---------|
| Model có thể diễn giải thiếu điều kiện trong yêu cầu dashboard. | Đối chiếu các điều kiện nhận diện được với yêu cầu gốc và yêu cầu xác nhận khi chưa thể kiểm chứng cách hiểu. | Giảm nguy cơ tạo preview từ cách hiểu chưa được người dùng kiểm tra. |
| Lượt live đầu tiên ngày 23/11 có 2/6 tình huống thất bại do câu lệnh model không đúng grammar. | Dùng trace để sửa prompt, giữ nguyên guardrail và lưu cả báo cáo thất bại. | Lượt tiếp theo đạt 6/6; không suy rộng thành bảo đảm chất lượng production. |
| Cần giữ OpenAI là lựa chọn chính trong khi dùng Beeknoee để thử nghiệm. | Tách khóa và chọn nhà cung cấp bằng cấu hình môi trường. | Có thể dùng Beeknoee thay thế mà vẫn giữ cấu hình OpenAI riêng. |

### Bài học

- Kết quả model cần được kiểm tra bằng guardrail và xác nhận của người dùng khi cách hiểu chưa chắc chắn.
- Đánh giá offline và đánh giá model thực cung cấp các loại bằng chứng khác nhau.

### Kế hoạch tuần sau

- [ ] Mở rộng bằng chứng đánh giá và tiếp tục theo dõi các trường hợp diễn giải sai.
- [ ] Ghi lại ngày, kết quả và quyết định mới trong worklog và journal.
- [ ] Tiếp tục ưu tiên workflow dashboard; tạm dừng mở rộng tính năng auth và workspace ngoài phạm vi cần thiết.

---

## Cập nhật 30/11/2026

- Chọn retail/Olist làm hướng demo. Năm case cốt lõi đối chứng SQL trên Olist đạt offline; kết quả không phải live LLM hay kiểm thử người dùng thật.
- Backend đạt 190/190 trong một lượt cục bộ với hai PostgreSQL riêng. Case nguồn thứ hai giúp phát hiện và sửa việc bỏ qua vùng không được semantic model hỗ trợ.
- Đã chuẩn bị kịch bản quay và protocol người dùng; chưa có video live mới, phiên người dùng thật hoặc triển khai công khai. Các bước và bằng chứng còn thiếu nằm trong [bảng theo dõi feedback](docs/feedback_tracking.md).

---

## Cập nhật 01/12/2026 — Chuyển về thuần `real_estate_v2` (Tạm dừng Live LLM do hết token)

- Dừng hoàn toàn hướng Retail/Olist và chuyển toàn bộ backend, frontend, schema PostgreSQL, bộ eval và tài liệu sang chuẩn duy nhất `real_estate_v2` trên dữ liệu thật 63 tỉnh Việt Nam (`data/raw/vietnam_real_estate.csv`, `915.696` dòng sạch, nạp thử `250.000` dòng = `107.1 MB` trên Postgres local), giữ `real_estate_v1` làm kiểm thử hồi quy.
- Chạy kiểm tra cục bộ sau bản sửa cuối (không gọi Live LLM):
  - `ruff check` sạch; `pytest` đạt `208/208` (`0` skipped, branch coverage `85.67%`, bật cả 2 PostgreSQL + `TEST_ACCOUNT_POSTGRES=1`).
  - Frontend (`eslint`, `tsc --noEmit`, `vitest` `5/5`, `next build`) đạt toàn bộ.
  - Offline Eval đạt `100%` chart/governance (`eval/results/chart_eval_report.md`), `20/20` `dashboard_golden.jsonl` (`real_estate_v1`), và `45/45` `real_estate_v2_golden.jsonl` (`eval/results/dashboard_benchmark_20261201T090302969073Z.md`).
  - Kiểm chéo UI end-to-end bằng browser subagent ở chế độ deterministic phát hiện lỗi `donut` + `chiếm 342.2%` cho KPI tỷ lệ (`avg_ppsqm`), đã sửa bằng cờ `additive` trong `analytics_insights.py` và `chart_advisor.py`.
- Các task còn thiếu do hết token LLM và thiếu tích hợp ngoài (Live Eval + LangSmith Trace ID, SMTP/Deploy NeonDB+Railway+Vercel, Video live, ≥ 5 người dùng thật) được ghi rõ trong [bảng theo dõi feedback](docs/feedback_tracking.md).

---

## Cập nhật 02–05/12/2026 — Hoàn thiện UI/UX, Deploy Public & Rà soát Production Readiness

- **Hợp nhất `real_estate_v2` & Hardening (`02/12`, `f4d4e28`, `ef53e66`, `1a40f01`, `5046f0c`):** Đưa toàn bộ nhánh `real_estate_v2`, auth email/reset password, rate limit, LLM quota bền vững và bộ 45 case `real_estate_v2_golden.jsonl` lên `main`; chạy offline đạt `45/45` (`dashboard_benchmark_20261202T053833819098Z.md`).
- **Nâng cấp UI/UX toàn diện (`03/12`, `19b7192`, `d1c0820`, `4eea6b1`, `9a845d9`):**
  - Đồng bộ số `vi-VN` cả backend và frontend (`format_vi_number`, `verify_insight_numbers` bỏ qua `MM/YYYY`).
  - Xây dựng Dark/Light mode (`ThemeToggle`), nút **Chia sẻ** tách riêng kiểu Google Drive + trang công khai `/share/[token]`, Sidebar tắt/mở `0px ↔ 240px`, Topbar tích hợp Agent hỏi nhanh đa project + Thông báo theo ID/phiên bản + User Management, `ContentModal` cô lập popup trong khung Content chính (tránh bị Navbar đè), và làm nổi bật cột đỉnh + đường đứt `<ReferenceLine>` trên biểu đồ.
- **Deploy Public & Rà soát 5 hạng mục (`04–05/12`, `f040a1e`, `7eb77ce`):**
  - Triển khai thành công Frontend (`https://nl2dashboard-p149.vercel.app`) và Backend (`https://backend-production-7de87260.up.railway.app`).
  - Smoke test live trên Vercel/Railway (`HTTP 200 OK`, 0 lỗi console), kiểm toán 5 tầng **Guardrails & Safety**, chạy `eval/run_chart_eval.py` (`1.0` cả 4 metric), `25/25` security/governance unit tests, và mở rộng `eval/cost_benchmark.py` xuất bảng chi phí + độ trễ p50/p95/p99 trong [báo cáo Production Readiness](docs/production_readiness.md).
  - **Vấn đề ghi nhận minh bạch:** Railway đang chạy `APP_ENV=development` (do chưa cấu hình SMTP thật cho `account_mail.py` và `src/main.py` chặn khởi động `APP_ENV=production`); Live LLM Eval & User Testing $\ge 5$ người dùng thật vẫn cần thực hiện sau khi nạp quota LLM và đồng bộ bản build UI mới nhất lên production.
