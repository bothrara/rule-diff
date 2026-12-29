"""Turns the XML of one regulation part into {section: {paragraph path: text}}.

A paragraph is known by its path, for example ("b", "2", "iii"). The XML does not give the path: every paragraph only starts
with its last label, such as "(iii)", so the levels have to be worked out. The order of levels in the CFR is
(a) (1) (i) (A) (1 in italics) (i in italics).
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx",
         "xxi", "xxii", "xxiii", "xxiv", "xxv", "xxvi", "xxvii", "xxviii", "xxix", "xxx"]
LETTERS = [chr(97 + i) for i in range(26)] + [chr(97 + i) * 2 for i in range(26)] + [chr(97 + i) * 3 for i in range(26)]
UPPER = [x.upper() for x in LETTERS]
LABEL = re.compile(r"\s*\((\*?)([A-Za-z]{1,5}|\d{1,3})\*?\)")
HEADING_THEN_LABEL = re.compile(r"\s*\*[^*]{1,300}\*\s*[\u2014\u2013.:-]*\s*(?=\(\*?(?:[A-Za-z]{1,5}|\d{1,3})\*?\))")


def order(level: int) -> list[str] | None:
    return {1: LETTERS, 3: ROMAN, 4: UPPER, 6: ROMAN}.get(level)


def index(level: int, value: str) -> int | None:
    o = order(level)
    if o is None:
        return int(value) - 1 if value.isdigit() else None
    return o.index(value) if value in o else None


def levels(italic: bool, value: str) -> list[int]:
    if value.isdigit():
        return [5] if italic else [2]
    if italic:
        return [6]
    if value.isupper():
        return [4]
    return [k for k in (3, 1) if index(k, value) is not None]


def place(stack: dict[int, str], italic: bool, value: str, ahead: list[str]) -> int | None:
    """The level of a label. Only small letters are unclear: (i), (v), (x) and so on are letters and Roman numbers."""
    c = levels(italic, value)
    if len(c) < 2:
        return c[0] if c else None

    def follows(k: int) -> bool:
        n = index(k, value)
        if k in stack:
            return index(k, stack[k]) == n - 1
        return n == 0 and (k == 1 or any(j < k for j in stack))

    fits = [k for k in c if follows(k)]
    if len(fits) == 1:
        return fits[0]
    if len(fits) == 2:  # after (h)(2) comes (i): is it (h)(2)(i) or paragraph (i)? The labels after it decide
        if 2 not in stack:
            return 1
        r, a = ROMAN[index(3, value) + 1], LETTERS[index(1, value) + 1]
        for x in ahead:
            if x == r:
                return 3
            if x in (a, value):  # another (i) soon after means that this one was the letter
                return 1
        return 3 if 2 in stack else 1
    return 3 if 2 in stack and value in ROMAN[:12] and len(value) > 1 else 1


def plain(el: ET.Element) -> str:
    """Text of an element. Italics are kept as *...* because an italic 1 is another level than an upright 1."""
    out = [el.text or ""]
    for ch in el:
        if ch.tag in ("FTREF", "SU"):
            out.append("")
        elif ch.tag in ("I", "E", "EM"):
            out.append("*" + plain(ch).replace("*", "") + "*")
        else:
            out.append(plain(ch))
        out.append(ch.tail or "")
    return re.sub(r"\s+", " ", "".join(out)).strip()


def labels_of(text: str) -> tuple[list[tuple[bool, str]], str]:
    """The labels at the start of a paragraph: "(c) *Title*-(1) *General.* Text" gives c, 1 and the rest."""
    found, pos = [], 0
    while True:
        m = LABEL.match(text, pos)
        if not m:
            break
        found.append((bool(m[1]), m[2]))
        pos = m.end()
        h = HEADING_THEN_LABEL.match(text, pos)
        if h:
            pos = h.end()
    return found, text


def clean(text: str) -> str:
    text = html.unescape(text).replace("*", "")
    for a, b in (("\u201c", '"'), ("\u201d", '"'), ("\u2019", "'"), ("\u2018", "'"), ("\u00a0", " ")):
        text = text.replace(a, b)
    text = re.sub(r"\s*[\u2014\u2013]\s*|\s+-\s+|(?<=\w)-(?=\()", "\u2014", text)  # the printers change dashes from year to year
    return re.sub(r"\s+", " ", text).strip()


def section(div: ET.Element) -> dict[tuple[str, ...], str]:
    ps = [plain(e) for e in div if e.tag in ("P", "FP")] or [plain(e) for e in div.iter() if e.tag in ("P", "FP")]
    heads = [labels_of(p) for p in ps]
    ahead = [v for h, _ in heads for it, v in h if not it and v.islower()]
    out: dict[tuple[str, ...], str] = {("#",): clean("".join((div.find("HEAD").itertext())) if div.find("HEAD") is not None else "")}
    outer: dict[int, str] = {}  # levels of the section itself
    inner: dict[int, str] | None = None  # levels below a definition that has a name and no label
    base: tuple[str, ...] = ()
    path: tuple[str, ...] = ()
    seen = 0

    def names(st: dict[int, str]) -> tuple[str, ...]:
        return tuple("*" + st[j] if j > 4 else st[j] for j in sorted(st))

    def goes_on(st: dict[int, str], it: bool, v: str) -> bool:
        return any(k in st and index(k, st[k]) == index(k, v) - 1 for k in levels(it, v) if index(k, v) is not None)

    for labs, text in heads:
        key = None
        for it, v in labs:
            if not it and v.islower():
                seen += 1
            if inner is not None and not goes_on(inner, it, v) and (goes_on(outer, it, v) and v not in ("1", "i", "a", "A")):
                inner = None
            st = outer if inner is None else inner
            k = place(st, it, v, ahead[seen:])
            if k is None:
                break
            for j in [j for j in st if j >= k]:
                del st[j]
            st[k] = v
            key = (base if inner is not None else ()) + names(st)
        if key:
            path = key
            while key in out and out[key]:
                key = key + ("+",)
            out[key] = clean(text)
            continue
        m = re.match(r"\*([^*]{2,120})\*", text)
        if m:  # a definition without a label
            base = names(outer) + ("term " + clean(m[1]).lower().strip(" .:"),)
            inner, path = {}, base
            out[path] = (out.get(path, "") + "\n" + clean(text)).strip()
        elif text:
            out[path] = (out.get(path, "") + "\n" + clean(text)).strip()
    return {k: v for k, v in out.items() if v or k == ()}


def part(xml: bytes) -> dict[str, dict[tuple[str, ...], str]]:
    root = ET.fromstring(xml)
    return {d.get("N"): section(d) for d in root.iter("DIV8") if d.get("TYPE") == "SECTION" and not re.search(r"[A-Z]", d.get("N") or "A")}


def show(path: tuple[str, ...]) -> str:
    if path == ("#",):
        return " heading"
    return "".join(f" [{x[5:]}]" if x.startswith("term ") else "" if x == "+" else f"({x.strip('*')})" for x in path)
