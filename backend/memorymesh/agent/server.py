"""MemoryMesh as an MCP server: long-term, conflict-aware memory that any MCP-capable AI agent can use.

    python -m memorymesh mcp            (stdio; any MCP client can launch it: Gemini CLI, Cursor, your own agent)

The AI does the language understanding (it extracts structured claims); MemoryMesh does the belief revision:
replace / modify / coexist / reinforce / reject / dispute, with temporal validity, provenance and confidence.
State lives in the same JSON files as the web UI (MEMORYMESH_DATA), so you can watch the agent's memory in the browser.
Every tool takes an optional `namespace` (an isolated memory per user/agent); MEMORYMESH_NAMESPACE sets the default.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Annotated, List, Optional

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from memorymesh.agent.tools import AgentTools, ClaimIn
from memorymesh.api.config import Settings
from memorymesh.api.service import MeshService

INSTRUCTIONS = """\
MemoryMesh is your long-term memory. It tracks WHAT IS TRUE NOW, WHAT USED TO BE TRUE, WHO SAID SO, and HOW SURE it is.
It never just appends: a new fact may replace, refine, coexist with, reinforce, or be rejected against what is stored.

WHEN TO READ
- Before answering anything about a person, system, project or preference you may have been told before, call
  `agent_context` (best: compact, token-budgeted) or `recall_fact` (exact entity + attribute) FIRST.
- State values plainly only if they are 'current' and the confidence is high. If the result says DISPUTED, STALE or
  needs_review, say so instead of guessing. Historical values are history, never the present. A value listed under
  `corrected_values` was WRONG, not history.
- Use `what_changed` for 'what's new since …' and `recall_fact(as_of=…)` for 'what was it in March?'.
- If you only have a description ('the box in Dublin'), call `find_entity` first; do not guess an entity.

WHEN TO WRITE (call `remember_claims`)
- When the user states a fact, or a tool/document you trust reveals one. Extract each fact as a structured claim:
  subject (stable name), attribute (reuse names from `list_attributes`), value.
- Set `marker='change'` when the WORLD changed (migrated, moved, upgraded, replaced). The old value becomes history.
- Set `marker='correction'` when the earlier value was WRONG ('actually…', 'I mis-stated'). It is invalidated, not archived.
- Put the world-time in `valid_from` when stated ('migrated in March 2024'), not the time you heard it.
- Use `context=['staging']` for scoped facts (they coexist with other scopes). Use `because` for dependencies.
- ALWAYS name the `source` honestly ('user', 'wiki', 'monitoring', 'slack-rumor'…). Unknown sources start at a neutral trust;
  `set_source_trust` records how reliable one is. Do not launder weak rumours through the 'user' source.
- Read the returned `meaning` of each decision. REJECT means your claim was NOT adopted; DISPUTE means unresolved.
  If something needs attention, tell the user.

ENTITIES: reuse the exact same name for the same thing. Obvious variants ('srv-a' for 'Server A') are merged automatically and
reported as `entity_merges`; for anything less obvious call `add_alias`. `list_entities` shows possible duplicates.

NAMESPACES: when you serve more than one user, team or project, pass `namespace='user:<id>'` on EVERY call. Memories never
cross namespaces. Never store one person's facts in another's namespace.

REVIEW: when a fact's premise changed, `review_queue` lists dependants to re-confirm; use `resolve_review`.
"""

NS = Annotated[
    str,
    Field(description="Isolated memory to use, e.g. 'user:alice'. Empty = the default memory. Same on every call."),
]


def build_server(service: Optional[MeshService] = None) -> FastMCP:
    svc = service or MeshService(replace(Settings(), save_debounce_s=0.0))
    tools = AgentTools(svc)
    mcp = FastMCP("memorymesh", instructions=INSTRUCTIONS, log_level="WARNING")

    @mcp.tool()
    def remember_claims(
        claims: Annotated[List[ClaimIn], Field(description="One structured claim per fact you extracted.")],
        source: Annotated[
            str, Field(description="Who/what this information came from, e.g. 'user', 'wiki', 'monitoring'.")
        ],
        observed_at: Annotated[str, Field(description="ISO timestamp you learned it. Empty = now/latest.")] = "",
        context: Annotated[
            List[str], Field(description="Scope tags applied to every claim, e.g. ['staging']. Empty for none.")
        ] = [],  # noqa: B006  (pydantic copies defaults; kept non-nullable so schema descriptions survive)
        quote: Annotated[str, Field(description="The original sentence, kept as provenance.")] = "",
        namespace: NS = "",
    ) -> dict:
        """Store facts with belief revision. Decides replace/modify/coexist/reinforce/reject/dispute per claim,
        keeps old values as history, and returns what it decided and why."""
        with tools.namespace(namespace):
            return tools.remember_claims(claims, source, observed_at or None, context or None, quote)

    @mcp.tool()
    def remember_text(
        text: Annotated[str, Field(description="One plain statement, e.g. 'Server A uses Python 3.10.'")],
        source: Annotated[str, Field(description="Who/what this came from, e.g. 'wiki'.")],
        observed_at: Annotated[str, Field(description="ISO timestamp you learned it. Empty = now.")] = "",
        context: Annotated[List[str], Field(description="Scope tags, e.g. ['staging']. Empty for none.")] = [],  # noqa: B006
        namespace: NS = "",
    ) -> dict:
        """Fallback: store a plain English statement using the built-in rule parser. Prefer remember_claims
        (you understand language far better than the rule parser)."""
        with tools.namespace(namespace):
            return tools.remember_text(text, source, observed_at or None, context or None)

    @mcp.tool()
    def recall_fact(
        entity: Annotated[str, Field(description="e.g. 'Server A'")],
        attribute: Annotated[str, Field(description="e.g. 'python_version' (see list_attributes)")],
        as_of: Annotated[str, Field(description="ISO date to time-travel to. Empty for now.")] = "",
        context: Annotated[List[str], Field(description="e.g. ['staging']. Empty for the unscoped value.")] = [],  # noqa: B006
        namespace: NS = "",
    ) -> dict:
        """Exact lookup of one attribute: the current value(s) with confidence and sources, plus full history,
        rejected claims and values that a correction showed were never true. Includes `guidance` on what you may safely assert."""
        with tools.namespace(namespace):
            return tools.recall_fact(entity, attribute, as_of or None, context or None)

    @mcp.tool()
    def recall(
        question: Annotated[str, Field(description="Natural language, e.g. 'Where is Server A hosted?'")],
        as_of: Annotated[str, Field(description="ISO date to time-travel to. Empty for now.")] = "",
        context: Annotated[List[str], Field(description="e.g. ['staging']. Empty for none.")] = [],  # noqa: B006
        namespace: NS = "",
    ) -> dict:
        """Natural-language lookup; also answers 'tell me about X' and 'what changed for X since DATE'.
        Descriptions like 'the box in Dublin' are matched to an entity and flagged as interpreted."""
        with tools.namespace(namespace):
            return tools.recall(question, as_of or None, context or None)

    @mcp.tool()
    def profile(
        entity: str, as_of: Annotated[str, Field(description="ISO date. Empty for now.")] = "", namespace: NS = ""
    ) -> dict:
        """Everything currently believed about an entity, with health flags (disputed / stale / needs review)."""
        with tools.namespace(namespace):
            return tools.profile(entity, as_of or None)

    @mcp.tool()
    def what_changed(
        since: Annotated[str, Field(description="ISO date")],
        entity: Annotated[str, Field(description="Empty for all entities")] = "",
        until: Annotated[str, Field(description="ISO date. Empty for now.")] = "",
        namespace: NS = "",
    ) -> dict:
        """Typed change feed (changed / new / ended) with when and who said so."""
        with tools.namespace(namespace):
            return tools.what_changed(since, entity or None, until or None)

    @mcp.tool()
    def agent_context(
        question: Annotated[
            str, Field(description="The user's question, to focus on the right entity. May be empty.")
        ] = "",
        entity: Annotated[str, Field(description="Entity name to focus on. May be empty.")] = "",
        max_tokens: Annotated[int, Field(ge=60, le=4000)] = 400,
        namespace: NS = "",
    ) -> dict:
        """The best first call: a compact, token-budgeted briefing of what you may assert and what you must hedge,
        with disputes and stale facts listed first."""
        with tools.namespace(namespace):
            return tools.agent_context(question or None, entity or None, max_tokens)

    @mcp.tool()
    def find_entity(
        description: Annotated[str, Field(description="How the user referred to it, e.g. 'the box in Dublin'.")],
        namespace: NS = "",
    ) -> dict:
        """Which known entity does a description refer to? Returns ranked candidates with similarity scores."""
        with tools.namespace(namespace):
            return tools.find_entity(description)

    @mcp.tool()
    def list_entities(namespace: NS = "") -> dict:
        """Known entities with their aliases, automatic merges, and possible duplicates a human should judge."""
        with tools.namespace(namespace):
            return tools.list_entities()

    @mcp.tool()
    def add_alias(
        alias: Annotated[str, Field(description="The other name, e.g. 'the Dublin box'.")],
        entity: Annotated[str, Field(description="The canonical entity it refers to, e.g. 'Server A'.")],
        namespace: NS = "",
    ) -> dict:
        """Declare that two names are the same entity. Memories already stored under the alias move across; if that
        leaves two conflicting values they are marked DISPUTED, never silently merged."""
        with tools.namespace(namespace):
            return tools.add_alias(alias, entity)

    @mcp.tool()
    def explain_memory(memory_id: str, namespace: NS = "") -> dict:
        """Why is this believed? Sources, scores, the decisions that shaped it, and what evidence would flip it."""
        with tools.namespace(namespace):
            return tools.explain_memory(memory_id)

    @mcp.tool()
    def review_queue(namespace: NS = "") -> dict:
        """Dependent facts whose premise changed, and unresolved disputes."""
        with tools.namespace(namespace):
            return tools.review_queue()

    @mcp.tool()
    def resolve_review(
        memory_id: str,
        keep: Annotated[bool, Field(description="True = re-confirmed, False = invalidate")],
        namespace: NS = "",
    ) -> dict:
        """Settle a review item after checking with the user or a trusted source."""
        with tools.namespace(namespace):
            return tools.resolve_review(memory_id, keep)

    @mcp.tool()
    def list_attributes(namespace: NS = "") -> dict:
        """The attribute vocabulary (and whether each takes one value or many). Call before remember_claims."""
        with tools.namespace(namespace):
            return tools.list_attributes()

    @mcp.tool()
    def list_sources(namespace: NS = "") -> dict:
        """Known sources and their learned trust (0-1)."""
        with tools.namespace(namespace):
            return tools.list_sources()

    @mcp.tool()
    def set_source_trust(
        name: str, trust: Annotated[float, Field(ge=0, le=1)], kind: str = "unknown", namespace: NS = ""
    ) -> dict:
        """Set how reliable a source is (e.g. monitoring 0.95, wiki 0.65, slack-rumor 0.35)."""
        with tools.namespace(namespace):
            return tools.set_source_trust(name, trust, kind)

    @mcp.tool()
    def list_namespaces() -> dict:
        """All isolated memories (namespaces) that exist, with their sizes."""
        return tools.list_namespaces()

    @mcp.prompt()
    def memory_protocol() -> str:
        """The recommended read/write protocol for an agent using this memory."""
        return INSTRUCTIONS

    return mcp


def main() -> None:
    build_server().run()  # stdio


if __name__ == "__main__":
    main()
