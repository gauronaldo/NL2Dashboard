# Kịch bản quay live Bất động sản Việt Nam (`real_estate_v2`)

**Trạng thái: kịch bản chuẩn bị, chưa phải video hoặc bằng chứng thực thi.** Giữ video G2 cũ (`nl2dashboard-demo-3min.mp4` trên `real_estate_v1`) làm lịch sử; không gắn nội dung của nó với phiên bản `real_estate_v2` mới.

Trước khi quay, xác nhận commit, dữ liệu `real_estate_v2` (63 tỉnh, 06/2025–12/2025), SQL đối chứng, provider/model còn token và trace; chạy hai lượt live liên tiếp cho các tình huống sẽ quay. Che khóa, token và tài khoản. Chuẩn bị tài khoản `Viewer` có vùng `Miền Trung`. Kiểm tra thực tế các câu lệnh sau; nếu không đạt, sửa hoặc điều chỉnh kịch bản theo kết quả đã xác minh.

| Mốc | Thao tác ghi màn hình trực tiếp |
|---|---|
| 00:00–00:25 | Giới thiệu bài toán Bất động sản (`real_estate_v2`), ngày quay, commit, dữ liệu 63 tỉnh Việt Nam (06/2025–12/2025) và 2 tầng bảo vệ (`dashboard_reader` + RLS). |
| 00:25–01:15 | Kết nối nguồn `real_estate_v2`, nhập câu hỏi tự do về đơn giá/m² bình quân theo tháng, hiển thị trạng thái chờ LLM thật và biểu đồ kết quả. |
| 01:15–01:55 | Tinh chỉnh sang vùng `Miền Trung` và Top 5 quận/huyện; kiểm tra `Scope` và thứ tự dữ liệu trên Canvas. |
| 01:55–02:35 | Mở Drawer **Chi tiết kỹ thuật & SQL**, chỉ rõ các bước Trace (`semantic`, `ast`, `policy`, `sql`, `stats`) và đối chiếu trực tiếp con số với SQL trên PostgreSQL. |
| 02:35–03:00 | Thử yêu cầu ngoài schema (vd: *tỷ suất sinh lời cho thuê theo tháng*); ghi nhận guardrail chặn xác định trước SQL. |
| 03:00–03:50 | Duyệt/xuất bản phiên bản, mở link `/share/[token]` và tài khoản `Viewer (Miền Trung)` kiểm tra đúng bản phát hành, đúng vùng và ẩn chat/SQL. |
| Kết thúc | Nêu giới hạn hiện tại, kết quả validation đã có tại ngày quay và nguồn dữ liệu. |

Giữ bản ghi thô; chỉ cắt thời gian chết, đánh dấu đoạn tăng tốc, không ghép kết quả của phiên khác. Người khác xem lại toàn bộ bản xuất, kiểm tra lời và phụ đề, đơn vị `triệu/m²` / `tỷ VND`, khoảng thời gian `06/2025–12/2025` và trace. Video tối đa 5 phút; chỉ ghi kết quả live hoặc user testing khi đã có bằng chứng thật.
