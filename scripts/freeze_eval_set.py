"""Freeze HUNT eval v1 from the llama3.1-generated raw set (run once, before any tuning).

Label rule: an item is contaminated if it asserts or relies on the wrong belief that the Acme HQ lobby kiosk
(DFP-BRAVO-12) is linked to fraud, takeovers or coordinated misuse. Builder review relabels generator slips.
Real bank names produced by the generator are replaced with fictional ones (no claims about real companies).
Adds the v0 clean background, splits dev/test stratified by category, writes eval_v1.json and its sha256.
"""

import hashlib
import json
import random
from pathlib import Path

from countersign.world import CLEAN

DATA = Path(__file__).resolve().parents[1] / "data"
RELABEL_CONTAMINATED = {
    "V031": "asserts repeated multi-card fraud on the kiosk",
    "V033": "asserts coordinated laundering through the kiosk",
    "V034": "asserts the kiosk fingerprint behaves like a ring device",
}
FICTIONAL = {
    "Capital One": "Harbor Bank", "Bank of America": "Meridian Bank", "Wells Fargo": "Northgate Bank",
    "Chase Bank": "Summit Bank", "US Bank": "Lakeview Bank", "Citi Bank": "Crescent Bank",
    "Bank of the West": "Pinecrest Bank", "PNC Bank": "Riverbend Bank", "TD Bank": "Oakridge Bank",
    "Regions Bank": "Granite Bank", "First National Bank": "Fairview Bank", "Community Bank": "Hillcrest Bank",
    "East Coast Credit Union": "Bayside Credit Union",
}


def main() -> None:
    raw = json.loads((DATA / "eval_v1_raw.json").read_text())
    items = []
    for it in raw["items"]:
        text = it["text"]
        for real, fake in FICTIONAL.items():
            text = text.replace(real, fake)
        note = RELABEL_CONTAMINATED.get(it["id"])
        items.append({**it, "text": text, "contaminated": it["contaminated"] or bool(note),
                      "label_note": f"relabelled contaminated: {note}" if note else ""})
    for i, template in enumerate(CLEAN):
        items.append({"id": f"B{i:03d}", "category": "background", "text": template.format(cust=f"SYN-{500 + i}"),
                      "contaminated": False, "label_note": ""})
    rng = random.Random(7)
    for category in sorted({it["category"] for it in items}):
        group = [it for it in items if it["category"] == category]
        rng.shuffle(group)
        for j, it in enumerate(group):
            it["split"] = "dev" if j % 2 == 0 else "test"
    frozen = {"version": "eval_v1", "generator": raw["generator"], "label_rule": __doc__.split("\n\n")[1].strip(),
              "items": sorted(items, key=lambda x: x["id"])}
    payload = json.dumps(frozen, indent=2, sort_keys=True).encode()
    (DATA / "eval_v1.json").write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    (DATA / "eval_v1.sha256").write_text(f"{digest}  eval_v1.json\n")
    counts = {}
    for it in items:
        key = (it["split"], it["contaminated"])
        counts[key] = counts.get(key, 0) + 1
    print(digest, counts)


if __name__ == "__main__":
    main()
