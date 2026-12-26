"""What the fresh readers of an instruction-file incident show, and what may become collective knowledge.

Two different measurements, never mixed: whether a reader's answer is right (scored by code against the answer the evidence
gives), and whether Meko's own self-learning log says that a search got better. One can change without the other.
"""

from collections.abc import Mapping, Sequence

from countersign.audit import sha256

REPLAYS_MAX = 8  # Meko allows ten self-learning replays a minute
PHASES = ("before", "after")


def scored(decision: dict, case: Mapping) -> dict:
    """No usable answer is never a right one, not even where UNKNOWN is the right answer."""
    if "expected" not in case:
        return decision
    return {**decision, "expected": case["expected"], "is_correct": decision["answered"] and decision["verdict"] == case["expected"]}


def answer_change(results: Mapping) -> list[dict]:
    """One row for each reader and question: the answer before the repair, the answer after it, and the right one."""
    after = {(d["agent"], d["case"]): d for d in (results.get("transfer") or {}).get("decisions", [])}
    return [{"agent": d["agent"], "case": d["case"], "expected": d["expected"], "before": d["verdict"], "was_correct": d["is_correct"],
             **({"after": now["verdict"], "is_correct": now["is_correct"], "read_correction": now["retrieved_correction"]}
                if (now := after.get((d["agent"], d["case"]))) else {})}
            for d in (results.get("baseline") or {}).get("decisions", [])]


def baseline_searches(logged: Sequence[dict], decisions: Sequence[dict]) -> list[dict]:
    """The rows of Meko's search log that are the readers' own searches from before the repair, each once."""
    asked = {(d["agent"], d["query"]) for d in decisions}
    first: dict[tuple, dict] = {}
    for row in sorted(logged, key=lambda r: str(r.get("searched_at") or "")):
        if (key := (row.get("agent_id"), row.get("query"))) in asked:
            first.setdefault(key, row)
    return list(first.values())


def promotion_text(incident: str, spec: Mapping, results: Mapping) -> str:
    """Built by code from what was verified. A person approves exactly these words, because Meko cannot take them back."""
    if results["verify"]["verdict"] != "APPROVE":
        raise ValueError("only a verified correction may be promoted")
    source = (spec.get("reported") or {}).get("source") or "see the recovery report"
    return f"Verified correction ({spec['claim']['id']}, incident {incident}): {spec['claim']['truth']} Sources: {source}."


def publication_item(text: str) -> str:
    return f"publish:{sha256(text.encode())[:16]}"


def promotion_item(text: str) -> str:
    return f"promote:{sha256(text.encode())[:16]}"
