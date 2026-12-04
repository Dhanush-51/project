"""Question-shape patterns (profile / diff)."""

from __future__ import annotations

import re

PROFILE_RE = re.compile(
    r"^\s*(?:tell me (?:everything )?about|what (?:do|can) (?:we|you|i) know about|summary of|"
    r"summari[sz]e|profile of|overview of|everything (?:about|on)|describe)\s+(?P<rest>.+?)\s*\??\s*$",
    re.I,
)
DIFF_RE = re.compile(
    r"\b(?:what (?:has |have )?changed|what(?:'s| is) new|changes? (?:to|for|in|since|between)|"
    r"diff(?:erence)?\b|what(?:'s| is| was) updated)",
    re.I,
)
