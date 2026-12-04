"""Small helpers for talking to the MemoryMesh MCP server over stdio (used by the demo, the live test and tests)."""

from __future__ import annotations

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BACKEND = Path(__file__).resolve().parents[2]


def unwrap(result) -> Dict[str, Any]:
    """MCP tool result -> plain dict (structured content when present, else the JSON text)."""
    sc = getattr(result, "structuredContent", None)
    if sc:
        return sc["result"] if set(sc) == {"result"} and isinstance(sc["result"], dict) else sc
    return json.loads(result.content[0].text)


async def call(session: ClientSession, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    res = await session.call_tool(name, args)
    if res.isError:
        raise RuntimeError(f"{name}: {res.content[0].text}")
    return unwrap(res)


@asynccontextmanager
async def connect(data_dir: Optional[str] = None) -> AsyncIterator[ClientSession]:
    """Spawn `python -m memorymesh mcp` as a subprocess and yield an initialised client session."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if data_dir:
        env["MEMORYMESH_DATA"] = str(data_dir)
    params = StdioServerParameters(command=sys.executable, args=["-m", "memorymesh", "mcp"], env=env, cwd=str(BACKEND))
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        init = await session.initialize()
        session.server_instructions = init.instructions  # type: ignore[attr-defined]
        session.server_name = init.serverInfo.name  # type: ignore[attr-defined]
        yield session
