"""CV text extraction (PDF/DOCX/TXT) and skill-first job-matching engine."""

from __future__ import annotations

import io
import json
import os
import re
import urllib.request
import zipfile
import zlib
from datetime import datetime, timezone
from typing import Any
from xml.etree import ElementTree as ET

ROLE_CATALOG: list[tuple[str, list[str]]] = [
    ("QA Automation Engineer", ["qa automation", "automation engineer", "test automation", "quality assurance automation", "sdet", "software development engineer in test", "automation developer"]),
    ("AI QA / LLM Eval Engineer", ["ai qa", "llm eval", "ai eval", "evals", "prompt testing", "agent testing", "genai qa", "rag evaluation", "ai evaluation", "model evaluation"]),
    ("QA & Test Infrastructure", ["test infrastructure", "test infra", "qa infra", "automation infra", "automation framework", "test harness", "developer experience", "devex", "quality engineering"]),
    ("QA Lead / Tech Lead", ["qa lead", "tech lead", "team lead", "head of qa", "qa manager", "qa architect", "principal qa", "qa director", "lead qa"]),
    ("Manual / Product QA", ["manual qa", "qa engineer", "quality assurance engineer", "qa analyst", "software tester", "quality engineer"]),
    ("Software / Full-Stack Engineer", ["software engineer", "software developer", "full stack", "fullstack", "backend engineer", "frontend engineer", "web developer"]),
    ("DevOps / Platform / SRE", ["devops", "sre", "site reliability", "platform engineer", "ci/cd engineer", "cloud engineer", "infrastructure engineer"]),
    ("Product / Project / Agile Lead", ["product manager", "product owner", "scrum master", "technical project manager", "delivery manager"]),
    ("Data / ML / AI Engineer", ["ai engineer", "ml engineer", "machine learning engineer", "data engineer", "data scientist", "llm engineer"]),
]

SKILL_CATALOG: list[str] = [
    # Languages
    "TypeScript", "JavaScript", "Python", "Java", "C#", ".NET", "Go", "Rust", "Ruby", "PHP", "Bash", "PowerShell", "SQL", "HTML", "CSS",
    # QA & Automation
    "Playwright", "Cypress", "Selenium", "Puppeteer", "WebdriverIO", "Appium", "XCUITest", "Espresso", "Detox",
    "Pytest", "Jest", "Vitest", "Mocha", "JUnit", "TestNG", "NUnit", "Robot Framework", "Cucumber", "BDD", "TDD",
    "Postman", "Newman", "REST Assured", "k6", "JMeter", "Locust", "Gatling", "Allure", "TestRail", "Xray", "Zephyr", "Jira", "Behave", "BrowserStack", "Katalon",
    "API Testing", "E2E Testing", "Integration Testing", "Unit Testing", "Performance Testing", "Security Testing",
    "Visual Regression", "Accessibility Testing", "Mobile QA", "Regression Testing", "Smoke Testing", "Contract Testing",
    # AI / LLM / Data
    "AI", "LLM", "GenAI", "RAG", "AI Agents", "Evals", "LLM Evals", "Prompt Engineering", "Fine-Tuning", "Embeddings",
    "Vector Databases", "LangChain", "LangGraph", "OpenAI", "Anthropic", "Gemini", "Claude Code", "Claude CLI", "Ollama", "HuggingFace",
    "PyTorch", "TensorFlow", "Machine Learning", "NLP", "Data Science", "Pandas",
    # DevOps / Cloud / Infra
    "CI/CD", "GitHub Actions", "GitLab CI", "Jenkins", "CircleCI", "Azure DevOps",
    "Docker", "Kubernetes", "Helm", "Terraform", "Ansible", "Linux", "Nginx",
    "AWS", "GCP", "Azure", "Cloudflare", "Cloudflare Workers", "Git", "DynamoDB", "Athena", "Firebase", "Firestore",
    "Prometheus", "Grafana", "Datadog", "Sentry", "Splunk", "Heap", "Embrace", "Crashlytics",
    # Web / Backend / DB
    "React", "Next.js", "Vue", "Angular", "Node.js", "Express", "FastAPI", "Django", "Flask", "Spring Boot",
    "REST API", "GraphQL", "gRPC", "WebSockets", "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite", "Kafka",
]

KNOWLEDGE_CATALOG: list[str] = [
    "Test Strategy", "Test Planning", "Test Architecture", "QA Infrastructure", "Framework Design",
    "Microservices", "Distributed Systems", "Event-Driven Architecture", "Cloud Architecture",
    "Agile", "Scrum", "Kanban", "SDLC", "STLC", "CI/CD Pipelines",
    "Root Cause Analysis", "Bug Triage", "Release Management", "Incident Management",
    "Mentoring", "Team Leadership", "Cross-Functional Collaboration", "Stakeholder Management",
    "Code Review", "Shift-Left Testing", "Quality Gates", "Observability",
]


def _keyword_matches(haystack: str, kw: str) -> bool:
    clean = kw.strip().lower()
    if not clean:
        return False
    if clean in {"c#", ".net"}:
        return clean in haystack
    return re.search(rf"(?<![a-z0-9]){re.escape(clean)}(?![a-z0-9])", haystack) is not None


def extract_text_from_docx_bytes(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        parts: list[str] = []
        for name in ("word/document.xml", "word/header1.xml", "word/footer1.xml"):
            if name in zf.namelist():
                root = ET.fromstring(zf.read(name))
                parts.extend(el.text for el in root.iter() if el.text)
    return " ".join(parts)


def extract_text_from_pdf_bytes(data: bytes) -> str:
    """Extract readable text from PDF using pypdf first, with zlib stream fallback."""
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        joined = "\n".join(p.strip() for p in pages if p.strip())
        if joined:
            return joined
    except Exception:
        pass

    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = match.group(1)
        try:
            decoded = zlib.decompress(raw).decode("latin-1", errors="ignore")
        except Exception:
            decoded = raw.decode("latin-1", errors="ignore")
        for lit in re.findall(r"\(([^()]{1,300})\)", decoded):
            clean = re.sub(r"\\[rn]", " ", lit)
            if any(c.isalpha() for c in clean):
                chunks.append(clean)
    return " ".join(chunks)


def _llm_enrich_cv(text: str) -> dict[str, list[str]]:
    """Optional IMOH OmniRoute LLM enrichment for nuanced skills/roles/knowledge."""
    if os.environ.get("FC_DISABLE_LLM_CV") == "1":
        return {}
    url = os.environ.get("IMOH_OMNIROUTE_URL", "http://host.docker.internal:20128/v1/chat/completions")
    prompt = (
        "Extract ONLY a compact JSON object with keys: "
        '"roles" (array of job role titles), '
        '"skills" (array of technical tools/languages/frameworks), '
        '"knowledge" (array of domain/architecture/process concepts) '
        "from this CV text. Return valid JSON only.\n\n"
        + text[:6000]
    )
    payload = json.dumps({
        "model": os.environ.get("IMOH_CV_MODEL", "best-free-gemini"),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "max_tokens": 500,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", content, re.S)
        if m:
            parsed = json.loads(m.group(0))
            return {
                "roles": [str(x).strip() for x in parsed.get("roles", []) if str(x).strip()][:10],
                "skills": [str(x).strip() for x in parsed.get("skills", []) if str(x).strip()][:40],
                "knowledge": [str(x).strip() for x in parsed.get("knowledge", []) if str(x).strip()][:20],
            }
    except Exception:
        pass
    return {}


def _estimate_years_experience(text: str) -> int | None:
    """Estimate years of experience from explicit 'X+ years' mentions or work-history year spans."""
    years_mentions = [int(m) for m in re.findall(r"\b(\d{1,2})\s*\+?\s*(?:years|yrs)\s+(?:of\s+)?(?:experience|exp|in\s+qa|in\s+software|in\s+automation|working)\b", text, re.I)]
    if years_mentions:
        return max(years_mentions)
    # Inspect year ranges like 2017 - 2025 or 2018 - Present
    cur_year = datetime.now(timezone.utc).year
    spans = re.findall(r"(?:\b\d{1,2}/)?(20\d{2}|199\d)\s*[-–—to]+\s*(?:\b\d{1,2}/)?(20\d{2}|present|current|now)\b", text, re.I)
    if spans:
        starts = [int(s[0]) for s in spans]
        ends = [cur_year if s[1].lower() in {"present", "current", "now"} else int(s[1]) for s in spans]
        total = max(ends) - min(starts)
        if 0 <= total <= 45:
            return total
    return None


def _detect_seniority(text: str, roles: list[str]) -> str:
    # Focus on the candidate's own role titles + top header/summary lines (first 1200 chars),
    # avoiding false positives like "worked with Principal Architect" or "reported to VP".
    roles_text = " ".join(roles).lower()
    # Strip "reported to / collaborated with / under <title>" phrases from header check
    header = re.sub(r"\b(?:report(?:ed|ing)?\s+to|collaborat\w+\s+with|partner\w+\s+with|under)\s+[a-z\s/]{2,30}", " ", text[:1200].lower())
    yrs = _estimate_years_experience(text)

    if re.search(r"\b(principal|staff|architect|head of|director|vp)\b", roles_text) or (
        re.search(r"\b(principal|staff|head of|director)\b", header) and (yrs is None or yrs >= 7)
    ):
        return "Lead / Principal"
    if re.search(r"\b(lead|team lead|tech lead|manager)\b", roles_text) or re.search(r"\b(qa lead|tech lead|team lead|qa manager)\b", header):
        return "Lead"
    if re.search(r"\b(senior|sr\.?)\b", roles_text) or re.search(r"\b(senior|sr\.?)\b", header) or (yrs is not None and yrs >= 5):
        return "Senior"
    if yrs is not None and 2 <= yrs < 5:
        return "Mid-Level"
    if re.search(r"\b(junior|jr\.?|intern|entry)\b", roles_text + " " + header) and (yrs is None or yrs < 2):
        return "Junior"
    return "Senior"


def extract_profile_from_cv_text(raw_text: str, use_llm: bool = True) -> dict[str, Any]:
    text = (raw_text or "")[:120000]
    lower = text.lower()

    roles = [role for role, pats in ROLE_CATALOG if any(_keyword_matches(lower, p) for p in pats)]
    skills = [skill for skill in SKILL_CATALOG if _keyword_matches(lower, skill)]
    knowledge = [k for k in KNOWLEDGE_CATALOG if _keyword_matches(lower, k)]

    if use_llm and len(text.strip()) > 80:
        llm = _llm_enrich_cv(text)
        for r in llm.get("roles", []):
            if r.lower() not in {x.lower() for x in roles}:
                roles.append(r)
        for s in llm.get("skills", []):
            if s.lower() not in {x.lower() for x in skills}:
                skills.append(s)
        for k in llm.get("knowledge", []):
            if k.lower() not in {x.lower() for x in knowledge}:
                knowledge.append(k)

    seniority = _detect_seniority(text, roles)

    work_models: list[str] = []
    if re.search(r"\b(remote|work from home|wfh|distributed)\b", lower):
        work_models.append("Remote")
    if re.search(r"\b(hybrid)\b", lower):
        work_models.append("Hybrid")
    if re.search(r"\b(israel|tel aviv|herzliya|haifa|ra'anana|petah tikva|netanya|jerusalem)\b", lower):
        work_models.append("Israel")

    return {
        "roles": roles,
        "skills": skills,
        "knowledge": knowledge,
        "seniority": seniority,
        "workModels": work_models,
        "charCount": len(text),
    }


def _days_since(date_str: str) -> int | None:
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).days
    except ValueError:
        return None


def score_job_against_cv(job: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Skill-first, role-agnostic matching so jobs match by skills/knowledge even if title differs."""
    roles: list[str] = list(profile.get("roles") or [])
    skills: list[str] = list(profile.get("skills") or [])
    knowledge: list[str] = list(profile.get("knowledge") or [])
    seniority = str(profile.get("seniority") or "Senior")

    title = job.get("title", "")
    tags = job.get("tags") or []
    desc = job.get("summary") or job.get("description") or ""
    track = job.get("track", "")
    haystack = f"{title} {track} {' '.join(tags)} {desc}".lower()
    title_lower = title.lower()

    matched_skills: list[str] = [s for s in skills if _keyword_matches(haystack, s)]
    matched_knowledge: list[str] = [k for k in knowledge if _keyword_matches(haystack, k)]
    matched_roles: list[str] = []
    for role in roles:
        tokens = [t for t in re.split(r"[\s/&]+", role.lower()) if len(t) >= 2 and t not in {"engineer", "developer", "and", "of"}]
        if any(_keyword_matches(title_lower, t) or _keyword_matches(track.lower(), t) for t in tokens):
            matched_roles.append(role)
    reasons: list[str] = []
    red_flags = list(job.get("redFlags") or [])

    total_skill_hits = len(matched_skills) + len(matched_knowledge)
    score = 20 if (total_skill_hits == 0 and not matched_roles) else 35

    if matched_skills:
        n = len(matched_skills)
        skill_pts = 14 if n == 1 else (26 if n == 2 else (36 if n == 3 else min(50, 36 + (n - 3) * 7)))
        score += skill_pts
        reasons.append(f"Skills ({n}/{len(skills) or n}: {', '.join(matched_skills[:5])})")
    if matched_knowledge:
        score += min(12, len(matched_knowledge) * 5)
        reasons.append(f"Knowledge ({', '.join(matched_knowledge[:3])})")
    if matched_roles:
        score += 16
        reasons.append(f"Role ({', '.join(matched_roles[:2])})")

    if "Lead" in seniority and (job.get("isLead") or re.search(r"\b(lead|staff|principal|architect|manager|head)\b", title_lower)):
        score += 8
        reasons.append("Seniority alignment (Lead/Senior)")
    elif seniority == "Senior" and re.search(r"\b(senior|sr\.?|lead)\b", title_lower):
        score += 6
        reasons.append("Seniority alignment (Senior)")

    wm = job.get("workModel", "")
    if wm in {"Remote Worldwide", "Remote (Israel)"}:
        score += 6
        reasons.append(f"{wm} work model")
    elif wm == "Hybrid":
        score += 4

    age = _days_since(job.get("updatedAt", ""))
    if age is not None and age <= 7:
        score += 4
        reasons.append(f"Fresh ({age}d ago)")

    score = max(0, min(100, score))
    match_tier = "HIGH" if score >= 72 else ("MEDIUM" if score >= 48 else "LOW")
    fit_summary = (
        f"CV Match ({total_skill_hits} skill/knowledge hits): {' · '.join(reasons[:3])}"
        if reasons
        else "No direct skill/role overlap with CV"
    )

    return {
        **job,
        "cvMatchScore": score,
        "cvMatchTier": match_tier,
        "cvMatchReasons": reasons,
        "cvFitSummary": fit_summary,
        "matchScore": score,
        "matchTier": match_tier,
        "matchReasons": reasons,
        "redFlags": red_flags,
        "fitSummary": fit_summary,
        "matchedSkills": matched_skills,
        "matchedKnowledge": matched_knowledge,
        "matchedRoles": matched_roles,
    }
