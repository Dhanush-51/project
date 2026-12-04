"""Data-driven parameter tuning.   python -m memorymesh.tune [n_candidates]

Random search on TRAIN worlds; the best candidates are re-scored on disjoint TEST worlds and must also keep the
hand-written scenario benchmark >= 95%. Nothing is tuned on the test seeds.
"""

from __future__ import annotations

import json
import os
import random
import sys
from typing import Dict, List, Tuple

from memorymesh.core.params import Params
from memorymesh.eval.benchmark import run as run_scenarios
from memorymesh.eval.simulate import TEST, TRAIN, evaluate

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tuned_params.json")


def sample(rng: random.Random) -> Params:
    rt = rng.uniform(-1.0, 3.5)
    return Params(
        replace_t=rt,
        reject_t=rng.uniform(-4.0, min(0.5, rt - 0.1)),
        newer=rng.uniform(0.0, 3.0),
        marker_change=rng.uniform(0.0, 3.0),
        dispute_gap=rng.uniform(0.0, 3.0),
        promote_gap=rng.uniform(-1.0, 3.0),
        llr_support=False,
        vol_prior_days=rng.choice([30, 90, 365, 1000]),
        max_alternatives=rng.choice([3, 6, 12, 30]),
    )


def score(p: Params, seeds) -> Tuple[float, Dict[str, float]]:
    r = evaluate(seeds, p)
    return (r["memorymesh:final"] + r["memorymesh:asof"]) / 2, r


def scenario_acc(p: Params) -> float:
    st = run_scenarios(verbose=False, params=p)
    ok = sum(st["decisions"][:1]) + st["queries"]["memorymesh"][0]
    n = st["decisions"][1] + st["queries"]["memorymesh"][1]
    return ok / n


def main(n: int = 250) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    rng = random.Random(7)
    cands: List[Tuple[float, Params]] = []
    for i in range(n):
        p = sample(rng)
        cands.append((score(p, TRAIN)[0], p))
        if (i + 1) % 50 == 0:
            print(f"  searched {i + 1}/{n}  best train so far {max(c[0] for c in cands):.3f}", flush=True)
    cands.sort(key=lambda c: -c[0])
    base = Params()
    print(f"\n{'candidate':<12} {'train':>7} {'TEST':>7} {'scenarios':>10}")
    print(f"{'defaults':<12} {score(base, TRAIN)[0]:>7.3f} {score(base, TEST)[0]:>7.3f} {scenario_acc(base):>10.3f}")
    chosen = None
    for k, (tr, p) in enumerate(cands[:10]):
        te, sc = score(p, TEST)[0], scenario_acc(p)
        ok = sc >= 0.95
        print(f"{'#' + str(k + 1):<12} {tr:>7.3f} {te:>7.3f} {sc:>10.3f} {'' if ok else '  (breaks scenarios)'}")
        if ok and chosen is None:
            chosen = (tr, te, p)
    if not chosen:
        print("\nno candidate passed the scenario benchmark")
    else:
        print(f"\nbest valid candidate: train {chosen[0]:.3f}, TEST {chosen[1]:.3f}")
        print(json.dumps(chosen[2].to_dict(), indent=1))
        if "--save" in sys.argv:
            with open(OUT, "w", encoding="utf-8") as f:
                json.dump(chosen[2].to_dict(), f, indent=1)
            print(f"saved {OUT}")
        else:
            print("(not saved; pass --save to write the file)")


if __name__ == "__main__":
    main(int(next((a for a in sys.argv[1:] if a.isdigit()), 250)))
