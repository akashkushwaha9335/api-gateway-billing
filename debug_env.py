import os

from dotenv import find_dotenv, load_dotenv

print("env file ka raasta:", repr(find_dotenv()))

load_dotenv()

client_id = os.environ.get("CASHFREE_APP_ID", "")
client_secret = os.environ.get("CASHFREE_SECRET_KEY", "")

print("App ID length:", len(client_id), "| shuru ke 4 akshar:", client_id[:4])
print("Secret length:", len(client_secret), "| shuru ke 4 akshar:", client_secret[:4])