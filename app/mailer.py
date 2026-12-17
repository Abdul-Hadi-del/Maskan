"""Sends email. If SMTP is not set in .env the message is printed in the terminal."""
import os
import smtplib
from email.message import EmailMessage


def send_mail(to, subject, body):
    host = os.getenv("SMTP_HOST")
    if not host:
        print("\n" + "=" * 60)
        print(f"[EMAIL not configured] To: {to}\nSubject: {subject}\n\n{body}")
        print("=" * 60 + "\n")
        return False
    msg = EmailMessage()
    msg["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER")
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as s:
            s.starttls()
            s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
            s.send_message(msg)
        return True
    except Exception as exc:
        print("Could not send email:", exc)
        return False
