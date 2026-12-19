import os
import smtplib
from email.message import EmailMessage


def send_return_digest(items: list[dict], store_url: str) -> bool:
    """Emails recommendations for new return requests. Returns False if email is not configured."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    alert_to = os.environ.get("ALERT_TO") or smtp_user

    if not items:
        return False
    if not (smtp_user and smtp_password and alert_to):
        print("Return email skipped: SMTP settings are missing.")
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

    msg = EmailMessage()
    msg["Subject"] = f"[RetailPilot] {len(items)} return request(s)"
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
    return True
