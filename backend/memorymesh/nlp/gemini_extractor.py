"""Optional: Gemini-backed claim extraction for free-form text (needs `pip install google-genai` and GEMINI_API_KEY).

Same interface as RuleExtractor: `extract(text, ref) -> (claims, unparsed)`. Uses Gemini's structured output (a JSON schema),
so the reply is validated JSON, not free text that has to be scraped.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Any, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from memorymesh.core.models import Claim, canon, parse_iso

DEFAULT_MODEL = "gemini-2.5-flash"

PROMPT = """Extract the factual claims in the text as structured data.
- subject: the entity (e.g. "Server A"). attribute: snake_case slot. Use '<family>_version' for software versions
  (python_version), and 'location', 'employer', 'role', 'owner', 'status', 'memory', 'port'.
- marker: 'change' if the WORLD changed (migrated, moved, upgraded, replaced); 'correction' if an earlier value was
  WRONG ("actually", "not X"); 'now' for "currently"; otherwise 'none'.
- tense: 'past' for history ("previously used"), 'future' for planned changes, else 'present'.
- valid_from / valid_to: ISO dates when stated, else empty. Resolve relative dates against the reference date.
- context: scope words such as staging or production.
- negated: true for "is NOT" / "no longer".
Return an empty list if the text contains no factual claim.
Reference date: {ref}
Text: {text}"""


class _ClaimOut(BaseModel):
    subject: str
    attribute: str
    value: str
    negated: bool = False
    tense: Literal["present", "past", "future"] = "present"
    marker: Literal["none", "change", "correction", "now"] = "none"
    valid_from: str = ""
    valid_to: str = ""
    context: List[str] = Field(default_factory=list)


class GeminiExtractor:
    name = "gemini"

    def __init__(self, model: Optional[str] = None, client: Any = None):
        self.model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
        if client is None:
            from google import genai  # lazy: the core engine never needs the SDK

            client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        self.client = client

    def _ask(self, text: str, ref: datetime) -> List[_ClaimOut]:
        from google.genai import types

        resp = self.client.models.generate_content(
            model=self.model,
            contents=PROMPT.format(ref=ref.date().isoformat(), text=text),
            config=types.GenerateContentConfig(
                response_mime_type="application/json", response_schema=list[_ClaimOut], temperature=0.0
            ),
        )
        parsed = getattr(resp, "parsed", None)
        if parsed:
            return [p if isinstance(p, _ClaimOut) else _ClaimOut(**p) for p in parsed]
        import json

        return [_ClaimOut(**item) for item in json.loads(resp.text or "[]")]

    def extract(self, text: str, ref: datetime) -> Tuple[List[Claim], List[str]]:
        try:
            items = self._ask(text, ref)
        except Exception as e:  # network / quota / malformed reply: report instead of crashing ingest
            return [], [f"{text}  [gemini extraction failed: {type(e).__name__}]"]
        out: List[Claim] = []
        for it in items:
            vf, vt = parse_iso(it.valid_from or None), parse_iso(it.valid_to or None)
            implicit_end = False
            # same defaults as the rule extractor: an undated claim is anchored to when it was observed
            if it.tense == "present" and vf is None:
                vf = ref
            elif it.tense == "past" and vf is None and vt is None:
                vt, implicit_end = ref, True
            elif it.tense == "future" and vf is None:
                vf = ref + timedelta(days=1)
            out.append(
                Claim(
                    subject=it.subject,
                    attribute=canon(it.attribute).replace(" ", "_")
                    if not it.attribute.startswith("opinion:")
                    else it.attribute,
                    value=str(it.value),
                    negated=it.negated,
                    tense=it.tense,
                    valid_from=vf,
                    valid_to=vt,
                    explicit_from=bool(it.valid_from),
                    implicit_end=implicit_end,
                    marker=None if it.marker == "none" else it.marker,
                    context=list(it.context),
                    sentence=text,
                )
            )
        return out, ([] if out else [text])


LLMExtractor = GeminiExtractor  # backwards-compatible name
