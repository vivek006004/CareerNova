"""Smoke test all main routes against a running CareerNova server."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("CN_TEST_URL", "http://127.0.0.1:8100")
EMAIL = os.environ.get("CN_TEST_EMAIL", "smoke@example.com").lower()


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Type", "").startswith("application/pdf"):
                return resp.status, raw
            return resp.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def check(label, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + label + ((" :: " + str(extra)) if extra else ""))
    if not ok:
        FAILED.append(label)


FAILED = []
status, res = call("POST", "/api/register", {"name": "Smoke Test", "email": EMAIL, "password": "secret123"})
if status == 400:
    status, res = call("POST", "/api/login", {"email": EMAIL, "password": "secret123"})
check("register or login", status == 200, res)
token = res.get("token")
uid = res.get("id")

status, res = call("GET", "/api/me", token=token)
check("me", status == 200 and res.get("email") == EMAIL, res)

status, res = call("GET", "/api/roles", token=token)
roles = res.get("roles", [])
check("roles", status == 200 and len(roles) >= 5, len(roles))
role = roles[0]["name"] if roles and isinstance(roles[0], dict) else "Data Analyst"

status, res = call("PUT", "/api/profile", {
    "education": "B.Tech", "branch": "CSE",
    "skills": {"Python": 2, "SQL": 1, "Excel": 0}, "interests": "data",
    "target_role": role,
}, token=token)
check("save profile", status == 200, res)

status, res = call("GET", "/api/profile", token=token)
check("get profile", status == 200 and res.get("education") == "B.Tech", res)

status, res = call("POST", "/api/resume", {
    "title": "Smoke Resume", "full_name": "Smoke Test", "headline": "Analyst",
    "email": EMAIL, "phone": "999", "summary": "I build data reports with Python and SQL for teams.",
    "education": [{"school": "ABC", "degree": "B.Tech", "year": "2026"}],
    "skills": ["Python", "SQL", "Excel"],
    "projects": [{"name": "Sales dashboard", "detail": "Built a dashboard with Python and SQL."}],
    "experience": [],
}, token=token)
check("create resume", status == 200 and res.get("id"), res)
resume_id = res.get("id")

status, res = call("GET", "/api/resumes", token=token)
check("list resumes", status == 200 and len(res.get("resumes", [])) >= 1)

status, pdf = call("GET", f"/api/resume/{resume_id}/pdf", token=token)
check("resume pdf", status == 200 and isinstance(pdf, bytes) and pdf[:4] == b"%PDF", len(pdf) if isinstance(pdf, bytes) else pdf)

status, res = call("POST", "/api/analyse", {"target_role": role, "resume_id": resume_id}, token=token)
check("analyse", status == 200 and "score" in res, res.get("score") if isinstance(res, dict) else res)

status, res = call("GET", "/api/interview/questions?role=" + urllib.parse.quote(role), token=token)
questions = res.get("questions", [])
check("interview questions", status == 200 and len(questions) >= 5, len(questions))

if questions:
    status, res = call("POST", "/api/interview/answer", {
        "question_id": questions[0]["id"],
        "answer": "I use Python and SQL every day to clean data and explain the results to my team.",
    }, token=token)
    check("interview answer", status == 200 and "score" in res, res.get("score") if isinstance(res, dict) else res)

status, res = call("GET", "/api/interview/history", token=token)
check("interview history", status == 200 and len(res.get("history", [])) >= 1)

status, res = call("GET", "/api/aptitude/questions", token=token)
apt = res.get("questions", [])
check("aptitude questions", status == 200 and len(apt) >= 10, len(apt))

if apt:
    answers = {str(q["id"]): 0 for q in apt[:5]}
    status, res = call("POST", "/api/aptitude/submit", {"answers": answers}, token=token)
    check("aptitude submit", status == 200 and res.get("total", 0) >= 5 and "score" in res, {k: res.get(k) for k in ("score", "total", "percent")})

status, res = call("GET", "/api/aptitude/history", token=token)
check("aptitude history", status == 200 and len(res.get("history", [])) >= 1)

status, res = call("GET", "/api/jobs/recommend", token=token)
check("job recommendations", status == 200 and len(res.get("recommendations", [])) >= 1)

status, res = call("POST", "/api/skillgap", {"target_role": role}, token=token)
check("skill gap", status == 200 and "readiness" in res, res.get("readiness") if isinstance(res, dict) else res)

status, res = call("GET", "/api/dashboard", token=token)
check("dashboard", status == 200 and res.get("resume_analyses") >= 1, {k: v for k, v in res.items() if k != "activity"} if isinstance(res, dict) else res)

status, res = call("POST", "/api/login", {"email": EMAIL, "password": "wrongpass"})
check("wrong password gives 401", status == 401, status)

status, res = call("GET", "/api/me")
check("no token gives 401", status == 401, status)

status, res = call("GET", "/api/admin/stats", token=token)
check("student blocked from admin", status == 403, status)

admin_email = os.environ.get("CN_ADMIN_EMAIL", "admin@careernova.ai")
admin_pass = os.environ.get("CN_ADMIN_PASSWORD", "admin123")
status, res = call("POST", "/api/login", {"email": admin_email, "password": admin_pass})
check("admin login", status == 200 and res.get("role") == "admin", res)
admin_token = res.get("token")

if admin_token:
    status, res = call("GET", "/api/admin/stats", token=admin_token)
    check("admin stats", status == 200 and res.get("students", 0) >= 1, res.get("students") if isinstance(res, dict) else res)
    status, res = call("GET", "/api/admin/students", token=admin_token)
    students = res.get("students", [])
    check("admin students", status == 200 and len(students) >= 1, len(students))
    target = next((s for s in students if s["email"] == EMAIL), None)
    if target:
        status, res = call("DELETE", f"/api/admin/students/{target['id']}", token=admin_token)
        check("admin delete student", status == 200, res)
    status, res = call("GET", "/api/admin/stats", token=admin_token)
    check("stats still ok after delete", status == 200)

status, res = call("GET", "/health")
check("health", status == 200 and res.get("status") == "ok", res)

print("FAILED:", FAILED if FAILED else "none")
sys.exit(1 if FAILED else 0)
