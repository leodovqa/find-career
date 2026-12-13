---
name: israel-hybrid-qa-search
description: Search and verify live, non-junior QA, QA Automation, AI QA, and QA/Automation Infrastructure jobs in Israel (Center & North only, Hybrid and On-site) directly from live ATS boards.
---

# Israel Hybrid & On-Site QA Search (`israel-hybrid-qa-search`)

Use this skill to discover, verify, and update **100% real, currently active** QA, Automation, AI QA, and Test/Automation Infrastructure openings in **Israel (Center & North ONLY)**.

## Strict Rules
1. **Geography (Israel Center & North ONLY)**:
   - **Include Center**: Tel Aviv, Herzliya, Ra'anana, Petah Tikva, Ramat Gan, Givatayim, Bnei Brak, Modi'in, Netanya, Kfar Saba, Hod HaSharon, Rishon LeZion, Rehovot, Ness Ziona, Yehud, Or Yehuda, Rosh HaAyin, Holon, Bat Yam, Lod, Airport City.
   - **Include North**: Haifa, Yokne'am, Caesarea, Tirat Carmel, Nesher, Migdal HaEmek, Carmiel, Nazareth, Acre, Kiryat Ata, Kiryat Bialik, Kiryat Motzkin, Ma'alot.
   - **Strictly Exclude South**: Beer Sheva, Ashdod, Ashkelon, Kiryat Gat, Sderot, Eilat, Dimona, Omer, Arad, Rahat, Netivot, Ofakim.
2. **Work Model**:
   - Include **Hybrid** AND **On-site** listings in Israel Center/North (many Israeli companies list "On-site" or just the city name on ATS boards even when they offer a hybrid schedule). Mark whether the ATS explicitly says Hybrid or lists On-site/City.
3. **Target Roles**:
   - QA Engineer, QA Automation Engineer, SDET, AI QA Engineer, AI Automation Engineer, LLM Evaluation / Quality Engineer, QA Infrastructure, Automation Infrastructure, Test Infrastructure, Verification/System QA.
   - **Lead / Tech Lead / Manager roles**: Include them so the dashboard can filter them, but tag `isLead: true` (and `level: "Lead"`).
4. **Experience Level**:
   - **Exclude Junior / Intern / Student / Entry-level** roles (`junior`, `intern`, `student`, `entry level`, `0-1 years`).
5. **100% Real & Verified**:
   - Every job MUST come from a live ATS response (Comeet, Greenhouse, Lever, Ashby, SmartRecruiters, Workable) or verified company career page.
   - Every application URL MUST return HTTP 200 and point directly to the live posting where a CV can be submitted.

## Execution Workflow
1. Run the live ATS fetcher:
   ```powershell
   python .agents/skills/israel-hybrid-qa-search/scripts/fetch_israel_hybrid_qa.py --out data/israel_hybrid_jobs.json
   ```
2. Expand the company slug list in `scripts/fetch_israel_hybrid_qa.py` whenever new Israeli tech companies are discovered via `search_web` (`site:comeet.com/jobs`, `site:job-boards.greenhouse.io`, `site:jobs.lever.co`, `site:jobs.ashbyhq.com`).
3. Merge `data/israel_hybrid_jobs.json` with `data/remote_worldwide_jobs.json` into `data/jobs.json` (or run `python scripts/build_jobs_data.py`).
