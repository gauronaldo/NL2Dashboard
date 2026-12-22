# NL2Dashboard — Brief

**Mã đề:** DATA-16<br>
**Đội:** P-149<br>
**Ngày:** 17/11/2026

## Bài toán

Lãnh đạo và quản lý doanh nghiệp bất động sản cần theo dõi KPI như doanh số, số giao dịch và hiệu quả theo khu vực, nhưng phải chờ đội BI dựng dashboard trên Looker hoặc Power BI trong nhiều ngày. Khi tự khai thác dữ liệu, họ gặp schema nhiều bảng khó hiểu, định nghĩa metric không thống nhất giữa phòng ban và rủi ro lấy nhầm số liệu hoặc truy vấn quá tốn kém.

## Người dùng mục tiêu

| Vai trò | Nhu cầu | Đo bằng |
|---|---|---|
| **Builder** — Data/Business Analyst hoặc trưởng bộ phận | Tạo, kiểm tra, tinh chỉnh và duyệt dashboard KPI từ yêu cầu nghiệp vụ. | Thời gian từ yêu cầu đến bản xem trước; tỷ lệ dashboard được duyệt không cần làm lại. |
| **Viewer** — lãnh đạo hoặc quản lý khu vực | Xem dashboard đã xuất bản, lọc dữ liệu trong đúng phạm vi quyền được cấp. | Thời gian tìm được KPI cần xem; không có dữ liệu ngoài phạm vi quyền. |

## Giải pháp

**NL2Dashboard** chuyển yêu cầu ngôn ngữ tự nhiên thành dashboard KPI nhiều biểu đồ, cho phép Builder tinh chỉnh qua hội thoại và bắt buộc duyệt trước khi lưu/xuất bản.

- Hiểu yêu cầu, chọn metric/dimension theo semantic layer.
- Sinh kế hoạch truy vấn, kiểm tra SQL AST, RBAC/RLS và chi phí quét trước khi chạy.
- Đề xuất biểu đồ, bố cục và các insight có số liệu truy xuất được.
- Hiển thị cảnh báo, kết quả và nguồn dữ liệu để Builder kiểm tra trước khi duyệt.
- Cho Viewer xem dashboard đã xuất bản trong phạm vi dữ liệu được phân quyền.

## Vì sao cần AI

Ngôn ngữ người dùng không đồng nhất với tên bảng, cột hay định nghĩa KPI trong warehouse. LLM/LangGraph cần thiết để hiểu ý định, ánh xạ yêu cầu vào semantic layer, lập kế hoạch truy vấn, đề xuất biểu đồ và hỗ trợ tinh chỉnh đa lượt có ngữ cảnh. AI **không** tự quyết định các kiểm soát rủi ro: việc chặn SQL nguy hiểm, áp dụng RBAC/RLS, giới hạn chi phí, tính số liệu và kiểm tra insight được thực hiện bằng quy tắc hoặc code xác định.

## Không làm (Non-goals)

- Không cho phép ghi, sửa hoặc xoá dữ liệu nguồn từ ứng dụng.
- Không tự lưu hoặc xuất bản dashboard khi Builder chưa duyệt.
- Không kết nối trực tiếp với dữ liệu sản xuất nhạy cảm trong MVP; demo/eval dùng dữ liệu công khai, mô phỏng hoặc đã ẩn danh.
- Không hỗ trợ mọi database, SQL dialect hay mọi loại biểu đồ trong phiên bản đầu.
- Không triển khai chia sẻ, lịch cập nhật tự động hoặc quản trị người dùng đầy đủ trong P0.

## Đo thành công bằng gì

- Builder nhận được bản xem trước dashboard tiêu chuẩn trong **≤ 60 giây** với dữ liệu demo/benchmark.
- **100%** truy vấn vượt ngưỡng chi phí, sai cú pháp hoặc vượt quyền trong bộ test bị chặn trước khi thực thi.
- **100%** số liệu trong insight/annotation của bộ eval có thể đối chiếu với kết quả truy vấn đã chạy.
