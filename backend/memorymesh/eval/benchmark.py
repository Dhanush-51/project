"""Runs scenarios against MemoryMesh and the baselines.   python -m memorymesh.eval.benchmark"""

from __future__ import annotations

import sys
from typing import Any, Dict, List

from memorymesh.core.engine import MemoryMesh
from memorymesh.core.models import DISPUTED, norm_value, parse_iso
from memorymesh.eval.baselines import Naive
from memorymesh.eval.dsl import SOURCES
from memorymesh.eval.handwritten import HANDWRITTEN
from memorymesh.query.ask import ask


def engine_answer(mesh: MemoryMesh, q: Dict[str, Any]):
    res = ask(mesh, q["q"], context=q["ctx"], as_of=q["at"])
    facts = res["facts"]
    if not facts:
        return "none", res
    if sum(1 for f in facts if f["status"] == DISPUTED) > 1:
        return "conflict", res
    if isinstance(q["expect"], set):
        return {norm_value(f["value"]) for f in facts}, res
    return norm_value(facts[0]["value"]), res


def run(verbose: bool = True, params=None, scenarios=None) -> Dict[str, Any]:
    stats = {"decisions": [0, 0], "queries": {"memorymesh": [0, 0], "overwrite": [0, 0], "append": [0, 0]}}
    failures: List[str] = []
    for sc in HANDWRITTEN if scenarios is None else scenarios:
        mesh = MemoryMesh(params=params)
        for n, t in SOURCES.items():
            mesh.sources.register(n, t)
        for a, t in sc.get("alias", []):
            mesh.add_alias(a, t)
        base = {"overwrite": Naive("overwrite"), "append": Naive("append")}

        def check_queries(qs, where):
            for q in qs:
                many = isinstance(q["expect"], set)
                at = parse_iso(q["at"]) if q["at"] else None
                got, res = engine_answer(mesh, q)
                ok = got == q["expect"]
                f = q["flags"]
                if ok and f.get("stale") and not res["facts"][0]["stale"]:
                    ok = False
                if ok and f.get("review") and not res["facts"][0]["review"]:
                    ok = False
                stats["queries"]["memorymesh"][0] += ok
                stats["queries"]["memorymesh"][1] += 1
                if not ok:
                    failures.append(f"[{sc['name']}] {where} Q '{q['q']}': expected {q['expect']!r}, got {got!r}")
                for name, b in base.items():
                    g = b.answer(q["subj"], q["attr"], many, at)
                    if many and not isinstance(g, set):
                        g = {g} if g != "none" else set()
                    exp = q["expect"]
                    if q["flags"].get("review") or q["flags"].get("stale"):
                        bok = False  # naive memories have no concept of staleness/review
                    elif exp == "none" and (g == "none" or g == set()):
                        bok = True
                    else:
                        bok = g == exp
                    stats["queries"][name][0] += bok
                    stats["queries"][name][1] += 1

        for st in sc["steps"]:
            if st.get("advance_to"):
                mesh._sim_now = parse_iso(st["advance_to"])
                continue
            decs = mesh.ingest(st["t"], st["s"], st["d"], context=st.get("ctx"))
            for b in base.values():
                b.ingest(st["t"], parse_iso(st["d"]))
            got = [d.action for d in decs]
            if st["expect"] is not None:
                ok = got == st["expect"]
                stats["decisions"][0] += ok
                stats["decisions"][1] += 1
                if not ok:
                    failures.append(f"[{sc['name']}] '{st['t']}': expected {st['expect']}, got {got}")
            check_queries(st["q"], f"after '{st['t'][:40]}'")
        check_queries(sc.get("post_q", []), "post")
    if verbose:
        d = stats["decisions"]
        print("=" * 64)
        print(f"Update-decision accuracy : {d[0]}/{d[1]} = {100 * d[0] / d[1]:.1f}%")
        for k, (ok, n) in stats["queries"].items():
            print(f"Answer accuracy {k:<12}: {ok}/{n} = {100 * ok / n:.1f}%")
        print("=" * 64)
        for f in failures:
            print("FAIL", f)
    stats["failures"] = failures
    return stats


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    r = run()
    sys.exit(1 if r["failures"] else 0)
