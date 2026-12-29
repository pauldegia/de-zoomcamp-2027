import duckdb
import requests

from datetime import datetime, timedelta
from pathlib import Path

url = "https://dummyjson.com/products"
source = "dummyjson_products"

db_path = Path(__file__).resolve().parent / "data/api_products.duckdb"
db_path.parent.mkdir(parents=True, exist_ok=True)


with duckdb.connect(str(db_path)) as connection, requests.Session() as session:
    # Tạo bảng với explicit schema. Idempotent: CREATE OR REPLACE TABLE.(chay lai du lieu khong bi trung lap)
    # Bảng ingestion state để lưu checkpoint. (source, last_updated) -- optional.
    connection.execute("""
        CREATE OR REPLACE TABLE api_products (
            id BIGINT PRIMARY KEY,
            title VARCHAR,
            price DECIMAL(12, 2),
            width DOUBLE
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS ingestion_state (
            source VARCHAR PRIMARY KEY,
            last_updated TIMESTAMPTZ NOT NULL
        )
    """)

# Đọc checkpoint.
state = connection.execute(
    "SELECT last_updated FROM ingestion_state WHERE source = ?",
    [source],
).fetchone()

checkpoint = state[0] if state else None
print("Checkpoint trước:", checkpoint)

# 3. Lấy dữ liệu bằng pagination.
params = {"limit": 50, "skip": 0}

if checkpoint:
    params["modifiedAfter"] = (checkpoint - timedelta(seconds=1)).isoformat()

# get data from all pages
all_products = []
while True:
    response = session.get(url, params=params, timeout=20)
    response.raise_for_status()
    payload = response.json()
    products = payload.get("products", [])
    if not products:
        if params["skip"] < payload["total"]:
            raise ValueError("API trả trang rỗng trước khi lấy đủ dữ liệu.")
        break

    all_products.extend(products)
    print(f"Skip: {params['skip']} | Nhận: {len(products)}")

    params["skip"] += len(products)

    if params["skip"] >= payload["total"]:
        break

# 4. Choose fields and normalize nested (flatten) JSON. + time update from source.
rows = []

for product in all_products:
    rows.append(
        {
            "id": product["id"],
            "title": product["title"],
            "price": product["price"],
            "width": product["dimensions"]["width"],
        }
    )
print("Số bản ghi nhận trong lần này:", len(rows))

if rows:
    # 5. Incremental: Upsert(Thêm mới hoặc cập nhật theo id)
    connection.executemany(
        """
        INSERT INTO api_products (id, title, price, width)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (id) DO UPDATE SET
            title = EXCLUDED.title,
            price = EXCLUDED.price,
            width = EXCLUDED.width
        """,
        rows,
    )

    # 6. Chỉ lưu checkpoint sau khi nạp toàn bộ rows thành công.
    new_checkpoint = max(
        datetime.fromisoformat(product["meta"]["updatedAt"].replace("Z", "+00:00"))
        for product in all_products
    )

    if checkpoint:
        new_checkpoint = max(checkpoint, new_checkpoint)

    connection.execute(
        """
        INSERT INTO ingestion_state (source, last_updated)
        VALUES (?, ?)
        ON CONFLICT (source) DO UPDATE SET
            last_updated = EXCLUDED.last_updated
        """,
        [source, new_checkpoint],
    )

    print("Checkpoint mới:", new_checkpoint)

connection.sql("""
    SELECT COUNT(*) AS total_products
    FROM api_products
""").show()
