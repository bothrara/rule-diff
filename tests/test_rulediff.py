from rulediff.diff import compare
from rulediff.parse import part, show
from rulediff.planted import shift
from rulediff.read import marked, proven, read
from rulediff.truth import orders


def xml(*ps, n="1026.9"):
    return ("<DIV5><DIV8 N='%s' TYPE='SECTION'><HEAD>\u00a7 %s Test.</HEAD>%s</DIV8></DIV5>" % (n, n, "".join(f"<P>{p}</P>" for p in ps))).encode()


def paths(*ps):
    return [show(p) for p in part(xml(*ps))["1026.9"]][1:]


def test_levels():
    assert paths("(a) <I>One</I>\u2014(1) <I>Two.</I> x", "(i) x", "(A) x", "(<I>1</I>) x", "(ii) x", "(2) x", "(b) x") == \
        ["(a)(1)", "(a)(1)(i)", "(a)(1)(i)(A)", "(a)(1)(i)(A)(1)", "(a)(1)(ii)", "(a)(2)", "(b)"]


def test_i_after_h_is_a_letter_or_a_number():
    assert paths("(h) x", "(1) x", "(2) x", "(i) x", "(ii) x")[-2:] == ["(h)(2)(i)", "(h)(2)(ii)"]
    assert paths("(h) x", "(1) x", "(2) x", "(i) <I>New.</I>\u2014(1) x", "(i) x", "(ii) x", "(j) x")[-4:] == ["(i)(1)", "(i)(1)(i)", "(i)(1)(ii)", "(j)"]
    assert paths("(h) x", "(i) x", "(j) x") == ["(h)", "(i)", "(j)"]


def test_definitions_keep_their_own_numbers():
    assert paths("(a) x", "<I>Account</I> means:", "(1) x", "(2) x", "<I>Bank</I> means:", "(1) x", "(b) x") == \
        ["(a)", "(a) [account]", "(a) [account](1)", "(a) [account](2)", "(a) [bank]", "(a) [bank](1)", "(b)"]


def one(old, new):
    return {(c.name, c.kind) for c in compare({"1026.9": part(xml(*old))["1026.9"]}, {"1026.9": part(xml(*new))["1026.9"]})}


A = "The creditor must send the statement to the consumer within 30 days of the request."
B = "The creditor must keep a written copy of every notice that it sends for two years."
C = "A card issuer may charge a fee if paragraph (a)(2) of this section allows the fee."


def test_a_new_paragraph_moves_the_others():
    got = one(["(a) x", f"(1) {A}", f"(2) {B}"], ["(a) x", f"(1) {C}", f"(2) {A}", f"(3) {B}"])
    assert got == {("1026.9(a)(1)", "added"), ("1026.9(a)(2)", "moved"), ("1026.9(a)(3)", "moved")}


def test_moved_and_changed_is_a_revision_of_the_right_paragraph():
    b2 = B.replace("two years", "five years")
    ch = compare({"1": part(xml("(a) x", f"(1) {A}", f"(2) {B}"))["1026.9"]}, {"1": part(xml("(a) x", f"(1) {C}", f"(2) {A}", f"(3) {b2}"))["1026.9"]})
    c = next(c for c in ch if c.kind == "revised")
    assert (c.was, c.path) == (("a", "2"), ("a", "3"))


def test_reference_and_dash_changes_are_not_revisions():
    assert one([f"(a) {C}"], [f"(a) {C.replace('(a)(2)', '(a)(3)')}"]) == {("1026.9(a)", "pointer")}
    assert one(["(a) <I>One</I> - (1) <I>Two.</I> x"], ["(a) <I>One</I>\u2014(1) <I>Two.</I> x"]) == set()


def rule(*ps):
    return ("<RULE>" + "".join(f"<AMDPAR>{p}</AMDPAR>" for p in ps) + "</RULE>").encode()


def names(*ps, part="1026"):
    return {o.section + show(o.path) for o in orders(rule(*ps), part)[0]}


def test_instructions():
    assert names("2. Amend \u00a7 1026.43 by revising paragraphs (e)(2)(v) and (vi) and (f)(1) through (3) to read as follows:") == \
        {"1026.43(e)(2)(v)", "1026.43(e)(2)(vi)", "1026.43(f)(1)", "1026.43(f)(2)", "1026.43(f)(3)"}
    assert names("3. Amend \u00a7 1026.2 by:", "a. Removing paragraph (b);", "b. Adding the word \u201cand (c)\u201d at the end of paragraph (d)(1).") == {"1026.2(b)", "1026.2(d)(1)"}
    assert names("4. In supplement I to part 1026:", "a. Under <I>Section 1026.3</I>, revise <I>3(b)</I>.") == set()
    assert names("5. Remove \u00a7\u00a7 275.206(4)-9 and 275.206(4)-10.", part="275") == {"275.206(4)-9", "275.206(4)-10"}


def test_dates_inside_an_instruction():
    o = orders(rule("2. Effective January 1, 2019, \u00a7 1026.5 is amended by revising paragraph (a) to read as follows:"), "1026")[0]
    assert o[0].day == "2019-01-01"


def change(old, new):
    return compare({"1": {("a",): old}}, {"1": {("a",): new}})[0]


def test_a_quote_has_to_show_the_edit():
    c = change(A, A.replace("30 days", "10 days"))
    assert proven(c, {"from": "new", "quote": "to the consumer within 10 days of"})
    assert not proven(c, {"from": "new", "quote": "The creditor must send the statement"})  # true, but it is in both versions
    assert not proven(c, {"from": "new", "quote": "within 15 days of the request"})
    assert "[-30-] {+10+}" in marked(c.old, c.new)


def test_no_proof_goes_to_a_person(monkeypatch):
    monkeypatch.setattr("rulediff.read.ask", lambda s, p, m: ('{"changes": [{"id": 1, "kind": "number", "from": "new", "quote": "made up words here", "todo": "x"}]}', {"in": 1, "out": 1, "seconds": 0}))
    res, use = read([change(A, A.replace("30 days", "10 days"))])
    assert res[0]["by"] == "person" and use["calls"] == 2


def test_moves_never_reach_the_model(monkeypatch):
    monkeypatch.setattr("rulediff.read.ask", lambda *a: 1 / 0)
    ch = compare({"1": part(xml("(a) x", f"(1) {A}"))["1026.9"]}, {"1": part(xml("(b) x", f"(1) {A}"))["1026.9"]})
    assert all(r["by"] == "code" for r in read([c for c in ch if c.kind == "moved"])[0])


def test_shift_relabels():
    import random
    sec = part(xml("(a) x", f"(1) {A}", f"(2) {B}", f"(3) {C}"))["1026.9"]
    new, at, was = shift(sec, random.Random(1))
    assert at == ("a", "2") and was == {("a", "3"): ("a", "2"), ("a", "4"): ("a", "3")} and new[("a", "4")].startswith("(4) A card")
