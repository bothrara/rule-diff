# rule-diff

A federal regulation changes. A bank now has to answer two questions: **which paragraphs are different**, and **what do we have to do about it**. Today people do this with two printed versions
and a highlighter.

This project answers both from public data. Code finds the changes, a language model reads them, and code checks every quote before anybody sees it.

The data is real: 302 versions of 12 regulations (lending, privacy, money laundering, investment advisers) since January 2017 from the [eCFR](https://www.ecfr.gov/reader-aids/ecfr-developer-resources),
and the rules that changed them from the [Federal Register](https://www.federalregister.gov/developers/documentation/api/v1). Both are free and need no key.

## 1. Which paragraphs changed?

Every final rule contains official instructions, such as "Amend § 1026.43 by revising paragraphs (e)(2)(v) and (vi)". The people who write them never saw my code, so they are the answer key.

| 76 rules, 73 days with changes | |
|---|---|
| Instructions for which the comparison found the change | 544 of 551 (**98.7%**) |
| Changes that an instruction explains | 2,843 of 2,911 (**97.7%**) |

Appendices and official comments are not included. Another 450 changes happened on days for which the search returned no rule with a readable instruction, so I could not check them.

One caution: I wrote the reader for the instructions while looking at these same rules. So this shows that two independent sources agree. It does not show how well the reader would do on a new agency.

What made it hard:

* **A paragraph does not know its own address.** The file only says "(i)". That is a Roman one below (h)(2), or the letter after (h). The parser follows the order of the levels and looks at the labels that come next.
  When I had this wrong, everything after § 1026.42(h) got the wrong name.
* **Labels move.** Put one paragraph in, and (3) becomes (4). A plain comparison reports all of them. Here a paragraph that only moved is "moved", and one where only the reference to it changed is "pointer".
* **Printers change dashes.** 201 paragraph changes since 2017 are only `-` that became `—`.
* **Rules start late.** 69 instructions came into force on another day than the rule said, because the date was moved later.

## 2. What do we have to do?

To know the right answer I planted 231 edits in 40 real sections, in regulations that I had not used while writing the prompts: a new duty, "must" turned into "may", a different deadline, a new exception,
other words with the same meaning. Some sections also got a new paragraph in the middle, so 232 others moved.

| | Edits found | Right kind | Edits that need action, seen | False alarms | Tokens read |
|---|---|---|---|---|---|
| Both versions in one prompt, small model (`haiku`) | 218 | 217 | 153 of 161 | 7 | 310,000 |
| Both versions in one prompt, larger model (`sonnet`) | 227 | 225 | 159 of 161 | 2 | 309,000 |
| **rule-diff, small model** | **231** | **229** | **161 of 161** | **0** | **133,000** |
| rule-diff, larger model | 231 | 229 | 161 of 161 | 0 | 121,000 |

The gap is not large, because the models are good. But a missed duty is the one mistake that matters here, and finding a difference is a job that code does without missing any.

The model must copy the words that show the change. Code then checks that the words are in the version it named, and that they are **not** in the other one. A true sentence that does not show the edit is refused.
After two tries the paragraph goes to a person. On this test that never happened.

## The result

```
python -m rulediff.brief 12 1026 2026-03-01
```

writes a work list for one day, with the rule, the paragraph, the task and the proof. [This one](results/example_1026_2026-03-01.md) is a real rule about home improvement loans that are paid back through the property tax.

## Run it

```bash
pip install -e ".[dev]" && pytest -q
python -m rulediff.fetch 12:1005            # one regulation, some minutes. Without a name: all 12, about 40 minutes, 90 MB
python -m rulediff.evaluate                 # section 1
python -m rulediff.plantedtest test 40 2026 # section 2, needs the Claude Code command line, signed in
```

The download keeps what it has. A second run only asks for new files, and a file that stopped halfway is never kept.

## Limits

* Planted edits are cleaner than real ones. In real rules several things change in one sentence, and lawyers disagree about what is a new duty. No lawyer has checked these lists.
* A paragraph that ends with a colon is read without the points below it, so its task can be vague. The example has one.
* The rules of one agency style are not those of another. I tested consumer finance, securities, money laundering and one trade commission rule.
* Appendices, forms and the official comments are left out. For Truth in Lending the comments matter a lot.

Built with Claude Code.
