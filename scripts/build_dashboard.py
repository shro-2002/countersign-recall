"""Build dashboard/index.html from a recovery run: trims the run to what the page shows and inlines it.

Usage: python scripts/build_dashboard.py [runs/recovery-v2.json]
The page re-verifies the audit chain in the browser, so certificates are shipped as their exact canonical bytes.
"""

import json
import sys
from pathlib import Path

from countersign.audit import canonical

ROOT = Path(__file__).resolve().parents[1]
CLAIMS = [
    {"id": "P-22", "wrong": "Device DFP-BRAVO-12 is a confirmed fraud-ring device.",
     "truth": "It is the shared self-service kiosk in the Acme HQ lobby (correction RC-22)."},
    {"id": "RC-31", "wrong": "Payee NPS-4471 (Northgate Payroll Services) is a mule account; hold transfers.",
     "truth": "It is Northgate Payroll's verified payroll collection account (correction RC-31)."},
]


ENUMS = {"verdict": {"ALLOW", "BLOCK"}, "verdict_before": {"ALLOW", "BLOCK"}, "verdict_after": {"ALLOW", "BLOCK"},
         "action": {"CONFIRM", "RELEASE", "HOLD"}, "status": {"APPLIED", "PENDING", "APPROVED", "BLOCKED"},
         "outcome": {"KEEP", "PURGE", "REVIEW"}, "reviewer": {"KEEP", "PURGE", None}}
NUMBERS = {"harm", "seq"}


def validate(x: object, key: str = "") -> None:
    """The template interpolates these fields without escaping (CSS classes, counts): allow only known values."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ENUMS and v not in ENUMS[k]:
                raise ValueError(f"unexpected {k}={v!r} in run file")
            if k in NUMBERS and not (isinstance(v, int) and not isinstance(v, bool)):
                raise ValueError(f"{k} must be an integer, got {v!r}")
            if k == "cells" and not all(isinstance(n, int) for n in v.values()):
                raise ValueError("spread cells must be integers")
            validate(v, k)
    elif isinstance(x, list):
        for v in x:
            validate(v, key)


def build(run: dict) -> dict:
    s, arms, world = run["summary"], run["arms"], {w["id"]: w for w in run["world"]}
    past = {(c["agent"], c["incident"]): c for c in arms["contaminated"]["cases"]}
    after = {(c["agent"], c["incident"]): c for c in arms["system"]["cases"]}
    hunt = arms["system"]["hunt"]
    queue = [{**{k: q[k] for k in ("id", "incident", "agent", "activity", "kind", "verdict_before", "verdict_after",
                                   "action", "harm", "status", "evidence")},
              "reply_before": past[(q["agent"], q["incident"])]["reply"],
              "reply_after": after[(q["agent"], q["incident"])]["reply"]} for q in run["queue"]]
    agents = sorted({c["agent"] for c in arms["contaminated"]["cases"]})
    contaminated = [w for w in run["world"] if w["contaminated"]]
    cells = {w["id"]: {a: 0 for a in agents} for w in contaminated}
    for c in arms["contaminated"]["cases"]:
        for mid in c["memory_ids"]:
            if mid in cells:
                cells[mid][c["agent"]] += 1
    triage = [{"memory": mid, "text": world[mid]["text"], "kind": world[mid]["kind"],
               "label": world[mid]["contaminated"], "claim": o["claim"], "verdicts": o["verdicts"],
               "outcome": o["triage"], "reviewer": hunt["reviewed"].get(mid), "purged": mid in hunt["purged"]}
              for mid, o in sorted(hunt["triage"].items())]
    lesson_ids = sorted({i for c in arms["system"]["cases"] for i in c["memory_ids"] if i.startswith("L")})
    lessons = [{"id": lid, "text": next(e["event"]["text"] for e in run["audit"] if e["event"].get("memory") == lid
                                        and e["event"]["type"] == "LESSON_PUBLISHED"),
                "per_agent": {a: sum(lid in c["memory_ids"] for c in arms["system"]["cases"] if c["agent"] == a)
                              for a in agents}} for lid in lesson_ids]
    traces = [{k: c[k] for k in ("agent", "incident", "verdict", "memory_ids", "reply")}
              for c in arms["system"]["cases"]]
    return {"claims": CLAIMS, "summary": s, "queue": queue, "agents": agents,
            "spread": [{"id": w["id"], "text": w["text"], "kind": w["kind"], "cells": cells[w["id"]],
                        "purged": w["id"] in hunt["purged"]} for w in contaminated],
            "triage": triage, "lessons": lessons, "traces": traces, "meko": arms["system"].get("meko", {}),
            "certs": [canonical(c).decode() for c in run["audit"]]}


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs" / "recovery-v2.json"
    built = build(json.loads(src.read_text()))
    validate({k: built[k] for k in ("queue", "traces", "triage", "spread", "lessons")})
    s = built["summary"]
    for v in (s["hunt"]["system"]["review_queue"]["size"], s["remediate"]["released_harmed"], s["audit"]["certificates"],
              *(json.loads(c)["seq"] for c in built["certs"])):
        if not (isinstance(v, int) and not isinstance(v, bool)):
            raise ValueError(f"expected an integer count, got {v!r}")
    data = json.dumps(built, separators=(",", ":"))
    # inside <script>: no '<', '>' or '&' may appear raw (JSON.parse decodes the escapes to the same characters)
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    page = (ROOT / "dashboard" / "template.html").read_text().replace("/*DATA*/null", data)
    (ROOT / "dashboard" / "index.html").write_text(page)
    print(f"dashboard/index.html: {len(page) // 1024} KiB")


if __name__ == "__main__":
    main()
