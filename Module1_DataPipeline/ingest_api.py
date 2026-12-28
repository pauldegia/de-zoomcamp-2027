import requests
from pprint import pprint

url = "https://dummyjson.com/products"

response = requests.get(
    url,
    params={"limit": 5, "skip": 0},
    timeout=20,
)

print("HTTP status:", response.status_code)
response.raise_for_status()

payload = response.json()

print("Các khóa:", payload.keys())
print("Số sản phẩm nhận được:", len(payload["products"]))

# Xem một bản ghi, bao gồm các trường JSON lồng nhau.
pprint(payload["products"][0])
