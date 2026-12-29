"""Three ways to read a changed section, scored on edits that code planted.

    python -m rulediff.plantedtest tune 12 1      sections used while writing the prompts
    python -m rulediff.plantedtest test 40 2026   other regulations, run once
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .diff import compare
from .fetch import DATA
from .llm import ask, last_json
from .parse import show
from .planted import cases, text
from .read import KINDS, MEANING, read

SETS = {"tune": [("12", "1002"), ("12", "1003"), ("12", "1005")], "test": [("12", "1026"), ("12", "1024"), ("12", "1006"), ("17", "275"), ("17", "248"), ("31", "1010")]}
WHOLE = """You get the old and the new version of one section of a US federal regulation. Find every paragraph that changed.
""" + MEANING + """
A paragraph that only got a new label because another one was put in before it did not change. Do not list it.
If a paragraph has several edits, choose the kind of the most important one: new_duty or dropped_duty first, then scope, then number, then wording.
Use the label of the paragraph in the new version, for example "(b)(2)(iii)".
Copy a quote of 4 to 25 words that shows the change. "todo" is one plain sentence that tells a compliance team what to do or check. For wording it is empty.
Answer with JSON only: {"changes": [{"paragraph": "(a)(1)", "kind": "...", "from": "old" or "new", "quote": "...", "todo": "..."}]}"""


def whole(c: dict, model: str) -> tuple[dict, dict]:
    reply, u = ask(WHOLE, f"\u00a7 {c['section']}\n\nOLD VERSION\n{text(c['old'])}\n\nNEW VERSION\n{text(c['new'])}", model)
    try:
        return {re.sub(r"[^()A-Za-z0-9]", "", i.get("paragraph", "")): i.get("kind") for i in last_json(reply)["changes"]}, u
    except (ValueError, KeyError):
        return {}, u


def ours(c: dict, model: str) -> tuple[dict, dict]:
    ch = compare({c["section"]: c["old"]}, {c["section"]: c["new"]})
    res, u = read(ch, model)
    u["person"] = sum(r["by"] == "person" for r in res)
    return {show(r["change"].path): r["kind"] for r in res if r["change"].kind not in ("moved", "pointer")}, u


def score(c: dict, got: dict) -> Counter:
    truth = {show(p): k for p, k in c["truth"].items()}
    s = Counter(edits=len(truth), found=sum(p in got for p in truth), kind=sum(got.get(p) == k for p, k in truth.items()), extra=sum(p not in truth for p in got))
    act = {p for p, k in truth.items() if k != "wording"}
    s.update(act=len(act), act_seen=sum(got.get(p) not in (None, "wording") for p in act), quiet=len(truth) - len(act),
             false_alarm=sum(got.get(p) not in (None, "wording") for p in truth if p not in act) + sum(k != "wording" for p, k in got.items() if p not in truth))
    return s


def main() -> None:
    name, n, seed = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    models = sys.argv[4].split(",") if len(sys.argv) > 4 else ["haiku"]
    cs = cases(SETS[name], n, seed)
    print(len(cs), "sections", Counter(k for c in cs for k in c["truth"].values()), "moved", sum(len(c["moved"]) for c in cs), flush=True)
    result = {"edits": dict(Counter(k for c in cs for k in c["truth"].values())), "sections": len(cs), "moved": sum(len(c["moved"]) for c in cs)}
    for m in models:
        for label, f in (("both versions, one prompt", whole), ("rule-diff", ours)):
            with ThreadPoolExecutor(4) as ex:
                got = list(ex.map(lambda c: f(c, m), cs))
            s, u = Counter(), Counter()
            for c, (g, use) in zip(cs, got):
                s += score(c, g)
                u.update(use)
                if name == "tune":
                    t = {show(p): k for p, k in c["truth"].items()}
                    bad = {p: (t.get(p), g.get(p)) for p in {*t, *g} if t.get(p) != g.get(p)}
                    if bad and label == "rule-diff":
                        print("  ", c["section"], bad)
            result[f"{label} / {m}"] = {**s, **{k: round(v) for k, v in u.items()}}
            print(m, label, dict(s), dict(u), flush=True)
    (DATA.parent / f"results/planted_{name}.json").write_text(json.dumps(result, indent=1))


assert set(KINDS) == {"new_duty", "dropped_duty", "number", "scope", "wording"}
if __name__ == "__main__":
    main()
