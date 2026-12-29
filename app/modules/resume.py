"""Module 1 and 2: resume builder, resume PDF and resume analysis."""
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from ..nlp import has_skill, similarity
from ..seed_data import ROLES

DARK = colors.HexColor("#111111")
GREY = colors.HexColor("#333333")
RULE = colors.HexColor("#999999")


def _skill_lines(data: dict) -> list[str]:
    """Return skill lines. Grouped skills look like 'Languages: Python, SQL'."""
    skills = [str(s).strip() for s in data.get("skills", []) if str(s).strip()]
    if not skills:
        return []
    if any(":" in s for s in skills):
        return skills
    return [", ".join(skills)]


def _points(text: str) -> list[str]:
    """Split a description into short bullet points (new line or semicolon)."""
    text = (text or "").strip()
    if not text:
        return []
    raw = text.splitlines() if "\n" in text else text.split(";") if ";" in text else [text]
    return [p.strip(" -•\t") for p in raw if p.strip(" -•\t")]


def resume_text(data: dict) -> str:
    """Turn a resume record into one plain text block (ATS-style reading order)."""
    parts = [
        data.get("full_name", ""),
        data.get("headline", ""),
        data.get("phone", ""),
        data.get("email", ""),
        data.get("city", ""),
        data.get("linkedin", ""),
        data.get("github", ""),
        data.get("summary", ""),
    ]
    parts += _skill_lines(data)
    for item in data.get("projects", []):
        parts += [item.get("title", ""), item.get("tech", ""), item.get("link", "")]
        parts += _points(item.get("description", ""))
    for item in data.get("experience", []):
        parts += [item.get("title", ""), item.get("org", ""), item.get("period", "")]
        parts += _points(item.get("description", ""))
    for item in data.get("education", []):
        parts += [item.get("degree", ""), item.get("institute", ""), item.get("year", ""), item.get("score", "")]
    parts += [str(a).strip() for a in data.get("achievements", []) if str(a).strip()]
    return "\n".join(p for p in parts if p)


def build_pdf(data: dict) -> bytes:
    """Build a clean one-column, ATS-friendly resume PDF."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
        title="Resume", author=data.get("full_name", ""),
    )

    name_style = ParagraphStyle("Name", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=DARK)
    headline_style = ParagraphStyle(
        "Headline", fontName="Helvetica", fontSize=10.5, leading=14, textColor=GREY, spaceBefore=1)
    contact_style = ParagraphStyle(
        "Contact", fontName="Helvetica", fontSize=9.5, leading=13, textColor=GREY, spaceBefore=3)
    section_style = ParagraphStyle(
        "Section", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=DARK,
        spaceBefore=10, spaceAfter=1)
    entry_style = ParagraphStyle(
        "Entry", fontName="Helvetica-Bold", fontSize=9.8, leading=13, textColor=DARK, spaceBefore=4)
    body = ParagraphStyle("Body", fontName="Helvetica", fontSize=9.5, leading=13, textColor=GREY, spaceAfter=1)
    bullet = ParagraphStyle(
        "Bullet", parent=body, leftIndent=11, bulletIndent=1, spaceAfter=1)
    skill = ParagraphStyle("Skill", parent=body, spaceAfter=1)

    story = []

    def add_section(title: str):
        story.append(Paragraph(title, section_style))
        story.append(HRFlowable(width="100%", thickness=0.6, color=RULE, spaceBefore=1, spaceAfter=4))

    def add_point(text: str):
        story.append(Paragraph(escape(text), bullet, bulletText="•"))

    def add_points(text: str):
        for point in _points(text):
            add_point(point)

    # Header: name and contact details in the body of the page (not a header/footer).
    story.append(Paragraph(escape(data.get("full_name", "Your Name")), name_style))
    if data.get("headline"):
        story.append(Paragraph(escape(data["headline"]), headline_style))
    contact = " | ".join(str(x).strip() for x in [
        data.get("phone"), data.get("email"), data.get("city"),
        data.get("linkedin"), data.get("github"),
    ] if str(x or "").strip())
    if contact:
        story.append(Paragraph(escape(contact), contact_style))

    # Fresher-friendly order used by top companies: Summary, Skills, Projects,
    # Experience, Education, Achievements.
    if data.get("summary"):
        add_section("Summary")
        story.append(Paragraph(escape(data["summary"]), body))

    skill_lines = _skill_lines(data)
    if skill_lines:
        add_section("Skills")
        for line in skill_lines:
            if ":" in line:
                label, rest = line.split(":", 1)
                story.append(Paragraph(f"<b>{escape(label.strip())}:</b> {escape(rest.strip())}", skill))
            else:
                story.append(Paragraph(escape(line), skill))

    projects = [p for p in data.get("projects", []) if any(str(v or "").strip() for v in p.values())]
    if projects:
        add_section("Projects")
        for item in projects:
            head = escape(item.get("title", "").strip())
            if item.get("tech"):
                head += " — " + escape(item["tech"].strip())
            if item.get("link"):
                head += " | " + escape(item["link"].strip())
            if head:
                story.append(Paragraph(head, entry_style))
            add_points(item.get("description", ""))

    experience = [e for e in data.get("experience", []) if any(str(v or "").strip() for v in e.values())]
    if experience:
        add_section("Experience")
        for item in experience:
            head = escape(item.get("title", "").strip())
            if item.get("org"):
                head += " — " + escape(item["org"].strip())
            if item.get("period"):
                head += " (" + escape(item["period"].strip()) + ")"
            if head:
                story.append(Paragraph(head, entry_style))
            add_points(item.get("description", ""))

    education = [e for e in data.get("education", []) if any(str(v or "").strip() for v in e.values())]
    if education:
        add_section("Education")
        for item in education:
            head = escape(item.get("degree", "").strip())
            if item.get("institute"):
                head += " — " + escape(item["institute"].strip())
            if item.get("year"):
                head += " (" + escape(item["year"].strip()) + ")"
            if item.get("score"):
                head += " | " + escape(item["score"].strip())
            if head:
                story.append(Paragraph(head, body))

    achievements = [str(a).strip() for a in data.get("achievements", []) if str(a).strip()]
    if achievements:
        add_section("Achievements & Certifications")
        for item in achievements:
            add_point(item)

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
    if len(text.split()) > 600:
        suggestions.append("The resume is long. Keep it to one page and cut less useful points.")
    if "project" not in text.lower():
        suggestions.append("Add a Projects section with one or two academic projects.")
    if "intern" not in text.lower() and "experience" not in text.lower():
        suggestions.append("Add an internship or training entry if you have one.")
    if not any(ch.isdigit() for ch in text):
        suggestions.append("Add numbers to your project points, for example 'reduced report time by 40%'.")
    if "github" not in text.lower() and "linkedin" not in text.lower():
        suggestions.append("Add a GitHub or LinkedIn link to the contact line.")
    if not suggestions:
        suggestions.append("Good match. Tailor the summary to this role and check spelling before applying.")
    return {
        "target_role": target_role,
        "found_skills": found,
        "score": score,
        "missing_skills": missing,
        "keyword_similarity": keyword_score,
        "suggestions": suggestions,
    }
