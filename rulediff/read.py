"""Says what a change means for a company. Code finds the changes, the model reads them, and code checks every quote."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .diff import Change, bare
from .llm import ask, last_json

KINDS = ("new_duty", "dropped_duty", "number", "scope", "wording")
MEANING = """Kinds of change:
- new_duty: a company must now do something, or must not do something, that was not required before. "may" that became "must" is a new_duty.
- dropped_duty: a requirement or a ban was removed or became optional. "must" that became "may" is a dropped_duty.
- number: an amount, percentage, date or time limit is different. The rule is otherwise the same.
- scope: who or what is covered is different, for example a new exception.
- wording: other words, the same meaning."""
SYSTEM = """You compare two versions of paragraphs from a US federal regulation. You get only paragraphs that changed.
In the text, [-words-] were removed and {+words+} were added.
""" + MEANING + """
If a paragraph has several edits, choose the kind of the most important one: new_duty or dropped_duty first, then scope, then number, then wording.
Copy a quote of 4 to 25 words that shows the change, letter by letter, from the version named in "from". Leave out the marks.
"todo" is one plain sentence that tells a compliance team what to do or check. For wording it is empty.
Answer with JSON only: {"changes": [{"id": 1, "kind": "...", "from": "old" or "new", "quote": "...", "todo": "..."}]}. One entry for every id."""


def marked(old: str, new: str) -> str:
    a, b = old.split(), new.split()
    out = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            w = a[i1:i2]
            out += w if len(w) < 80 else w[:35] + ["(...)"] + w[-35:]
        else:
            if i2 > i1:
                out.append("[-" + " ".join(a[i1:i2]) + "-]")
            if j2 > j1:
                out.append("{+" + " ".join(b[j1:j2]) + "+}")
    return " ".join(out)


def squash(s: str) -> str:
    return re.sub(r"[^a-z0-9$%.]+", " ", s.lower()).strip(" .")


def proven(c: Change, item: dict) -> bool:
    """The quote has to be in the version it names, and it has to touch the edit."""
    q = squash(item.get("quote", ""))
    side, other = (c.new, c.old) if item.get("from") == "new" else (c.old, c.new)
    if len(q.split()) < 3 or q not in squash(side):
        return False
    return q not in squash(other) or c.kind in ("added", "removed")


def digits(s: str) -> list[str]:
    return re.findall(r"\d[\d,.]*\d|\d", bare(s))


def read(changes: list[Change], model: str = "haiku", size: int = 12) -> tuple[list[dict], dict]:
    """One result for every change. Moved paragraphs and changed references never reach the model."""
    out, use = [], {"in": 0, "out": 0, "seconds": 0.0, "calls": 0}
    ask_for = []
    for c in changes:
        r = {"change": c, "kind": "wording", "by": "code", "quote": "", "todo": "", "from": ""}
        out.append(r)
        if c.kind not in ("moved", "pointer"):
            ask_for.append(r)
    for k in range(0, len(ask_for), size):
        todo = {n + 1: r for n, r in enumerate(ask_for[k:k + size])}
        for turn in range(2):
            text = "\n\n".join(f"id {n}, \u00a7 {r['change'].name} ({r['change'].kind}):\n{marked(r['change'].old, r['change'].new)}" for n, r in todo.items())
            if turn:
                text += "\n\nYour last quotes for these were not in the text or did not show the edit. Copy the words exactly."
            reply, u = ask(SYSTEM, text, model)
            use = {"in": use["in"] + u["in"], "out": use["out"] + u["out"], "seconds": use["seconds"] + u["seconds"], "calls": use["calls"] + 1}
            try:
                items = last_json(reply)["changes"]
            except (ValueError, KeyError):
                items = []
            for i in items:
                r = todo.get(i.get("id"))
                if r is None or i.get("kind") not in KINDS:
                    continue
                r.update(kind=i["kind"], by="model", quote=i.get("quote", ""), todo=i.get("todo", ""), **{"from": i.get("from", "")})
                if proven(r["change"], i):
                    todo.pop(i["id"])
            if not todo:
                break
        for r in todo.values():
            r["by"] = "person"  # no proof after two tries: somebody has to look
    return out, use
