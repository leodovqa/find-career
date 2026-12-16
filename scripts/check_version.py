#!/usr/bin/env python3
"""
scripts/check_version.py — Thin IMOH-delegating wrapper.
Delegates to E:\\Leo\\imoh\\scripts\\check_version.py as the single source of truth when available locally,
with minimal self-contained validation for GitHub Actions CI runners.
"""
import json, os, re, subprocess, sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
for candidate in (Path(os.environ.get("IMOH_ROOT", r"E:\Leo\imoh")), Path(r"D:\IMOH")):
    imoh_ver = candidate / "scripts" / "check_version.py"
    if imoh_ver.exists():
        raise SystemExit(subprocess.run([sys.executable, str(imoh_ver), "--repo", str(REPO_ROOT)]).returncode)

v = json.loads((REPO_ROOT / "version.json").read_text(encoding="utf-8"))
ver, code = v.get("version", ""), v.get("versionCode", 0)
assert re.match(r"^\d+\.\d+\.\d+$", ver) and ver in v.get("versionHistory", []) and isinstance(code, int) and code >= 1
print(f"[Version Check] PASSED: {REPO_ROOT.name} at v{ver} (versionCode {code}).")
