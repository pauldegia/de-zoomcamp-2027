import requests
import duckdb

from pathlib import Path

url = "https://dummyjson.com/products"

limit = 5
skip = 0
all_products = []

# 1. get data from all pages
while True:
    response = requests.get(
        url,
        params={"limit": limit, "skip": skip},
        timeout=20,
    )

    response.raise_for_status()
    payload = response.json()

    products = payload.get("products", [])
    if not products:
        break

    all_products.extend(products)
    print(f"Skip: {skip} | Nhận: {len(products)}")

    skip += len(products)

    if skip >= payload["total"]:
        break

# 2. Choose fields and normalize nested (flatten) JSON.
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

print("Số dòng đã chuẩn hóa:", len(rows))
if rows:
    print("Dòng đầu tiên:", rows[0])
print("Tổng sản phẩm đã lấy:", len(all_products))

# duckdb path preparation
db_path = Path("data/api_products.duckdb")
db_path.parent.mkdir(parents=True, exist_ok=True)

with duckdb.connect(str(db_path)) as connection:
    # 4. Tạo bảng với explicit schema. Idempotent: CREATE OR REPLACE TABLE.(chay lai du lieu khong bi trung lap)
    connection.execute("""
        CREATE OR REPLACE TABLE api_products (
            id BIGINT PRIMARY KEY,
            title VARCHAR,
            price DECIMAL(12, 2),
            width DOUBLE
        )
    """)
    # 5. Nạp dữ liệu.
    if rows:
        connection.executemany(
            """
            INSERT INTO api_products (id, title, price, width)
            VALUES (?, ?, ?, ?)
            """,
            [(row["id"], row["title"], row["price"], row["width"]) for row in rows],
        )

    # 6. Kiểm tra kết quả.
    connection.sql("""
        SELECT COUNT(*) AS total_products
        FROM api_products
    """).show()
