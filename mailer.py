import os
import smtplib
from email.message import EmailMessage


def get_config() -> dict:
    """SMTP settings come from environment variables, so no secret is written in code."""
    user = os.environ.get("SMTP_USER")
    return {
        "host": os.environ.get("SMTP_HOST", "smtp.gmail.com"),
        "port": int(os.environ.get("SMTP_PORT", "587")),
        "user": user,
        "password": os.environ.get("SMTP_PASSWORD"),
        "to": os.environ.get("ALERT_TO") or user,
    }


def build_message(subject: str, body: str, sender: str, recipient: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.set_content(body)
    return msg


def send_email(subject: str, body: str) -> bool:
    """Sends one plain-text email. Returns False when SMTP settings are missing."""
    config = get_config()
    if not (config["user"] and config["password"] and config["to"]):
        print("Email skipped: SMTP_USER, SMTP_PASSWORD or ALERT_TO is not set.")
        return False

    msg = build_message(subject, body, config["user"], config["to"])
    with smtplib.SMTP(config["host"], config["port"], timeout=30) as server:
        server.starttls()
        server.login(config["user"], config["password"])
        server.send_message(msg)
    return True
