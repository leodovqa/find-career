"""Score QA/Automation jobs against Leo's candidate profile and extract red flags."""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "config" / "candidate_profile.json"
JOBS_PATH = ROOT / "data" / "jobs.json"

AUTOMATION_SIGNAL_RE = re.compile(
    r"\b(playwright|selenium|cypress|puppeteer|appium|pytest|automation|automated|sdet|typescript|javascript|python|java|ci/cd|cicd)\b",
    re.I,
)
MANUAL_SIGNAL_RE = re.compile(
    r"\b(manual\s*qa|manual\s*testing|manual\s*tester|exploratory\s*testing|qa\s*analyst)\b",
    re.I,
)
MOBILE_ONLY_RE = re.compile(r"\b(appium|xcuitest|espresso|ios\s*qa|android\s*qa|mobile\s*qa)\b", re.I)
WEB_AI_SIGNAL_RE = re.compile(r"\b(playwright|typescript|cypress|python|ai|llm|agent|eval|api)\b", re.I)


def load_profile(path: Path = PROFILE_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _keyword_matches(text: str, keyword: str) -> bool:
    kw = keyword.strip().lower()
    if not kw:
        return False
    # Use word boundaries for alphanumeric tokens so "ai" does not match "wait"
    if kw in {"c#", ".net"}:
        return kw in text
    if kw.endswith(" "):
        return re.search(rf"\b{re.escape(kw.strip())}\b", text) is not None
    return re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", text) is not None


def _days_since(date_str: str) -> int | None:
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).days
    except ValueError:
        return None


def score_single_job(job: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Compute deterministic matchScore, matchTier, matchReasons, redFlags, and fitSummary."""
    title = job.get("title", "")
    company = job.get("company", "")
    tags = job.get("tags") or []
    desc = job.get("description") or job.get("summary") or ""
    work_model = job.get("workModel", "")
    region = job.get("region", "")
    track = job.get("track", "")

    haystack = " ".join([title, track, " ".join(tags), desc]).lower()
    company_and_jd = f"{company} {desc}".lower()

    score = int(profile.get("baseScore", 40))
    reasons: list[str] = []
    red_flags: list[str] = []

    # 1. Positive strength matches
    for strength in profile.get("strengths", []):
        matched_kws = [kw for kw in strength.get("keywords", []) if _keyword_matches(haystack, kw)]
        if matched_kws:
            pts = int(strength.get("points", 0))
            score += pts
            top_hits = ", ".join(matched_kws[:3])
            reasons.append(f"{strength['label']} ({top_hits})")

    # 2. Work model bonus
    wm_bonus_map = profile.get("workModelBonus", {})
    wm_bonus = wm_bonus_map.get(work_model)
    if wm_bonus is None and region == "Remote Worldwide":
        wm_bonus = wm_bonus_map.get("Remote Worldwide", 0)
    wm_bonus = int(wm_bonus or 0)
    if wm_bonus > 0:
        score += wm_bonus
        reasons.append(f"{work_model or region} work model")

    # 3. Freshness bonus / stale red flag
    fresh_cfg = profile.get("freshness", {})
    age_days = _days_since(job.get("updatedAt", ""))
    if age_days is not None:
        if age_days <= int(fresh_cfg.get("recentDays", 7)):
            score += int(fresh_cfg.get("recentBonus", 5))
            reasons.append(f"Fresh posting ({age_days}d ago)")
        elif age_days <= int(fresh_cfg.get("warmDays", 14)):
            score += int(fresh_cfg.get("warmBonus", 2))
        elif age_days > int(fresh_cfg.get("staleDays", 30)):
            score -= int(fresh_cfg.get("stalePenalty", 15))
            red_flags.append(f"Stale posting (updated {age_days}d ago)")

    # 4. Red flags
    rf_cfg = profile.get("redFlags", {})
    has_auto = bool(AUTOMATION_SIGNAL_RE.search(haystack))
    has_manual = bool(MANUAL_SIGNAL_RE.search(haystack))
    if has_manual and not has_auto:
        score -= int(rf_cfg.get("manualOnlyPenalty", 28))
        red_flags.append("Manual-only QA (no automation stack detected)")
    elif not desc.strip() and "vc" not in (job.get("skillSource") or "").lower():
        red_flags.append("Short/missing JD — verify full stack on link")
    elif job.get("skillSource") == "vc-boards-radar":
        red_flags.append("VC board listing — verify full JD & work model")

    # Stack mismatch
    mismatch_hits = [kw for kw in rf_cfg.get("stackMismatchKeywords", []) if _keyword_matches(haystack, kw)]
    if mismatch_hits and not _keyword_matches(haystack, "playwright") and not _keyword_matches(haystack, "typescript"):
        score -= int(rf_cfg.get("stackMismatchPenalty", 18))
        red_flags.append(f"Stack mismatch ({', '.join(mismatch_hits[:2])})")

    if MOBILE_ONLY_RE.search(haystack) and not WEB_AI_SIGNAL_RE.search(haystack):
        score -= int(rf_cfg.get("stackMismatchPenalty", 18))
        red_flags.append("Mobile-only automation focus")

    if _keyword_matches(haystack, "java") and _keyword_matches(haystack, "selenium") and not (
        _keyword_matches(haystack, "playwright") or _keyword_matches(haystack, "typescript")
    ):
        score -= int(rf_cfg.get("javaLegacyPenalty", 8))
        red_flags.append("Java/Selenium-heavy stack (check Playwright/TS flexibility)")

    # Outsourcing / agency
    out_hits = [kw for kw in rf_cfg.get("outsourcingKeywords", []) if _keyword_matches(company_and_jd, kw)]
    if out_hits:
        score -= int(rf_cfg.get("outsourcingPenalty", 22))
        red_flags.append(f"Possible outsourcing / consultancy ({out_hits[0]})")

    # Security clearance / citizenship
    clr_hits = [kw for kw in rf_cfg.get("clearanceKeywords", []) if _keyword_matches(haystack, kw)]
    if clr_hits:
        score -= int(rf_cfg.get("clearancePenalty", 20))
        red_flags.append("Requires security clearance / specific citizenship")

    score = max(0, min(100, score))
    tiers = profile.get("tiers", {"high": 75, "medium": 50})
    if score >= int(tiers.get("high", 75)):
        tier = "HIGH"
    elif score >= int(tiers.get("medium", 50)):
        tier = "MEDIUM"
    else:
        tier = "LOW"

    top_reasons = reasons[:4]
    if top_reasons:
        fit_summary = " · ".join(top_reasons[:3])
    else:
        fit_summary = f"{track} · {work_model or region}"

    enriched = dict(job)
    enriched.pop("description", None)
    enriched["matchScore"] = score
    enriched["matchTier"] = tier
    enriched["matchReasons"] = top_reasons
    enriched["redFlags"] = red_flags
    enriched["fitSummary"] = fit_summary
    return enriched


def _call_llm_deep_dive(job: dict[str, Any], raw_desc: str, profile: dict[str, Any]) -> dict[str, Any] | None:
    """Optional LLM refinement for HIGH jobs when GEMINI_API_KEY, OPENAI_API_KEY, or OMNIROUTE_URL is set."""
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    omniroute_url = os.environ.get("OMNIROUTE_URL", "").strip()

    if not (gemini_key or openai_key or omniroute_url):
        return None

    prompt = (
        f"You are evaluating a job for {profile.get('candidateName', 'Leo')}: {profile.get('targetSummary', '')}.\n"
        f"Job: {job.get('company')} — {job.get('title')} ({job.get('location')}, {job.get('workModel')}).\n"
        f"Current rule score: {job.get('matchScore')}/100.\n"
        f"JD excerpt:\n{raw_desc[:2200]}\n\n"
        "Return ONLY valid JSON with keys:\n"
        '{"fitSummary": "1 concise sentence why it fits or not", '
        '"matchReasons": ["up to 3 short bullets"], '
        '"redFlags": ["concrete red flags for Leo, or empty list"], '
        '"scoreAdjustment": integer between -10 and 10}'
    )

    try:
        if omniroute_url or openai_key:
            endpoint = omniroute_url or "https://api.openai.com/v1/chat/completions"
            headers = {"Content-Type": "application/json"}
            if openai_key:
                headers["Authorization"] = f"Bearer {openai_key}"
            model = os.environ.get("SCORER_LLM_MODEL", "best-free-gemini" if omniroute_url else "gpt-4o-mini")
            body = json.dumps({
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            }).encode("utf-8")
            req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                content = data["choices"][0]["message"]["content"]
                return json.loads(content)

        if gemini_key:
            model = os.environ.get("SCORER_GEMINI_MODEL", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            body = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                content = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(content)
    except Exception:
        return None
    return None


def score_jobs_list(jobs: list[dict[str, Any]], use_llm: bool = True) -> list[dict[str, Any]]:
    profile = load_profile()
    raw_descs = {j.get("url", ""): (j.get("description") or j.get("summary") or "") for j in jobs}
    scored = [score_single_job(j, profile) for j in jobs]
    scored.sort(key=lambda j: (-j["matchScore"], j.get("company", "").lower(), j.get("title", "").lower()))

    llm_cfg = profile.get("llmDeepDive", {})
    if use_llm and llm_cfg.get("enabled", True):
        max_llm = int(llm_cfg.get("maxHighJobsPerRun", 8))
        min_score = int(llm_cfg.get("minScoreForLlm", 70))
        llm_count = 0
        for job in scored:
            if llm_count >= max_llm:
                break
            if job["matchScore"] < min_score:
                continue
            raw_desc = raw_descs.get(job.get("url", ""), "")
            if len(raw_desc) < 120:
                continue
            refined = _call_llm_deep_dive(job, raw_desc, profile)
            if not refined:
                continue
            llm_count += 1
            adj = max(-10, min(10, int(refined.get("scoreAdjustment", 0))))
            job["matchScore"] = max(0, min(100, job["matchScore"] + adj))
            tiers = profile.get("tiers", {"high": 75, "medium": 50})
            job["matchTier"] = "HIGH" if job["matchScore"] >= tiers["high"] else ("MEDIUM" if job["matchScore"] >= tiers["medium"] else "LOW")
            if refined.get("fitSummary"):
                job["fitSummary"] = str(refined["fitSummary"])
            if isinstance(refined.get("matchReasons"), list) and refined["matchReasons"]:
                job["matchReasons"] = [str(x) for x in refined["matchReasons"][:4]]
            if isinstance(refined.get("redFlags"), list):
                merged_flags = list(dict.fromkeys(job["redFlags"] + [str(x) for x in refined["redFlags"] if x]))
                job["redFlags"] = merged_flags[:5]

        scored.sort(key=lambda j: (-j["matchScore"], j.get("company", "").lower(), j.get("title", "").lower()))

    return scored


def main() -> None:
    parser = argparse.ArgumentParser(description="Score jobs in data/jobs.json against candidate profile")
    parser.add_argument("--no-llm", action="store_true", help="Disable optional LLM deep-dive")
    args = parser.parse_args()

    payload = json.loads(JOBS_PATH.read_text(encoding="utf-8"))
    scored = score_jobs_list(payload.get("jobs", []), use_llm=not args.no_llm)
    payload["jobs"] = scored
    payload["highCount"] = sum(1 for j in scored if j.get("matchTier") == "HIGH")
    payload["mediumCount"] = sum(1 for j in scored if j.get("matchTier") == "MEDIUM")
    payload["lowCount"] = sum(1 for j in scored if j.get("matchTier") == "LOW")
    JOBS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[score_jobs] Scored {len(scored)} jobs -> "
        f"HIGH: {payload['highCount']}, MEDIUM: {payload['mediumCount']}, LOW: {payload['lowCount']}"
    )


if __name__ == "__main__":
    main()
