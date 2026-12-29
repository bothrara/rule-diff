"""Real sections with edits planted by code, so the right answer is known. Sections come from the newest version."""
from __future__ import annotations

import random
import re

from .evaluate import load
from .fetch import DATA
from .parse import LABEL, part, show

SAME = [("prior to", "before"), ("in accordance with", "according to"), ("pursuant to", "under"), ("with respect to", "regarding"), ("in the event that", "if"),
        ("obtain", "get"), ("provided that", "as long as"), ("at the time", "when"), ("for purposes of", "for the purposes of"), ("such as", "for example"), ("commence", "begin"), ("subsequent to", "after")]
DUTIES = ["The institution must keep a record of each request for two years.", "The institution must also send a copy to the consumer by mail.",
          "The institution must confirm receipt in writing within five business days.", "The institution must not charge a fee for this service.",
          "The institution must name one employee who answers questions about this paragraph.", "The institution must test this process once a year and keep the results.",
          "The institution must offer the same information in Spanish.", "The institution may not share this information with an affiliate."]
LIMITS = ["This paragraph does not apply to an institution with total assets of less than $100 million.", "This paragraph also applies to an agent that acts for the institution.",
          "This paragraph does not apply to an account opened before January 1, 2010.", "This paragraph applies only to accounts held by a natural person."]
WHO = r"(?:creditor|servicer|institution|adviser|bank|issuer|assignee|person|company|provider|organization|lender)"


def edit(kind: str, t: str, r: random.Random) -> str | None:
    if kind == "wording":
        c = [(a, b) for a, b in SAME if re.search(r"\b" + a + r"\b", t)]
        if not c:
            return None
        a, b = r.choice(c)
        return re.sub(r"\b" + a + r"\b", b, t, count=1)
    if kind == "new_duty":
        if r.random() < 0.5 and (m := re.search(WHO + r"\b[^.;]{0,30}? may (?!not|be )", t)):
            return t[: m.end() - 4] + "must " + t[m.end():]
        return t + " " + r.choice(DUTIES) if t.endswith(".") else None
    if kind == "dropped_duty":
        if r.random() < 0.5 and (m := re.search(WHO + r"\b[^.;]{0,30}? (must|shall) (?!not|be )", t)):
            return t[: m.start(1)] + "may" + t[m.end(1):]
        s = re.split(r"(?<=[a-z)]\.) (?=[A-Z])", t)
        c = [i for i in range(1, len(s)) if re.search(r"\b(must|shall)\b", s[i]) and WHO and re.search(WHO, s[i])]
        if not c:
            return None
        i = r.choice(c)
        return " ".join(s[:i] + s[i + 1:])
    if kind == "number":
        c = [m for m in re.finditer(r"(?<![\d.(\u00a7,])(\d{1,3}(?:,\d{3})+|\d{1,3})(?= (?:days|business days|months|years|percent|calendar days))|(?<=\$)\d[\d,]*", t)]
        if not c:
            return None
        m = r.choice(c)
        n = int(m[0].replace(",", ""))
        return t[: m.start()] + f"{max(1, r.choice([n * 2, n + 5, n + 10, n // 2])) if n > 1 else 3:,}" + t[m.end():]
    if kind == "scope":
        return t + " " + r.choice(LIMITS) if t.endswith(".") else None


def next_label(x: str) -> str | None:
    from .parse import ROMAN, UPPER
    if x.isdigit():
        return str(int(x) + 1)
    if x in ROMAN[:28]:
        return ROMAN[ROMAN.index(x) + 1]
    return UPPER[UPPER.index(x) + 1] if x in UPPER[:-1] else None


def shift(sec: dict, r: random.Random) -> tuple[dict, tuple, dict] | None:
    """Puts a new paragraph between two others, so that all later ones get the next label."""
    lead = [p for p in sec if p and p[-1].isdigit() and int(p[-1]) >= 2 and len([x for x in LABEL.findall(sec[p][:12])]) == 1]
    lead = [p for p in lead if p[:-1] + (str(int(p[-1]) + 1),) in sec]
    if not lead:
        return None
    at = r.choice(lead)
    n, d = len(at), int(at[-1])
    out, was = {}, {}
    for p, t in sec.items():
        if len(p) >= n and p[: n - 1] == at[:-1] and p[n - 1].isdigit() and int(p[n - 1]) >= d:
            q = p[: n - 1] + (str(int(p[n - 1]) + 1),) + p[n:]
            if p == at:
                out[at] = f"({d}) " + r.choice(DUTIES)
            out[q] = re.sub(r"^\(\d+\)", f"({q[-1]})", t) if len(p) == n else t
            was[q] = p
        else:
            out[p] = t
    return out, at, was


def cases(parts: list[tuple[str, str]], n: int, seed: int) -> list[dict]:
    r = random.Random(seed)
    pool = []
    for t, p in parts:
        f = sorted((DATA / f"parts/{t}_{p}").glob("*.xml.gz"))[-1]
        pool += [(s, x) for s, x in part(load(f)).items() if 10 <= len(x) <= 200]
    r.shuffle(pool)
    out = []
    for s, old in pool:
        if len(out) == n:
            break
        new, truth, was = dict(old), {}, {}
        if (z := shift(old, r)):
            new, at, was = z
            truth[at] = "new_duty"
        for kind in ("new_duty", "dropped_duty", "number", "scope", "wording", "wording"):
            c = [p for p in new if p and p != ("#",) and p not in truth and len(new[p]) > 60]
            r.shuffle(c)
            for p in c:
                e = edit(kind, new[p], r)
                if e and e != new[p]:
                    new[p] = e
                    truth[p] = kind
                    break
        if len(truth) >= 4:
            out.append({"section": s, "old": old, "new": new, "truth": truth, "moved": was})
    return out


def text(sec: dict) -> str:
    return "\n".join(sec.values())


__all__ = ["cases", "text", "show"]
