# Module 1 — Building Data Pipelines

## Requirements

- uv
- Python 3.12 trở lên

## Setup

Chạy các lệnh từ thư mục `Module1_DataPipeline`:

```bash
uv sync --locked
```

## Ingest NYC Taxi data

```bash
uv run --locked ingest.py --service green --year 2026 --month 1
```

## Ingest API data

```bash
uv run --locked ingest_api.py
```

## Validate raw data

```bash
uv run --locked validate_raw_data.py
```

Validation hiện dừng với lỗi vì có 22 chuyến đón ngoài tháng 01/2026.
Đây là kiểm tra chất lượng dữ liệu, không phải lỗi cài đặt.

Dữ liệu tải về và database nằm trong `data/`, không được đưa vào Git.
