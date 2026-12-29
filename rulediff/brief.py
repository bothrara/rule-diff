"""A work list for one regulation and one day.

    python -m rulediff.brief 12 1026 2026-03-01             all changes of that day, read by the model
    python -m rulediff.brief 12 1026 2026-03-01 --no-model  only what changed
"""
from __future__ import annotations

import sys

from .diff import compare
from .evaluate import days, load, rules, snapshots
from .fetch import DATA
from .read import marked, read

TITLE = {"new_duty": "New duties", "dropped_duty": "No longer required", "scope": "Who or what is covered", "number": "Amounts, dates and limits", "person": "Needs a person: the model could not prove its answer"}


def brief(t: str, p: str, day: str, model: str | None = "haiku") -> str:
    before = now = None
    for d, s in snapshots(t, p):
        if d == day:
            now = s
            break
        before = s
    if now is None or before is None:
        raise SystemExit(f"no version of {t} CFR {p} starts on {day}")
    ch = compare(before, now)
    out = [f"# {t} CFR {p}, changes in force from {day}", ""]
    for x in rules(t, p):
        if day in days(x, load(DATA / f"fr/docs/{x['document_number']}.xml.gz")):
            out.append(f"* [{x['title']}]({x['html_url']})")
    if model is None:
        return "\n".join(out + [""] + [f"* {c.kind}: \u00a7 {c.name}" for c in ch])
    res, use = read(ch, model)
    groups: dict[str, list] = {k: [] for k in TITLE}
    quiet = 0
    for r in res:
        k = "person" if r["by"] == "person" else r["kind"]
        if k == "wording":
            quiet += 1
        else:
            groups[k].append(r)
    for k, rs in groups.items():
        if rs:
            out += ["", f"## {TITLE[k]}", ""]
        for r in rs:
            c = r["change"]
            out += [f"**\u00a7 {c.name}** {r['todo']}", "", f"> {marked(c.old, c.new)[:600] if c.kind == 'revised' else r['quote']}", ""]
    n = sum(r["change"].kind in ("moved", "pointer") for r in res)
    out += ["", f"{len(ch)} paragraphs changed. {quiet} of them only in wording, label or reference ({n} found by code), so they are not listed. Model calls: {use['calls']}."]
    return "\n".join(out)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    print(brief(*a[:3], model=None if "--no-model" in sys.argv else "haiku"))
