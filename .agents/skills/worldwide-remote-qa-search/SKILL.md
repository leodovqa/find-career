---
name: worldwide-remote-qa-search
description: Search and verify live, non-junior QA, QA Automation, AI QA, and QA/Automation Infrastructure jobs that are Fully Remote and open Worldwide, EMEA, or Israel-compatible.
---

# Worldwide / Israel-Eligible Remote QA Search (`worldwide-remote-qa-search`)

Use this skill to discover, verify, and update **100% real, currently active** QA, Automation, AI QA, and Test/Automation Infrastructure openings that are **Fully Remote** and open to **candidates living in Israel** (Worldwide, Global, EMEA, Anywhere, or Remote - Israel).

## Strict Rules
1. **Remote Eligibility (Israel-Compatible ONLY)**:
   - **Include**: `Remote (Worldwide)`, `Remote (Global)`, `Remote (EMEA)`, `Remote (Israel)`, `Remote (Anywhere)`, or fully distributed companies that hire internationally across EMEA/Israel timezones.
   - **Strictly Exclude**: US-only (`Remote - US`, `United States only`, `must be authorized to work in the US`), Canada-only, UK-only, APAC-only, LatAm-only, or EU-work-permit-only unless Israel/EMEA/Global is explicitly supported.
2. **Target Roles**:
   - QA Engineer, QA Automation Engineer, SDET, AI QA Engineer, AI Automation Engineer, LLM Evaluation / Quality Engineer, QA Infrastructure, Automation Infrastructure, Test Infrastructure, Reliability/Quality Engineering.
   - **Lead / Tech Lead / Manager roles**: Include them so the dashboard can filter them, but tag `isLead: true` (and `level: "Lead"`).
3. **Experience Level**:
   - **Exclude Junior / Intern / Student / Entry-level** roles.
4. **100% Real & Verified**:
   - Every job MUST come from a live ATS response (Greenhouse, Lever, Ashby, Comeet, Remotive/WorkingNomads/WeWorkRemotely with verified direct apply URLs).
   - Every application URL MUST return HTTP 200 and point directly to the live posting where a CV can be submitted.

## Execution Workflow
1. Run the live remote ATS fetcher:
   ```powershell
   python .agents/skills/worldwide-remote-qa-search/scripts/fetch_remote_worldwide_qa.py --out data/remote_worldwide_jobs.json
   ```
2. Expand the remote-first company list in `scripts/fetch_remote_worldwide_qa.py` as new distributed companies are discovered.
3. Merge with `data/israel_hybrid_jobs.json` into `data/jobs.json` via `python scripts/build_jobs_data.py`.
