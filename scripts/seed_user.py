#!/usr/bin/env python3
"""
Seed an eligible user into the local SQLite auth DB (data/local_auth.db)
and optionally emit a gitignored SQL file (data/seed_user.sql) for Cloudflare D1 prod.

Password hashing uses PBKDF2-HMAC-SHA256 (100,000 iterations, 16-byte random salt),
matching the Cloudflare Workers Web Crypto verifier in functions/api/auth/_crypto.js.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schema.sql"
LOCAL_DB_PATH = ROOT / "data" / "local_auth.db"
D1_SQL_PATH = ROOT / "data" / "seed_user.sql"

PBKDF2_ITERATIONS = 100_000


def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    salt_b64 = base64.b64encode(salt).decode("ascii")
    dk_b64 = base64.b64encode(dk).decode("ascii")
    return f"pbkdf2_sha256${iterations}${salt_b64}${dk_b64}"


def ensure_local_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()
    return conn


def _sql_escape(val: str) -> str:
    return val.replace("'", "''")


def seed_user(
    username: str,
    password: str,
    role: str = "admin",
    telegram_chat_id: str | None = None,
    write_d1_sql: bool = True,
) -> None:
    clean_user = username.strip().lower()
    if not clean_user or len(clean_user) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    pw_hash = hash_password(password)
    user_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    tg_chat = (telegram_chat_id or "").strip() or None
    # Existing/default Telegram setting is scoped ONLY to leotest unless explicitly provided for a new user
    tg_enabled = 1 if (tg_chat or clean_user == "leotest") else 0

    conn = ensure_local_db(LOCAL_DB_PATH)
    try:
        # Ensure columns exist if upgrading an older local_auth.db
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "telegram_chat_id" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN telegram_chat_id TEXT")
        if "telegram_enabled" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN telegram_enabled INTEGER NOT NULL DEFAULT 0")

        conn.execute(
            """
            INSERT INTO users (id, username, password_hash, role, is_active, telegram_chat_id, telegram_enabled, failed_attempts, created_at)
            VALUES (?, ?, ?, ?, 1, ?, ?, 0, ?)
            ON CONFLICT(username) DO UPDATE SET
              password_hash = excluded.password_hash,
              role = excluded.role,
              is_active = 1,
              telegram_chat_id = COALESCE(excluded.telegram_chat_id, users.telegram_chat_id),
              telegram_enabled = CASE WHEN excluded.telegram_enabled = 1 THEN 1 ELSE users.telegram_enabled END,
              failed_attempts = 0,
              locked_until = NULL
            """,
            (user_id, clean_user, pw_hash, role, tg_chat, tg_enabled, now),
        )
        conn.commit()
        row = conn.execute("SELECT id, username, role, is_active, telegram_enabled FROM users WHERE username = ?", (clean_user,)).fetchone()
        print(f"[local_db] Seeded user '{row[1]}' (id={row[0]}, role={row[2]}, active={row[3]}, telegram_enabled={row[4]}) -> {LOCAL_DB_PATH}")
        if not row[4]:
            print(f"[NOTICE] New user '{clean_user}' has NO Telegram chat ID configured. Pass --telegram-chat-id <id> to enable Telegram alerts for this user.")
    finally:
        conn.close()

    if write_d1_sql:
        tg_sql = f"'{_sql_escape(tg_chat)}'" if tg_chat else "NULL"
        sql = (
            f"INSERT INTO users (id, username, password_hash, role, is_active, telegram_chat_id, telegram_enabled, failed_attempts, created_at)\n"
            f"VALUES ('{_sql_escape(user_id)}', '{_sql_escape(clean_user)}', '{_sql_escape(pw_hash)}', "
            f"'{_sql_escape(role)}', 1, {tg_sql}, {tg_enabled}, 0, '{_sql_escape(now)}')\n"
            f"ON CONFLICT(username) DO UPDATE SET\n"
            f"  password_hash = excluded.password_hash,\n"
            f"  role = excluded.role,\n"
            f"  is_active = 1,\n"
            f"  telegram_chat_id = COALESCE(excluded.telegram_chat_id, users.telegram_chat_id),\n"
            f"  telegram_enabled = CASE WHEN excluded.telegram_enabled = 1 THEN 1 ELSE users.telegram_enabled END,\n"
            f"  failed_attempts = 0,\n"
            f"  locked_until = NULL;\n"
        )
        D1_SQL_PATH.write_text(sql, encoding="utf-8")
        print(f"[d1_sql] Wrote prod D1 seed SQL -> {D1_SQL_PATH}")
        print("         Apply to prod D1 with:")
        print("           npx wrangler d1 execute find-career-db --remote --file=schema.sql")
        print("           npx wrangler d1 execute find-career-db --remote --file=data/seed_user.sql")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed an eligible user for Find Career (local SQLite + D1 SQL).")
    parser.add_argument("--username", required=True, help="Username to create or update")
    parser.add_argument("--password", default=os.environ.get("FC_SEED_PASSWORD", ""), help="User password (or set FC_SEED_PASSWORD)")
    parser.add_argument("--role", default="admin", help="User role (default: admin)")
    parser.add_argument("--telegram-chat-id", default="", help="Per-user Telegram chat ID (required for new users if Telegram alerts are desired)")
    parser.add_argument("--no-d1-sql", action="store_true", help="Skip writing data/seed_user.sql")
    args = parser.parse_args()

    password = args.password or getpass.getpass(f"Password for {args.username}: ")
    seed_user(
        args.username,
        password,
        role=args.role,
        telegram_chat_id=args.telegram_chat_id,
        write_d1_sql=not args.no_d1_sql,
    )


if __name__ == "__main__":
    main()
