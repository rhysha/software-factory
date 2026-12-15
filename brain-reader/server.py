"""brain-reader: search-only MCP proxy in front of Graphiti.

Graphiti MCP has no auth and no read-only mode, so agents talk ONLY to this
proxy. It exposes exactly two tools (search_memory_facts, search_nodes), forces
group ids into the {org, repo-<name>} allowlist, caps result size and hides
facts that were already invalidated. Write/delete tools are not proxied.
"""
import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from factory_lib.mcpcall import call_tool
from policy import PolicyError, clamp_max, clean_query, drop_superseded, validate_groups

UPSTREAM = os.environ.get("GRAPHITI_URL", "http://graphiti-mcp:8000/mcp/")

# ASSUMPTION: the service sits on a private docker network, so Host-header
# (DNS-rebinding) checks are disabled; otherwise "Host: brain-reader" is rejected.
mcp = FastMCP(
    "brain-reader",
    instructions="Read-only team memory. Groups: 'org' and 'repo-<name>'.",
    host=os.environ.get("HOST", "0.0.0.0"),
    port=int(os.environ.get("PORT", "8080")),
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _facts(raw) -> list[dict]:
    if isinstance(raw, dict):
        raw = raw.get("facts") or raw.get("nodes") or []
    return raw if isinstance(raw, list) else []


@mcp.tool()
async def search_memory_facts(query: str, group_ids: list[str], max_facts: int = 10) -> list[dict]:
    """Search facts. group_ids must be from: 'org', 'repo-<name>'."""
    gids = validate_groups(group_ids)
    raw = await call_tool(UPSTREAM, "search_memory_facts",
                          {"query": clean_query(query), "group_ids": gids, "max_facts": clamp_max(max_facts)})
    return drop_superseded(_facts(raw))


@mcp.tool()
async def search_nodes(query: str, group_ids: list[str], max_nodes: int = 10) -> list[dict]:
    """Search entities. group_ids must be from: 'org', 'repo-<name>'."""
    gids = validate_groups(group_ids)
    raw = await call_tool(UPSTREAM, "search_nodes",
                          {"query": clean_query(query), "group_ids": gids, "max_nodes": clamp_max(max_nodes)})
    return _facts(raw)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
