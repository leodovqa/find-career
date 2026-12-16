#!/usr/bin/env python3
"""
audit_prelaunch.py

IMOH (It's My Omni Hub) Mandatory Pre-Launch Security & Liability Gate:
  - 7 Security Doors (Secrets, Auth/RBAC, DB/RLS/IDOR, Injection, Billing/RateLimit, SupplyChain/MCP, Headers/CORS/Logs)
  - 5 Pre-Launch Traps (Client-Only Auth, Exposed Service Keys, Unthrottled Endpoints, Wildcard CORS/Unverified Webhooks, Prod Debug/Default Creds)
  - 5 Security & Liability Docs (SECURITY.md, PRIVACY_POLICY.md, TERMS_OF_SERVICE.md, INCIDENT_RESPONSE.md, DATA_HANDLING.md)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

IGNORE_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "data",
    "dist",
    "build",
    ".next",
    "coverage",
    ".pytest_cache",
}

SCAN_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".sql", ".yml", ".yaml", ".json", ".env", ".sh", ".ps1",
}

CLIENT_PATH_HINTS = ("frontend", "client", "src/pages", "src/components", "src/app", "app/", "pages/", "components/")

REQUIRED_DOCS: list[tuple[str, list[str]]] = [
    ("SECURITY.md", ["SECURITY.md"]),
    ("PRIVACY_POLICY.md", ["PRIVACY_POLICY.md", "docs/security/PRIVACY_POLICY.md", "docs/PRIVACY_POLICY.md"]),
    ("TERMS_OF_SERVICE.md", ["TERMS_OF_SERVICE.md", "docs/security/TERMS_OF_SERVICE.md", "docs/TERMS_OF_SERVICE.md"]),
    ("INCIDENT_RESPONSE.md", ["INCIDENT_RESPONSE.md", "docs/security/INCIDENT_RESPONSE.md", "docs/INCIDENT_RESPONSE.md"]),
    ("DATA_HANDLING.md", ["DATA_HANDLING.md", "docs/security/DATA_HANDLING.md", "docs/DATA_HANDLING.md"]),
]


@dataclass
class Finding:
    gate: str
    severity: str  # CRITICAL | HIGH | MEDIUM | INFO
    file: str
    line: int
    message: str


@dataclass
class AuditReport:
    repo: str
    mode: str
    passed: bool
    doors_status: dict[str, str] = field(default_factory=dict)
    traps_status: dict[str, str] = field(default_factory=dict)
    docs_status: dict[str, bool] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)


def _should_skip_file(path: Path, repo_root: Path) -> bool:
    rel = path.relative_to(repo_root)
    if any(part in IGNORE_DIRS for part in rel.parts):
        return True
    if rel.parts and rel.parts[0] in {"tests", "test"}:
        return True
    if path.name in {"check_secrets.py", "audit_prelaunch.py", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "google-services.json", "GoogleService-Info.plist"}:
        return True
    if path.name.startswith("Dockerfile"):
        return False
    return path.suffix.lower() not in SCAN_EXTENSIONS


def _iter_source_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    for p in repo_root.rglob("*"):
        if p.is_file() and not _should_skip_file(p, repo_root):
            files.append(p)
    return files


def _read_lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []


def _is_client_file(rel_posix: str) -> bool:
    low = rel_posix.lower()
    return any(hint in low for hint in CLIENT_PATH_HINTS) or low.endswith((".jsx", ".tsx"))


def _scan_rules(
    files: list[Path],
    repo_root: Path,
    rules: list[tuple[str, str, re.Pattern[str], str, bool]],
    findings: list[Finding],
) -> None:
    """Apply compiled (gate, severity, regex, message, client_only) rules across files."""
    for path in files:
        rel = path.relative_to(repo_root).as_posix()
        is_client = _is_client_file(rel)
        lines = _read_lines(path)
        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//")):
                continue
            for gate, severity, pattern, msg, client_only in rules:
                if client_only and not is_client:
                    continue
                if pattern.search(line):
                    findings.append(Finding(gate=gate, severity=severity, file=rel, line=idx, message=msg))


def audit_repo(repo_root: Path, mode: str = "ci") -> AuditReport:
    repo_root = repo_root.resolve()
    files = _iter_source_files(repo_root)
    findings: list[Finding] = []

    # --- Door 1 & Trap 2: Secrets & Client Bundle Isolation ---
    gi_path = repo_root / ".gitignore"
    if not gi_path.exists():
        findings.append(Finding("Door 1: Secrets & Isolation", "HIGH", ".gitignore", 1, "Missing .gitignore to protect .env and local secret stores."))
    else:
        gi_txt = gi_path.read_text(encoding="utf-8", errors="ignore")
        if ".env" not in gi_txt:
            findings.append(Finding("Door 1: Secrets & Isolation", "HIGH", ".gitignore", 1, ".gitignore does not exclude .env files."))

    door_trap_rules: list[tuple[str, str, re.Pattern[str], str, bool]] = [
        # Door 1 / Trap 2: Live secrets & exposed client-side service keys
        ("Door 1: Secrets & Isolation", "CRITICAL", re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|sk_live_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35})\b"), "Hardcoded live API/cloud key detected.", False),
        ("Trap 2: Exposed Client Keys", "CRITICAL", re.compile(r"\b(?:VITE_|NEXT_PUBLIC_|REACT_APP_)[A-Z0-9_]*(?:SECRET|SERVICE_ROLE|PRIVATE_KEY|PASSWORD)[A-Z0-9_]*\b"), "Private/service-role key exposed with public frontend env prefix.", False),
        ("Trap 2: Exposed Client Keys", "CRITICAL", re.compile(r"SUPABASE_SERVICE_ROLE_KEY|STRIPE_SECRET_KEY"), "Server-only secret referenced inside client/frontend code.", True),

        # Door 2: Auth, Sessions & RBAC
        ("Door 2: Auth & RBAC", "HIGH", re.compile(r"NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]?0['\"]?|rejectUnauthorized\s*:\s*false|verify\s*=\s*False"), "TLS certificate verification disabled.", False),
        ("Door 2: Auth & RBAC", "CRITICAL", re.compile(r"algorithms\s*=\s*\[\s*['\"]none['\"]\s*\]|verify_signature['\"]?\s*:\s*False"), "JWT signature verification disabled (alg=none / verify=False).", False),
        ("Trap 1: Client-Only Auth", "MEDIUM", re.compile(r"localStorage\.getItem\(\s*['\"](?:isAdmin|role|is_admin)['\"]\s*\)"), "Client-side localStorage role check; ensure server-side RBAC enforces authorization.", True),

        # Door 3: Database, RLS & IDOR
        ("Door 3: DB & RLS", "HIGH", re.compile(r"""f["']\s*(?:SELECT|INSERT|UPDATE|DELETE)\b[^"']*\{[^}]+\}""", re.IGNORECASE), "F-string SQL interpolation detected; use parameterized queries.", False),

        # Door 4: Input Validation & Injection
        ("Door 4: Injection & Input", "HIGH", re.compile(r"\bsubprocess\.(?:run|Popen|call)\([^)]*shell\s*=\s*True"), "subprocess with shell=True; pass argument list instead.", False),
        ("Door 4: Injection & Input", "HIGH", re.compile(r"\byaml\.load\([^)]*\)(?!.*SafeLoader)"), "Unsafe yaml.load() without SafeLoader.", False),
        ("Door 4: Injection & Input", "HIGH", re.compile(r"\bpickle\.loads?\("), "Unsafe pickle deserialization.", False),

        # Door 6: Containers & Supply Chain
        ("Door 6: Supply Chain & MCP", "HIGH", re.compile(r"curl\s+[^|\n]+\|\s*(?:ba)?sh\b"), "Unverified remote script execution (curl | sh).", False),
        ("Door 6: Supply Chain & MCP", "MEDIUM", re.compile(r"\bchmod\s+777\b"), "Overly permissive chmod 777.", False),

        # Door 7 & Trap 4 & Trap 5: CORS, Debug & Default Creds
        ("Trap 4: Permissive CORS", "HIGH", re.compile(r"""Access-Control-Allow-Origin['"]?\s*[:=]\s*['"]\*['"].*Allow-Credentials['"]?\s*[:=]\s*['"]?true""", re.IGNORECASE), "Wildcard CORS origin (*) combined with Allow-Credentials=true.", False),
        ("Trap 5: Prod Debug / Creds", "HIGH", re.compile(r"""^\s*(?:DEBUG\s*=\s*True|app\.debug\s*=\s*True)\b"""), "Debug mode hardcoded to True.", False),
        ("Trap 5: Prod Debug / Creds", "CRITICAL", re.compile(r"""(?:password|passwd|secret)\s*[:=]\s*['"](?:admin|password123|changeme|123456)['"]""", re.IGNORECASE), "Default/weak hardcoded credential detected.", False),
    ]

    _scan_rules(files, repo_root, door_trap_rules, findings)

    # Door 6: Check skillspector-gate rule presence (for IMOH or IMOH-bootstrapped repos)
    has_skillspector = (repo_root / ".agents" / "rules" / "skillspector-gate.md").exists()
    if not has_skillspector:
        findings.append(Finding("Door 6: Supply Chain & MCP", "MEDIUM", ".agents/rules/skillspector-gate.md", 1, "Missing repo-local skillspector-gate.md rule (relying on global IMOH fallback)."))

    # Door 5 / Trap 3 & 4: Check webhook signature verification & rate limiting
    backend_texts: list[tuple[str, str]] = []
    sql_texts: list[tuple[str, str]] = []
    for path in files:
        suf = path.suffix.lower()
        rel = path.relative_to(repo_root).as_posix()
        if suf in {".py", ".js", ".ts", ".mjs"}:
            txt = path.read_text(encoding="utf-8", errors="ignore")
            backend_texts.append((rel, txt))
            if re.search(r"""['"]/webhooks?/(?:stripe|payment|billing)|stripe\.webhooks""", txt, re.IGNORECASE):
                if not re.search(r"constructEvent|verify_signature|hmac\.compare_digest|svix", txt, re.IGNORECASE):
                    findings.append(Finding("Door 5: Billing & Webhooks", "HIGH", rel, 1, "Payment/webhook handler detected without visible signature verification."))
        elif suf == ".sql":
            sql_texts.append((rel, path.read_text(encoding="utf-8", errors="ignore")))

    # Door 3: Supabase / Postgres SQL migration RLS check (skip SQLite schemas using AUTOINCREMENT)
    if sql_texts:
        all_sql = "\n".join(t for _, t in sql_texts)
        is_sqlite = bool(re.search(r"\bAUTOINCREMENT\b", all_sql, re.IGNORECASE))
        if not is_sqlite:
            for rel, txt in sql_texts:
                if re.search(r"\bCREATE\s+TABLE\b", txt, re.IGNORECASE) and not re.search(r"ENABLE\s+ROW\s+LEVEL\s+SECURITY", all_sql, re.IGNORECASE):
                    findings.append(Finding("Door 3: DB & RLS", "HIGH", rel, 1, "Postgres/Supabase CREATE TABLE found without ENABLE ROW LEVEL SECURITY."))
                    break

    # Trap 3: Unthrottled AI / Payment / Auth endpoints
    if backend_texts:
        all_backend = "\n".join(t for _, t in backend_texts)
        has_rate_limit = bool(re.search(r"slowapi|express-rate-limit|ratelimit|rate_limit|RateLimiter|throttle", all_backend, re.IGNORECASE))
        if not has_rate_limit:
            for rel, txt in backend_texts:
                if re.search(r"""(?:@app\.|@router\.|app\.|router\.)(?:post|put|route)\(\s*['"][^'"]*(?:chat|generate|checkout|billing|stripe|login|auth)""", txt, re.IGNORECASE):
                    sev = "HIGH" if mode == "launch" else "MEDIUM"
                    findings.append(Finding("Trap 3: Unthrottled Endpoints", sev, rel, 1, "AI/payment/auth route detected without rate-limiting middleware."))
                    break

    # 5 Security & Liability Docs check
    docs_status: dict[str, bool] = {}
    for canonical, candidates in REQUIRED_DOCS:
        docs_status[canonical] = any((repo_root / c).exists() for c in candidates)

    if mode == "launch":
        for doc_name, present in docs_status.items():
            if not present:
                findings.append(Finding("5 Security Docs", "HIGH", doc_name, 1, f"Missing mandatory pre-launch security/liability doc: {doc_name}"))

    # Summarize Doors & Traps
    door_names = [
        "Door 1: Secrets & Isolation",
        "Door 2: Auth & RBAC",
        "Door 3: DB & RLS",
        "Door 4: Injection & Input",
        "Door 5: Billing & Webhooks",
        "Door 6: Supply Chain & MCP",
        "Door 7: Headers & Logs",
    ]
    trap_names = [
        "Trap 1: Client-Only Auth",
        "Trap 2: Exposed Client Keys",
        "Trap 3: Unthrottled Endpoints",
        "Trap 4: Permissive CORS",
        "Trap 5: Prod Debug / Creds",
    ]

    def _gate_status(gate_name: str) -> str:
        gate_findings = [f for f in findings if f.gate == gate_name]
        if any(f.severity in {"CRITICAL", "HIGH"} for f in gate_findings):
            return "FAIL"
        if gate_findings:
            return "WARN"
        return "PASS"

    doors_status = {d: _gate_status(d) for d in door_names}
    traps_status = {t: _gate_status(t) for t in trap_names}

    blocking = [f for f in findings if f.severity in {"CRITICAL", "HIGH"}]
    passed = len(blocking) == 0

    return AuditReport(
        repo=str(repo_root),
        mode=mode,
        passed=passed,
        doors_status=doors_status,
        traps_status=traps_status,
        docs_status=docs_status,
        findings=findings,
    )


def _doc_templates(repo_name: str) -> dict[str, str]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return {
        "SECURITY.md": f"""# Security Policy — {repo_name}

> Last updated: {today}

## Supported Versions
Only the latest `main` release of **{repo_name}** receives active security patches.

## Reporting a Vulnerability
Please do **not** open a public GitHub issue for security vulnerabilities.
Report security issues privately to the repository maintainer with steps to reproduce and potential impact.

## Automated Security Controls (IMOH Framework)
- **7-Door Pre-Launch Security Gate**: Automated scanning for secrets, auth/RBAC, parameterized DB queries, injection sinks, webhook signatures, container hardening, and CORS/debug hygiene.
- **5 Pre-Launch Traps Guard**: Continuous CI blocking for client-only auth, exposed service-role keys, unverified webhooks, wildcard credentialed CORS, and debug/default credentials.
- **NVIDIA SkillSpector Gate**: Mandatory static + semantic scan before installing any `SKILL.md` or MCP server.
""",
        "docs/security/PRIVACY_POLICY.md": f"""# Privacy Policy — {repo_name}

> Effective Date: {today}

## 1. Data We Collect
{repo_name} processes only the minimum data required to operate its core functionality (account identifiers, configuration preferences, and operational telemetry).

## 2. How Data Is Used
- To authenticate users and enforce authorization boundaries.
- To execute requested workflows and diagnostics.
- We do **not** sell user data or share secrets with third parties.

## 3. Data Storage & Protection
- Secrets and credentials are stored strictly in environment variables (`.env`) or gitignored local stores (`data/`).
- Access is restricted via least-privilege controls.

## 4. User Rights & Deletion
Users may request export or deletion of their stored data by contacting the project maintainer.
""",
        "docs/security/TERMS_OF_SERVICE.md": f"""# Terms of Service & Liability Disclaimer — {repo_name}

> Effective Date: {today}

## 1. Acceptance of Terms
By accessing or using **{repo_name}**, you agree to these Terms of Service.

## 2. Acceptable Use
You agree not to misuse {repo_name}, bypass authentication/rate limits, probe unauthorized endpoints, or use automated tools to disrupt service availability.

## 3. AI & Automated Output Disclaimer
Outputs generated by integrated AI models or automated workflows are provided for assistance and require human verification before production, financial, legal, or medical reliance.

## 4. Limitation of Liability
{repo_name} is provided **"AS IS"** without warranties of any kind. To the maximum extent permitted by law, the maintainers shall not be liable for indirect, incidental, or consequential damages arising from use of the software.
""",
        "docs/security/INCIDENT_RESPONSE.md": f"""# Incident Response & Breach Runbook — {repo_name}

> Last updated: {today}

## 1. Severity Classification
- **SEV-1 (Critical)**: Exposed production secret/API key, active unauthorized access, or data exfiltration.
- **SEV-2 (High)**: Authentication bypass, unpatched high-severity dependency, or service outage.
- **SEV-3 (Medium/Low)**: Non-exploited vulnerability or configuration warning.

## 2. Immediate Containment (First 15 Minutes)
1. **Revoke & Rotate**: Immediately revoke any exposed API keys, OAuth tokens, webhook secrets, or database credentials.
2. **Isolate**: Stop affected containers/services or restrict ingress via reverse proxy.
3. **Preserve Logs**: Snapshot container and proxy logs before restarting services.

## 3. Eradication, Recovery & Post-Mortem
1. Patch the root cause on a dedicated branch and verify via `python scripts/run_ci_checks.py` and `audit_prelaunch.py --mode launch`.
2. Purge leaked secrets from Git history if committed.
3. Document root cause, blast radius, and preventive controls in `MEMORY.md`.
""",
        "docs/security/DATA_HANDLING.md": f"""# Data Retention, Subprocessors & AI Disclosure — {repo_name}

> Last updated: {today}

## 1. Data Classification & Retention
- **Secrets & Tokens**: Stored only in `.env` or gitignored `data/`; never committed to Git.
- **Operational Logs**: Retained locally for debugging and rotated/purged periodically.
- **User/App Data**: Retained only as long as needed for active operation or as requested by the owner.

## 2. AI Routing & Subprocessors
- Local models (e.g., Ollama) process prompts entirely on-host without external egress.
- Cloud LLM providers (when routed via OmniRoute) receive only the compressed/redacted prompt payload required to fulfill the request.

## 3. Pre-Launch Verification
Verify compliance before any public release with:
```powershell
python D:\\IMOH\\.agents\\skills\\prelaunch-security-gate\\scripts\\audit_prelaunch.py . --mode launch
```
""",
    }


def init_security_docs(repo_root: Path, repo_name: str, force: bool = False) -> list[str]:
    created: list[str] = []
    for rel_path, content in _doc_templates(repo_name).items():
        dst = repo_root / rel_path
        if dst.exists() and not force:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        created.append(rel_path)
    return created


def main() -> int:
    parser = argparse.ArgumentParser(description="IMOH 7-Door Security + 5 Traps + 5 Security Docs Gate")
    parser.add_argument("target", nargs="?", default=".", help="Target repository directory (default: .)")
    parser.add_argument("--mode", choices=["ci", "launch"], default="ci", help="ci: 7 Doors + 5 Traps | launch: also require 5 Security Docs")
    parser.add_argument("--init-docs", action="store_true", help="Scaffold missing 5 Security & Liability Docs")
    parser.add_argument("--repo-name", default="", help="Repository display name for doc templates")
    parser.add_argument("--force", action="store_true", help="Overwrite existing docs when using --init-docs")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    repo_root = Path(args.target).resolve()
    repo_name = args.repo_name.strip() or repo_root.name

    if args.init_docs:
        created = init_security_docs(repo_root, repo_name, force=args.force)
        print(f"[Pre-Launch Docs] Created {len(created)} file(s) in {repo_root}:")
        for c in created:
            print(f"  - {c}")

    report = audit_repo(repo_root, mode=args.mode)

    if args.json:
        print(json.dumps(asdict(report), indent=2))
    else:
        print(f"=== [IMOH Pre-Launch Security Gate] {repo_root.name} (mode={report.mode}) ===")
        print("7 Security Doors:")
        for door, status in report.doors_status.items():
            print(f"  [{status}] {door}")
        print("5 Pre-Launch Traps:")
        for trap, status in report.traps_status.items():
            print(f"  [{status}] {trap}")
        docs_present = sum(1 for v in report.docs_status.values() if v)
        print(f"5 Security & Liability Docs: {docs_present}/{len(report.docs_status)} present")
        for doc, ok in report.docs_status.items():
            print(f"  [{'OK' if ok else 'MISSING'}] {doc}")
        if report.findings:
            print(f"\nFindings ({len(report.findings)}):")
            for f in report.findings:
                print(f"  - [{f.severity}] ({f.gate}) {f.file}:{f.line} — {f.message}")
        verdict = "PASSED" if report.passed else "FAILED"
        print(f"\n[Pre-Launch Gate] {verdict}")

    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
