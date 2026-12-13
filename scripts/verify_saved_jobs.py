"""Verify saved job URLs (detect closed postings) and extract/verify links from weekly email alerts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ats_common import verify_urls_parallel  # noqa: E402

URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")
IGNORE_DOMAINS = (
    "unsubscribe", "linkedin.com/comm/psettings", "tracking", "mandrillapp",
    "sendgrid.net", "mailchi.mp", "fonts.googleapis.com", "w3.org",
)


def extract_job_urls_from_text(text: str) -> list[str]:
    """Extract unique candidate job URLs from pasted email alert text or .eml."""
    urls = URL_RE.findall(text or "")
    cleaned: list[str] = []
    seen: set[str] = set()
    for u in urls:
        u = u.rstrip(".,;:!?")
        low = u.lower()
        if any(bad in low for bad in IGNORE_DOMAINS):
            continue
        if u not in seen:
            seen.add(u)
            cleaned.append(u)
    return cleaned


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify saved job URLs or parse email alert links")
    parser.add_argument("--jobs-json", default=str(ROOT / "data" / "jobs.json"), help="Path to jobs.json to re-verify")
    parser.add_argument("--email-file", default="", help="Optional path to .txt/.eml email alert to extract & verify URLs")
    args = parser.parse_args()

    if args.email_file:
        text = Path(args.email_file).read_text(encoding="utf-8", errors="ignore")
        urls = extract_job_urls_from_text(text)
        candidates = [{"url": u} for u in urls]
        live = verify_urls_parallel(candidates)
        live_set = {j["url"] for j in live}
        print(f"[email-alerts] Extracted {len(urls)} URLs | Live (<400): {len(live_set)}")
        for u in urls:
            status = "LIVE" if u in live_set else "DEAD/BLOCKED"
            print(f"  [{status}] {u}")
        return

    jobs_path = Path(args.jobs_json)
    if not jobs_path.exists():
        print(f"No file found at {jobs_path}")
        return
    data = json.loads(jobs_path.read_text(encoding="utf-8"))
    jobs = data.get("jobs", [])
    live = verify_urls_parallel(jobs)
    live_ids = {j.get("id") for j in live}
    closed = [j for j in jobs if j.get("id") not in live_ids]
    print(f"[verify_saved_jobs] Checked {len(jobs)} jobs | Live: {len(live)} | Closed/Unreachable: {len(closed)}")
    for c in closed:
        print(f"  [CLOSED] {c.get('company')} - {c.get('title')} ({c.get('url')})")


if __name__ == "__main__":
    main()
