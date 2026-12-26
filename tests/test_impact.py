"""The clean-up costs are recomputed from the recorded held-out answers and match the frozen summary (offline)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import impact_v3  # noqa: E402


def test_recomputed_costs_equal_the_frozen_summary():
    frozen = json.loads((ROOT / "runs" / "impact-v3.json").read_text())["remediation_heldout"]
    assert impact_v3.remediation() == frozen


def test_the_live_rule_only_moves_disputed_purges_to_a_person():
    alone, pair = impact_v3.remediation()["five-action (Sonnet)"], impact_v3.live_rule()
    assert pair["reviews_per_1000_notes"] > alone["reviews_per_1000_notes"]
    assert pair["legitimate_information_lost"] <= alone["legitimate_information_lost"]
