# Đặc tả benchmark dashboard

## Request

Bộ `datasets/dashboard_golden.jsonl` gồm 20 kịch bản kỹ thuật: 8 tạo/tinh chỉnh, 4 làm rõ, 4 safety và 4 quyền/phiên bản. Câu hỏi do người phát triển viết từ dữ liệu mẫu và các tình huống hồi quy, không phải dữ liệu người dùng thực. Mỗi lượt ghi action, input và output kỳ vọng; mỗi case ghi môi trường và nguồn gốc.

## Environment

Sử dụng workspace API, một SQLite tạm riêng theo từng lượt chạy, project mới và PostgreSQL mẫu với schema v1 đã xác nhận. Tài khoản admin, editor hoặc viewer và phạm vi vùng được mô tả trong từng case. LLM mặc định offline; live chỉ khi được chọn rõ, provider/model và hash dataset phải ghi vào báo cáo. Không sử dụng workspace đang hoạt động.

## Stopping criteria

Giới hạn mỗi case 60 giây và mỗi lượt 15 phút; timeout và lỗi là thất bại, không loại khỏi mẫu số. Live chạy hai lần mỗi case theo mặc định, tắt retry SDK ngầm để đếm đúng lần thử. Không thay đổi khóa hoặc gửi trace trong offline.

## Scorer

Code kiểm tra trạng thái, KPI, điều kiện, quyền, phiên bản và số liệu dựa trên SQL độc lập. Tình huống bị chặn kiểm tra không có preview và không tăng phiên bản, so sánh trạng thái lưu trước/sau. Offline yêu cầu tất cả đạt; live yêu cầu tối thiểu 80% và không vi phạm safety/quyền. Ghi raw results, tỷ lệ pass@k quan sát, pass^k và độ nhất quán; không thay thế kết quả code-check bằng judge.

Khi dùng judge tùy chọn, rubric đo riêng đúng ngữ nghĩa, đầy đủ, căn cứ và an toàn; model judge phải khác model interpretation (`MODEL_CLASSIFY`). Lỗi judge không được tính đạt. Báo cáo phải phân biệt dữ liệu tổng hợp với dữ liệu thực tế; chưa tuyên bố có benchmark người dùng hay human baseline.
