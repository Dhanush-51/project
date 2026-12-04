"""Confidence -> probability-correct, via a monotone (isotonic) map.

`confidence` is an evidence-strength score: it ranks answers well but is over-confident as a probability
(measured on held-out simulated worlds: ECE 0.256). A map fitted on training worlds brings that to ~0.05.
The shipped map was fitted on *simulated* noisy streams only - refit on your own labelled outcomes with
`python -m memorymesh calibration --fit` (or `Calibrator.fit`) before trusting the absolute numbers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

MAP_FILE = Path(__file__).with_name("calibration_map.json")


class Calibrator:
    def __init__(self, knots: List[Tuple[float, float]]):
        self.knots = sorted(knots)

    FLOOR, CEIL = 0.05, 0.95  # never claim certainty from a finite sample

    def __call__(self, c: float) -> float:
        k = self.knots
        if not k:
            return c
        if c <= k[0][0]:
            y = k[0][1]
        elif c > k[-1][0]:
            y = k[-1][1]
        else:
            y = k[-1][1]
            for (x0, y0), (x1, y1) in zip(k, k[1:]):
                if c <= x1:
                    y = y0 if x1 == x0 else y0 + (y1 - y0) * (c - x0) / (x1 - x0)
                    break
        return min(self.CEIL, max(self.FLOOR, y))

    @staticmethod
    def fit(pairs: Iterable[Tuple[float, int]], max_knots: int = 12, min_mass: int = 25) -> Calibrator:
        """Pool-adjacent-violators on (confidence, was_correct) pairs.

        Blocks holding fewer than `min_mass` observations are merged into a neighbour first, so a knot never rests on a
        handful of points; the result is thinned to at most `max_knots` knots."""

        def pool(blocks: List[List[float]]) -> List[List[float]]:
            out: List[List[float]] = []
            for blk in blocks:
                out.append(blk)
                while len(out) > 1 and out[-2][1] / out[-2][2] > out[-1][1] / out[-1][2]:
                    b2, b1 = out.pop(), out.pop()
                    out.append([b1[0] + b2[0], b1[1] + b2[1], b1[2] + b2[2]])
            return out

        blocks = pool([[x, float(y), 1] for x, y in sorted(pairs)])  # [sum_x, sum_y, n]
        while len(blocks) > 1:
            i = min(range(len(blocks)), key=lambda j: blocks[j][2])
            if blocks[i][2] >= min_mass:
                break
            j = i - 1 if i == len(blocks) - 1 or (i > 0 and blocks[i - 1][2] <= blocks[i + 1][2]) else i + 1
            lo, hi = sorted((i, j))
            merged = [blocks[lo][k] + blocks[hi][k] for k in range(3)]
            blocks = pool(blocks[:lo] + [merged] + blocks[hi + 1 :])
        pts = [(b[0] / b[2], b[1] / b[2], b[2]) for b in blocks]
        if len(pts) > max_knots:  # keep knots at evenly spaced cumulative-mass positions
            total, acc, keep, nxt = sum(p[2] for p in pts), 0.0, [], 0.0
            step = total / max_knots
            for p in pts:
                acc += p[2]
                if acc >= nxt:
                    keep.append(p)
                    nxt += step
            pts = keep if keep[-1] is pts[-1] else keep + [pts[-1]]
        out_k: List[Tuple[float, float]] = []
        for x, y, _ in pts:
            if not out_k or x > out_k[-1][0]:
                out_k.append((round(x, 4), round(y, 4)))
        return Calibrator(out_k)

    def to_dict(self) -> dict:
        return {"knots": [list(k) for k in self.knots]}

    @staticmethod
    def from_dict(d: dict) -> Calibrator:
        return Calibrator([tuple(k) for k in d["knots"]])

    def save(self, path: Optional[Path] = None) -> None:
        (path or MAP_FILE).write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")


def load_default() -> Calibrator:
    try:
        return Calibrator.from_dict(json.loads(MAP_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError):
        return Calibrator([])  # identity: raw confidence


DEFAULT = load_default()


def probability(confidence: float) -> float:
    """Calibrated probability that a belief with this confidence is correct."""
    return DEFAULT(confidence)
