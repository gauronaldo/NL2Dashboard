> **Workspace update (19/11/2026):** Trang chủ hiện hỗ trợ đăng nhập, project, thành viên, quyền duyệt và dashboard theo project. Xem [hướng dẫn và giới hạn](workspace.md). Các mô tả Review Lab bên dưới áp dụng cho các route demo cũ.

# PRD — NL2Dashboard

**Mã đề:** DATA-16<br>
**Đội:** P-149<br>
**Phiên bản:** Gate 1 · 17/11/2026

> **Trạng thái workspace:** Next.js và FastAPI cung cấp luồng workspace với PostgreSQL mẫu, semantic model được xác nhận, preview, phê duyệt và Viewer theo vùng. Khi cấu hình `OPENAI_API_KEY` cho OpenAI mặc định hoặc `BEEKNOEE_API_KEY` với `LLM_PROVIDER=beeknoee`, planner gọi LLM để diễn giải yêu cầu trước khi kiểm tra bằng logic xác định. Ngày 23/11/2026, sáu tình huống live với Gemini qua Beeknoee đã đạt, gồm luồng hai lượt đối chiếu PostgreSQL; bảy trace model đã được đọc lại trên dịch vụ tracing. Đây là bằng chứng trên dữ liệu tổng hợp, không đại diện cho chất lượng tổng thể. Sự kiện hook Phoenix tổng hợp đã được xác minh riêng trước đó. Xem [báo cáo đánh giá](../eval/results/dashboard_report_20261123T084814509688Z.md), [kiến trúc](architecture_diagram.md) và [hướng dẫn workspace](workspace.md).
>
> **Review Lab (18/11/2026):** `/api/v1/lab` dùng CSV/JSON mô phỏng và pipeline quy tắc cho catalog, preview, trace, duyệt phiên bản và Viewer theo vùng. Xem [hướng dẫn chạy và giới hạn](review_lab.md). Các yêu cầu Cube.dev, warehouse production, đăng nhập production, dry-run production và deploy bên dưới vẫn là dự kiến.

## Phạm vi Review Lab đã triển khai để nhận xét

| Hạng mục | Bản chạy thử hiện tại | Còn cần cho hệ thống thật |
|---|---|---|
| Hiểu yêu cầu | Quy tắc tiếng Việt, metric từ catalog và hỏi lại “doanh thu” mơ hồ; ghi trace từng bước. | LLM/agent, đánh giá suy luận trên dữ liệu ngoài fixture. |
| Truy vấn và số liệu | Query plan Pydantic; SQL PostgreSQL để đọc và kiểm tra AST, **không thực thi**; tính từ CSV sau khi áp phạm vi. | Warehouse, semantic layer thực, dry-run và đối chiếu SQL với kết quả thực thi. |
| Quyền và chi phí | Vai trò demo `Builder`, `Viewer miền Bắc`, `Viewer toàn quốc`; ngưỡng dòng mô phỏng. | Xác thực, RBAC/RLS gắn danh tính, ước lượng quét và kiểm soát chi phí thực. |
| Duyệt và xem | Preview nhiều lượt, phiên bản, duyệt đúng version, Viewer chỉ xem bản duyệt; JSON local. | Lưu trữ giao dịch, audit, chia sẻ và vận hành production. |
| Đánh giá | Tình huống cố định và báo cáo đối chiếu số liệu, lỗi, trace. | Benchmark ngoài fixture và chỉ số chất lượng LLM thật. |

Các tỷ lệ từ bộ tình huống phản ánh **độ khớp của pipeline xác định với fixture cố định**, không phải độ chính xác LLM. Bộ dữ liệu không chứa PII hoặc dữ liệu doanh nghiệp thật.

## 1. Bối cảnh & Mục tiêu

Lãnh đạo và quản lý doanh nghiệp bất động sản cần theo dõi KPI như doanh số, số giao dịch và hiệu quả theo khu vực. Việc yêu cầu đội BI dựng dashboard thủ công trên Looker hoặc Power BI mất nhiều ngày, trong khi dữ liệu doanh nghiệp thường có schema phức tạp, tên cột khó hiểu, data drift và các định nghĩa metric không thống nhất.

NL2Dashboard là ứng dụng web giúp người dùng chuyển yêu cầu ngôn ngữ tự nhiên thành dashboard KPI. Sản phẩm dùng semantic layer để chọn metric/dimension, dùng agent để lập kế hoạch và hỗ trợ tinh chỉnh, đồng thời thực thi kiểm soát xác định trước khi truy vấn dữ liệu.

Mục tiêu MVP:

- Hỗ trợ hai vai trò Builder và Viewer.
- Tạo dashboard nhiều biểu đồ từ yêu cầu ngôn ngữ tự nhiên; Builder có thể tinh chỉnh qua hội thoại.
- Chỉ lưu/xuất bản sau khi Builder xem preview và duyệt rõ ràng.
- Chặn truy vấn sai cú pháp, vượt quyền hoặc vượt ngưỡng chi phí trước khi thực thi.
- Bảo đảm số liệu/insight hiển thị có thể đối chiếu với kết quả truy vấn.

## 2. User personas

| Vai trò | Mô tả | Mục tiêu chính | Quyền hạn |
|---|---|---|---|
| **Builder** | Data/Business Analyst hoặc trưởng bộ phận hiểu KPI và chịu trách nhiệm xác nhận dashboard. | Nhanh chóng tạo dashboard đúng ý, kiểm tra SQL/cảnh báo/bố cục rồi lưu phiên bản được duyệt. | Tạo và tinh chỉnh dashboard; xem preview, metadata truy vấn và cảnh báo; duyệt/lưu dashboard trong phạm vi được cấp quyền. |
| **Viewer** | Lãnh đạo, quản lý khu vực hoặc người tiêu thụ báo cáo. | Xem KPI và lọc dashboard đã xuất bản để ra quyết định. | Chỉ xem dashboard đã xuất bản và dữ liệu thuộc phạm vi RBAC/RLS của mình; không chỉnh sửa, duyệt hay xuất bản. |

## 3. User stories

| Ưu tiên | User story | Tiêu chí chấp nhận tóm tắt |
|---|---|---|
| P0 | Là **Builder**, tôi muốn nhập yêu cầu bằng ngôn ngữ tự nhiên để nhận dashboard KPI, để không cần chờ đội BI dựng thủ công. | Hệ thống hiển thị trạng thái xử lý, kết quả hoặc lỗi rõ ràng. |
| P0 | Là **Builder**, tôi muốn xem preview cùng biểu đồ, phạm vi dữ liệu và cảnh báo trước khi lưu, để kiểm tra dashboard có phù hợp. | Không thể lưu/xuất bản khi chưa bấm duyệt. |
| P0 | Là **Builder**, tôi muốn hệ thống chặn truy vấn sai, vượt quyền hoặc vượt chi phí, để không gây rủi ro cho warehouse. | Truy vấn bị chặn không được thực thi; UI nêu lý do và hướng xử lý. |
| P0 | Là **Viewer**, tôi muốn xem dashboard đã xuất bản trong phạm vi quyền của mình, để theo dõi KPI an toàn. | Viewer không thấy chức năng chỉnh sửa/duyệt; dữ liệu được áp dụng phạm vi quyền. |
| P1 | Là **Builder**, tôi muốn tinh chỉnh dashboard qua hội thoại, để đổi phạm vi, metric hoặc loại biểu đồ mà không phải làm lại từ đầu. | Thay đổi được phản ánh ở bản xem trước và cần duyệt lại trước khi lưu. |
| P1 | Là **Builder**, tôi muốn xem nguồn/lineage và cảnh báo chất lượng dữ liệu, để đánh giá độ tin cậy của kết quả. | Dashboard hiển thị metadata hoặc thông báo giới hạn có thể truy xuất. |
| P2 | Là **Builder**, tôi muốn chia sẻ hoặc lập lịch cập nhật dashboard, để phân phối báo cáo định kỳ. | Chỉ xem xét sau khi luồng P0/P1 ổn định. |

## 4. Luồng chính (happy path)

1. Người dùng đăng nhập; hệ thống xác định vai trò và phạm vi dữ liệu.
2. Builder mở dashboard trống và nhập yêu cầu, ví dụ: “Dashboard doanh số theo khu vực và quý”.
3. Agent trích xuất ý định, metric, dimension, bộ lọc và tham chiếu semantic layer.
4. Hệ thống lập kế hoạch truy vấn, sinh SQL hoặc semantic query, rồi kiểm tra AST, RBAC/RLS và chi phí dự kiến.
5. Nếu đạt kiểm tra, hệ thống truy vấn warehouse, kiểm tra chất lượng dữ liệu phù hợp và tạo dữ liệu biểu đồ.
6. Agent đề xuất biểu đồ/bố cục; ứng dụng hiển thị preview, nguồn dữ liệu, insight và mọi cảnh báo.
7. Builder tinh chỉnh qua hội thoại nếu cần; mỗi thay đổi tạo phiên bản preview mới.
8. Builder xem lại và bấm **Duyệt & lưu**. Dashboard mới được xuất bản cho Viewer theo quyền.
9. Viewer mở dashboard đã xuất bản, xem KPI và áp dụng các bộ lọc được cho phép.

## 5. Human-in-the-loop

| Hành động/rủi ro | Thông tin hiển thị cho Builder | Xác nhận cần thiết |
|---|---|---|
| Chạy truy vấn có chi phí ước tính cao nhưng chưa vượt ngưỡng | Ước lượng dữ liệu quét, phạm vi thời gian, metric/dimension và cảnh báo. | Builder xác nhận trước khi chạy nếu sản phẩm cho phép ngoại lệ theo chính sách. |
| Lưu hoặc xuất bản dashboard | Bố cục, loại biểu đồ, bộ lọc, nguồn/lineage khả dụng, cảnh báo chất lượng dữ liệu và phiên bản dashboard. | Bắt buộc bấm **Duyệt & lưu**. |
| Tinh chỉnh làm thay đổi định nghĩa/bố cục | Phần thay đổi so với phiên bản đã duyệt và cảnh báo liên quan. | Phiên bản mới trở lại trạng thái chờ duyệt. |

Các truy vấn sai cú pháp, vượt quyền hoặc vượt hard limit chi phí không có cơ chế “bỏ qua” bằng prompt hay xác nhận UI; hệ thống phải chặn bằng code trước khi thực thi.

## 6. Xử lý lỗi & giới hạn

| Tình huống | Hành vi mong đợi |
|---|---|
| Yêu cầu mơ hồ/không ánh xạ được metric | Yêu cầu người dùng làm rõ và gợi ý metric, khoảng thời gian hoặc ví dụ được hỗ trợ. |
| SQL sai định dạng hoặc có thao tác không được phép | Không thực thi; thông báo lỗi và tạo lại kế hoạch an toàn nếu có thể. |
| Truy vấn vượt quyền, không có RLS hợp lệ hoặc vượt ngưỡng chi phí | Chặn trước khi chạy, nêu lý do và đề nghị thu hẹp dữ liệu/chọn metric khác. |
| Warehouse, semantic layer hoặc mạng không phản hồi | Hiển thị trạng thái lỗi có thể thử lại; không tạo insight/số liệu suy đoán. |
| Kết quả rỗng, thiếu dữ liệu hoặc phát hiện drift/outlier | Hiển thị trạng thái rỗng/cảnh báo và phạm vi dữ liệu đã kiểm tra. |
| LLM trả cấu trúc không hợp lệ hoặc không chắc chắn | Kiểm tra schema đầu ra; thử lại có kiểm soát hoặc trả thông báo không thể hoàn tất. |

Giới hạn MVP: không cam kết hỗ trợ mọi warehouse/dialect, không thay thế xác nhận nghiệp vụ của Builder, và không cho phép ghi dữ liệu nguồn.

## 7. Dữ liệu

- **Demo:** dữ liệu bán hàng mô phỏng/fixture để trình diễn luồng Builder, biểu đồ và trạng thái duyệt.
- **Eval/benchmark:** BIRD-SQL, Spider 2.0, TPC-H, TPC-DS và Olist Warehouse hoặc các subset được phép sử dụng.
- **Dữ liệu doanh nghiệp:** chỉ dùng khi đã được cấp quyền và ẩn danh phù hợp; không đưa bí mật, PII hoặc dữ liệu sản xuất nhạy cảm vào repository, prompt log hay demo công khai.
- **Nguồn chuẩn của metric:** semantic layer (dự kiến Cube.dev) hoặc data contract được kiểm soát; hệ thống hiển thị giới hạn khi không tìm được định nghĩa đáng tin cậy.

## 8. Tech stack

| Lớp | Công nghệ | Trạng thái |
|---|---|---|
| Frontend | Next.js | Giao diện workspace và Builder local. |
| Backend API | Python, FastAPI | API workspace và dashboard. |
| Agent | LangGraph, LLM provider | Luồng tạo và tinh chỉnh dashboard; xác nhận trạng thái LLM bằng kiểm thử tích hợp. |
| Dữ liệu | PostgreSQL, SQLite, CSV/JSON | PostgreSQL chứa warehouse mẫu, SQLite lưu metadata workspace; Review Lab dùng fixture. |
| Guardrails | SQL AST, phạm vi truy cập, giới hạn chi phí, HITL | Backend thực thi các kiểm soát; cần đánh giá và hoàn thiện cho production. |
| Tương lai | Cube.dev, warehouse đám mây, vector DB, deployment | Các lựa chọn dự kiến, chưa cam kết triển khai. |

## 9. Known Ambiguities

| Nội dung chưa chốt | Cách chốt dự kiến |
|---|---|
| Warehouse, dialect SQL và semantic model MVP | Chọn một dataset/warehouse demo và data contract trước khi triển khai integration. |
| Provider/model LLM, vector DB và chiến lược retrieval | So sánh theo chi phí, chất lượng và khả năng chạy eval; ghi quyết định trong ADR/PR cùng code. |
| Cơ chế xác thực, định nghĩa role và policy RBAC/RLS | Xác định theo nguồn dữ liệu demo trước khi mở quyền cho Viewer. |
| Ngưỡng chi phí, timeout và ngoại lệ cần Builder xác nhận | Thiết lập từ quy mô dataset demo; kiểm thử thành guardrail có mã nguồn. |
| Data quality/drift checks và contract cho insight | Chốt metrics, output schema và acceptance tests trước khi bật insight tự sinh. |
| Persistence, chia sẻ và lịch cập nhật | Để sau P0/P1; không thuộc phạm vi MVP Gate 1. |

> PRD được cập nhật cùng code khi stack, luồng hoặc policy thay đổi. Khi mâu thuẫn, code và các quyết định được ghi nhận trong ADR là nguồn kỹ thuật cần kiểm chứng trước.
