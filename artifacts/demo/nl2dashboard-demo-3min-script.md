# Kịch bản/phụ đề video demo NL2Dashboard (3 phút)

Thời lượng mục tiêu: 03:00 · Không lời đọc · Phụ đề tiếng Việt gắn trong video và tệp SRT.

## 00:00:00.000 — Câu hỏi kinh doanh không nên chờ nhiều ngày

Một câu hỏi về doanh số có thể mất vài ngày mới thành dashboard. Nhóm phải chờ BI, làm rõ KPI, rà nguồn dữ liệu rồi kiểm tra quyền. Video này đi qua một luồng tạo dashboard có thể kiểm tra trước khi phát hành.

## 00:00:16.364 — Bắt đầu trong workspace của dự án

Người dùng làm việc trong workspace riêng của project. Video dùng bộ dữ liệu bất động sản tổng hợp đã nạp sẵn, không kết nối nguồn doanh nghiệp thật. Các màn hình tiếp theo cho thấy cách Builder xem schema và thống nhất KPI trước khi tạo dashboard.

## 00:00:32.727 — Xác nhận schema và cách tính KPI

Trước khi hỏi agent, Builder xem các bảng, quan hệ và định nghĩa chỉ số. Giá trị đặt mua khác tiền đã thu: một chỉ tính booking còn hiệu lực, một cộng thanh toán theo quý tiền về. Đây là điểm dễ tạo ra hai con số cùng mang tên doanh thu.

## 00:00:49.091 — Yêu cầu mơ hồ được hỏi lại

Builder nhập doanh thu miền Bắc quý hai. Hệ thống chưa tự chọn metric, mà yêu cầu làm rõ giữa giá trị đặt mua và tiền đã thu. Người dùng có thể kiểm tra lựa chọn trước khi số liệu được tạo.

## 00:01:05.455 — Tạo preview có số liệu đối chiếu

Sau khi chọn tiền đã thu, preview hiển thị một nghìn ba trăm triệu đồng. Biểu đồ, quý thanh toán và phạm vi khu vực được nêu cạnh nhau để người xem biết chính xác con số đang trả lời câu hỏi nào.

## 00:01:21.818 — Kiểm tra định nghĩa và SQL hiển thị

Trace trên màn hình hiện ghi không có bước nào nên chưa cho thấy pipeline chi tiết. Với PostgreSQL mẫu, backend kiểm tra schema trong transaction chỉ đọc, chạy EXPLAIN để ước lượng chi phí rồi mới chạy SELECT. Số liệu lấy từ PostgreSQL local.

## 00:01:38.182 — Tinh chỉnh rồi kiểm tra bản mới

Builder yêu cầu đổi biểu đồ cột sang đường. Nhưng với một quý, biểu đồ chỉ có một điểm và chưa cho thấy xu hướng. Hệ thống tạo bản nháp v2 và giữ v1 trong lịch sử; bản mới cần được duyệt trước khi phát hành.

## 00:01:54.545 — Duyệt đúng phiên bản trước khi phát hành

Trước khi phát hành, hộp duyệt cho xem phiên bản, KPI, khu vực, quý, nguồn, đơn vị và công thức. Người duyệt rà lại các thông tin đó rồi xác nhận để Viewer nhận đúng bản đã xem.

## 00:02:10.909 — Bản được duyệt có thể xem lại

Workspace ghi nhận v2 đã phát hành cùng người duyệt. Bản này sẵn sàng cho Viewer; các phiên bản sau tiếp tục qua bước duyệt. Builder có thể xuất HTML của bản đang xem để chia sẻ độc lập.

## 00:02:27.273 — Viewer chỉ nhận dữ liệu trong phạm vi

Ở vai trò Viewer, giao diện chỉ đọc và ghi rõ phạm vi Miền Bắc. Bộ lọc khu vực chỉ có Miền Bắc; bản đã phát hành hiển thị một nghìn ba trăm triệu. Đây là policy mô phỏng trên dữ liệu fixture, chưa thay thế phân quyền production.

## 00:02:43.636 — Từ câu hỏi đến dashboard đáng tin

Luồng này minh hoạ việc làm rõ semantic, xem công thức và SQL, tinh chỉnh dashboard rồi duyệt trước khi phát hành. Dữ liệu là tổng hợp, xử lý local xác định; bản thử chưa đo chất lượng LLM thật và chưa chứng minh bảo mật production.
