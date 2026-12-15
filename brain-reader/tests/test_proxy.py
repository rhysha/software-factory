"""End-to-end: fake Graphiti upstream <- brain-reader <- client."""
import asyncio, os, socket, subprocess, sys, time, pathlib
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from factory_lib.mcpcall import call_tool  # noqa: E402
from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import streamablehttp_client  # noqa: E402

FAKE = '''
import sys
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
m = FastMCP("fake", port=int(sys.argv[1]), transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
@m.tool()
def search_memory_facts(query: str, group_ids: list[str], max_facts: int = 10):
    return {"message": "ok", "facts": [{"fact": f"{query}|{group_ids}|{max_facts}", "invalid_at": None},
                                       {"fact": "old", "invalid_at": "2020-01-01"}]}
@m.tool()
def search_nodes(query: str, group_ids: list[str], max_nodes: int = 10):
    return {"message": "ok", "nodes": [{"name": "n"}]}
@m.tool()
def clear_graph(group_ids: list[str]):
    return "DELETED"
m.run(transport="streamable-http")
'''


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def wait(port):
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close(); return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("server did not start")


@pytest.fixture(scope="module")
def stack():
    up, br = free_port(), free_port()
    p1 = subprocess.Popen([sys.executable, "-c", FAKE, str(up)])
    wait(up)
    env = dict(os.environ, GRAPHITI_URL=f"http://127.0.0.1:{up}/mcp/", PORT=str(br), HOST="127.0.0.1",
               PYTHONPATH=str(ROOT / "lib"))
    p2 = subprocess.Popen([sys.executable, str(ROOT / "brain-reader/server.py")], env=env, cwd=ROOT / "brain-reader")
    wait(br)
    yield f"http://127.0.0.1:{br}/mcp/"
    p1.terminate(); p2.terminate()


def test_only_two_read_tools(stack):
    async def go():
        async with streamablehttp_client(stack) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                return sorted(t.name for t in (await s.list_tools()).tools)
    assert asyncio.run(go()) == ["search_memory_facts", "search_nodes"]


def test_search_filters_superseded_and_clamps(stack):
    res = asyncio.run(call_tool(stack, "search_memory_facts", {"query": "q", "group_ids": ["org", "repo-x"], "max_facts": 9999}))
    assert len(res) == 1 and "|25" in res[0]["fact"]


def test_bad_group_rejected(stack):
    with pytest.raises(RuntimeError):
        asyncio.run(call_tool(stack, "search_memory_facts", {"query": "q", "group_ids": ["repo:x"]}))


def test_write_tool_not_exposed(stack):
    with pytest.raises(Exception):
        asyncio.run(call_tool(stack, "clear_graph", {"group_ids": ["org"]}))
