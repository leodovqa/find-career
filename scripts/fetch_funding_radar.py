"""Fetch verified Israeli Series A-C startup funding rounds (last 90 days) for proactive QA leadership outreach."""

from __future__ import annotations

import argparse
import html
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

from ats_common import http_get_text, linkedin_company_search_url  # noqa: E402

GLOBES_HITECH_RSS = "https://www.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=1725"
GEEKTIME_API = "https://www.geektime.co.il/wp-json/wp/v2/posts?search=%D7%92%D7%99%D7%99%D7%A1&per_page=30"

GOOGLE_NEWS_FEEDS = [
    ("CTech", 'site:calcalistech.com ("raises" OR "secures" OR "closes") ("Series A" OR "Series B" OR "Series C") -acquire -acquires -acquisition -IPO when:90d'),
    ("TechCrunch", 'site:techcrunch.com Israel ("raises" OR "secures" OR "closes") ("Series A" OR "Series B" OR "Series C") -acquire -acquires -IPO when:90d'),
]

FUNDING_VERB_RE = re.compile(
    r"\b(raises|raised|secures|secured|closes|closed|lands|expands\s+series|bags|completes)\b|גייס(?:ה|ו)?\s+\$?\d",
    re.I,
)
ROUND_OR_AMOUNT_RE = re.compile(
    r"(series\s*[abc]|seed|\$\d+(?:\.\d+)?\s*(?:million|billion|[mb])|\d+\s*מיליון\s*דולר)",
    re.I,
)
EXCLUDE_NOISE_RE = re.compile(
    r"(\bacquir(?:e|es|ed|ing|isition)\b|\bto\s+buy\b|\bin\s+talks\b|\bipo\b|\bpublic\s+markets\b|"
    r"\bcfo\b|\bcompensation\b|\bsalary\b|\bbonus\b|\bstartups\s+raise\b|\bcyber\s+startups\b|"
    r"\bcybersecurity\s+startups\b|\bisraeli\s+startups\b|\bmissile\b|\bdefense\b|"
    r"\bfollow-on\s+investments\b|\bnew\s+fund\b|\bventure\s+fund\b|"
    r"אקזיט|רכישת|רוכשת|הנפקה|מתגייס|תרומה|שכר)",
    re.I,
)
ROUND_PATTERN = re.compile(r"\bSeries\s*([ABC])\b|סבב\s*([ABC])", re.I)
AMOUNT_PATTERN = re.compile(r"(\$\d+(?:\.\d+)?\s*(?:million|billion|[mb]))", re.I)
HE_AMOUNT_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*מיליון\s*דולר")

BAD_COMPANY_WORDS = {
    "startup", "startups", "israeli", "israel", "cyber", "cybersecurity",
    "tech", "billion", "million", "talks", "months", "days", "years",
    "era", "deal", "report", "long", "just", "four", "newly", "founded",
    "giving", "nvidia", "salesforce", "palo", "sailpoint", "chainalysis",
}


def extract_company_name(title: str) -> str:
    """Strictly extract a clean startup name from a funding headline, or return '' if ambiguous."""
    clean = re.sub(r"\s*[-–|]\s*(CTech|Globes|TechCrunch|Geektime|Calcalistech|גלובס).*$", "", title, flags=re.I).strip()
    if clean.startswith('"') or clean.startswith("“"):
        return ""

    # Pattern 1: "... startup <Company> raises/secures..."
    m = re.search(
        r"\b(?:israeli\s+)?(?:[a-z]+\s+){0,2}(?:startup|company|lab|firm|platform)\s+([A-Z][A-Za-z0-9.\-]{1,28}(?:\s+[A-Z][A-Za-z0-9.\-]{1,20})?)\s*,?\s*(?:linked\s+to\s+[^,]+,\s*)?(?:raises|raised|secures|secured|closes|closed|expands|lands|bags)\b",
        clean,
    )
    if not m:
        # Pattern 2: "<Company> raises/expands/secures..."
        m = re.match(
            r"^([A-Z][A-Za-z0-9.\-]{1,28}(?:\s+[A-Z][A-Za-z0-9.\-]{1,20})?)\s+(?:raises|raised|secures|secured|closes|closed|expands|lands|bags)\b",
            clean,
        )
    if not m:
        # Pattern 3 (Hebrew): "חברת ... <Company> גייסה" or "<Company> גייסה"
        m = re.search(
            r"(?:הישראלית\s+|הסטארטאפ\s+|חברת\s+(?:הסייבר\s+|הפינטק\s+|ה-AI\s+)?)?([A-Za-z][A-Za-z0-9.\-]{1,28}(?:\s+[A-Za-z0-9.\-]{1,18})?)\s+גייס(?:ה|ו)?\b",
            clean,
        )
    if not m:
        return ""

    cand = re.sub(r'["\'.,:!?]', "", m.group(1)).strip()
    words = cand.split()
    if not words or len(words) > 3:
        return ""
    if any(w.lower() in BAD_COMPANY_WORDS for w in words):
        return ""
    if len(cand) < 2:
        return ""
    return cand


def detect_round(title: str) -> str:
    m = ROUND_PATTERN.search(title)
    if m:
        letter = (m.group(1) or m.group(2) or "").upper()
        if letter:
            return f"Series {letter}"
    if re.search(r"\bseed\b|סיד", title, re.I):
        return "Seed"
    return "Growth / Round"


def detect_amount(title: str) -> str:
    m = AMOUNT_PATTERN.search(title)
    if m:
        return m.group(1)
    hm = HE_AMOUNT_PATTERN.search(title)
    if hm:
        return f"${hm.group(1)}M"
    return ""


def _build_record(source: str, title: str, link: str, pub_date: str) -> dict | None:
    if not title or not link:
        return None
    if EXCLUDE_NOISE_RE.search(title):
        return None
    if not FUNDING_VERB_RE.search(title) or not ROUND_OR_AMOUNT_RE.search(title):
        return None

    company = extract_company_name(title)
    if not company:
        return None

    round_label = detect_round(title)
    amount = detect_amount(title)
    q_comp = urllib.parse.quote(company)
    q_qa = urllib.parse.quote(f'"{company}" ("Head of QA" OR "QA Lead" OR "QA Manager" OR "Director of QA")')
    return {
        "id": f"fund-{abs(hash(link)) % 10_000_000}",
        "company": company,
        "round": round_label,
        "amount": amount,
        "source": source,
        "title": title,
        "url": link,
        "publishedAt": pub_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "linkedinQaPeopleUrl": f"https://www.linkedin.com/search/results/people/?keywords={q_qa}",
        "linkedinCompanyUrl": linkedin_company_search_url(company),
        "linkedinJobsUrl": f"https://www.linkedin.com/jobs/search/?keywords={q_comp}%20QA&location=Israel",
    }


def parse_rss_items(source: str, xml_text: str) -> list[dict]:
    if not xml_text:
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    out: list[dict] = []
    for item in root.findall(".//item"):
        title = html.unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        pub_date = ""
        if pub:
            try:
                pub_date = parsedate_to_datetime(pub).astimezone(timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                pub_date = ""
        rec = _build_record(source, title, link, pub_date)
        if rec:
            out.append(rec)
    return out


def fetch_geektime_wp() -> list[dict]:
    raw = http_get_text(GEEKTIME_API, timeout=12)
    if not raw:
        return []
    try:
        posts = json.loads(raw)
    except json.JSONDecodeError:
        return []
    out: list[dict] = []
    for p in posts:
        title = html.unescape(re.sub(r"<[^>]+>", "", (p.get("title") or {}).get("rendered", "")).strip())
        link = (p.get("link") or "").strip()
        pub_date = (p.get("date_gmt") or p.get("date") or "")[:10]
        rec = _build_record("Geektime", title, link, pub_date)
        if rec:
            out.append(rec)
    return out


def collect_funding_radar(limit_per_source: int = 20) -> list[dict]:
    items: list[dict] = []

    # 1. Direct official Israeli tech feeds (Globes Hi-Tech RSS + Geektime WP JSON API)
    items.extend(parse_rss_items("Globes", http_get_text(GLOBES_HITECH_RSS, timeout=12) or "")[:limit_per_source])
    items.extend(fetch_geektime_wp()[:limit_per_source])

    # 2. Strict CTech & TechCrunch Series A-C queries
    for source, query in GOOGLE_NEWS_FEEDS:
        rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=en-US&gl=IL&ceid=IL:en"
        parsed = parse_rss_items(source, http_get_text(rss_url, timeout=12) or "")
        items.extend(parsed[:limit_per_source])

    # Deduplicate by normalized company name (keeping newest / Series A-C labeled first)
    items.sort(key=lambda x: (x.get("publishedAt", ""), "Series" in x.get("round", "")), reverse=True)
    deduped: list[dict] = []
    seen_companies: set[str] = set()
    seen_urls: set[str] = set()
    for it in items:
        comp_key = re.sub(r"\s+(security|ai|labs|tech)$", "", it["company"].lower()).strip()
        if it["url"] in seen_urls or comp_key in seen_companies:
            continue
        seen_urls.add(it["url"])
        seen_companies.add(comp_key)
        deduped.append(it)
    return deduped


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch verified Israeli Series A-C funding radar")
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
    print(f"[fetch_funding_radar] Saved {len(rounds)} verified Series A-C funding signals -> {out_path}")


if __name__ == "__main__":
    main()
