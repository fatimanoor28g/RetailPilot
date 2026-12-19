import os
import smtplib
from email.message import EmailMessage

import requests

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"


def _change_lines(changes: list[dict]) -> list[str]:
    return [f"- {c['product']} / {c['variant']}: {c['old']} -> {c['new']}" for c in changes]


def summarize_changes(changes: list[dict], store_url: str) -> str | None:
    """Asks Gemini for a short plain-English summary. Returns None if it is not available."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None

    prompt = (
        "You are helping a small online shop owner. Below are price and stock changes "
        f"spotted at a competitor store ({store_url}). Write a short summary in simple "
        "English, 3 to 5 sentences. Say what changed, whether prices went up or down, "
        "and give one practical suggestion for the owner. Do not use headings or bullet points.\n\n"
        + "\n".join(_change_lines(changes))
    )
    try:
        response = requests.post(
            GEMINI_URL,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={"contents": [{"role": "user", "parts": [{"text": prompt}]}]},
            timeout=60,
        )
        response.raise_for_status()
        parts = response.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except Exception as exc:
        print(f"[WARNING] Gemini summary failed: {exc}")
        return None


def send_change_alert(changes: list[dict], store_url: str) -> bool:
    """Sends one email with a summary and all changes. Returns False if email is not configured."""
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

    lines = []
    summary = summarize_changes(changes, store_url)
    if summary:
        lines += [summary, ""]
    lines += [f"{len(changes)} change(s) found at {store_url}:", ""]
    lines += _change_lines(changes)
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

def send_low_stock_alert(items: list[dict], store_url: str, threshold: int) -> bool:
    """Sends one email listing variants at or below the reorder threshold."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    alert_to = os.environ.get("ALERT_TO") or smtp_user

    if not items:
        return False
    if not (smtp_user and smtp_password and alert_to):
        print("Reorder alert skipped: SMTP settings are missing.")
        return False

    lines = [f"{len(items)} variant(s) at or below {threshold} units at {store_url}:", ""]
    for item in items:
        lines.append(f"- {item['product']} / {item['variant']}: {item['quantity']} left, {item['note']}")
    lines += ["", "Consider reordering these items soon.", "", "This is an automatic message from RetailPilot Inventory Reorder."]

    msg = EmailMessage()
    msg["Subject"] = f"[RetailPilot] Reorder warning: {len(items)} item(s) low at {store_url}"
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
    return True

def send_listing_digest(items: list[dict], store_url: str) -> bool:
    """Emails new listing suggestions. Returns False if email is not configured."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    alert_to = os.environ.get("ALERT_TO") or smtp_user

    if not items:
        return False
    if not (smtp_user and smtp_password and alert_to):
        print("Listing email skipped: SMTP settings are missing.")
        return False

    lines = [
        f"{len(items)} new listing suggestion(s) for {store_url}.",
        "Nothing is changed in Shopify automatically. Copy the ones you like yourself.",
        "",
    ]
    for item in items:
        lines += [
            f"Product: {item['current_title']}",
            f"  Suggested title: {item['title']}",
            f"  Suggested description: {item['description']}",
            f"  Why: {item['notes']}",
            "",
        ]
    lines.append("This is an automatic message from RetailPilot Listing Optimizer.")

    msg = EmailMessage()
    msg["Subject"] = f"[RetailPilot] {len(items)} listing suggestion(s)"
    msg["From"] = smtp_user
    msg["To"] = alert_to
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)
    return True
