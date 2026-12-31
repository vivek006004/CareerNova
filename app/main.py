"""CareerNova AI backend: FastAPI app with auth and the five modules."""
import io
import json
import os
import random
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from . import db, job_feed, notify, security, social_auth
from .modules import aptitude, interview, jobs, resume, skillgap
from .seed_data import ROLES

BASE_DIR = Path(__file__).resolve().parent.parent
app = FastAPI(title="CareerNova AI", version="0.1.0")


_job_sync_started = False


def _job_sync_worker():
    """Keep job listings fresh: fetch at startup, then check again every hour."""
    time.sleep(3)
    while True:
        try:
            conn = db.get_conn()
            try:
                result = job_feed.auto_sync(conn)
                if result.get("updated"):
                    print(f"[CareerNova] Live jobs updated: {result.get('live_jobs')} jobs.")
            finally:
                conn.close()
        except Exception as exc:
            print(f"[CareerNova] Job update failed: {exc}")
        time.sleep(3600)


@app.on_event("startup")
def startup():
    global _job_sync_started
    db.init_db()
    if not _job_sync_started and os.environ.get("CN_JOB_SYNC", "").lower() not in ("0", "off", "false", "no"):
        _job_sync_started = True
        threading.Thread(target=_job_sync_worker, daemon=True).start()


def get_db():
    conn = db.get_conn()
    try:
        yield conn
    finally:
        conn.close()


def current_user(authorization: str = Header(default=""), conn=Depends(get_db)):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please log in.")
    token = authorization.split(" ", 1)[1].strip()
    row = conn.execute(
        "SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token = ?", (token,)
    ).fetchone()
    if row is None:
        raise HTTPException(401, "Session expired. Please log in again.")
    return row


def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "This page is only for admins.")
    return user


def log_progress(conn, user_id, activity, detail):
    conn.execute(
        "INSERT INTO learning_progress (user_id, activity, detail) VALUES (?, ?, ?)",
        (user_id, activity, detail),
    )


# ---------- schemas ----------

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    password: str = Field(min_length=6, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=1, max_length=12)
    new_password: str = Field(min_length=6, max_length=100)


class ProfileIn(BaseModel):
    education: str = ""
    branch: str = ""
    skills: dict[str, int] = {}
    interests: str = ""
    target_role: str = ""


class ResumeIn(BaseModel):
    title: str = "My Resume"
    full_name: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    linkedin: str = ""
    github: str = ""
    summary: str = ""
    education: list[dict] = []
    skills: list[str] = []
    projects: list[dict] = []
    experience: list[dict] = []
    achievements: list[str] = []


class AnalyseIn(BaseModel):
    target_role: str
    resume_id: int | None = None
    text: str = ""


class AnswerIn(BaseModel):
    question_id: int
    answer: str


class InterviewReportIn(BaseModel):
    role: str = ""
    question_ids: list[int] = []


class BankAnswerIn(BaseModel):
    question_id: int
    answer: str = Field(min_length=1, max_length=4000)


class TestIn(BaseModel):
    answers: dict[int, int] = {}
    category: str | None = None


class SkillGapIn(BaseModel):
    target_role: str = ""


APPLICATION_STATUSES = ["Applied", "Interview", "Offer", "Rejected"]


class ApplicationIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    company: str = Field(min_length=1, max_length=120)
    location: str = Field(default="", max_length=120)
    job_url: str = Field(default="", max_length=500)
    status: str = "Applied"
    notes: str = Field(default="", max_length=1000)
    job_id: int | None = None


class ApplicationUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    company: str | None = Field(default=None, min_length=1, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    job_url: str | None = Field(default=None, max_length=500)
    status: str | None = None
    notes: str | None = Field(default=None, max_length=1000)


class PhoneStartIn(BaseModel):
    phone: str = Field(min_length=5, max_length=30)


class PhoneVerifyIn(BaseModel):
    phone: str = Field(min_length=5, max_length=30)
    code: str = Field(min_length=4, max_length=10)


# ---------- auth ----------

@app.post("/api/register")
def register(payload: RegisterIn, conn=Depends(get_db)):
    try:
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (payload.name, payload.email.lower(), security.hash_password(payload.password)),
        )
    except db.IntegrityError:
        raise HTTPException(400, "This email is already registered.")
    user_id = cur.lastrowid
    conn.execute("INSERT INTO student_profile (user_id) VALUES (?)", (user_id,))
    token = security.new_token()
    conn.execute("INSERT INTO tokens (token, user_id) VALUES (?, ?)", (token, user_id))
    conn.commit()
    return {"token": token, "name": payload.name, "role": "student"}


@app.post("/api/login")
def login(payload: LoginIn, conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM users WHERE email = ?", (payload.email.lower(),)).fetchone()
    if row is None or not security.verify_password(payload.password, row["password_hash"]):
        raise HTTPException(401, "Wrong email or password.")
    token = security.new_token()
    conn.execute("INSERT INTO tokens (token, user_id) VALUES (?, ?)", (token, row["id"]))
    conn.commit()
    return {"token": token, "name": row["name"], "role": row["role"]}


RESET_MINUTES = 15
RESET_MAX_TRIES = 5


def utc_now():
    """Current UTC time without time zone info, to compare with stored text."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@app.post("/api/forgot-password")
def forgot_password(payload: ForgotIn, conn=Depends(get_db)):
    email = payload.email.lower()
    row = conn.execute("SELECT id, name FROM users WHERE email = ?", (email,)).fetchone()
    delivery, error = "unknown", None
    if row is not None:
        code = security.new_reset_code()
        expires = (utc_now() + timedelta(minutes=RESET_MINUTES)).isoformat(sep=" ", timespec="seconds")
        conn.execute(
            """INSERT INTO password_resets (user_id, code_hash, expires_at, attempts, created_at)
               VALUES (?, ?, ?, 0, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET code_hash=excluded.code_hash,
                 expires_at=excluded.expires_at, attempts=0, created_at=CURRENT_TIMESTAMP""",
            (row["id"], security.hash_password(code), expires),
        )
        conn.commit()
        delivery, error = notify.send_reset_code(email, row["name"], code, RESET_MINUTES)
    # Same answer for known and unknown emails, so nobody can check who has an account.
    if delivery == "email":
        message = f"We sent a 6-digit code to your email. It works for {RESET_MINUTES} minutes. Check the spam folder too."
    elif delivery == "console" and error:
        message = f"Could not send the email: {error} The code is in the server window instead."
    elif delivery == "console":
        message = f"Email is not set up, so the code is in the server window. It works for {RESET_MINUTES} minutes."
    else:
        message = (f"If this email has an account, a 6-digit code was sent. It works for {RESET_MINUTES} minutes. "
                   "If email is not set up, the code is in the server window.")
    return {"ok": True, "delivery": delivery, "message": message}


@app.post("/api/reset-password")
def reset_password(payload: ResetIn, conn=Depends(get_db)):
    email = payload.email.lower()
    user = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    reset = None
    if user is not None:
        reset = conn.execute("SELECT * FROM password_resets WHERE user_id = ?", (user["id"],)).fetchone()
    if reset is None:
        raise HTTPException(400, "Ask for a new reset code first.")
    try:
        expires = datetime.fromisoformat(str(reset["expires_at"]))
    except ValueError:
        expires = utc_now() - timedelta(seconds=1)
    if expires < utc_now():
        conn.execute("DELETE FROM password_resets WHERE user_id = ?", (user["id"],))
        conn.commit()
        raise HTTPException(400, "This code has expired. Ask for a new code.")
    if reset["attempts"] >= RESET_MAX_TRIES:
        raise HTTPException(400, "Too many wrong tries. Ask for a new code.")
    if not security.verify_password(payload.code.strip(), reset["code_hash"]):
        conn.execute("UPDATE password_resets SET attempts = attempts + 1 WHERE user_id = ?", (user["id"],))
        conn.commit()
        raise HTTPException(400, "Wrong code. Check the code and try again.")
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (security.hash_password(payload.new_password), user["id"]),
    )
    conn.execute("DELETE FROM password_resets WHERE user_id = ?", (user["id"],))
    conn.execute("DELETE FROM tokens WHERE user_id = ?", (user["id"],))
    conn.commit()
    return {"ok": True, "message": "Password changed. Log in with your new password."}


# ---------- login with Google, Apple and phone ----------

PHONE_CODE_MINUTES = 10
PHONE_MAX_TRIES = 5
STATE_MINUTES = 10


def _issue_token(conn, user_id):
    token = security.new_token()
    conn.execute("INSERT INTO tokens (token, user_id) VALUES (?, ?)", (token, user_id))
    return token


def _find_or_create_user(conn, email, name):
    """Find the account for this email, or make a new student account."""
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is not None:
        return row
    # Social and phone users have no password. Store a random one they never see.
    hidden = security.hash_password(security.new_token())
    try:
        cur = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, hidden),
        )
    except db.IntegrityError:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    user_id = cur.lastrowid
    conn.execute("INSERT INTO student_profile (user_id) VALUES (?)", (user_id,))
    conn.commit()
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def _now_text():
    return utc_now().isoformat(sep=" ", timespec="seconds")


def _save_state(conn, provider):
    state = social_auth.random_state()
    expires = (utc_now() + timedelta(minutes=STATE_MINUTES)).isoformat(sep=" ", timespec="seconds")
    conn.execute("DELETE FROM oauth_states WHERE expires_at < ?", (_now_text(),))
    conn.execute("INSERT INTO oauth_states (state, provider, expires_at) VALUES (?, ?, ?)", (state, provider, expires))
    conn.commit()
    return state


def _check_state(conn, state, provider):
    """One-time check that the login reply matches a login we started."""
    row = conn.execute(
        "SELECT * FROM oauth_states WHERE state = ? AND provider = ?", (state, provider)
    ).fetchone()
    if row is None:
        return False
    conn.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
    conn.commit()
    return str(row["expires_at"]) >= _now_text()


def _base_url(request):
    """Site address for links sent back to the browser.

    CN_PUBLIC_URL wins when it is set. Otherwise use the address the browser
    used to reach us, so a phone on the same Wi-Fi stays on the Wi-Fi address
    and a tunnel keeps its https address.
    """
    if os.environ.get("CN_PUBLIC_URL", "").strip():
        return social_auth.public_url()
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if proto not in ("http", "https"):
        proto = request.url.scheme
    host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    if not host:
        host = request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}".rstrip("/")


def _login_redirect(token, request):
    return RedirectResponse(f"{_base_url(request)}/?oauth_token={token}", status_code=302)


def _login_failed(code, request):
    return RedirectResponse(f"{_base_url(request)}/?auth_error={code}", status_code=302)


@app.get("/api/auth/providers")
def auth_providers():
    return social_auth.providers()


@app.get("/api/auth/google/start")
def google_start(request: Request, conn=Depends(get_db)):
    if not social_auth.google_configured():
        return _login_failed("google_not_set", request)
    base = _base_url(request)
    if not social_auth.google_allows(base):
        # Google says no to http://192.168.x.x and other plain-HTTP hosts.
        return _login_failed("google_needs_https", request)
    redirect_uri = social_auth.callback_url("google", base)
    return RedirectResponse(
        social_auth.google_auth_url(_save_state(conn, "google"), redirect_uri), status_code=302
    )


@app.get("/api/auth/google/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = "",
                    conn=Depends(get_db)):
    if error or not code:
        return _login_failed("google_cancelled", request)
    if not social_auth.google_configured():
        return _login_failed("google_not_set", request)
    if not _check_state(conn, state, "google"):
        return _login_failed("state", request)
    redirect_uri = social_auth.callback_url("google", _base_url(request))
    try:
        email, name = social_auth.google_user(code, redirect_uri)
    except Exception as exc:
        print(f"[CareerNova] Google login failed: {exc}")
        return _login_failed("google_failed", request)
    user = _find_or_create_user(conn, email, name)
    token = _issue_token(conn, user["id"])
    log_progress(conn, user["id"], "login", "Google login")
    conn.commit()
    return _login_redirect(token, request)


@app.get("/api/auth/apple/start")
def apple_start(request: Request, conn=Depends(get_db)):
    if not social_auth.apple_configured():
        return _login_failed("apple_not_set", request)
    redirect_uri = social_auth.callback_url("apple", _base_url(request))
    return RedirectResponse(
        social_auth.apple_auth_url(_save_state(conn, "apple"), redirect_uri), status_code=302
    )


@app.post("/api/auth/apple/callback")
def apple_callback(request: Request, state: str = Form(""), id_token: str = Form(""), user: str = Form(""),
                   error: str = Form(""), conn=Depends(get_db)):
    if error or not id_token:
        return _login_failed("apple_cancelled", request)
    if not social_auth.apple_configured():
        return _login_failed("apple_not_set", request)
    if not _check_state(conn, state, "apple"):
        return _login_failed("state", request)
    try:
        email, name = social_auth.apple_user(id_token)
    except Exception as exc:
        print(f"[CareerNova] Apple login failed: {exc}")
        return _login_failed("apple_failed", request)
    # Apple sends the person's name only on the first login, as JSON text.
    if user:
        try:
            full = (json.loads(user).get("name") or {})
            shown = " ".join(p for p in [full.get("firstName"), full.get("lastName")] if p).strip()
            if shown:
                name = shown
        except Exception:
            pass
    account = _find_or_create_user(conn, email, name)
    token = _issue_token(conn, account["id"])
    log_progress(conn, account["id"], "login", "Apple login")
    conn.commit()
    return _login_redirect(token, request)


@app.post("/api/auth/phone/start")
def phone_start(payload: PhoneStartIn, conn=Depends(get_db)):
    try:
        phone = social_auth.normalize_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    code = security.new_reset_code()
    expires = (utc_now() + timedelta(minutes=PHONE_CODE_MINUTES)).isoformat(sep=" ", timespec="seconds")
    conn.execute(
        """INSERT INTO phone_codes (phone, code_hash, expires_at, attempts, created_at)
           VALUES (?, ?, ?, 0, CURRENT_TIMESTAMP)
           ON CONFLICT(phone) DO UPDATE SET code_hash=excluded.code_hash,
             expires_at=excluded.expires_at, attempts=0, created_at=CURRENT_TIMESTAMP""",
        (phone, security.hash_password(code), expires),
    )
    conn.commit()
    delivery, error = social_auth.send_sms_code(phone, code, PHONE_CODE_MINUTES)
    if delivery == "sms":
        message = f"We sent a 6-digit code to {phone}. It works for {PHONE_CODE_MINUTES} minutes."
        return {"ok": True, "delivery": delivery, "message": message, "phone": phone}
    if delivery == "console":
        # Local mode: Twilio is not set up. Show the code on the page so login
        # still works on this computer. This never runs when Twilio is set up.
        message = (
            f"SMS is off on this computer. Your code is shown on this page. "
            f"It works for {PHONE_CODE_MINUTES} minutes."
        )
        return {"ok": True, "delivery": delivery, "message": message, "phone": phone, "dev_code": code}
    # Twilio is set up and the SMS did not go out. Do not show or print the code.
    conn.execute("DELETE FROM phone_codes WHERE phone = ?", (phone,))
    conn.commit()
    print(f"[CareerNova] SMS not sent to {phone}: {error}")
    raise HTTPException(503, error or "Could not send the SMS. Please try again later.")


@app.post("/api/auth/phone/verify")
def phone_verify(payload: PhoneVerifyIn, conn=Depends(get_db)):
    try:
        phone = social_auth.normalize_phone(payload.phone)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    row = conn.execute("SELECT * FROM phone_codes WHERE phone = ?", (phone,)).fetchone()
    if row is None:
        raise HTTPException(400, "Press 'Send code' first.")
    if row["attempts"] >= PHONE_MAX_TRIES:
        raise HTTPException(429, "Too many wrong codes. Ask for a new code.")
    if str(row["expires_at"]) < _now_text():
        raise HTTPException(400, "This code is old. Ask for a new code.")
    if not security.verify_password(payload.code.strip(), row["code_hash"]):
        conn.execute("UPDATE phone_codes SET attempts = attempts + 1 WHERE phone = ?", (phone,))
        conn.commit()
        raise HTTPException(400, "Wrong code. Check the digits and try again.")
    conn.execute("DELETE FROM phone_codes WHERE phone = ?", (phone,))
    email = f"phone-{phone.lstrip('+')}@phone.careernova.ai"
    name = "Phone user " + phone[-4:]
    user = _find_or_create_user(conn, email, name)
    token = _issue_token(conn, user["id"])
    log_progress(conn, user["id"], "login", "Phone login")
    conn.commit()
    return {"token": token, "name": user["name"], "role": user["role"]}


@app.post("/api/logout")
def logout(authorization: str = Header(default=""), conn=Depends(get_db)):
    token = authorization.replace("Bearer ", "").strip()
    conn.execute("DELETE FROM tokens WHERE token = ?", (token,))
    conn.commit()
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"]}


# ---------- profile and roles ----------

@app.get("/api/roles")
def roles():
    return {"roles": jobs.role_options()}


@app.get("/api/profile")
def get_profile(user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM student_profile WHERE user_id = ?", (user["id"],)).fetchone()
    if row is None:
        return {"education": "", "branch": "", "skills": {}, "interests": "", "target_role": ""}
    return {
        "education": row["education"], "branch": row["branch"],
        "skills": json.loads(row["skills"] or "{}"),
        "interests": row["interests"], "target_role": row["target_role"],
    }


@app.put("/api/profile")
def save_profile(payload: ProfileIn, user=Depends(current_user), conn=Depends(get_db)):
    if any(level not in (0, 1, 2) for level in payload.skills.values()):
        raise HTTPException(400, "Skill level must be 0, 1 or 2.")
    conn.execute(
        """INSERT INTO student_profile (user_id, education, branch, skills, interests, target_role, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(user_id) DO UPDATE SET education=excluded.education, branch=excluded.branch,
             skills=excluded.skills, interests=excluded.interests, target_role=excluded.target_role,
             updated_at=CURRENT_TIMESTAMP""",
        (user["id"], payload.education, payload.branch, json.dumps(payload.skills),
         payload.interests, payload.target_role),
    )
    log_progress(conn, user["id"], "profile", "Updated profile and skills.")
    conn.commit()
    return {"ok": True}


# ---------- resume builder ----------

@app.post("/api/resume")
def create_resume(payload: ResumeIn, user=Depends(current_user), conn=Depends(get_db)):
    data = payload.model_dump()
    title = data.pop("title")
    cur = conn.execute(
        "INSERT INTO resumes (user_id, title, content) VALUES (?, ?, ?)",
        (user["id"], title, json.dumps(data)),
    )
    log_progress(conn, user["id"], "resume", f"Built resume: {title}.")
    conn.commit()
    return {"id": cur.lastrowid, "text": resume.resume_text(data)}


@app.get("/api/resumes")
def list_resumes(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT id, title, created_at FROM resumes WHERE user_id = ? ORDER BY id DESC", (user["id"],)
    ).fetchall()
    return {"resumes": [dict(r) for r in rows]}


@app.get("/api/resume/{resume_id}/pdf")
def resume_pdf(resume_id: int, user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute(
        "SELECT * FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user["id"])
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Resume not found.")
    content = json.loads(row["content"])
    pdf = resume.build_pdf(content)
    name = "".join(ch for ch in str(content.get("full_name", "")) if ch.isalnum() or ch == " ").split()
    safe = "_".join(name[:2]) or f"Resume_{resume_id}"
    return StreamingResponse(
        io.BytesIO(pdf), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe}_Resume.pdf"'},
    )


# ---------- resume analysis ----------

@app.post("/api/analyse")
def analyse(payload: AnalyseIn, user=Depends(current_user), conn=Depends(get_db)):
    text = payload.text
    if not text.strip() and payload.resume_id:
        row = conn.execute(
            "SELECT content FROM resumes WHERE id = ? AND user_id = ?",
            (payload.resume_id, user["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Resume not found.")
        text = resume.resume_text(json.loads(row["content"]))
    if len(text.split()) < 20:
        raise HTTPException(400, "Add or paste more resume text (at least 20 words).")
    try:
        result = resume.analyse(text, payload.target_role)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    conn.execute(
        """INSERT INTO resume_analysis (user_id, resume_id, target_role, score, found_skills,
           missing_skills, suggestions) VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (user["id"], payload.resume_id, payload.target_role, result["score"],
         json.dumps(result["found_skills"]), json.dumps(result["missing_skills"]),
         json.dumps(result["suggestions"])),
    )
    log_progress(conn, user["id"], "resume_analysis",
                 f"Analysed resume for {payload.target_role} (score {result['score']}).")
    conn.commit()
    return result


@app.post("/api/resume/upload")
async def upload_resume(file: UploadFile = File(...), user=Depends(current_user)):
    raw = await file.read()
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF file.")
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        raise HTTPException(400, "Could not read this PDF. Copy the text and paste it instead.")
    if len(text.split()) < 20:
        raise HTTPException(400, "This PDF has little or no text. Copy the text and paste it instead.")
    return {"text": text[:8000]}


# ---------- interview ----------

@app.get("/api/interview/questions")
def interview_questions(role: str = "", kind: str = "practice",
                        user=Depends(current_user), conn=Depends(get_db)):
    kind = kind.lower() if kind.lower() in ("practice", "real") else "practice"
    rows = conn.execute(
        """SELECT iq.id, iq.role, iq.question, iq.expected_keywords,
                  (SELECT MAX(ir.score) FROM interview_results ir
                   WHERE ir.user_id = ? AND ir.question_id = iq.id) AS best_score
           FROM interview_questions iq
           WHERE iq.role IN (?, 'General') AND iq.kind = ?
           ORDER BY (iq.role = ?) DESC, iq.role, iq.id""",
        (user["id"], role or "", kind, role or ""),
    ).fetchall()
    return {"questions": [{
        "id": r["id"],
        "role": r["role"],
        "question": r["question"],
        "keywords": [k.strip() for k in r["expected_keywords"].split(",") if k.strip()],
        "best_score": r["best_score"],
    } for r in rows]}


@app.post("/api/interview/answer")
def interview_answer(payload: AnswerIn, user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM interview_questions WHERE id = ?", (payload.question_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Question not found.")
    if len(payload.answer.split()) < 3:
        raise HTTPException(400, "Please write a longer answer.")
    result = interview.evaluate(row["question"], row["expected_keywords"], payload.answer)
    conn.execute(
        "INSERT INTO interview_results (user_id, question_id, answer, score, feedback) VALUES (?, ?, ?, ?, ?)",
        (user["id"], row["id"], payload.answer, result["score"], json.dumps(result["feedback"])),
    )
    log_progress(conn, user["id"], "interview", f"Practised {row['role']} question (score {result['score']}).")
    conn.commit()
    return {"score": result["score"], "feedback": result["feedback"], "missing": result["missing"]}


@app.get("/api/interview/history")
def interview_history(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        """SELECT ir.score, ir.feedback, ir.created_at, iq.question, iq.role
           FROM interview_results ir JOIN interview_questions iq ON iq.id = ir.question_id
           WHERE ir.user_id = ? ORDER BY ir.id DESC LIMIT 20""", (user["id"],)
    ).fetchall()
    return {"history": [{**dict(r), "feedback": json.loads(r["feedback"])} for r in rows]}


@app.post("/api/interview/report")
def interview_report(payload: InterviewReportIn, user=Depends(current_user), conn=Depends(get_db)):
    ids = list(dict.fromkeys(payload.question_ids))
    if not ids:
        raise HTTPException(400, "Answer at least one question first.")
    marks = ",".join("?" for _ in ids)
    questions = conn.execute(
        f"SELECT * FROM interview_questions WHERE id IN ({marks})", tuple(ids)
    ).fetchall()
    order = {qid: i for i, qid in enumerate(ids)}
    items = []
    for row in sorted(questions, key=lambda r: order.get(r["id"], 0)):
        result_row = conn.execute(
            "SELECT * FROM interview_results WHERE user_id = ? AND question_id = ? "
            "ORDER BY id DESC LIMIT 1", (user["id"], row["id"]),
        ).fetchone()
        if result_row is None:
            continue
        result = interview.evaluate(row["question"], row["expected_keywords"], result_row["answer"])
        items.append({
            "question_id": row["id"],
            "role": row["role"],
            "question": row["question"],
            "answer": result_row["answer"],
            "score": result["score"],
            "feedback": result["feedback"],
            "matched": result["matched"],
            "missing": result["missing"],
        })
    if not items:
        raise HTTPException(400, "Answer at least one question first.")
    report = interview.build_report(items)
    log_progress(conn, user["id"], "interview",
                 f"Completed AI voice interview for {payload.role or 'General'} (score {report['overall']}).")
    conn.commit()
    return {**report, "role": payload.role, "items": items}


# ---------- interview answer bank ----------

def _bank_card_public(row):
    return {key: row[key] for key in (
        "id", "question_id", "question", "role", "answer", "score", "created_at", "updated_at",
    )}


@app.get("/api/interview/bank")
def list_answer_bank(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT * FROM answer_bank WHERE user_id = ? ORDER BY id DESC", (user["id"],)
    ).fetchall()
    return {"cards": [_bank_card_public(r) for r in rows]}


@app.post("/api/interview/bank")
def save_answer_bank(payload: BankAnswerIn, user=Depends(current_user), conn=Depends(get_db)):
    question = conn.execute(
        "SELECT * FROM interview_questions WHERE id = ?", (payload.question_id,)
    ).fetchone()
    if question is None:
        raise HTTPException(404, "Question not found.")
    answer = payload.answer.strip()
    if len(answer.split()) < 3:
        raise HTTPException(400, "Please write a longer answer.")
    result = interview.evaluate(question["question"], question["expected_keywords"], answer)
    existing = conn.execute(
        "SELECT id FROM answer_bank WHERE user_id = ? AND question_id = ?",
        (user["id"], question["id"]),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE answer_bank SET answer = ?, score = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (answer, result["score"], existing["id"]),
        )
        card_id, updated = existing["id"], True
    else:
        cur = conn.execute(
            "INSERT INTO answer_bank (user_id, question_id, question, role, answer, score) VALUES (?, ?, ?, ?, ?, ?)",
            (user["id"], question["id"], question["question"], question["role"], answer, result["score"]),
        )
        card_id, updated = cur.lastrowid, False
        log_progress(conn, user["id"], "interview", f"Saved an answer to the answer bank: {question['role']}.")
    conn.commit()
    row = conn.execute("SELECT * FROM answer_bank WHERE id = ?", (card_id,)).fetchone()
    return {"card": _bank_card_public(row), "updated": updated}


@app.delete("/api/interview/bank/{card_id}")
def delete_answer_bank(card_id: int, user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute(
        "SELECT id FROM answer_bank WHERE id = ? AND user_id = ?", (card_id, user["id"])
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Answer not found.")
    conn.execute("DELETE FROM answer_bank WHERE id = ?", (card_id,))
    conn.commit()
    return {"ok": True, "id": card_id}


# ---------- aptitude ----------

DIFFICULTY_ORDER = ("easy", "medium", "hard")


@app.get("/api/aptitude/questions")
def aptitude_questions(category: str = "", difficulty: str = "", set_no: int | None = None,
                       user=Depends(current_user), conn=Depends(get_db)):
    sql = "SELECT id, category, question, options, topic, difficulty, set_no FROM aptitude_questions"
    where, args = [], []
    if category:
        where.append("category = ?")
        args.append(category)
    if difficulty:
        where.append("difficulty = ?")
        args.append(difficulty.lower())
    if set_no is not None:
        where.append("set_no = ?")
        args.append(set_no)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY difficulty, set_no, id"
    rows = conn.execute(sql, tuple(args)).fetchall()

    sets: dict[str, list[int]] = {}
    for row in conn.execute(
        "SELECT DISTINCT difficulty, set_no FROM aptitude_questions ORDER BY difficulty, set_no"
    ).fetchall():
        sets.setdefault(row["difficulty"], []).append(row["set_no"])
    return {
        "questions": [{**dict(r), "options": json.loads(r["options"])} for r in rows],
        "difficulties": [d for d in DIFFICULTY_ORDER if d in sets],
        "sets": sets,
    }


@app.get("/api/aptitude/drill")
def aptitude_drill(topics: str = "", limit: int = 10, user=Depends(current_user), conn=Depends(get_db)):
    """Build a fresh practice set from the weak topics of the last result."""
    names = []
    for raw in topics.split(","):
        name = raw.strip()
        if name and name not in names:
            names.append(name)
    if not names:
        raise HTTPException(400, "No weak topics given.")
    marks = ",".join("?" for _ in names)
    rows = conn.execute(
        "SELECT id, category, question, options, topic, difficulty, set_no "
        f"FROM aptitude_questions WHERE topic IN ({marks}) ORDER BY id",
        tuple(names),
    ).fetchall()
    if not rows:
        raise HTTPException(404, "No questions found for these topics.")
    limit = max(1, min(limit, 20))
    picked = random.sample(rows, min(limit, len(rows)))
    order = {"easy": 0, "medium": 1, "hard": 2}
    picked.sort(key=lambda r: (order.get(r["difficulty"], 3), r["id"]))
    return {
        "questions": [{**dict(r), "options": json.loads(r["options"])} for r in picked],
        "topics": names,
        "available": len(rows),
    }


@app.post("/api/aptitude/submit")
def aptitude_submit(payload: TestIn, user=Depends(current_user), conn=Depends(get_db)):
    answers = {int(k): v for k, v in payload.answers.items()}
    if not answers:
        raise HTTPException(400, "No answers submitted.")
    # Score only the questions that the student answered (the chosen set).
    marks = ",".join("?" for _ in answers)
    rows = conn.execute(
        f"SELECT * FROM aptitude_questions WHERE id IN ({marks}) ORDER BY id", tuple(answers.keys())
    ).fetchall()
    if not rows:
        raise HTTPException(400, "No answers submitted.")
    result = aptitude.score_test(rows, answers)
    conn.execute(
        "INSERT INTO aptitude_results (user_id, score, total, weak_topics) VALUES (?, ?, ?, ?)",
        (user["id"], result["score"], result["total"], json.dumps(result["weak_topics"])),
    )
    first = rows[0]
    label = f"{str(first['difficulty']).title()}, set {first['set_no']}"
    log_progress(conn, user["id"], "aptitude", f"Aptitude test ({label}): {result['score']}/{result['total']}.")
    conn.commit()
    return result


@app.get("/api/aptitude/history")
def aptitude_history(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT score, total, weak_topics, created_at FROM aptitude_results WHERE user_id = ? ORDER BY id DESC LIMIT 10",
        (user["id"],),
    ).fetchall()
    return {"history": [{**dict(r), "weak_topics": json.loads(r["weak_topics"])} for r in rows]}


# ---------- jobs ----------

@app.get("/api/jobs/recommend")
def recommend_jobs(q: str = "", location: str = "", work_mode: str = "",
                   job_type: str = "", min_score: float = 0.0, limit: int = 5,
                   user=Depends(current_user), conn=Depends(get_db)):
    profile = conn.execute("SELECT * FROM student_profile WHERE user_id = ?", (user["id"],)).fetchone()
    if profile is None:
        raise HTTPException(400, "Complete your profile first.")
    limit = max(0, min(limit, 200))
    job_rows = conn.execute("SELECT * FROM jobs").fetchall()
    saved_ids = {row["job_id"] for row in conn.execute(
        "SELECT job_id FROM saved_jobs WHERE user_id = ?", (user["id"],)).fetchall()}
    results = jobs.recommend(
        profile, job_rows, limit=limit, q=q, location=location, work_mode=work_mode,
        job_type=job_type, min_score=min_score, saved_ids=saved_ids,
    )
    conn.execute("DELETE FROM recommendations WHERE user_id = ?", (user["id"],))
    for item in results:
        conn.execute(
            "INSERT INTO recommendations (user_id, job_id, score, reason) VALUES (?, ?, ?, ?)",
            (user["id"], item["job_id"], item["score"], item["reason"]),
        )
    log_progress(conn, user["id"], "jobs", f"Viewed {len(results)} job recommendations.")
    conn.commit()
    meta = job_feed.get_meta(conn)
    return {
        "recommendations": results,
        "total_jobs": len(job_rows),
        "live_jobs": int(meta.get("jobs_live") or 0),
        "updated_at": meta.get("jobs_synced_at", ""),
    }


@app.post("/api/jobs/refresh")
def refresh_live_jobs(user=Depends(current_user), conn=Depends(get_db)):
    """Fetch fresh jobs from the internet now (at most once a minute)."""
    result = job_feed.refresh_jobs(conn, force=True, min_gap_minutes=1)
    if result.get("error"):
        raise HTTPException(503, "Could not reach the job sites. Check your internet and try again.")
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    return {
        "ok": True,
        "updated": bool(result.get("updated")),
        "live_jobs": int(result.get("live_jobs") or 0),
        "total_jobs": total,
        "updated_at": result.get("synced_at", ""),
    }


@app.get("/api/jobs/search")
def search_jobs(q: str = "", location: str = "", work_mode: str = "",
                job_type: str = "", sort: str = "experience", limit: int = 50,
                user=Depends(current_user), conn=Depends(get_db)):
    limit = max(0, min(limit, 200))
    job_rows = conn.execute("SELECT * FROM jobs").fetchall()
    saved_ids = {row["job_id"] for row in conn.execute(
        "SELECT job_id FROM saved_jobs WHERE user_id = ?", (user["id"],)).fetchall()}
    found = jobs.search_jobs(
        job_rows, q=q, location=location, work_mode=work_mode, job_type=job_type,
        sort=sort, limit=0, saved_ids=saved_ids,
    )
    meta = job_feed.get_meta(conn)
    return {
        "jobs": found[:limit] if limit > 0 else found,
        "total": len(found),
        "total_jobs": len(job_rows),
        "live_jobs": int(meta.get("jobs_live") or 0),
        "updated_at": meta.get("jobs_synced_at", ""),
        "locations": sorted({row["location"] for row in job_rows if row["location"]}),
        "work_modes": jobs.WORK_MODES,
        "job_types": jobs.JOB_TYPES,
    }


@app.get("/api/jobs/saved")
def saved_jobs(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        """SELECT j.*, s.created_at AS saved_at FROM saved_jobs s
           JOIN jobs j ON j.id = s.job_id
           WHERE s.user_id = ? ORDER BY s.id DESC""",
        (user["id"],),
    ).fetchall()
    return {"jobs": [{**jobs.job_public(row, saved=True), "saved_at": row["saved_at"]} for row in rows]}


@app.post("/api/jobs/{job_id}/save")
def toggle_saved_job(job_id: int, user=Depends(current_user), conn=Depends(get_db)):
    job = conn.execute("SELECT id, title FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if job is None:
        raise HTTPException(404, "Job not found.")
    existing = conn.execute(
        "SELECT id FROM saved_jobs WHERE user_id = ? AND job_id = ?", (user["id"], job_id)
    ).fetchone()
    if existing:
        conn.execute("DELETE FROM saved_jobs WHERE id = ?", (existing["id"],))
        saved = False
    else:
        conn.execute(
            "INSERT INTO saved_jobs (user_id, job_id) VALUES (?, ?)", (user["id"], job_id)
        )
        log_progress(conn, user["id"], "jobs", f"Saved job: {job['title']}.")
        saved = True
    conn.commit()
    return {"job_id": job_id, "saved": saved}


# ---------- job application tracker ----------

def _clean_status(status):
    for name in APPLICATION_STATUSES:
        if status and status.strip().lower() == name.lower():
            return name
    raise HTTPException(400, "Status must be Applied, Interview, Offer or Rejected.")


def _application_public(row):
    return {key: row[key] for key in (
        "id", "job_id", "title", "company", "location", "job_url", "status", "notes", "created_at", "updated_at",
    )}


@app.get("/api/applications")
def list_applications(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT * FROM applications WHERE user_id = ? ORDER BY id DESC", (user["id"],)
    ).fetchall()
    counts = {name: 0 for name in APPLICATION_STATUSES}
    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] += 1
    return {"applications": [_application_public(r) for r in rows], "counts": counts}


@app.post("/api/applications")
def add_application(payload: ApplicationIn, user=Depends(current_user), conn=Depends(get_db)):
    status = _clean_status(payload.status)
    job_id = payload.job_id
    if job_id is not None:
        exists = conn.execute("SELECT id FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if exists is None:
            job_id = None
    cur = conn.execute(
        """INSERT INTO applications (user_id, job_id, title, company, location, job_url, status, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (user["id"], job_id, payload.title.strip(), payload.company.strip(), payload.location.strip(),
         payload.job_url.strip(), status, payload.notes.strip()),
    )
    log_progress(conn, user["id"], "jobs", f"Added job application: {payload.title.strip()} at {payload.company.strip()}.")
    conn.commit()
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"application": _application_public(row)}


@app.post("/api/jobs/{job_id}/apply")
def apply_to_job(job_id: int, user=Depends(current_user), conn=Depends(get_db)):
    """One click apply: add the job to the user's application tracker as Applied."""
    job = conn.execute(
        "SELECT id, title, company, location, url FROM jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if job is None:
        raise HTTPException(404, "Job not found.")
    existing = conn.execute(
        "SELECT * FROM applications WHERE user_id = ? AND job_id = ? ORDER BY id DESC LIMIT 1",
        (user["id"], job_id),
    ).fetchone()
    if existing is not None:
        return {"application": _application_public(existing), "already_applied": True}
    cur = conn.execute(
        """INSERT INTO applications (user_id, job_id, title, company, location, job_url, status, notes)
           VALUES (?, ?, ?, ?, ?, ?, 'Applied', '')""",
        (user["id"], job["id"], job["title"], job["company"], job["location"], job["url"] or ""),
    )
    log_progress(conn, user["id"], "jobs", f"Applied to {job['title']} at {job['company']}.")
    conn.commit()
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"application": _application_public(row), "already_applied": False}


@app.patch("/api/applications/{app_id}")
def update_application(app_id: int, payload: ApplicationUpdateIn,
                        user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute(
        "SELECT * FROM applications WHERE id = ? AND user_id = ?", (app_id, user["id"])
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Application not found.")
    changes = payload.dict(exclude_unset=True)
    if "status" in changes:
        changes["status"] = _clean_status(changes["status"])
    for key in ("title", "company", "location", "job_url", "notes"):
        if key in changes and changes[key] is not None:
            changes[key] = changes[key].strip()
    if any(key in changes and changes[key] is None for key in ("title", "company")):
        raise HTTPException(400, "Job title and company cannot be empty.")
    if any(not changes[key] for key in ("title", "company") if key in changes):
        raise HTTPException(400, "Job title and company cannot be empty.")
    if not changes:
        return {"application": _application_public(row)}
    sets = ", ".join(f"{key} = ?" for key in changes)
    conn.execute(
        f"UPDATE applications SET {sets}, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
        (*changes.values(), app_id, user["id"]),
    )
    if "status" in changes and changes["status"] != row["status"]:
        log_progress(conn, user["id"], "jobs",
                     f"Application for {row['title']} at {row['company']} is now {changes['status']}.")
    conn.commit()
    row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
    return {"application": _application_public(row)}


@app.delete("/api/applications/{app_id}")
def delete_application(app_id: int, user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute(
        "SELECT id FROM applications WHERE id = ? AND user_id = ?", (app_id, user["id"])
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Application not found.")
    conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    conn.commit()
    return {"ok": True, "id": app_id}


# ---------- skill gap ----------

@app.post("/api/skillgap")
def skill_gap(payload: SkillGapIn, user=Depends(current_user), conn=Depends(get_db)):
    profile = conn.execute("SELECT * FROM student_profile WHERE user_id = ?", (user["id"],)).fetchone()
    if profile is None:
        raise HTTPException(400, "Complete your profile first.")
    try:
        result = skillgap.analyse(profile, payload.target_role)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    log_progress(conn, user["id"], "skillgap",
                 f"Skill gap for {result['target_role']}: readiness {result['readiness']}%.")
    conn.commit()
    return result


# ---------- dashboard ----------

DAILY_TASKS = [
    ("interview", "Answer 1 interview question", {"interview"}),
    ("aptitude", "Finish 1 aptitude set", {"aptitude"}),
    ("resume", "Work on your resume or profile", {"resume", "resume_analysis", "profile", "skillgap"}),
]

# Activities that count as real practice (login alone does not count).
PRACTICE_ACTIVITIES = {"profile", "resume", "resume_analysis", "interview", "aptitude", "jobs", "skillgap"}


def _local_date(value):
    """Turn a learning_progress created_at value into the user's local date."""
    if isinstance(value, datetime):
        stamp = value
    else:
        try:
            stamp = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone().date()


def _streak(dates):
    """Count days in a row with practice, ending today (or yesterday if today is not done yet)."""
    today = datetime.now().astimezone().date()
    days = set(dates)
    start = today if today in days else today - timedelta(days=1)
    count = 0
    while start in days:
        count += 1
        start -= timedelta(days=1)
    return count


@app.get("/api/dashboard")
def dashboard(user=Depends(current_user), conn=Depends(get_db)):
    uid = user["id"]
    analyses = conn.execute(
        "SELECT COUNT(*) c, COALESCE(AVG(score), 0) avg FROM resume_analysis WHERE user_id = ?", (uid,)
    ).fetchone()
    interviews = conn.execute(
        "SELECT COUNT(*) c, COALESCE(AVG(score), 0) avg FROM interview_results WHERE user_id = ?", (uid,)
    ).fetchone()
    tests = conn.execute(
        "SELECT COUNT(*) c, COALESCE(AVG(100.0 * score / total), 0) avg FROM aptitude_results WHERE user_id = ?",
        (uid,),
    ).fetchone()
    progress = conn.execute(
        "SELECT activity, detail, created_at FROM learning_progress WHERE user_id = ? ORDER BY id DESC LIMIT 12",
        (uid,),
    ).fetchall()
    all_progress = conn.execute(
        "SELECT activity, created_at FROM learning_progress WHERE user_id = ?", (uid,)
    ).fetchall()
    saved_jobs_count = conn.execute(
        "SELECT COUNT(*) FROM saved_jobs WHERE user_id = ?", (uid,)
    ).fetchone()[0]
    profile = conn.execute(
        "SELECT target_role, skills FROM student_profile WHERE user_id = ?", (uid,)
    ).fetchone()

    # Today's goal and streak
    today = datetime.now().astimezone().date()
    today_activity = set()
    practice_dates = []
    activity_by_day = {}
    for row in all_progress:
        day = _local_date(row["created_at"])
        activity = row["activity"]
        if activity in PRACTICE_ACTIVITIES:
            if day:
                practice_dates.append(day)
                activity_by_day.setdefault(day, set()).add(activity)
            if day == today:
                today_activity.add(activity)
    tasks = [
        {"key": key, "label": label, "done": bool(today_activity & acts), "go": key}
        for key, label, acts in DAILY_TASKS
    ]
    done_count = sum(1 for t in tasks if t["done"])
    streak = _streak(practice_dates)
    goal_days = [
        d for d, acts in activity_by_day.items()
        if all(acts & task_acts for _, _, task_acts in DAILY_TASKS)
    ]

    # Simple badges
    has_profile = bool(profile and (profile["target_role"] or (profile["skills"] or "{}") not in ("", "{}")))
    badges = [
        {"key": "first", "icon": "🌟", "name": "First step", "note": "Do your first practice task", "earned": bool(practice_dates)},
        {"key": "profile", "icon": "👤", "name": "Profile ready", "note": "Save your target role and skills", "earned": has_profile},
        {"key": "resume", "icon": "📄", "name": "Resume starter", "note": "Build or check your resume", "earned": bool(analyses["c"]) or any(r["activity"] in ("resume", "resume_analysis") for r in all_progress)},
        {"key": "interview1", "icon": "🎤", "name": "First answer", "note": "Answer 1 interview question", "earned": bool(interviews["c"])},
        {"key": "interview10", "icon": "🏆", "name": "Interview pro", "note": "Answer 10 interview questions", "earned": interviews["c"] >= 10},
        {"key": "aptitude1", "icon": "🧠", "name": "Quiz starter", "note": "Finish 1 aptitude set", "earned": bool(tests["c"])},
        {"key": "aptitude_ace", "icon": "🎯", "name": "Aptitude ace", "note": "Keep an aptitude average of 70% or more", "earned": bool(tests["c"]) and tests["avg"] >= 70},
        {"key": "job", "icon": "💼", "name": "Job hunter", "note": "Save 1 job", "earned": saved_jobs_count >= 1},
        {"key": "streak3", "icon": "🔥", "name": "3-day streak", "note": "Practice 3 days in a row", "earned": streak >= 3},
        {"key": "goal", "icon": "✅", "name": "Goal getter", "note": "Finish all of today's tasks in one day", "earned": bool(goal_days)},
    ]

    return {
        "resume_analyses": analyses["c"],
        "average_resume_score": round(analyses["avg"], 1),
        "interview_answers": interviews["c"],
        "average_interview_score": round(interviews["avg"], 1),
        "aptitude_tests": tests["c"],
        "average_aptitude_percent": round(tests["avg"], 1),
        "saved_jobs": saved_jobs_count,
        "activity": [dict(r) for r in progress],
        "daily": {
            "tasks": tasks,
            "done": done_count,
            "total": len(tasks),
            "percent": round(100 * done_count / len(tasks)),
            "all_done": done_count == len(tasks),
        },
        "streak": streak,
        "badges": badges,
    }


# ---------- admin ----------

@app.get("/api/admin/stats")
def admin_stats(admin=Depends(admin_user), conn=Depends(get_db)):
    one = lambda sql, args=(): conn.execute(sql, args).fetchone()

    def scalar(sql, args=()):
        row = one(sql, args)
        return row[0] if row else 0

    role_rows = conn.execute(
        """SELECT target_role, COUNT(*) c FROM student_profile
           WHERE target_role <> '' GROUP BY target_role ORDER BY c DESC LIMIT 8"""
    ).fetchall()

    missing = {}
    for row in conn.execute("SELECT missing_skills FROM resume_analysis").fetchall():
        try:
            for skill in json.loads(row[0] or "[]"):
                missing[skill] = missing.get(skill, 0) + 1
        except (ValueError, TypeError):
            continue
    top_missing = sorted(missing.items(), key=lambda kv: kv[1], reverse=True)[:10]

    recent = conn.execute(
        "SELECT id, name, email, role, created_at FROM users ORDER BY id DESC LIMIT 10"
    ).fetchall()

    return {
        "students": scalar("SELECT COUNT(*) FROM users WHERE role = 'student'"),
        "resumes": scalar("SELECT COUNT(*) FROM resumes"),
        "resume_analyses": scalar("SELECT COUNT(*) FROM resume_analysis"),
        "interview_answers": scalar("SELECT COUNT(*) FROM interview_results"),
        "aptitude_tests": scalar("SELECT COUNT(*) FROM aptitude_results"),
        "average_resume_score": round(scalar("SELECT COALESCE(AVG(score), 0) FROM resume_analysis"), 1),
        "average_interview_score": round(scalar("SELECT COALESCE(AVG(score), 0) FROM interview_results"), 1),
        "average_aptitude_percent": round(
            scalar("SELECT COALESCE(AVG(100.0 * score / total), 0) FROM aptitude_results"), 1
        ),
        "requested_roles": [{"role": r["target_role"], "count": r["c"]} for r in role_rows],
        "top_missing_skills": [{"skill": s, "count": c} for s, c in top_missing],
        "content": {
            "interview_questions": scalar("SELECT COUNT(*) FROM interview_questions"),
            "aptitude_questions": scalar("SELECT COUNT(*) FROM aptitude_questions"),
            "jobs": scalar("SELECT COUNT(*) FROM jobs"),
        },
        "recent_users": [dict(r) for r in recent],
    }


@app.get("/api/admin/students")
def admin_students(admin=Depends(admin_user), conn=Depends(get_db)):
    rows = conn.execute(
        """SELECT u.id, u.name, u.email, u.role, u.created_at,
                  COALESCE(sp.target_role, '') target_role,
                  (SELECT COUNT(*) FROM resumes r WHERE r.user_id = u.id) resumes,
                  (SELECT COUNT(*) FROM resume_analysis ra WHERE ra.user_id = u.id) analyses,
                  (SELECT COUNT(*) FROM interview_results ir WHERE ir.user_id = u.id) interviews,
                  (SELECT COALESCE(AVG(100.0 * score / total), 0) FROM aptitude_results ar
                     WHERE ar.user_id = u.id) aptitude_percent,
                  (SELECT MAX(created_at) FROM learning_progress lp WHERE lp.user_id = u.id) last_active
           FROM users u LEFT JOIN student_profile sp ON sp.user_id = u.id
           ORDER BY u.id DESC"""
    ).fetchall()
    return {"students": [{**dict(r), "aptitude_percent": round(r["aptitude_percent"], 1)} for r in rows]}


@app.delete("/api/admin/students/{student_id}")
def admin_delete_student(student_id: int, admin=Depends(admin_user), conn=Depends(get_db)):
    row = conn.execute("SELECT id, role, email FROM users WHERE id = ?", (student_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "User not found.")
    if row["role"] == "admin":
        raise HTTPException(400, "You cannot delete an admin account.")
    if row["id"] == admin["id"]:
        raise HTTPException(400, "You cannot delete your own account.")
    conn.execute("DELETE FROM users WHERE id = ?", (student_id,))
    conn.commit()
    return {"ok": True, "deleted": row["email"]}


@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.now().isoformat(timespec="seconds")}


app.mount("/", StaticFiles(directory=BASE_DIR / "static", html=True), name="static")
