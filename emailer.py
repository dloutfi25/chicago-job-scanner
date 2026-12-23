"""Optional email digest via SMTP (e.g. Gmail with an App Password)."""
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_digest(jobs, html_path):
    host = os.getenv("SMTP_HOST", "").strip()
    port = os.getenv("SMTP_PORT", "").strip()
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    email_from = os.getenv("EMAIL_FROM", "").strip()
    email_to = os.getenv("EMAIL_TO", "").strip()

    if not all([host, port, username, password, email_from, email_to]):
        print("[emailer] SMTP not configured (.env) - skipping email, see report file instead.")
        return

    with open(html_path, "r", encoding="utf-8") as f:
        html_body = f.read()

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"Chicago Entry-Level Jobs - {len(jobs)} new listing(s)"
    msg["From"] = email_from
    msg["To"] = email_to
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(host, int(port), timeout=20) as server:
            server.starttls()
            server.login(username, password)
            server.sendmail(email_from, [email_to], msg.as_string())
        print(f"[emailer] Sent digest to {email_to}")
    except Exception as e:
        print(f"[emailer] ERROR sending email: {e}")
