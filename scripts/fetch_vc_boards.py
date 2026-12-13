"""Fetch & verify live QA/Automation/AI QA/Infra roles from VC job boards (TLV Partners, Insight Partners) & BuiltIn Israel."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ats_common import (  # noqa: E402
    classify_israel_region,
    classify_level,
    classify_track,
    extract_tags,
    http_get_text,
    is_israel_compatible_remote,
    is_junior_role,
    linkedin_company_search_url,
    matches_qa_role,
    strip_html,
    verify_urls_parallel,
)

GETRO_BOARDS = [
    ("TLV Partners", "https://jobs.tlv.partners"),
    ("Insight Partners", "https://jobs.insightpartners.com"),
]

SEARCH_TERMS = ["QA", "Automation", "SDET", "Quality"]


def parse_getro_next_data(board_name: str, base_url: str, query: str) -> list[dict]:
    """Extract jobs from Getro Next.js __NEXT_DATA__ payload."""
    html_text = http_get_text(f"{base_url}/jobs?q={query}", timeout=14)
    if not html_text:
        return []
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html_text, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
        found = (
            data.get("props", {})
            .get("pageProps", {})
            .get("initialState", {})
            .get("jobs", {})
            .get("found", [])
        )
    except (json.JSONDecodeError, AttributeError):
        return []

    out: list[dict] = []
    for j in found:
        title = (j.get("title") or "").strip()
        org = j.get("organization") or {}
        company = (org.get("name") or "").strip()
        if not title or not company:
            continue

        locs = j.get("locations") or j.get("searchableLocations") or []
        loc = ", ".join(str(x) for x in locs if x) if isinstance(locs, list) else str(locs or "")
        work_mode = (j.get("workMode") or "").lower()
        url = (j.get("url") or "").strip()
        if not url and j.get("slug") and org.get("slug"):
            url = f"{base_url}/companies/{org['slug']}/jobs/{j['slug']}"

        created_ts = j.get("createdAt")
        updated_at = ""
        if isinstance(created_ts, (int, float)) and created_ts > 0:
            # Getro timestamps may be seconds or milliseconds
            ts_sec = created_ts / 1000.0 if created_ts > 1e11 else created_ts
            updated_at = datetime.fromtimestamp(ts_sec, tz=timezone.utc).strftime("%Y-%m-%d")

        skills = [str(s) for s in (j.get("skills") or [])[:6] if s]
        stage = (org.get("stage") or "").replace("_", " ").title()
        out.append({
            "company": company,
            "title": title,
            "location": loc,
            "workMode": work_mode,
            "url": url,
            "updatedAt": updated_at,
            "skills": skills,
            "stage": stage,
            "sourceBoard": board_name,
        })
    return out


def fetch_builtin_israel() -> list[dict]:
    """Fetch QA/Automation listings from BuiltIn Israel (JSON-LD / job cards)."""
    out: list[dict] = []
    for term in ("QA", "Automation"):
        html_text = http_get_text(f"https://builtin.com/jobs/israel?search={term}", timeout=14)
        if not html_text:
            continue
        # Parse JSON-LD JobPosting blocks if present
        for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html_text, re.S):
            try:
                ld = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            items = ld if isinstance(ld, list) else [ld]
            for item in items:
                if not isinstance(item, dict):
                    continue
                if item.get("@type") == "ItemList":
                    for el in item.get("itemListElement") or []:
                        job_obj = el.get("item") if isinstance(el, dict) else None
                        if isinstance(job_obj, dict) and job_obj.get("@type") == "JobPosting":
                            items.append(job_obj)
                    continue
                if item.get("@type") != "JobPosting":
                    continue
                title = (item.get("title") or "").strip()
                org = (item.get("hiringOrganization") or {}).get("name", "").strip()
                url = (item.get("url") or "").strip()
                loc_obj = item.get("jobLocation") or {}
                if isinstance(loc_obj, list) and loc_obj:
                    loc_obj = loc_obj[0]
                addr = (loc_obj.get("address") or {}) if isinstance(loc_obj, dict) else {}
                loc = ", ".join(p for p in (addr.get("addressLocality"), addr.get("addressCountry")) if p)
                if title and org and url:
                    out.append({
                        "company": org,
                        "title": title,
                        "location": loc or "Israel",
                        "workMode": "hybrid" if "hybrid" in html_text.lower() else "onsite",
                        "url": url,
                        "updatedAt": (item.get("datePosted") or "")[:10],
                        "skills": [],
                        "stage": "",
                        "sourceBoard": "BuiltIn Israel",
                    })
    return out


def collect_and_filter() -> list[dict]:
    raw: list[dict] = []
    for board_name, base_url in GETRO_BOARDS:
        for term in SEARCH_TERMS:
            raw.extend(parse_getro_next_data(board_name, base_url, term))
    raw.extend(fetch_builtin_israel())

    seen_urls: set[str] = set()
    candidates: list[dict] = []
    for job in raw:
        url = job.get("url", "")
        title = job.get("title", "")
        loc = job.get("location", "")
        wm = job.get("workMode", "")
        if not url or url in seen_urls:
            continue
        if not matches_qa_role(title):
            continue
        if is_junior_role(title, ""):
            continue

        il_region = classify_israel_region(loc)
        is_remote = is_israel_compatible_remote(loc, "", wm)

        if il_region:
            region = il_region
            if wm == "remote":
                work_model = "Remote (Israel)"
            elif wm == "hybrid" or "hybrid" in loc.lower():
                work_model = "Hybrid"
            else:
                work_model = "On-site (Check Hybrid)"
        elif is_remote:
            region = "Remote Worldwide"
            work_model = "Remote (Worldwide / EMEA)"
        else:
            continue

        seen_urls.add(url)
        level, is_lead = classify_level(title)
        track = classify_track(title, " ".join(job.get("skills") or []))
        tags = job.get("skills") or extract_tags(title, "")
        stage_note = f" ({job['stage']})" if job.get("stage") else ""

        candidates.append({
            "id": f"vc-{abs(hash(url)) % 10_000_000}",
            "company": job["company"],
            "title": title,
            "track": track,
            "level": level,
            "isLead": is_lead,
            "workModel": work_model,
            "region": region,
            "location": loc or region,
            "ats": job["sourceBoard"],
            "url": url,
            "linkedinVerifyUrl": linkedin_company_search_url(job["company"]),
            "tags": tags[:6],
            "summary": f"Discovered via {job['sourceBoard']}{stage_note}. Verify company & applicant count on LinkedIn.",
            "updatedAt": job.get("updatedAt") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "skillSource": "vc-boards-radar",
        })

    return verify_urls_parallel(candidates)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live QA jobs from VC boards & BuiltIn Israel")
    parser.add_argument("--out", default=str(ROOT / "data" / "vc_boards_jobs.json"))
    args = parser.parse_args()

    verified = collect_and_filter()
    verified.sort(key=lambda x: (x["isLead"], x["company"].lower(), x["title"].lower()))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "skill": "vc-boards-radar",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(verified),
        "jobs": verified,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[fetch_vc_boards] Verified matches: {len(verified)} -> {out_path}")


if __name__ == "__main__":
    main()
