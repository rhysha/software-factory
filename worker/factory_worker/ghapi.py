"""Worker-side GitHub actions via gh CLI (GH_TOKEN env is present only in this process)."""
import json
import subprocess


def gh(*args: str, stdin: str | None = None) -> str:
    r = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"gh {args[0]} {args[1]} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def issue(repo: str, n: int) -> dict:
    return json.loads(gh("issue", "view", str(n), "-R", repo, "--json", "number,title,body,author,labels"))


def comment(repo: str, n: int, body: str) -> None:
    gh("issue", "comment", str(n), "-R", repo, "--body-file", "-", stdin=body)


def relabel(repo: str, n: int, add: list[str], remove: list[str]) -> None:
    args = ["issue", "edit", str(n), "-R", repo]
    for l in add:
        args += ["--add-label", l]
    for l in remove:
        args += ["--remove-label", l]
    gh(*args)


def open_pr(repo: str, base: str, head: str, title: str, body: str, labels: list[str]) -> str:
    args = ["pr", "create", "-R", repo, "--base", base, "--head", head, "--title", title, "--body-file", "-"]
    for l in labels:
        args += ["--label", l]
    return gh(*args, stdin=body).strip().splitlines()[-1]
