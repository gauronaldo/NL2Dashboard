# Bằng chứng hoàn thiện G1 trước G2 — Team 149

Ngày kiểm tra: **23/11/2026** (Asia/Saigon). Phạm vi: prototype cục bộ, dữ liệu bất động sản tổng hợp.

## Những phần đã hoàn thiện

- Khôi phục planner LLM cho tạo/chỉnh sửa dashboard. Đề xuất có cấu trúc đi qua kiểm tra xác định; điều kiện không được hỗ trợ bị chặn, cách hiểu chưa kiểm chứng cần Builder xác nhận trước preview.
- Xác nhận dùng lại câu lệnh đã lưu, không gọi model lần nữa. Nhóm theo dự án chỉ dùng chiều đã xác nhận; các lượt chỉnh sửa giữ bộ lọc, quý và chiều nhóm. Quyền theo vùng, giới hạn chi phí và phê duyệt vẫn thuộc backend.
- OpenAI là provider mặc định; Beeknoee/Gemini được chọn qua môi trường. Các khóa hiện có không bị sửa. Thiếu khóa được chọn không lấy khóa provider khác; SDK không tự đổi endpoint OpenAI qua biến môi trường phụ.
- Tracing tuân theo cấu hình: `LANGSMITH_TRACING` được ưu tiên nếu đặt rõ, nếu không dùng `LANGCHAIN_TRACING_V2`. Compose đồng bộ hai giá trị; kiểm thử offline tắt tracing và khóa model.
- README, PRD, sơ đồ kiến trúc, hướng dẫn và nhật ký đã được đồng bộ. Tiếp tục tạm dừng mở rộng auth/workspace ngoài nhu cầu dashboard.

## Kết quả kiểm tra

| Kiểm tra | Kết quả |
|---|---|
| Backend `python -m pytest -q tests/` | 154 đạt, 3 bỏ qua |
| Ba kiểm thử bỏ qua | Cần `TEST_SECOND_POSTGRES` cho nguồn PostgreSQL thứ hai; không phải kiểm thử warehouse mẫu |
| Lint `ruff check src/ tests/` | Đạt |
| Prototype `node --test demo/schema.test.cjs` | 10/10 đạt |
| Tracing trong SDK và Compose | 4 tổ hợp ưu tiên bật/tắt đạt ở mỗi lớp |
| Đánh giá dashboard offline | 47/47 đạt |
| Đánh giá Gemini qua Beeknoee | 6/6 tình huống đạt, 7 lời gọi model |
| Đối chiếu dữ liệu | Giao dịch miền Bắc theo dự án: Hà Nội Riverside = 3, khớp SQL PostgreSQL trực tiếp |
| Runtime tracing | Đọc lại 7 trace ChatOpenAI từ dịch vụ; không có lỗi lời gọi model |

[Báo cáo live đạt](../eval/results/dashboard_report_20261123T084814509688Z.md) chứa commit, trạng thái working tree và mã run/trace. Model dùng trong lượt này: `google/gemini-3.5-flash-lite`.

[Lượt live đầu tiên](../eval/results/dashboard_report_20261123T084639754925Z.md) có 2 tình huống thất bại do cách diễn đạt không phù hợp grammar của planner. Prompt đã được sửa dựa trên trace; guardrail không bị nới để bỏ qua lỗi. Cả hai báo cáo được giữ lại.

## Giới hạn và việc còn theo dõi

- Kết quả live dựa trên dữ liệu tổng hợp và một bộ tình huống nhỏ; chưa đánh giá chất lượng OpenAI bằng lời gọi thật hoặc bảo đảm chất lượng production.
- Người dùng vẫn phải đọc kỹ yêu cầu gốc và cách hiểu khi được hỏi xác nhận. Xác nhận sai có thể chấp nhận thiếu điều kiện mà hệ thống chưa tự nhận diện được.
- Hook pre-push và cấu hình khóa Phoenix hiện có; ảnh cung cấp trước đó chứng minh một sự kiện tổng hợp được nhận. Đây không phải bằng chứng mọi phiên làm việc được ghi tự động. Không gửi thêm sự kiện tổng hợp trong đợt này.
- Nguồn PostgreSQL thứ hai đã kiểm thử bằng dữ liệu tổng hợp; chưa triển khai production. Ngày bắt đầu/kết thúc tuần trong journal vẫn chưa xác định.
- Chưa có yêu cầu của ban tổ chức được ghi nhận cho việc tải tài liệu lên Google Drive; giữ mục này ở trạng thái có điều kiện.

## Cập nhật nguồn PostgreSQL thứ hai — 23/11/2026

Nguồn QA PostgreSQL độc lập đã được kiểm thử: **3/3 đạt**; chạy lại toàn bộ backend với cả hai nguồn đạt **157/157**, không bỏ qua. CI đã cấu hình chạy các kiểm thử này. Xem [báo cáo chi tiết](../eval/results/second_postgres_20261123.md). Các số 154 đạt và 3 bỏ qua ở bảng trên là kết quả trước khi có nguồn QA.

## Checklist gate tiếp theo — 23/11/2026

| Yêu cầu | Bằng chứng |
|---|---|
| Components và data flow | [Kiến trúc](architecture_diagram.md); [luồng chạy theo file](runtime_file_flow.md) |
| Ít nhất 10 PR merged | 12 PR đã merge: [#1](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/1), [#2](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/2), [#3](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/3), [#4](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/4), [#6](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/6), [#7](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/7), [#9](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/9), [#10](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/10), [#11](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/11), [#12](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/12), [#13](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/13), [#14](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/pull/14). Đếm trên toàn repo, không chỉ nhánh main. |
| README setup, env, sample queries | [README](../README.md) |
| Ít nhất 5 case manual với output thực tế | [6 case UI có ảnh và đối chứng SQL](../eval/results/gate_ui_20261123.md), thao tác bởi agent; chủ dự án xác nhận được tính là manual test. |

CI của PR #14 [đã thành công](https://github.com/AI20K-Build-Phase-Cohort-5/P-149/actions/runs/45158433551) tại commit `50b90d0`. Đây không phải kết quả CI cho các thay đổi tài liệu chưa commit hiện tại.
