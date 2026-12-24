from mailer import send_email


def send_return_digest(items: list[dict], store_url: str) -> bool:
    """Emails recommendations for new return requests. Returns False if nothing to send."""
    if not items:
        return False

    lines = [
        f"{len(items)} new return request(s) at {store_url}.",
        "These are recommendations only. Approve or decline each return in Shopify yourself.",
        "Rules: 4-day return window, gift cards and final-sale items are non-returnable.",
        "",
    ]
    for item in items:
        label = "APPROVE" if item["recommendation"] == "approve" else "ESCALATE (review manually)"
        lines += [
            f"Return {item['return_name']} for order {item['order_name']}",
            f"  Recommendation: {label}",
            f"  Why: {item['reason']}",
            "",
        ]
    lines.append("This is an automatic message from RetailPilot Return Handler.")
    return send_email(f"[RetailPilot] {len(items)} return request(s)", "\n".join(lines))
