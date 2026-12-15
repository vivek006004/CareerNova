"""CareerNova AI backend: FastAPI app with auth and the five modules."""
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from . import db, notify, security
from .modules import aptitude, interview, jobs, resume, skillgap
from .seed_data import ROLES

BASE_DIR = Path(__file__).resolve().parent.parent
app = FastAPI(title="CareerNova AI", version="0.1.0")


@app.on_event("startup")
def startup():
    db.init_db()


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
    summary: str = ""
    education: list[dict] = []
    skills: list[str] = []
    projects: list[dict] = []
    experience: list[dict] = []


class AnalyseIn(BaseModel):
    target_role: str
    resume_id: int | None = None
    text: str = ""


class AnswerIn(BaseModel):
    question_id: int
    answer: str


class TestIn(BaseModel):
    answers: dict[int, int] = {}
    category: str | None = None


class SkillGapIn(BaseModel):
    target_role: str = ""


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
    pdf = resume.build_pdf(json.loads(row["content"]))
    return StreamingResponse(
        io.BytesIO(pdf), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="resume_{resume_id}.pdf"'},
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
    if not file.filename.lower().endswith(".pdf"):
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
def interview_questions(role: str = "", user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT id, role, question FROM interview_questions WHERE role IN (?, 'General') "
        "ORDER BY (role = ?) DESC, role, id",
        (role or "", role or ""),
    ).fetchall()
    return {"questions": [dict(r) for r in rows]}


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
def recommend_jobs(user=Depends(current_user), conn=Depends(get_db)):
    profile = conn.execute("SELECT * FROM student_profile WHERE user_id = ?", (user["id"],)).fetchone()
    if profile is None:
        raise HTTPException(400, "Complete your profile first.")
    job_rows = conn.execute("SELECT * FROM jobs").fetchall()
    results = jobs.recommend(profile, job_rows)
    conn.execute("DELETE FROM recommendations WHERE user_id = ?", (user["id"],))
    for item in results:
        conn.execute(
            "INSERT INTO recommendations (user_id, job_id, score, reason) VALUES (?, ?, ?, ?)",
            (user["id"], item["job_id"], item["score"], item["reason"]),
        )
    log_progress(conn, user["id"], "jobs", f"Viewed {len(results)} job recommendations.")
    conn.commit()
    return {"recommendations": results}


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
    return {
        "resume_analyses": analyses["c"],
        "average_resume_score": round(analyses["avg"], 1),
        "interview_answers": interviews["c"],
        "average_interview_score": round(interviews["avg"], 1),
        "aptitude_tests": tests["c"],
        "average_aptitude_percent": round(tests["avg"], 1),
        "activity": [dict(r) for r in progress],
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
