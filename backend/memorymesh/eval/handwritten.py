"""Hand-written conflict scenarios with expected decisions and answers (a regression floor)."""

from __future__ import annotations

from typing import Any, Dict, List

from memorymesh.eval.dsl import Q, S

PY = "python_version"
HANDWRITTEN: List[Dict[str, Any]] = [
    {
        "name": "migration + low-trust rumor",
        "steps": [
            S("Server A uses Python 3.10.", "wiki", "2024-01-10", ["NEW"]),
            S(
                "Server A migrated to Python 3.12.",
                "engineer",
                "2024-06-01",
                ["REPLACE"],
                [
                    Q("What Python version does Server A use?", PY, "Server A", "3.12"),
                    Q("What Python did Server A use in 2024-03?", PY, "Server A", "3.10", at="2024-03-01"),
                ],
            ),
            S(
                "Server A uses Python 3.9.",
                "rumor",
                "2024-06-20",
                ["REJECT"],
                [Q("What Python version does Server A use?", PY, "Server A", "3.12")],
            ),
        ],
    },
    {
        "name": "simultaneous conflict -> dispute -> resolved by trusted source",
        "steps": [
            S("Server A has 16 GB of memory.", "wiki", "2024-07-01", ["NEW"]),
            S(
                "Server A's memory is 32 GB.",
                "engineer",
                "2024-07-01",
                ["DISPUTE"],
                [Q("How much memory does Server A have?", "memory", "Server A", "conflict")],
            ),
            S(
                "Server A has 32 GB of memory.",
                "monitoring",
                "2024-07-02",
                ["REINFORCE", "RESOLVE"],
                [Q("How much memory does Server A have?", "memory", "Server A", "32gb")],
            ),
        ],
    },
    {
        "name": "context-dependent facts coexist",
        "steps": [
            S("Server A uses Python 3.12.", "engineer", "2024-06-01", ["NEW"]),
            S(
                "In staging, Server A uses Python 3.13.",
                "engineer",
                "2024-06-05",
                ["COEXIST"],
                [
                    Q("What Python version does Server A use?", PY, "Server A", "3.12"),
                    Q("Which Python version does Server A use in staging?", PY, "Server A", "3.13", ctx=["staging"]),
                    Q(
                        "Which Python version does Server A use in production?",
                        PY,
                        "Server A",
                        "3.12",
                        ctx=["production"],
                    ),
                ],
            ),
            S(
                "Server A uses Python 3.11 in production.",
                "ops",
                "2024-06-07",
                ["COEXIST"],
                [
                    Q(
                        "Which Python version does Server A use in production?",
                        PY,
                        "Server A",
                        "3.11",
                        ctx=["production"],
                    ),
                    Q("What Python version does Server A use?", PY, "Server A", "3.12"),
                ],
            ),
        ],
    },
    {
        "name": "refinement (MODIFY) and generalisation",
        "steps": [
            S("Alice lives in Germany.", "hr", "2024-02-01", ["NEW"]),
            S(
                "Alice lives in Berlin, Germany.",
                "engineer",
                "2024-03-01",
                ["MODIFY"],
                [Q("Where does Alice live?", "location", "Alice", "berlin, germany")],
            ),
            S(
                "Alice lives in Germany.",
                "wiki",
                "2024-04-01",
                ["REINFORCE"],
                [Q("Where does Alice live?", "location", "Alice", "berlin, germany")],
            ),
        ],
    },
    {
        "name": "backfill of earlier periods",
        "steps": [
            S("Server A uses Python 3.12.", "engineer", "2024-06-01", ["NEW"]),
            S(
                "Server A previously used Python 3.8.",
                "engineer",
                "2024-06-23",
                ["BACKFILL"],
                [Q("What Python version does Server A use?", PY, "Server A", "3.12")],
            ),
            S(
                "In 2022, Server A used Python 3.6.",
                "wiki",
                "2024-06-24",
                ["BACKFILL"],
                [
                    Q("What Python did Server A use in 2022?", PY, "Server A", "3.6", at="2022-06-01"),
                    Q("What Python version does Server A use?", PY, "Server A", "3.12"),
                ],
            ),
        ],
    },
    {
        "name": "late-arriving older observation",
        "steps": [
            S("Server A migrated to Python 3.12.", "engineer", "2024-06-01", ["NEW"]),
            S(
                "Server A uses Python 3.10.",
                "wiki",
                "2024-01-10",
                ["BACKFILL"],
                [
                    Q("What Python version does Server A use?", PY, "Server A", "3.12"),
                    Q("What Python did Server A use in 2024-02?", PY, "Server A", "3.10", at="2024-02-01"),
                ],
            ),
        ],
    },
    {
        "name": "retraction then new employer",
        "steps": [
            S("Alice works at Acme.", "hr", "2023-01-05", ["NEW"]),
            S(
                "Alice no longer works at Acme.",
                "hr",
                "2024-08-05",
                ["RETRACT"],
                [Q("Where does Alice work?", "employer", "Alice", "none")],
            ),
            S(
                "Alice joined Globex.",
                "hr",
                "2024-09-01",
                ["NEW"],
                [
                    Q("Where does Alice work?", "employer", "Alice", "globex"),
                    Q("Where did Alice work in 2023?", "employer", "Alice", "acme", at="2023-06-01"),
                ],
            ),
        ],
    },
    {
        "name": "explicit correction invalidates",
        "steps": [
            S("Server A is hosted in Frankfurt.", "wiki", "2024-01-10", ["NEW"]),
            S(
                "Correction: Server A is hosted in Dublin.",
                "engineer",
                "2024-08-05",
                ["REPLACE"],
                [Q("Where is Server A hosted?", "location", "Server A", "dublin")],
            ),
        ],
    },
    {
        "name": "opinions flip, others coexist",
        "steps": [
            S("Alice likes tea and coffee.", "engineer", "2024-07-02", ["NEW", "NEW"]),
            S(
                "Alice now dislikes tea.",
                "engineer",
                "2024-08-02",
                ["REPLACE"],
                [
                    Q("Does Alice like tea?", "opinion:tea", "Alice", "dislikes"),
                    Q("Does Alice like coffee?", "opinion:coffee", "Alice", "likes"),
                ],
            ),
        ],
    },
    {
        "name": "dependency invalidation",
        "steps": [
            S(
                "The deploy script uses Python 3.10 because Server A uses Python 3.10.",
                "wiki",
                "2024-01-11",
                ["NEW", "NEW"],
            ),
            S(
                "Server A migrated to Python 3.12.",
                "engineer",
                "2024-06-01",
                ["FLAG", "REPLACE"],
                [Q("What Python version does the deploy script use?", PY, "deploy script", "3.10", review=True)],
            ),
        ],
    },
    {
        "name": "rumor rescued by independent corroboration",
        "steps": [
            S("Server A is hosted in Frankfurt.", "engineer", "2024-01-10", ["NEW"]),
            S(
                "Server A is hosted in Paris.",
                "rumor",
                "2024-03-01",
                ["REJECT"],
                [Q("Where is Server A hosted?", "location", "Server A", "frankfurt")],
            ),
            S(
                "Server A is hosted in Paris.",
                "monitoring",
                "2024-03-05",
                ["REPLACE"],
                [Q("Where is Server A hosted?", "location", "Server A", "paris")],
            ),
        ],
    },
    {
        "name": "staleness decay",
        "steps": [
            S("The api gateway is up.", "monitoring", "2024-01-01", ["NEW"]),
            S(
                "",
                "monitoring",
                "2024-02-15",
                [],
                [],
                advance_to="2024-02-15",
            ),
        ],
        "post_q": [Q("Is the api gateway up?", "status", "api gateway", "up", stale=True)],
    },
    {
        "name": "scheduled (future) change",
        "steps": [
            S("Server A uses Python 3.12.", "engineer", "2024-12-01", ["NEW"]),
            S(
                "Server A will migrate to Python 3.13 on 2025-03-01.",
                "engineer",
                "2024-12-02",
                ["REPLACE"],
                [
                    Q("What Python version does Server A use?", PY, "Server A", "3.12"),
                    Q("What Python version does Server A use?", PY, "Server A", "3.13", at="2025-04-01"),
                ],
            ),
        ],
    },
    {
        "name": "rollback creates a new interval",
        "steps": [
            S("Server A uses Python 3.10.", "wiki", "2024-01-10", ["NEW"]),
            S("Server A migrated to Python 3.12.", "engineer", "2024-06-01", ["REPLACE"]),
            S(
                "Server A rolled back to Python 3.10.",
                "engineer",
                "2024-07-01",
                ["REPLACE"],
                [
                    Q("What Python version does Server A use?", PY, "Server A", "3.10"),
                    Q("What Python did Server A use in 2024-06-15?", PY, "Server A", "3.12", at="2024-06-15"),
                ],
            ),
        ],
    },
    {
        "name": "paraphrase robustness / from-to",
        "steps": [
            S("Server A is running Python 3.12.", "wiki", "2024-06-01", ["NEW"]),
            S("Server A's Python version is 3.12.", "engineer", "2024-06-02", ["REINFORCE"]),
            S(
                "Server A upgraded from Python 3.12 to 3.13.",
                "engineer",
                "2024-09-01",
                ["REPLACE"],
                [Q("What Python version does Server A use?", PY, "Server A", "3.13")],
            ),
        ],
    },
    {
        "name": "multi-valued attribute",
        "steps": [
            S("Server A uses Redis.", "wiki", "2024-01-01", ["NEW"]),
            S(
                "Server A uses Postgres.",
                "wiki",
                "2024-01-02",
                ["COEXIST"],
                [Q("What does Server A use?", "uses", "Server A", {"redis", "postgres"})],
            ),
            S(
                "Server A no longer uses Redis.",
                "engineer",
                "2024-05-01",
                ["RETRACT"],
                [Q("What does Server A use?", "uses", "Server A", {"postgres"})],
            ),
        ],
    },
    {
        "name": "pronouns + hedging",
        "steps": [
            S(
                "Server A uses Python 3.10. It migrated to Python 3.12.",
                "engineer",
                "2024-06-01",
                ["NEW", "REPLACE"],
                [Q("What Python version does Server A use?", PY, "Server A", "3.12")],
            ),
            S(
                "I think Server A uses Python 3.9.",
                "intern",
                "2024-06-10",
                ["REJECT"],
                [Q("What Python version does Server A use?", PY, "Server A", "3.12")],
            ),
        ],
    },
    {
        "name": "aliases",
        "alias": [("srv-a", "Server A")],
        "steps": [
            S("Server A uses Python 3.10.", "wiki", "2024-01-10", ["NEW"]),
            S(
                "srv-a migrated to Python 3.12.",
                "engineer",
                "2024-06-01",
                ["REPLACE"],
                [Q("What Python version does srv-a use?", PY, "Server A", "3.12")],
            ),
        ],
    },
    {
        "name": "noise handling",
        "steps": [
            S("Hello there, nice weather today.", "intern", "2024-01-01", ["UNPARSED"]),
            S("Server A is not running Python 3.8.", "engineer", "2024-01-02", ["NOOP"]),
        ],
    },
]
