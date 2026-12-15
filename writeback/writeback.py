"""Merged PR -> short decisions -> secret scan -> Graphiti (timestamped, old facts superseded).

Runs on the self-hosted runner on the factory VM (the only place that can reach Graphiti).
Env: GH_TOKEN, REPO (owner/name), PR_NUMBER, CLAUDE_CODE_OAUTH_TOKEN, GRAPHITI_URL (default http://127.0.0.1:8000/mcp/)
"""
import asyncio
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from factory_lib.mcpcall import call_tool  # noqa: E402

MAX_DECISIONS = 5
MAX_DIFF_CHARS = 60_000
DISTILL_SCHEMA = {"type": "object", "required": ["decisions"], "properties": {"decisions": {"type": "array", "maxItems": MAX_DECISIONS, "items": {
    "type": "object", "required": ["text", "scope"],
    "properties": {"text": {"type": "string", "maxLength": 280}, "scope": {"enum": ["repo", "org"]}}}}}}
SUPERSEDE_SCHEMA = {"type": "object", "required": ["superseded"], "properties": {"superseded": {"type": "array", "items": {"type": "integer"}}}}


# ---------- pure helpers (unit-tested) ----------
def repo_group(repo: str) -> str:
    return "repo-" + re.sub(r"[^A-Za-z0-9_-]", "-", repo.rsplit("/", 1)[-1])


def target_group(scope: str, labels: list[str], repo: str) -> str:
    """'org' facts only when the PR carries memory:org; otherwise everything stays repo-scoped."""
    return "org" if scope == "org" and "memory:org" in labels else repo_group(repo)


def build_episode(decision: str, pr: dict, superseded: list[str], group: str) -> dict:
    merged = pr["mergedAt"]
    body = f"[{merged[:10]}] Decision (PR #{pr['number']}, merged {merged}): {decision}"
    if superseded:
        body += " This supersedes and replaces these earlier statements, which are no longer true: " + " | ".join(f'"{s}"' for s in superseded)
    return {"name": f"PR #{pr['number']} decision", "episode_body": body, "group_id": group, "source": "text",
            "source_description": f"merged PR #{pr['number']}", "reference_time": merged}


def limit(text: str, n: int = MAX_DIFF_CHARS) -> str:
    return text if len(text) <= n else text[:n] + "\n...[truncated]"


# ---------- side effects ----------
def sh(cmd: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=300)


def leaks(text: str) -> bool:
    return sh(["gitleaks", "stdin", "--no-banner", "--redact", "--exit-code", "1"], text).returncode != 0


def claude_json(prompt: str, schema: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
    empty = Path("/tmp") / f"empty-mcp-{os.getpid()}.json"
    empty.write_text('{"mcpServers":{}}')
    r = subprocess.run(["claude", "-p", "--output-format", "json", "--no-session-persistence", "--tools", "",
                        "--strict-mcp-config", "--mcp-config", str(empty), "--max-turns", "3",
                        "--json-schema", json.dumps(schema)],
                       input=prompt, capture_output=True, text=True, env=env, timeout=600)
    res = json.loads(r.stdout)
    if r.returncode != 0 or res.get("is_error") or not res.get("structured_output"):
        raise RuntimeError(f"claude failed: {str(res.get('result'))[:300]}")
    return res["structured_output"]


def fetch_pr(repo: str, n: int) -> dict:
    pr = json.loads(sh(["gh", "pr", "view", str(n), "-R", repo, "--json", "number,title,body,labels,mergedAt,baseRefName,reviews,comments"]).stdout)
    pr["labels"] = [l["name"] for l in pr["labels"]]
    inline = json.loads(sh(["gh", "api", f"repos/{repo}/pulls/{n}/comments", "--paginate"]).stdout or "[]")
    pr["discussion"] = [c["body"] for c in pr["comments"]] + [r["body"] for r in pr["reviews"] if r.get("body")] + [c["body"] for c in inline]
    pr["diff"] = sh(["gh", "pr", "diff", str(n), "-R", repo]).stdout
    return pr


def distill(pr: dict) -> list[dict]:
    diff = pr["diff"]
    diff_note = "(diff omitted: it matched a secret pattern)" if leaks(diff) else limit(diff)
    discussion = "\n---\n".join(pr["discussion"])
    prompt = (f"Distill this merged pull request into at most {MAX_DECISIONS} SHORT durable team decisions or conventions "
              "that future engineers should know (architecture choices, rules, rejected approaches). Skip routine changes. "
              "Never include secrets, tokens, keys, emails or personal data. scope=org only for rules that apply across ALL repos.\n\n"
              f"# PR #{pr['number']}: {pr['title']}\n{pr['body']}\n\n# Review discussion\n{limit(discussion, 20000)}\n\n# Diff\n{diff_note}")
    return claude_json(prompt, DISTILL_SCHEMA)["decisions"][:MAX_DECISIONS]


def facts_in(group: str, query: str) -> list[dict]:
    url = os.environ.get("GRAPHITI_URL", "http://127.0.0.1:8000/mcp/")
    res = asyncio.run(call_tool(url, "search_memory_facts", {"query": query, "group_ids": [group], "max_facts": 5}))
    res = res.get("facts", []) if isinstance(res, dict) else res
    return [f for f in (res or []) if not f.get("invalid_at")]


def find_superseded(decision: str, existing: list[dict]) -> list[str]:
    if not existing:
        return []
    listing = "\n".join(f"{i}: {f['fact']}" for i, f in enumerate(existing))
    out = claude_json(f"New decision: {decision}\n\nWhich of these existing facts does the new decision directly contradict or replace? "
                      f"Return their indexes (empty if none; do not include merely related facts).\n{listing}", SUPERSEDE_SCHEMA)
    return [existing[i]["fact"] for i in out["superseded"] if 0 <= i < len(existing)]


def main() -> int:
    repo, n = os.environ["REPO"], int(os.environ["PR_NUMBER"])
    url = os.environ.get("GRAPHITI_URL", "http://127.0.0.1:8000/mcp/")
    pr = fetch_pr(repo, n)
    if not pr.get("mergedAt") or pr["baseRefName"] != "main":
        print("PR not merged to main; nothing to do")
        return 0
    written = skipped = 0
    for d in distill(pr):
        text = d["text"].strip()
        if not text or leaks(text):
            print("skipping a decision (empty or matched a secret pattern)")
            skipped += 1
            continue
        group = target_group(d["scope"], pr["labels"], repo)
        old = find_superseded(text, facts_in(group, text))
        ep = build_episode(text, pr, old, group)
        if leaks(ep["episode_body"]):
            skipped += 1
            continue
        asyncio.run(call_tool(url, "add_memory", ep))
        written += 1
        print(f"wrote to {group}: {text[:80]} (superseding {len(old)})")
    print(f"done: written={written} skipped={skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
