import os
import smtplib
from email.message import EmailMessage


def send_checkout_digest(items: list[dict], store_url: str) -> bool:
    """Owner-only digest of new open checkouts. No customer details, no customer messages."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    alert_to = os.environ.get("ALERT_TO") or smtp_user

    if not items:
        return False
    if not (smtp_user and smtp_password and alert_to):
        print("Checkout email skipped: SMTP settings are missing.")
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

    msg = EmailMessage()
    msg["Subject"] = f"[RetailPilot] {len(items)} abandoned checkout(s)"
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
    return True
