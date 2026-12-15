"""Send the password reset code by email, or print it to the server window.

Set CN_SMTP_HOST (and the other CN_SMTP_* values) in the .env file to send real
email. Without it, the code goes to the server window (good for local use).
"""
import os
import smtplib
from email.message import EmailMessage


def smtp_configured():
    return bool(os.environ.get("CN_SMTP_HOST", "").strip())


def send_reset_code(email, name, code, minutes):
    """Send or print the code. Return (delivery, error).

    delivery is "email" when the mail went out, or "console" when the code was
    printed in the server window. error is a short text for the user, or None.
    """
    if not smtp_configured():
        _print_code(email, code, minutes)
        return "console", None

    host = os.environ["CN_SMTP_HOST"].strip()
    try:
        port = int(os.environ.get("CN_SMTP_PORT", "587").strip() or 587)
    except ValueError:
        error = "CN_SMTP_PORT in .env is not a number."
        print(f"[CareerNova] {error}")
        _print_code(email, code, minutes)
        return "console", error
    user = os.environ.get("CN_SMTP_USER", "").strip()
    # Google shows app passwords with spaces ("abcd efgh ijkl mnop"). Remove them.
    password = "".join(os.environ.get("CN_SMTP_PASSWORD", "").split())
    sender = os.environ.get("CN_SMTP_FROM", "").strip() or user or "no-reply@careernova.ai"

    if user and not password:
        error = "CN_SMTP_PASSWORD is empty. Put your Google app password in .env and restart the server."
        print(f"[CareerNova] {error}")
        _print_code(email, code, minutes)
        return "console", error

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
        _try_send(host, port, user, password, msg)
    except smtplib.SMTPAuthenticationError as exc:
        return _failed(email, code, minutes, exc,
                       "The mail server refused the login. For Gmail, use a 16-letter app password, "
                       "not your normal password.")
    except Exception as exc:  # SMTP can fail for many reasons; keep the app running
        return _failed(email, code, minutes, exc,
                       "Cannot reach the mail server. Check CN_SMTP_HOST, CN_SMTP_PORT and your internet.")
    print(f"[CareerNova] Password reset code sent to {email}.")
    return "email", None


def _try_send(host, port, user, password, msg):
    """Port 465 uses SSL. Other ports use STARTTLS. Port 587 also tries 465."""
    if port == 465:
        _send_over_ssl(host, port, user, password, msg)
        return
    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls()
            if user:
                server.login(user, password)
            server.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise
    except (OSError, smtplib.SMTPException):
        if port != 587:
            raise
        _send_over_ssl(host, 465, user, password, msg)


def _send_over_ssl(host, port, user, password, msg):
    with smtplib.SMTP_SSL(host, port, timeout=20) as server:
        if user:
            server.login(user, password)
        server.send_message(msg)


def _failed(email, code, minutes, exc, error):
    print(f"[CareerNova] Could not send the email to {email}: {exc}")
    _print_code(email, code, minutes)
    return "console", error


def _print_code(email, code, minutes):
    print(f"[CareerNova] Password reset code for {email}: {code} (valid for {minutes} minutes)")
