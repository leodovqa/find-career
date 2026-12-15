-- Cloudflare D1 schema for Find Career (QA, Automation & AI QA Hub)

CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  company TEXT NOT NULL,
  title TEXT NOT NULL,
  track TEXT NOT NULL,
  level TEXT NOT NULL,
  is_lead INTEGER NOT NULL DEFAULT 0,
  work_model TEXT NOT NULL,
  region TEXT NOT NULL,
  location TEXT NOT NULL,
  ats TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  linkedin_verify_url TEXT,
  tags_json TEXT NOT NULL DEFAULT '[]',
  summary TEXT NOT NULL DEFAULT '',
  updated_at TEXT,
  skill_source TEXT,
  match_score INTEGER NOT NULL DEFAULT 0,
  match_tier TEXT NOT NULL DEFAULT 'MEDIUM',
  match_reasons_json TEXT NOT NULL DEFAULT '[]',
  red_flags_json TEXT NOT NULL DEFAULT '[]',
  fit_summary TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',
  first_seen_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_region ON jobs(region);

CREATE TABLE IF NOT EXISTS funding_rounds (
  id TEXT PRIMARY KEY,
  company TEXT NOT NULL,
  round TEXT NOT NULL,
  amount TEXT,
  source TEXT NOT NULL,
  title TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  published_at TEXT NOT NULL,
  linkedin_qa_people_url TEXT,
  linkedin_company_url TEXT,
  linkedin_jobs_url TEXT,
  first_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_actions (
  job_id TEXT PRIMARY KEY,
  saved INTEGER NOT NULL DEFAULT 0,
  applied INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
