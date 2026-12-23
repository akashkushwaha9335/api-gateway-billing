import os
import secrets

import requests
from dotenv import load_dotenv

load_dotenv()

client_id = os.environ.get("CASHFREE_APP_ID", "")
client_secret = os.environ.get("CASHFREE_SECRET_KEY", "")

headers = {
    "x-client-id": client_id,
    "x-client-secret": client_secret,
    "x-api-version": "2025-01-01",
}

body = {
    "order_id": "test-" + secrets.token_hex(4),
    "order_amount": 10,
    "order_currency": "INR",
    "customer_details": {
        "customer_id": "test_customer_1",
        "customer_phone": "9999999999",
    },
}

response = requests.post(
    "https://sandbox.cashfree.com/pg/orders",
    json=body,
    headers=headers,
    timeout=15,
)

print(response.status_code)
print(response.json())