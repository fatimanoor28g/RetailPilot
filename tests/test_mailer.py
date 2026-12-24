from email.message import EmailMessage

import mailer
from notifier import send_change_alert, send_low_stock_alert


def _clear_smtp(monkeypatch):
    for name in ["SMTP_USER", "SMTP_PASSWORD", "ALERT_TO"]:
        monkeypatch.delenv(name, raising=False)


def test_send_email_is_skipped_without_settings(monkeypatch, capsys):
    _clear_smtp(monkeypatch)
    assert mailer.send_email("Subject", "Body") is False
    assert "skipped" in capsys.readouterr().out


def test_change_alert_with_no_changes_sends_nothing(monkeypatch):
    _clear_smtp(monkeypatch)
    assert send_change_alert([], "https://store.example") is False


def test_low_stock_alert_with_no_items_sends_nothing(monkeypatch):
    _clear_smtp(monkeypatch)
    assert send_low_stock_alert([], "https://store.example", 5) is False


def test_change_alert_without_settings_is_skipped(monkeypatch):
    _clear_smtp(monkeypatch)
    changes = [{"product": "Board", "variant": "9", "old": "10.00 (in stock)", "new": "8.50 (in stock)"}]
    assert send_change_alert(changes, "https://store.example") is False


def test_build_message_sets_headers_and_body():
    msg = mailer.build_message("Hello", "Line one", "from@example.com", "to@example.com")
    assert isinstance(msg, EmailMessage)
    assert msg["Subject"] == "Hello"
    assert msg["From"] == "from@example.com"
    assert msg["To"] == "to@example.com"
    assert "Line one" in msg.get_content()
