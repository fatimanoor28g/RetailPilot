from collector.listing import status_text
from mailer import send_email


def send_listing_email(ready: list[dict], needs: list[dict], store_url: str) -> bool:
    """Emails new suggestions and products that need a description. Returns False if nothing to send."""
    if not (ready or needs):
        return False

    lines = [
        f"Listing check for {store_url}.",
        "Nothing is changed in Shopify automatically. Copy the suggestions you like yourself.",
        "",
    ]
    if ready:
        lines += [f"{len(ready)} new suggestion(s):", ""]
        for item in ready:
            stock, sale = status_text(item["facts"])
            lines += [
                f"Product: {item['current_title']}",
                f"  Status now: {stock}, {sale}",
                f"  Suggested title: {item['title']}",
                f"  Suggested description: {item['description']}",
                f"  Why: {item['notes']}",
                "",
            ]
    if needs:
        lines += [f"{len(needs)} product(s) need a description first:", ""]
        for item in needs:
            stock, sale = status_text(item["facts"])
            lines.append(f"- {item['current_title']} ({stock}, {sale})")
        lines += [
            "",
            "Add a short description in Shopify. The next run will suggest a title and description for them.",
            "",
        ]
    lines.append("This is an automatic message from RetailPilot Listing Optimizer.")

    parts = []
    if ready:
        parts.append(f"{len(ready)} listing suggestion(s)")
    if needs:
        parts.append(f"{len(needs)} need a description")
    return send_email("[RetailPilot] " + ", ".join(parts), "\n".join(lines))
