"""Skill gap analysis module."""
import json

from ..seed_data import ROLES

LEVEL_NAMES = {0: "Not learned", 1: "Needs improvement", 2: "Learned"}


def analyse(profile, target_role: str = "") -> dict:
    role_name = target_role or profile["target_role"]
    role = ROLES.get(role_name)
    if role is None:
        raise ValueError("Unknown or missing target role.")
    levels = json.loads(profile["skills"] or "{}")
    report = []
    for skill in role["skills"]:
        level = int(levels.get(skill, 0))
        report.append({
            "skill": skill,
            "level": level,
            "status": LEVEL_NAMES.get(level, "Not learned"),
            "action": role["learning"].get(skill, "Learn the basics and add one small practice task."),
        })
    gaps = [item for item in report if item["level"] < 2]
    readiness = round(100 * sum(item["level"] for item in report) / (2 * len(report)), 1)
    # Skills the student has that this role does not ask for.
    extra = sorted(s for s in levels if s not in role["skills"])
    return {
        "target_role": role_name,
        "readiness": readiness,
        "requirements": report,
        "gaps": gaps,
        "extra_skills": extra,
        "plan": [f"{item['skill']}: {item['action']}" for item in sorted(gaps, key=lambda i: i["level"])],
    }
