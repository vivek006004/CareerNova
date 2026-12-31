"""Live job feed: fetch jobs from free public job sites and save them in the jobs table.

Sources: Remotive (remote jobs) and Arbeitnow (job board). Both need no API key.
The server refreshes the jobs at startup and again every few hours. Users can
also press "Refresh jobs" on the Job recommendations page.
"""
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from .seed_data import ALIASES, ROLES

REMOTIVE_URL = "https://remotive.com/api/remote-jobs?limit=200"
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"
ARBEITNOW_PAGES = 1  # This site has mostly Europe jobs, so one page is enough.
JOBICY_URLS = (
    "https://jobicy.com/api/v2/remote-jobs?count=100",
    "https://jobicy.com/api/v2/remote-jobs?count=100&geo=india",
    "https://jobicy.com/api/v2/remote-jobs?count=100&geo=anywhere",
)
REMOTEOK_URL = "https://remoteok.com/api"
WWR_URLS = (
    "https://weworkremotely.com/remote-jobs.rss",
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
)
MAX_LIVE_JOBS = 220

# Skills we can detect in a job post. Same names as the profile skill list.
SKILLS = sorted(set(ALIASES) | {s for role in ROLES.values() for s in role["skills"]})
# Soft skills alone are not enough to call a job a tech job.
SOFT_SKILLS = {"Communication", "Problem Solving"}

SENIOR_WORDS = (
    "senior", "sr.", "sr ", "staff ", "principal", "lead ", "leader", "team lead",
    "head of", "director", "manager", "architect", "vice president", "vp ", "chief",
)

# Words in a job title that mark it as a tech job.
TECH_TITLE_WORDS = (
    "developer", "engineer", "programmer", "software", "data", "analyst", "analytics",
    "machine learning", "artificial intelligence", "ai", "ml", "devops", "cloud", "web",
    "frontend", "front end", "backend", "back end", "full stack", "fullstack", "full-stack",
    "qa", "tester", "testing", "android", "ios", "mobile", "python", "java", "javascript",
    "react", "node", "sql", "database", "cyber", "security", "it support", "tech", "intern",
    "automation", "sre", "game", "entwickler", "informatiker", "daten", "softwareentwickler",
)

# Tighter aliases for job posts, so normal words like "rest" or "team" do not count.
TIGHT_ALIASES = {
    "REST APIs": ["rest api", "rest apis", "restful", "fastapi", "flask"],
    "Statistics": ["statistics", "statistical", "regression"],
    "Power BI": ["power bi", "powerbi", "tableau"],
    "Data Visualization": ["data visualization", "matplotlib", "seaborn", "dataviz"],
    "OOP": ["oop", "object oriented"],
    "Unit Testing": ["unit test", "unit testing", "pytest", "jest"],
    "Communication": [],
    "Problem Solving": [],
}

JOB_TYPES = {"full_time": "Full-time", "full-time": "Full-time", "contract": "Full-time"}


# At least one of these hard skills must appear in the job post.
HARD_SKILLS = set(SKILLS) - SOFT_SKILLS - {"Excel", "Statistics", "Data Visualization", "Power BI"}


def _is_tech_job(title: str) -> bool:
    low = " " + re.sub(r"[^a-z0-9+#. ]", " ", (title or "").lower()) + " "
    return any(" " + word + " " in low for word in TECH_TITLE_WORDS)


def _as_text(value) -> str:
    """Turn a string or a list of values into one plain string."""
    if isinstance(value, (list, tuple)):
        return " ".join(str(v) for v in value)
    return "" if value is None else str(value)


def _clean_html(text: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text or "", flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _short(text: str, limit: int = 280) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return cut + "..."


def _found_skills(text: str) -> list[str]:
    hay = " " + re.sub(r"[^a-z0-9+#. ]", " ", (text or "").lower()).replace(".", " ") + " "
    found = []
    for skill in SKILLS:
        aliases = TIGHT_ALIASES.get(skill, ALIASES.get(skill, [skill.lower()]))
        for needle in aliases:
            if " " + needle + " " in hay:
                found.append(skill)
                break
    return found


def _is_senior(title: str) -> bool:
    low = " " + title.lower().strip() + " "
    return any(word in low for word in SENIOR_WORDS)


def _experience(title: str, job_type: str) -> int:
    low = title.lower()
    if job_type == "Internship" or "intern" in low:
        return 0
    if any(w in low for w in ("junior", "graduate", "entry", "trainee", "fresher", "associate")):
        return 0
    return 12


def _make_job(title, company, location, description, skills, job_type, work_mode, salary, source, url):
    return {
        "title": _as_text(title).strip()[:120] or "Untitled role",
        "company": _as_text(company).strip()[:120] or "Unknown company",
        "location": _as_text(location).strip()[:120] or "Remote",
        "experience_months": _experience(_as_text(title), job_type),
        "description": _short(_as_text(description)),
        "skills": skills[:10],
        "job_type": job_type,
        "work_mode": work_mode,
        "salary": _as_text(salary).strip()[:80],
        "source": source,
        "url": _as_text(url).strip()[:500],
    }


def _get_text(url: str, timeout: int = 20) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "CareerNova/1.0 (student career platform)",
            "Accept": "application/json, application/rss+xml, */*",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def _get_json(url: str, timeout: int = 20):
    return json.loads(_get_text(url, timeout))


def _remotive_jobs() -> list[dict]:
    data = _get_json(REMOTIVE_URL)
    jobs = []
    for item in data.get("jobs", []):
        title = item.get("title") or ""
        if _is_senior(title):
            continue
        raw_type = (item.get("job_type") or "").lower()
        if raw_type == "part_time":
            continue
        job_type = "Internship" if (raw_type == "internship" or "intern" in title.lower()) else "Full-time"
        description = _clean_html(item.get("description") or "")
        tags = _as_text(item.get("tags"))
        if not _is_tech_job(title):
            continue
        skills = _found_skills(f"{title} {tags} {description}")
        if not set(skills) & HARD_SKILLS:
            continue
        location = (item.get("candidate_required_location") or "").strip() or "Remote"
        jobs.append(_make_job(
            title=title,
            company=item.get("company_name"),
            location=location,
            description=description,
            skills=skills,
            job_type=job_type,
            work_mode="Remote",
            salary=item.get("salary") or "",
            source="Remotive",
            url=item.get("url") or "",
        ))
    return jobs


def _arbeitnow_jobs() -> list[dict]:
    jobs = []
    for page in range(1, ARBEITNOW_PAGES + 1):
        try:
            data = _get_json(f"{ARBEITNOW_URL}?page={page}")
        except Exception as exc:
            print(f"[CareerNova] Arbeitnow page {page} failed: {exc}")
            break
        items = data.get("data") or []
        for item in items:
            title = item.get("title") or ""
            if _is_senior(title):
                continue
            description = _clean_html(item.get("description") or "")
            tags = " ".join(item.get("tags") or [])
            if not _is_tech_job(title):
                continue
            skills = _found_skills(f"{title} {tags} {description}")
            if not set(skills) & HARD_SKILLS:
                continue
            types = _as_text(item.get("job_types")).lower()
            if "part_time" in types or "part-time" in types:
                continue
            job_type = "Internship" if ("intern" in title.lower() or "intern" in types) else "Full-time"
            work_mode = "Remote" if item.get("remote") else "On-site"
            jobs.append(_make_job(
                title=title,
                company=item.get("company_name"),
                location=item.get("location") or "Remote",
                description=description,
                skills=skills,
                job_type=job_type,
                work_mode=work_mode,
                salary="",
                source="Arbeitnow",
                url=item.get("url") or "",
            ))
        if not items:
            break
    return jobs


def _jobicy_jobs() -> list[dict]:
    jobs = []
    for url in JOBICY_URLS:
        try:
            data = _get_json(url)
        except Exception as exc:
            print(f"[CareerNova] Jobicy feed failed ({url}): {exc}")
            continue
        for item in data.get("jobs", []):
            title = item.get("jobTitle") or ""
            if _is_senior(title):
                continue
            description = _clean_html(item.get("jobDescription") or item.get("jobExcerpt") or "")
            tags = f"{_as_text(item.get('jobIndustry'))} {_as_text(item.get('jobTypeSlugs'))}"
            if not _is_tech_job(title):
                continue
            skills = _found_skills(f"{title} {tags} {description}")
            if not set(skills) & HARD_SKILLS:
                continue
            type_words = _as_text(item.get("jobTypeSlugs")).lower()
            if "part-time" in type_words or "part_time" in type_words:
                continue
            job_type = "Internship" if "intern" in title.lower() else "Full-time"
            jobs.append(_make_job(
                title=title,
                company=item.get("companyName"),
                location=item.get("jobGeo") or "Remote",
                description=description,
                skills=skills,
                job_type=job_type,
                work_mode="Remote",
                salary="",
                source="Jobicy",
                url=item.get("url") or "",
            ))
    return jobs


def _remoteok_jobs() -> list[dict]:
    data = _get_json(REMOTEOK_URL)
    jobs = []
    for item in data:
        if not isinstance(item, dict) or not item.get("position"):
            continue
        title = item.get("position") or ""
        if _is_senior(title):
            continue
        description = _clean_html(item.get("description") or "")
        tags = _as_text(item.get("tags"))
        if not _is_tech_job(title):
            continue
        skills = _found_skills(f"{title} {tags} {description}")
        if not set(skills) & HARD_SKILLS:
            continue
        job_type = "Internship" if "intern" in title.lower() else "Full-time"
        salary = ""
        try:
            low, high = int(item.get("salary_min") or 0), int(item.get("salary_max") or 0)
            if low or high:
                salary = f"${low:,} - ${high:,}/year"
        except (TypeError, ValueError):
            salary = ""
        jobs.append(_make_job(
            title=title,
            company=item.get("company"),
            location=item.get("location") or "Remote",
            description=description,
            skills=skills,
            job_type=job_type,
            work_mode="Remote",
            salary=salary,
            source="Remote OK",
            url=item.get("apply_url") or item.get("url") or "",
        ))
    return jobs


def _wwr_jobs() -> list[dict]:
    """We Work Remotely RSS feeds. Titles look like 'Company: Job title'."""
    jobs = []
    for url in WWR_URLS:
        try:
            root = ET.fromstring(_get_text(url))
        except Exception as exc:
            print(f"[CareerNova] We Work Remotely feed failed ({url}): {exc}")
            continue
        for item in root.iter("item"):
            company, _, title = (item.findtext("title") or "").strip().partition(": ")
            if not title:
                company, title = "", company
            if _is_senior(title) or not _is_tech_job(title):
                continue
            description = _clean_html(item.findtext("description") or "")
            tags = f"{item.findtext('category') or ''} {item.findtext('skills') or ''}"
            skills = _found_skills(f"{title} {tags} {description}")
            if not set(skills) & HARD_SKILLS:
                continue
            jobs.append(_make_job(
                title=title,
                company=company,
                location=item.findtext("region") or "Remote",
                description=description,
                skills=skills,
                job_type="Internship" if "intern" in title.lower() else "Full-time",
                work_mode="Remote",
                salary="",
                source="We Work Remotely",
                url=item.findtext("link") or "",
            ))
    return jobs


def fetch_live_jobs() -> list[dict]:
    """Download jobs from all sources. A failed source is skipped."""
    jobs = []
    seen = set()
    for fetcher in (_jobicy_jobs, _wwr_jobs, _remoteok_jobs, _remotive_jobs, _arbeitnow_jobs):
        try:
            found = fetcher()
        except Exception as exc:  # network or format problem with one site
            print(f"[CareerNova] Job source failed ({fetcher.__name__}): {exc}")
            continue
        if not isinstance(found, list):
            continue
        for job in found:
            url = job.get("url") if isinstance(job, dict) else None
            if not isinstance(url, str) or url in seen:
                continue
            url = url.strip()
            if not url.lower().startswith(("http://", "https://")):
                continue
            job["url"] = url
            seen.add(url)
            jobs.append(job)
            if len(jobs) >= MAX_LIVE_JOBS:
                return jobs
    return jobs


# ---------- app_meta helpers (key/value store in the database) ----------

def get_meta(conn) -> dict:
    try:
        rows = conn.execute("SELECT key, value FROM app_meta").fetchall()
    except Exception:
        return {}
    return {row["key"]: row["value"] for row in rows}


def set_meta(conn, key: str, value: str):
    conn.execute(
        "INSERT INTO app_meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )


def last_sync(conn) -> str:
    return get_meta(conn).get("jobs_synced_at", "")


def _minutes_since(stamp: str) -> float:
    if not stamp:
        return 1e9
    try:
        when = datetime.fromisoformat(stamp)
    except ValueError:
        return 1e9
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - when).total_seconds() / 60.0


def refresh_jobs(conn, force: bool = False, min_gap_minutes: int = 5) -> dict:
    """Fetch live jobs and save them. Returns what changed."""
    meta = get_meta(conn)
    last = meta.get("jobs_synced_at", "")
    if not force and _minutes_since(last) < min_gap_minutes:
        return {"updated": False, "synced_at": last, "live_jobs": int(meta.get("jobs_live") or 0)}

    fetched = fetch_live_jobs()
    if not fetched:
        return {"updated": False, "error": "Could not reach job sites.", "synced_at": last,
                "live_jobs": int(meta.get("jobs_live") or 0)}

    existing = {
        row["url"]: row["id"]
        for row in conn.execute("SELECT id, url FROM jobs WHERE source <> ''").fetchall()
        if row["url"]
    }
    seen_urls = set()
    live_ids = set()
    for job in fetched:
        url = job["url"]
        seen_urls.add(url)
        values = (
            job["title"], job["company"], job["location"], job["experience_months"],
            job["description"], json.dumps(job["skills"]), job["job_type"],
            job["work_mode"], job["salary"], job["source"],
        )
        if url in existing:
            conn.execute(
                "UPDATE jobs SET title=?, company=?, location=?, experience_months=?, description=?, "
                "skills=?, job_type=?, work_mode=?, salary=?, source=? WHERE id=?",
                values + (existing[url],),
            )
            live_ids.add(existing[url])
        else:
            cursor = conn.execute(
                "INSERT INTO jobs (title, company, location, experience_months, description, skills, "
                "job_type, work_mode, salary, source, url) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                values + (url,),
            )
            live_ids.add(cursor.lastrowid)

    # Keep saved or tracked jobs even when the job site drops them.
    protected = {row["job_id"] for row in conn.execute("SELECT job_id FROM saved_jobs").fetchall()}
    protected |= {
        row["job_id"] for row in conn.execute(
            "SELECT job_id FROM applications WHERE job_id IS NOT NULL"
        ).fetchall()
    }
    for url, job_id in existing.items():
        if url not in seen_urls and job_id not in protected and job_id not in live_ids:
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    set_meta(conn, "jobs_synced_at", now)
    set_meta(conn, "jobs_live", len(live_ids))
    conn.commit()
    return {"updated": True, "synced_at": now, "live_jobs": len(live_ids)}


def auto_sync(conn) -> dict:
    """Refresh old job posts without blocking the server."""
    if os.environ.get("CN_JOB_SYNC", "").lower() in ("0", "off", "false", "no"):
        return {"updated": False, "synced_at": last_sync(conn)}
    try:
        gap_minutes = int(float(os.environ.get("CN_JOB_SYNC_HOURS", "6")) * 60)
    except ValueError:
        gap_minutes = 360
    return refresh_jobs(conn, force=False, min_gap_minutes=max(gap_minutes, 60))
