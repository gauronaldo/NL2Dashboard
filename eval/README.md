# Evaluation Framework (C3)

Template này có eval framework hoàn chỉnh (inspire team 008 Buddy + 009 VibeMaster
+ 011 CareerPulse). Chạy được mock-first (không cần API key).

## Files

| File | Vai trò |
|---|---|
| `golden_dataset.yaml` | Dataset 10 cases (happy / ambiguous / safety / citation / injection / robustness) |
| `run_eval.py` | Runner — chạy agent trên mỗi case, auto-check deterministic |
| `judge.py` | Judge dashboard tùy chọn — chấm semantic/completeness/grounding/safety (1–5) |
| `cost_benchmark.py` | Ước chi phí chạy eval trên các model |
| `thresholds.yaml` | Gate: pass_rate ≥ 80%, judge avg ≥ 4.0, safety 0 fail |
| `results/` | Báo cáo từng lượt đánh giá; mỗi runner có định dạng riêng |

## Chạy

```bash
# 1. Cài pyyaml
pip install pyyaml

# 2. Chạy eval (mock-first)
python eval/run_eval.py

# 3. Judge dashboard tùy chọn: chuẩn bị JSONL theo hướng dẫn bên dưới
python eval/judge.py <đường-dẫn-judge-input.jsonl>

# 4. Ước chi phí
python eval/cost_benchmark.py
```

## Mở rộng

- Thêm case vào `golden_dataset.yaml` theo category (safety, citation, injection...).
- Thay auto-check trong `run_eval._check` nếu cần rule riêng.
- Khi setup vector store thật, cần thiết kế kiểm tra citation phù hợp với nguồn.

## Tại sao quan trọng

- Cohort 1: chỉ 2/12 teams có evaluation evidence → mất điểm BTC.
- Eval framework = bằng chứng testing cho Demo Day + regression safety khi đổi prompt/model.

## Đánh giá chấp nhận dashboard

Judge tùy chọn đọc JSONL; mỗi dòng cần `id`, `query`, `response`, `expected` và
`context`. Chạy trong thư mục kết quả mới vì `judge_output.json` không bị ghi đè.
`MODEL_JUDGE` phải khác cả `MODEL_CLASSIFY` (model diễn giải dashboard) và
`MODEL_GENERATE`; cấu hình khóa của provider đang chọn. Điểm từng chiều phải từ
1 đến 5 và trung bình mỗi chiều phải đạt 4; lỗi chấm khiến lượt judge thất bại.
Judge chỉ bổ sung cho kiểm tra xác định; điểm của judge không sửa kết quả kiểm tra SQL,
quyền hoặc điều kiện. Việc gọi judge là tùy chọn và có thể phát sinh chi phí.

Khởi động PostgreSQL mẫu, sau đó chạy `python eval/run_dashboard_eval.py`.
Mặc định runner dùng [dataset kỹ thuật](datasets/dashboard_golden.jsonl), không dùng
khóa model và không bật tracing. Mỗi lần chạy dùng SQLite tạm riêng; output JSON và
Markdown mới có tiền tố `dashboard_benchmark_` trong `eval/results/`. Chế độ offline
phải đạt toàn bộ case. Dùng `--dataset`, `--repeats` và `--output-dir` để thay đầu vào,
số lần lặp và thư mục output. Xem [đặc tả benchmark](benchmark-spec.md).
Dùng `--compare <báo-cáo-json-trước>` để tạo bảng before/after; runner từ chối
so sánh nếu hash dataset/fixture, giới hạn warehouse, chế độ, provider, model hoặc số
lần lặp khác nhau. Cần kiểm tra thêm dữ liệu thực trong warehouse và trạng thái
working tree trước khi diễn giải: hash fixture không chứng minh volume hiện tại chưa đổi.
Runner có deadline mặc định 3600 giây cho toàn bộ lượt và 180 giây cho mỗi case;
có thể điều chỉnh bằng `--deadline-seconds` và `--case-timeout-seconds` khi chạy trên
warehouse lớn hoặc máy chậm. Case vượt giới hạn được ghi là timeout, không bị bỏ khỏi mẫu số.

Bộ [49 case `real_estate_v2`](datasets/real_estate_v2_golden.jsonl) gộp các dataset bất động sản Việt Nam theo từng nhóm (`core`, `alternatives`, `refinement`, `safety`, `edge_cases`); test `test_real_estate_v2_golden_matches_its_source_scenarios` kiểm tra bộ gộp không bị lệch. Trên warehouse kiểm thử riêng đã nạp `real_estate_v2`, chạy:

```sh
python eval/run_dashboard_eval.py --dataset eval/datasets/real_estate_v2_golden.jsonl
```

CI cấu hình nạp mẫu tổng hợp (`python scripts/seed_real_estate_v2.py --demo-sample`) và chạy bộ này offline. Việc cấu hình CI không phải bằng chứng CI đã chạy thành công. Lượt trên CSV thật (`data/raw/vietnam_real_estate.csv`) cần nạp vào database riêng bằng `scripts/seed_real_estate_v2.py`, có thể gắn manifest đầu vào với `--real-estate-data-manifest`, và kiểm tra dữ liệu warehouse; hash manifest không chứng minh dữ liệu hiện có trong database. Các báo cáo trước được lưu theo timestamp, không suy rộng kết quả offline thành chất lượng LLM.

Lượt `--live` chỉ chạy khi được chọn rõ ràng: OpenAI mặc định dùng `OPENAI_API_KEY`;
Beeknoee cần `LLM_PROVIDER=beeknoee`, `BEEKNOEE_API_KEY` và model phù hợp. Mặc định
live chạy hai lần mỗi case, phát sinh lời gọi model và có thể phát sinh chi phí; chạy
offline đạt trước rồi mới chạy live. Báo cáo ghi rõ cấu hình và không ghi đè kết quả cũ.
Lượt này không chứng minh chất lượng OpenAI nếu dùng Beeknoee. Xem thêm
[kết quả live lịch sử](results/dashboard_report_20261123T084814509688Z.md).

Kiểm thử thông thường trong `tests/` vô hiệu hóa khóa model và tracing trước khi nạp ứng dụng. Ba kiểm thử nguồn PostgreSQL thứ hai cần biến `TEST_SECOND_POSTGRES`; nếu thiếu, pytest ghi rõ lý do bỏ qua. CI đã bật nguồn QA này. Lượt live nằm riêng trong `eval/` và chỉ chạy khi được chọn rõ ràng.

## Kiểm thử nguồn PostgreSQL thứ hai

Kiểm tra cổng `127.0.0.1:55433` còn trống trước khi khởi động; nếu đã có dịch vụ khác, dừng và xử lý xung đột. Chạy warehouse mẫu bằng `docker compose up -d --wait postgres`, sau đó khởi động nguồn QA riêng:

```sh
docker compose -p nl2dashboard-source-qa -f docker-compose.test.yml up -d --wait
```

Trong PowerShell, chạy riêng ba kiểm thử hoặc toàn bộ backend:

```powershell
$env:TEST_SECOND_POSTGRES = "1"
python -m pytest -q tests/test_api/test_external_source.py
python -m pytest -q tests/
Remove-Item Env:TEST_SECOND_POSTGRES
```

Trên shell POSIX, dùng `TEST_SECOND_POSTGRES=1 python -m pytest -q tests/`. Sau khi chạy, dọn **chỉ** project QA bằng:

```sh
docker compose -p nl2dashboard-source-qa -f docker-compose.test.yml down -v
```

Dữ liệu và mật khẩu trong cấu hình QA chỉ dành cho kiểm thử cục bộ. CI khởi động nguồn này và bật ba kiểm thử. Xem [báo cáo kiểm thử](results/second_postgres_20261123.md).
