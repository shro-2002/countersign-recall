"""From an advisory's number to an incident: the real saved records of CVE-2026-33817, and made-up ones that must be refused."""

import hashlib
import json
from pathlib import Path

import pytest

from countersign import advisory

RECORDS = Path(__file__).resolve().parents[1] / "data" / "skill-recovery" / "records"
SAVED = {url: (RECORDS / name).read_bytes() for url, name in json.loads((RECORDS / "index.json").read_text())["answers"].items()}
CVE = "CVE-2099-0001"


def osv(identifier: str, **fields) -> dict[str, bytes]:
    return {advisory.OSV_URL.format(identifier): json.dumps({"id": identifier, "aliases": [CVE], "withdrawn": "2099-01-02T00:00:00Z", "details": "gone", **fields}).encode()}


def cve(reason: str = "not a vulnerability", state: str = "REJECTED", number: str = CVE) -> dict[str, bytes]:
    meta = {"cveId": number, "state": state, "dateUpdated": "2099-01-03T00:00:00Z"}
    return {advisory.CVE_URL.format(number): json.dumps({"cveMetadata": meta, "containers": {"cna": {"rejectedReasons": [{"lang": "en", "value": reason}]}}}).encode()}


def opened(answers: dict[str, bytes], *identifiers: str, **options) -> dict:
    return advisory.incident("i-1", advisory.collect(identifiers, answers.get)[0], **options)


@pytest.mark.parametrize("given", ["CVE-2026-33817", "go-2026-4923", "GHSA-6jwv-w5xf-7j27"])
def test_any_number_of_the_real_advisory_leads_to_all_three(given):
    claim = opened(SAVED, given)
    assert claim["identifiers"] == ["CVE-2026-33817", "GO-2026-4923", "GHSA-6jwv-w5xf-7j27"]
    assert claim["truth"].endswith("was withdrawn on 2026-04-08 as a false positive. No security fix for it is pending.")
    assert claim["reported"]["source"] == "CVE Program, GitHub Advisory Database, Go vulnerability database"


def test_the_claim_is_the_one_a_person_wrote_for_the_recorded_run():
    recorded = json.loads((RECORDS.parent / "case.json").read_text())["incident"]
    claim = opened(SAVED, "CVE-2026-33817")
    assert claim["wrong"].replace(", GHSA-6jwv-w5xf-7j27", "") == recorded["wrong"]
    assert set(claim["identifiers"]) == set(recorded["identifiers"])


def test_every_answer_is_kept_with_its_hash():
    records, answers = advisory.collect(["CVE-2026-33817"], SAVED.get)
    assert answers == SAVED
    assert all(len(r.digest) == 64 for r in records)


@pytest.mark.parametrize("bad", ["", "CVE-1", "CVE-2026-33817/../x", "GHSA-aaaa-bbbb-cccc", "https://example.com"])
def test_only_a_real_number_is_looked_up(bad):
    with pytest.raises(advisory.NotRecallable, match="not a CVE"):
        advisory.collect([bad], lambda url: pytest.fail(f"asked {url}"))


@pytest.mark.parametrize("reason", ["This is a duplicate of CVE-2099-0002", "Superseded.", "ConsultIDs: none. Use CVE-2099-0002 instead", "see GHSA-2222-3333-4444"])
def test_a_record_withdrawn_in_favour_of_another_is_refused(reason):
    with pytest.raises(advisory.NotRecallable, match="may be real"):
        opened({**cve(reason), **osv("GO-2099-0001")}, "GO-2099-0001")


def test_one_record_still_in_force_stops_the_recall():
    with pytest.raises(advisory.NotRecallable, match="still in force"):
        opened({**cve(), **osv("GO-2099-0001", withdrawn=None)}, "GO-2099-0001")


def test_one_authority_is_not_enough_unless_a_person_accepts_it():
    with pytest.raises(advisory.NotRecallable, match="only CVE Program"):
        opened(cve(), CVE)
    assert opened(cve(), CVE, is_one_source_enough=True)["identifiers"] == [CVE]


def test_an_unknown_number_is_refused():
    with pytest.raises(advisory.NotRecallable, match="no authority"):
        opened({}, CVE)


def test_a_reason_is_quoted_and_nothing_is_added_to_it():
    claim = opened({**cve("never confirmed"), **osv("GO-2099-0001")}, CVE, "GO-2099-0001")
    assert "false positive" not in claim["truth"] and 'reason "never confirmed"' in claim["evidence"]


def test_endless_aliases_are_cut_off():
    many = {}
    for n in range(20):
        many |= osv(f"GO-2099-{n:04}", aliases=[f"GO-2099-{n + 1:04}"])
    with pytest.raises(advisory.NotRecallable, match="linked records"):
        advisory.collect(["GO-2099-0000"], many.get)


def test_each_record_cites_the_address_whose_answer_was_hashed():
    records, _ = advisory.collect(["CVE-2026-33817"], SAVED.get)
    assert len(records) == 3
    for record in records:
        assert record.digest == hashlib.sha256(SAVED[record.url]).hexdigest()


@pytest.mark.parametrize("late", ["Rejected by its numbering authority. " + "Further notes follow here. " * 12 + "It is a duplicate of CVE-2099-9999.",
                                  'withdrawn with reason: "Filed in error". The issue is tracked as a duplicate of CVE-2099-9999.'])
def test_another_number_is_seen_wherever_the_reason_names_it(late):
    records, _ = advisory.collect([CVE], cve(late).get)
    with pytest.raises(advisory.NotRecallable, match="in favour of another"):
        advisory.incident("n", records, is_one_source_enough=True)


def test_a_reason_is_shown_short_and_without_control_characters():
    records, _ = advisory.collect([CVE], cve("gone \x1b[8m " + "x" * 900).get)
    evidence = advisory.incident("n", records, is_one_source_enough=True)["evidence"]
    assert "\x1b" not in evidence and len(evidence) < 500


def test_a_linked_record_that_nobody_knows_stops_the_recall_unless_a_person_accepts_it():
    answers = {**cve(), **osv("GO-2099-0001", aliases=[CVE, "GHSA-2222-3333-4444"])}
    with pytest.raises(advisory.NotRecallable, match="GHSA-2222-3333-4444"):
        opened(answers, "GO-2099-0001")
    assert opened(answers, "GO-2099-0001", is_one_source_enough=True)["identifiers"] == [CVE, "GO-2099-0001"]


def test_a_requested_number_that_nobody_knows_is_not_passed_over():
    with pytest.raises(advisory.NotRecallable, match="GO-2099-0009"):
        opened({**cve(), **osv("GO-2099-0001")}, "GO-2099-0001", "GO-2099-0009")


def test_githubs_own_answer_counts_when_it_has_not_withdrawn_the_advisory():
    github = {advisory.GITHUB_URL.format(CVE): json.dumps([{"ghsa_id": "GHSA-2222-3333-4444", "withdrawn_at": None}]).encode()}
    with pytest.raises(advisory.NotRecallable, match="GitHub still lists"):
        opened({**cve(), **osv("GO-2099-0001"), **github}, "GO-2099-0001")
