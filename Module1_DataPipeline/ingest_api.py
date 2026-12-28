import requests

url = "https://dummyjson.com/products"

limit = 5
skip = 0
all_products = []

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

print("Tổng sản phẩm đã lấy:", len(all_products))
