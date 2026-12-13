"""Merge Skill 1 (Israel Hybrid/On-site) and Skill 2 (Worldwide Remote) outputs into data/jobs.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


def load_jobs(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("jobs", [])


def main() -> None:
    il_jobs = load_jobs(DATA_DIR / "israel_hybrid_jobs.json")
    rem_jobs = load_jobs(DATA_DIR / "remote_worldwide_jobs.json")
    vc_jobs = load_jobs(DATA_DIR / "vc_boards_jobs.json")

    merged: list[dict] = []
    seen_urls: set[str] = set()
    for job in il_jobs + rem_jobs + vc_jobs:
        url = job.get("url", "")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        merged.append(job)

    out = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "totalCount": len(merged),
        "israelCount": sum(1 for j in merged if j.get("region") in {"Center", "North"}),
        "remoteCount": sum(1 for j in merged if j.get("region") == "Remote Worldwide"),
        "jobs": merged,
    }
    out_path = DATA_DIR / "jobs.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[build_jobs_data] Merged {len(merged)} verified jobs (Israel: {out['israelCount']}, Remote: {out['remoteCount']}) -> {out_path}")


if __name__ == "__main__":
    main()
