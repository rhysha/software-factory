"""PRD issue -> plan comment. Read-only: no code changes, no issues created."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
from factory_lib.plan import PLAN_SCHEMA, render_plan_comment, validate_plan  # noqa: E402

from . import brain, claude_run, ghapi, gitops

PROMPT = """You are a technical lead splitting a PRD into small GitHub issues for autonomous coding agents.
Rules: each task must be implementable in one small PR; give each task concrete, testable acceptance criteria;
list dependencies by task id (no cycles); exactly ONE owner per task as a GitHub username
(use the PRD author "{author}" unless the PRD names someone else). Ids are T1, T2, ...
Do not modify files. Explore the repository read-only to make tasks realistic.

# Team knowledge (org + this repo)
{facts}

# PRD issue #{n}: {title} (author: {author})
{body}
"""


def run(repo: str, n: int, brain_url: str, token: str, timeout: int) -> int:
    prd = ghapi.issue(repo, n)
    work = Path(tempfile.mkdtemp(prefix="plan-")) / "repo"
    gitops.clone(repo, work, token)
    facts = brain.fetch(brain_url, repo, f"{prd['title']}\n{prd['body']}")
    author = prd["author"]["login"]
    prompt = PROMPT.format(facts=facts, n=n, title=prd["title"], author=author, body=prd["body"])
    cmd = claude_run.build_cmd(claude_run.write_mcp_config(brain_url), "plan", max_turns=30, schema=PLAN_SCHEMA)
    try:
        plan = claude_run.run(prompt, work, cmd, timeout).get("structured_output")
        if not plan:
            raise RuntimeError("no structured plan returned")
        validate_plan(plan)
    except Exception as e:  # noqa: BLE001
        ghapi.comment(repo, n, f"Factory could not produce a valid plan: `{str(e)[:500]}`. Edit the PRD and re-add `factory:prd`.")
        ghapi.relabel(repo, n, ["factory:failed"], ["factory:planning"])
        return 1
    ghapi.comment(repo, n, render_plan_comment(plan))
    ghapi.relabel(repo, n, ["factory:plan-posted"], ["factory:planning"])
    return 0
