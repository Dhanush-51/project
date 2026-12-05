"""Entity-name similarity: decide whether two names plausibly refer to the same thing. Pure stdlib (difflib).

Deliberately conservative, because a wrong merge silently corrupts memory while a missed merge only costs a duplicate:
- *identifier* tokens (<=2 characters, or containing a digit: the "A" in "Server A", "v2", "node10") must match exactly,
  so "Server A" never merges with "Server B";
- abbreviations are expanded first ("srv-a" == "server a");
- otherwise only typo-level differences between the remaining words merge ("Dublin Gatway" ~ "Dublin Gateway").
Weaker matches are returned as *suggestions* for a human to confirm, never merged automatically.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import List, Tuple

ABBREV = {
    "srv": "server",
    "svr": "server",
    "serv": "server",
    "svc": "service",
    "svcs": "services",
    "gw": "gateway",
    "db": "database",
    "cfg": "config",
    "env": "environment",
    "mgr": "manager",
    "dept": "department",
    "eng": "engineering",
    "nw": "network",
    "k8s": "kubernetes",
}
AUTO_THRESHOLD = 0.88  # typo-level: merged automatically
SUGGEST_THRESHOLD = 0.72  # worth a human's glance


def tokens(name: str) -> Tuple[str, ...]:
    """Lower-cased words: camelCase split, separators dropped, abbreviations expanded."""
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name.strip())
    words = [w for w in re.split(r"[^a-z0-9]+", spaced.lower()) if w]
    if words and words[0] in ("the", "our", "a", "an") and len(words) > 1:
        words = words[1:]
    return tuple(ABBREV.get(w, w) for w in words)


def is_identifier(tok: str) -> bool:
    return len(tok) <= 2 or any(ch.isdigit() for ch in tok)


def identifiers(toks: Tuple[str, ...]) -> Tuple[str, ...]:
    return tuple(sorted(t for t in toks if is_identifier(t)))


def similarity(a: str, b: str) -> Tuple[float, str]:
    """(score 0..1, human-readable reason). 0 when identifiers differ."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0, ""
    if ta == tb:
        return 1.0, "same words after normalising separators and abbreviations"
    if identifiers(ta) != identifiers(tb):
        return 0.0, ""
    wa = " ".join(t for t in ta if not is_identifier(t))
    wb = " ".join(t for t in tb if not is_identifier(t))
    if not wa or not wb or min(len(wa), len(wb)) < 4:
        return 0.0, ""
    ratio = SequenceMatcher(None, wa, wb).ratio()
    return round(ratio, 3), f"names differ by {round((1 - ratio) * 100)}% of their letters"


def best_match(name: str, candidates: List[Tuple[str, str]], threshold: float = AUTO_THRESHOLD):
    """Best (key, display, score, reason) among (key, display) candidates at or above `threshold`, else None.
    Ties are ambiguous and return None: never guess between two equally good merges."""
    scored = []
    for key, disp in candidates:
        s, why = similarity(name, disp)
        if s >= threshold:
            scored.append((s, key, disp, why))
    if not scored:
        return None
    scored.sort(reverse=True)
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.02:
        return None
    s, key, disp, why = scored[0]
    return key, disp, s, why
