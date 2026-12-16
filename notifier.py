import os
import smtplib
from email.message import EmailMessage


def send_change_alert(changes: list[dict], store_url: str) -> bool:
    """Sends one email listing all changes. Returns False if email is not configured."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    alert_to = os.environ.get("ALERT_TO") or smtp_user

    if not changes:
        return False
    if not (smtp_user and smtp_password and alert_to):
        print("Email alert skipped: SMTP_USER, SMTP_PASSWORD or ALERT_TO is not set.")
        return False

    lines = [f"{len(changes)} change(s) found at {store_url}:", ""]
    for c in changes:
        lines.append(f"- {c['product']} / {c['variant']}: {c['old']} -> {c['new']}")
    lines += ["", "This is an automatic message from RetailPilot Price Intelligence."]

    msg = EmailMessage()
    msg["Subject"] = f"[RetailPilot] {len(changes)} change(s) at {store_url}"
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
    return True
