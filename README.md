# find-career

Agent-powered QA, Automation, AI QA & Test Infra discovery hub with Cloudflare Pages + D1 persistence, Series A–C Funding Radar, and Telegram diff alerts.

## Architecture (Same Skills, Real DB, Real Alerts)

- **Skills & Fetchers** (`.agents/skills/*/scripts/` + `scripts/fetch_vc_boards.py` + `scripts/fetch_funding_radar.py`): Pure Python stdlib scripts scanning Comeet, Greenhouse, Lever, Ashby, Workable, Teamtailor, BambooHR, VC boards (TLV Partners, Insight Partners, BuiltIn Israel), and Series A–C funding news (CTech, Globes, TechCrunch, Geektime).
- **Cloudflare Pages + D1** (`functions/api/*` + `schema.sql` + `wrangler.toml`): Serves `index.html` and persists `jobs`, `funding_rounds`, and `user_actions` (`saved` / `applied`) in Cloudflare D1. Automatically falls back to `./data/*.json` + `localStorage` when served statically.
- **Automated Cron & Telegram Bot Alerts** (`.github/workflows/radar-cron.yml` + `scripts/sync_and_alert.py`): Runs the exact same Python skills every 6 hours, ingests into D1, and sends a Telegram DM directly from your bot whenever new jobs, new Series A–C rounds, or closed saved jobs are detected.

## Quick Setup: New Telegram Bot (DM) + Cloudflare D1

1. **Create your new Telegram Bot (no channel needed)**:
   - Message `@BotFather` on Telegram → `/newbot` → copy the `TELEGRAM_BOT_TOKEN`.
   - Open your new bot and send `/start` once so it can DM you.
   - Get your `TELEGRAM_CHAT_ID` from `https://api.telegram.org/bot<TOKEN>/getUpdates` (`message.chat.id`).
2. **Create Cloudflare D1 & Deploy Pages**:
   ```powershell
   npx wrangler d1 create find-career-db
   # Paste the returned database_id into wrangler.toml
   npx wrangler d1 execute find-career-db --remote --file=schema.sql
   npx wrangler pages deploy . --project-name=find-career
   ```
   In Cloudflare Pages → Settings → Environment variables, set `INGEST_SECRET` (any strong random string) and bind `DB` → `find-career-db`.
3. **Add GitHub Repository Secrets** (for `.github/workflows/radar-cron.yml`):
   - `CLOUDFLARE_INGEST_URL`: `https://<your-pages-domain>/api/ingest`
   - `INGEST_SECRET`: same secret as Cloudflare Pages
   - `TELEGRAM_BOT_TOKEN`: your new bot token
   - `TELEGRAM_CHAT_ID`: your Telegram user chat ID
   - `DASHBOARD_URL`: `https://<your-pages-domain>`
