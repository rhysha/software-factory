"""Run `claude -p` headless. Auth = CLAUDE_CODE_OAUTH_TOKEN (so NOT --bare, which ignores it).
MCP is limited to brain-reader with --strict-mcp-config --mcp-config."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

# ASSUMPTION: this Bash allowlist covers common stacks; the container is the real sandbox. Extend per project.
BUILD_TOOLS = ["Read", "Edit", "Write", "Glob", "Grep", "mcp__brain__search_memory_facts", "mcp__brain__search_nodes",
               "Bash(npm *)", "Bash(npx *)", "Bash(node *)", "Bash(python *)", "Bash(python3 *)", "Bash(pip *)",
               "Bash(pytest *)", "Bash(make *)", "Bash(ls *)", "Bash(cat *)", "Bash(git status*)", "Bash(git diff*)",
               "Bash(git log*)"]
DENY_TOOLS = ["WebFetch", "WebSearch", "Bash(git push*)", "Bash(git remote*)", "Bash(gh *)", "Bash(curl *)", "Bash(wget *)"]
PLAN_TOOLS = ["Read", "Glob", "Grep", "mcp__brain__search_memory_facts", "mcp__brain__search_nodes"]


def write_mcp_config(brain_url: str) -> Path:
    p = Path(tempfile.mkdtemp()) / "mcp.json"
    p.write_text(json.dumps({"mcpServers": {"brain": {"type": "http", "url": brain_url}}}))
    return p


def build_cmd(mcp_config: Path, mode: str, max_turns: int, schema: dict | None = None) -> list[str]:
    cmd = ["claude", "-p", "--output-format", "json", "--no-session-persistence",
           "--strict-mcp-config", "--mcp-config", str(mcp_config), "--max-turns", str(max_turns)]
    if mode == "plan":   # read-only: only these built-in tools exist at all
        cmd += ["--tools", "Read,Glob,Grep", "--allowedTools", *PLAN_TOOLS]
        if schema:
            cmd += ["--json-schema", json.dumps(schema)]
    else:
        cmd += ["--permission-mode", "acceptEdits", "--allowedTools", *BUILD_TOOLS, "--disallowedTools", *DENY_TOOLS]
    return cmd


def clean_env() -> dict:
    """Claude must not see the GitHub token."""
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    return env


def run(prompt: str, cwd: Path, cmd: list[str], timeout: int) -> dict:
    """Prompt goes via stdin. Returns the parsed JSON result; raises RuntimeError on failure."""
    r = subprocess.run(cmd, input=prompt, cwd=cwd, env=clean_env(), capture_output=True, text=True, timeout=timeout)
    try:
        res = json.loads(r.stdout)
    except ValueError:
        raise RuntimeError(f"claude exit {r.returncode}, unparseable output: {(r.stdout + r.stderr)[-400:]}")
    if r.returncode != 0 or res.get("is_error"):
        raise RuntimeError(f"claude failed ({res.get('subtype')}): {str(res.get('result'))[:400]}")
    return res
