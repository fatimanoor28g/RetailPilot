import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import select

from collector.shopify_feed import fetch_all_products
from collector.sync import sync_competitor
from db.models import Competitor
from db.session import SessionLocal, init_db
from notifier import send_change_alert

COMPETITORS_FILE = Path(__file__).resolve().parent / "competitors.txt"


def load_competitors() -> list[str]:
    urls = []
    for line in COMPETITORS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(line.rstrip("/"))
    return urls


def main() -> None:
    urls = load_competitors()
    if not urls:
        print("No competitors listed in competitors.txt")
        sys.exit(0)

    init_db()
    for base_url in urls:
        try:
            products = fetch_all_products(base_url)
        except Exception as exc:
            print(f"[ERROR] {base_url}: {exc}")
            continue

        with SessionLocal() as session:
            competitor = session.scalar(
                select(Competitor).where(Competitor.base_url == base_url)
            )
            if competitor is None:
                competitor = Competitor(name=base_url.split("//")[-1], base_url=base_url)
                session.add(competitor)
                session.flush()
            changes = sync_competitor(session, competitor, products)
            session.commit()

        print(f"{base_url}: {len(products)} products checked, {len(changes)} change(s)")
        for c in changes:
            print(f"  - {c['product']} / {c['variant']}: {c['old']} -> {c['new']}")

        if changes:
            try:
                if send_change_alert(changes, base_url):
                    print("Email alert sent.")
            except Exception as exc:
                print(f"[WARNING] Email alert could not be sent: {exc}")


if __name__ == "__main__":
    main()
