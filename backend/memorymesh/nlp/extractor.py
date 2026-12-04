"""Deterministic natural-language -> Claim extractor.

Rule based on purpose: it is fast, free, reproducible and explainable. Anything it
cannot parse is reported as UNPARSED instead of being guessed. For free-form text,
swap in `LLMExtractor` (same interface) or feed structured claims directly.
"""

from __future__ import annotations

import calendar
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from memorymesh.core.models import Claim, canon

I = re.IGNORECASE

# ----------------------------------------------------------------------------- dates
MON = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
DATE = (
    r"(?:\d{4}-\d{2}-\d{2}|\d{4}-\d{2}(?!\d)|" + MON + r"\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+" + MON + r"\.?,?\s+\d{4}|" + MON + r"\.?,?\s+\d{4}|"
    r"(?:19|20)\d{2}(?!\d)(?!\.\d)|yesterday|today|tomorrow|last\s+(?:week|month|year)|"
    r"next\s+(?:week|month|year))"
)
_MONTHNUM = {m[:3].lower(): i for i, m in enumerate(calendar.month_name) if m}


def _next_month(dt: datetime) -> datetime:
    return datetime(dt.year + (dt.month == 12), dt.month % 12 + 1, 1)


def parse_period(s: str, ref: datetime) -> Optional[Tuple[datetime, datetime]]:
    """Parse a date phrase into a half-open period [start, end)."""
    s = s.strip().lower().rstrip(".,")
    day = timedelta(days=1)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        d = datetime(int(m[1]), int(m[2]), int(m[3]))
        return d, d + day
    m = re.fullmatch(r"(\d{4})-(\d{2})", s)
    if m:
        d = datetime(int(m[1]), int(m[2]), 1)
        return d, _next_month(d)
    m = re.fullmatch(r"(" + MON + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s)
    if m:
        d = datetime(int(m[3]), _MONTHNUM[m[1][:3]], int(m[2]))
        return d, d + day
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+(" + MON + r")\.?,?\s+(\d{4})", s)
    if m:
        d = datetime(int(m[3]), _MONTHNUM[m[2][:3]], int(m[1]))
        return d, d + day
    m = re.fullmatch(r"(" + MON + r")\.?,?\s+(\d{4})", s)
    if m:
        d = datetime(int(m[2]), _MONTHNUM[m[1][:3]], 1)
        return d, _next_month(d)
    m = re.fullmatch(r"((?:19|20)\d{2})", s)
    if m:
        return datetime(int(m[1]), 1, 1), datetime(int(m[1]) + 1, 1, 1)
    today = datetime(ref.year, ref.month, ref.day)
    rel = {"today": 0, "yesterday": -1, "tomorrow": 1}
    if s in rel:
        d = today + timedelta(days=rel[s])
        return d, d + day
    m = re.fullmatch(r"(last|next)\s+(week|month|year)", s)
    if m:
        n = {"week": 7, "month": 30, "year": 365}[m[2]] * (-1 if m[1] == "last" else 1)
        d = today + timedelta(days=n)
        return d, d + day
    return None


def _temporal(s: str, ref: datetime) -> Tuple[str, Optional[Dict]]:
    """Find and strip one temporal phrase. Returns (clean_sentence, info)."""
    pats = [
        ("range", r"\bfrom\s+(" + DATE + r")\s+(?:to|until|through|-)\s+(" + DATE + r")"),
        ("until", r"\b(?:until|till|through|up\s+to|before)\s+(" + DATE + r")"),
        ("since", r"\b(?:as\s+of|since|starting|effective|beginning|from)\s+(" + DATE + r")"),
        ("at", r"\b(?:in|during|back\s+in|around|on|by|at|late|early|mid)\s+(" + DATE + r")"),
        ("at", r"\b(" + DATE + r")\b"),
    ]
    for kind, rx in pats:
        m = re.search(rx, s, I)
        if not m:
            continue
        p1 = parse_period(m.group(1), ref)
        if not p1:
            continue
        info: Dict = {"kind": kind, "p1": p1}
        if kind == "range":
            p2 = parse_period(m.group(2), ref)
            if not p2:
                continue
            info["p2"] = p2
        s = (s[: m.start()] + " " + s[m.end() :]).strip()
        return re.sub(r"\s+", " ", s).strip(" ,"), info
    return s, None


# ----------------------------------------------------------------------------- vocab
ENVS = {
    "production": "production",
    "prod": "production",
    "staging": "staging",
    "stage": "staging",
    "dev": "development",
    "development": "development",
    "test": "test",
    "testing": "test",
    "qa": "qa",
    "uat": "uat",
    "sandbox": "sandbox",
    "canary": "canary",
    "preprod": "preprod",
}
ENV_RE = re.compile(
    r"\b(?:in|on|for|under|within)\s+(?:the\s+)?(" + "|".join(ENVS) + r")(?:\s+(?:environment|env|cluster|tier))?\b", I
)

CHANGE_V = (
    r"(?:migrat(?:ed|es?)|upgrad(?:ed|es?)|downgrad(?:ed|es?)|switch(?:ed|es)?|chang(?:ed|es?)|"
    r"updat(?:ed|es?)|mov(?:ed|es?)|relocat(?:ed|es?)|transition(?:ed|s)?|transferr?(?:ed|s)?|"
    r"promot(?:ed|es?)|rolled\s+back|rolls\s+back|reverted|reverts)"
)
PAST_VERBS = {"used", "lived", "resided", "worked", "ran", "liked", "disliked", "owned"}
PRONOUNS = {"it", "he", "she", "they", "this", "that", "its", "their", "we"}
ROLES = (
    r"cto|ceo|cfo|cio|ciso|coo|cpo|manager|director|engineer|developer|architect|admin|administrator|"
    r"analyst|designer|lead|head|vp|president|founder|intern|scientist|consultant|specialist|officer"
)
ATTR_ALIASES = {
    "city": "location",
    "office": "location",
    "job": "role",
    "title": "role",
    "position": "role",
    "company": "employer",
    "ip": "ip_address",
    "address": "ip_address",
    "mail": "email",
    "e_mail": "email",
    "state": "status",
}

VER_RE = re.compile(
    r"^(?P<fam>[A-Za-z][\w.+#-]*(?:\s+[A-Za-z][\w.+#-]*)?)\s+v?(?P<ver>\d+(?:\.\d+)*"
    r"(?:[-.]?(?:rc|beta|alpha|lts)\d*)?)$",
    I,
)
BARE_VER = re.compile(r"^v?(\d+(?:\.\d+)+)$", I)
EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")
IP_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def slug(s: str) -> str:
    s = re.sub(r"^(the|a|an|its|their|his|her|our)\s+", "", s.strip().lower())
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return ATTR_ALIASES.get(s, s)


def clean_value(v: str) -> str:
    v = v.strip().strip(",;:").rstrip(".")
    v = re.sub(r"^(?:to|on)\s+", "", v, flags=I)
    return v.strip()


def classify(obj: str, default_attr: str, family_hint: Optional[str] = None) -> Tuple[str, str, Optional[str]]:
    """Decide which attribute an object phrase belongs to (version/email/ip/default)."""
    obj = clean_value(re.sub(r"^(?:the|a|an)\s+", "", clean_value(obj), flags=I))
    m = VER_RE.match(obj)
    if m:
        return f"{slug(m['fam'])}_version", m["ver"], m["fam"]
    m = BARE_VER.match(obj)
    if m:
        return (f"{slug(family_hint)}_version" if family_hint else "version"), m[1], family_hint
    if EMAIL_RE.match(obj):
        return "email", obj, None
    if IP_RE.match(obj):
        return "ip_address", obj, None
    return default_attr, obj, None


def _split_objs(obj: str) -> List[str]:
    parts = re.split(r"\s*(?:,\s*and\s+|,\s*|\s+and\s+|\s*&\s*)", clean_value(obj))
    return [p for p in (x.strip() for x in parts) if p]


# ----------------------------------------------------------------------------- patterns
Raw = Dict
_PATTERNS: List[Tuple[re.Pattern, callable]] = []


def _pat(rx: str):
    def deco(fn):
        _PATTERNS.append((re.compile(rx, I), fn))
        return fn

    return deco


def _default_attr_for(verb: str) -> str:
    v = verb.lower()
    if v.startswith(("mov", "relocat")):
        return "location"
    if v.startswith("promot"):
        return "role"
    if v.startswith("transfer"):
        return "team"
    return "platform"


def _change(m, attr, value, prior=None) -> List[Raw]:
    return [{"subj": m["subj"], "attr": attr, "value": value, "marker": "change", "prior": prior}]


@_pat(
    r"^(?P<subj>.+?)\s+(?P<verb>" + CHANGE_V + r")\s+(?:(?:its|their|his|her|the)\s+(?P<attr>[\w -]+?)\s+)?"
    r"from\s+(?P<old>.+?)\s+to\s+(?P<new>.+)$"
)
def _from_to(m):
    dflt = _default_attr_for(m["verb"])
    if m["attr"]:
        return _change(m, slug(m["attr"]), clean_value(m["new"]), clean_value(m["old"]))
    a_old, v_old, fam = classify(m["old"], dflt)
    a_new, v_new, _ = classify(m["new"], dflt, fam)
    return _change(m, a_new, v_new, v_old)


@_pat(
    r"^(?P<subj>.+?)\s+(?:" + CHANGE_V + r"|set|raised|lowered|increased|decreased|bumped)\s+"
    r"(?:its|their|the|his|her)\s+(?P<attr>[\w -]+?)\s+to\s+(?P<obj>.+)$"
)
def _attr_change(m):
    a, v, _ = classify(m["obj"], slug(m["attr"]))
    return _change(m, slug(m["attr"]) if a == slug(m["attr"]) else a, v)


@_pat(
    r"^(?P<subj>.+?)\s+(?:has|have)\s+(?P<obj>\d+(?:[.,]\d+)?\s*[a-zA-Z]{0,4})\s+(?:of\s+)?"
    r"(?P<attr>[a-zA-Z][\w-]*(?:\s[a-zA-Z][\w-]*)?)$"
)
def _has_qty(m):
    return [{"subj": m["subj"], "attr": slug(m["attr"]), "value": m["obj"].strip()}]


@_pat(r"^(?P<subj>.+?)'s?\s+(?P<attr>[\w -]+?)\s+(?:is|are|=|:)\s+(?P<obj>.+)$")
def _possessive(m):
    attr = slug(m["attr"])
    a, v, _ = classify(m["obj"], attr)
    if a == "version":  # "Python version is 3.12" -> python_version
        a = attr
    return [{"subj": m["subj"], "attr": a, "value": v}]


@_pat(r"^the\s+(?P<attr>[\w -]+?)\s+(?:of|for)\s+(?P<subj>.+?)\s+(?:is|are)\s+(?P<obj>.+)$")
def _the_x_of(m):
    return [{"subj": m["subj"], "attr": slug(m["attr"]), "value": clean_value(m["obj"])}]


@_pat(r"^(?P<subj>.+?)\s+(?:has|have)\s+(?:an?\s+|the\s+)?(?P<attr>[\w -]+?)\s+(?:of|set\s+to|=|:)\s+(?P<obj>.+)$")
def _has_attr(m):
    return [{"subj": m["subj"], "attr": slug(m["attr"]), "value": clean_value(m["obj"])}]


@_pat(r"^(?P<subj>.+?)\s+(?:listens?|is\s+listening|is\s+exposed|runs?)\s+on\s+port\s+(?P<obj>\d+)$")
def _port(m):
    return [{"subj": m["subj"], "attr": "port", "value": m["obj"]}]


@_pat(r"^(?P<subj>.+?)\s+(?:left|quit|resigned\s+from|departed|was\s+laid\s+off\s+from)\s+(?P<obj>.+)$")
def _left(m):
    return [{"subj": m["subj"], "attr": "employer", "value": clean_value(m["obj"]), "marker": "change", "neg": True}]


@_pat(
    r"^(?P<subj>.+?)\s+(?P<verb>works?|worked|joined|is\s+employed(?:\s+(?:by|at))?)\s+(?P<prep>(?:at|for)\s+)?(?P<obj>.+)$"
)
def _employer(m):
    v = m["verb"].lower()
    if v.startswith("work") and not m["prep"]:
        r = re.match(r"^as\s+(?:an?\s+|the\s+)?(.+)$", m["obj"], I)  # "works as X" is a role
        if r:
            return [{"subj": m["subj"], "attr": "role", "value": clean_value(r[1]), "past": v == "worked"}]
        return []
    return [
        {
            "subj": m["subj"],
            "attr": "employer",
            "value": clean_value(m["obj"]),
            "marker": "change" if v == "joined" else None,
            "past": v == "worked",
        }
    ]


@_pat(
    r"^(?P<subj>.+?)\s+(?:is|are)\s+(?:the\s+|our\s+|an?\s+)?(?P<obj>(?:[\w-]+\s+){0,3}?(?:"
    + ROLES
    + r")(?:\s+of\s+[\w ]+)?)$"
)
def _role(m):
    return [{"subj": m["subj"], "attr": "role", "value": clean_value(m["obj"])}]


@_pat(r"^(?P<subj>.+?)\s+(?:became|becomes|become)\s+(?:the\s+|our\s+|an?\s+)?(?P<obj>.+)$")
def _became(m):
    return _change(m, "role", clean_value(m["obj"]))


@_pat(r"^(?P<subj>.+?)\s+(?:is|are)\s+(?:owned|managed|maintained|run|operated|administered)\s+by\s+(?P<obj>.+)$")
def _owner(m):
    return [{"subj": m["subj"], "attr": "owner", "value": clean_value(m["obj"])}]


@_pat(r"^(?P<subj>.+?)\s+(?P<verb>likes?|liked|loves?|enjoys?|prefers?|dislikes?|disliked|hates?)\s+(?P<obj>.+)$")
def _opinion(m):
    neg = m["verb"].lower().startswith(("dislike", "hate"))
    out = []
    for o in _split_objs(m["obj"]):
        out.append(
            {
                "subj": m["subj"],
                "attr": f"opinion:{canon(o)}",
                "value": "dislikes" if neg else "likes",
                "past": m["verb"].lower() in PAST_VERBS,
            }
        )
    return out


@_pat(
    r"^(?P<subj>.+?)\s+(?:is|are)\s+(?:currently\s+|now\s+|back\s+)?(?P<obj>down|up|offline|online|degraded|"
    r"deprecated|decommissioned|retired|healthy|unhealthy|stopped|paused|active|inactive|running)$"
)
def _status(m):
    return [{"subj": m["subj"], "attr": "status", "value": m["obj"].lower()}]


@_pat(r"^(?P<subj>.+?)'s?\s+(?P<attr>[\w -]+?)\s+(?:" + CHANGE_V + r")\s+to\s+(?P<obj>.+)$")
def _poss_change(m):
    a, v, _ = classify(m["obj"], slug(m["attr"]))
    return _change(m, slug(m["attr"]) if a == "version" else a, v)


@_pat(r"^the\s+(?P<attr>[\w -]+?)\s+(?:of|for)\s+(?P<subj>.+?)\s+(?:" + CHANGE_V + r")\s+to\s+(?P<obj>.+)$")
def _the_x_change(m):
    a, v, _ = classify(m["obj"], slug(m["attr"]))
    return _change(m, slug(m["attr"]) if a == "version" else a, v)


@_pat(
    r"^(?P<subj>.+?)\s+(?:is\s+|are\s+|has\s+been\s+)?(?P<obj>decommissioned|retired|deprecated|archived|shut\s+down)$"
)
def _lifecycle(m):
    return [{"subj": m["subj"], "attr": "status", "value": m["obj"].lower(), "marker": "change"}]


@_pat(r"^(?P<subj>.+?)\s+(?P<verb>" + CHANGE_V + r")\s+to\s+(?P<obj>.+)$")
def _change_to(m):
    a, v, _ = classify(m["obj"], _default_attr_for(m["verb"]))
    return _change(m, a, v)


@_pat(
    r"^(?P<subj>.+?)\s+(?P<verb>lives?|lived|resides?|resided|is\s+based|is\s+located|is\s+hosted|"
    r"is\s+headquartered|is\s+deployed)\s+(?:in|at|on)\s+(?P<obj>.+)$"
)
def _location(m):
    return [
        {"subj": m["subj"], "attr": "location", "value": clean_value(m["obj"]), "past": m["verb"].lower() in PAST_VERBS}
    ]


@_pat(
    r"^(?P<subj>.+?)\s+(?P<verb>is\s+using|is\s+running|uses?|used|runs?\s+on|runs?|ran|is\s+built\s+(?:with|on)|"
    r"has\s+installed|installed|depends\s+on|relies\s+on|targets?|requires?|is\s+on)\s+(?P<obj>.+)$"
)
def _uses(m):
    out = []
    objs = _split_objs(m["obj"]) if not VER_RE.match(clean_value(m["obj"])) else [clean_value(m["obj"])]
    for o in objs:
        a, v, _ = classify(o, "uses")
        out.append({"subj": m["subj"], "attr": a, "value": v, "past": m["verb"].lower() in PAST_VERBS})
    return out


@_pat(r"^(?P<subj>.+?)\s+(?:is|are)\s+(?:currently\s+)?in\s+(?P<obj>.+)$")
def _is_in(m):
    return [{"subj": m["subj"], "attr": "location", "value": clean_value(m["obj"])}]


# ----------------------------------------------------------------------------- sentence
HEDGE_RE = re.compile(
    r"\b(?:i think|i believe|i heard|maybe|probably|perhaps|apparently|reportedly|"
    r"supposedly|allegedly|might|possibly|rumou?red)\b[, ]*",
    I,
)
CONFIRM_RE = re.compile(r"\b(?:confirmed|verified|officially|definitely)\b[, ]*", I)
CORRECTION_RE = re.compile(
    r"^(?:actually|correction|to correct|sorry|wait|oops|update|erratum)\b[,:\- ]*|"
    r"\bi meant\b[,: ]*|\bthat was wrong\b[,: ]*",
    I,
)
NOW_RE = re.compile(r"\b(?:now|currently|at the moment|these days|as it stands)\b[, ]*", I)
NEG_RE = re.compile(
    r"\b(?:no longer|not anymore|never|isn't|aren't|is not|are not|does not|do not|doesn't|"
    r"don't|did not|didn't|has not|hasn't|have not|haven't|was not|wasn't|were not|weren't)\b",
    I,
)
PASSIVE_RE = re.compile(
    r"\b(?:is|was|were|are|has been|have been|had been|got|gets|being)\s+(?=" + CHANGE_V + r"\b)", I
)
FUTURE_RE = re.compile(
    r"\b(?:will|going to|plans? to|planned to|is scheduled to|is set to|expected to)\s+(?:be\s+)?", I
)
PAST_RE = re.compile(r"\b(?:used to be|used to|previously|formerly|once|earlier|originally|back then)\b[, ]*", I)
BECAUSE_RE = re.compile(r"\s*,?\s*\b(?:because|given that|assuming(?: that)?|due to the fact that)\b\s+", I)


def _clean_subject(subj: str, last: Optional[str]) -> Optional[str]:
    subj = subj.strip(" ,;:")
    subj = re.sub(r"^(?:and|but|also|so|then|however|meanwhile|note that|fyi|btw)[, ]+", "", subj, flags=I)
    if subj.lower() in PRONOUNS:
        return last
    subj = re.sub(r"^(?:the|our)\s+", "", subj, flags=I).strip()
    if not subj or len(subj.split()) > 6:
        return None
    return subj


def _parse_clause(s: str, ref: datetime, last: Optional[str]) -> List[Claim]:
    s = re.sub(r"\s+", " ", s.replace("’", "'").strip().rstrip(".!?").strip())
    if not s:
        return []
    marker: Optional[str] = None
    certainty = 1.0
    # context ("in staging")
    contexts = []
    for m in ENV_RE.finditer(s):
        contexts.append(ENVS[m.group(1).lower()])
    s = ENV_RE.sub(" ", s)
    s = re.sub(r"^\s*,\s*|\s+,", "", s)
    # correction / hedge / confirmation
    if CORRECTION_RE.search(s):
        marker = "correction"
        s = CORRECTION_RE.sub(" ", s)
    if HEDGE_RE.search(s):
        certainty = 0.6
        s = HEDGE_RE.sub(" ", s)
    s = CONFIRM_RE.sub(" ", s)
    s, tinfo = _temporal(s, ref)
    if NOW_RE.search(s):
        marker = marker or "now"
        s = NOW_RE.sub(" ", s)
    negated = False
    if NEG_RE.search(s):
        negated = True
        if re.search(r"\bno longer\b|\bnot anymore\b", s, I):
            marker = marker or "change"
        s = re.sub(r"\b(?:no longer|not anymore|never|any\s?more|any longer|at all)\b", " ", s, flags=I)
        s = re.sub(r"\b(?:isn't|is not)\b", "is", s, flags=I)
        s = re.sub(r"\b(?:aren't|are not)\b", "are", s, flags=I)
        s = re.sub(r"\b(?:wasn't|was not)\b", "was", s, flags=I)
        s = re.sub(r"\b(?:weren't|were not)\b", "were", s, flags=I)
        s = re.sub(r"\b(?:hasn't|has not)\b", "has", s, flags=I)
        s = re.sub(r"\b(?:haven't|have not)\b", "have", s, flags=I)
        s = re.sub(r"\b(?:does not|do not|doesn't|don't|did not|didn't)\b", " ", s, flags=I)
    s = PASSIVE_RE.sub(" ", s)
    tense = "present"
    if FUTURE_RE.search(s):
        tense = "future"
        s = FUTURE_RE.sub(" ", s)
    if PAST_RE.search(s):
        tense = "past"
        s = re.sub(r"\bused to be\b", "is", s, flags=I)
        s = PAST_RE.sub(" ", s)
    if re.search(r"\b(?:was|were|had)\b", s, I):
        tense = "past" if tense == "present" else tense
        s = re.sub(r"\bwas\b", "is", s, flags=I)
        s = re.sub(r"\bwere\b", "are", s, flags=I)
        s = re.sub(r"\bhad\b", "has", s, flags=I)
    s = re.sub(r"\s+", " ", s).strip(" ,")

    raws: List[Raw] = []
    for rx, fn in _PATTERNS:
        m = rx.match(s)
        if m:
            raws = fn(m)
            if raws:
                break
    claims: List[Claim] = []
    for r in raws:
        subj = _clean_subject(r["subj"], last)
        if not subj or not r.get("value"):
            continue
        t = tense
        mk = r.get("marker") or marker
        if r.get("marker") == "change" and marker == "correction":
            mk = "correction"
        if r.get("past") and t == "present" and mk != "change":
            t = "past"
        if mk == "change" and t == "past":
            t = "present"  # a dated change event, not a past state
        vfrom = vto = None
        explicit = implicit_end = False
        if tinfo:
            k, p1 = tinfo["kind"], tinfo["p1"]
            if k == "range":
                vfrom, vto, explicit = p1[0], tinfo["p2"][0], True
            elif k == "until":
                vto = p1[0]
                vfrom = None if t == "past" else ref
            elif k == "since":
                vfrom, explicit = p1[0], True
            else:  # at / in
                if t == "past" and mk != "change":
                    vfrom, vto, explicit = p1[0], p1[1], True
                else:
                    vfrom, explicit = p1[0], True
        else:
            if t == "present":
                vfrom = ref
            elif t == "past":
                vto, implicit_end = ref, True
            else:
                vfrom = ref + timedelta(days=1)
        if t == "future" and not explicit:
            vfrom = ref + timedelta(days=1)
        claims.append(
            Claim(
                subject=subj,
                attribute=r["attr"],
                value=r["value"],
                negated=bool(r.get("neg")) != negated,
                tense=t,
                valid_from=vfrom,
                valid_to=vto,
                explicit_from=explicit,
                implicit_end=implicit_end,
                marker=mk,
                prior_value=r.get("prior"),
                context=list(dict.fromkeys(contexts)),
                certainty=certainty,
                sentence=s,
            )
        )
    return claims


def split_sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])|\n+|;\s+", text.strip())
    return [p.strip() for p in parts if p and p.strip()]


class RuleExtractor:
    name = "rules"

    def extract(self, text: str, ref: datetime) -> Tuple[List[Claim], List[str]]:
        """Returns (claims, unparsed_sentences)."""
        claims: List[Claim] = []
        unparsed: List[str] = []
        last: Optional[str] = None
        for sent in split_sentences(text):
            main, premise_txt = sent, None
            pm = BECAUSE_RE.search(sent)
            if pm:
                main, premise_txt = sent[: pm.start()], sent[pm.end() :]
            got = _parse_clause(main, ref, last)
            if not got:
                unparsed.append(sent)
                continue
            last = got[0].subject
            if premise_txt:
                prem = _parse_clause(premise_txt, ref, last)
                if prem:
                    for c in got:
                        c.premise = prem[0]
            claims.extend(got)
        return claims, unparsed


class LLMExtractor:
    """Optional: LLM-backed extraction for free-form text (needs `pip install anthropic`
    and ANTHROPIC_API_KEY). Returns the same Claim objects. Untested without a key."""

    name = "llm"

    PROMPT = (
        "Extract factual claims as JSON list. Each item: subject, attribute (snake_case), value, "
        "negated(bool), tense(present|past|future), marker(change|correction|now|null), "
        "valid_from(ISO date|null), valid_to(ISO date|null), context(list of env words). "
        "Use attribute '<family>_version' for software versions, 'location', 'employer', 'role', "
        "'owner', 'status'. Reference date: {ref}. Text: {text}\nJSON only."
    )

    def __init__(self, model: str = "claude-sonnet-5-5"):
        import anthropic  # lazy import

        self.client, self.model = anthropic.Anthropic(), model

    def extract(self, text: str, ref: datetime) -> Tuple[List[Claim], List[str]]:
        import json

        from memorymesh.core.models import parse_iso

        msg = self.client.messages.create(
            model=self.model,
            max_tokens=1500,
            messages=[{"role": "user", "content": self.PROMPT.format(ref=ref.date().isoformat(), text=text)}],
        )
        raw = msg.content[0].text
        items = json.loads(raw[raw.index("[") : raw.rindex("]") + 1])
        out = []
        for it in items:
            t = it.get("tense", "present")
            vf, vt = parse_iso(it.get("valid_from")), parse_iso(it.get("valid_to"))
            out.append(
                Claim(
                    it["subject"],
                    it["attribute"],
                    str(it["value"]),
                    bool(it.get("negated")),
                    t,
                    vf or (ref if t == "present" else None),
                    vt or (ref if t == "past" else None),
                    explicit_from=bool(vf),
                    implicit_end=(t == "past" and not vt),
                    marker=it.get("marker"),
                    context=it.get("context", []),
                    sentence=text,
                )
            )
        return out, []
