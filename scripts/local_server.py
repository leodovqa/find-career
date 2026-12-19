#!/usr/bin/env python3
"""
Local full-stack dev server for Find Career:
- Serves static files (index.html, etc.)
- Implements /api/auth/* (login, logout, me) backed by data/local_auth.db (SQLite)
- Enforces session cookie authentication on all /api/* routes (except /api/auth/*)
- Implements /api/jobs, /api/funding, /api/action, and /api/cv/search using data/jobs.json + cv_matcher.py
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import mimetypes
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from cv_matcher import (
    extract_profile_from_cv_text,
    extract_text_from_docx_bytes,
    extract_text_from_pdf_bytes,
    score_job_against_cv,
)
from seed_user import LOCAL_DB_PATH, SCHEMA_PATH

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SESSION_COOKIE = "fc_session"
SESSION_TTL_SECONDS = 8 * 60 * 60
MAX_ATTEMPTS = 5
LOCK_MINUTES = 15


def _get_db() -> sqlite3.Connection:
    LOCAL_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(LOCAL_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return conn


def _verify_password(password: str, stored_hash: str) -> bool:
    parts = (stored_hash or "").split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = base64.b64decode(parts[2])
        expected = base64.b64decode(parts[3])
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=len(expected))
    return hmac.compare_digest(actual, expected)


def _sha256_hex(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _get_session_user(headers) -> dict | None:
    raw_cookie = headers.get("Cookie", "")
    if not raw_cookie:
        return None
    jar = cookies.SimpleCookie()
    try:
        jar.load(raw_cookie)
    except Exception:
        return None
    if SESSION_COOKIE not in jar:
        return None
    token = jar[SESSION_COOKIE].value
    if not token:
        return None
    token_hash = _sha256_hex(token)
    now_iso = datetime.now(timezone.utc).isoformat()
    conn = _get_db()
    try:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.role
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1
            LIMIT 1
            """,
            (token_hash, now_iso),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


class FindCareerHandler(BaseHTTPRequestHandler):
    server_version = "FindCareerLocal/1.0"

    def _send_json(self, payload: dict, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(min(length, 5 * 1024 * 1024))
        return json.loads(raw.decode("utf-8")) if raw else {}

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/auth/me":
            user = _get_session_user(self.headers)
            if not user:
                self._send_json({"authenticated": False}, status=401)
                return
            self._send_json({"authenticated": True, "user": user})
            return

        if path.startswith("/api/"):
            user = _get_session_user(self.headers)
            if not user:
                self._send_json({"error": "Authentication required"}, status=401)
                return

            if path == "/api/cv/profile":
                conn = _get_db()
                try:
                    row = conn.execute(
                        "SELECT name, roles_json, skills_json, knowledge_json, seniority, work_models_json, raw_text, updated_at FROM cv_profiles WHERE user_id = ?",
                        (user["id"],),
                    ).fetchone()
                    if not row:
                        self._send_json({"ok": True, "profile": None})
                        return
                    self._send_json({
                        "ok": True,
                        "profile": {
                            "name": row["name"],
                            "roles": json.loads(row["roles_json"] or "[]"),
                            "skills": json.loads(row["skills_json"] or "[]"),
                            "knowledge": json.loads(row["knowledge_json"] or "[]"),
                            "seniority": row["seniority"],
                            "workModels": json.loads(row["work_models_json"] or "[]"),
                            "rawText": row["raw_text"] or "",
                            "updatedAt": row["updated_at"],
                        },
                    })
                finally:
                    conn.close()
                return

            if path == "/api/jobs":
                jobs_path = DATA_DIR / "jobs.json"
                data = json.loads(jobs_path.read_text(encoding="utf-8"))
                conn = _get_db()
                try:
                    actions = {
                        r["job_id"]: (bool(r["saved"]), bool(r["applied"]))
                        for r in conn.execute("SELECT job_id, saved, applied FROM user_actions").fetchall()
                    }
                    cv_row = conn.execute(
                        "SELECT roles_json, skills_json, knowledge_json, seniority FROM cv_profiles WHERE user_id = ?",
                        (user["id"],),
                    ).fetchone()
                finally:
                    conn.close()
                cv_profile = (
                    {
                        "roles": json.loads(cv_row["roles_json"] or "[]"),
                        "skills": json.loads(cv_row["skills_json"] or "[]"),
                        "knowledge": json.loads(cv_row["knowledge_json"] or "[]"),
                        "seniority": cv_row["seniority"] or "Senior",
                    }
                    if cv_row
                    else None
                )
                for j in data.get("jobs", []):
                    saved, applied = actions.get(j.get("id"), (False, False))
                    j["saved"] = saved
                    j["applied"] = applied
                    if cv_profile:
                        cv_scored = score_job_against_cv(j, cv_profile)
                        j["cvMatchScore"] = cv_scored["cvMatchScore"]
                        j["cvMatchTier"] = cv_scored["cvMatchTier"]
                        j["cvMatchedSkills"] = cv_scored["matchedSkills"]
                        j["cvMatchedKnowledge"] = cv_scored["matchedKnowledge"]
                        j["cvFitSummary"] = cv_scored["cvFitSummary"]
                data["hasCvProfile"] = bool(cv_profile)
                data["source"] = "local-sqlite"
                self._send_json(data)
                return

            if path == "/api/funding":
                f_path = DATA_DIR / "funding_radar.json"
                if f_path.exists():
                    self._send_json(json.loads(f_path.read_text(encoding="utf-8")))
                else:
                    self._send_json({"rounds": []})
                return

            self._send_json({"error": "Not found"}, status=404)
            return

        # Static file serving (never serve .db or .sql files)
        rel = "index.html" if path == "/" else path.lstrip("/")
        target = (ROOT / rel).resolve()
        if not str(target).startswith(str(ROOT)) or target.suffix in {".db", ".sql", ".py", ".toml"} or not target.is_file():
            self.send_error(404, "Not Found")
            return

        ctype, _ = mimetypes.guess_type(str(target))
        content = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/auth/login":
            try:
                body = self._read_json()
            except Exception:
                self._send_json({"error": "Invalid JSON payload"}, status=400)
                return
            username = str(body.get("username", "")).strip().lower()
            password = str(body.get("password", ""))
            if not username or not password:
                self._send_json({"error": "Username and password are required"}, status=400)
                return

            now = datetime.now(timezone.utc)
            now_iso = now.isoformat()
            ip_hash = _sha256_hex(self.client_address[0])
            conn = _get_db()
            try:
                for key in (f"ip:{ip_hash}", f"user:{username}"):
                    rl = conn.execute("SELECT attempts, locked_until FROM auth_rate_limits WHERE key = ?", (key,)).fetchone()
                    if rl and rl["locked_until"] and rl["locked_until"] > now_iso:
                        self._send_json({"error": "Too many failed login attempts. Try again in 15 minutes."}, status=429)
                        return

                user = conn.execute(
                    "SELECT id, username, password_hash, role, is_active FROM users WHERE username = ? LIMIT 1",
                    (username,),
                ).fetchone()

                if not user or not user["is_active"] or not _verify_password(password, user["password_hash"]):
                    for key in (f"ip:{ip_hash}", f"user:{username}"):
                        rl = conn.execute("SELECT attempts FROM auth_rate_limits WHERE key = ?", (key,)).fetchone()
                        attempts = (rl["attempts"] if rl else 0) + 1
                        locked_until = (now + timedelta(minutes=LOCK_MINUTES)).isoformat() if attempts >= MAX_ATTEMPTS else None
                        conn.execute(
                            """
                            INSERT INTO auth_rate_limits (key, attempts, window_start, locked_until)
                            VALUES (?, ?, ?, ?)
                            ON CONFLICT(key) DO UPDATE SET attempts = excluded.attempts, locked_until = excluded.locked_until
                            """,
                            (key, attempts, now_iso, locked_until),
                        )
                    conn.commit()
                    self._send_json({"error": "Invalid username or password"}, status=401)
                    return

                conn.execute("DELETE FROM auth_rate_limits WHERE key IN (?, ?)", (f"ip:{ip_hash}", f"user:{username}"))
                conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_iso,))
                token = secrets.token_urlsafe(32)
                token_hash = _sha256_hex(token)
                expires_at = (now + timedelta(seconds=SESSION_TTL_SECONDS)).isoformat()
                conn.execute(
                    "INSERT INTO sessions (token_hash, user_id, expires_at, ip_hash, user_agent, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (token_hash, user["id"], expires_at, ip_hash, self.headers.get("User-Agent", "")[:200], now_iso),
                )
                conn.execute("UPDATE users SET last_login_at = ?, failed_attempts = 0 WHERE id = ?", (now_iso, user["id"]))
                conn.commit()

                cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_TTL_SECONDS}"
                self._send_json(
                    {"ok": True, "user": {"id": user["id"], "username": user["username"], "role": user["role"]}},
                    extra_headers={"Set-Cookie": cookie},
                )
            finally:
                conn.close()
            return

        if path == "/api/auth/logout":
            raw_cookie = self.headers.get("Cookie", "")
            jar = cookies.SimpleCookie()
            try:
                jar.load(raw_cookie)
                if SESSION_COOKIE in jar:
                    conn = _get_db()
                    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_sha256_hex(jar[SESSION_COOKIE].value),))
                    conn.commit()
                    conn.close()
            except Exception:
                pass
            cookie = f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
            self._send_json({"ok": True}, extra_headers={"Set-Cookie": cookie})
            return

        user = _get_session_user(self.headers)
        if not user:
            self._send_json({"error": "Authentication required"}, status=401)
            return

        if path == "/api/action":
            body = self._read_json()
            job_id = str(body.get("jobId", "")).strip()
            if not job_id:
                self._send_json({"error": "jobId required"}, status=400)
                return
            saved = 1 if body.get("saved") else 0
            applied = 1 if body.get("applied") else 0
            now_iso = datetime.now(timezone.utc).isoformat()
            conn = _get_db()
            try:
                conn.execute(
                    """
                    INSERT INTO user_actions (job_id, saved, applied, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(job_id) DO UPDATE SET saved = excluded.saved, applied = excluded.applied, updated_at = excluded.updated_at
                    """,
                    (job_id, saved, applied, now_iso),
                )
                conn.commit()
            finally:
                conn.close()
            self._send_json({"ok": True, "jobId": job_id, "saved": bool(saved), "applied": bool(applied)})
            return

        if path == "/api/cv/profile":
            body = self._read_json()
            now_iso = datetime.now(timezone.utc).isoformat()
            conn = _get_db()
            try:
                conn.execute(
                    """
                    INSERT INTO cv_profiles (user_id, name, roles_json, skills_json, knowledge_json, seniority, work_models_json, raw_text, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                      name = excluded.name,
                      roles_json = excluded.roles_json,
                      skills_json = excluded.skills_json,
                      knowledge_json = excluded.knowledge_json,
                      seniority = excluded.seniority,
                      work_models_json = excluded.work_models_json,
                      raw_text = excluded.raw_text,
                      updated_at = excluded.updated_at
                    """,
                    (
                        user["id"],
                        str(body.get("name", "Primary CV"))[:120],
                        json.dumps(body.get("roles") or []),
                        json.dumps(body.get("skills") or []),
                        json.dumps(body.get("knowledge") or []),
                        str(body.get("seniority") or "Senior"),
                        json.dumps(body.get("workModels") or []),
                        str(body.get("rawText") or "")[:120000],
                        now_iso,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
            self._send_json({"ok": True, "updatedAt": now_iso})
            return

        if path == "/api/cv/search":
            body = self._read_json()
            cv_text = str(body.get("cvText", "")).strip()
            file_b64 = str(body.get("fileBase64", "")).strip()
            file_name = str(body.get("fileName", "")).strip()
            file_name_lower = file_name.lower()

            if file_b64:
                raw_bytes = base64.b64decode(file_b64)
                if file_name_lower.endswith(".docx"):
                    cv_text = extract_text_from_docx_bytes(raw_bytes)
                elif file_name_lower.endswith(".pdf"):
                    cv_text = extract_text_from_pdf_bytes(raw_bytes)
                else:
                    cv_text = raw_bytes.decode("utf-8", errors="ignore")

            extracted = extract_profile_from_cv_text(cv_text) if cv_text else {"roles": [], "skills": [], "knowledge": [], "seniority": "Senior", "workModels": [], "charCount": 0}
            if isinstance(body.get("roles"), list) and body["roles"]:
                extracted["roles"] = [str(r).strip() for r in body["roles"] if str(r).strip()]
            if isinstance(body.get("skills"), list) and body["skills"]:
                extracted["skills"] = [str(s).strip() for s in body["skills"] if str(s).strip()]
            if isinstance(body.get("knowledge"), list) and body["knowledge"]:
                extracted["knowledge"] = [str(k).strip() for k in body["knowledge"] if str(k).strip()]
            if body.get("seniority"):
                extracted["seniority"] = str(body["seniority"]).strip()

            jobs_data = json.loads((DATA_DIR / "jobs.json").read_text(encoding="utf-8"))
            now_iso = datetime.now(timezone.utc).isoformat()
            conn = _get_db()
            try:
                actions = {
                    r["job_id"]: (bool(r["saved"]), bool(r["applied"]))
                    for r in conn.execute("SELECT job_id, saved, applied FROM user_actions").fetchall()
                }
                if body.get("saveDataset", True) and (extracted["skills"] or extracted["roles"]):
                    conn.execute(
                        """
                        INSERT INTO cv_profiles (user_id, name, roles_json, skills_json, knowledge_json, seniority, work_models_json, raw_text, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(user_id) DO UPDATE SET
                          name = excluded.name,
                          roles_json = excluded.roles_json,
                          skills_json = excluded.skills_json,
                          knowledge_json = excluded.knowledge_json,
                          seniority = excluded.seniority,
                          work_models_json = excluded.work_models_json,
                          raw_text = CASE WHEN length(excluded.raw_text) > 0 THEN excluded.raw_text ELSE cv_profiles.raw_text END,
                          updated_at = excluded.updated_at
                        """,
                        (
                            user["id"],
                            file_name or "Primary CV",
                            json.dumps(extracted["roles"]),
                            json.dumps(extracted["skills"]),
                            json.dumps(extracted.get("knowledge", [])),
                            extracted["seniority"],
                            json.dumps(extracted.get("workModels", [])),
                            cv_text[:120000],
                            now_iso,
                        ),
                    )
                    conn.commit()
            finally:
                conn.close()

            scored = []
            for j in jobs_data.get("jobs", []):
                saved, applied = actions.get(j.get("id"), (False, False))
                j_copy = {**j, "saved": saved, "applied": applied}
                scored.append(score_job_against_cv(j_copy, extracted))
            scored.sort(key=lambda x: (-x["matchScore"], x.get("company", "")))

            self._send_json({
                "ok": True,
                "source": "local-cv-flow",
                "extractedText": cv_text[:120000],
                "extracted": extracted,
                "savedAt": now_iso,
                "totalCount": len(scored),
                "highCount": sum(1 for j in scored if j["matchTier"] == "HIGH"),
                "mediumCount": sum(1 for j in scored if j["matchTier"] == "MEDIUM"),
                "lowCount": sum(1 for j in scored if j["matchTier"] == "LOW"),
                "jobs": scored,
            })
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/cv/profile":
            self._send_json({"error": "Not found"}, status=404)
            return
        user = _get_session_user(self.headers)
        if not user:
            self._send_json({"error": "Authentication required"}, status=401)
            return
        conn = _get_db()
        try:
            conn.execute("DELETE FROM cv_profiles WHERE user_id = ?", (user["id"],))
            conn.commit()
        finally:
            conn.close()
        self._send_json({"ok": True, "cleared": True})


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local Find Career authenticated dev server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8791)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), FindCareerHandler)
    print(f"[local_server] Serving Find Career on http://{args.host}:{args.port} (DB: {LOCAL_DB_PATH})")
    server.serve_forever()


if __name__ == "__main__":
    main()
