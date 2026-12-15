"""Merge Skill 1 (Israel Hybrid/On-site) and Skill 2 (Worldwide Remote) outputs into data/jobs.json."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from score_jobs import score_jobs_list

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

    scored = score_jobs_list(merged)

    out = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "totalCount": len(scored),
        "israelCount": sum(1 for j in scored if j.get("region") in {"Center", "North"}),
        "remoteCount": sum(1 for j in scored if j.get("region") == "Remote Worldwide"),
        "highCount": sum(1 for j in scored if j.get("matchTier") == "HIGH"),
        "mediumCount": sum(1 for j in scored if j.get("matchTier") == "MEDIUM"),
        "lowCount": sum(1 for j in scored if j.get("matchTier") == "LOW"),
        "jobs": scored,
    }
    out_path = DATA_DIR / "jobs.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[build_jobs_data] Merged & scored {len(scored)} verified jobs "
        f"(HIGH: {out['highCount']}, MED: {out['mediumCount']}, LOW: {out['lowCount']}) -> {out_path}"
    )


if __name__ == "__main__":
    main()
