"""Skill 1: Fetch & verify live Israel Center/North (Hybrid & On-site) QA/Automation/AI/Infra jobs."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))

from ats_common import (  # noqa: E402
    classify_israel_region,
    classify_level,
    classify_track,
    extract_tags,
    fetch_ashby,
    fetch_bamboohr,
    fetch_comeet,
    fetch_greenhouse,
    fetch_lever,
    fetch_teamtailor,
    fetch_workable,
    is_junior_role,
    linkedin_company_search_url,
    matches_qa_role,
    verify_urls_parallel,
)

# Israeli tech companies & R&D centers on public ATS boards (Comeet / Greenhouse / Lever / Ashby)
COMEET_BOARDS = [
    ("Claroty", "Claroty", "F2.004"),
    ("VAST Data", "vastdata", "43.001"),
    ("Seemplicity", "seemplicity", "67.00D"),
    ("CodeValue", "codevalue", "81.009"),
    ("Appcharge", "appcharge", "9A.00B"),
    ("CommIT", "comm-it", "76.008"),
    ("Finubit", "finubit", "A9.002"),
    ("Bagira Systems", "bagirasystems", "47.006"),
    ("CTERA", "ctera", "A0.003"),
    ("Team8", "team8", "61.003"),
    ("Wiz", "wiz", "45.00B"),
    ("Cato Networks", "catonetworks", "A7.008"),
    ("AppsFlyer", "appsflyer", "86.00E"),
    ("Snyk", "snyk", "46.002"),
    ("Orca Security", "orca", "98.00B"),
    ("Hibob", "hibob", "53.00A"),
    ("Natural Intelligence", "naturalintelligence", "73.00E"),
    ("Coralogix", "coralogix", "88.005"),
    ("axonius", "axonius", "57.00D"),
    ("Payoneer", "payoneer", "A2.001"),
    ("Riskified", "riskified", "91.005"),
    ("Pentera", "pentera", "77.00C"),
    ("BigID", "bigid", "49.009"),
    ("Cyera", "cyera", "A5.002"),
    ("Island", "island", "A4.00E"),
    ("Armis", "armis", "69.00A"),
    ("Kaltura", "kaltura", "21.001"),
    ("Tipalti", "tipalti", "31.00B"),
    ("Rapyd", "rapyd", "83.00D"),
    ("Atera", "atera", "55.008"),
    ("Silverfort", "silverfort", "95.00C"),
    ("Torq", "torq", "B1.004"),
    ("Upwind", "upwind", "C2.008"),
    ("Drata", "drata", "D1.002"),
]

GREENHOUSE_BOARDS = [
    ("Canopy Care", "canopycare"),
    ("Cato Networks", "catonetworks"),
    ("Monday.com", "mondaydotcom"),
    ("Wix", "wix"),
    ("JFrog", "jfrog"),
    ("Redis", "redis"),
    ("Gong", "gongio"),
    ("Checkmarx", "checkmarx"),
    ("Fiverr", "fiverr"),
    ("SentinelOne", "sentinelone"),
    ("CyberArk", "cyberark"),
    ("Melio", "melio"),
    ("Papaya Global", "papayaglobal"),
    ("Duda", "duda"),
    ("Navan", "navan"),
    ("Deel", "deel"),
    ("Snyk", "snyk"),
    ("Datadog", "datadog"),
    ("Taboola", "taboola"),
    ("Outbrain", "outbrain"),
    ("Playtika", "playtika"),
    ("Pagaya", "pagaya"),
    ("Lemonade", "lemonade"),
    ("AI21 Labs", "ai21labs"),
    ("Run:ai", "runai"),
    ("Forter", "forter"),
    ("Fireblocks", "fireblocks"),
    ("DriveNets", "drivenets"),
    ("Hailo", "hailo"),
    ("Lightricks", "lightricks"),
    ("Aqua Security", "aquasecurity"),
    ("Cellebrite", "cellebrite"),
    ("Cybereason", "cybereason"),
    ("Via", "via"),
    ("Similarweb", "similarweb"),
    ("Moon Active", "moonactive"),
    ("Own", "owncompany"),
    ("Vast Data", "vastdata"),
    ("Armis", "armis"),
]

LEVER_BOARDS = [
    ("Noname Security", "nonamesecurity"),
    ("Lusha", "lusha"),
    ("Guesty", "guesty"),
    ("Yotpo", "yotpo"),
    ("WalkMe", "walkme"),
    ("Kaltura", "kaltura"),
    ("Verbit", "verbit"),
    ("Skai", "skai"),
]

ASHBY_BOARDS = [
    ("Wiz", "wiz"),
    ("Cyera", "cyera"),
    ("Torq", "torq"),
    ("LinearB", "linearb"),
    ("Permit.io", "permit"),
    ("Swimm", "swimm"),
]

WORKABLE_BOARDS = [
    ("Elementor", "elementor"),
    ("Voyantis", "voyantis"),
    ("Anecdotes", "anecdotes"),
    ("Briq", "briq"),
]

TEAMTAILOR_BOARDS = [
    ("SkillOnNet", "skillonnet"),
    ("Empiric Earth", "empiric-earth"),
]

BAMBOOHR_BOARDS = [
    ("Incredibuild", "incredibuild"),
    ("Sapiens", "sapiens"),
]


def collect_raw_jobs() -> list[dict]:
    tasks = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        for name, slug, uid in COMEET_BOARDS:
            tasks.append(pool.submit(fetch_comeet, name, slug, uid))
        for name, slug in GREENHOUSE_BOARDS:
            tasks.append(pool.submit(fetch_greenhouse, name, slug))
        for name, slug in LEVER_BOARDS:
            tasks.append(pool.submit(fetch_lever, name, slug))
        for name, slug in ASHBY_BOARDS:
            tasks.append(pool.submit(fetch_ashby, name, slug))
        for name, slug in WORKABLE_BOARDS:
            tasks.append(pool.submit(fetch_workable, name, slug))
        for name, slug in TEAMTAILOR_BOARDS:
            tasks.append(pool.submit(fetch_teamtailor, name, slug))
        for name, slug in BAMBOOHR_BOARDS:
            tasks.append(pool.submit(fetch_bamboohr, name, slug))

        all_jobs = []
        for fut in as_completed(tasks):
            try:
                all_jobs.extend(fut.result())
            except Exception:
                pass
    return all_jobs


def filter_israel_hybrid(raw_jobs: list[dict]) -> list[dict]:
    seen_urls: set[str] = set()
    candidates: list[dict] = []

    for job in raw_jobs:
        title = job.get("title", "")
        desc = job.get("description", "")
        url = job.get("url", "")
        loc = job.get("location", "")

        if not url or url in seen_urls:
            continue
        if not matches_qa_role(title):
            continue
        if is_junior_role(title, desc):
            continue

        region = classify_israel_region(loc)
        if not region:
            continue

        seen_urls.add(url)
        wt = job.get("workplaceType", "onsite")
        if wt == "remote" and "hybrid" not in loc.lower() and "hybrid" not in desc[:600].lower():
            # Pure remote Israel jobs are handled as Remote (Israel-eligible) or Hybrid if hybrid mentioned
            work_model = "Remote (Israel)"
        elif wt == "hybrid" or "hybrid" in loc.lower() or "hybrid" in desc[:1000].lower():
            work_model = "Hybrid"
        else:
            work_model = "On-site (Check Hybrid)"

        level, is_lead = classify_level(title)
        track = classify_track(title, desc)
        tags = extract_tags(title, desc)

        candidates.append({
            "id": f"il-{abs(hash(url)) % 10_000_000}",
            "company": job["company"],
            "title": title,
            "track": track,
            "level": level,
            "isLead": is_lead,
            "workModel": work_model,
            "region": region,
            "location": loc,
            "ats": job["ats"],
            "url": url,
            "linkedinVerifyUrl": linkedin_company_search_url(job["company"]),
            "tags": tags,
            "summary": desc[:220].strip() + ("..." if len(desc) > 220 else ""),
            "description": desc[:3500].strip(),
            "updatedAt": job.get("updatedAt") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "skillSource": "israel-hybrid-qa-search",
        })

    return verify_urls_parallel(candidates)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live Israel Center/North QA jobs")
    parser.add_argument("--out", default=str(ROOT / "data" / "israel_hybrid_jobs.json"))
    args = parser.parse_args()

    raw = collect_raw_jobs()
    verified = filter_israel_hybrid(raw)
    verified.sort(key=lambda x: (x["isLead"], x["company"].lower(), x["title"].lower()))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "skill": "israel-hybrid-qa-search",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(verified),
        "jobs": verified,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[israel-hybrid-qa-search] Raw scanned: {len(raw)} | Verified matches: {len(verified)} -> {out_path}")


if __name__ == "__main__":
    main()
