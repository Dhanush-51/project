"""The guided demo: a story with intentionally conflicting information."""

from typing import Any, Dict, List

SOURCES = [
    ("wiki", 0.65, "doc"),
    ("engineer-bob", 0.80, "human"),
    ("hr-system", 0.90, "system"),
    ("monitoring", 0.95, "system"),
    ("slack-rumor", 0.35, "chat"),
    ("intern", 0.50, "human"),
]

DEMO: List[Dict[str, Any]] = [
    dict(
        title="1 · A fact enters memory",
        text="Server A uses Python 3.10.",
        source="wiki",
        at="2024-01-10",
        note="First belief for (Server A, Python version). Nothing to conflict with → NEW.",
    ),
    dict(
        title="2 · A dependency is declared in plain English",
        text="The deploy script uses Python 3.10 because Server A uses Python 3.10.",
        source="wiki",
        at="2024-01-11",
        note="'because' creates a DEPENDS_ON edge: the deploy script's fact is only valid while Server A's premise is.",
    ),
    dict(
        title="3 · The world changes (the headline example)",
        text="Server A migrated to Python 3.12.",
        source="engineer-bob",
        at="2024-06-01",
        note="Python 3.10 is NOT deleted. It becomes historically valid (ends 2024-06-01); 3.12 is currently valid. "
        "The deploy script is flagged because its premise changed.",
    ),
    dict(
        title="4 · A low-trust rumor contradicts it",
        text="Server A uses Python 3.9.",
        source="slack-rumor",
        at="2024-06-20",
        note="Newer, but weak evidence vs. a trusted, explicit migration → REJECT (quarantined, kept for audit).",
    ),
    dict(
        title="5 · An independent source confirms the truth",
        text="Server A is running Python 3.12.",
        source="monitoring",
        at="2024-06-21",
        note="Independent confirmation: confidence rises, trust in both sources grows.",
    ),
    dict(
        title="6 · Same attribute, different context",
        text="In staging, Server A uses Python 3.13.",
        source="engineer-bob",
        at="2024-06-22",
        note="Different context → COEXIST. Production queries still get 3.12.",
    ),
    dict(
        title="7 · Late-arriving older information",
        text="Server A previously used Python 3.8.",
        source="engineer-bob",
        at="2024-06-23",
        note="'Previously' belongs before what we currently believe → BACKFILL into history.",
    ),
    dict(
        title="8 · Refinement, not contradiction",
        text="Alice lives in Germany.",
        source="hr-system",
        at="2024-02-01",
        note="Baseline fact.",
    ),
    dict(
        title="9 · …more detail arrives",
        text="Alice lives in Berlin, Germany.",
        source="engineer-bob",
        at="2024-03-01",
        note="Same fact, more specific → MODIFY (refines), not a conflict.",
    ),
    dict(
        title="10 · Equal-trust claims at the same moment",
        text="Server A has 16 GB of memory.",
        source="wiki",
        at="2024-07-01",
        note="Baseline.",
    ),
    dict(
        title="11 · …a contradicting claim",
        text="Server A's memory is 32 GB.",
        source="engineer-bob",
        at="2024-07-01",
        note="Same time, similar trust: recency can't decide → DISPUTE. Both hypotheses stay visible.",
    ),
    dict(
        title="12 · New evidence resolves the dispute",
        text="Server A has 32 GB of memory.",
        source="monitoring",
        at="2024-07-02",
        note="Monitoring corroborates 32 GB → dispute RESOLVED, 16 GB rejected, wiki loses trust.",
    ),
    dict(
        title="13 · Opinions with temporal flips",
        text="Alice likes tea and coffee.",
        source="engineer-bob",
        at="2024-07-02",
        note="Two independent slots.",
    ),
    dict(
        title="14 · …Alice changes her mind",
        text="Alice now dislikes tea.",
        source="engineer-bob",
        at="2024-08-02",
        note="Replaces tea=likes; coffee untouched.",
    ),
    dict(
        title="15 · An explicit correction",
        text="Server A is hosted in Frankfurt.",
        source="wiki",
        at="2024-01-10",
        note="Baseline (wiki).",
    ),
    dict(
        title="16 · …corrected",
        text="Correction: Server A is hosted in Dublin.",
        source="engineer-bob",
        at="2024-08-05",
        note="Correction ⇒ Frankfurt was never true (INVALIDATED, not historical) and the wiki's reliability drops.",
    ),
    dict(title="17 · Retraction", text="Alice works at Acme.", source="hr-system", at="2023-01-05", note="Baseline."),
    dict(
        title="18 · …she leaves",
        text="Alice no longer works at Acme.",
        source="hr-system",
        at="2024-08-05",
        note="RETRACT: Acme ends 2024-08-05; 'Where does Alice work?' now has no valid answer — and no false one.",
    ),
    dict(
        title="19 · Time passes",
        text="",
        source="",
        at="",
        advance=400,
        note="400 days with no re-confirmation: unconfirmed beliefs go stale (volatile facts fastest). Try asking again.",
    ),
]
