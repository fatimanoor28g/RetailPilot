from mailer import send_email


def send_checkout_digest(items: list[dict], store_url: str) -> bool:
    """Owner-only digest of new open checkouts. No customer details, no customer messages."""
    if not items:
        return False

    total = sum(float(i["total"]) for i in items)
    currency = items[0]["currency"]
    lines = [
        f"{len(items)} new abandoned checkout(s) at {store_url}.",
        f"Total value: {total:,.2f} {currency}",
        "No customer details are included, and no message was sent to any customer.",
        "",
    ]
    for item in items:
        lines.append(f"- {item['name']}: {item['total']} {item['currency']}, {item['items']}")
    lines += ["", "This is an automatic message from RetailPilot Abandoned Checkouts."]
    return send_email(f"[RetailPilot] {len(items)} abandoned checkout(s)", "\n".join(lines))
