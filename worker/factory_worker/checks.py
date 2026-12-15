"""Tests, linters and gitleaks on the diff."""
import json
import os
import shlex
import subprocess
from pathlib import Path


# ASSUMPTION: autodetection covers npm/pytest/ruff/make; anything else needs .factory.json.
def detect_commands(repo: Path) -> dict[str, str | None]:
    """Priority: .factory.json {"test","lint"} > package.json scripts > pytest/ruff > Makefile targets."""
    cfg = repo / ".factory.json"
    if cfg.exists():
        d = json.loads(cfg.read_text())
        return {"test": d.get("test"), "lint": d.get("lint")}
    test = lint = None
    pkg = repo / "package.json"
    if pkg.exists():
        scripts = json.loads(pkg.read_text()).get("scripts", {})
        test = "npm test --silent" if "test" in scripts else None
        lint = "npm run lint --silent" if "lint" in scripts else None
    if not test and any((repo / f).exists() for f in ("pytest.ini", "pyproject.toml", "tox.ini", "setup.cfg", "tests")):
        test = "python3 -m pytest -q"
    if not lint and ((repo / "ruff.toml").exists() or (repo / ".ruff.toml").exists()):
        lint = "ruff check ."
    mk = repo / "Makefile"
    if mk.exists():
        txt = mk.read_text()
        test = test or ("make test" if "\ntest:" in "\n" + txt else None)
        lint = lint or ("make lint" if "\nlint:" in "\n" + txt else None)
    return {"test": test, "lint": lint}


def run(cmd: str, cwd: Path, timeout: int = 900) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)[-3000:]
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


def gitleaks_diff(diff: str) -> tuple[int, str]:
    """Scan ONLY the diff text: `gitleaks stdin`. Exit 1 = leaks found (secret values are redacted)."""
    r = subprocess.run(["gitleaks", "stdin", "--no-banner", "--redact", "--exit-code", "1"],
                       input=diff, capture_output=True, text=True, timeout=120)
    return r.returncode, (r.stdout + r.stderr)[-2000:]


def run_all(repo: Path, diff: str) -> list[dict]:
    """Returns [{name, ok, detail}] for tests, lint, gitleaks."""
    cmds = detect_commands(repo)
    out = []
    for name in ("test", "lint"):
        if cmds[name]:
            rc, tail = run(cmds[name], repo)
            out.append({"name": name, "cmd": cmds[name], "ok": rc == 0, "detail": tail})
        else:
            out.append({"name": name, "cmd": None, "ok": True, "detail": "not configured (skipped)"})
    rc, tail = gitleaks_diff(diff)
    out.append({"name": "gitleaks", "cmd": "gitleaks stdin", "ok": rc == 0, "detail": tail})
    return out
