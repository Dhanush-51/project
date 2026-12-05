"""How well can an entity be found from a description?   python -m memorymesh semantic-eval

Hand-written world (6 entities) and queries (written by me, so read the numbers as a smoke test, not a benchmark).
`DEV` queries were used while tuning the scoring; `HELD_OUT` queries were written first and never used to tune.
`NEGATIVE` queries describe things that do not exist: the right answer is "no confident match".
Baseline = the exact-name lookup used before the semantic fallback existed.
"""

from __future__ import annotations

import sys
from typing import Dict, List, Optional, Tuple

from memorymesh.core.engine import MemoryMesh
from memorymesh.query.lookup import find_subject
from memorymesh.query.semantic import confident_entity

STREAM = [
    ("Server A uses Python 3.12.", "2024-01-01"),
    ("Server A is hosted in Dublin.", "2024-01-01"),
    ("Server A has 32 GB of memory.", "2024-01-01"),
    ("Server A is owned by Carol.", "2024-01-01"),
    ("Server B uses Python 3.9.", "2024-01-01"),
    ("Server B is hosted in Tokyo.", "2024-01-01"),
    ("Server B has 16 GB of memory.", "2024-01-01"),
    ("Server B is owned by Dave.", "2024-01-01"),
    ("The payments gateway is hosted in Paris.", "2024-01-01"),
    ("The payments gateway is up.", "2024-01-01"),
    ("The payments gateway listens on port 8443.", "2024-01-01"),
    ("The payments gateway is owned by Erin.", "2024-01-01"),
    ("Alice works at Acme.", "2024-01-01"),
    ("Alice lives in Berlin.", "2024-01-01"),
    ("Alice is an engineer.", "2024-01-01"),
    ("Bob works at Globex.", "2024-01-01"),
    ("Bob lives in Austin.", "2024-01-01"),
    ("Bob is a designer.", "2024-01-01"),
    ("The deploy script uses Python 3.10.", "2024-01-01"),
]

DEV: List[Tuple[str, str]] = [
    ("the server in Tokyo", "Server B"),
    ("that box in Dublin", "Server A"),
    ("the machine with 16 GB", "Server B"),
    ("who works at Acme", "Alice"),
    ("the one on port 8443", "Payments gateway"),
    ("the host in Paris", "Payments gateway"),
    ("the designer", "Bob"),
    ("the script using Python 3.10", "Deploy script"),
    ("the machine owned by Dave", "Server B"),
    ("the engineer in Berlin", "Alice"),
]
HELD_OUT: List[Tuple[str, str]] = [
    ("the box running python 3.12", "Server A"),
    ("who is at Globex", "Bob"),
    ("machine with 32 GB of memory", "Server A"),
    ("the payment gateway status", "Payments gateway"),
    ("the person living in Austin", "Bob"),
    ("server in tokio", "Server B"),
    ("the service Erin owns", "Payments gateway"),
    ("the one in Dublin running python 3.12", "Server A"),
    ("who works at Acme in Berlin", "Alice"),
    ("the deploy thing", "Deploy script"),
]
DEV_NEGATIVE: List[str] = ["the router in Madrid", "who owns the warehouse", "the coffee printer"]

# Written after the veto rule and run once: the cleanest read, since nothing was changed after seeing it.
FRESH2: List[Tuple[str, str]] = [
    ("which host is owned by Dave", "Server B"),
    ("the guy who lives in Austin", "Bob"),
    ("machine in Dublin with 32 GB", "Server A"),
    ("the Acme employee", "Alice"),
    ("the service on port 8443", "Payments gateway"),
    ("script with python 3.10", "Deploy script"),
    ("whoever works at Globex", "Bob"),
    ("box hosted in Tokyo", "Server B"),
    ("the system that is up", "Payments gateway"),
    ("the one Carol owns", "Server A"),
    ("who is a designer", "Bob"),
    ("gateway owned by Erin in Paris", "Payments gateway"),
]
FRESH2_NEGATIVE: List[str] = [
    "the server in Lima",
    "who works at Umbrella",
    "the switch in Boston",
    "the designer in Oslo",
    "the machine owned by Frank",
    "a database with 64 GB",
]
# Written AFTER the scoring was final and run once: the only set not used to make any design decision.
FRESH: List[Tuple[str, str]] = [
    ("the box in Tokyo with 16 GB", "Server B"),
    ("who lives in Berlin", "Alice"),
    ("the thing owned by Carol", "Server A"),
    ("gateway that listens on 8443", "Payments gateway"),
    ("person who works at Globex", "Bob"),
    ("the host running Python 3.9", "Server B"),
    ("what about the deploy script", "Deploy script"),
    ("the engineer", "Alice"),
    ("machine located in Dublin", "Server A"),
    ("paying gateway in Paris", "Payments gateway"),
    ("the designer in Austin", "Bob"),
    ("that system owned by Erin", "Payments gateway"),
]
FRESH_NEGATIVE: List[str] = [
    "the laptop in Rome",
    "who is the CEO",
    "the load balancer",
    "the person living in Oslo",
    "the server in Cairo",
    "who works at Initech",
]
NEGATIVE: List[str] = [
    "the printer in Oslo",
    "who manages the moon base",
    "the coffee machine",
    "the database on port 5432",
    "the intern at Initech",
    "the server in Sydney",
]


def build() -> MemoryMesh:
    m = MemoryMesh()
    m.sources.register("wiki", 0.7)
    for text, day in STREAM:
        m.ingest(text, "wiki", day)
    return m


def evaluate(queries: List[Tuple[str, str]], negatives: Optional[List[str]] = None) -> Dict[str, float]:
    m = build()
    answered = correct = base_correct = 0
    misses: List[str] = []
    for q, want in queries:
        hit = confident_entity(m, q)
        base = find_subject(m, q)
        base_correct += bool(base and m.display(base) == want)
        if hit:
            answered += 1
            if m.display(str(hit["entity"])) == want:
                correct += 1
            else:
                misses.append(f"{q!r}: wanted {want}, got {m.display(str(hit['entity']))} ({hit['score']})")
        else:
            misses.append(f"{q!r}: no confident match (wanted {want})")
    out = {
        "n": len(queries),
        "answered": answered,
        "correct": correct,
        "recall": correct / len(queries),
        "precision": correct / answered if answered else 1.0,
        "baseline_recall": base_correct / len(queries),
    }
    if negatives is not None:
        false_pos = [q for q in negatives if confident_entity(m, q)]
        out["negatives"] = len(negatives)
        out["false_positives"] = len(false_pos)
    out["misses"] = misses  # type: ignore[assignment]
    return out


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    for name, qs, neg in (
        ("dev (used for tuning)", DEV, DEV_NEGATIVE),
        ("held-out (misses seen while designing)", HELD_OUT, NEGATIVE),
        ("fresh #1 (design changed after seeing it)", FRESH, FRESH_NEGATIVE),
        ("fresh #2 (blind, run once)", FRESH2, FRESH2_NEGATIVE),
    ):
        r = evaluate(qs, neg)
        print(
            f"{name}: recall {r['correct']}/{r['n']}  precision {r['correct']}/{r['answered']}  "
            f"(exact-name baseline recall {r['baseline_recall']:.0%})"
            + (f"  false positives on non-existent things: {r['false_positives']}/{r['negatives']}" if neg else "")
        )
        for miss in r["misses"]:
            print("   ", miss)


if __name__ == "__main__":
    main()
