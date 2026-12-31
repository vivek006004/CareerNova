"""Login with Google, Apple and phone number.

Google and Apple need keys in .env (see README). Phone login sends a 6-digit
code by SMS when Twilio keys are set; without them the code shows on the
login page and in the log (local mode).
"""
import base64
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request


def _env(name, default=""):
    return os.environ.get(name, "").strip() or default


def public_url():
    return _env("CN_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")


def callback_url(provider, base=None):
    return f"{(base or public_url()).rstrip('/')}/api/auth/{provider}/callback"


def is_localhost(url):
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1")


def is_https(url):
    return urllib.parse.urlsplit(url).scheme == "https"


def google_allows(url):
    """Google accepts HTTP only for localhost and 127.0.0.1. Other hosts need HTTPS."""
    return is_https(url) or is_localhost(url)


def google_configured():
    return bool(_env("CN_GOOGLE_CLIENT_ID") and _env("CN_GOOGLE_CLIENT_SECRET"))


def apple_configured():
    return all(_env(k) for k in (
        "CN_APPLE_CLIENT_ID", "CN_APPLE_TEAM_ID", "CN_APPLE_KEY_ID", "CN_APPLE_PRIVATE_KEY_PATH",
    ))


def twilio_credentials():
    """Account SID, sender number and the login name and password for Twilio.

    Twilio accepts the account Auth Token, or an API key (SID and secret).
    Return (account_sid, from_number, username, password) or None.
    """
    sid = _env("CN_TWILIO_ACCOUNT_SID")
    sender = _env("CN_TWILIO_FROM")
    username = _env("CN_TWILIO_API_KEY_SID") or sid
    password = _env("CN_TWILIO_API_KEY_SECRET") or _env("CN_TWILIO_AUTH_TOKEN")
    if sid and sender and username and password:
        return sid, sender, username, password
    return None


def twilio_configured():
    return twilio_credentials() is not None


def providers():
    return {
        "google": google_configured(),
        "apple": apple_configured(),
        "phone": True,
        "sms": twilio_configured(),
    }


def random_state():
    return secrets.token_urlsafe(24)


# ---------- Google ----------

def google_auth_url(state, redirect_uri=None):
    query = urllib.parse.urlencode({
        "client_id": _env("CN_GOOGLE_CLIENT_ID"),
        "redirect_uri": redirect_uri or callback_url("google"),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })
    return "https://accounts.google.com/o/oauth2/v2/auth?" + query


def google_user(code, redirect_uri=None):
    """Swap the Google code for a token, then read the profile. Return (email, name)."""
    data = urllib.parse.urlencode({
        "code": code,
        "client_id": _env("CN_GOOGLE_CLIENT_ID"),
        "client_secret": _env("CN_GOOGLE_CLIENT_SECRET"),
        "redirect_uri": redirect_uri or callback_url("google"),
        "grant_type": "authorization_code",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as res:
        token = json.loads(res.read().decode())
    req = urllib.request.Request("https://www.googleapis.com/oauth2/v3/userinfo")
    req.add_header("Authorization", "Bearer " + token["access_token"])
    with urllib.request.urlopen(req, timeout=20) as res:
        info = json.loads(res.read().decode())
    email = (info.get("email") or "").lower()
    if not email:
        raise ValueError("Google did not share an email address.")
    name = (info.get("name") or email.split("@")[0]).strip()
    return email, name


# ---------- Apple ----------

def apple_auth_url(state, redirect_uri=None):
    query = urllib.parse.urlencode({
        "client_id": _env("CN_APPLE_CLIENT_ID"),
        "redirect_uri": redirect_uri or callback_url("apple"),
        "response_type": "code id_token",
        "scope": "name email",
        "response_mode": "form_post",
        "state": state,
    })
    return "https://appleid.apple.com/auth/authorize?" + query


def apple_client_secret():
    """A short-lived ES256 token signed with the Apple private key (.p8 file)."""
    import jwt

    raw = _env("CN_APPLE_PRIVATE_KEY_PATH")
    with open(raw, encoding="utf-8") as f:
        key_text = f.read()
    # .env files often keep new lines as \n. Put the real line breaks back.
    key_text = key_text.replace("\\n", "\n")
    now = int(time.time())
    return jwt.encode(
        {
            "iss": _env("CN_APPLE_TEAM_ID"),
            "iat": now,
            "exp": now + 300,
            "aud": "https://appleid.apple.com",
            "sub": _env("CN_APPLE_CLIENT_ID"),
        },
        key_text,
        algorithm="ES256",
        headers={"kid": _env("CN_APPLE_KEY_ID")},
    )


def apple_user(id_token):
    """Check the Apple id_token. Return (email, name)."""
    import jwt

    jwks = jwt.PyJWKClient("https://appleid.apple.com/auth/keys")
    key = jwks.get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token, key.key, algorithms=["RS256"],
        audience=_env("CN_APPLE_CLIENT_ID"), issuer="https://appleid.apple.com",
    )
    email = (claims.get("email") or "").lower()
    if not email:
        email = f"apple-{claims['sub']}@apple.careernova.ai"
    return email, email.split("@")[0]


# ---------- Phone ----------

def normalize_phone(raw):
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if len(digits) == 10:
        # A 10-digit number is an Indian number without the country code.
        digits = "91" + digits
    if len(digits) < 10 or len(digits) > 15:
        raise ValueError("Type your phone number with the country code, for example +91 98765 43210.")
    return "+" + digits


def send_sms_code(phone, code, minutes):
    """Send the login code by SMS, or print it in the server window.

    Return (delivery, error). delivery is "sms" when the SMS went out,
    "console" when Twilio is not set up (local mode, the code prints in the
    server window), or "failed" when Twilio is set up but the SMS did not go
    out. In "failed" mode the code is never shown or printed.
    """
    text = f"Your CareerNova AI login code is {code}. It works for {minutes} minutes."
    if not twilio_configured():
        _print_code(phone, code, minutes)
        return "console", None

    creds = twilio_credentials()
    if creds is None:
        return "failed", "SMS is not set up on this computer."
    sid, sender, username, password = creds
    if not sid.startswith("AC"):
        # An API key SID (SK...) is not the account SID. Without the account
        # SID Twilio has no URL to send the message.
        print(f"[CareerNova] CN_TWILIO_ACCOUNT_SID starts with {sid[:2]!r}, not 'AC'.")
        return "failed", "Could not send the SMS. CN_TWILIO_ACCOUNT_SID must be the Account SID that starts with AC."
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    data = urllib.parse.urlencode({"To": phone, "From": sender, "Body": text}).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            res.read()
    except urllib.error.HTTPError as exc:
        # Twilio sends a short reason in the reply. Pass it on to the user.
        reason = ""
        try:
            reason = json.loads(exc.read().decode("utf-8", "replace")).get("message", "")
        except Exception:
            pass
        print(f"[CareerNova] Could not send the SMS to {phone}: {exc} {reason}")
        if reason:
            return "failed", f"Could not send the SMS. Twilio said: {reason}."
        return "failed", "Could not send the SMS. Check the Twilio keys in .env."
    except Exception as exc:  # SMS can fail for many reasons; keep the app running
        print(f"[CareerNova] Could not send the SMS to {phone}: {exc}")
        return "failed", "Could not send the SMS. Check the Twilio keys in .env."
    print(f"[CareerNova] Login code sent by SMS to {phone}.")
    return "sms", None


def _print_code(phone, code, minutes):
    print(f"[CareerNova] Phone login code for {phone}: {code} (valid for {minutes} minutes)")
