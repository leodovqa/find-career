#!/usr/bin/env python3
"""
scripts/check_secrets.py

Pre-commit & CI security scanner for IMOH (It's My Omni Hub) — Rule 13: "Zero Hardcoded Secrets & Credentials".
Recursively scans all tracked and untracked non-ignored files for accidental API keys, OAuth tokens,
Telegram bot tokens, private keys, service account JSONs, GitHub PATs, and cloud credentials.
"""

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

IGNORED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".svg",
    ".mp3", ".mp4", ".wav", ".srt", ".zip", ".tar", ".gz", ".pdf",
    ".woff", ".woff2", ".ttf", ".eot", ".pyc", ".pyd", ".db", ".sqlite", ".sqlite3",
}

IGNORED_PATHS = (
    "data/",
    "venv/",
    ".venv/",
    "__pycache__/",
    ".git/",
    "scripts/check_secrets.py",
)

SECRET_PATTERNS = [
    {
        "name": "Private Cryptographic Key",
        "regex": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----", re.I),
        "severity": "CRITICAL",
    },
    {
        "name": "Shopify Live Admin Access Token (shpat_)",
        "regex": re.compile(r"\bshpat_[a-fA-F0-9]{32}\b"),
        "severity": "CRITICAL",
    },
    {
        "name": "GitHub Personal Access Token",
        "regex": re.compile(r"\b(?:ghp_[a-zA-Z0-9]{36}|github_pat_[a-zA-Z0-9_]{82})\b"),
        "severity": "CRITICAL",
    },
    {
        "name": "Google / Gemini Live API Key (AIza...)",
        "regex": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
        "severity": "CRITICAL",
    },
    {
        "name": "OpenAI / Anthropic / Stripe Live Secret Key",
        "regex": re.compile(r"\b(?:sk_live_[0-9a-zA-Z]{24,}|sk-ant-[a-zA-Z0-9_-]{32,}|sk-[a-zA-Z0-9]{32,})\b"),
        "severity": "CRITICAL",
    },
    {
        "name": "AWS Access Key ID",
        "regex": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "severity": "HIGH",
    },
    {
        "name": "Telegram Bot Token",
        "regex": re.compile(r"\b[0-9]{9,10}:[a-zA-Z0-9_-]{35}\b"),
        "severity": "HIGH",
    },
    {
        "name": "Slack Bot / User Token",
        "regex": re.compile(r"\bxox[baprs]-[0-9]{10,13}-[0-9]{10,13}[a-zA-Z0-9-]*\b"),
        "severity": "HIGH",
    },
    {
        "name": "Hardcoded Credential Assignment in Code",
        "regex": re.compile(
            r"(?:TELEGRAM_BOT_TOKEN|GEMINI_API_KEY|OPENAI_API_KEY|ANTHROPIC_API_KEY|OMNIROUTE_API_KEY)\s*=\s*['\"](?!your_|placeholder|omniroute-local)([a-zA-Z0-9_\-:]{20,})['\"]"
        ),
        "severity": "CRITICAL",
        "exclude_files": {".env.example", "GEMINI.md", "MEMORY.md"},
    },
]


def get_candidate_files() -> list[str]:
    try:
        tracked = subprocess.check_output(
            ["git", "ls-files"], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
        ).splitlines()
        untracked = subprocess.check_output(
            ["git", "ls-files", "--others", "--exclude-standard"], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
        ).splitlines()
        return sorted({f.strip() for f in (tracked + untracked) if f.strip()})
    except Exception:
        return [
            str(p.relative_to(REPO_ROOT)).replace("\\", "/")
            for p in REPO_ROOT.rglob("*")
            if p.is_file()
        ]


def should_skip(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    if norm == ".env" or norm.endswith("/.env"):
        return True
    if any(norm.startswith(ig) or f"/{ig}" in norm for ig in IGNORED_PATHS):
        return True
    if Path(norm).suffix.lower() in IGNORED_EXTENSIONS:
        return True
    return False


def scan_file(rel_path: str) -> list[dict]:
    full_path = REPO_ROOT / rel_path
    if not full_path.exists() or not full_path.is_file():
        return []
    try:
        content = full_path.read_text(encoding="utf-8")
    except Exception:
        return []

    findings = []
    norm = rel_path.replace("\\", "/")

    if norm.endswith(".json") and '"service_account"' in content and '"private_key"' in content:
        findings.append({
            "file": norm,
            "line": 1,
            "name": "GCP / Firebase Service Account Key JSON",
            "severity": "CRITICAL",
            "snippet": "Contains service_account private_key",
        })

    lines = content.splitlines()
    for pat in SECRET_PATTERNS:
        exclude_set = pat.get("exclude_files", set())
        if Path(norm).name in exclude_set:
            continue
        regex = pat["regex"]
        for idx, line in enumerate(lines, 1):
            if regex.search(line):
                findings.append({
                    "file": norm,
                    "line": idx,
                    "name": pat["name"],
                    "severity": pat["severity"],
                    "snippet": line.strip()[:100],
                })
    return findings


def main() -> int:
    print("[Security Scan] Scanning IMOH repository for hardcoded secrets & API credentials...")
    files = get_candidate_files()
    all_findings = []
    scanned = 0

    for rel in files:
        if should_skip(rel):
            continue
        scanned += 1
        all_findings.extend(scan_file(rel))

    print(f"[Security Scan] Scanned {scanned} tracked/candidate files.")

    if all_findings:
        print("\n" + "=" * 72, file=sys.stderr)
        print("CRITICAL SECURITY VIOLATION: HARDCODED SECRETS DETECTED!", file=sys.stderr)
        print("=" * 72, file=sys.stderr)
        for f in all_findings:
            print(f"- [{f['severity']}] {f['name']} in {f['file']}:{f['line']}", file=sys.stderr)
            print(f"  Snippet: {f['snippet']}", file=sys.stderr)
        print("\nRemediation:", file=sys.stderr)
        print("1. Remove hardcoded secrets from tracked files immediately.", file=sys.stderr)
        print("2. Store credentials exclusively in `D:/IMOH/.env` or `D:/IMOH/data/` (gitignored).", file=sys.stderr)
        print("=" * 72 + "\n", file=sys.stderr)
        return 1

    print("[Security Scan] PASSED: Zero hardcoded secrets or exposed API tokens detected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
