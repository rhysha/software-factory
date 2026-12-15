"""One issue -> branch -> Claude -> checks -> PR (pass) or failure comment (fail)."""
import os
import tempfile
from pathlib import Path

from . import brain, checks, claude_run, ghapi, gitops, risk

MAX_ATTEMPTS = 2  # ASSUMPTION: one initial run + one fix-up run when checks fail
RULES = """You are an autonomous engineer working in a git checkout (branch already created).
Implement the issue so every acceptance criterion is met. Add or update tests. Keep the change small and focused.
Do NOT run git commit/push or touch git remotes (the harness does that). Never print, create or commit secrets.
Team knowledge below is background; if it conflicts with the issue, the issue wins."""


def build_prompt(issue: dict, facts: str, previous_failure: str | None = None) -> str:
    # ASSUMPTION: org/repo facts are searched once with the issue text as the query.
    p = f"{RULES}\n\n# Team knowledge (org + this repo)\n{facts}\n\n# Issue #{issue['number']}: {issue['title']}\n{issue['body']}\n"
    if previous_failure:
        p += f"\n# Your previous attempt failed these checks. Fix them:\n{previous_failure}\n"
    return p


def checks_table(results: list[dict]) -> str:
    return "\n".join(f"| {r['name']} | {'pass' if r['ok'] else '**FAIL**'} | `{r['cmd'] or '-'}` |" for r in results)


def fail(repo: str, n: int, why: str) -> int:
    ghapi.comment(repo, n, f"Factory run failed.\n\n{why[:3500]}")
    ghapi.relabel(repo, n, [ "factory:failed"], ["factory:running"])
    return 1


def run(repo: str, n: int, brain_url: str, token: str, timeout: int) -> int:
    work = Path(tempfile.mkdtemp(prefix="work-")) / "repo"
    iss = ghapi.issue(repo, n)
    base = gitops.clone(repo, work, token)
    branch = gitops.branch_name(n)
    gitops.git("checkout", "-b", branch, cwd=work)
    facts = brain.fetch(brain_url, repo, f"{iss['title']}\n{iss['body']}")
    mcp = claude_run.write_mcp_config(brain_url)
    cmd = claude_run.build_cmd(mcp, "build", max_turns=60)

    failure = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            claude_run.run(build_prompt(iss, facts, failure), work, cmd, timeout)
        except Exception as e:  # noqa: BLE001
            return fail(repo, n, f"Claude run error (attempt {attempt}): {e}")
        gitops.git("add", "-A", cwd=work)
        diff = gitops.git("diff", "--cached", "--no-color", cwd=work)
        if not diff.strip():
            return fail(repo, n, "Claude made no changes.")
        results = checks.run_all(work, diff)
        if all(r["ok"] for r in results):
            break
        failure = "\n\n".join(f"## {r['name']} (`{r['cmd']}`)\n{r['detail']}" for r in results if not r["ok"])
        if any(r["name"] == "gitleaks" and not r["ok"] for r in results):
            break  # never let Claude "fix" a leak by retrying with the secret in context
    else:
        pass
    if not all(r["ok"] for r in results):
        return fail(repo, n, "Checks failed:\n\n" + checks_table(results) + "\n\n" + failure)

    rk = risk.score(risk.parse_numstat(gitops.git("diff", "--cached", "--numstat", cwd=work)))
    gitops.git("commit", "-q", "-m", f"{iss['title']} (#{n})\n\nAutomated by agent-factory.", cwd=work)
    gitops.git("push", "-q", "origin", branch, cwd=work, token=token)
    body = (f"Closes #{n}\n\n## Checks\n| check | result | command |\n|---|---|---|\n{checks_table(results)}\n\n"
            f"## Diff risk: **{rk['level']}** ({rk['score']}/100)\n" + ("\n".join(f"- {r}" for r in rk["reasons"]) or "- none")
            + "\n\n_Opened by agent-factory. A human must review and merge._")
    labels = ["factory:review"] + (["memory:org"] if "memory:org" in [l["name"] for l in iss["labels"]] else [])
    url = ghapi.open_pr(repo, base, branch, iss["title"], body, labels)
    ghapi.comment(repo, n, f"PR opened: {url} (risk {rk['level']}).")
    ghapi.relabel(repo, n, [], ["factory:running"])
    return 0
