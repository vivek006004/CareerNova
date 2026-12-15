"""Send the password reset code by email, or print it to the server window.

Set CN_SMTP_HOST to send real email. Without it, the code goes to the server
window (good for local use).
"""
import os
import smtplib
from email.message import EmailMessage


def send_reset_code(email, name, code, minutes):
    """Return "email" if the code was sent by email, or "console" if it was printed."""
    if not os.environ.get("CN_SMTP_HOST", "").strip():
        _print_code(email, code, minutes)
        return "console"

    host = os.environ["CN_SMTP_HOST"].strip()
    port = int(os.environ.get("CN_SMTP_PORT", "587").strip() or 587)
    user = os.environ.get("CN_SMTP_USER", "").strip()
    password = os.environ.get("CN_SMTP_PASSWORD", "")
    sender = os.environ.get("CN_SMTP_FROM", "").strip() or user or "no-reply@careernova.ai"

    msg = EmailMessage()
    msg["Subject"] = "CareerNova AI password reset code"
    msg["From"] = sender
    msg["To"] = email
    msg.set_content(
        f"Hi {name},\n\n"
        f"Your CareerNova AI reset code is: {code}\n\n"
        f"The code works for {minutes} minutes.\n"
        "If you did not ask for it, ignore this email.\n"
    )
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                if user:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.starttls()
                if user:
                    server.login(user, password)
                server.send_message(msg)
    except Exception as exc:  # SMTP can fail for many reasons; keep the app running
        print(f"[CareerNova] Could not send the email to {email}: {exc}")
        _print_code(email, code, minutes)
        return "console"
    print(f"[CareerNova] Password reset code sent to {email}.")
    return "email"


def _print_code(email, code, minutes):
    print(f"[CareerNova] Password reset code for {email}: {code} (valid for {minutes} minutes)")
