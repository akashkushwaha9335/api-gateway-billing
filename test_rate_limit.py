import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8000/api/pincode/110001/"
key = sys.argv[1]
count = int(sys.argv[2])

for i in range(1, count + 1):
    req = urllib.request.Request(URL, headers={"X-API-Key": key})
    try:
        with urllib.request.urlopen(req) as resp:
            print(i, resp.status)
    except urllib.error.HTTPError as e:
        print(i, e.code, "Retry-After:", e.headers.get("Retry-After"), e.read().decode())