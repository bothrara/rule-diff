"""Checks the comparison against the official instructions of the rules, and counts how much a reader is spared.

    python -m rulediff.evaluate            all parts
    python -m rulediff.evaluate 12:1026    one part, with every disagreement
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher

from .diff import Change, compare
from .fetch import DATA, PARTS
from .parse import part, show
from .truth import Order, orders


def load(path) -> bytes:
    return gzip.decompress(path.read_bytes())


def snapshots(t: str, p: str):
    for f in sorted((DATA / f"parts/{t}_{p}").glob("*.xml.gz")):
        yield f.name[:10], part(load(f))


def rules(t: str, p: str) -> list[dict]:
    return [x for x in json.loads(load(DATA / f"fr/{t}_{p}.json.gz"))["results"] if (DATA / f"fr/docs/{x['document_number']}.xml.gz").exists()]


MONTHS = "January February March April May June July August September October November December".split()


def days(x: dict, xml: bytes) -> set[str]:
    """Every date in the DATES paragraph. Large rules start in steps, and the service gives only the first date."""
    m = re.search(rb"<(EFFDATE|DATES)>(.*?)</\1>", xml, re.S)
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m[2].decode())) if m else ""
    return {f"{y}-{MONTHS.index(a) + 1:02}-{int(d):02}" for a, d, y in re.findall("(" + "|".join(MONTHS) + r") (\d{1,2}), (\d{4})", t)} | {x["effective_on"] or x["publication_date"]}


def term(x: str) -> str:
    return re.sub(r"\W+", " ", x[5:]).strip()


def meets(o: Order, c: Change) -> bool:
    """An order for (b)(2) covers a change in (b)(2)(i). An order for (b)(2)(i) also explains a change of the line that holds (b)(2)."""
    if o.section != c.section:
        return False
    if o.path == ("intro",):
        return c.path == ()
    for p in (c.path, c.was):
        if p is None:
            continue
        n = min(len(o.path), len(p))
        if o.path[:n] == p[:n]:
            return True
        if o.path and p and o.path[-1].startswith("term ") and p[-1].startswith("term ") and term(o.path[-1])[:12] == term(p[-1])[:12]:
            return True
    return False


def lines(old: dict, new: dict) -> int:
    """What a plain text comparison marks: every paragraph line that is not the same."""
    a = [x for s in sorted(old) for x in old[s].values()]
    b = [x for s in sorted(new) for x in new[s].values()]
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal")


def one(t: str, p: str, talk: bool = False) -> dict:
    r = Counter()
    kinds: Counter = Counter()
    before = None
    docs = []
    for x in rules(t, p):
        xml = load(DATA / f"fr/docs/{x['document_number']}.xml.gz")
        if (os := orders(xml, p)[0]):
            docs.append({"id": x["document_number"], "days": days(x, xml), "orders": os, "met": [False] * len(os), "seen": False})
    for day, now in snapshots(t, p):
        if before is not None and (ch := compare(before, now)):
            r["days"] += 1
            r["plain"] += lines(before, now)
            kinds.update(c.kind for c in ch)
            due, late = [], []
            for d in docs:
                for i, o in enumerate(d["orders"]):
                    if day == o.day or (not o.day and day in d["days"]):
                        due.append((d, i))
                    elif not d["met"][i] and (o.day or min(d["days"])) < day:
                        late.append((d, i))  # rules are often delayed after they were printed, so what is still open counts later
            if not due:
                r["changes without a rule in the set"] += len(ch)
            else:
                r["checked days"] += 1
                hit = [False] * len(ch)
                for d, i in due + late:
                    for j, c in enumerate(ch):
                        if meets(d["orders"][i], c):
                            r["orders found late"] += not d["met"][i] and (d, i) not in due
                            hit[j] = d["met"][i] = True
                for d, _ in due:
                    d["seen"] = True
                r["changes"] += len(ch)
                r["changes explained"] += sum(hit)
                if talk and not all(hit):
                    print(day, sorted({d["id"] for d, _ in due}), "not explained:", [c.kind + " " + c.name for c, h in zip(ch, hit) if not h][:14])
        before = now
    for d in docs:
        if d["seen"]:
            r["rules"] += 1
            r["orders"] += len(d["orders"])
            r["orders found"] += sum(d["met"])
            if talk and not all(d["met"]):
                print(d["id"], sorted(d["days"]), "not found:", [o.verb + " " + o.section + show(o.path) for o, m in zip(d["orders"], d["met"]) if not m][:14])
    return {"part": f"{t} CFR {p}", **r, "kinds": dict(kinds)}


def main() -> None:
    if len(sys.argv) > 1:
        for a in sys.argv[1:]:
            print(one(*a.split(":"), talk=True))
        return
    rows = [one(t, p) for t, p in PARTS if (DATA / f"fr/{t}_{p}.json.gz").exists()]
    tot: Counter = Counter()
    kinds: Counter = Counter()
    for r in rows:
        print(r)
        kinds.update(r["kinds"])
        tot.update({k: v for k, v in r.items() if isinstance(v, int)})
    print("all", dict(tot), dict(kinds))
    print(f"changes with an order: {tot['changes explained'] / tot['changes']:.1%}   orders found: {tot['orders found'] / tot['orders']:.1%}")
    (DATA.parent / "results/compare.json").write_text(json.dumps({"parts": rows, "all": dict(tot), "kinds": dict(kinds)}, indent=1))


if __name__ == "__main__":
    main()
