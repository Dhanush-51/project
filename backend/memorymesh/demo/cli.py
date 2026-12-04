"""Narrated CLI walk-through.   python -m memorymesh demo     (core only; no dependencies)"""

import sys

from memorymesh import MemoryMesh, ask
from memorymesh.demo.story import DEMO, SOURCES

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

COL = {
    "NEW": "32",
    "REINFORCE": "36",
    "REPLACE": "33",
    "MODIFY": "35",
    "COEXIST": "34",
    "REJECT": "31",
    "DISPUTE": "33;1",
    "RETRACT": "31",
    "BACKFILL": "37",
    "RESOLVE": "32;1",
    "FLAG": "35;1",
    "NOOP": "90",
    "UNPARSED": "90",
}


def c(code, s):
    return f"\033[{code}m{s}\033[0m" if sys.stdout.isatty() else s


def main():
    m = MemoryMesh()
    for n, t, k in SOURCES:
        m.sources.register(n, t, k)
    for st in DEMO:
        print(c("1", f"\n▶ {st['title']}"))
        print(c("90", f"  {st['note']}"))
        if st.get("advance"):
            m.advance(st["advance"])
            continue
        print(f"  “{st['text']}”  — {st['source']} @ {st['at']}")
        for d in m.ingest(st["text"], st["source"], st["at"]):
            print(f"  {c(COL.get(d.action, '0'), d.action.ljust(9))} {d.text}")
            for r in d.reasons:
                print(c("90", f"      · {r}"))
    print(c("1", "\n══ Questions ══"))
    for q, kw in [
        ("What Python version does Server A use?", {}),
        ("What Python version did Server A use in 2024-03?", {}),
        ("Which Python version does Server A use in staging?", {}),
        ("How much memory does Server A have?", {}),
        ("Where is Server A hosted?", {}),
        ("Where does Alice live?", {}),
        ("Where does Alice work?", {}),
        ("Does Alice like tea?", {}),
        ("What Python version does the deploy script use?", {}),
    ]:
        print(f"\nQ: {q}\nA: {ask(m, q, **kw)['answer']}")
    print(c("1", "\n══ Source reliability (learned) ══"))
    for s in m.sources.sources.values():
        print(f"  {s.name:<14} prior {s.prior:.2f} → trust {s.trust:.2f}")


if __name__ == "__main__":
    main()
