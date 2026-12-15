"""Run all QA/funding skills, sync to Cloudflare D1 (if configured), and send Telegram alerts on new/closed items."""

from __future__ import annotations

import argparse
import html
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SNAPSHOT_PATH = DATA_DIR / ".state_snapshot.json"


def load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from .env into os.environ if not already set."""
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v

FETCH_SCRIPTS = [
    ROOT / ".agents/skills/israel-hybrid-qa-search/scripts/fetch_israel_hybrid_qa.py",
    ROOT / ".agents/skills/worldwide-remote-qa-search/scripts/fetch_remote_worldwide_qa.py",
    ROOT / "scripts/fetch_vc_boards.py",
    ROOT / "scripts/fetch_funding_radar.py",
    ROOT / "scripts/build_jobs_data.py",
]


def run_fetchers() -> None:
    for script in FETCH_SCRIPTS:
        print(f"[sync_and_alert] Running {script.relative_to(ROOT)}...")
        subprocess.run([sys.executable, str(script)], check=True)


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def ingest_to_cloudflare(jobs: list[dict], rounds: list[dict], url: str, secret: str) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "find-career-sync/1.0"}
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
    body = json.dumps({"jobs": jobs, "rounds": rounds}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def diff_local_snapshot(jobs: list[dict], rounds: list[dict]) -> dict:
    prev = load_json(SNAPSHOT_PATH)
    prev_job_urls = set(prev.get("jobUrls", []))
    prev_round_urls = set(prev.get("roundUrls", []))

    # On first run without snapshot, treat as baseline (avoid flooding all existing items)
    if not prev:
        new_jobs = []
        new_rounds = []
    else:
        new_jobs = [j for j in jobs if j.get("url") and j["url"] not in prev_job_urls]
        new_rounds = [r for r in rounds if r.get("url") and r["url"] not in prev_round_urls]

    SNAPSHOT_PATH.write_text(
        json.dumps(
            {
                "jobUrls": [j["url"] for j in jobs if j.get("url")],
                "roundUrls": [r["url"] for r in rounds if r.get("url")],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {"newJobs": new_jobs, "newFunding": new_rounds, "closedSaved": []}


def _format_high_job_block(j: dict) -> list[str]:
    comp = html.escape(j.get("company", ""))
    title = html.escape(j.get("title", ""))
    region = html.escape(j.get("region", ""))
    work_model = html.escape(j.get("workModel", ""))
    ats = html.escape(j.get("ats", ""))
    url = html.escape(j.get("url", ""))
    score = j.get("matchScore", 0)
    fit = html.escape(j.get("fitSummary", ""))
    flags = j.get("redFlags") or []

    block = [
        f"🔥 <b>[{score}/100 · HIGH]</b> <b>{comp}</b> — <a href=\"{url}\">{title}</a>",
        f"   📍 {region} · {work_model} · {ats}",
    ]
    if fit:
        block.append(f"   ✨ Fit: {fit}")
    if flags:
        flag_text = html.escape(" | ".join(flags[:3]))
        block.append(f"   🚩 Red flags: {flag_text}")
    else:
        block.append("   ✅ No major red flags")
    return block


def format_daily_digest(jobs: list[dict], rounds: list[dict], dashboard_url: str) -> str:
    ranked = sorted(jobs, key=lambda x: (-int(x.get("matchScore", 0)), x.get("company", "").lower()))
    high_jobs = [j for j in ranked if j.get("matchTier") == "HIGH"]
    med_count = sum(1 for j in ranked if j.get("matchTier") == "MEDIUM")
    low_count = sum(1 for j in ranked if j.get("matchTier") == "LOW")

    lines: list[str] = ["<b>Find Career · Daily HIGH-Match Report</b>"]
    lines.append(f"<i>{len(high_jobs)} HIGH · {med_count} Medium · {low_count} Low across {len(jobs)} live jobs</i>")

    if high_jobs:
        lines.append(f"\n<b>Top HIGH Jobs to Apply ({min(len(high_jobs), 7)}/{len(high_jobs)})</b>")
        for j in high_jobs[:7]:
            lines.extend(_format_high_job_block(j))
        if len(high_jobs) > 7:
            lines.append(f"\n<i>+{len(high_jobs) - 7} more HIGH matches on dashboard</i>")
    else:
        top_med = [j for j in ranked if j.get("matchTier") == "MEDIUM"][:3]
        lines.append("\nNo 75+ HIGH matches today. Closest Medium matches:")
        for j in top_med:
            lines.append(
                f"• <b>[{j.get('matchScore', 0)}/100]</b> <b>{html.escape(j.get('company', ''))}</b> — "
                f"<a href=\"{html.escape(j.get('url', ''))}\">{html.escape(j.get('title', ''))}</a>"
            )

    if rounds:
        recent_rounds = sorted(rounds, key=lambda r: r.get("publishedAt", ""), reverse=True)[:4]
        lines.append(f"\n<b>Recent Series A–C Funding ({len(rounds)} tracked)</b>")
        for r in recent_rounds:
            comp = html.escape(r.get("company", ""))
            rnd = html.escape(r.get("round", ""))
            amt = html.escape(r.get("amount", ""))
            qa_url = html.escape(r.get("linkedinQaPeopleUrl") or r.get("url", ""))
            amt_txt = f" ({amt})" if amt else ""
            lines.append(f"• <b>{comp}</b> · {rnd}{amt_txt} — <a href=\"{qa_url}\">Check Head of QA ↗</a>")

    if dashboard_url:
        lines.append(f"\n<a href=\"{html.escape(dashboard_url)}\">Open Find Career Dashboard ↗</a>")
    return "\n".join(lines)


def format_telegram_message(diff: dict, dashboard_url: str) -> str:
    new_jobs = sorted(
        diff.get("newJobs", []),
        key=lambda x: (-int(x.get("matchScore", 0)), x.get("company", "").lower()),
    )
    new_funding = diff.get("newFunding", [])
    closed_saved = diff.get("closedSaved", [])

    lines: list[str] = ["<b>Find Career · QA Radar Update</b>"]

    if new_jobs:
        high_new = [j for j in new_jobs if j.get("matchTier") == "HIGH"]
        med_new = [j for j in new_jobs if j.get("matchTier") == "MEDIUM"]
        low_new = [j for j in new_jobs if j.get("matchTier") == "LOW"]

        if high_new:
            lines.append(f"\n<b>New HIGH-Match Jobs ({len(high_new)})</b>")
            for j in high_new[:6]:
                lines.extend(_format_high_job_block(j))
            if len(high_new) > 6:
                lines.append(f"  <i>+{len(high_new) - 6} more HIGH matches on dashboard</i>")

        if med_new or low_new:
            lines.append(
                f"\n<b>Other New Jobs ({len(med_new) + len(low_new)})</b>: "
                f"{len(med_new)} Medium · {len(low_new)} Low"
            )
            for j in med_new[:3]:
                comp = html.escape(j.get("company", ""))
                title = html.escape(j.get("title", ""))
                url = html.escape(j.get("url", ""))
                score = j.get("matchScore", 0)
                lines.append(f"• <b>[{score}]</b> <b>{comp}</b> — <a href=\"{url}\">{title}</a>")

    if new_funding:
        lines.append(f"\n<b>New Series A-C Funding ({len(new_funding)})</b>")
        for r in new_funding[:5]:
            comp = html.escape(r.get("company", ""))
            rnd = html.escape(r.get("round", ""))
            amt = html.escape(r.get("amount", ""))
            qa_url = html.escape(r.get("linkedinQaPeopleUrl") or r.get("url", ""))
            amt_txt = f" ({amt})" if amt else ""
            lines.append(f"• <b>{comp}</b> · {rnd}{amt_txt} — <a href=\"{qa_url}\">Check Head of QA ↗</a>")

    if closed_saved:
        lines.append(f"\n<b>Saved Jobs Now Closed ({len(closed_saved)})</b>")
        for c in closed_saved[:5]:
            lines.append(f"• {html.escape(c.get('company', ''))} — {html.escape(c.get('title', ''))}")

    if dashboard_url:
        lines.append(f"\n<a href=\"{html.escape(dashboard_url)}\">Open Find Career Dashboard ↗</a>")

    return "\n".join(lines)


def send_telegram(bot_token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if not data.get("ok"):
            raise RuntimeError(f"Telegram API error: {data}")


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Run skills, sync to Cloudflare D1, and send Telegram alerts")
    parser.add_argument("--skip-fetch", action="store_true", help="Skip running fetchers and use existing data/*.json")
    parser.add_argument("--dry-run", action="store_true", help="Print Telegram message instead of sending")
    parser.add_argument("--always-notify", action="store_true", help="Send summary even when 0 new items")
    parser.add_argument("--digest", action="store_true", help="Send daily HIGH-match report with details & red flags")
    args = parser.parse_args()

    if not args.skip_fetch:
        run_fetchers()

    jobs = load_json(DATA_DIR / "jobs.json").get("jobs", [])
    rounds = load_json(DATA_DIR / "funding_radar.json").get("rounds", [])

    ingest_url = os.environ.get("CLOUDFLARE_INGEST_URL", "").strip()
    ingest_secret = os.environ.get("INGEST_SECRET", "").strip()

    if ingest_url:
        print(f"[sync_and_alert] Ingesting {len(jobs)} jobs & {len(rounds)} rounds to Cloudflare D1...")
        diff = ingest_to_cloudflare(jobs, rounds, ingest_url, ingest_secret)
    else:
        diff = diff_local_snapshot(jobs, rounds)

    has_updates = bool(diff.get("newJobs") or diff.get("newFunding") or diff.get("closedSaved"))
    is_manual = args.always_notify or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    is_morning_digest = args.digest or (
        os.environ.get("GITHUB_EVENT_NAME") == "schedule" and datetime.now(timezone.utc).hour == 6
    )
    dashboard_url = os.environ.get("DASHBOARD_URL", "").strip()

    if not has_updates and not is_manual and not is_morning_digest:
        print("[sync_and_alert] No new jobs, funding rounds, or closed saved jobs.")
        return

    if is_morning_digest:
        msg = format_daily_digest(jobs, rounds, dashboard_url)
    elif has_updates:
        msg = format_telegram_message(diff, dashboard_url)
    else:
        dash_line = f"\n\n<a href=\"{html.escape(dashboard_url)}\">Open Find Career Dashboard ↗</a>" if dashboard_url else ""
        msg = (
            "<b>Find Career · Check Complete</b>\n"
            f"All caught up — 0 new items.\n"
            f"• Live Verified Jobs: <b>{len(jobs)}</b>\n"
            f"• Series A-C Signals: <b>{len(rounds)}</b>"
            + dash_line
        )

    if args.dry_run:
        print("[sync_and_alert] DRY RUN Telegram message:\n" + msg)
        return

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print("[sync_and_alert] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set; skipping Telegram send.")
        print(msg)
        return

    send_telegram(bot_token, chat_id, msg)
    print("[sync_and_alert] Sent Telegram alert successfully.")


if __name__ == "__main__":
    main()
