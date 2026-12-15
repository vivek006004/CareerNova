"""HTTP client for the CareerNova AI API, shared by the Kivy app and test scripts."""
import os

import requests

DEFAULT_BASE_URL = os.environ.get("CN_API_URL", "http://127.0.0.1:8000")


class ApiError(Exception):
    """A request failed. The message is safe to show to the user."""


def _detail(res):
    try:
        data = res.json()
    except ValueError:
        return f"Request failed ({res.status_code})."
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list) and detail:
        first = detail[0]
        return first.get("msg", "Please check your input.") if isinstance(first, dict) else str(first)
    return f"Request failed ({res.status_code})."


class CareerNovaClient:
    def __init__(self, base_url=DEFAULT_BASE_URL, timeout=25):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token = None

    # ---------- low level ----------

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(self, method, path, body=None, raw=False, files=None):
        try:
            res = requests.request(
                method, f"{self.base_url}/api{path}",
                json=body, headers=self._headers(), timeout=self.timeout, files=files,
            )
        except requests.RequestException as exc:
            raise ApiError(
                f"Cannot reach the server at {self.base_url}. Check the address in CN_API_URL."
            ) from exc
        if res.status_code == 401 and self.token:
            self.token = None
            raise ApiError("Session expired. Please log in again.")
        if not res.ok:
            raise ApiError(_detail(res))
        return res if raw else res.json()

    # ---------- auth ----------

    def register(self, name, email, password):
        data = self._request("POST", "/register", {"name": name, "email": email, "password": password})
        self.token = data["token"]
        return data

    def login(self, email, password):
        data = self._request("POST", "/login", {"email": email, "password": password})
        self.token = data["token"]
        return data

    def forgot_password(self, email):
        return self._request("POST", "/forgot-password", {"email": email})

    def reset_password(self, email, code, new_password):
        return self._request("POST", "/reset-password", {
            "email": email, "code": code, "new_password": new_password,
        })

    def logout(self):
        if self.token:
            try:
                self._request("POST", "/logout")
            except ApiError:
                pass
        self.token = None

    def me(self):
        return self._request("GET", "/me")

    # ---------- profile ----------

    def roles(self):
        return self._request("GET", "/roles")["roles"]

    def get_profile(self):
        return self._request("GET", "/profile")

    def save_profile(self, education, branch, skills, interests, target_role):
        return self._request("PUT", "/profile", {
            "education": education, "branch": branch, "skills": skills,
            "interests": interests, "target_role": target_role,
        })

    # ---------- resume ----------

    def create_resume(self, resume):
        return self._request("POST", "/resume", resume)

    def resumes(self):
        return self._request("GET", "/resumes")["resumes"]

    def resume_pdf(self, resume_id):
        res = self._request("GET", f"/resume/{resume_id}/pdf", raw=True)
        return res.content

    # ---------- resume analysis ----------

    def analyse(self, target_role, text="", resume_id=None):
        return self._request("POST", "/analyse", {
            "target_role": target_role, "text": text, "resume_id": resume_id,
        })

    # ---------- interview ----------

    def interview_questions(self, role=""):
        return self._request("GET", f"/interview/questions?role={requests.utils.quote(role)}")["questions"]

    def answer_question(self, question_id, answer):
        return self._request("POST", "/interview/answer", {"question_id": question_id, "answer": answer})

    def interview_history(self):
        return self._request("GET", "/interview/history")["history"]

    # ---------- aptitude ----------

    def aptitude_questions(self, difficulty="", set_no=None):
        query = f"difficulty={requests.utils.quote(difficulty)}"
        if set_no is not None:
            query += f"&set_no={int(set_no)}"
        return self._request("GET", f"/aptitude/questions?{query}")["questions"]

    def submit_test(self, answers):
        return self._request("POST", "/aptitude/submit", {"answers": answers})

    # ---------- jobs and skill gap ----------

    def recommend_jobs(self):
        return self._request("GET", "/jobs/recommend")["recommendations"]

    def skill_gap(self, target_role=""):
        return self._request("POST", "/skillgap", {"target_role": target_role})

    # ---------- dashboard ----------

    def dashboard(self):
        return self._request("GET", "/dashboard")
