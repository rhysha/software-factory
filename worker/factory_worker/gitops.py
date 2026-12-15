"""git helpers. The token is passed as an HTTP header per command, never stored in the remote URL
or in the environment of the Claude process."""
import base64
import os
import subprocess
from pathlib import Path


def auth_header(token: str) -> str:
    return "Authorization: basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()


def git(*args: str, cwd: Path | None = None, token: str | None = None, check=True) -> str:
    cmd = ["git"]
    if token:
        cmd += ["-c", f"http.https://github.com/.extraheader={auth_header(token)}"]
    cmd += list(args)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.replace(token or '<none>', '***').strip()[:300]}")
    return r.stdout


def clone(repo: str, dest: Path, token: str) -> str:
    git("clone", "--quiet", f"https://github.com/{repo}.git", str(dest), token=token)
    git("config", "user.name", "factory-bot", cwd=dest)
    git("config", "user.email", "factory-bot@users.noreply.github.com", cwd=dest)
    return git("rev-parse", "--abbrev-ref", "HEAD", cwd=dest).strip()  # default branch


def branch_name(issue: int) -> str:
    return f"factory/issue-{issue}"
