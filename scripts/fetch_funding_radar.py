"""Fetch Israeli Series A-C startup funding rounds (last 90 days) for proactive QA leadership outreach."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ats_common import http_get_text  # noqa: E402

GOOGLE_NEWS_FEEDS = [
    ("CTech", 'site:calcalistech.com ("Series A" OR "Series B" OR "Series C" OR "raises") when:90d'),
    ("Globes", 'site:globes.co.il ("Series A" OR "Series B" OR "Series C" OR "raises") when:90d'),
    ("TechCrunch", 'site:techcrunch.com Israel ("Series A" OR "Series B" OR "Series C" OR "raises") when:90d'),
]

DIRECT_FEEDS = [
    ("Geektime", "https://www.geektime.co.il/feed/"),
]

FUNDING_PATTERN = re.compile(
    r"(series\s*[abc]|raises\s*\$?\d|raised\s*\$?\d|\$\d+(?:\.\d+)?\s*[mb]|גיוס|גייסה|סבב\s*[abc])",
    re.I,
)
ROUND_PATTERN = re.compile(r"\bSeries\s*([ABC])\b", re.I)
AMOUNT_PATTERN = re.compile(r"(\$\d+(?:\.\d+)?\s*(?:million|billion|[mb]))", re.I)


def extract_company_guess(title: str) -> str:
    """Best-effort extraction of startup name from funding headline."""
    clean = re.sub(r"\s*[-–|]\s*(CTech|Globes|TechCrunch|Geektime|Calcalistech).*$", "", title, flags=re.I).strip()
    # Common patterns: "<Company> raises $XM", "Israeli startup <Company> raises"
    m = re.match(
        r"^(?:Israeli\s+(?:cybersecurity\s+|ai\s+|tech\s+)?startup\s+|Newly\s+founded\s+Israeli\s+startup\s+)?([A-Z0-9][A-Za-z0-9.\-:& ]{1,32}?)\s+(?:raises|raised|secures|closes|announces|expands|lands|bags)\b",
        clean,
    )
    if m:
        return m.group(1).strip()
    # Fallback: first 2-3 words before verb
    return " ".join(clean.split()[:3]).rstrip(",.:-")


def detect_round(title: str) -> str:
    m = ROUND_PATTERN.search(title)
    if m:
        return f"Series {m.group(1).upper()}"
    if re.search(r"\bseed\b", title, re.I):
        return "Seed"
    return "Series A-C / Growth"


def parse_rss_items(source: str, xml_text: str) -> list[dict]:
    if not xml_text:
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    out: list[dict] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        if not title or not link:
            continue
        if not FUNDING_PATTERN.search(title):
            continue

        pub_date = ""
        if pub:
            try:
                pub_date = parsedate_to_datetime(pub).astimezone(timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                pub_date = ""

        company = extract_company_guess(title)
        round_label = detect_round(title)
        amt_m = AMOUNT_PATTERN.search(title)
        amount = amt_m.group(1) if amt_m else ""

        q_comp = urllib.parse.quote(company)
        q_qa = urllib.parse.quote(f'"{company}" ("Head of QA" OR "QA Lead" OR "QA Manager" OR "Director of QA")')
        out.append({
            "id": f"fund-{abs(hash(link)) % 10_000_000}",
            "company": company,
            "round": round_label,
            "amount": amount,
            "source": source,
            "title": title,
            "url": link,
            "publishedAt": pub_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "linkedinQaPeopleUrl": f"https://www.linkedin.com/search/results/people/?keywords={q_qa}",
            "linkedinCompanyUrl": f"https://www.linkedin.com/search/results/companies/?keywords={q_comp}",
            "linkedinJobsUrl": f"https://www.linkedin.com/jobs/search/?keywords={q_comp}%20QA&location=Israel",
        })
    return out


def collect_funding_radar(limit_per_source: int = 20) -> list[dict]:
    items: list[dict] = []
    for source, query in GOOGLE_NEWS_FEEDS:
        rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=en-US&gl=IL&ceid=IL:en"
        parsed = parse_rss_items(source, http_get_text(rss_url, timeout=12) or "")
        items.extend(parsed[:limit_per_source])

    for source, url in DIRECT_FEEDS:
        parsed = parse_rss_items(source, http_get_text(url, timeout=12) or "")
        items.extend(parsed[:limit_per_source])

    # Deduplicate by URL & sort newest first
    seen: set[str] = set()
    unique: list[dict] = []
    for it in sorted(items, key=lambda x: x["publishedAt"], reverse=True):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        unique.append(it)
    return unique[:60]


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Israeli Series A-C funding radar")
    parser.add_argument("--out", default=str(ROOT / "data" / "funding_radar.json"))
    args = parser.parse_args()

    rounds = collect_funding_radar()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(rounds),
        "rounds": rounds,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[fetch_funding_radar] Collected {len(rounds)} funding signals -> {out_path}")


if __name__ == "__main__":
    main()
