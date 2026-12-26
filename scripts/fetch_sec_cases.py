"""Freeze the three SEC restatement cases (Lincoln, Primis, Symbotic) from EDGAR into data/sec/.

Usage:  uv run python scripts/fetch_sec_cases.py

For each case it saves the raw XBRL company-concept JSON for every concept used, the non-reliance 8-K
primary document as text plus its verbatim Item 4.02 section, and the restatement rows of the amended
filing (10-K/A or 10-Q/A) that show the original and restated values side by side. It then writes
data/sec/cases.json. Every fact is matched on accession, form, filed date, period and fy/fp, and checked
against the values expected from the feasibility study; any mismatch or missing evidence aborts the run.
Rerunnable: files are overwritten; EDGAR data can drift, so diff against the committed copy after a rerun.
EDGAR fair access: declared User-Agent, at most 4 requests per second. No LLM, Meko or paid service.
"""

import hashlib
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[1] / "data" / "sec"
USER_AGENT = "CountersignResearch research@example.com"
REQUEST_INTERVAL_S = 0.25
RETRIEVED = time.strftime("%Y-%m-%d")
CONCEPT_URL = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{concept}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}"
EXCERPT_CHARS = 300


def fact(accn, form, filed, fy, fp, val):
    return {"accn": accn, "form": form, "filed": filed, "fy": fy, "fp": fp, "val": val}


CASES = [
    {
        "slug": "lincoln-national", "company": "Lincoln National Corporation", "cik": 59558, "ticker": "LNC",
        "non_reliance_8k": [{"accn": "0001193125-23-080586", "filed": "2023-03-27"}],
        "evidence_docs": [{"accn": "0001562762-23-000261", "form": "8-K", "filed": "2023-05-22",
                           "must_contain": r"ASU 2018-12",
                           "why": "Item 8.01 recasts the 2022 10-K for ASU 2018-12 (LDTI) adoption, "
                                  "transition date 2021-01-01: explains the later values"}],
        "line_items": [
            {"concept": "StockholdersEquity", "unit": "USD", "start": None, "end": "2022-12-31",
             "original": fact("0000059558-23-000009", "10-K", "2023-02-16", 2022, "FY", 4_101_000_000),
             "restated": fact("0000059558-23-000019", "10-K/A", "2023-03-30", 2022, "FY", 4_569_000_000),
             "cross_check": {"label": "Total stockholders' equity", "scale": 1_000_000},
             "notes": "Later value 5,102M (10-Q filed 2023-05-10 onward, and the 8-K filed 2023-05-22) is the "
                      "ASU 2018-12 (LDTI) retrospective recast confirmed by that 8-K's Item 8.01: a change of "
                      "accounting standard, not an error. Keep both with as-of semantics."},
            {"concept": "NetIncomeLoss", "unit": "USD", "start": "2021-01-01", "end": "2021-12-31",
             "original": fact("0000059558-23-000009", "10-K", "2023-02-16", 2022, "FY", 1_405_000_000),
             "restated": fact("0000059558-23-000019", "10-K/A", "2023-03-30", 2022, "FY", 1_887_000_000),
             "cross_check": {"label": "Net income (loss)", "scale": 1_000_000},
             "notes": "Original value was first reported in the FY2021 10-K filed 2022-02-17 and repeated as a "
                      "comparative in the 2023-02-16 10-K. Later value 3,778M (8-K 2023-05-22 onward) is the "
                      "LDTI recast, not an error."},
        ],
    },
    {
        "slug": "primis-financial", "company": "Primis Financial Corp.", "cik": 1325670, "ticker": "FRST",
        "non_reliance_8k": [{"accn": "0001104659-24-099369", "filed": "2024-09-12"},
                            {"accn": "0001104659-24-030038", "filed": "2024-03-01"}],
        "evidence_docs": [],
        "line_items": [
            {"concept": "NetIncomeLoss", "unit": "USD", "start": "2022-01-01", "end": "2022-12-31",
             "original": fact("0001558370-23-003919", "10-K", "2023-03-15", 2022, "FY", 17_741_000),
             "restated": fact("0001558370-24-013150", "10-K/A", "2024-10-04", 2022, "FY", 14_148_000),
             "cross_check": {"label": "Net income", "scale": 1_000},
             "notes": "A DEF 14A filed 2026-04-10 tags this value as 14,148 (scale error, not a restatement); "
                      "exclude it from as-of retrieval."},
            {"concept": "StockholdersEquity", "unit": "USD", "start": None, "end": "2022-12-31",
             "original": fact("0001558370-23-003919", "10-K", "2023-03-15", 2022, "FY", 394_403_000),
             "restated": fact("0001558370-24-013150", "10-K/A", "2024-10-04", 2022, "FY", 388_968_000),
             "cross_check": {"label": "Stockholders' equity", "scale": 1_000},
             "notes": "Unresolved: the Q2 and Q3 2023 10-Qs (filed 2023-08-09 and 2023-11-09) report an "
                      "intermediate 392,365k for this date; cause not investigated."},
        ],
    },
    {
        "slug": "symbotic", "company": "Symbotic Inc.", "cik": 1837240, "ticker": "SYM",
        "non_reliance_8k": [{"accn": "0001837240-24-000213", "filed": "2024-11-18"}],
        "evidence_docs": [],
        "line_items": [
            {"concept": "RevenueFromContractWithCustomerExcludingAssessedTax", "unit": "USD",
             "start": "2024-03-31", "end": "2024-06-29",
             "original": fact("0001837240-24-000168", "10-Q", "2024-07-31", 2024, "Q3", 491_862_000),
             "restated": fact("0001837240-24-000230", "10-Q/A", "2024-12-04", 2024, "Q3", 470_338_000),
             "cross_check": {"label": "Total revenue", "scale": 1_000},
             "notes": "Symbotic does not report us-gaap:Revenues (the company-concept endpoint returns 404); "
                      "total revenue is tagged RevenueFromContractWithCustomerExcludingAssessedTax. The FY2024 "
                      "10-K filed the same day (0001837240-24-000232) also carries the restated value."},
        ],
    },
]


class _TextExtractor(HTMLParser):
    BLOCK = {"p", "div", "br", "tr", "li", "table", "h1", "h2", "h3", "h4", "h5", "h6"}
    SKIP = {"script", "style", "head", "ix:header"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip_depth = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip_depth = max(0, self.skip_depth - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def html_to_text(raw: str) -> str:
    parser = _TextExtractor()
    parser.feed(raw)
    parser.close()
    text = "".join(parser.parts).replace("\xa0", " ").replace("\u200b", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip() + "\n"


class Edgar:
    def __init__(self):
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=180, follow_redirects=True)
        self.last_request = 0.0
        self.docs: dict[str, tuple[str, str, str]] = {}

    def get(self, url: str) -> bytes:
        time.sleep(max(0.0, self.last_request + REQUEST_INTERVAL_S - time.monotonic()))
        self.last_request = time.monotonic()
        response = self.client.get(url)
        response.raise_for_status()
        return response.content

    def primary_doc(self, cik: int, accn: str, form: str) -> tuple[str, str, str]:
        """Return (url, raw sha256, text) of the filing's document whose type is `form`, read from its index."""
        if accn not in self.docs:
            folder = accn.replace("-", "")
            index = self.get(ARCHIVE_URL.format(cik=cik, folder=folder, name=f"{accn}-index.html")).decode()
            rows = re.findall(r">([^<>]+\.htm)</a>.*?</td>\s*<td[^>]*>([^<]*)</td>", index, re.S)
            names = [name for name, doc_type in rows if doc_type.strip() == form]
            if len(names) != 1:
                raise RuntimeError(f"{accn}: expected one {form} document in the index, found {names}")
            url = ARCHIVE_URL.format(cik=cik, folder=folder, name=names[0])
            raw = self.get(url)
            self.docs[accn] = (url, hashlib.sha256(raw).hexdigest(), html_to_text(raw.decode("utf-8", "replace")))
        return self.docs[accn]


def item_402(text: str) -> str:
    """Verbatim Item 4.02 section: from its heading to the next Item heading or the signatures."""
    start = re.search(r"^\s*Item\s*4\.02\b", text, re.M | re.I)
    if not start:
        raise RuntimeError("no Item 4.02 heading found")
    end = re.compile(r"^\s*(Item\s*\d\.\d\d\b|SIGNATURES?\b)", re.M | re.I).search(text, start.end())
    return text[start.start():end.start() if end else len(text)].strip() + "\n"


def match_fact(facts: list[dict], spec: dict, item: dict) -> dict:
    keys = ("accn", "form", "filed", "fy", "fp")
    hits = [f for f in facts if f["end"] == item["end"] and f.get("start") == item["start"]
            and all(f.get(k) == spec[k] for k in keys)]
    if len(hits) != 1 or hits[0]["val"] != spec["val"]:
        raise RuntimeError(f"{item['concept']} {item['end']} {spec['accn']}: expected one fact = {spec['val']}, "
                           f"got {hits}")
    return {**{k: hits[0][k] for k in (*keys, "val")}, "available_as_of": hits[0]["filed"]}


def value_history(facts: list[dict], item: dict) -> list[dict]:
    rows = [f for f in facts if f["end"] == item["end"] and f.get("start") == item["start"]]
    return [{"val": f["val"], "accn": f["accn"], "form": f["form"], "filed": f["filed"], "fy": f.get("fy"),
             "fp": f.get("fp"), "available_as_of": f["filed"]} for f in sorted(rows, key=lambda f: f["filed"])]


def cross_check(text: str, item: dict) -> str | None:
    """Find the amendment's restatement row: label, then the original value, then the restated value."""
    flat = re.sub(r"\s+", " ", text.replace("\u2019", "'"))
    scale = item["cross_check"]["scale"]
    original, restated = (f"{item[k]['val'] / scale:,.0f}" for k in ("original", "restated"))
    gap = r"[^A-Za-z]{0,80}?"
    pattern = re.escape(item["cross_check"]["label"]) + gap + re.escape(original) + gap + re.escape(restated)
    hit = re.search(pattern + r"(?![\d,])", flat)
    return flat[max(0, hit.start() - EXCERPT_CHARS):hit.end() + 80] if hit else None


def save(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())


def build_case(edgar: Edgar, case: dict) -> dict:
    cik, case_dir = case["cik"], OUT / case["slug"]
    eight_ks = []
    for filing in case["non_reliance_8k"]:
        url, raw_sha, text = edgar.primary_doc(cik, filing["accn"], "8-K")
        save(case_dir / f"8k_{filing['accn']}.txt", text)
        save(case_dir / f"item402_{filing['accn']}.txt", item_402(text))
        eight_ks.append({**filing, "available_as_of": filing["filed"], "source_url": url, "source_sha256": raw_sha,
                         "text_file": f"8k_{filing['accn']}.txt", "item_402_file": f"item402_{filing['accn']}.txt"})
    evidence = []
    for doc in case["evidence_docs"]:
        url, raw_sha, text = edgar.primary_doc(cik, doc["accn"], doc["form"])
        if not re.search(doc["must_contain"], text):
            raise RuntimeError(f"{doc['accn']}: evidence pattern {doc['must_contain']!r} not found")
        save(case_dir / f"evidence_{doc['accn']}.txt", text)
        evidence.append({k: doc[k] for k in ("accn", "form", "filed", "why")} | {
            "available_as_of": doc["filed"], "source_url": url, "source_sha256": raw_sha,
            "text_file": f"evidence_{doc['accn']}.txt"})
    line_items = [build_line_item(edgar, case, item) for item in case["line_items"]]
    return {"slug": case["slug"], "company": case["company"], "cik": cik, "ticker": case["ticker"],
            "non_reliance_8k": eight_ks, "evidence": evidence, "line_items": line_items}


def build_line_item(edgar: Edgar, case: dict, item: dict) -> dict:
    case_dir = OUT / case["slug"]
    url = CONCEPT_URL.format(cik=case["cik"], concept=item["concept"])
    raw = edgar.get(url)
    concept_file = f"companyconcept_{item['concept']}.json"
    save(case_dir / concept_file, raw)
    facts = json.loads(raw)["units"][item["unit"]]
    original, restated = (match_fact(facts, item[k], item) for k in ("original", "restated"))
    amend_url, amend_sha, amend_text = edgar.primary_doc(case["cik"], restated["accn"], restated["form"])
    excerpt = cross_check(amend_text, item)
    if excerpt:
        with (case_dir / f"crosscheck_{restated['accn']}.txt").open("a") as out:
            out.write(f"## {item['concept']} {item['start'] or ''}..{item['end']} ({amend_url})\n{excerpt}\n\n")
    return {"concept": f"us-gaap:{item['concept']}", "unit": item["unit"],
            "period": {"start": item["start"], "end": item["end"]},
            "original": original, "restated": restated,
            "cross_checked": excerpt is not None,
            "cross_check": {"document": amend_url, "document_sha256": amend_sha,
                            "row_label": item["cross_check"]["label"], "scale": item["cross_check"]["scale"],
                            "excerpt_file": f"crosscheck_{restated['accn']}.txt" if excerpt else None},
            "value_history": value_history(facts, item),
            "source_url": url, "concept_file": concept_file, "notes": item["notes"]}


def main() -> None:
    edgar = Edgar()
    for case in CASES:
        for stale in (OUT / case["slug"]).glob("crosscheck_*.txt"):
            stale.unlink()
    cases = [build_case(edgar, case) for case in CASES]
    payload = {"retrieved": RETRIEVED, "source": "SEC EDGAR (www.sec.gov, data.sec.gov)",
               "label": "real-world source data", "user_agent": USER_AGENT,
               "available_as_of_rule": "a fact is visible to an agent only when available_as_of <= simulated clock",
               "cases": cases}
    save(OUT / "cases.json", json.dumps(payload, indent=2) + "\n")
    for case in cases:
        for li in case["line_items"]:
            print(f"{case['slug']:18} {li['concept']:62} {li['original']['val']:>15,} -> "
                  f"{li['restated']['val']:>15,}  cross_checked={li['cross_checked']}")


if __name__ == "__main__":
    main()
