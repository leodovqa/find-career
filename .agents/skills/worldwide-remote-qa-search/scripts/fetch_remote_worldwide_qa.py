"""Skill 2: Fetch & verify live Worldwide / EMEA / Israel-eligible Remote QA/Automation/AI/Infra jobs."""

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
    is_israel_compatible_remote,
    is_junior_role,
    linkedin_company_search_url,
    matches_qa_role,
    verify_urls_parallel,
)

# Remote-first & international EMEA/Global companies on public ATS boards
GREENHOUSE_REMOTE_BOARDS = [
    ("GitLab", "gitlab"),
    ("Canonical", "canonical"),
    ("Grafana Labs", "grafanalabs"),
    ("Elastic", "elastic"),
    ("Remote.com", "remotecom"),
    ("Deel", "deel"),
    ("Zapier", "zapier"),
    ("Automattic", "automattic"),
    ("CircleCI", "circleci"),
    ("Sourcegraph", "sourcegraph"),
    ("PostHog", "posthog"),
    ("Supabase", "supabase"),
    ("Snyk", "snyk"),
    ("Redis", "redis"),
    ("JFrog", "jfrog"),
    ("Okta", "okta"),
    ("Cloudflare", "cloudflare"),
    ("Databricks", "databricks"),
    ("Anthropic", "anthropic"),
    ("Scale AI", "scaleai"),
    ("Weights & Biases", "wandb"),
    ("Hugging Face", "huggingface"),
    ("Checkr", "checkr"),
    ("Airbyte", "airbyte"),
    ("Temporal", "temporal"),
    ("Vercel", "vercel"),
    ("ClickHouse", "clickhouse"),
    ("Cockroach Labs", "cockroachlabs"),
    ("HashiCorp", "hashicorp"),
    ("Kong", "kong"),
    ("DuckDuckGo", "duckduckgo"),
    ("Sentry", "sentry"),
    ("Mattermost", "mattermost"),
    ("DataStax", "datastax"),
    ("Confluent", "confluent"),
    ("MongoDB", "mongodb"),
    ("Phantom", "phantom"),
    ("Chainalysis", "chainalysis"),
    ("Binance", "binance"),
    ("Kraken", "kraken"),
]

LEVER_REMOTE_BOARDS = [
    ("Jobgether", "jobgether"),
    ("Turing", "turing"),
    ("Crossover", "crossover"),
    ("Spotify", "spotify"),
    ("Kraken", "kraken"),
    ("Palantir", "palantir"),
    ("1Password", "1password"),
    ("Veeva", "veeva"),
    ("Netlify", "netlify"),
    ("Articulate", "articulate"),
    ("Loom", "loom"),
]

ASHBY_REMOTE_BOARDS = [
    ("ClickHouse", "ClickHouse"),
    ("Jump", "jump"),
    ("Quo (OpenPhone)", "openphone"),
    ("Sift Stack", "siftstack"),
    ("Linear", "linear"),
    ("Raycast", "raycast"),
    ("Replit", "replit"),
    ("Perplexity", "perplexity"),
    ("LangChain", "langchain"),
    ("Cohere", "cohere"),
    ("Cursor / Anysphere", "anysphere"),
    ("Modal", "modal"),
    ("Render", "render"),
    ("Fly.io", "flyio"),
    ("Tailscale", "tailscale"),
]

COMEET_REMOTE_BOARDS = [
    ("AppsFlyer", "appsflyer", "86.00E"),
    ("Coralogix", "coralogix", "88.005"),
    ("Cato Networks", "catonetworks", "A7.008"),
]

WORKABLE_REMOTE_BOARDS = [
    ("TestGorilla", "testgorilla"),
    ("Hotjar", "hotjar"),
]

TEAMTAILOR_REMOTE_BOARDS = [
    ("Teamtailor", "career"),
]

BAMBOOHR_REMOTE_BOARDS = []


def collect_raw_jobs() -> list[dict]:
    tasks = []
    with ThreadPoolExecutor(max_workers=16) as pool:
        for name, slug in GREENHOUSE_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_greenhouse, name, slug))
        for name, slug in LEVER_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_lever, name, slug))
        for name, slug in ASHBY_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_ashby, name, slug))
        for name, slug, uid in COMEET_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_comeet, name, slug, uid))
        for name, slug in WORKABLE_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_workable, name, slug))
        for name, slug in TEAMTAILOR_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_teamtailor, name, slug))
        for name, slug in BAMBOOHR_REMOTE_BOARDS:
            tasks.append(pool.submit(fetch_bamboohr, name, slug))

        all_jobs = []
        for fut in as_completed(tasks):
            try:
                all_jobs.extend(fut.result())
            except Exception:
                pass
    return all_jobs


def filter_remote_worldwide(raw_jobs: list[dict]) -> list[dict]:
    seen_urls: set[str] = set()
    candidates: list[dict] = []

    for job in raw_jobs:
        title = job.get("title", "")
        desc = job.get("description", "")
        url = job.get("url", "")
        loc = job.get("location", "")
        wt = job.get("workplaceType", "")

        if not url or url in seen_urls:
            continue
        if not matches_qa_role(title):
            continue
        if is_junior_role(title, desc):
            continue
        if not is_israel_compatible_remote(loc, desc, wt):
            continue

        seen_urls.add(url)
        level, is_lead = classify_level(title)
        track = classify_track(title, desc)
        tags = extract_tags(title, desc)

        candidates.append({
            "id": f"rem-{abs(hash(url)) % 10_000_000}",
            "company": job["company"],
            "title": title,
            "track": track,
            "level": level,
            "isLead": is_lead,
            "workModel": "Remote (Worldwide / EMEA)",
            "region": "Remote Worldwide",
            "location": loc or "Remote (Global / EMEA)",
            "ats": job["ats"],
            "url": url,
            "linkedinVerifyUrl": linkedin_company_search_url(job["company"]),
            "tags": tags,
            "summary": desc[:220].strip() + ("..." if len(desc) > 220 else ""),
            "description": desc[:3500].strip(),
            "updatedAt": job.get("updatedAt") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "skillSource": "worldwide-remote-qa-search",
        })

    return verify_urls_parallel(candidates)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live Worldwide/Israel-eligible Remote QA jobs")
    parser.add_argument("--out", default=str(ROOT / "data" / "remote_worldwide_jobs.json"))
    args = parser.parse_args()

    raw = collect_raw_jobs()
    verified = filter_remote_worldwide(raw)
    verified.sort(key=lambda x: (x["isLead"], x["company"].lower(), x["title"].lower()))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "skill": "worldwide-remote-qa-search",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(verified),
        "jobs": verified,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[worldwide-remote-qa-search] Raw scanned: {len(raw)} | Verified matches: {len(verified)} -> {out_path}")


if __name__ == "__main__":
    main()
