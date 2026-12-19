# Find Career (`find-career`) — Architecture Map (`ARCHITECTURE_MAP.md`)

```text
find-career/
├── GEMINI.md                     # Core Operating Contract (IMOH-powered)
├── CLAUDE.md                     # Claude Code entrypoint
├── AGENTS.md                     # Universal agent entrypoint
├── MEMORY.md                     # Persistent project memory & roadmap
├── ARCHITECTURE_MAP.md           # Directory map (this file)
├── version.json                  # Canonical SemVer & versionCode
├── .gitignore                    # Protects .env, data/, DBs, caches
├── .github/workflows/ci.yml      # GitHub Actions CI (Secrets, SemVer, Compile, Tests)
├── .agents/rules/                # IMOH + repo-specific rules
├── functions/                    # Cloudflare Pages Functions & D1 middleware
│   ├── _middleware.js            # Auth gate & security headers for /api/*
│   └── api/
│       ├── auth/                 # login.js, logout.js, me.js, _crypto.js (PBKDF2)
│       └── cv/search.js          # CV extraction & established job matching
└── scripts/
    ├── check_secrets.py          # Rule 13 hardcoded secret scanner
    ├── check_version.py          # Rule 9 SemVer bump check
    ├── cv_matcher.py             # Python CV parser & scorer
    ├── local_server.py           # Local authenticated dev server (SQLite + jobs.json)
    ├── seed_user.py              # Local SQLite + D1 SQL user seeder
    └── run_ci_checks.py          # Unified pre-commit (--fast) & CI runner
```
