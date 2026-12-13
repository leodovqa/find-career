"""Shared ATS fetching, role classification, and live URL verification helpers."""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Role matching patterns (QA, Automation, AI QA, QA/Automation Infra)
QA_TITLE_INCLUDE = re.compile(
    r"\b("
    r"qa|quality\s*assurance|quality\s*engineer|quality\s*engineering|"
    r"sdet|test\s*engineer|testing\s*engineer|software\s*engineer\s*in\s*test|"
    r"automation\s*engineer|qa\s*automation|test\s*automation|"
    r"test\s*infra|test\s*infrastructure|qa\s*infra|qa\s*infrastructure|"
    r"automation\s*infra|automation\s*infrastructure|"
    r"ai\s*qa|ai\s*quality|ai\s*eval|llm\s*eval|evaluation\s*engineer|"
    r"system\s*qa|system\s*tester|verification\s*engineer|release\s*qa"
    r")\b",
    re.I,
)

QA_TITLE_EXCLUDE = re.compile(
    r"\b("
    r"sales|marketing|recruiter|talent|account\s*executive|customer\s*success|"
    r"legal|finance|accounting|hr|people\s*ops|office\s*manager|designer|"
    r"product\s*manager|hardware\s*qa|mechanical|clinical\s*qa|gmp|fda|pharma|"
    r"manufacturing\s*quality|supplier\s*quality"
    r")\b",
    re.I,
)

JUNIOR_EXCLUDE = re.compile(
    r"\b(junior|jr\.?|intern|internship|student|entry[\s\-]*level|graduate|trainee|apprentice)\b",
    re.I,
)

LEAD_PATTERN = re.compile(
    r"\b(lead|tech\s*lead|team\s*lead|manager|head\s*of|director|vp|principal|architect)\b",
    re.I,
)

AI_PATTERN = re.compile(
    r"\b(ai|llm|genai|generative\s*ai|machine\s*learning|ml|copilot|agent|rag|evaluation|evals|prompt)\b",
    re.I,
)

INFRA_PATTERN = re.compile(
    r"\b(infra|infrastructure|framework|ci/cd|cicd|platform|tooling|harness|pipeline|devops|kubernetes|k8s|docker)\b",
    re.I,
)

AUTOMATION_PATTERN = re.compile(
    r"\b(automation|automated|sdet|playwright|selenium|cypress|appium|pytest|rest\s*assured|puppeteer)\b",
    re.I,
)

# Israel geography: Center & North ONLY (strictly NO South)
ISRAEL_CENTER_CITIES = [
    "tel aviv", "tel-aviv", "tlv", "herzliya", "ra'anana", "raanana",
    "petah tikva", "petach tikva", "ramat gan", "ramat-gan", "givatayim",
    "bnei brak", "modi'in", "modiin", "netanya", "kfar saba", "hod hasharon",
    "rishon lezion", "rehovot", "ness ziona", "yehud", "or yehuda",
    "rosh haayin", "rosh ha'ayin", "holon", "bat yam", "lod", "airport city",
    "yakum", "ramat hasharon", "shoham", "kiryat ono", "sarona", "center",
    "central",
]

ISRAEL_NORTH_CITIES = [
    "haifa", "yokneam", "yokne'am", "caesarea", "tirat carmel", "nesher",
    "migdal haemek", "migdal ha'emek", "carmiel", "karmiel", "nazareth",
    "acre", "akko", "kiryat ata", "kiryat bialik", "kiryat motzkin",
    "ma'alot", "nahariya", "tiberias", "zichron", "north",
]

ISRAEL_SOUTH_EXCLUDE = [
    "beer sheva", "be'er sheva", "beersheba", "ashdod", "ashkelon",
    "kiryat gat", "sderot", "eilat", "dimona", "omer", "arad", "rahat",
    "netivot", "ofakim", "negev", "south",
]

# Remote eligibility filters
REMOTE_EXCLUDE_LOCATIONS = re.compile(
    r"\b("
    r"us\s*only|u\.s\.\s*only|united\s*states\s*only|usa\s*only|"
    r"remote\s*[-–—]\s*us\b|remote\s*\(us\)|remote\s*\(united\s*states\)|"
    r"us\s*remote|north\s*america\s*only|canada\s*only|uk\s*only|"
    r"united\s*kingdom\s*only|germany\s*only|france\s*only|poland\s*only|"
    r"latam\s*only|brazil\s*only|india\s*only|apac\s*only|"
    r"must\s*be\s*(located|based|authorized)\s*in\s*(the\s*)?(us|u\.s\.|united\s*states|uk|canada)"
    r")\b",
    re.I,
)

REMOTE_INCLUDE_LOCATIONS = re.compile(
    r"\b("
    r"worldwide|global|anywhere|emea|israel|europe|international|"
    r"remote\s*[-–—]\s*(global|worldwide|emea|israel|anywhere)"
    r")\b",
    re.I,
)

TECH_KEYWORDS = [
    "Python", "TypeScript", "JavaScript", "Java", "C#", "Go", "Playwright",
    "Selenium", "Cypress", "Appium", "Pytest", "API", "REST", "GraphQL",
    "CI/CD", "Docker", "Kubernetes", "AWS", "GCP", "Azure", "SQL",
    "Linux", "LLM", "AI", "Agents", "RAG", "GitHub Actions", "Jenkins",
]


def http_get_text(url: str, timeout: int = 12) -> str | None:
    """Fetch URL content as UTF-8 text, returning None on error."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status >= 400:
                return None
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None


def http_get_json(url: str, timeout: int = 12) -> Any:
    """Fetch URL and parse JSON, returning None on error."""
    text = http_get_text(url, timeout=timeout)
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def strip_html(raw: str) -> str:
    """Convert HTML snippet to clean plain text (handles double-encoded entities)."""
    if not raw:
        return ""
    text = html.unescape(html.unescape(raw))
    text = text.replace("\xa0", " ").replace("&nbsp;", " ")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def matches_qa_role(title: str) -> bool:
    """Return True if job title belongs to QA / Automation / AI QA / QA Infra."""
    if not title:
        return False
    if QA_TITLE_EXCLUDE.search(title):
        return False
    return bool(QA_TITLE_INCLUDE.search(title))


def is_junior_role(title: str, description: str = "") -> bool:
    """Return True if role is Junior / Intern / Student."""
    if JUNIOR_EXCLUDE.search(title):
        return True
    # Check explicit '0-1 years' or 'Junior' in first 400 chars of description
    head = (description or "")[:400]
    if re.search(r"\b(0[\s\-]+1\s*years?|entry[\s\-]*level\s*role|student\s*position)\b", head, re.I):
        return True
    return False


def classify_track(title: str, description: str = "") -> str:
    """Classify into primary track: AI QA & Eval, QA & Test Infra, QA Automation, or QA & Systems."""
    combined = f"{title} {description[:1200]}"
    if AI_PATTERN.search(title) or re.search(r"\b(llm|genai|ai\s*eval|ai\s*agent|rag)\b", combined, re.I):
        return "AI QA & Eval"
    if INFRA_PATTERN.search(title):
        return "QA & Test Infra"
    if AUTOMATION_PATTERN.search(title) or AUTOMATION_PATTERN.search(combined[:500]):
        return "QA Automation"
    return "QA & Systems"


def classify_level(title: str) -> tuple[str, bool]:
    """Return (level_label, is_lead)."""
    is_lead = bool(LEAD_PATTERN.search(title))
    if is_lead:
        if re.search(r"\b(principal|architect|staff)\b", title, re.I):
            return "Staff / Principal", True
        return "Lead", True
    if re.search(r"\b(senior|sr\.?|iii|iv)\b", title, re.I):
        return "Senior", False
    return "Mid / Senior", False


def extract_tags(title: str, description: str = "") -> list[str]:
    """Extract matching tech stack keywords from title & description."""
    combined = f"{title} {description[:2000]}"
    tags: list[str] = []
    for kw in TECH_KEYWORDS:
        if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", combined, re.I):
            tags.append(kw)
        if len(tags) >= 6:
            break
    return tags


def classify_israel_region(location: str) -> str | None:
    """Return 'North', 'Center', or None (excluded/South/non-Israel)."""
    loc = (location or "").lower()
    if not loc:
        return None
    for south in ISRAEL_SOUTH_EXCLUDE:
        if south in loc:
            return None
    for north in ISRAEL_NORTH_CITIES:
        if north in loc:
            return "North"
    for center in ISRAEL_CENTER_CITIES:
        if center in loc:
            return "Center"
    if "israel" in loc:
        return "Center"
    return None


def is_israel_compatible_remote(location: str, description: str = "", workplace_type: str = "") -> bool:
    """Return True if role is Remote and compatible with a candidate living in Israel."""
    loc = (location or "").strip()
    wt = (workplace_type or "").lower()
    combined = f"{loc} {description[:1500]}"

    if "remote" not in loc.lower() and wt != "remote":
        return False
    if REMOTE_EXCLUDE_LOCATIONS.search(loc):
        return False
    if REMOTE_EXCLUDE_LOCATIONS.search(description[:1200]):
        return False
    if REMOTE_INCLUDE_LOCATIONS.search(combined):
        return True
    # Bare "Remote" with no country restriction is often global/EMEA, keep if no US-only signal
    if loc.lower() in {"remote", "fully remote", "remote - anywhere", "anywhere"}:
        return not bool(re.search(r"\b(us\s*citizenship|w-2|401k|us\s*work\s*authorization)\b", description[:2000], re.I))
    return False


def fetch_greenhouse(company_name: str, slug: str) -> list[dict[str, Any]]:
    """Fetch open positions from Greenhouse public boards API."""
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    data = http_get_json(url)
    if not data or "jobs" not in data:
        return []
    out = []
    for j in data["jobs"]:
        loc = (j.get("location") or {}).get("name", "")
        desc = strip_html(j.get("content", ""))
        out.append({
            "company": company_name,
            "title": j.get("title", "").strip(),
            "location": loc,
            "workplaceType": "remote" if "remote" in loc.lower() else ("hybrid" if "hybrid" in loc.lower() else "onsite"),
            "url": j.get("absolute_url", ""),
            "description": desc,
            "ats": "Greenhouse",
            "updatedAt": (j.get("updated_at") or "")[:10],
        })
    return out


def fetch_lever(company_name: str, slug: str) -> list[dict[str, Any]]:
    """Fetch open positions from Lever public postings API."""
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    data = http_get_json(url)
    if not isinstance(data, list):
        return []
    out = []
    for j in data:
        cats = j.get("categories") or {}
        loc = cats.get("location") or ", ".join(cats.get("allLocations") or [])
        wt = (j.get("workplaceType") or "").lower()
        out.append({
            "company": company_name,
            "title": (j.get("text") or "").strip(),
            "location": loc,
            "workplaceType": wt or ("remote" if "remote" in loc.lower() else "onsite"),
            "url": j.get("hostedUrl") or j.get("applyUrl") or "",
            "description": j.get("descriptionPlain") or strip_html(j.get("description", "")),
            "ats": "Lever",
            "updatedAt": "",
        })
    return out


def fetch_ashby(company_name: str, slug: str) -> list[dict[str, Any]]:
    """Fetch open positions from Ashby public posting API."""
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    data = http_get_json(url)
    if not data or "jobs" not in data:
        return []
    out = []
    for j in data["jobs"]:
        loc = j.get("location") or ""
        wt = (j.get("workplaceType") or "").lower()
        if j.get("isRemote"):
            wt = "remote"
        out.append({
            "company": company_name,
            "title": (j.get("title") or "").strip(),
            "location": loc,
            "workplaceType": wt or "onsite",
            "url": j.get("jobUrl") or j.get("applyUrl") or "",
            "description": j.get("descriptionPlain") or strip_html(j.get("descriptionHtml", "")),
            "ats": "Ashby",
            "updatedAt": (j.get("publishedAt") or "")[:10],
        })
    return out


def fetch_comeet(company_name: str, slug: str, uid: str) -> list[dict[str, Any]]:
    """Fetch open positions from Comeet embedded COMPANY_POSITIONS_DATA."""
    url = f"https://www.comeet.com/jobs/{slug}/{uid}"
    page = http_get_text(url)
    if not page:
        return []
    match = re.search(r"COMPANY_POSITIONS_DATA\s*=\s*(\[.*?\]);", page, re.S)
    if not match:
        return []
    try:
        positions = json.loads(match.group(1))
    except json.JSONDecodeError:
        return []
    out = []
    for p in positions:
        loc_obj = p.get("location") or {}
        if isinstance(loc_obj, dict):
            city = (loc_obj.get("city") or "").strip()
            country = (loc_obj.get("country") or "").strip()
            name = (loc_obj.get("name") or "").strip()
            if city and country and country.upper() != "IL":
                loc = f"{city}, {country}"
            elif city:
                loc = f"{city}, Israel" if country.upper() == "IL" or "israel" in name.lower() else city
            else:
                loc = name
            is_remote = bool(loc_obj.get("is_remote"))
        else:
            loc = str(loc_obj)
            is_remote = "remote" in loc.lower()
        wt_raw = (p.get("workplace_type") or "").lower()
        if is_remote or wt_raw == "remote":
            wt = "remote"
        elif "hybrid" in wt_raw or "hybrid" in loc.lower():
            wt = "hybrid"
        else:
            wt = "onsite"
        desc_parts = [d.get("value", "") for d in (p.get("details") or []) if isinstance(d, dict)]
        desc = strip_html(" ".join(desc_parts))
        pos_url = p.get("url_comeet_hosted_page") or p.get("url_active_page") or ""
        if not pos_url and p.get("uid"):
            pos_url = f"https://www.comeet.com/jobs/{slug}/{uid}/{p['uid']}"
        out.append({
            "company": company_name,
            "title": (p.get("name") or "").strip(),
            "location": loc,
            "workplaceType": wt,
            "url": pos_url,
            "description": desc,
            "ats": "Comeet",
            "updatedAt": (p.get("time_updated") or "")[:10],
        })
    return out


def verify_urls_parallel(jobs: list[dict[str, Any]], max_workers: int = 12) -> list[dict[str, Any]]:
    """Verify each job URL returns HTTP < 400 in parallel."""
    def check(job: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        url = job.get("url", "")
        if not url:
            return job, False
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return job, resp.status < 400
        except urllib.error.HTTPError as err:
            if err.code == 405:
                # Some ATS endpoints reject HEAD; fallback to GET
                return job, http_get_text(url, timeout=10) is not None
            return job, False
        except Exception:
            return job, False

    verified: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(check, j) for j in jobs]
        for fut in as_completed(futures):
            job, ok = fut.result()
            if ok:
                verified.append(job)
    return verified
