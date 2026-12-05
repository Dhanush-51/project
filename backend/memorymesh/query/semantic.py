"""Find an entity from a description instead of its exact name: "that box in Dublin", "the machine on 3.12".

Each entity becomes a small document (its names plus every attribute and value it holds); the question is compared with
those documents by cosine similarity of TF-IDF vectors. The default embedder is a hashed bag of words and character
trigrams: standard library only, deterministic, no network. An optional Gemini embedder is available
(`MEMORYMESH_EMBEDDER=gemini`, needs `google-genai` and a key) and plugs into the same interface.

Honest scope: lexical, not truly semantic. It resolves descriptions that share words, values or word-stems with what is
stored ("Dublin", "3.12", "payments"); it will not link "the machine in the Irish capital" to Dublin.
"""

from __future__ import annotations

import math
import os
import re
import zlib
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Protocol, Sequence

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, DISPUTED
from memorymesh.core.schema import pretty_attr, spec_for
from memorymesh.query.text import STOP

Vector = Dict[int, float]
TOKEN = re.compile(r"[a-z]+|\d+(?:\.\d+)*")
EXTRA_STOP = {
    "that",
    "this",
    "there",
    "those",
    "these",
    "one",
    "thing",
    "box",
    "machine",
    "guy",
    "person",
    "which",
    # filler verbs: they say nothing about WHICH entity is meant
    "use",
    "using",
    "run",
    "running",
    "runs",
    "have",
    "has",
    "had",
    "get",
    "got",
    "show",
    "give",
    "find",
    "know",
}
COVERAGE_WEIGHT = 0.7  # blend of idf-weighted query coverage and cosine similarity
MIN_SCORE = 0.55  # below this, "no confident match"
MARGIN = 1.25  # the best match must beat the runner-up by this factor, else it is ambiguous


def stem(t: str) -> str:
    """Crude suffix stripping, applied identically to documents and queries (owner/owned/owns -> own)."""
    if t[0].isdigit():
        return t
    for suf in ("ing", "ed", "er", "es", "s"):
        if len(t) > len(suf) + 2 and t.endswith(suf):
            t = t[: -len(suf)]
            if len(t) > 3 and t[-1] == t[-2] and t[-1] not in "aeiouls":  # running -> runn -> run
                t = t[:-1]
            break
    if len(t) > 3 and t.endswith("e"):  # live / living -> liv
        t = t[:-1]
    return t


def words(text: str) -> List[str]:
    return [stem(t) for t in TOKEN.findall(text.lower())]


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str], idf: Optional[Dict[str, float]] = None) -> List[Vector]: ...


class HashingEmbedder:
    """Sparse hashed TF-IDF over words and character trigrams. Needs no model and no network."""

    name = "hashing"
    DIM = 1 << 15

    def _bucket(self, feature: str) -> int:
        return zlib.crc32(feature.encode("utf-8")) % self.DIM

    def embed(self, texts: Sequence[str], idf: Optional[Dict[str, float]] = None) -> List[Vector]:
        out: List[Vector] = []
        for text in texts:
            vec: Vector = {}
            for w in words(text):
                weight = (idf or {}).get(w, 1.0)
                vec[self._bucket("w:" + w)] = vec.get(self._bucket("w:" + w), 0.0) + weight
                if len(w) >= 5:  # trigrams give typo / morphology tolerance, at lower weight
                    for i in range(len(w) - 2):
                        h = self._bucket("c:" + w[i : i + 3])
                        vec[h] = vec.get(h, 0.0) + 0.25 * weight
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            out.append({k: v / norm for k, v in vec.items()})
        return out


class GeminiEmbedder:
    """Dense Gemini embeddings (optional). Untested against the real API here; see tests for the offline fake."""

    name = "gemini"

    def __init__(self, client=None, model: Optional[str] = None):
        if client is None:
            from google import genai

            client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        self.client = client
        self.model = model or os.environ.get("GEMINI_EMBED_MODEL") or "gemini-embedding-001"

    def embed(self, texts: Sequence[str], idf: Optional[Dict[str, float]] = None) -> List[Vector]:
        res = self.client.models.embed_content(model=self.model, contents=list(texts))
        out = []
        for e in res.embeddings:
            v = list(e.values)
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append({i: x / norm for i, x in enumerate(v)})
        return out


def make_embedder(kind: Optional[str] = None) -> Embedder:
    kind = (kind or os.environ.get("MEMORYMESH_EMBEDDER") or "hashing").lower()
    return GeminiEmbedder() if kind == "gemini" else HashingEmbedder()


def cosine(a: Vector, b: Vector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


def entity_document(mesh: MemoryMesh, key: str) -> str:
    names = [mesh.display(key)] + [a for a, t in mesh.aliases.items() if t == key]
    parts = names * 3  # the name should dominate
    seen_attrs = set()
    for m in mesh.memories_of(key):
        if m.status in (ACTIVE, DISPUTED):
            parts.append(f"{pretty_attr(m.attribute)} {m.value} {' '.join(m.context)}")
            seen_attrs.add(m.attribute)
    for attr in sorted(seen_attrs):  # the attribute's everyday words: "works" -> employer, "lives"/"hosted" -> location
        parts.extend(spec_for(attr).keywords)
    return " ".join(parts)


def _match(w: str, docwords: set) -> float:
    """1 for an exact word, 0.8 for a near-miss spelling (tokio ~ tokyo), else 0."""
    if w in docwords:
        return 1.0
    if len(w) >= 4 and not w[0].isdigit():
        for dw in docwords:
            if len(dw) >= 4 and dw[0] == w[0] and SequenceMatcher(None, w, dw).ratio() >= 0.8:
                return 0.8
    return 0.0


class EntityIndex:
    def __init__(self, mesh: MemoryMesh, embedder: Embedder):
        self.embedder = embedder
        self.keys = list(mesh.entities)
        docs = [entity_document(mesh, k) for k in self.keys]
        df: Dict[str, int] = {}
        for d in docs:
            for w in set(words(d)):
                df[w] = df.get(w, 0) + 1
        n = len(docs)
        self.idf = {w: math.log((n + 1) / (c + 1)) + 1.0 for w, c in df.items()}
        self.unseen = math.log(n + 1) + 1.0  # idf of a word no entity mentions: the most informative, and unmatched
        self.docwords = [set(words(d)) for d in docs]
        self.vectors = embedder.embed(docs, self.idf) if docs else []

    def search(self, query: str, k: int = 3) -> List[Dict[str, object]]:
        # a capitalised word that is not the first ("Oslo", "Initech") names something specific: an entity that does
        # not contain it cannot be the one meant, however well the other words match
        named = [
            stem(w.lower())
            for i, w in enumerate(re.findall(r"[A-Za-z0-9][A-Za-z0-9.]*", query))
            if i > 0 and w[0].isupper() and w.lower() not in STOP and w.lower() not in EXTRA_STOP
        ]
        raw = TOKEN.findall(query.lower())  # drop filler words BEFORE stemming ("machine" would become "machin")
        q = " ".join(w for w in raw if w not in STOP and w not in EXTRA_STOP)
        if not q.strip() or not self.vectors:
            return []
        qv = self.embedder.embed([q], self.idf)[0]
        qwords = list(dict.fromkeys(words(q)))
        weight = {w: self.idf.get(w, self.unseen) for w in qwords}
        total = sum(weight.values()) or 1.0
        scored = []
        for v, key, dw in zip(self.vectors, self.keys, self.docwords):
            if any(n not in dw for n in named):  # exact only: a near-miss on a name is another name, not a typo
                continue
            coverage = (
                sum(wt * _match(w, dw) for w, wt in weight.items()) / total
            )  # idf-weighted share of the question found
            scored.append((COVERAGE_WEIGHT * coverage + (1 - COVERAGE_WEIGHT) * cosine(qv, v), key))
        scored.sort(reverse=True)
        return [{"entity": key, "score": round(s, 3)} for s, key in scored[:k] if s > 0]


_EMBEDDER: Optional[Embedder] = None


def get_embedder() -> Embedder:
    global _EMBEDDER
    if _EMBEDDER is None:
        _EMBEDDER = make_embedder()
    return _EMBEDDER


def set_embedder(embedder: Optional[Embedder]) -> None:
    global _EMBEDDER
    _EMBEDDER = embedder


def _index_for(mesh: MemoryMesh) -> EntityIndex:
    emb = get_embedder()
    version = (emb.name, len(mesh.memories), mesh._n_dec, len(mesh.entities), len(mesh.aliases))
    cached = getattr(mesh, "_sem_cache", None)
    if cached is None or cached[0] != version:
        cached = (version, EntityIndex(mesh, emb))
        mesh._sem_cache = cached  # derived data: rebuilt automatically when memory changes, never persisted
    return cached[1]


def find_entities(mesh: MemoryMesh, text: str, k: int = 3) -> List[Dict[str, object]]:
    """Ranked entity candidates for a free-text description, each with its name and similarity."""
    hits = _index_for(mesh).search(text, k)
    for h in hits:
        h["name"] = mesh.display(str(h["entity"]))
    return hits


def confident_entity(mesh: MemoryMesh, text: str) -> Optional[Dict[str, object]]:
    """The single best entity if the match is strong AND clearly better than the runner-up, else None."""
    hits = find_entities(mesh, text, 2)
    if not hits or float(hits[0]["score"]) < MIN_SCORE:
        return None
    if len(hits) > 1 and float(hits[0]["score"]) < MARGIN * float(hits[1]["score"]):
        return None
    return hits[0]
