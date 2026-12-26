"""One-shot datapack creation through the documented REST API (2026-12-24), after MCP and portal creation failed.

Lists datapacks first (partial creation check), creates Countersign-Recall-Lab at most once, never retries,
records HTTP status and the sanitized error code only. Key from $MEKO_API_KEY or ~/.config/meko/key (never printed).
Usage: uv run python scripts/datapack_rest_v1.py
"""

import json
import os
import time
from pathlib import Path

import httpx

BASE = "https://api.mekodata.ai/api/v1"
NAME = "Countersign-Recall-Lab"
OUT = Path(__file__).resolve().parents[1] / "runs" / "datapack-rest-v1.json"


def main() -> None:
    key = os.environ.get("MEKO_API_KEY") or (Path.home() / ".config/meko/key").read_text().strip()
    h = {"Authorization": f"Bearer {key}", "User-Agent": "countersign-recall/0.1", "Content-Type": "application/json"}
    out: dict = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "name": NAME}
    with httpx.Client(timeout=60) as c:
        r = c.get(f"{BASE}/datapacks", params={"limit": 100}, headers=h)
        out["list_status"] = r.status_code
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        data = body.get("data")
        items = data if isinstance(data, list) else (data or {}).get("datapacks") or (data or {}).get("items") or []
        out["existing"] = [{"name": d.get("name"), "datapack_id": d.get("datapack_id") or d.get("id")} for d in items]
        found = next((d for d in out["existing"] if d["name"] == NAME), None)
        if found:
            out["create"] = {"skipped": "already exists", "datapack_id": found["datapack_id"]}
        else:
            r = c.post(f"{BASE}/datapacks", headers=h,
                       json={"name": NAME, "description": "Countersign Recall lab (synthetic data only)"})
            b = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            err = b.get("error") if isinstance(b.get("error"), dict) else {}
            out["create"] = {"status": r.status_code,
                             "error_code": err.get("code") or b.get("code"),
                             "error_message": (err.get("message") or b.get("message") or "")[:160],
                             "datapack_id": (b.get("data") or {}).get("datapack_id")}
        dp = out["create"].get("datapack_id")
        if dp:
            r = c.get(f"{BASE}/datapacks/{dp}", headers=h)
            d = (r.json().get("data") or {}) if r.status_code == 200 else {}
            out["describe"] = {"status": r.status_code, "name": d.get("name")}
    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
