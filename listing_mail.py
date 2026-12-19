import os
import smtplib
from email.message import EmailMessage

from collector.listing import status_text


def send_listing_email(ready: list[dict], needs: list[dict], store_url: str) -> bool:
    """Emails new suggestions and products that need a description. Returns False if nothing to send."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    alert_to = os.environ.get("ALERT_TO") or smtp_user

    if not (ready or needs):
        return False
    if not (smtp_user and smtp_password and alert_to):
        print("Listing email skipped: SMTP settings are missing.")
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

    msg = EmailMessage()
    msg["Subject"] = "[RetailPilot] " + ", ".join(parts)
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
    return True
