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
└── scripts/
    ├── check_secrets.py          # Rule 13 hardcoded secret scanner
    ├── check_version.py          # Rule 9 SemVer bump check
    └── run_ci_checks.py          # Unified pre-commit (--fast) & CI runner
```
