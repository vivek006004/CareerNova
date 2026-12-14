"""Module 5: content-based job recommendation."""
import json

from ..nlp import has_skill, similarity
from ..seed_data import ROLES


def profile_text(profile) -> str:
    skills = " ".join(json.loads(profile["skills"] or "{}").keys())
    return " ".join([profile["education"] or "", profile["branch"] or "",
                     skills, profile["interests"] or "", profile["target_role"] or ""]).strip()


def recommend(profile, jobs, limit: int = 5) -> list[dict]:
    text = profile_text(profile)
    if not text:
        return []
    target = profile["target_role"] or ""
    profile_skills = set(json.loads(profile["skills"] or "{}").keys())
    results = []
    for job in jobs:
        skills = json.loads(job["skills"])
        job_text = f"{job['title']} {job['description']} {' '.join(skills)}"
        text_score = similarity(text, job_text)
        job_skills = set(skills)
        matched = sorted(job_skills & profile_skills)
        missing = sorted(job_skills - profile_skills)
        coverage = len(matched) / len(job_skills) if job_skills else 0.0
        role_bonus = 0.15 if target and target in " ".join(skills + [job["title"], job["description"]]) else 0.0
        match = round((0.45 * text_score + 0.45 * coverage + role_bonus) * 100, 1)
        if match <= 0:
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
            "score": match,
            "matched_skills": matched,
            "missing_skills": missing,
            "reason": " ".join(reason_parts),
        })
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:limit]


def role_options():
    return [{"name": name, "skills": data["skills"]} for name, data in ROLES.items()]
