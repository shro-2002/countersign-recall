"""Cloud Recovery v2 headlines reproduce from the raw artifacts (offline)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from reconcile_v2 import reconcile  # noqa: E402


def test_cloud_v2_headlines_reproduce_and_no_out_of_scope_or_unapproved_change():
    ledger = reconcile()
    assert all(c["match"] for c in ledger["checks"]), [c for c in ledger["checks"] if not c["match"]]
    for inc in ledger["incidents"].values():
        assert inc["ownership"]["changed_out_of_scope"] == []
        assert inc["decisions"]["applied_without_approval"] == []
        assert inc["memory"]["clean_damaged"] == []
