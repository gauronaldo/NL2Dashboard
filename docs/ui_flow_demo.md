# Dashboard Agent — luồng UI demo NL2Dashboard

> **Luồng chính để nhận xét:** chạy bản Next.js ở `http://localhost:3000` theo [hướng dẫn review lab](review_lab.md). Tài liệu bên dưới mô tả prototype HTML và MVP cũ để so sánh, không phải luồng đánh giá chính hiện tại.

```mermaid
flowchart LR
    A[Chọn fixture và xem catalog] --> B[Xác nhận semantic schema]
    B --> C[Builder: tạo phiên và nhập yêu cầu]
    C --> D{Pipeline xác định}
    D -->|Lỗi hoặc mơ hồ| E[Thông báo mã lỗi và trace]
    E --> C
    D -->|Qua kiểm tra| F[Preview: biểu đồ, nguồn, SQL, trace]
    F -->|Tinh chỉnh| C
    F --> G[HITL: kiểm tra version, metric, phạm vi, cảnh báo]
    G -->|Duyệt đúng version| H[Viewer: lọc trong quyền và xuất HTML]
    G -->|Version cũ| F
    C --> I[Thử tình huống]
    I --> J[Báo cáo JSON: kỳ vọng, thực tế, bước dừng]
```

```mermaid
flowchart LR
    I[Phân tích yêu cầu] --> S[Ánh xạ semantic]
    S --> P[Query plan Pydantic]
    P --> Q[SQL chỉ để kiểm tra]
    Q --> A[sqlglot AST và allowlist]
    A --> R[Quyền demo và chi phí mô phỏng]
    R --> D[Tổng hợp CSV trong phạm vi]
    D --> V[Chọn biểu đồ]
    V --> N[Insight từ số liệu]
```

Ở bản này mỗi bước lỗi dừng pipeline; SQL không chạy trên database. Vai trò chỉ là policy mô phỏng, không phải xác thực thực tế. Kết quả tình huống không đo chất lượng suy luận LLM.

> **Workspace local:** chạy `docker compose up --build` rồi mở <http://localhost:3000> để tạo và duyệt dashboard. Trang demo gốc bên dưới là prototype độc lập trong trình duyệt.

## Mở demo

Mở trực tiếp [demo/index.html](../demo/index.html) bằng Chrome, Edge hoặc Firefox hiện đại. Không cần cài dependency, chạy backend hay cung cấp API key. File HTML chứa toàn bộ CSS, JavaScript, icon SVG, biểu đồ và dữ liệu mẫu; không tải tài nguyên bên ngoài.

Đây là prototype tương tác của vai trò **Builder**. Kết nối PostgreSQL, nhận diện schema và phản hồi agent được mô phỏng. Không thực thi SQL hay kết nối database thật. Chỉ dùng thông tin mẫu trên form; mật khẩu không được lưu hoặc gửi đi. Các chỉ số và nhận định trong dashboard được tính bằng JavaScript từ cùng một fixture, theo bộ lọc hiện tại.

```mermaid
flowchart TD
    A["Form kết nối PostgreSQL"] -->|"Nạp dữ liệu mẫu"| B["Xem schema"]
    B -->|"Chỉnh sửa"| C["Schema 2/3 + Chat 1/3"]
    C -->|"Chat chỉnh sửa"| C
    B -->|"Xác nhận"| D["Bạn muốn xem gì hôm nay?"]
    C -->|"Xác nhận"| D
    D -->|"Gửi yêu cầu"| E["Dashboard 2/3 + Chat 1/3"]
    E -->|"Chat tinh chỉnh"| E
    E -->|"Duyệt & lưu"| F["Dashboard đã duyệt"]
    F -->|"Xuất HTML"| G["File HTML độc lập"]
    F -->|"Chat sửa tiếp"| E
    E -->|"Cuộc trò chuyện mới"| D
    D -->|"Hủy kết nối + xác nhận"| A
    E -->|"Hủy kết nối + xác nhận"| A
```

## 1. Khởi động lần đầu và kết nối

1. App hiển thị form PostgreSQL ở màn hình đầu tiên, kèm tiến trình **Kết nối dữ liệu → Xác nhận schema → Bắt đầu khám phá**.
2. Form có Host, Port, Database, Username, Password và TLS. Thông tin mẫu đã được điền; Password có thể để trống. Host, database, username bắt buộc có nội dung; port nằm trong 1–65535.
3. Bấm **Kết nối dữ liệu mẫu** để nạp schema bán hàng mẫu gồm `customers`, `orders`, `regions`.
4. App hiển thị sơ đồ bảng, cột, khóa, quan hệ một-nhiều và định nghĩa metric doanh thu. Đây là cách hiểu dữ liệu được đề xuất, chưa được người dùng xác nhận.
5. Góc dưới bên phải có **Chỉnh sửa** và **Xác nhận**.

Với sản phẩm thật, bước 3 cần trạng thái đang kết nối, báo lỗi xác thực/mạng/TLS, kiểm tra quyền chỉ đọc, rồi mới introspect metadata được phép. Mỗi doanh nghiệp cần kết nối và phạm vi truy cập riêng; bí mật phải do backend quản lý.

## 2. Xem xét và chỉnh sửa schema

| Thao tác | Kết quả |
| --- | --- |
| Xác nhận | Chấp nhận schema hiện tại và mở màn hình hỏi đáp. |
| Chỉnh sửa | Giữ schema ở 2/3 vùng nội dung; mở chat sửa schema ở 1/3 bên phải. |
| Kéo thanh phân cách | Thay đổi tỷ lệ; vùng schema có thể chiếm 35–75% vùng nội dung. |
| Focus thanh phân cách, dùng ← / → | Chỉnh tỷ lệ bằng bàn phím; Home trả về 2/3–1/3. |
| Chat “Doanh thu phải trừ chiết khấu” | Đổi metric thành `SUM(orders.gross_amount - orders.discount_amount)`, tăng phiên bản schema, hiện thay đổi bên trái. |
| Chat yêu cầu nghiệp vụ khác | Ghi nhận nguyên văn vào phần ghi chú để xem lại; demo thông báo rõ chưa tự sửa cột hoặc quan hệ cho yêu cầu đó. |
| Xác nhận sau sửa | Chấp nhận phiên bản schema và chuyển về chat. |

Chỉnh sửa ở đây áp dụng cho **mô hình ngữ nghĩa**, không thay đổi DDL hay dữ liệu nguồn. Sơ đồ có hai quan hệ: `regions → customers` và `customers → orders`. Chat schema tách khỏi các session tạo dashboard. Định nghĩa doanh thu đã xác nhận được dùng cho các dashboard mới; dashboard đã tồn tại giữ định nghĩa trong phiên của nó.

## 3. Workspace đã kết nối

Thanh bên có nút ẩn/hiện trên header và chứa:

- **Cuộc trò chuyện mới**.
- **Xem lại schema**: mở lại sơ đồ; có thể sửa và xác nhận để trở lại phiên đang mở.
- **Hủy kết nối database**.
- Lịch sử các phiên của đúng host, port và database đang kết nối; bấm để mở lại chat cùng dashboard, bộ lọc, phiên bản và trạng thái duyệt.
- Nút thùng rác ở cuối mỗi hàng lịch sử để **xóa riêng cuộc trò chuyện**.
- **Xóa toàn bộ lịch sử chat**.

**Hủy kết nối** mở hộp thoại xác nhận. **Quay lại** hoặc Escape đóng hộp thoại. **Có, hủy kết nối** lập tức đưa app về form ban đầu, hủy tác vụ mô phỏng còn chờ và bỏ kết nối hiện tại. Lịch sử vẫn được giữ trên trình duyệt, chỉ hiện lại khi kết nối cùng nguồn. Người dùng vẫn phải xác nhận lại schema sau khi kết nối lại.

**Xóa riêng cuộc trò chuyện** mở hộp thoại nêu rõ tên phiên và việc xóa cả chat cùng dashboard trong phiên đó. **Quay lại** hoặc Escape giữ nguyên lịch sử; **Xóa cuộc trò chuyện** chỉ xóa phiên được chọn. Xóa phiên đang mở đưa vùng chat về màn hình bắt đầu; nếu đang xem schema thì vẫn ở schema. Xóa phiên khác giữ nguyên phiên đang mở. Thao tác được lưu vào localStorage.

Khung chat dashboard bắt đầu trực tiếp bằng lịch sử tin nhắn, không có phần tiêu đề và mô tả phía trên.

**Xóa toàn bộ lịch sử chat** yêu cầu xác nhận, xóa mọi phiên và dashboard demo trên trình duyệt, kể cả lịch sử của nguồn đã ngắt kết nối. Kết nối hiện tại và schema được giữ. Nếu đang ở màn hình chat, app chuyển sang cuộc trò chuyện trống.

## 4. Chat mới và tạo dashboard

1. Phiên mới mở màn hình có câu **“Bạn muốn xem gì hôm nay?”**, ô nhập ở giữa và ba gợi ý yêu cầu.
2. Người dùng nhập yêu cầu, bấm gửi hoặc Enter. Shift + Enter xuống dòng. Có thể bấm trực tiếp gợi ý để gửi.
3. App tạo session, hiện trạng thái phản hồi đang xử lý và khóa gửi lặp.
4. Sau phản hồi mẫu, dashboard mở bên trái chiếm 2/3 vùng làm việc; chat tự chuyển về 1/3 bên phải. Tỷ lệ tính trên workspace sau khi trừ sidebar.
5. Lịch sử hội thoại vẫn hiển thị. Session có tiêu đề lấy từ yêu cầu đầu tiên và xuất hiện trong sidebar.

Fixture chỉ có dữ liệu theo quý của năm 2026. Yêu cầu “theo tháng” sẽ có thông báo giới hạn và dùng biểu đồ theo quý. Yêu cầu đầu tiên nạp dashboard mẫu, không phải suy luận NL-to-SQL thực tế.

## 5. Tương tác và tinh chỉnh dashboard

Dashboard có ba KPI: doanh thu, số đơn hàng, giá trị đơn trung bình; biểu đồ doanh thu theo quý; phân bổ theo khu vực; nhận định được tính từ dữ liệu đã lọc. Đơn vị doanh thu là **triệu đồng**; giá trị đơn trung bình là **đồng**. Các tooltip SVG hiển thị giá trị khi di chuột lên cột/điểm.

| Chức năng | Hành vi demo |
| --- | --- |
| Bộ lọc quý và khu vực | Tính lại KPI, biểu đồ và nhận định đồng bộ; lưu bộ lọc theo session. |
| Zoom − / + | Thu/phóng dashboard từ 50% đến 150%; thanh cuộn giữ nội dung có thể tiếp cận. |
| Bấm phần trăm zoom | Trở về 100%. |
| Kéo thanh phân cách | Chỉnh tỷ lệ dashboard/chat như chế độ sửa schema. |
| “Đổi sang biểu đồ đường” / “biểu đồ cột” | Đổi loại biểu đồ doanh thu theo quý. |
| “Chỉ xem miền Bắc quý 2” | Lọc khu vực và quý tương ứng; hỗ trợ cả miền Trung, miền Nam. |
| “Xem cả năm tất cả khu vực” | Bỏ bộ lọc quý và khu vực. |
| “Đổi tiêu đề thành Báo cáo kinh doanh” | Thay tiêu đề dashboard. |
| Yêu cầu ngoài các mẫu trên | Agent báo chưa hỗ trợ, gợi ý câu có thể thử và giữ dashboard hiện tại. |

Demo dùng quy tắc nhận diện từ khóa; nếu một câu chứa nhiều ý, chỉ những quy tắc khớp được áp dụng. Mỗi lần sửa qua chat được hỗ trợ sẽ tăng phiên bản, đưa dashboard về trạng thái chờ duyệt.

## 6. Duyệt, lưu và xuất HTML

Dashboard mới ở trạng thái **Bản xem trước**. Người dùng kiểm tra biểu đồ và bố cục, rồi bấm **Duyệt & lưu**. Trạng thái chuyển thành **Đã duyệt**, bản dashboard được lưu trong localStorage, nút **Xuất HTML** được bật. Quy trình này mô phỏng yêu cầu duyệt dashboard trong PRD.

**Xuất HTML** tải `dashboard-agent-dashboard.html`, chứa bản chụp của dashboard và bộ lọc hiện tại, CSS và SVG nội tuyến. File mở độc lập, có tooltip và nút **In / Lưu PDF**; không chứa chat, mật khẩu, kết nối trực tiếp hay thư viện bên ngoài. Bộ lọc trong file xuất là nhãn của phạm vi dữ liệu đã xuất; muốn lọc tiếp, dùng demo và xuất lại. Có thể dùng zoom của trình duyệt khi xem file xuất.

Chỉnh sửa dashboard qua chat làm mất trạng thái duyệt; người dùng cần duyệt phiên bản mới trước khi xuất tiếp. Đổi bộ lọc trực tiếp là tương tác với dashboard đã duyệt, không thay đổi định nghĩa hoặc bố cục.

## 7. Lưu trạng thái và responsive

- localStorage key `luma-ui-demo-v1` lưu metadata kết nối (host/port/database), schema, xác nhận schema, các phiên chat, dữ liệu cấu hình dashboard và phiên đang mở. Không lưu username hoặc password.
- Reload khi đã xác nhận schema sẽ mở lại workspace. Nếu schema chưa xác nhận, app mở lại bước kiểm tra schema. Khi trình duyệt chặn localStorage, demo vẫn hoạt động trong phiên và báo không lưu được trạng thái.
- Muốn trải nghiệm lại hoàn toàn: xóa lịch sử, hủy kết nối; hoặc xóa key nói trên trong DevTools.
- Trên màn hình rộng, sidebar và hai panel nằm ngang. Dưới 760px, sidebar thành lớp điều hướng đóng/mở, schema/dashboard nằm trên và chat phía dưới. Thanh kéo được ẩn; dashboard có thể cuộn ngang.
- Button và input có nhãn, trạng thái focus; hộp thoại dùng native `dialog` để hỗ trợ focus và Escape; thông báo dùng `role="status"`.

## 8. Kịch bản nghiệm thu demo

1. Mở lần đầu → form kết nối → nạp dữ liệu mẫu → schema đầy màn hình.
2. Chỉnh sửa → kéo tỷ lệ → gửi “Doanh thu phải trừ chiết khấu” → kiểm tra công thức → xác nhận.
3. Tạo dashboard từ gợi ý → kiểm tra tỷ lệ 2/3–1/3 → đổi bộ lọc → kiểm tra số liệu và nhận định.
4. Chat đổi biểu đồ, khu vực, quý, tiêu đề → kiểm tra dashboard thực sự thay đổi.
5. Kiểm tra xuất bị khóa trước duyệt → duyệt & lưu → xuất và mở HTML offline.
6. Tạo session khác → mở lại session cũ → reload → kiểm tra lịch sử và dashboard.
7. Xem lại schema → xác nhận → trở về session đang mở.
8. Hủy kết nối → hủy hộp thoại → vẫn ở workspace; thử lại và xác nhận → trở về form.
9. Kết nối lại đúng nguồn → xác nhận schema → lịch sử cũ xuất hiện; đổi nguồn → lịch sử được tách riêng.
10. Xóa riêng từng phiên: hủy hộp thoại giữ nguyên lịch sử, xác nhận xóa phiên khác giữ phiên đang mở, xóa phiên đang mở trở về chat trống; reload không khôi phục phiên đã xóa.
11. Xóa toàn bộ lịch sử có xác nhận → chat trống, database vẫn kết nối; thử màn hình hẹp và điều khiển bằng bàn phím.
