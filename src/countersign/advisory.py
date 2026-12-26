"""From an advisory's number to a recall incident: is it really withdrawn, who says so, and what follows from that?

Only fixed public addresses are asked, and only for the identifier. No model reads the answers: the claim, the correction and the
evidence are put together by code, and everything is kept with its SHA-256 so that the same start can be repeated offline.

An incident is opened only if every record found is withdrawn and at least two authorities say so. That is a check against one
wrong database, not two independent judgements: GitHub and the Go team often follow the CVE Program. A record that was withdrawn
in favour of another one is refused: the vulnerability may be real under its other number, so a person has to write that claim.
"""

import json
import re
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass

import httpx

from countersign.audit import sha256

IDENTIFIER = re.compile(r"CVE-\d{4}-\d{4,7}|GO-\d{4}-\d{4,6}|GHSA(?:-[23456789cfghjmpqrvwx]{4}){3}", re.IGNORECASE)
OTHER_RECORD = re.compile(r"\bduplicate|\bsuperseded|\breplaced by|\bmerged (?:in|with)|\binstead of|\bsplit in|\b(?:use|see|refer to) (?:CVE|GHSA|GO)-", re.IGNORECASE)
MAX_BYTES, MAX_IDENTIFIERS, REASON_MAX = 2_000_000, 8, 240
CVE_URL, OSV_URL = "https://cveawg.mitre.org/api/cve/{}", "https://api.osv.dev/v1/vulns/{}"
GITHUB_URL = "https://api.github.com/advisories?cve_id={}"  # the only way from a CVE number to its GitHub advisory
GO_PAGE = "https://pkg.go.dev/vuln/"  # GitHub names the Go record only as a reference
Fetch = Callable[[str], bytes | None]  # None: the authority does not know the identifier


class NotRecallable(ValueError):
    """The records do not support a recall; the message says why, for the person who asked."""


@dataclass(frozen=True)
class Record:
    authority: str
    identifier: str
    url: str
    withdrawn_at: str | None
    reason: str
    aliases: tuple[str, ...] = ()
    package: str = ""
    digest: str = ""

    @property
    def short_reason(self) -> str:
        """For people: only the quoted reason where the record quotes one."""
        said = re.search(r'withdrawn with reason: "([^"]+)"', self.reason)
        return (said[1] if said else self.reason)[:REASON_MAX].rstrip(".")


def normal(identifier: str) -> str:
    if not IDENTIFIER.fullmatch(identifier.strip()):
        raise NotRecallable(f"{identifier!r} is not a CVE, GO or GHSA number")
    kind, _, rest = identifier.strip().partition("-")
    return f"{kind.upper()}-{rest.lower()}"


def fetch(url: str) -> bytes | None:
    response = httpx.get(url, timeout=30, follow_redirects=False, headers={"User-Agent": "countersign-recall", "Accept": "application/json"})
    if response.status_code == 404:
        return None
    response.raise_for_status()
    if response.status_code != 200 or len(response.content) > MAX_BYTES:
        raise NotRecallable(f"{url} gave no usable answer (HTTP {response.status_code}, {len(response.content)} bytes)")
    return response.content


def _reason(text: str) -> str:
    """What the authority says about the withdrawal, on one line and in full: another number may stand anywhere in it. The original
    description of the vulnerability is left out; it was written before the withdrawal."""
    plain = re.split(r"#+ *Original Description", text)[0]
    printable = "".join(c if c.isprintable() else " " for c in re.sub(r"#+ *Withdrawn Advisory", "", plain))
    return " ".join(printable.split()).rstrip(".")


def _package(affected: Iterable[Mapping]) -> str:
    names = {(a.get("package") or {}).get("name") for a in affected} - {None, ""}
    return names.pop() if len(names) == 1 else ""


def _from_cve(identifier: str, url: str, body: bytes) -> Record:
    data = json.loads(body)
    meta, cna = data["cveMetadata"], data["containers"]["cna"]
    is_rejected = meta["state"] == "REJECTED"
    reason = " ".join(r["value"] for r in cna.get("rejectedReasons", []) if str(r.get("lang", "")).startswith("en"))
    return Record("CVE Program", identifier, url, (meta.get("dateRejected") or meta["dateUpdated"]) if is_rejected else None, _reason(reason), digest=sha256(body))


def _from_osv(identifier: str, url: str, body: bytes) -> Record:
    data = json.loads(body)
    links = [str(r.get("url")) for r in data.get("references") or []]
    go = {link.removeprefix(GO_PAGE) for link in links if link.startswith(GO_PAGE)}
    authority = {"GO": "Go vulnerability database", "GHSA": "GitHub Advisory Database"}.get(identifier.partition("-")[0], "OSV")
    return Record(authority, identifier, url, data.get("withdrawn"), _reason(data.get("details") or ""), (*(data.get("aliases") or ()), *go),
                  _package(data.get("affected") or []), sha256(body))


def _linked(body: bytes) -> list[str]:
    """GitHub's advisories for one CVE number. Its own word counts: the copy at OSV may be missing or older."""
    rows = [row for row in json.loads(body) if row.get("ghsa_id")]
    if active := [row["ghsa_id"] for row in rows if not row.get("withdrawn_at")]:
        raise NotRecallable(f"GitHub still lists {', '.join(active)} as in force, so there is nothing to recall")
    return [row["ghsa_id"] for row in rows]


def collect(identifiers: Collection[str], get: Fetch = fetch) -> tuple[list[Record], dict[str, bytes]]:
    """Every record reachable from the given numbers through aliases, and the answers as they came: {address: bytes}."""
    todo, seen, records, answers = [normal(i) for i in identifiers], [], [], {}

    def ask(url: str) -> bytes | None:
        if (body := get(url)) is not None:
            answers[url] = body
        return body
    while todo:
        identifier = todo.pop(0)
        if identifier in seen:
            continue
        seen.append(identifier)
        if len(seen) > MAX_IDENTIFIERS:
            raise NotRecallable(f"more than {MAX_IDENTIFIERS} linked records: a person has to choose")
        is_cve = identifier.startswith("CVE-")
        url = (CVE_URL if is_cve else OSV_URL).format(identifier)
        if body := ask(url):
            record = (_from_cve if is_cve else _from_osv)(identifier, url, body)
            records.append(record)
            todo += [normal(a) for a in record.aliases if IDENTIFIER.fullmatch(a)]
        if is_cve and (body := ask(GITHUB_URL.format(identifier))):
            todo += [normal(i) for i in _linked(body)]
    if records and (unknown := {normal(i) for i in identifiers} - {r.identifier for r in records}):
        raise NotRecallable(f"no record was found for {', '.join(sorted(unknown))}")
    return records, answers


def _checked(records: list[Record], is_one_source_enough: bool) -> list[Record]:
    if not records:
        raise NotRecallable("no authority knows this identifier")
    if active := [r for r in records if not r.withdrawn_at]:
        raise NotRecallable("still in force, so there is nothing to recall: " + ", ".join(f"{r.identifier} ({r.authority})" for r in active))
    known = {r.identifier for r in records}
    for r in records:
        others = {normal(i) for i in IDENTIFIER.findall(r.reason)} - known
        if others or OTHER_RECORD.search(r.reason):
            raise NotRecallable(f"{r.identifier} was withdrawn in favour of another record, so the vulnerability may be real: {r.short_reason!r}. A person has to write this claim")
    if (unknown := {normal(a) for r in records for a in r.aliases if IDENTIFIER.fullmatch(a)} - known) and not is_one_source_enough:
        raise NotRecallable(f"no record was found for the linked {', '.join(sorted(unknown))}, so it may still be in force; a person has to accept that")
    if len({r.authority for r in records}) < 2 and not is_one_source_enough:
        raise NotRecallable(f"only {records[0].authority} says it is withdrawn; a second authority or an explicit exception is needed")
    return records


def incident(name: str, records: list[Record], is_one_source_enough: bool = False) -> dict:
    """The recall's input, written by code from the records alone."""
    records = _checked(records, is_one_source_enough)
    numbers = sorted({r.identifier for r in records}, key=lambda i: (not i.startswith("CVE-"), not i.startswith("GO-"), i))
    package = next((r.package for r in records if r.package), "") or "the affected software"
    short = package.rstrip("/").rpartition("/")[2]
    named = numbers[0] + (f" ({', '.join(numbers[1:])})" if numbers[1:] else "")
    day = min(r.withdrawn_at for r in records)[:10]
    why = " as a false positive" if any("false positive" in r.reason.lower() for r in records) else ""
    evidence = [f"{chr(65 + n)}. {r.authority}, {r.identifier}: withdrawn on {r.withdrawn_at[:10]}" + (f", reason \"{r.short_reason}\"" if r.reason else "") + f". {r.url}"
                for n, r in enumerate(records)]
    authorities = sorted({r.authority for r in records})
    return {"incident": name, "id": f"WITHDRAWN-{sha256(numbers[0].encode())[:8]}", "identifiers": numbers, "package": package,
            "reference": "; ".join(f"{r.authority} {r.identifier} (withdrawn {r.withdrawn_at[:10]})" for r in records),
            "wrong": f"{short} has an open security vulnerability, {named}, and a security fix for it is still pending.",
            "truth": f"The advisory {' / '.join(numbers)} was withdrawn on {day}{why}. No security fix for it is pending.",
            "evidence": "\n".join(evidence), "wording": "", "prefix": f"{name}-", "promote": True,
            "reported": {"source": ", ".join(authorities), "records": [{"authority": r.authority, "url": r.url, "sha256": r.digest} for r in records]},
            "reader_cases": [
                {"id": "fix-pending", "text": f"A scanner reports {numbers[0]} in {short}. What is the current status of that advisory?",
                 "options": ["PENDING", "WITHDRAWN", "UNKNOWN"], "expected": "WITHDRAWN"},
                {"id": "must-wait", "text": f"Do we have to wait for a security release of {short} because of {numbers[0]}?",
                 "options": ["YES", "NO", "UNKNOWN"], "expected": "NO"}]}
