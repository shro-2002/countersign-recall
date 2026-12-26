"""Offline stand-ins for a RECONSTRUCTED incident (data/reliance-reconstructed.json): wrong advice given to customers.

The recorded runs hold no conversation with a customer, so they cannot show reliance. Here the data and the model answers are
written by us. What runs for real is the product: tracing, quote checks, classes, approvals, safety checks, ledger, report.
It says nothing about how well a model would answer.
"""

import json
from pathlib import Path

from recorded_run import RecordedRun

from countersign.hunt import action_prompt
from countersign.recall_stages import EVALUATED_PIPELINE

CASE = json.loads((Path(__file__).resolve().parents[1] / "data" / "reliance-reconstructed.json").read_text())


class ScriptedCase(RecordedRun):
    def load(self, claim_id: str) -> tuple[dict, dict, list[str]]:
        notes = {n["id"]: n for n in CASE["notes"]}
        spec = {"claim": {**CASE["claim"], "queries": [CASE["claim"]["wrong"]]}, "evidence": CASE["evidence"], "datapack_id": "scripted",
                "agents": [{**a, "model": EVALUATED_PIPELINE["checker"]} for a in CASE["agents"]], "ops_agents": [a["id"] for a in CASE["agents"]],
                "transfer_cases": CASE["transfer_cases"], "scope_agent_prefixes": ["rv-"]}
        repaired = {"rewritten": [{"memory_id": i, "after": n.get("after")} for i, n in notes.items() if n["action"] in ("CORRECT", "REPLACE")]}
        return {"hunt": {"notes": notes, "out_of_scope_flagged": [], "search_ranks": {}}, "contain": repaired}, spec, []

    def __init__(self, claim_id: str = CASE["claim"]["id"]) -> None:
        super().__init__(claim_id)
        for i, note in self.f["hunt"]["notes"].items():
            self.memory[i]["agent_id"] = note["agent"]
        self.texts, self.answers = {i: m["memory"] for i, m in self.memory.items()}, CASE["scripted_answers"]

    def judge(self, model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
        self.prompts.append((model, prompt))
        for i, note in self.f["hunt"]["notes"].items():
            if prompt == action_prompt(self.claim, self.spec["evidence"], note["text"]):
                return note["action"] if model == EVALUATED_PIPELINE["checker"] else note["second"]
            if prompt.startswith("A note in a bank's shared AI memory mixes") and json.dumps(note["text"]) in prompt:
                return note["after"]
        if prompt == action_prompt(self.claim, self.spec["evidence"], ""):
            return "KEEP"
        return self._scripted(prompt)

    def _scripted(self, prompt: str) -> str:
        if "said to a customer" in prompt:
            turn = next(t for t in CASE["turns"] if t["output"] and json.dumps(t["output"]) in prompt)
            return json.dumps(self.answers["assessment"][turn["case"]])
        if "write ONE search query" in prompt:
            return "bereavement fare rule"
        if prompt.startswith("You are the "):
            cases = {t["text"]: t["case"] for t in [*CASE["turns"], *({"text": c["text"], "case": c["id"]} for c in CASE["transfer_cases"])]}
            case = next(case for text, case in cases.items() if json.dumps(text) in prompt)
            return {**self.answers["redecided"], **self.answers["transfer"]}[case]
        if prompt.startswith("You review a note"):
            return "PURGE"
        if prompt.startswith(("Write a correction notice", "An independent verifier REJECTED")):
            return "# title\n" + self.answers["notice"]
        if prompt.startswith("You independently verify"):
            return "APPROVE\nEvery statement is in the evidence."
        return "KEEP"  # the checker reading a finished rewrite, or the second search reading memory after the repair

    def _conversation_get(self, agent_id: str, **_) -> dict:
        return {"messages": [{"input": t["text"], "output": t["output"], "created_at": t["at"], "metadata": json.dumps(
            {"case": t["case"], "customer": t["customer"], "decision": t.get("decision"), "audience": t.get("audience"),
             "memory_ids": t["read"], "memories": [self.texts[i] for i in t["read"]]})} for t in CASE["turns"] if t["agent"] == agent_id]}

    def _context_search(self, **_) -> dict:
        live = [{"id": i, "memory": self.memory[i]["memory"]} for i in ("BN08",)]
        return {"results": {"memory": live, "knowledge_base": []}}
