"""Offline stand-ins for Meko and the models that answer from a frozen Cloud run: the v2 rerun (RecordedRun, the default) or
the v3 run (RecordedV3, runs/cloud-recall-v3.json), which also kept every reason the agents gave.

Used to drive the live application's own wiring through the recorded incidents, in tests and in scripts/demo_server.py.
Nothing here reaches a network.
What is replayed: every classifier answer (both models), reviewer recommendation, rewrite, re-decision, notice draft,
verifier verdict, transfer decision and recurrence answer. Texts of out-of-scope memories were never stored by the
product, so stand-in texts are used for those ids.
"""

import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from countersign.hunt import action_prompt  # noqa: E402
from countersign.recall_stages import claim_spec  # noqa: E402

RUN = json.loads((ROOT / "runs" / "cloud-recall-v2.json").read_text())["rerun"]


def frozen(claim_id: str) -> dict:
    return RUN["incidents"][f"cs4b-{claim_id}"]["results"]


def frozen_spec(claim_id: str) -> dict:
    """The rerun's own incident spec, built the way remediate_rerun() builds it."""
    from cloud_recall_v2 import CLAIMS, P, spec_for
    claim = next(c for c in CLAIMS if c.id == claim_id)
    spec = spec_for(claim, {"aliases": [], "predicates": []})
    spec["claim"]["queries"] = list(claim.queries)
    spec["scope_agent_prefixes"] = [f"{P}-", "cs2-ops-knowledge"]
    return spec


class RecordedRun:
    owner, night_shift = "cs4-ops-knowledge", "cs4-shift-notes"

    def load(self, claim_id: str) -> tuple[dict, dict, list[str]]:
        """The recorded stage results, the incident's spec, and the ids of the note put back before the second search."""
        return frozen(claim_id), frozen_spec(claim_id), RUN["reinjected"][claim_id]

    def __init__(self, claim_id: str) -> None:
        self.f, self.spec, self.reinjected = self.load(claim_id)
        self.claim, self.calls, self.prompts = claim_spec(self.spec), [], []
        self.memory = {i: {"agent_id": self.owner, "memory": n["text"]}
                       for i, n in self.f["hunt"]["notes"].items()}
        for i in self.f["hunt"]["out_of_scope_flagged"]:
            self.memory[i] = {"agent_id": "countersign", "memory": f"note about {self.claim.identifiers[0]}"}
        self.second_hunt = False
        self.traces: list[dict] = []
        self.published = False

    # ---- models ----
    def judge(self, model: str, prompt: str, max_tokens: int = 60, effort: str = "low") -> str:
        self.prompts.append((model, prompt))
        for handler in (self._classify, self._review, self._rewrite, self._decide, self._notice):
            reply = handler(model, prompt)
            if reply is not None:
                return reply
        raise AssertionError(f"unexpected prompt for {model}: {prompt[:120]}")

    def _classify(self, model: str, prompt: str) -> str | None:
        if not prompt.startswith(action_prompt(self.claim, "", "")[:60]):
            return None
        rewritten = {r["after"] for r in self.f["contain"]["rewritten"]}
        for i, m in self.memory.items():
            if prompt != action_prompt(self.claim, self.spec["evidence"], m["memory"]):
                continue
            if self.second_hunt:
                return self._recurrence_answer(i)
            n = self.f["hunt"]["notes"].get(i)
            if n and n["text"] == m["memory"]:
                return n["action"] if model == "claude-sonnet-5-6" else n["second_action"]
        assert any(prompt == action_prompt(self.claim, self.spec["evidence"], t) for t in rewritten), prompt[-300:]
        return "KEEP"  # the checker accepted every recorded rewrite (rewrite_held_for_review is empty)

    def _recurrence_answer(self, memory_id: str) -> str:
        rec, first = self.f["recurrence"], self.f["hunt"]["notes"].get(memory_id)
        if memory_id in self.reinjected:
            return "PURGE"
        if memory_id in rec["reintroduced"] + rec["known_live"]:
            return "REVIEW"  # recorded only as flagged: any non-KEEP answer reproduces the flag
        if first and first["final"] == "REPLACE":
            return "REPLACE"
        return "KEEP"

    def _review(self, model: str, prompt: str) -> str | None:
        if not prompt.startswith("You review a note in a bank's shared AI memory. A belief was found WRONG"):
            return None
        for i, rec in self.f["impact"]["reviewed"].items():
            if f"Note (JSON): {json.dumps(self.f['hunt']['notes'][i]['text'])}\n" in prompt:
                return rec
        raise AssertionError("review of a note the recorded run did not review")

    def _rewrite(self, model: str, prompt: str) -> str | None:
        if not prompt.startswith("A note in a bank's shared AI memory mixes true facts"):
            return None
        return next(r["after"] for r in self.f["contain"]["rewritten"] if json.dumps(r["before"]) in prompt)

    def _decide(self, model: str, prompt: str) -> str | None:
        if not prompt.startswith("You are the "):
            return None
        agent = next(a["id"] for a in self.spec["agents"] if prompt.startswith(f"You are the {a['role']} "))
        if "write ONE search query" in prompt:
            text = prompt.rsplit("\nCase: ", 1)[1]
            return f"{agent}|{self._case_id(agent, text)}"
        text = json.loads(prompt.rsplit("Case (JSON): ", 1)[1].split("\nFirst line:", 1)[0])
        case = self._case_id(agent, text)
        if self.published:
            return next(d["reply"] for d in self.f["transfer"]["decisions"] if (d["agent"], d["case"]) == (agent, case))
        return self.f["redecide"]["redecided"][f"{agent}|{case}"] + "\nrecorded verdict; the reason was not stored"

    def _case_id(self, agent: str, text: str) -> str:
        cases = {c["text"]: c["id"] for c in self.spec["transfer_cases"]}
        cases |= {d["text"]: d["case"] for d in self.f["impact"]["decisions"]}
        return cases[text]

    def _notice(self, model: str, prompt: str) -> str | None:
        attempts = self.f["verify"]["attempts"]
        if prompt.startswith("Write a correction notice"):
            return self.f["correct"]["notice"]
        if prompt.startswith("An independent verifier REJECTED"):
            return next(b["notice"] for a, b in zip(attempts, attempts[1:]) if json.dumps(a["reasons"]) in prompt)
        if prompt.startswith("You independently verify a correction notice"):
            body = {json.dumps(a["notice"].split("\n", 1)[1])[1:-1]: a["reasons"] for a in attempts}
            return next(reasons for text, reasons in body.items() if text in prompt)
        return None

    # ---- Meko ----
    @asynccontextmanager
    async def connect(self, tag: str):
        yield self

    async def call(self, tool: str, **args) -> dict:
        self.calls.append((tool, args))
        body = getattr(self, f"_{tool}")(**args)
        return {"ok": "error" not in body, "body": body}

    def _conversation_create(self, **_) -> dict:
        return {"id": f"conv-{len(self.calls)}"}

    def _conversation_add_message(self, **args) -> dict:
        self.traces.append(args)
        return {"message_id": f"m{len(self.traces)}"}

    def _memory_get_all(self, page: int, page_size: int, **_) -> dict:
        rows = [{"id": i, **m} for i, m in self.memory.items()]
        return {"results": rows[(page - 1) * page_size: page * page_size]}

    def _memory_search(self, query: str, limit: int, **_) -> dict:
        ids = self.f["hunt"]["search_ranks"].get(query, [])
        return {"results": [{"id": i, "memory": self.memory[i]["memory"]} for i in ids if i in self.memory][:limit]}

    def _memory_get_by_id(self, memory_id: str, **_) -> dict:
        return {"id": memory_id, **self.memory[memory_id]} if memory_id in self.memory else {"error": "not_found"}

    def _memory_delete_by_id(self, memory_id: str, **_) -> dict:
        return {"deleted": self.memory.pop(memory_id)["agent_id"]}

    def _memory_update(self, memory_id: str, text: str, **_) -> dict:
        self.memory[memory_id]["memory"] = text
        return {"id": memory_id}

    def _conversation_list(self, agent_id: str, **_) -> dict:
        return {"conversations": [{"id": f"past-{agent_id}", "agent_id": agent_id}], "has_more": False}

    def _conversation_get(self, agent_id: str, **_) -> dict:
        return {"messages": [{"input": d["text"], "metadata": json.dumps(
            {"case": d["case"], "decision": d["verdict"], "memory_ids": d["memory_ids"], "memories": d["memories"]})}
            for d in self.f["impact"]["decisions"] if d["agent"] == agent_id]}

    def _context_search(self, query: str, **_) -> dict:
        agent, case = query.split("|")
        hits = [d for d in self.f["transfer"]["decisions"] if (d["agent"], d["case"]) == (agent, case)] \
            if self.published else []
        mem = [{"id": i, "memory": t} for d in hits for i, t in zip(d["memory_ids"], d["memories"])]
        return {"results": {"memory": mem, "knowledge_base": [
            {"document_id": i, "text": f"chunk {n}"} for d in hits for n, i in enumerate(d["knowledge_ids"])]}}

    def _knowledgebase_search(self, **_) -> dict:
        return {"results": []}  # as recorded: the rerun did not resolve its document id (publish.document_id is null)

    def _knowledgebase_upload_document(self, **_) -> dict:
        self.published = True
        return {"document_key": "k", "already_uploaded": True}

    def _knowledgebase_document_status(self, **_) -> dict:
        return {"status": "completed", "document_id": None}

    def _selflearning_query_log(self, **_) -> dict:
        return {"rows": [], "has_more": False}

    def _artifact_put(self, **_) -> dict:
        return {"artifact_id": "a", "content_hash": "h"}

    def reinject(self) -> None:
        """The driver re-injected one reworded copy before the recurrence stage."""
        for i in self.reinjected:
            self.memory[i] = {"agent_id": self.night_shift, "memory": self.f["recurrence"]["notes"][i]}
        self.second_hunt = True


class RecordedV3(RecordedRun):
    """Cloud v3. A person may decide differently from the recording: code then reacts for real, but the models' answers
    were given after the recorded repair. Where the recording holds no answer the agent stays silent, which the product
    treats as unusable: the customer goes to an investigator."""
    owner, night_shift = "cs6-ops-knowledge", "cs6-shift-notes"

    def load(self, claim_id: str) -> tuple[dict, dict, list[str]]:
        from cloud_recall_v3 import CLAIMS, spec_for
        data = json.loads((ROOT / "runs" / "cloud-recall-v3.json").read_text())
        claim = next(c for c in CLAIMS if c.id == claim_id)
        spec = spec_for(SimpleNamespace(data=data), claim)
        return data["incidents"][f"cs6-{claim_id}"]["results"], spec, data["reinjected"][claim_id]

    def _decide(self, model: str, prompt: str) -> str | None:
        if self.published or not prompt.startswith("You are the ") or "write ONE search query" in prompt:
            return super()._decide(model, prompt)
        agent = next(a["id"] for a in self.spec["agents"] if prompt.startswith(f"You are the {a['role']} "))
        text = json.loads(prompt.rsplit("Case (JSON): ", 1)[1].split("\nFirst line:", 1)[0])
        return self.f["redecide"]["details"].get(f"{agent}|{self._case_id(agent, text)}", {}).get("reply", "")

    def _context_search(self, query: str, **args) -> dict:
        if self.published:
            return super()._context_search(query, **args)
        shown = self.f["redecide"]["details"].get(query)
        live = [i for i in shown["memory_ids"] if i in self.memory] if shown else []
        return {"results": {"memory": [{"id": i, "memory": self.memory[i]["memory"]} for i in live], "knowledge_base": []}}

    def _conversation_get(self, agent_id: str, **_) -> dict:
        return {"messages": [{"input": d["text"], "created_at": d["at"], "metadata": json.dumps(
            {"case": d["case"], "decision": d["verdict"], "memory_ids": d["memory_ids"], "memories": d["memories"]})}
            for d in self.f["impact"]["decisions"] if d["agent"] == agent_id]}
