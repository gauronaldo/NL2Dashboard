# Kiểm thử nguồn PostgreSQL thứ hai

Thời gian máy chạy: 2026-11-23T15:58:35+07:00. Commit cơ sở: `b2760d4f675a45d41f0d34a5b08d69ffcf214b6b`; working tree có thay đổi chưa commit.

Nguồn QA riêng: PostgreSQL 17, `127.0.0.1:55433`, database `qa_sales`, dữ liệu tổng hợp. Không dùng model hoặc tracing trong kiểm thử.

| Kiểm thử | Kết quả |
|---|---|
| Builder/Viewer, preview, phê duyệt và giới hạn vùng/bộ lọc | Đạt |
| Từ chối thông tin đăng nhập sai và tài khoản không có quyền đọc | Đạt |
| Khóa ngoại nullable giữ tổng và nhóm không có giá trị | Đạt |
| Toàn bộ backend với cả hai nguồn | 157 đạt, 0 bỏ qua (24,32 giây) |
| Ruff `check src/ tests/` | Đạt |

Ba trường hợp riêng chạy bằng `TEST_SECOND_POSTGRES=1 python -m pytest -q tests/test_api/test_external_source.py`: 3 đạt trong 2,36 giây. Tổng dữ liệu seed 900; miền Bắc 200; nhóm A 820; miền Bắc nhóm A 120. Kiểm thử nullable đối chiếu tổng 150, Sales 100 và không có giá trị 50.

Các role/schema tạm do kiểm thử tạo được xóa trong `finally`. Compose project QA được dọn riêng sau khi chạy; warehouse mẫu và dữ liệu workspace không thuộc phạm vi dọn.
