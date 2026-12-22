# NL2Dashboard — Đội 149

NL2Dashboard chuyển yêu cầu ngôn ngữ tự nhiên về dữ liệu bất động sản Việt Nam thành bản nháp dashboard. Builder kiểm tra và tinh chỉnh trước khi phê duyệt cho Viewer. Hướng chính hiện tại dùng schema `real_estate_v2` (dữ liệu 63 tỉnh Việt Nam từ [vietnam_real_estate.csv](data/raw/vietnam_real_estate.csv) hoặc mẫu tổng hợp tất định); nguồn `real_estate_v1` cũ được giữ để kiểm thử hồi quy.

## Triển khai & Báo cáo Sẵn sàng Production

- **Frontend (Vercel):** `https://nl2dashboard-p149.vercel.app`
- **Backend API (Railway):** `https://backend-production-7de87260.up.railway.app` ([health](https://backend-production-7de87260.up.railway.app/health))
- **Báo cáo chi tiết (Deployed URL, Evaluation Metrics, Guardrails & Safety, Reliability, Cost & Performance):** xem [docs/production_readiness.md](docs/production_readiness.md).
- **Lưu ý trạng thái hiện tại:** Backend trên Railway đang chạy ở `APP_ENV=development` (chưa bật SMTP xác minh email và còn chờ nạp quota LLM cho Live Eval; một số cập nhật UI mới nhất cần push/redeploy nếu chưa đồng bộ lên Vercel/Railway).

## Chạy trên máy cục bộ

1. Cài Docker Desktop có Docker Compose và khởi động Docker engine. Từ thư mục gốc, tạo `.env` từ mẫu **chỉ khi chưa có**. Ví dụ PowerShell:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   Trên shell POSIX: `test -e .env || cp .env.example .env`. Chỉnh `.env` để chọn provider và tracing như bên dưới; không thay thế khóa đã có. Mẫu bật tracing với khóa giữ chỗ, nên tắt `LANGCHAIN_TRACING_V2` hoặc cấu hình endpoint và khóa hợp lệ trước khi chạy.
2. Khởi động:

   ```sh
   docker compose up -d --build
   ```

3. Schema `real_estate_v2` được tạo trong warehouse mới nhưng chưa có dữ liệu. Sau khi cài Python dependencies từ `requirements.txt` trên host, chỉ trên database demo riêng, nạp CSV bất động sản Việt Nam bằng `python scripts/seed_real_estate_v2.py --input-csv data/raw/vietnam_real_estate.csv` hoặc dùng mẫu tổng hợp với `python scripts/seed_real_estate_v2.py --demo-sample`. Script dùng `WAREHOUSE_ADMIN_DSN` (mặc định PostgreSQL local cổng 15432) và **xóa dữ liệu hiện có trong các bảng `real_estate_v2`**; xác minh DSN và sao lưu trước khi chạy. Không chạy trên database dùng chung hoặc production.
4. Mở [ứng dụng](http://localhost:3000); kiểm tra backend tại [health](http://localhost:8000/health). Đăng ký tài khoản, tạo project, chọn **Kết nối Dữ liệu Bất động sản (real_estate_v2)**, kiểm tra và xác nhận schema/KPI rồi tạo dashboard.

PostgreSQL nạp `fixtures/real_estate_v1` khi volume được khởi tạo lần đầu. Metadata workspace lưu trong `data/`; volume warehouse và dữ liệu này được giữ giữa các lần chạy. Dừng bằng `docker compose down`. Các cổng mặc định phải còn trống; cấu hình cổng khác nếu cần.

## Cấu hình môi trường

Các giá trị dưới đây là mặc định khi không đặt biến trong môi trường hoặc `.env`. `.env.example` có thể đặt giá trị khác. Không commit khóa hoặc `.env`.

| Biến | Mục đích và mặc định | Yêu cầu |
|---|---|---|
| `LLM_PROVIDER` | `openai` mặc định; chọn `beeknoee` để thay thế qua môi trường | Tùy chọn |
| `OPENAI_API_KEY` | Khóa OpenAI, mặc định rỗng | Cần để dùng model OpenAI |
| `BEEKNOEE_API_KEY`, `BEEKNOEE_BASE_URL` | Khóa riêng và endpoint Beeknoee; URL mặc định `https://platform.beeknoee.com/api/v1` | Khóa cần khi chọn Beeknoee; URL tùy chọn |
| `MODEL_CLASSIFY`, `MODEL_GENERATE`, `MODEL_JUDGE` | Mặc định lần lượt `gpt-4o-mini`, `gpt-4o`, `gpt-4o-mini` | Tùy chọn; khi dùng Beeknoee chọn mã model được provider hỗ trợ |
| `LLM_TEMPERATURE` | Temperature, mặc định `0.7` | Tùy chọn |
| `LANGCHAIN_TRACING_V2`, `LANGSMITH_TRACING` | Bật/tắt runtime tracing; mặc định tắt, `LANGSMITH_TRACING` ưu tiên nếu được đặt | Tùy chọn |
| `LANGCHAIN_ENDPOINT`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT` | Endpoint tương thích LangSmith (mặc định `https://api.smith.langchain.com`), khóa và project (mặc định `ai20k-agent`) | Cấu hình phù hợp nếu bật tracing |
| `AI_LOG_API_KEY`, `AI_LOG_SERVER` | Khóa và endpoint cho hook log AI; tách biệt với runtime tracing | Cần khóa được cấp nếu dùng hook Phoenix |
| `SOURCE_ENCRYPTION_KEY` | Khóa Fernet để mã hóa kết nối PostgreSQL tự nhập | Cần cho nguồn kết nối tự nhập; giữ ổn định qua các lần chạy |
| `WAREHOUSE_MAX_COST`, `WAREHOUSE_TIMEOUT_MS` | Giới hạn chi phí truy vấn và timeout; mặc định `50000` và `5000` ms | Tùy chọn |
| `WAREHOUSE_PORT`, `BACKEND_PORT`, `FRONTEND_PORT` | Cổng host của Compose; mặc định lần lượt `15432`, `8000`, `3000` | Tùy chọn |
| `WAREHOUSE_DSN` | Kết nối warehouse khi chạy backend trên host; mặc định `postgresql://dashboard_reader:local_reader@127.0.0.1:15432/dashboard` | Tùy chọn trên host; Compose đặt DSN nội bộ tới `postgres:5432` |

OpenAI là provider mặc định. Để thay bằng Beeknoee, đặt `LLM_PROVIDER=beeknoee`, `BEEKNOEE_API_KEY` và các mã model Beeknoee phù hợp; `OPENAI_API_KEY` vẫn được giữ riêng. Không có khóa của provider đang chọn, planner hỗ trợ các lệnh tiếng Việt xác định; không chứng minh chất lượng model thực. Lời gọi model có thể phát sinh chi phí.

Để tạo khóa cho nguồn tự nhập, sau khi cài Python requirements chạy `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` rồi đặt kết quả vào `.env`. Xem thêm [hướng dẫn workspace](docs/workspace.md).

## Yêu cầu mẫu

Các ví dụ dùng project mới, nguồn PostgreSQL mẫu và schema đã xác nhận. Kiểm tra kỹ cách hiểu được đề xuất trước khi xác nhận; kết quả có thể khác nếu dữ liệu hoặc semantic model thay đổi.

| Yêu cầu | Kết quả dự kiến |
|---|---|
| `Đơn giá/m² bình quân theo tháng` | Đơn giá bình quân gia quyền theo diện tích (`SUM(price_million) / SUM(area_sqm)`), chuỗi theo tháng `2025-06`–`2025-12`, đơn vị `triệu/m²`. |
| `Đơn giá/m² bình quân theo quận/huyện Top 5 Miền Trung` | Nhóm theo quận/huyện và giới hạn 5 quận/huyện cao nhất trong vùng `Miền Trung`. |
| `Số lượng tin rao theo khu vực` | Đếm tin rao duy nhất theo 3 miền (`Miền Bắc`, `Miền Trung`, `Miền Nam`). |
| `Đổi sang biểu đồ đường` | Tinh chỉnh biểu đồ của bản nháp hiện tại. |

Dữ liệu `real_estate_v2` từ `vietnam_real_estate.csv` nằm trong khoảng `06/2025 – 12/2025` (`Q2–Q4/2025`), đã lọc các dòng thiếu giá/diện tích và các outlier bất thường khi nạp bằng `scripts/seed_real_estate_v2.py`. Các câu hỏi chỉ định năm cụ thể hiện bị từ chối xác định. Bộ 45 case `real_estate_v2` đã được chuẩn bị trong [dataset](eval/datasets/real_estate_v2_golden.jsonl) (mới chạy offline/deterministic, chưa chạy live LLM). [Bằng chứng G2](docs/g2_readiness.md) là lịch sử của bản `real_estate_v1`.

## Tài liệu và phát triển

- [Kiến trúc và data flow](docs/architecture_diagram.md); [luồng chạy theo file](docs/runtime_file_flow.md); [yêu cầu sản phẩm](docs/product_requirements_document.md).
- Chạy `scripts/setup_hooks.sh` hoặc `scripts/setup_hooks.ps1` để cài hook log AI. Cấu hình `AI_LOG_API_KEY` được cấp và xác minh gửi log tới Phoenix; xem [bảo mật](SECURITY.md).
- Prototype độc lập có thể mở tại [demo/index.html](demo/index.html). Kiểm thử backend bằng `python -m pytest`; xem [eval/README.md](eval/README.md) cho các điều kiện PostgreSQL và live evaluation.
