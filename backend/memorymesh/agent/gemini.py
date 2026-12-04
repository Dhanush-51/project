"""Gemini as the model that uses MemoryMesh: a tool-calling loop over an MCP session.

    export GEMINI_API_KEY=...        (or GOOGLE_API_KEY; get one at https://aistudio.google.com/apikey)

The loop is explicit (no SDK auto-calling) so every tool call the model makes is recorded and can be checked.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import _mcp_utils, errors, types
from mcp import ClientSession

from memorymesh.agent.mcp_client import unwrap

DEFAULT_MODEL = "gemini-2.5-flash"
RETRYABLE = {429, 500, 502, 503, 504}


def api_key() -> Optional[str]:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")


def default_model() -> str:
    return os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL


class GeminiAgent:
    """One conversation: user prompt -> (model <-> MemoryMesh tools)* -> final text."""

    def __init__(
        self,
        session: ClientSession,
        instructions: str = "",
        model: Optional[str] = None,
        client: Optional[genai.Client] = None,
        max_turns: int = 8,
        retries: int = 4,
    ):
        self.session = session
        self.instructions = instructions
        self.model = model or default_model()
        self.client = client or genai.Client(api_key=api_key())
        self.max_turns = max_turns
        self.retries = retries
        self._tool: Optional[types.Tool] = None

    async def _declarations(self) -> types.Tool:
        if self._tool is None:
            tools = (await self.session.list_tools()).tools
            decls: List[Any] = []
            for t in tools:
                decls.extend(_mcp_utils.mcp_to_gemini_tool(t).function_declarations or [])
            self._tool = types.Tool(function_declarations=decls)
        return self._tool

    async def _generate(self, contents, config):
        for attempt in range(self.retries + 1):
            try:
                return await self.client.aio.models.generate_content(model=self.model, contents=contents, config=config)
            except errors.APIError as e:
                if getattr(e, "code", None) in RETRYABLE and attempt < self.retries:
                    await asyncio.sleep(2**attempt)
                    continue
                raise

    async def run(self, prompt: str) -> Dict[str, Any]:
        config = types.GenerateContentConfig(
            system_instruction=self.instructions or None,
            tools=[await self._declarations()],
            temperature=0.0,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        contents: List[types.Content] = [types.Content(role="user", parts=[types.Part(text=prompt)])]
        out: Dict[str, Any] = {"text": "", "tools": [], "turns": 0, "error": None}
        for turn in range(1, self.max_turns + 1):
            out["turns"] = turn
            resp = await self._generate(contents, config)
            if not resp.candidates or not resp.candidates[0].content:
                reason = resp.candidates[0].finish_reason if resp.candidates else "no candidates"
                out["error"] = f"model returned no content ({reason})"
                return out
            content = resp.candidates[0].content
            contents.append(content)  # keep the model turn verbatim (thought signatures must round-trip)
            calls = [p.function_call for p in (content.parts or []) if p.function_call]
            if not calls:
                out["text"] = "".join(p.text or "" for p in (content.parts or []) if p.text and not p.thought).strip()
                return out
            replies = []
            for fc in calls:
                args = dict(fc.args or {})
                out["tools"].append({"name": fc.name, "input": args})
                res = await self.session.call_tool(fc.name, args)
                payload = {"error": res.content[0].text} if res.isError else unwrap(res)
                replies.append(types.Part.from_function_response(name=fc.name, response={"result": payload}))
            contents.append(types.Content(role="user", parts=replies))
        out["error"] = f"stopped after {self.max_turns} turns without a final answer"
        return out
