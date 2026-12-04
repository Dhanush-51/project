"""Calibration: when MemoryMesh says "0.8 confident", is it right ~80% of the time?   python -m memorymesh calibration

Uses the ground-truth simulator, so correctness is known. Reports a reliability table, expected calibration error
(ECE), Brier score, and how much accuracy rises as you demand more confidence (selective accuracy).
"""

from __future__ import annotations

import random
import sys
from typing import Any, Dict, List, Optional, Tuple

from memorymesh.core.calibration import DEFAULT, MAP_FILE, Calibrator
from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, DISPUTED
from memorymesh.core.params import Params
from memorymesh.eval.simulate import TEST, TRAIN, play_world, world_queries

BINS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0001]


def answer_with_confidence(mesh: MemoryMesh, ent: str, at) -> Optional[Tuple[str, float]]:
    from memorymesh.core.models import canon

    best = None
    for m in mesh.memories_of(canon(ent)):
        if m.attribute != "location" or m.status not in (ACTIVE, DISPUTED):
            continue
        if (m.valid_from is None or m.valid_from <= at) and (m.valid_to is None or m.valid_to > at):
            c = mesh.conf(m, at)
            if best is None or c > best[0]:
                best = (c, m.value)
    return (best[1], best[0]) if best else None


def collect(seeds, params: Optional[Params] = None) -> List[Tuple[float, int]]:
    rng = random.Random(12345)
    pairs: List[Tuple[float, int]] = []
    for sd in seeds:
        w, mesh, end = play_world(sd, params)
        for e, at, tick, _ in world_queries(w, end, rng):
            got = answer_with_confidence(mesh, e, at)
            if got:
                pairs.append((got[1], int(got[0] == w.truth(e, tick))))
    return pairs


def _metrics(pairs: List[Tuple[float, int]]) -> Dict[str, Any]:
    n = len(pairs)
    rows, ece = [], 0.0
    for lo, hi in zip(BINS, BINS[1:]):
        b = [(c, ok) for c, ok in pairs if lo <= c < hi]
        if not b:
            continue
        conf, acc = sum(c for c, _ in b) / len(b), sum(ok for _, ok in b) / len(b)
        ece += len(b) / n * abs(acc - conf)
        rows.append(
            {"range": [lo, min(hi, 1.0)], "n": len(b), "mean_confidence": round(conf, 3), "accuracy": round(acc, 3)}
        )
    return {"ece": round(ece, 3), "brier": round(sum((c - ok) ** 2 for c, ok in pairs) / n, 3), "bins": rows}


def calibration(seeds=TEST, params: Optional[Params] = None, calibrator: Optional[Calibrator] = None) -> Dict[str, Any]:
    """Raw confidence vs. calibrated probability on held-out worlds (the shipped map was fitted on TRAIN seeds only)."""
    cal = calibrator or DEFAULT
    pairs = collect(seeds, params)
    n = len(pairs)
    base = sum(ok for _, ok in pairs) / n
    selective = []
    for thr in (0.0, 0.3, 0.5, 0.7, 0.9):
        kept = [(c, ok) for c, ok in pairs if c >= thr]
        if kept:
            selective.append(
                {
                    "min_confidence": thr,
                    "coverage": round(len(kept) / n, 3),
                    "accuracy": round(sum(ok for _, ok in kept) / len(kept), 3),
                }
            )
    return {
        "n": n,
        "accuracy": round(base, 3),
        "brier_no_skill": round(base * (1 - base), 3),
        "raw": _metrics(pairs),
        "calibrated": _metrics([(cal(c), ok) for c, ok in pairs]),
        "selective": selective,
        "map": cal.to_dict()["knots"],
        "note": "map fitted on simulated TRAIN worlds only; refit on your own outcomes before trusting absolute values",
    }


def fit(seeds=TRAIN, params: Optional[Params] = None) -> Calibrator:
    cal = Calibrator.fit(collect(seeds, params))
    cal.save()
    return cal


def _table(title: str, m: Dict[str, Any]) -> None:
    print(f"{title}:  ECE {m['ece']:.3f}   Brier {m['brier']:.3f}")
    print(f"  {'bin':<10}{'n':>6}{'mean pred':>11}{'accuracy':>10}")
    for b in m["bins"]:
        print(
            f"  {b['range'][0]:.1f}-{b['range'][1]:.1f}   {b['n']:>6}{b['mean_confidence']:>11.2f}{b['accuracy']:>10.2f}"
        )


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    cal = None
    if "--fit" in sys.argv:
        cal = fit()
        print(f"fitted on TRAIN seeds -> {len(cal.knots)} knots saved to {MAP_FILE}")
    r = calibration(calibrator=cal)
    print(
        f"{r['n']} held-out answers from {len(TEST)} worlds; accuracy {r['accuracy']:.1%}; no-skill Brier {r['brier_no_skill']:.3f}\n"
    )
    _table("raw confidence", r["raw"])
    print()
    _table("calibrated probability", r["calibrated"])
    print("\nSelective accuracy (answer only when raw confidence >= t):")
    for s in r["selective"]:
        print(f"  t={s['min_confidence']:.1f}  coverage {s['coverage']:.0%}  accuracy {s['accuracy']:.1%}")


if __name__ == "__main__":
    main()
