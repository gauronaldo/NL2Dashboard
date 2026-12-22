# EDA Database hiện tại — `real_estate_v1` (PostgreSQL Warehouse)

> **Mục đích:** Giúp team nắm rõ cấu trúc, quy mô dữ liệu thực tế, các "bẫy" SQL đã cài sẵn và những khoảng trống cần mở rộng trước Demo Day.

---

## 1. Sơ đồ quan hệ & Quy mô dữ liệu hiện tại

Schema hiện tại nằm trong [docker/postgres/init.sql](../docker/postgres/init.sql) (dữ liệu seed từ [fixtures/real_estate_v1/](../fixtures/real_estate_v1/)), gồm **5 bảng** theo mô hình snowflake đơn giản:

```mermaid
erDiagram
    regions ||--o{ projects : "region_id"
    projects ||--o{ units : "project_id"
    units ||--o{ bookings : "unit_id"
    bookings ||--o{ payments : "booking_id"
```

| Bảng | Số dòng | Khóa chính | Khóa ngoại | Các cột dữ liệu |
|---|---:|---|---|---|
| `regions` | **3** | `region_id` | — | `region_name` (`Miền Bắc`, `Miền Trung`, `Miền Nam`) |
| `projects` | **3** | `project_id` | `region_id` | `project_name` (`Hà Nội Riverside`, `Đà Nẵng Bay`, `Sài Gòn Central`) |
| `units` | **6** | `unit_id` | `project_id` | `list_price_million` (từ `900` đến `2.000` triệu VND) |
| `bookings` | **8** | `booking_id` | `unit_id` | `quarter` (`Q1`–`Q4`), `status` (`active` / `cancelled`), `booking_value_million` |
| `payments` | **11** | `payment_id` | `booking_id` | `quarter` (`Q1`–`Q4`), `amount_million` |

**Tổng cộng:** 5 bảng, **31 bản ghi** mẫu.

---

## 2. Độ phức tạp & Các "bẫy nghiệp vụ" đang mô phỏng

Dù ít dòng, schema hiện tại được thiết kế có chủ đích để kiểm tra **tính đúng đắn của Semantic Layer**:
1. **Mơ hồ khái niệm "Doanh thu" (Ambiguity):**
   - `bookings.booking_value_million` (giá trị hợp đồng/đặt mua) khác với `payments.amount_million` (tiền thực thu theo tiến độ).
2. **Bẫy nhân bản số liệu (Fan-out Trap 1-N):**
   - Một `booking` (vd `B01 = 1.200`) được chia thành nhiều đợt `payments` (`M01 = 400` ở Q1, `M02 = 800` ở Q2). Nếu AI Agent `JOIN payments` rồi `SUM(booking_value_million)` sẽ bị nhân đôi thành `2.400`.
3. **Bẫy trạng thái hủy (Filter Invariant):**
   - Bản ghi `B04` (`status = 'cancelled'`, `1.100` triệu) phải luôn bị loại trừ khi tính doanh số hiệu lực.
4. **Kho dữ liệu tách biệt với kho Metadata Workspace:**
   - Dữ liệu kinh doanh nằm ở schema `public` (tài khoản `dashboard_reader` chỉ đọc `SELECT`), còn metadata người dùng/project/dashboard nằm ở schema `workspace` (NeonDB) hoặc `data/workspace.sqlite3` (local).

---

## 3. Đánh giá khoảng trống so với yêu cầu Demo Day & DATA-16

- **Quá nhỏ cho trực quan hóa nâng cao:** Chỉ có 3 dự án, 6 căn hộ, 11 giao dịch thu tiền $\to$ biểu đồ phân bố theo dự án hoặc phát hiện bất thường thống kê chưa đủ độ dày dữ liệu.
- **Thiếu đa dạng chỉ số (Chỉ xoay quanh Doanh thu & Số giao dịch):**
  - **Chưa có bảng `customers`:** Không tính được số khách hàng mới, tỷ lệ khách quay lại, phân khúc khách hàng.
  - **Chưa có bảng `costs` / `expenses`:** Không tính được chi phí xây dựng, chi phí marketing/bán hàng, **Lợi nhuận gộp / Biên lợi nhuận**.
  - **Chưa có trạng thái `inventory` trên `units`:** Chưa theo dõi được **Hàng tồn kho** (căn chưa bán vs đã bán vs đã bàn giao), giá trị tồn kho theo khu vực/dự án.
  - **Chưa có cột viết tắt/nhiễu doanh nghiệp:** Chưa đủ sức chứng minh khả năng Schema RAG trên bảng/cột phức tạp kiểu BIRD-SQL.

---

## 4. Đề xuất mở rộng thành `real_estate_v2` (Cho Demo Day)

Giữ nguyên 5 bảng cũ (để toàn bộ test/regression hiện tại tiếp tục pass) và bổ sung:
1. **Mở rộng `units`:** thêm `unit_type` (`Căn hộ`, `Shophouse`, `Biệt thự`), `inventory_status` (`available`, `booked`, `sold`), `area_m2`.
2. **Thêm bảng `customers`:** `customer_id`, `customer_name`, `segment` (`Cá nhân`, `Nhà đầu tư`, `Doanh nghiệp`), `region_id`, `acquired_quarter`. (Gắn `customer_id` vào `bookings`).
3. **Thêm bảng `project_costs`:** `cost_id`, `project_id`, `quarter`, `category` (`Xây dựng`, `Marketing`, `Vận hành`), `cost_million`.
4. **Tăng quy mô seed:** ~150–300 `units`, ~200 `bookings`, ~400 `payments`, ~80 `customers`, ~60 `project_costs` trải đều 4–8 quý (có cài sẵn 1–2 điểm bất thường sụt giảm/tăng đột biến để **Anomaly Engine** và **Chart Advisor** thể hiện rõ giá trị trên Demo Day).
5. **Bổ sung Derived Metrics:** `Lợi nhuận = Doanh thu - Chi phí`, `Biên lợi nhuận (%)`, `Tỷ lệ thu hồi công nợ = Tiền đã thu / Giá trị đặt mua`, `Tỷ lệ tồn kho (%)`.
