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
    ordered = sorted(gaps, key=lambda i: i["level"])
    return {
        "target_role": role_name,
        "readiness": readiness,
        "requirements": report,
        "gaps": gaps,
        "extra_skills": extra,
        "plan": [f"{item['skill']}: {item['action']}" for item in ordered],
        "roadmap": build_roadmap(ordered),
    }


def build_roadmap(gaps, weeks_max: int = 8) -> list:
    """Split the missing skills into a simple week-by-week plan (about 2 skills a week)."""
    if not gaps:
        return []
    per_week = 2 if len(gaps) > 4 else 1
    weeks = []
    for start in range(0, len(gaps), per_week):
        chunk = gaps[start:start + per_week]
        if len(weeks) >= weeks_max:
            break
        names = [item["skill"] for item in chunk]
        learn_new = [item for item in chunk if item["level"] == 0]
        improve = [item for item in chunk if item["level"] == 1]
        if learn_new and improve:
            focus = "Learn the basics and practise"
        elif learn_new:
            focus = "Learn the basics"
        else:
            focus = "Practise and improve"
        practice = (
            f"Make a small demo that uses {' and '.join(names)}. "
            "Write 3 lines about what you built and add it to your resume."
        )
        weeks.append({
            "week": len(weeks) + 1,
            "title": " and ".join(names),
            "skills": names,
            "focus": focus,
            "tasks": [f"{item['skill']}: {item['action']}" for item in chunk],
            "practice": practice,
        })
    return weeks
