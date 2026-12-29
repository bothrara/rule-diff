"""Reads the official instructions of a final rule, such as

    "2. Amend \u00a7 1026.43 by: a. Revising paragraphs (e)(2)(v) and (vi); b. Removing paragraph (f)."

They say which paragraphs a rule touches, so they are an answer key that somebody else wrote.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace

from .parse import ROMAN, clean, levels, plain, place

NUMBER = r"\d{3,4}\.\d+[a-z]?(?:(?:\([A-Za-z0-9]{1,4}\))*-\d+[a-z]?)?"  # 1026.43, but also 275.206(4)-1
SEC = re.compile(r"(?:\u00a7\u00a7?|[Ss]ections?)\s*(" + NUMBER + ")")
VERB = re.compile(r"\b(revis|add|remov|redesignat|delet|amend|reserv|correct|republish|suspend|withdraw|lift|stay)\w*", re.I)
PATHS = re.compile(r"(?:\(\*?[A-Za-z0-9]{1,5}\*?\)\s*)+")


@dataclass(frozen=True)
class Order:
    section: str
    path: tuple[str, ...]  # () is the whole section
    verb: str
    intro: bool = False
    day: str = ""  # only when the instruction names its own date


MONTHS = "January February March April May June July August September October November December".split()


def split(run: str) -> list[tuple[bool, str]]:
    return [(bool(a), b) for a, b in re.findall(r"\((\*?)([A-Za-z0-9]{1,5})\*?\)", run)]


def resolve(run: list[tuple[bool, str]], before: tuple[str, ...]) -> tuple[str, ...]:
    """"(e)(2)(v) and (vi)": the second path is short and takes its beginning from the first one."""
    def lev(p):
        st: dict[int, str] = {}
        for x in p:
            v, ks = x.strip("*"), levels(x[0] == "*", x.strip("*"))
            k = (3 if 2 in st else 1) if len(ks) == 2 else ks[0] if ks else 0
            for j in [j for j in st if j >= (k or 0)]:
                del st[j]
            st[k or 0] = v
        return st
    st = lev(before) if before else {}
    first_it, first = run[0]
    ks = levels(first_it, first)
    if not ks:
        return ()
    k = ks[0]
    if len(ks) == 2:
        k = 3 if (3 in st and max(st) >= 3) else 1
        if first in ROMAN and len(first) > 1 and 2 in st:
            k = 3
    base = {j: v for j, v in st.items() if j < k} if len(run) < 6 and k > 1 else {}
    base[k] = first
    for it, v in run[1:]:
        kk = place(base, it, v, [])
        if len(levels(it, v)) == 2:
            kk = 3 if 2 in base else 1
        if kk is None:
            return ()
        base = {j: x for j, x in base.items() if j < kk}
        base[kk] = v
    return tuple("*" + base[j] if j > 4 else base[j] for j in sorted(base))


def between(a: tuple[str, ...], b: tuple[str, ...]) -> list[tuple[str, ...]]:
    from .parse import index, order
    if len(a) != len(b) or a[:-1] != b[:-1]:
        return [a, b]
    x, y = a[-1].strip("*"), b[-1].strip("*")
    st = "*" if a[-1].startswith("*") else ""
    for k in ([5, 6] if st else [2, 4, 3, 1]):
        i, j = index(k, x) if not (k == 4 and x.islower()) else None, index(k, y) if not (k == 4 and y.islower()) else None
        if i is not None and j is not None and i < j < i + 60:
            o = order(k)
            return [a[:-1] + (st + (o[n] if o else str(n + 1)),) for n in range(i, j + 1)]
    return [a, b]


def orders(xml: bytes, part: str) -> tuple[list[Order], int]:
    """The orders for the sections of one part, and how many instructions were about appendices and comments."""
    root = ET.fromstring(xml)
    sec, day, out, other = None, "", [], 0
    skip, whole = False, False
    for el in root.iter():
        if el.tag == "SECTNO" and whole:  # "Add subpart B to read as follows": the new sections are only named in the text below
            n = re.search(NUMBER, "".join(el.itertext()))
            if n and n[0].startswith(part + "."):
                out.append(Order(n[0], (), "add"))
        if el.tag != "AMDPAR":
            continue
        t = plain(el).replace("\u2013", "-")
        numbered = bool(re.match(r"\s*\*?\d+\.", t))
        if re.search(rf"revis\w* [^.]{{0,60}}\bpart {part},? to read", t):  # the whole part is written again
            whole, skip, sec = True, True, None
            continue
        s = SEC.search(t)
        whole = bool(numbered and re.search(r"(?i)\b(add|revis)\w* (subparts? [A-Z]|part \d+)\b|\bsubparts? [A-Z]\b[^.]{0,80}\b(is|are) (added|revised)|\b[Rr]evise part \d+|\bpart \d+ is (revised|added)", t))
        if numbered:
            skip, sec = False, None
        if skip or re.search(r"(?i)supplement I|appendix|appendices|authority citation", t[: s.start()] if s else t):
            other += bool(numbered and re.search(r"(?i)supplement|append", t))
            skip = True  # until the next numbered instruction
            continue
        if s and (numbered or re.match(r"(?i)\s*(?:\*?[a-z0-9]+\.\s*)?(?:amend|revise|add|remove|in|section|\u00a7)", t)):
            sec = s[1]
        if not sec or not sec.startswith(part + "."):
            continue
        if whole:
            many = SEC.findall(t)
            out += [Order(x, (), "add") for x in many] if len(many) > 1 else []
            continue
        m = re.search(r"[Ee]ffective (" + "|".join(MONTHS) + r") (\d{1,2}), (\d{4})", t)
        if numbered:
            day = f"{m[3]}-{MONTHS.index(m[1]) + 1:02}-{int(m[2]):02}" if m else ""
        t = re.sub(r"as amended (?:at|by|on) [^,]*,", "", t)
        out += [replace(o, day=day) for o in read(t, sec)]
    return sorted(set(out), key=str), other


def read(t: str, sec: str) -> list[Order]:
    out: list[Order] = []
    parts = re.split(r"(?=\b(?:[Rr]evis|[Aa]dd|[Rr]emov|[Rr]edesignat|[Dd]elet|[Rr]eserv|[Cc]orrect|[Rr]epublish)\w*)", t)
    before: tuple[str, ...] = ()
    for ch in parts:
        v = VERB.match(ch)
        verb = v[1].lower() if v else ""
        quoted = re.sub("[\"\u201c][^\"\u201d]{0,400}[\"\u201d]", " ", ch)
        got = False
        for m in re.finditer(r"([Pp]aragraphs?|,|and|or|through|as|to|;|in)?\s*(" + PATHS.pattern + ")(\\s*(?:introductory text|intro))?", re.sub(r"\u00a7*\s*" + NUMBER, " ", quoted)):
            p = resolve(split(m[2]), before)
            if not p:
                continue
            if m[1] == "through" and out and got:
                for q in between(before, p):
                    out.append(Order(sec, q, verb))
            else:
                out.append(Order(sec, p, verb, bool(m[3])))
            before, got = p, True
        if not got and verb and "introductory text" in quoted:
            out.append(Order(sec, ("intro",), verb))
        elif not got and verb:
            if re.search(r"(?i)\bheading\b", quoted) and "text" not in quoted:
                out.append(Order(sec, ("#",), verb))
            elif re.search(r"(?i)definitions?\b", ch):
                names = re.findall(r"\*([^*]{2,120})\*|[\"\u201c]([^\"\u201d]{2,120})[\"\u201d]", ch)
                out += [Order(sec, ("term " + clean(a or b).lower().strip(" .,:;"),), verb) for a, b in names]
    if not out and re.search(r"(?i)\b(add|revis|remov|republish|reserv)", t) and not re.search(r"(?i)authority", t):
        out += [Order(x, (), "revis") for x in dict.fromkeys([sec, *re.findall(NUMBER, t)]) if x.split(".")[0] == sec.split(".")[0]]  # whole sections
    return out
