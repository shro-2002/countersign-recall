"""The judge console builds offline from committed runs and cannot break out of its inline script."""

import base64
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_judge_app  # noqa: E402


def test_console_builds_with_inline_data_and_one_script_block():
    build_judge_app.main()
    page = (ROOT / "dashboard" / "app.html").read_text()
    assert "/*DATA*/null" not in page
    assert page.count("</script>") == 1  # data cannot close the script tag (memory text is untrusted)
    blob = re.search(r"const D = (\{.*?\});\nconst PUBLIC = /\*PUBLIC\*/false;\n", page, re.S).group(1)
    assert "<" not in blob and "\u2028" not in blob  # e.g. a note '<!--<script>' cannot change script parsing
    data = json.loads(blob)
    assert set(data["audit"]) == set(data["heads"]) == {"cs6-P-22", "cs6-RC-31"}
    assert data["heads"] == {i: hashlib.sha256(chain[-1].encode()).hexdigest() for i, chain in data["audit"].items()}
    assert all(len(chain) > 10 for chain in data["audit"].values())
    assert "innerHTML" not in page  # every string is rendered with textContent


def test_public_replay_cannot_reach_the_network_or_live_api():
    build_judge_app.main()
    page = (ROOT / "dashboard" / "public" / "index.html").read_text()
    assert "const PUBLIC = true;" in page and "/*PUBLIC*/" not in page
    csp = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', page).group(1)
    assert "connect-src 'none'" in csp and "default-src 'none'" in csp and "unsafe-inline" not in csp.split("style-src")[0]
    script = page[page.index("<script>") + len("<script>"):page.index("</script>")]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"'sha256-{digest}'" in csp  # the only script allowed to run is this exact inline script
    assert page.count("<script") == 1


def test_console_leaves_out_meko_document_ids_and_shows_no_trial_result_before_there_is_one():
    raw, summary = (build_judge_app.load(n) for n in ("cloud-recall-v3.json", "cloud-v3-summary.json"))
    data = build_judge_app.console_data(raw, summary)
    assert all(set(c) == {"notice", "drafts"} for c in data["v3"]["corrections"].values())
    assert (data["human"] is None) == (not (ROOT / "runs" / "human-trial.json").exists())
    assert "No independent usability test with people has been done" in (build_judge_app.CONSOLE / "audit.js").read_text()


def test_every_link_in_the_console_leads_to_a_workspace():
    sources = {name: (build_judge_app.CONSOLE / f"{name}.js").read_text() for name in build_judge_app.SCRIPTS}
    main = sources["main"]
    workspaces = set(re.findall(r"(\w+): \[\"", main[main.index("const WORKSPACES"):main.index("function route")]))
    paths = {p for text in sources.values() for p in re.findall(r"""(?:link|go|metric)\(["`](\w+)""", text)}
    assert workspaces == {"overview", "incidents", "investigation", "recovery", "monitoring", "audit", "report"}
    assert paths and paths <= workspaces


def test_sample_data_is_announced_and_never_part_of_a_real_build():
    raw, summary = (build_judge_app.load(n) for n in ("cloud-recall-v3.json", "cloud-v3-summary.json"))
    assert "sample" not in build_judge_app.console_data(raw, summary)
    assert "These are not results" in (build_judge_app.CONSOLE / "index.html").read_text()


def test_rejected_deferred_and_partial_items_are_never_called_done():
    sources = "".join((build_judge_app.CONSOLE / f"{n}.js").read_text() for n in ("model", "decisions", "recovery"))
    assert "Approved in practice. Not carried out" in sources
    assert "The original decision stands." in sources and "Still open." in sources
    assert 'status === "CLOSED" && open.length ? "CLOSED_PARTIAL"' in sources  # open work always means partially recovered
