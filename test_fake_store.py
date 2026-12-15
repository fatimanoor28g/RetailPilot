import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://retailpilot:retailpilot@localhost:5432/retailpilot",
)

from sqlalchemy import select

from db.models import Competitor
from db.session import SessionLocal, init_db

PORT = 8765
STORE_URL = f"http://127.0.0.1:{PORT}"


def default_products():
    return [
        {
            "id": 1001,
            "title": "Fake Runner Shoes",
            "handle": "fake-runner-shoes",
            "variants": [
                {"id": 5001, "title": "8", "price": "120.00", "compare_at_price": None, "available": True},
                {"id": 5002, "title": "9", "price": "120.00", "compare_at_price": None, "available": True},
            ],
        },
        {
            "id": 1002,
            "title": "Fake Hoodie",
            "handle": "fake-hoodie",
            "variants": [
                {"id": 6001, "title": "M", "price": "65.00", "compare_at_price": "80.00", "available": True},
                {"id": 6002, "title": "L", "price": "65.00", "compare_at_price": "80.00", "available": True},
            ],
        },
    ]


PRODUCTS = default_products()


class FakeStoreHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/products.json":
            self.send_response(404)
            self.end_headers()
            return
        page = int(parse_qs(url.query).get("page", ["1"])[0])
        data = json.dumps({"products": PRODUCTS if page == 1 else []}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass


def make_store_changes():
    shoe_size_9 = PRODUCTS[0]["variants"][1]
    shoe_size_9["price"] = "110.00"
    hoodie_l = PRODUCTS[1]["variants"][1]
    hoodie_l["available"] = False
    print("Store mein changes kiye gaye:")
    print("  - Fake Runner Shoes size 9: price 120.00 -> 110.00")
    print("  - Fake Hoodie size L: ab out of stock")


def clear_old_test_data():
    with SessionLocal() as session:
        old = session.scalar(select(Competitor).where(Competitor.base_url == STORE_URL))
        if old is not None:
            session.delete(old)
            session.commit()


def run_check():
    subprocess.run([sys.executable, "run_check.py", STORE_URL])


def main():
    init_db()
    clear_old_test_data()
    PRODUCTS[:] = default_products()

    server = HTTPServer(("127.0.0.1", PORT), FakeStoreHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        print("=== Test 1: pehla check (baseline, 0 change expected) ===")
        run_check()

        print()
        make_store_changes()
        print()

        print("=== Test 2: dobara check (changes dikhne chahiye) ===")
        run_check()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
