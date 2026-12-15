import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

STATE_FILE = Path(__file__).with_name("fake_store_state.json")
PORT = 8765

DEFAULT_PRODUCTS = [
    {"id": 1001, "title": "Fake Runner Shoes", "handle": "fake-runner-shoes",
     "variants": [
         {"id": 5001, "title": "8", "price": "120.00", "compare_at_price": None, "available": True},
         {"id": 5002, "title": "9", "price": "120.00", "compare_at_price": None, "available": True},
     ]},
    {"id": 1002, "title": "Fake Hoodie", "handle": "fake-hoodie",
     "variants": [
         {"id": 6001, "title": "M", "price": "65.00", "compare_at_price": "80.00", "available": True},
         {"id": 6002, "title": "L", "price": "65.00", "compare_at_price": "80.00", "available": True},
     ]},
]


def load_products():
    if not STATE_FILE.exists():
        STATE_FILE.write_text(json.dumps(DEFAULT_PRODUCTS, indent=2))
    return json.loads(STATE_FILE.read_text())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/products.json":
            self.send_response(404)
            self.end_headers()
            return
        page = int(parse_qs(url.query).get("page", ["1"])[0])
        body = {"products": load_products() if page == 1 else []}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def change_prices():
    products = load_products()
    shoe_size_9 = products[0]["variants"][1]
    old_price = shoe_size_9["price"]
    shoe_size_9["price"] = "110.00"
    hoodie_l = products[1]["variants"][1]
    hoodie_l["available"] = False
    STATE_FILE.write_text(json.dumps(products, indent=2))
    print(f"Changed: Fake Runner Shoes size 9 price {old_price} -> 110.00")
    print("Changed: Fake Hoodie size L is now out of stock")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "serve":
        print(f"Fake store running at http://localhost:{PORT}  (Ctrl+C to stop)")
        HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    elif cmd == "change":
        change_prices()
    elif cmd == "reset":
        STATE_FILE.unlink(missing_ok=True)
        print("Fake store reset. Next serve will use default prices.")
