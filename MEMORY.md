# Find Career (`find-career`) — Persistent Project Memory & Roadmap (`MEMORY.md`)

> Single source of truth for completed milestones, pending work, and future upgrades.

## 1. Completed Milestones
- [x] **IMOH Framework Bootstrap (`v0.1.0`)**: Wired `find-career` to `D:\IMOH` rules, CI/secret/SemVer checks, and GitHub Actions.
- [x] **Auth Gate & CV Upload Job Search (`v0.3.0`)**: Added high-security PBKDF2-SHA256 + `HttpOnly; SameSite=Strict` session login gate (`users`, `sessions`, `auth_rate_limits` in D1 + local SQLite), `scripts/seed_user.py`, `scripts/local_server.py`, and CV Upload & Match workspace (`POST /api/cv/search` + `scripts/cv_matcher.py`).
- [x] **Prod Cloudflare PDF/DOCX CV Extraction (`v0.3.1`)**: Added native `DecompressionStream` PDF/DOCX extraction to both `index.html` and `functions/api/cv/search.js` so PDF uploads work on Cloudflare Pages prod as well as locally.

## 2. Pending & Roadmap
- [ ] Find Career repository powered by IMOH.
