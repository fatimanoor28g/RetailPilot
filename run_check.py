import sys

from sqlalchemy import select

from collector.shopify_feed import fetch_all_products
from collector.sync import sync_competitor
from db.models import Competitor
from db.session import SessionLocal, init_db


def main() -> None:
    urls = sys.argv[1:]
    if not urls:
        print("Usage: python run_check.py https://competitor-store.com [more urls]")
        return

    init_db()

    for url in urls:
        base_url = url.rstrip("/")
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
                competitor = Competitor(
                    name=base_url.split("//")[-1],
                    base_url=base_url,
                )
                session.add(competitor)
                session.flush()

            changes = sync_competitor(session, competitor, products)
            session.commit()

        print(f"{base_url}: {len(products)} products checked, {len(changes)} change(s)")
        for c in changes:
            print(f"  - {c['product']} / {c['variant']}: {c['old']} -> {c['new']}")


if __name__ == "__main__":
    main()
