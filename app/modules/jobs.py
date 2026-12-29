"""Module 5: job recommendation and job search."""
import json

from ..nlp import similarity
from ..seed_data import ROLES

WORK_MODES = ["Remote", "Hybrid", "On-site"]
JOB_TYPES = ["Full-time", "Internship"]


def profile_text(profile) -> str:
    skills = " ".join(json.loads(profile["skills"] or "{}").keys())
    return " ".join([profile["education"] or "", profile["branch"] or "",
                     skills, profile["interests"] or "", profile["target_role"] or ""]).strip()


def _job_skills(job):
    return json.loads(job["skills"] or "[]")


def _col(job, name):
    """Read an optional column from old databases."""
    try:
        return job[name] or ""
    except (IndexError, KeyError):
        return ""


def job_public(job, saved=False):
    """Job details that are safe to show in lists."""
    return {
        "id": job["id"],
        "title": job["title"],
        "company": job["company"],
        "location": job["location"],
        "experience_months": job["experience_months"],
        "description": job["description"],
        "skills": _job_skills(job),
        "job_type": job["job_type"],
        "work_mode": job["work_mode"],
        "salary": job["salary"],
        "source": _col(job, "source"),
        "url": _col(job, "url"),
        "saved": bool(saved),
    }


def _matches_filters(job, q="", location="", work_mode="", job_type=""):
    q = (q or "").strip().lower()
    location = (location or "").strip().lower()
    work_mode = (work_mode or "").strip().lower()
    job_type = (job_type or "").strip().lower()
    skills = _job_skills(job)
    if q:
        hay = " ".join([job["title"], job["company"], job["location"],
                        job["description"], " ".join(skills)]).lower()
        if not all(word in hay for word in q.split()):
            return False
    if location:
        in_location = location in (job["location"] or "").lower()
        remote_job = location == "remote" and (job["work_mode"] or "").lower() == "remote"
        if not (in_location or remote_job):
            return False
    if work_mode and work_mode != (job["work_mode"] or "").lower():
        return False
    if job_type and job_type != (job["job_type"] or "").lower():
        return False
    return True


def _level(score):
    if score >= 75:
        return "Strong match"
    if score >= 50:
        return "Good match"
    return "Stretch match"


def recommend(profile, jobs, limit: int = 5, q: str = "", location: str = "",
              work_mode: str = "", job_type: str = "", min_score: float = 0.0,
              saved_ids=None) -> list[dict]:
    text = profile_text(profile)
    if not text:
        return []
    target = profile["target_role"] or ""
    profile_skills = set(json.loads(profile["skills"] or "{}").keys())
    saved_ids = set(saved_ids or [])
    results = []
    for job in jobs:
        if not _matches_filters(job, q, location, work_mode, job_type):
            continue
        skills = _job_skills(job)
        job_text = f"{job['title']} {job['description']} {' '.join(skills)}"
        text_score = similarity(text, job_text)
        job_skills = set(skills)
        matched = sorted(job_skills & profile_skills)
        missing = sorted(job_skills - profile_skills)
        coverage = len(matched) / len(job_skills) if job_skills else 0.0
        role_match = bool(target) and target.lower() in job_text.lower()
        title_match = bool(target) and target.lower() in job["title"].lower()
        role_bonus = 0.30 if title_match else (0.15 if role_match else 0.0)
        match = round((0.45 * text_score + 0.45 * coverage + role_bonus) * 100, 1)
        if match <= 0 or match < min_score:
            continue
        reason_parts = [f"Matches {len(matched)} of {len(job_skills)} listed skills."]
        if matched:
            reason_parts.append("You have: " + ", ".join(matched) + ".")
        if missing:
            reason_parts.append("Learn: " + ", ".join(missing[:3]) + ".")
        results.append({
            "job_id": job["id"],
            "title": job["title"],
            "company": job["company"],
            "location": job["location"],
            "experience_months": job["experience_months"],
            "description": job["description"],
            "job_type": job["job_type"],
            "work_mode": job["work_mode"],
            "salary": job["salary"],
            "source": _col(job, "source"),
            "url": _col(job, "url"),
            "score": match,
            "level": _level(match),
            "breakdown": {
                "skills": round(coverage * 100, 1),
                "profile": round(text_score * 100, 1),
                "role": role_match or title_match,
            },
            "matched_skills": matched,
            "missing_skills": missing,
            "reason": " ".join(reason_parts),
            "saved": job["id"] in saved_ids,
        })
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:limit] if limit > 0 else results


def search_jobs(jobs, q: str = "", location: str = "", work_mode: str = "",
                job_type: str = "", sort: str = "experience", limit: int = 0,
                saved_ids=None) -> list[dict]:
    saved_ids = set(saved_ids or [])
    results = [
        job_public(job, saved=job["id"] in saved_ids)
        for job in jobs
        if _matches_filters(job, q, location, work_mode, job_type)
    ]
    if sort == "company":
        results.sort(key=lambda item: ((item["company"] or "").lower(), (item["title"] or "").lower()))
    elif sort == "title":
        results.sort(key=lambda item: (item["title"] or "").lower())
    else:
        results.sort(key=lambda item: (item["experience_months"], (item["title"] or "").lower()))
    return results[:limit] if limit > 0 else results


def role_options():
    return [{"name": name, "skills": data["skills"]} for name, data in ROLES.items()]
