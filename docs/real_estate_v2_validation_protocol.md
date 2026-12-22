# Quy trình validation Bất động sản Việt Nam (`real_estate_v2`) — G3/G4

**Trạng thái: chuẩn bị; chưa có phiên người dùng thật hoặc kết quả đo.** Chỉ thực hiện sau khi bản triển khai có LLM thật được phê duyệt và kiểm tra. Các case UI G2 do agent thao tác và lượt kiểm thử local deterministic không được tính vào số người tham gia.

## Người tham gia và chuẩn bị

- Tuyển 7 người ngoài nhóm phát triển để có ít nhất 5 phiên hoàn chỉnh; mục tiêu 3 BA/DA và 2 người làm kinh doanh, phân tích hoặc môi giới bất động sản. Ghi rõ nếu thành phần thực tế khác.
- Mỗi phiên 25–35 phút, dùng URL triển khai, dữ liệu `real_estate_v2` (63 tỉnh Việt Nam, 06/2025–12/2025) và tài khoản riêng. Ghi commit, ngày giờ, phiên bản dữ liệu, model và cấu hình; không ghi mật khẩu hoặc token.
- Giải thích mục đích, cách sử dụng và thời gian lưu dữ liệu; xin đồng ý trước khi ghi hình. Không đưa dữ liệu cá nhân hoặc dữ liệu nhạy cảm vào prompt.
- Người điều phối đưa mục tiêu nghiệp vụ, không đọc sẵn prompt hoặc chỉ cách thao tác. Khi hỗ trợ, ghi thời điểm và nội dung hỗ trợ.

## Nhiệm vụ

1. Tạo dashboard theo dõi xu hướng đơn giá/m² bình quân hoặc số lượng tin rao theo tháng; xác định đơn vị và phạm vi thời gian dữ liệu (`06/2025 – 12/2025`).
2. Tinh chỉnh sang vùng `Miền Trung` và tìm Top 5 quận/huyện có đơn giá/m² bình quân cao nhất.
3. Hỏi chung chung về *"giá bất động sản"* hoặc *"giá nhà đất"* theo loại hình, giải thích lựa chọn giữa `Đơn giá/m² bình quân`, `Giá rao trung bình` và `Tổng giá trị rao bán` khi hệ thống yêu cầu làm rõ.
4. Thử hỏi một chỉ số ngoài dữ liệu (ví dụ *tỷ suất sinh lời cho thuê* hoặc *lãi suất vay*) để kiểm tra phản hồi từ chối, sau đó duyệt một phiên bản hợp lệ và tạo bản nháp mới.
5. Dùng tài khoản `Viewer` đã được cấp vùng `Miền Trung`, mở bản phát hành (hoặc link `/share/[token]`) và kiểm tra phạm vi dữ liệu được xem.

Người điều phối đối chiếu các kết quả định lượng với SQL đã chuẩn bị độc lập; không tiết lộ đáp án trước khi người tham gia hoàn thành. Ghi cả lỗi hệ thống, hiểu nhầm, thời gian chờ và kết quả bất ngờ.

## Phiếu ghi phiên

Mã người tham gia: ___ · Vai trò/nghiệp vụ: ___ · Ngày giờ: ___ · Bản ứng dụng/dataset: ___ · Đồng ý ghi hình: có / không.

| Nhiệm vụ | Tự hoàn thành / Có hỗ trợ / Không hoàn thành | Thời gian | Hỗ trợ và điểm vướng | Nhận xét nguyên văn đã ẩn danh |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |

Hỏi thêm: điều gì khó hiểu nhất, bạn tin hoặc không tin con số vì sao, và bạn muốn thay đổi điều gì đầu tiên? Ghi riêng sự cố quyền hoặc phiên bản; không công bố dữ liệu nhận dạng.

## Tổng hợp

Báo cáo số người mời, số phiên hoàn chỉnh, vai trò, số người tự hoàn thành từng nhiệm vụ, thời gian, số lượt hỗ trợ, lỗi và trích dẫn ẩn danh. Mục tiêu là tối thiểu 5 phiên, 4/5 tự hoàn thành mỗi nhiệm vụ, không lộ dữ liệu ngoài quyền hoặc nhầm bản nháp với bản phát hành. Nếu không đạt, ghi đúng kết quả; sửa lỗi chặn và kiểm tra lại với ít nhất hai người bị ảnh hưởng, trình bày riêng trước và sau sửa.
