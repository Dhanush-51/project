"""Entity and attribute resolution for a free-text question."""

from __future__ import annotations

from typing import Dict, List, Optional

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import canon
from memorymesh.core.schema import SPECS, spec_for
from memorymesh.query.text import STOP, toks


def find_subject(mesh: MemoryMesh, question: str) -> Optional[str]:
    """Longest known entity name / alias that appears in the question (n-gram lookup, O(len(question)))."""
    words = canon(question).split()
    for n in range(min(6, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            g = " ".join(words[i : i + n])
            key = mesh.aliases.get(g, g)
            if key in mesh.entities:
                return key
    if mesh.p.fuzzy_entities:  # second pass: abbreviation / typo variants ("srv-a" for "Server A")
        for n in range(min(4, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                gram = words[i : i + n]
                if all(w in STOP for w in gram):
                    continue
                key = mesh._resolve(" ".join(gram))
                if key in mesh.entities:
                    return key
    return None


def pick_attributes(mesh: MemoryMesh, subj: str, q: set) -> List[str]:
    scores: Dict[str, float] = {}
    for m in mesh.memories_of(subj):
        kw = set(toks(m.attribute.replace("_", " ").replace(":", " "))) | {
            toks(k)[0] for k in spec_for(m.attribute).keywords
        }
        s = len(q & kw) - 0.0
        s += 0.5 * len(q & set(toks(m.value)))
        if s > scores.get(m.attribute, 0):
            scores[m.attribute] = s
    if not scores or max(scores.values()) <= 0:
        return []
    top = max(scores.values())
    return [a for a, s in scores.items() if s == top]


GENERIC_KEYWORDS = {"do", "run", "runs", "use", "uses", "using", "tool", "tools", "depend", "up", "down"}


def asked_attributes(q: set) -> List[str]:
    """Schema attributes the question is evidently about (by their everyday words), whether or not an entity has them."""
    out = []
    for attr, spec in SPECS.items():
        kws = {toks(k)[0] for k in spec.keywords if k not in GENERIC_KEYWORDS}
        if q & kws or q & set(toks(attr.replace("_", " "))):
            out.append(attr)
    return out
