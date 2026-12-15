"""Tiny MCP client helper: call one tool on a streamable-HTTP MCP server."""
import json
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def parse_result(res: Any) -> Any:
    """Prefer structuredContent; else JSON-decode the first text block; else raw text."""
    if getattr(res, "isError", False):
        text = " ".join(getattr(c, "text", "") for c in res.content)
        raise RuntimeError(f"MCP tool error: {text[:500]}")
    sc = getattr(res, "structuredContent", None)
    if sc:
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    for c in res.content:
        t = getattr(c, "text", None)
        if t is not None:
            try:
                return json.loads(t)
            except ValueError:
                return t
    return None


async def call_tool(url: str, name: str, args: dict, timeout: float = 120) -> Any:
    async with streamablehttp_client(url, timeout=timeout) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool(name, args)
    return parse_result(res)  # outside the task group, so errors aren't wrapped
