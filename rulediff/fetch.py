"""Downloads every version of some federal regulations (eCFR) and the rules that changed them (Federal Register).

Both services are public and need no key. Everything is cached, so a second run only asks for what is new.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
PARTS = {  # the regulation numbers a bank, lender or adviser has to follow
    ("12", "1002"): "Equal Credit Opportunity (B)", ("12", "1003"): "Home Mortgage Disclosure (C)", ("12", "1005"): "Electronic Fund Transfers (E)",
    ("12", "1006"): "Debt Collection (F)", ("12", "1022"): "Fair Credit Reporting (V)", ("12", "1024"): "Real Estate Settlement (X)",
    ("12", "1026"): "Truth in Lending (Z)", ("17", "248"): "Privacy of Consumer Financial Information (S-P)", ("17", "275"): "Investment Advisers Act rules",
    ("31", "1010"): "Bank Secrecy Act, general", ("31", "1020"): "Bank Secrecy Act, banks", ("16", "314"): "Safeguards for Customer Information"}
ECFR = "https://www.ecfr.gov/api/versioner/v1"
FR = "https://www.federalregister.gov/api/v1/documents.json"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip", "User-Agent": "rule-diff (research script)"})
    for k in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                b = r.read()
                return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        except Exception as e:  # the servers answer 429 or 5xx when they are busy
            print("   retry", url[:110], str(e)[:80], flush=True)
            time.sleep(10 * (k + 1))
    raise RuntimeError("could not load " + url)


def cached(path: Path, url: str, fresh: bool = False) -> bytes:
    if path.exists() and not fresh:
        return gzip.decompress(path.read_bytes())
    b = get(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(b))
    tmp.replace(path)  # a file is either complete or not there
    time.sleep(0.7)
    return b


def dates(title: str, part: str) -> list[str]:
    v = json.loads(cached(DATA / f"versions/{title}_{part}.json.gz", f"{ECFR}/versions/title-{title}.json?part={part}"))["content_versions"]
    return sorted({x["date"] for x in v if x["date"] >= "2017-01-01"} | {"2017-01-03"})


def main() -> None:
    parts = [tuple(p.split(":")) for p in sys.argv[1:]] or list(PARTS)
    for t, p in parts:
        ds = dates(t, p)
        for d in ds:
            cached(DATA / f"parts/{t}_{p}/{d}.xml.gz", f"{ECFR}/full/{d}/title-{t}.xml?part={p}")
        q = [("per_page", "400"), ("order", "oldest"), ("conditions[type][]", "RULE"), ("conditions[cfr][title]", t), ("conditions[cfr][part]", p),
             ("conditions[publication_date][gte]", "2012-01-01")] + [("fields[]", f) for f in ("title", "document_number", "effective_on", "publication_date", "full_text_xml_url", "html_url")]
        docs = json.loads(cached(DATA / f"fr/{t}_{p}.json.gz", FR + "?" + urllib.parse.urlencode(q)))["results"]
        for x in docs:
            if x["full_text_xml_url"]:
                cached(DATA / f"fr/docs/{x['document_number']}.xml.gz", x["full_text_xml_url"])
        print(t, p, len(ds), "versions", len(docs), "rules", flush=True)


if __name__ == "__main__":
    main()
