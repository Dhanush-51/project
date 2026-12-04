"""Answer composition: text, one-line summary, typed caveats."""

from __future__ import annotations

from typing import Dict, List

from memorymesh.core.models import ACTIVE, DISPUTED, INVALIDATED, Memory, iso
from memorymesh.core.schema import pretty_attr, spec_for
from memorymesh.query.facts import band


def compose(mesh, res, facts_m: List[Memory], at, window, history_mode, note):
    """Returns (full answer text, one-line summary, typed caveats)."""
    name = res.get("subject_name", "")
    when = f" (as of {at.date()})" if (at.date() != mesh.now().date() or window) else ""
    caveats: List[Dict[str, str]] = []
    if not facts_m:
        past = [f for f in res["history"] if f["state"] == "historical"]
        extra = ""
        if past:
            extra = (
                " Earlier: " + "; ".join(f"{f['value']} (until {(f['valid_to'] or '')[:10]})" for f in past[-3:]) + "."
            )
        text = f"No valid memory for {name}{when}.{extra}"
        return text, f"No valid memory for {name}{when}.", [{"kind": "none", "text": "nothing currently valid"}]
    attr = facts_m[0].attribute
    pa = pretty_attr(attr)
    parts = []
    disputed = [m for m in facts_m if m.status == DISPUTED]
    if len(disputed) > 1:
        opts = " vs ".join(f"'{m.value}' (conf {mesh.conf(m, at):.2f}, from {m.evidence[-1].source})" for m in disputed)
        parts.append(f"CONFLICT — {name} {pa}: {opts}. Unresolved; treat as uncertain.")
        caveats.append(
            {"kind": "conflict", "text": "unresolved contradiction between " + " / ".join(m.value for m in disputed)}
        )
    else:
        top = facts_m[0]
        c = mesh.conf(top, at)
        vals = ", ".join(m.value for m in facts_m) if spec_for(attr).cardinality == "many" else top.value
        since = f", since {top.valid_from.date()}" if top.valid_from else ""
        parts.append(f"{name} · {pa}: {vals} ({band(c)} confidence {c:.2f}{since}).")
    summary = parts[0]
    for m in facts_m[:3]:
        if mesh.freshness(m, at) < 0.6:
            parts.append(f"⚠ '{m.value}' was last confirmed long ago and may be outdated — re-verify.")
            caveats.append(
                {
                    "kind": "stale",
                    "text": f"'{m.value}' not re-confirmed recently (half-life {mesh.half_life(m.attribute):.0f} d)",
                }
            )
            break
    for m in facts_m[:3]:
        if m.review:
            parts.append(
                f"⚠ '{m.value}' depends on {m.review['premise']}, which changed ({m.review['reason']}) — needs review."
            )
            caveats.append(
                {"kind": "needs_review", "text": f"premise {m.review['premise']} changed: {m.review['reason']}"}
            )
            break
    prev = [
        f
        for f in res["history"]
        if f["state"] == "historical"
        and f["status"] == ACTIVE
        and f["attribute"] == attr
        and f["valid_to"]
        and f["valid_to"] <= iso(at)
        and not (f["note"] or "").startswith("refined by")
    ]
    if prev:
        parts.append(
            "Previously: " + "; ".join(f"{f['value']} (until {(f['valid_to'] or '')[:10]})" for f in prev[-3:]) + "."
        )
        caveats.append({"kind": "history", "text": f"{len(prev)} earlier value(s)"})
    rej = [f for f in res["rejected"] if f["attribute"] == attr]
    if rej:
        parts.append(
            "Not believed: "
            + "; ".join(f"'{f['value']}' ({'wrong' if f['status'] == INVALIDATED else 'rejected'})" for f in rej[-3:])
            + "."
        )
        caveats.append({"kind": "rejected", "text": f"{len(rej)} contradicted claim(s) kept for audit"})
    oc = res["other_contexts"]
    if oc and not res["context"]:
        parts.append(
            "Also (other contexts): " + "; ".join(f"{', '.join(f['context'])}: {f['value']}" for f in oc) + "."
        )
        caveats.append(
            {"kind": "other_contexts", "text": "differs in " + ", ".join(sorted({c for f in oc for c in f["context"]}))}
        )
    if note:
        parts.append(f"({note})")
        caveats.append({"kind": "context_fallback", "text": note})
    return " ".join(parts), summary, caveats


# ---------------------------------------------------------------------------------- profile & diff
