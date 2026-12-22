> **Workspace update (19/11/2026):** Trang chủ hiện hỗ trợ đăng nhập, project, thành viên, quyền duyệt và dashboard theo project. Xem [hướng dẫn và giới hạn](workspace.md). Các mô tả Review Lab bên dưới áp dụng cho các route demo cũ.

# Chạy bản thử nghiệm mở rộng NL2Dashboard

## Khởi động local

Yêu cầu Python trong `.venv` của repo và Node.js 22.12.0 (hoặc phiên bản đáp ứng Next.js). Mở hai PowerShell tại thư mục gốc repo:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev
```

Mở `http://localhost:3000`. Next.js chuyển `/backend/*` tới FastAPI cổng 8000. Có thể đặt `BACKEND_URL` trước khi chạy Next.js nếu backend ở địa chỉ khác. Prototype HTML độc lập ở `http://127.0.0.1:8000/demo/index.html`.

## Luồng nhận xét

1. Trang **Dữ liệu**: xem năm bảng mô phỏng, quan hệ và định nghĩa metric. Xác nhận catalog để vào Builder.
2. **Builder**: tạo phiên, thử “Dashboard doanh thu theo khu vực” để thấy lỗi `ambiguous_metric`, rồi hỏi “Tiền đã thu miền Bắc quý 2”. Kết quả mẫu là **1.300 triệu VND**. Xem biểu đồ, nguồn, SQL không thực thi và trace từng bước.
3. Tinh chỉnh qua chat hoặc bộ lọc. Mỗi preview hợp lệ tăng version. Mở hộp HITL để kiểm tra version, metric, phạm vi, số liệu và cảnh báo trước khi duyệt. Duyệt version cũ bằng API trả `409`.
4. **Viewer**: chỉ xem bản đã duyệt, chọn phạm vi miền Bắc/toàn quốc và lọc trong phạm vi được cấp. Viewer miền Bắc không nhận dữ liệu miền khác kể cả khi sửa request trực tiếp. Xuất HTML là ảnh chụp độc lập của số liệu đang xem.
5. **Thử tình huống**: chạy từng kịch bản hoặc toàn bộ, mở trace để xem bước dừng, lọc kết quả và tải JSON. Chạy hai lần với cùng fixture cho cùng expected/actual; thời gian chạy và ID báo cáo có thể khác.

## Ranh giới mô phỏng

- Dữ liệu là CSV/JSON hư cấu trong `fixtures/real_estate_v1/`. Phiên và báo cáo được lưu local ở `data/lab/`, bị Git ignore. Không có PII hay kết nối dữ liệu doanh nghiệp.
- Pipeline phân tích bằng quy tắc, không gọi LLM, LangGraph, Cube.dev hoặc vector store. SQL PostgreSQL được sinh và kiểm tra AST bằng `sqlglot` nhưng **không thực thi**; bộ tổng hợp tính trực tiếp từ query plan đã qua policy và CSV. Chi phí là số dòng mô phỏng, không phải chi phí warehouse.
- Lựa chọn Builder/Viewer trên UI là **policy mô phỏng**, không phải đăng nhập, RBAC/RLS production. Không dùng bản này cho dữ liệu cần bảo vệ.
- Báo cáo tình huống đo khả năng lặp lại, semantic mapping cố định, chặn policy, khớp số liệu fixture và luồng HITL. Đây **không phải** thước đo chất lượng suy luận của LLM thật.

## Kiểm tra kỹ thuật

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests
cd frontend
npm run lint
npm run typecheck
npm run test
npm run build
```

Nhóm API mới là `/api/v1/lab` (catalog, sessions, messages, approve, viewer, scenarios, evaluate, reports). API MVP cũ vẫn hoạt động. Chạy local chỉ ghi file phiên/báo cáo trong `data/lab/`; không deploy hoặc gọi dịch vụ ngoài.
