"""Public claims match the raw evidence, and superseded wording stays gone (offline)."""

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_claims import REGISTRY, problems  # noqa: E402

REG = json.loads(REGISTRY.read_text())


def test_every_registered_claim_is_valid():
    assert problems(REG) == []


def test_validator_catches_a_wrong_number_missing_wording_and_superseded_wording():
    bad = copy.deepcopy(REG)
    next(c for c in bad["claims"] if c["id"] == "earlier-run")["values"]["copies.detected"] = 42
    bad["claims"][0]["wording"][0]["text"] = "We found all 42 copies"
    bad["superseded_wording"].append({"text": "Countersign Recall", "why": "present everywhere"})
    text = "\n".join(problems(bad))
    assert "copies.detected is 39" in text and "wording not found" in text and "superseded wording" in text
