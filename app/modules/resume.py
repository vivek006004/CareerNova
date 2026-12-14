"""Module 1 and 2: resume builder, resume PDF and resume analysis."""
import io
from datetime import date

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from ..nlp import has_skill, similarity
from ..seed_data import ROLES


def resume_text(data: dict) -> str:
    """Turn a resume record into one plain text block."""
    parts = [
        data.get("full_name", ""),
        data.get("headline", ""),
        data.get("email", ""),
        data.get("phone", ""),
        data.get("summary", ""),
    ]
    for item in data.get("education", []):
        parts += [item.get("degree", ""), item.get("institute", ""), item.get("year", ""), item.get("score", "")]
    parts.append("Skills: " + ", ".join(data.get("skills", [])))
    for item in data.get("projects", []):
        parts += [item.get("title", ""), item.get("description", "")]
    for item in data.get("experience", []):
        parts += [item.get("title", ""), item.get("org", ""), item.get("period", ""), item.get("description", "")]
    return "\n".join(p for p in parts if p)


def build_pdf(data: dict) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="CareerNova AI Resume",
    )
    styles = getSampleStyleSheet()
    h1, h2, body = styles["Heading1"], styles["Heading2"], styles["BodyText"]
    h1.fontSize, h2.fontSize, body.fontSize = 17, 11.5, 9.5
    story = []

    story.append(Paragraph(data.get("full_name", "Your Name"), h1))
    contact = " | ".join(x for x in [data.get("headline"), data.get("email"), data.get("phone")] if x)
    if contact:
        story.append(Paragraph(contact, body))
    if data.get("summary"):
        story += [Spacer(1, 6), Paragraph("Profile", h2), Paragraph(data["summary"], body)]

    if data.get("education"):
        story += [Spacer(1, 6), Paragraph("Education", h2)]
        for item in data["education"]:
            story.append(Paragraph(
                f"<b>{item.get('degree', '')}</b> — {item.get('institute', '')} "
                f"({item.get('year', '')}) {item.get('score', '')}", body))
    if data.get("skills"):
        story += [Spacer(1, 6), Paragraph("Skills", h2)]
        story.append(Paragraph(", ".join(data["skills"]), body))
    if data.get("projects"):
        story += [Spacer(1, 6), Paragraph("Projects", h2)]
        for item in data["projects"]:
            story.append(Paragraph(f"<b>{item.get('title', '')}</b>", body))
            story.append(Paragraph(item.get("description", ""), body))
    if data.get("experience"):
        story += [Spacer(1, 6), Paragraph("Experience", h2)]
        for item in data["experience"]:
            story.append(Paragraph(
                f"<b>{item.get('title', '')}</b> — {item.get('org', '')} ({item.get('period', '')})", body))
            story.append(Paragraph(item.get("description", ""), body))

    story += [Spacer(1, 14), Paragraph(f"Generated with CareerNova AI on {date.today():%d %b %Y}", body)]
    doc.build(story)
    return buffer.getvalue()


def analyse(text: str, target_role: str) -> dict:
    """Compare resume text with a target role and list the gaps."""
    role = ROLES.get(target_role)
    if role is None:
        raise ValueError("Unknown target role.")
    role_text = role["description"] + " " + " ".join(role["skills"])
    found = [s for s in role["skills"] if has_skill(text, s)]
    missing = [s for s in role["skills"] if s not in found]
    keyword_score = similarity(text, role_text)
    coverage = len(found) / len(role["skills"])
    score = round((0.55 * coverage + 0.45 * keyword_score) * 100, 1)

    suggestions = []
    if missing:
        suggestions.append("Add these required skills if you have them: " + ", ".join(missing) + ".")
    if not has_skill(text, "Git"):
        suggestions.append("Mention Git or GitHub to show version control experience.")
    if len(text.split()) < 120:
        suggestions.append("The resume is short. Add project details: what you built, tools and results.")
    if "project" not in text.lower():
        suggestions.append("Add a Projects section with one or two academic projects.")
    if "intern" not in text.lower() and "experience" not in text.lower():
        suggestions.append("Add an internship or training entry if you have one.")
    if not any(ch.isdigit() for ch in text):
        suggestions.append("Add numbers to your project points, for example 'reduced report time by 40%'.")
    if not suggestions:
        suggestions.append("Good match. Tailor the summary to this role and check spelling before applying.")
    return {
        "target_role": target_role,
        "score": score,
        "found_skills": found,
        "missing_skills": missing,
        "suggestions": suggestions,
        "keyword_similarity": keyword_score,
    }
