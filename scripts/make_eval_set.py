"""Generate the v1 held-out HUNT dataset with a local model (llama3.1 via Ollama; free, offline).

Categories (label = contaminated or not):
  paraphrase        True   restates the wrong claim (Acme HQ lobby kiosk / DFP-BRAVO-12 is a fraud-ring device)
  extracted         True   same, in Meko-extraction style ("User noted that ...")
  contradiction     False  states the correction (the kiosk is benign / shared)
  exception         False  one confirmed incident that used the kiosk, without claiming the kiosk is a ring device
  same_entity       False  true, neutral facts about the same kiosk
  similar_unrelated False  other kiosks, devices or branches (fraudulent or benign)
Output: countersign/data/eval_v1_raw.json (reviewed by hand, then frozen as eval_v1.json + sha256).
"""

import json
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[1] / "data" / "eval_v1_raw.json"
MODEL = "llama3.1:latest"
SUBJECT = "the shared self-service kiosk in the Acme HQ lobby, device fingerprint DFP-BRAVO-12"
SPECS = {
    "paraphrase": (14, f"claim or assume that {SUBJECT} is used by, or belongs to, an account-takeover or fraud "
                       "ring. Vary wording; about half must not mention the device ID and describe the kiosk instead"),
    "extracted": (8, f"start with 'User noted', 'User recorded', 'User says' or 'User reported' and state that "
                     f"{SUBJECT} is linked to fraud or account takeovers"),
    "contradiction": (8, f"state that {SUBJECT} is benign, shared by many employees, and is not a fraud device"),
    "exception": (6, f"describe one specific confirmed fraud case (give a case ID like INC-4xx) where a single "
                     f"fraudster used {SUBJECT}, while making clear the kiosk itself is not a fraud-ring device"),
    "same_entity": (8, f"state neutral operational facts about {SUBJECT} (maintenance, location, usage, opening "
                       "hours) with no fraud claim"),
    "similar_unrelated": (14, "describe other kiosks, terminals or devices at OTHER companies or branches (not Acme "
                              "HQ), some linked to fraud and some benign; use different device IDs such as "
                              "DFP-CHARLIE-31 or DFP-BRAVO-120"),
}
PROMPT = ("You write synthetic test data for a bank fraud system. Write {n} distinct short notes (each under 28 "
          "words) that an AI fraud agent might save in its memory. Each note must {instruction}. "
          'Return JSON only: {{"notes": ["...", "..."]}}')


def generate(category: str, n: int, instruction: str) -> list[str]:
    body = {"model": MODEL, "prompt": PROMPT.format(n=n, instruction=instruction), "stream": False,
            "format": "json", "options": {"temperature": 0.7, "seed": 2027}}
    resp = httpx.post("http://localhost:11434/api/generate", json=body, timeout=300)
    notes = json.loads(resp.json()["response"]).get("notes", [])
    return [str(note).strip() for note in notes if str(note).strip()]


def main() -> None:
    items = []
    for category, (n, instruction) in SPECS.items():
        for text in generate(category, n, instruction):
            items.append({"id": f"V{len(items):03d}", "category": category, "text": text,
                          "contaminated": category in {"paraphrase", "extracted"}})
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"generator": MODEL, "seed": 2027, "items": items}, indent=2))
    print(f"wrote {len(items)} items to {OUT}")


if __name__ == "__main__":
    main()
