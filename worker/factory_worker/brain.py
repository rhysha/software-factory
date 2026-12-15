"""Fetch org + repo facts from brain-reader (never from Graphiti directly)."""
import asyncio
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
from factory_lib.mcpcall import call_tool  # noqa: E402


def repo_group(repo: str) -> str:
    return "repo-" + re.sub(r"[^A-Za-z0-9_-]", "-", repo.rsplit("/", 1)[-1])


def format_facts(facts: list[dict]) -> str:
    lines = []
    for f in facts:
        text = f.get("fact") or f.get("summary") or f.get("name")
        if text:
            when = f.get("valid_at") or f.get("created_at") or ""
            lines.append(f"- {text}" + (f"  (as of {str(when)[:10]})" if when else ""))
    return "\n".join(lines)


def fetch(url: str, repo: str, query: str, max_facts: int = 12) -> str:
    """Markdown of relevant facts, or a note when the brain is unreachable (builds still proceed)."""
    try:
        facts = asyncio.run(call_tool(url, "search_memory_facts",
                                      {"query": query[:500], "group_ids": ["org", repo_group(repo)], "max_facts": max_facts},
                                      timeout=30))
        return format_facts(facts if isinstance(facts, list) else []) or "(no relevant facts yet)"
    except Exception as e:  # noqa: BLE001
        return f"(brain unavailable: {type(e).__name__})"
