"""Question tokenisation helpers."""

from __future__ import annotations

import re
from typing import List

STOP = {
    "what",
    "which",
    "who",
    "where",
    "when",
    "does",
    "do",
    "did",
    "is",
    "are",
    "was",
    "were",
    "the",
    "a",
    "an",
    "of",
    "in",
    "on",
    "at",
    "for",
    "to",
    "and",
    "it",
    "its",
    "now",
    "currently",
    "current",
    "version",
    "tell",
    "me",
    "about",
    "why",
    "how",
    "as",
    "by",
    "with",
}
HISTORY_WORDS = ("history", "timeline", "over time", "used to", "previous", "before", "ever", "since when", "changed")


def toks(s: str) -> List[str]:
    return [t[:-1] if len(t) > 3 and t.endswith("s") else t for t in re.findall(r"[a-z0-9]+", s.lower())]
