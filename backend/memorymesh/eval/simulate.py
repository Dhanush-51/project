"""Ground-truth simulation: a changing world observed through noisy, stale, unreliable sources.

The engine never sees the truth or the sources' hidden reliabilities, so — unlike the hand-written
benchmark — this measures generalisation. Seeds are disjoint for tuning (train) and reporting (test).

    python -m memorymesh.simulate
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import ACTIVE, DISPUTED, canon
from memorymesh.core.params import Params

CITIES = ["Paris", "Berlin", "Tokyo", "Austin", "Dublin", "Lima", "Oslo", "Cairo", "Seoul", "Quito"]
BASE = datetime(2024, 1, 1)


@dataclass
class World:
    entities: List[str]
    path: Dict[str, List[Tuple[int, str]]]  # entity -> [(start_tick, value)]
    reliability: Dict[str, float]  # hidden
    reports: List[Tuple[datetime, float, str, str, str]] = field(
        default_factory=list
    )  # (observed, delivered, src, entity, text)
    ticks: int = 0

    def truth(self, ent: str, tick: float) -> str:
        v = self.path[ent][0][1]
        for t0, val in self.path[ent]:
            if t0 <= tick:
                v = val
        return v


def make_world(
    seed: int,
    n_entities: int = 8,
    ticks: int = 90,
    n_sources: int = 6,
    change_p: float = 0.06,
    stale_p: float = 0.15,
    late_p: float = 0.12,
) -> World:
    rng = random.Random(seed)
    ents = [f"Host {chr(65 + i)}" for i in range(n_entities)]
    path = {}
    for e in ents:
        v = rng.choice(CITIES)
        p = [(0, v)]
        for t in range(1, ticks):
            if rng.random() < change_p:
                v = rng.choice([c for c in CITIES if c != v])
                p.append((t, v))
        path[e] = p
    rel = {f"src{i}": rng.uniform(0.4, 0.95) for i in range(n_sources)}
    w = World(ents, path, rel, [], ticks)
    for t in range(ticks):
        for _ in range(max(1, int(rng.gauss(n_entities * 0.45, 1.2)))):
            e, s = rng.choice(ents), rng.choice(list(rel))
            lag = rng.choice([1, 2, 3]) if rng.random() < stale_p else 0
            true_now = w.truth(e, t - lag)  # stale reports describe an older truth
            val = true_now if rng.random() < rel[s] else rng.choice([c for c in CITIES if c != true_now])
            recently_changed = any(t - 2 <= t0 <= t and t0 > 0 for t0, _ in path[e])
            fresh_truth = lag == 0 and val == w.truth(e, t)
            if (fresh_truth and recently_changed and rng.random() < 0.5) or (not fresh_truth and rng.random() < 0.05):
                text = f"{e} moved to {val}."
            else:
                text = f"{e} is hosted in {val}."
            at = BASE + timedelta(days=t, hours=rng.uniform(0, 23.9))
            delay = rng.expovariate(1 / 2.0) if rng.random() < late_p else 0.0  # days
            w.reports.append((at, (at - BASE).total_seconds() / 86400 + delay, s, e, text))
    w.reports.sort(key=lambda r: r[1])  # delivery order
    return w


# ------------------------------------------------------------------ answerers
def _val(text: str) -> str:
    return text.rstrip(".").split(" in ")[-1] if " in " in text else text.rstrip(".").split(" to ")[-1]


def mesh_answer(mesh: MemoryMesh, ent: str, at: datetime) -> Optional[str]:
    subj = canon(ent)
    best = None
    for m in mesh.memories_of(subj):
        if m.attribute != "location" or m.status not in (ACTIVE, DISPUTED):
            continue
        if (m.valid_from is None or m.valid_from <= at) and (m.valid_to is None or m.valid_to > at):
            c = mesh.conf(m, at)
            if best is None or c > best[0]:
                best = (c, m.value)
    return best[1] if best else None


def baselines(w: World, ent: str, at: datetime, order_idx: Dict[int, int]) -> Dict[str, Optional[str]]:
    rows = [(r[0], r[2], _val(r[4]), i) for i, r in enumerate(w.reports) if r[3] == ent and r[0] <= at]
    if not rows:
        return {"overwrite": None, "latest": None, "vote5": None, "oracle_vote5": None}
    by_obs = sorted(rows, key=lambda r: r[0])
    last5 = by_obs[-5:]
    cnt: Dict[str, float] = {}
    orc: Dict[str, float] = {}
    for _, s, v, _ in last5:
        cnt[v] = cnt.get(v, 0) + 1
        orc[v] = orc.get(v, 0) + w.reliability[s] / (1 - w.reliability[s] + 1e-6) ** 0.5
    top = max(cnt.values())
    vote = by_obs[-1][2] if sum(1 for c in cnt.values() if c == top) > 1 else max(cnt, key=cnt.get)
    return {
        "overwrite": max(rows, key=lambda r: r[3])[2],
        "latest": by_obs[-1][2],
        "vote5": vote,
        "oracle_vote5": max(orc, key=orc.get),
    }


def spearman(a: List[float], b: List[float]) -> float:
    def rank(x):
        o = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for k, i in enumerate(o):
            r[i] = k
        return r

    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return num / den if den else 0.0


def play_world(seed: int, params: Optional[Params] = None):
    """Replay one simulated world into a fresh mesh. Returns (world, mesh, end_time)."""
    w = make_world(seed)
    mesh = MemoryMesh(params=params)
    for text_at, _, s, e, text in w.reports:
        mesh.ingest(text, s, text_at.isoformat(timespec="seconds"))
    return w, mesh, mesh._sim_now


def world_queries(w: World, end: datetime, rng: random.Random, final_only: bool = False):
    """(entity, wall-time, world-tick, kind) queries: the final state of each entity plus random as-of probes."""
    queries = [(e, end, w.ticks - 1e-6, "final") for e in w.entities]
    if not final_only:
        for e in w.entities:
            for _ in range(3):
                t = rng.uniform(10, w.ticks - 5)
                queries.append((e, BASE + timedelta(days=t), t, "asof"))
    return queries


def evaluate(seeds, params: Optional[Params] = None, final_only: bool = False) -> Dict[str, float]:
    hit: Dict[str, List[int]] = {}
    rho = []
    rng = random.Random(12345)
    for sd in seeds:
        w, mesh, end = play_world(sd, params)
        for e, at, tick, kind in world_queries(w, end, rng, final_only):
            truth = w.truth(e, tick)
            ans = {"memorymesh": mesh_answer(mesh, e, at)}
            ans.update(baselines(w, e, at, {}))
            for k, v in ans.items():
                hit.setdefault(f"{k}:{kind}", []).append(int(v == truth))
        used = [s for s in w.reliability if s in mesh.sources.sources]
        rho.append(spearman([mesh.sources.trust(s) for s in used], [w.reliability[s] for s in used]))
    out = {k: sum(v) / len(v) for k, v in hit.items()}
    out["trust_spearman"] = sum(rho) / len(rho)
    return out


TRAIN, TEST = list(range(0, 12)), list(range(100, 124))


def report(params: Optional[Params] = None, seeds=TEST) -> Dict[str, float]:
    r = evaluate(seeds, params)
    return r


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    r = report()
    names = [
        ("memorymesh", "MemoryMesh"),
        ("oracle_vote5", "oracle-weighted vote (cheats: knows reliabilities)"),
        ("vote5", "majority vote of last 5"),
        ("latest", "latest report by time"),
        ("overwrite", "overwrite (last delivered)"),
    ]
    print(
        f"Held-out simulation: {len(TEST)} worlds (seeds {TEST[0]}–{TEST[-1]}), hidden truth, hidden source reliability"
    )
    print(f"{'method':<50} {'final':>7} {'as-of':>7}")
    for k, label in names:
        print(f"{label:<50} {100 * r[k + ':final']:>6.1f}% {100 * r[k + ':asof']:>6.1f}%")
    print(f"learned source trust vs hidden reliability (Spearman ρ): {r['trust_spearman']:.2f}")


if __name__ == "__main__":
    main()
