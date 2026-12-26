"""The live run's questions, prompts and wording are the ones that docs/live-run-protocol.md froze before the run."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import recall_advisory  # noqa: E402

from countersign import advisory, documents  # noqa: E402
from countersign.audit import sha256  # noqa: E402


def test_nothing_that_could_change_the_result_differs_from_the_frozen_protocol():
    records, _ = advisory.collect(["CVE-2026-33817"], recall_advisory.saved_answers(ROOT / "data" / "skill-recovery" / "records"))
    cases = advisory.incident("otel-live", records)["reader_cases"]
    wording = json.loads((ROOT / "data" / "skill-recovery" / "case.json").read_text())["incident"]["wording"]
    parts = [json.dumps(cases, sort_keys=True), documents.READER_QUERY, documents.READER_ANSWER, wording]
    page = (ROOT / "docs" / "live-run-protocol.md").read_text()
    assert re.findall(r"`([0-9a-f]{64})`", page) == [sha256(p.encode()) for p in parts]
    assert all(c["text"] in page for c in cases)
