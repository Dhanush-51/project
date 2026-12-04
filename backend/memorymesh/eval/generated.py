"""Template-generated conflict scenarios (same format as benchmark.SCENARIOS).

Entities, values, dates and day gaps are randomised per seed, so the engine can't be tuned to one fixed
sentence set. Expected decisions/answers come from the template's logic, not from running the engine.
    python -m memorymesh.generated [n_seeds]
"""

from __future__ import annotations

import random
import sys
from datetime import date, timedelta

from memorymesh.eval import benchmark as B
from memorymesh.eval.dsl import Q, S

# Measured: a rumor (trust .35) arriving <=16 days after an engineer-reported change is REJECTed in 100% of draws; from
# ~17 days it flips to DISPUTE and by 20+ days always (recency outweighs the trust gap). Raise this to see the cliff.
RUMOR_MAX_GAP = 16
PY = "python_version"
PYV = ["3.6", "3.7", "3.8", "3.9", "3.10", "3.11", "3.12", "3.13"]
MEM = [8, 16, 32, 64, 128, 256]
PLACES = [("Berlin", "Germany"), ("Lyon", "France"), ("Osaka", "Japan"), ("Porto", "Portugal"), ("Lima", "Peru")]
PEOPLE = ["Alice", "Bruno", "Chen", "Dara", "Emil", "Farah"]


def _d(base: date, days: int) -> str:
    return (base + timedelta(days=days)).isoformat()


def migration_rumor(r, k):
    e, base = f"Server {k}", date(2024, 1, 1) + timedelta(days=r.randint(0, 200))
    a, b = r.sample(PYV, 2)
    old = r.choice([v for v in PYV if v not in (a, b)])
    gap = r.randint(30, 120)
    t1, t2, t3 = _d(base, 0), _d(base, gap), _d(base, gap + r.randint(5, RUMOR_MAX_GAP))
    mid = _d(base, 15)
    return {
        "name": f"gen migration+rumor {e}",
        "steps": [
            S(f"{e} uses Python {a}.", "wiki", t1, ["NEW"]),
            S(
                f"{e} migrated to Python {b}.",
                "engineer",
                t2,
                ["REPLACE"],
                [Q(f"What Python version does {e} use?", PY, e, b), Q(f"What Python did {e} use?", PY, e, a, at=mid)],
            ),
            S(f"{e} uses Python {old}.", "rumor", t3, ["REJECT"], [Q(f"What Python version does {e} use?", PY, e, b)]),
        ],
    }


def dispute_resolve(r, k):
    e, base = f"Node {k}", date(2024, 2, 1) + timedelta(days=r.randint(0, 200))
    a, b = r.sample(MEM, 2)
    t = _d(base, 0)
    return {
        "name": f"gen dispute {e}",
        "steps": [
            S(f"{e} has {a} GB of memory.", "wiki", t, ["NEW"]),
            S(
                f"{e}'s memory is {b} GB.",
                "engineer",
                t,
                ["DISPUTE"],
                [Q(f"How much memory does {e} have?", "memory", e, "conflict")],
            ),
            S(
                f"{e} has {b} GB of memory.",
                "monitoring",
                _d(base, 1),
                ["REINFORCE", "RESOLVE"],
                [Q(f"How much memory does {e} have?", "memory", e, f"{b}gb")],
            ),
        ],
    }


def contexts(r, k):
    e, base = f"Server {k}", date(2024, 3, 1) + timedelta(days=r.randint(0, 200))
    a, b, c = r.sample(PYV, 3)
    return {
        "name": f"gen contexts {e}",
        "steps": [
            S(f"{e} uses Python {a}.", "engineer", _d(base, 0), ["NEW"]),
            S(
                f"In staging, {e} uses Python {b}.",
                "engineer",
                _d(base, 4),
                ["COEXIST"],
                [
                    Q(f"What Python version does {e} use?", PY, e, a),
                    Q(f"Which Python version does {e} use in staging?", PY, e, b, ctx=["staging"]),
                ],
            ),
            S(
                f"{e} uses Python {c} in production.",
                "ops",
                _d(base, 6),
                ["COEXIST"],
                [
                    Q(f"Which Python version does {e} use in production?", PY, e, c, ctx=["production"]),
                    Q(f"What Python version does {e} use?", PY, e, a),
                ],
            ),
        ],
    }


def refinement(r, k):
    p, base = r.choice(PEOPLE), date(2024, 2, 1) + timedelta(days=r.randint(0, 200))
    city, country = r.choice(PLACES)
    return {
        "name": f"gen refinement {p}",
        "steps": [
            S(f"{p} lives in {country}.", "hr", _d(base, 0), ["NEW"]),
            S(
                f"{p} lives in {city}, {country}.",
                "engineer",
                _d(base, 30),
                ["MODIFY"],
                [Q(f"Where does {p} live?", "location", p, f"{city.lower()}, {country.lower()}")],
            ),
            S(
                f"{p} lives in {country}.",
                "wiki",
                _d(base, 60),
                ["REINFORCE"],
                [Q(f"Where does {p} live?", "location", p, f"{city.lower()}, {country.lower()}")],
            ),
        ],
    }


def backfill(r, k):
    e, base = f"Server {k}", date(2024, 6, 1) + timedelta(days=r.randint(0, 100))
    cur, prev, older = r.sample(PYV, 3)
    return {
        "name": f"gen backfill {e}",
        "steps": [
            S(f"{e} uses Python {cur}.", "engineer", _d(base, 0), ["NEW"]),
            S(
                f"{e} previously used Python {prev}.",
                "engineer",
                _d(base, 22),
                ["BACKFILL"],
                [Q(f"What Python version does {e} use?", PY, e, cur)],
            ),
            S(
                f"In 2022, {e} used Python {older}.",
                "wiki",
                _d(base, 23),
                ["BACKFILL"],
                [
                    Q(f"What Python did {e} use in 2022?", PY, e, older, at="2022-06-01"),
                    Q(f"What Python version does {e} use?", PY, e, cur),
                ],
            ),
        ],
    }


FAMILIES = [migration_rumor, dispute_resolve, contexts, refinement, backfill]


def generate(seed: int, per_family: int = 1):
    r = random.Random(seed)
    letters = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    r.shuffle(letters)
    out = []
    for fam in FAMILIES:
        for _ in range(per_family):
            out.append(fam(r, letters.pop()))
    return out


def main(n: int = 50) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    tot = {"d": [0, 0], "m": [0, 0], "o": [0, 0], "a": [0, 0]}
    fails = []
    for seed in range(n):
        st = B.run(verbose=False, scenarios=generate(seed))
        tot["d"][0] += st["decisions"][0]
        tot["d"][1] += st["decisions"][1]
        for key, name in (("m", "memorymesh"), ("o", "overwrite"), ("a", "append")):
            tot[key][0] += st["queries"][name][0]
            tot[key][1] += st["queries"][name][1]
        fails += [f"seed {seed}: {f}" for f in st["failures"]]
    p = lambda x: f"{x[0]}/{x[1]} = {100 * x[0] / x[1]:.1f}%"
    print(f"{n} seeds x {len(FAMILIES)} families")
    print(f"decisions  : {p(tot['d'])}")
    print(f"answers    : memorymesh {p(tot['m'])} | overwrite {p(tot['o'])} | append {p(tot['a'])}")
    for f in fails[:15]:
        print("FAIL", f)
    if len(fails) > 15:
        print(f"... {len(fails) - 15} more")


if __name__ == "__main__":
    main(int(next((a for a in sys.argv[1:] if a.isdigit()), 50)))
