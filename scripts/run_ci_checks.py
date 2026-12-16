#!/usr/bin/env python3
"""
scripts/run_ci_checks.py — Find Career CI & Pre-PR Quality/Security Gate.

Relevant checks for this repository (Python scrapers/scorers + static index.html + Cloudflare Pages Functions):
  1. Version Check: validates version.json SemVer format.
  2. JSON Config & Data Integrity: validates config/candidate_profile.json and data/*.json.
  3. Hardcoded Secrets Scan: scans repo files for exposed API keys, tokens, private keys, or .env leaks.
  4. Python Compile & Smoke Tests: py_compile on scripts/*.py + offline smoke test on score_jobs.py.
  5. Frontend & Functions Check: balanced HTML tags, node --check on inline <script> & functions/api/*.js,
     and Dark/Light theme CSS variable parity in index.html.
"""

from __future__ import annotations

import json
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

IGNORE_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Google/Gemini API key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("OpenAI/Anthropic-style secret key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("GitHub PAT", re.compile(r"\b(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{30,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}\b")),
]

SCAN_EXTENSIONS = {
    ".py", ".js", ".mjs", ".html", ".css", ".yml", ".yaml", ".json", ".sql", ".toml", ".sh", ".ps1"
}


def check_version() -> None:
    version_file = REPO_ROOT / "version.json"
    assert version_file.exists(), "version.json is missing"
    data = json.loads(version_file.read_text(encoding="utf-8"))
    ver = data.get("version", "")
    assert re.match(r"^\d+\.\d+\.\d+$", ver), f"Invalid SemVer in version.json: {ver!r}"
    print(f"[PASS] Version check: v{ver}")


def check_json_files() -> None:
    profile_path = REPO_ROOT / "config" / "candidate_profile.json"
    assert profile_path.exists(), "config/candidate_profile.json is missing"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    assert isinstance(profile, dict), "config/candidate_profile.json must be a JSON object"

    data_dir = REPO_ROOT / "data"
    json_files = sorted(data_dir.glob("*.json")) if data_dir.exists() else []
    assert json_files, "No JSON files found in data/"
    for jf in json_files:
        payload = json.loads(jf.read_text(encoding="utf-8"))
        assert isinstance(payload, (dict, list)), f"{jf.name} must be a JSON object or array"

    jobs_path = data_dir / "jobs.json"
    if jobs_path.exists():
        jobs_data = json.loads(jobs_path.read_text(encoding="utf-8"))
        jobs = jobs_data.get("jobs", []) if isinstance(jobs_data, dict) else jobs_data
        assert isinstance(jobs, list), "data/jobs.json 'jobs' must be a list"
        for idx, job in enumerate(jobs[:20]):
            for req in ("company", "title", "url"):
                assert job.get(req), f"data/jobs.json entry {idx} missing required field {req!r}"

    print(f"[PASS] JSON integrity: validated candidate_profile.json + {len(json_files)} data/*.json files")


def check_secrets() -> None:
    env_file = REPO_ROOT / ".env"
    assert not env_file.exists(), ".env file must not exist in repository working tree"

    findings: list[str] = []
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in SCAN_EXTENSIONS:
            continue
        # Skip self when scanning for pattern definitions
        if path.resolve() == Path(__file__).resolve():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                rel = path.relative_to(REPO_ROOT)
                findings.append(f"{rel}: potential {label}")

    assert not findings, "Hardcoded secret patterns found:\n  - " + "\n  - ".join(findings)
    print("[PASS] Secrets scan: 0 hardcoded secrets or .env leaks")


def check_python() -> None:
    scripts_dir = REPO_ROOT / "scripts"
    py_files = sorted(scripts_dir.glob("*.py"))
    assert py_files, "No Python scripts found in scripts/"
    for pf in py_files:
        py_compile.compile(str(pf), doraise=True)

    # Offline smoke test on score_jobs.py
    sys.path.insert(0, str(scripts_dir))
    try:
        import score_jobs  # noqa: PLC0415

        profile = score_jobs.load_profile()
        sample = {
            "company": "Example Security AI",
            "title": "Senior QA Automation Engineer (Playwright & Python)",
            "location": "Tel Aviv, Israel (Hybrid)",
            "workModel": "Hybrid",
            "region": "Israel Center",
            "track": "QA Automation",
            "summary": "Playwright TypeScript Python CI/CD test automation infrastructure",
            "tags": ["Playwright", "Python", "CI/CD"],
        }
        scored = score_jobs.score_single_job(sample, profile)
        assert "matchScore" in scored and "matchTier" in scored, "score_single_job missing expected fields"
    finally:
        if str(scripts_dir) in sys.path:
            sys.path.remove(str(scripts_dir))

    print(f"[PASS] Python compile & smoke test: {len(py_files)} scripts compiled cleanly")


def check_frontend() -> None:
    index_path = REPO_ROOT / "index.html"
    assert index_path.exists(), "index.html is missing"
    html = index_path.read_text(encoding="utf-8")

    # 1. Balanced style/script tags
    assert html.count("<script>") == html.count("</script>"), "Unbalanced <script> tags in index.html"
    assert html.count("<style>") == html.count("</style>"), "Unbalanced <style> tags in index.html"

    # 2. Dark & Light theme CSS variable parity
    root_match = re.search(r":root\s*\{([^}]+)\}", html)
    light_match = re.search(r'\[data-theme="light"\]\s*\{([^}]+)\}', html)
    assert root_match and light_match, "Missing :root or [data-theme='light'] block in index.html"
    for var_name in ("--bg", "--surface", "--text", "--accent", "--border"):
        assert var_name in root_match.group(1), f"Missing {var_name} in :root"
        assert var_name in light_match.group(1), f"Missing {var_name} in [data-theme='light']"

    # 2b. Date/Time format hygiene (forbid locale-dependent toLocale*String without 24h/DMY helpers)
    assert not re.search(r"\.toLocale(?:Date|Time)?String\(", html), (
        "Avoid locale-dependent toLocaleString/toLocaleDateString/toLocaleTimeString in index.html; "
        "use formatDateDMY / formatDateTime24 (DD/MM/YYYY & 24h)"
    )

    # 3. Node syntax check on inline <script> and functions/api/*.js
    node_bin = shutil.which("node")
    assert node_bin, "Node.js is required for JS syntax checks"

    script_blocks = re.findall(r"<script>([\s\S]*?)</script>", html)
    assert script_blocks, "No inline <script> block found in index.html"
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write("\n".join(script_blocks))
        tmp_path = Path(tmp.name)
    try:
        res = subprocess.run([node_bin, "--check", str(tmp_path)], capture_output=True, text=True)
        assert res.returncode == 0, f"index.html inline JS syntax error:\n{res.stderr}"
    finally:
        tmp_path.unlink(missing_ok=True)

    fn_files = sorted((REPO_ROOT / "functions").rglob("*.js"))
    for fn in fn_files:
        res = subprocess.run([node_bin, "--check", str(fn)], capture_output=True, text=True)
        assert res.returncode == 0, f"JS syntax error in {fn.relative_to(REPO_ROOT)}:\n{res.stderr}"

    print(f"[PASS] Frontend & Functions check: index.html JS/theme parity + {len(fn_files)} Cloudflare Functions OK")


def main() -> int:
    checks = [
        check_version,
        check_json_files,
        check_secrets,
        check_python,
        check_frontend,
    ]
    for fn in checks:
        fn()
    print("\n[CI Checks] ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
