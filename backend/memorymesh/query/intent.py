"""Is the user telling the memory something, or asking it something?"""

from __future__ import annotations

import re

QUESTION_START = re.compile(
    r"^(what|where|who|which|when|how|why|does|do|did|is|are|was|were|can|could|has|have|tell me)\b", re.I
)


def is_question(text: str) -> bool:
    text = text.strip()
    return text.endswith("?") or bool(QUESTION_START.match(text))
