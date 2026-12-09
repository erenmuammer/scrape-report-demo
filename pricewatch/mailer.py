"""Sends the report. Three ways, picked from .env:

- RESEND_API_KEY set: Resend's HTTP API (free tier, no card).
- SMTP_HOST set: any SMTP server (Gmail with an app password, Brevo, Mailgun, your own).
- neither: the email is written to out/mail/ as an .eml file you can open in any mail app.

REPORT_TO is the recipient, REPORT_FROM the sender."""
from __future__ import annotations

import os
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

import httpx


def build_message(subject: str, html: str, text: str, sender: str, to: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="pricewatch.local")
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return msg


def send(subject: str, html: str, text: str, out_dir: Path) -> tuple[str, str]:
    to = os.environ.get("REPORT_TO", "")
    sender = os.environ.get("REPORT_FROM", "Price watch <onboarding@resend.dev>")
    key = os.environ.get("RESEND_API_KEY")
    if key and to:
        r = httpx.post("https://api.resend.com/emails", timeout=30,
                       headers={"Authorization": f"Bearer {key}"},
                       json={"from": sender, "to": [a.strip() for a in to.split(",")], "subject": subject,
                             "html": html, "text": text})
        if r.status_code < 300:
            return to, f"sent with Resend, id {r.json().get('id')}"
        return to, f"failed: Resend HTTP {r.status_code} {r.text[:200]}"
    if os.environ.get("SMTP_HOST") and to:
        msg = build_message(subject, html, text, sender, to)
        port = int(os.environ.get("SMTP_PORT", "587"))
        try:
            with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=30) as s:
                s.starttls(context=ssl.create_default_context())
                if os.environ.get("SMTP_USER"):
                    s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
                s.send_message(msg)
            return to, f"sent over SMTP via {os.environ['SMTP_HOST']}"
        except (OSError, smtplib.SMTPException) as e:
            return to, f"failed: SMTP {type(e).__name__}"
    msg = build_message(subject, html, text, sender, to or "you@example.com")
    folder = out_dir / "mail"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"report-{datetime.now(timezone.utc):%Y%m%d-%H%M}.eml"
    path.write_bytes(bytes(msg))
    return to or "(no recipient set)", f"written to {path} (no mail settings in .env)"
