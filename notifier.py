from mailer import send_email


def _change_lines(changes: list[dict]) -> list[str]:
    return [f"- {c['product']} / {c['variant']}: {c['old']} -> {c['new']}" for c in changes]


def send_change_alert(changes: list[dict], store_url: str) -> bool:
    """Emails one message listing every price or stock change."""
    if not changes:
        return False
    lines = [
        f"{len(changes)} change(s) found at {store_url}:",
        "",
        *_change_lines(changes),
        "",
        "This is an automatic message from RetailPilot Price Intelligence.",
    ]
    return send_email(f"[RetailPilot] {len(changes)} change(s) at {store_url}", "\n".join(lines))


def send_low_stock_alert(items: list[dict], store_url: str, threshold: int) -> bool:
    """Emails variants at or below the reorder threshold."""
    if not items:
        return False
    lines = [f"{len(items)} variant(s) at or below {threshold} units at {store_url}:", ""]
    for item in items:
        note = item.get("note", "")
        lines.append(f"- {item['product']} / {item['variant']}: {item['quantity']} left" + (f", {note}" if note else ""))
    lines += [
        "",
        "Consider reordering these items soon.",
        "",
        "This is an automatic message from RetailPilot Inventory Reorder.",
    ]
    subject = f"[RetailPilot] Reorder warning: {len(items)} item(s) low at {store_url}"
    return send_email(subject, "\n".join(lines))
