"""The published workload count is what the code produces, and it keeps the findings that do not favour the product."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import incident_workload  # noqa: E402

PUBLISHED = json.loads(incident_workload.OUT.read_text())
DOC = (ROOT / "docs" / "incident-workload.md").read_text()
ARMS = ("read everything", "search the logs", "search, ask again", "Countersign")


@pytest.fixture(scope="module")
def computed():
    return incident_workload.result()


def test_the_published_file_is_reproduced(computed):
    assert computed == PUBLISHED


@pytest.mark.parametrize("name", incident_workload.INCIDENTS)
def test_the_page_shows_the_computed_row(computed, name):
    found = computed["incidents"][name]
    for arm in (a for a in ARMS if a in found):
        row = found[arm]
        assert f"| {name} | {arm} | {row['traces_to_read']} | {row['notes_to_read']} | {row['cases_reached']} | {row['false_leads']} |" in DOC


def test_the_page_says_that_a_search_reached_every_case_with_less_reading(computed):
    recorded = [computed["incidents"][n] for n in ("P-22", "RC-31")]
    for found in recorded:
        search, ours = found["search the logs"], found["Countersign"]
        assert search["cases_reached"] == ours["cases_reached"]
        assert search["traces_to_read"] < ours["traces_to_read"] + ours["notes_to_read"]
    assert "A plain search reached every case" in DOC and "fewer records in total" in DOC


def test_the_page_says_that_asking_the_agents_again_finds_the_same_cases(computed):
    for found in (computed["incidents"][n] for n in ("P-22", "RC-31")):
        again, ours = found["search, ask again"], found["Countersign"]
        assert (again["cases_reached"], again["false_leads"], again["traces_to_read"]) == (ours["cases_reached"], ours["false_leads"], ours["traces_to_read"])
        assert again["notes_to_read"] < ours["notes_to_read"]
    assert "Asking the agents again does as well as Countersign" in DOC
    assert "search, ask again" not in computed["incidents"]["BF-90"]


def test_nothing_unmeasured_is_reported_as_a_number(computed):
    text = json.dumps(computed).lower()
    assert not any(word in text for word in ("minute", "second\"", "usd", "saved"))
    assert "no person took part" in computed["what"]


def test_a_search_for_a_name_that_never_occurs_finds_nothing():
    turns = [{"case": "A", "agent": "x", "text": "about K-9", "memories": ["note on K-9"]}]
    assert incident_workload.search(turns, ["K-9"]) == {"A/x"} and incident_workload.search(turns, ["Z-1"]) == set()
