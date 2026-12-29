"""What changed between two versions of a part, paragraph by paragraph.

A paragraph that only got a new label is "moved", and one whose only edit is a reference to a moved paragraph is "pointer".
A plain comparison calls both of them changes, and a reader has to look at each one for nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from .parse import LABEL, index, levels, order, show

REF = re.compile(r"(?:paragraphs?|sections?|\u00a7+)\s*[\d.]*(?:\s*\([A-Za-z0-9]{1,5}\))+(?:(?:,| and| or| through| to|, and|, or)\s*(?:paragraphs?\s*|\u00a7\s*)?[\d.]*(?:\s*\([A-Za-z0-9]{1,5}\))+)*|(?:\([A-Za-z0-9]{1,5}\))+")


@dataclass
class Change:
    section: str
    path: tuple[str, ...]
    kind: str  # added, removed, revised, moved, pointer
    old: str
    new: str
    was: tuple[str, ...] | None = None

    @property
    def name(self) -> str:
        return self.section + show(self.path)


def bare(text: str) -> str:
    """The text without its own labels at the start."""
    pos = 0
    while m := LABEL.match(text, pos):
        pos = m.end()
    return text[pos:].strip()


def earlier(label: str, new: str, old: str) -> str | None:
    """The label before the move, if this label moved as far as its neighbour did from "old" to "new"."""
    if label[:1] == "*" or new[:1] == "*" or old[:1] == "*":
        return None
    for k in levels(False, new):
        i, j, n = index(k, new), index(k, old), index(k, label) if k in levels(False, label) else None
        if None not in (i, j, n) and n - (i - j) >= 0:
            o = order(k)
            return o[n - (i - j)] if o else str(n - (i - j) + 1)
    return None


def alike(a: str, b: str, size: float = 0.6) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if min(len(a), len(b)) / max(len(a), len(b)) < size:
        return 0.0
    s = SequenceMatcher(None, a.split(), b.split(), autojunk=False)
    return s.ratio() if s.quick_ratio() > 0.55 else 0.0


def without_refs(text: str) -> str:
    return re.sub(r"\s+", " ", REF.sub("@", bare(text)))


def compare(old: dict, new: dict) -> list[Change]:
    out: list[Change] = []
    for s in sorted(set(old) | set(new), key=lambda x: [int(n) if n.isdigit() else 0 for n in re.split(r"[.\-]", x)]):
        a, b = old.get(s, {}), new.get(s, {})
        gone = [p for p in a if p not in b]
        came = [p for p in b if p not in a]
        rev = [p for p in a if p in b and a[p] != b[p]]
        # A label can keep its place and get the text of its neighbour, so changed paragraphs take part in the search as well.
        src, dst = gone + rev, came + rev
        pairs = []
        for i, q in enumerate(dst):
            for j, p in enumerate(src):
                if p == q or len(bare(b[q])) < 25:
                    continue
                r = alike(without_refs(a[p]), without_refs(b[q]))
                if r == 1 or (r >= 0.9 and p not in b and q not in a):
                    pairs.append((r, -abs(i - j), p, q))
        used, moved = set(), {}
        for r, _, p, q in sorted(pairs, key=lambda x: (x[0], x[1]), reverse=True):
            if p not in used and q not in moved:
                used.add(p)
                moved[q] = (p, r)
        # Neighbours move together. If (b)(8) became (b)(9), then (b)(9) probably became (b)(10), even if its words changed too.
        for q in sorted((q for q in dst if q not in moved), key=lambda q: (len(q), dst.index(q))):
            for q0, (p0, _) in list(moved.items()):
                n = len(q0)
                if len(p0) != n or len(q) < n or q[: n - 1] != q0[: n - 1] or p0[: n - 1] != q0[: n - 1]:
                    continue
                p = earlier(q[n - 1], q0[n - 1], p0[n - 1])
                p = p and q[: n - 1] + (p,) + q[n:]
                if p and p in src and p not in used and p != q and alike(without_refs(a[p]), without_refs(b[q]), 0.45) >= max(0.6, alike(without_refs(a.get(q, "")), without_refs(b[q]), 0.45)):
                    used.add(p)
                    moved[q] = (p, 0.0)
                    break
        for q, (p, r) in moved.items():
            same = without_refs(a[p]) == without_refs(b[q])
            out.append(Change(s, q, "moved" if same else "revised", a[p], b[q], p))
        for p in rev:
            if p in moved:
                if p not in used:
                    out.append(Change(s, p, "removed", a[p], ""))
                continue
            if p in used:
                out.append(Change(s, p, "added", "", b[p]))
                continue
            out.append(Change(s, p, "pointer" if without_refs(a[p]) == without_refs(b[p]) else "revised", a[p], b[p]))
        out += [Change(s, p, "removed", a[p], "") for p in gone if p not in used]
        out += [Change(s, q, "added", "", b[q]) for q in came if q not in moved]
    return out
