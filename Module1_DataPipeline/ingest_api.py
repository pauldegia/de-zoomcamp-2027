import requests

url = "https://dummyjson.com/products"

response = requests.get(
    url,
    params={"limit": 5, "skip": 5},
    timeout=20,
)

print("HTTP status:", response.status_code)
response.raise_for_status()

payload = response.json()

print("Các khóa:", payload.keys())
print("Số sản phẩm nhận được:", len(payload["products"]))

# Xem một bản ghi, bao gồm các trường JSON lồng nhau.
print("Tổng sản phẩm trên nguồn:", payload["total"])
print("Skip:", payload["skip"])

for product in payload["products"]:
    print(product["id"], product["title"])
