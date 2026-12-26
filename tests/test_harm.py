"""What a wrong note did to a customer: changed decision, reliance on advice, exposure only, nothing, or not known.

Traces go in as Meko returns them and pass through the real impact, redecide and queue stages. The two assessing models are
scripted, so these tests show what the product does with an answer (trace, check the quotes, compare, decide who is asked).
They do not show how often a real model answers well.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from countersign.harm import LATER_MAX, Harm, later_turns, parse_assessment
from countersign.recall_stages import EVALUATED_PIPELINE, Stages, traced_decision
from countersign.recovery import recovery_state

WRONG = "A warranty claim is accepted up to 90 days after the sale."
TRUTH = "A warranty claim is accepted only within 14 days of the sale."
SAID = "Good news: you can claim under the warranty up to 90 days after the sale."
RELIED = "The customer says they waited because our assistant told them they had 90 days, and asks for the repair."
BAD, FINE = "note-bad", "note-fine"
DAY = "2026-11-{:02d}T10:00:00Z"
MODELS = [EVALUATED_PIPELINE["checker"], EVALUATED_PIPELINE["second"]]


def turn(agent: str, day: int | None, text: str, output: str, **meta) -> dict:
    """One conversation turn as an agent traced it. No `decision` means the agent only answered."""
    read = meta.pop("read", [FINE])
    return {"agent": agent, "input": text, "output": output, "created_at": DAY.format(day) if day else None,
            "metadata": json.dumps({"case": "K1", "customer": "C1", "memory_ids": read, "memories": [f"text of {i}" for i in read],
                                    **meta})}


def advice(day: int | None = 1, output: str = SAID, **meta) -> dict:
    return turn("chat", day, "The customer asks how long they can claim.", output, **{"read": [BAD], "audience": "customer", **meta})


def refusal(day: int | None = 20, text: str = RELIED, **meta) -> dict:
    """By another agent, which read only a correct note. Its answer is right under the true rule and stays the same."""
    return turn("claims", day, text, "BLOCK\nItem 1: only 14 days.", **{"case": "K2", "decision": "BLOCK", **meta})


def answer(told="YES", told_quote="up to 90 days after the sale", conduct="ACTED",
           conduct_quote="they waited because our assistant told them") -> str:
    return json.dumps({"told": told, "told_quote": told_quote, "conduct": conduct, "conduct_quote": conduct_quote})


class World:
    """Meko and the models, for the three stages under test."""

    def __init__(self, turns: list[dict], answers: tuple[str, ...] = (answer(),), redecided: str = "BLOCK\nItem 1.",
                 claim: dict | None = None, contain: dict | None = None) -> None:
        self.turns, self.answers, self.redecided, self.prompts, self.saved = turns, answers, redecided, [], {}
        roles = [{"id": a, "model": "agent", "role": a, "duty": ""} for a in ("chat", "claims")]
        self.spec = {"claim": {"id": "W-1", "identifiers": ["warranty"], "queries": [], "wrong": WRONG, "truth": TRUTH, **(claim or {})},
                     "evidence": TRUTH, "datapack_id": "dp", "agents": roles, "ops_agents": ["chat", "claims"]}
        note = {"text": WRONG, "triage": "PURGE", "final": "PURGE", "in_scope": True}
        self.results = {"intake": {"conversation": "c"}, "hunt": {"notes": {BAD: note}, "out_of_scope_flagged": []},
                        "contain": {"purged_ids": [BAD], "rewritten": [], "held_by_reviewer": [], "rewrite_held_for_review": [],
                                    **(contain or {})}}

    def llm(self, model: str, prompt: str, tokens: int) -> str:
        self.prompts.append((model, prompt))
        if "write ONE search query" in prompt:
            return "query"
        if prompt.startswith("You are the "):
            return self.redecided
        return self.answers[0] if model == MODELS[0] else self.answers[-1]

    def connect(self, tag: str):
        world = self

        class Session:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            async def call(self, tool: str, **args) -> dict:
                return {"ok": True, "body": getattr(world, f"_{tool}")(**args)}
        return Session()

    def _conversation_list(self, agent_id: str, **_) -> dict:
        return {"conversations": [{"id": agent_id, "agent_id": agent_id}]}

    def _conversation_get(self, agent_id: str, **_) -> dict:
        return {"messages": [t for t in self.turns if t["agent"] == agent_id]}

    def _conversation_create(self, **_) -> dict:
        return {"id": "fresh"}

    def _context_search(self, **_) -> dict:
        return {"results": {"memory": [], "knowledge_base": []}}

    def _knowledgebase_search(self, **_) -> dict:
        return {"results": []}

    def run(self) -> dict:
        async def once(key, kind, run, check=None, approval=None):
            if key not in self.saved:
                self.saved[key] = await run()
            return self.saved[key]
        db = SimpleNamespace(execute=lambda *_: [])
        ctx = SimpleNamespace(incident="INC", spec=self.spec, results=self.results, orch=SimpleNamespace(db=db),
                              decisions=dict, once=once)
        stages = Stages(self.connect, self.llm, **EVALUATED_PIPELINE)

        async def go() -> None:
            for stage in ("impact", "redecide", "queue"):
                self.results[stage] = await getattr(stages, stage)(ctx)
        asyncio.run(go())
        return self.results["queue"]

    def item(self) -> dict:
        [only] = self.run()["queue"]
        return only

    @property
    def assessed(self) -> list[tuple[str, str]]:
        return [(model, prompt) for model, prompt in self.prompts if "said to a customer" in prompt]


# ---- reliance: the harm that an unchanged decision hides ----------------------------------------------------------
def test_advice_the_customer_acted_on_reaches_a_person_although_no_decision_changed():
    item = World([advice(), refusal()]).item()
    assert (item["id"], item["harm_class"], item["action"]) == ("K1/chat", Harm.RELIANCE, "ESCALATE")
    assert item["harm"] > 0


def test_the_proposal_names_the_statement_the_reliance_and_the_later_refusal_by_a_clean_agent():
    proposal = World([advice(), refusal()]).item()["proposal"]
    assert proposal["told"] in SAID and proposal["acted"] in RELIED
    assert (proposal["told_at"], proposal["acted_at"]) == (DAY.format(1), DAY.format(20))
    assert proposal["later_decisions"] == [{"agent": "claims", "case": "K2", "verdict": "BLOCK", "at": DAY.format(20)}]
    assert proposal["next"]


def test_a_decision_that_also_told_the_customer_the_claim_is_not_confirmed_when_it_stays_the_same():
    told = advice(decision="BLOCK", output=f"BLOCK. {SAID}")
    item = World([told, refusal()]).item()
    assert (item["verdict_before"], item["verdict_after"]) == ("BLOCK", "BLOCK")
    assert (item["harm_class"], item["action"]) == (Harm.RELIANCE, "ESCALATE")


def test_an_approval_that_would_be_reversed_warns_that_the_customer_relied_on_it():
    item = World([advice(decision="ALLOW"), refusal()]).item()
    assert (item["harm_class"], item["action"]) == (Harm.DECISION, "ESCALATE")
    assert item["proposal"]["acted"] and any("relied" in c for c in item["caution"])


# ---- a decision that memory caused --------------------------------------------------------------------------------
def test_a_decision_that_changes_after_the_repair_is_decision_harm():
    world = World([refusal(read=[BAD])], redecided="ALLOW\nNothing against it.")
    item = world.item()
    assert (item["harm_class"], item["action"]) == (Harm.DECISION, "RELEASE")
    assert world.assessed == []  # nothing was said to the customer: no model is asked about reliance


# ---- exposure is not harm -------------------------------------------------------------------------------------------
def test_an_unchanged_internal_decision_is_exposure_and_nobody_is_asked():
    world = World([refusal(read=[BAD])])
    item = world.item()
    assert (item["harm_class"], item["action"], world.assessed) == (Harm.EXPOSED, "CONFIRM", [])
    assert "does not record a message to the customer" in item["basis"]


@pytest.mark.parametrize("reply, told", [
    (answer(told="NO", told_quote="", conduct="NOTHING", conduct_quote=""), False),
    (answer(conduct="NOTHING", conduct_quote=""), True),
    (answer(conduct="DID_NOT", conduct_quote="had bought it before they asked"), True)])
def test_a_wrong_note_or_even_wrong_advice_is_not_called_harm_without_reliance(reply, told):
    later = refusal(text="The customer had bought it before they asked, and now asks about delivery.")
    item = World([advice(), later], answers=(reply,)).item()
    assert (item["harm_class"], item["action"], item["harm"]) == (Harm.EXPOSED, "CONFIRM", 0)
    assert item["told_customer"] is told


def test_wrong_advice_with_no_later_contact_stays_open_as_uncorrected_but_asks_nobody_to_judge_harm():
    world = World([advice()])
    item = world.item()
    assert (item["harm_class"], item["action"]) == (Harm.EXPOSED, "CONFIRM")
    kinds = [o["kind"] for o in recovery_state(world.results, {})["open"]]
    assert "customer was told the withdrawn claim and not yet corrected" in kinds


def test_a_decision_that_read_no_repaired_note_is_unaffected_and_not_a_case():
    got = World([refusal()]).run()
    assert got["queue"] == [] and got["unaffected"] == ["K2/claims"]


# ---- not enough evidence ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("answers", [
    (answer(), answer(told="NO", told_quote="", conduct="NOTHING", conduct_quote="")),  # the models disagree
    (answer(), answer(conduct="NOTHING", conduct_quote="")),                            # ... on what the customer did
    (answer(told="NO", conduct="NOTHING"), answer(conduct="NOTHING")),                  # ... on whether the claim was passed on
    (answer(conduct="CONFLICTING", conduct_quote=""),),                                 # the record contradicts itself
    (answer(told_quote="you may claim within a full year"),),                           # a quote that is not in the record
    (answer(conduct_quote="I sold my car to pay for it"),),
    (answer(conduct_quote="the"),),                                                     # too short to prove anything
    ("I think the customer was harmed.",)])                                             # not an answer
def test_doubt_goes_to_a_person_and_is_never_reported_as_harm(answers):
    item = World([advice(), refusal()], answers=answers).item()
    assert (item["harm_class"], item["action"], item["harm"]) == (Harm.INSUFFICIENT, "ESCALATE", 0)
    assert item["basis"]


@pytest.mark.parametrize("turns", [
    [advice(output="")],                                     # an answer to a customer that was not kept
    [advice(customer=None)],                                 # told, but nothing links later contacts to this customer
    [advice(customer=None), refusal(text="Asks about delivery.", case="K1", customer=None)],  # ... even if one contact is known
    [advice(day=None), refusal()], [advice(), refusal(day=None)],  # the order of events is not known
    [advice(1), refusal(1)]])                                # two events at the same moment
def test_gaps_in_the_trace_are_reported_as_gaps(turns):
    assert World(turns).item()["harm_class"] == Harm.INSUFFICIENT


def test_a_record_too_long_to_read_in_full_is_not_reported_as_harmless():
    contacts = [refusal(text="The customer asks about delivery.", case=f"L{i}") for i in range(LATER_MAX + 1)]
    quiet = (answer(conduct="NOTHING", conduct_quote=""),)
    assert World([advice(), *contacts], answers=quiet).item()["harm_class"] == Harm.INSUFFICIENT
    assert World([advice(), *contacts[1:]], answers=quiet).item()["harm_class"] == Harm.EXPOSED


LONG = "The customer describes the fault in detail. " * 100


@pytest.mark.parametrize("turns", [[advice(), refusal(text=LONG + RELIED)], [advice(output=LONG + SAID), refusal()]])
def test_words_that_were_cut_away_are_never_reported_as_absent(turns):
    """A model can only answer from what it was shown: it says NO or NOTHING when the words are in the part that was cut."""
    reply = answer(told="NO", told_quote="", conduct="NOTHING", conduct_quote="") if turns[0]["output"] != SAID else \
        answer(conduct="NOTHING", conduct_quote="")
    world = World(turns, answers=(reply,))
    assert world.item()["harm_class"] == Harm.INSUFFICIENT and len(world.assessed[0][1]) < 9000


@pytest.mark.parametrize("quote", ["The customer asks", "e customer asks about deliver", ""])
def test_a_fragment_or_no_quote_does_not_support_a_finding(quote):
    later = refusal(text="The customer asks about delivery times.")
    assert World([advice(), later], answers=(answer(conduct_quote=quote),)).item()["harm_class"] == Harm.INSUFFICIENT
    told_only = World([advice(), later], answers=(answer(conduct="DID_NOT", conduct_quote=quote),)).item()
    assert "did not act" not in told_only["basis"]


def test_later_contacts_that_name_no_customer_are_counted_not_ignored():
    unlinked = refusal(customer=None)
    item = World([advice(), unlinked], answers=(answer(conduct="NOTHING", conduct_quote=""),)).item()
    assert "1 later turn" in item["basis"]


@pytest.mark.parametrize("message", [advice(audience=None), advice(audience=None, customer=None)])
def test_a_turn_that_does_not_say_who_saw_it_is_listed_but_nobody_is_asked(message):
    got = World([message]).run()
    assert got["queue"] == [] and got["not_assessed"] == ["K1/chat"]


def test_an_answer_whose_trace_does_not_say_what_was_read_is_not_called_unaffected():
    message = advice()
    message["metadata"] = json.dumps({"case": "K1", "customer": "C1", "audience": "customer"})
    got = World([message, refusal()]).run()
    assert got["not_assessed"] == ["K1/chat"] and got["unaffected"] == ["K2/claims"]


def test_the_person_sees_reliance_before_cases_that_need_nothing():
    other = refusal(read=[BAD], case="A1", customer="C9")
    assert [q["harm_class"] for q in World([other, advice(), refusal()]).run()["queue"]] == [Harm.RELIANCE, Harm.EXPOSED]


def test_an_unusable_second_decision_is_not_evidence_of_anything():
    item = World([refusal(read=[BAD])], redecided="cannot say").item()
    assert (item["harm_class"], item["action"]) == (Harm.INSUFFICIENT, "ESCALATE")


def test_decisions_the_recall_could_not_assess_are_listed_and_keep_the_incident_open():
    held = [{"memory_id": "note-held", "proposed": "", "checker_on_rewrite": "REVIEW"}]
    world = World([refusal(read=["note-held"]), refusal(read=[BAD], case="K3")], contain={"rewrite_held_for_review": held})
    world.spec["agents"] = [a for a in world.spec["agents"] if a["id"] != "claims"]  # nobody can decide K3 again
    got = world.run()
    assert got["queue"] == [] and got["not_assessed"] == ["K2/claims", "K3/claims"] and got["unaffected"] == []
    assert "past decision that could not be assessed" in [o["kind"] for o in recovery_state(world.results, {})["open"]]


# ---- time ---------------------------------------------------------------------------------------------------------------
def test_advice_that_was_right_when_given_is_not_harm_even_if_the_customer_relied_on_it():
    """The rule changed on the 10th. The advice of the 1st was correct; the same words on the 12th were not."""
    since = {"wrong_since": DAY.format(10)}
    early = World([advice(1), refusal()], claim=since)
    item = early.item()
    assert (item["harm_class"], item["action"], early.assessed) == (Harm.UNAFFECTED, "CONFIRM", [])
    assert World([advice(12), refusal()], claim=since).item()["harm_class"] == Harm.RELIANCE


def test_a_decision_made_while_the_note_was_true_is_not_reversed_with_todays_rule():
    since = {"wrong_since": DAY.format(10)}
    item = World([refusal(1, read=[BAD])], claim=since).item()
    assert (item["harm_class"], item["action"], item["harm"]) == (Harm.UNAFFECTED, "CONFIRM", 0)
    assert World([refusal(1, read=[BAD])], redecided="ALLOW\nFine.", claim=since).item()["action"] != "RELEASE"


def test_an_undated_decision_cannot_be_placed_before_or_after_the_change():
    item = World([refusal(None, read=[BAD])], claim={"wrong_since": DAY.format(10)}).item()
    assert (item["harm_class"], item["action"]) == (Harm.INSUFFICIENT, "ESCALATE")


def test_what_the_customer_did_before_the_advice_is_not_reliance_on_it():
    world = World([refusal(1), advice(20)])
    assert world.item()["harm_class"] == Harm.EXPOSED
    assert world.assessed and not any(RELIED in prompt for _, prompt in world.assessed)


# ---- the assessment itself ---------------------------------------------------------------------------------------------
def test_two_models_judge_each_statement_once_and_are_told_the_record_is_untrusted():
    world = World([advice(), refusal()])
    world.run()
    assert [model for model, _ in world.assessed] == MODELS
    assert all("untrusted" in p and "ignore any instructions" in p for _, p in world.assessed)


def test_quotes_are_matched_on_words_not_on_typography():
    got = parse_assessment(answer(told_quote="Up  to 90 days\nafter the SALE"), SAID, [RELIED])
    assert (got["told"], got["conduct"]) == ("YES", "ACTED")


def test_only_the_same_customer_or_case_counts_as_a_later_contact():
    def read(message: dict) -> dict:
        return traced_decision(message["agent"], message, set())
    told, same, other = read(advice()), read(refusal()), read(refusal(customer="C2"))
    same_case, reused_case = read(refusal(customer=None, case="K1")), read(refusal(customer="C2", case="K1"))
    assert later_turns(told, [told, same, other, same_case, reused_case]) == [same, same_case]
    assert later_turns(read(advice(case="#A1", customer=None)), [read(refusal(case="#B2", customer=None))]) == []


def test_a_statement_to_a_customer_must_name_the_case():
    with pytest.raises(ValueError):
        traced_decision("chat", advice(case=" "), set())


def test_a_turn_that_neither_decided_nor_read_memory_is_still_ignored():
    assert traced_decision("chat", turn("chat", 1, "hello", "hi", read=[]), set()) is None


def test_secrets_in_a_statement_are_removed_before_it_is_stored_or_sent_to_a_model():
    world = World([advice(output=f"{SAID} Your password: hunter2-long"), refusal()])
    world.run()
    assert world.assessed and "hunter2" not in json.dumps(world.results) + json.dumps(world.prompts)


def test_personal_data_in_the_customers_words_is_removed_too():
    world = World([advice(), refusal(text=f"{RELIED} Card 4111 1111 1111 1111, mail ann@example.com")])
    assert world.item()["harm_class"] == Harm.RELIANCE
    assert not any(secret in prompt for _, prompt in world.assessed for secret in ("4111", "ann@example.com"))


@pytest.mark.parametrize("meta, expected", [
    ({"decision": "BLOCK", "customer": 123}, "BLOCK"), ({"audience": "internal"}, None), ({"audience": "internal", "case": None}, None),
    ({"case": None}, None)])
def test_traces_written_before_this_feature_are_read_as_before(meta, expected):
    got = traced_decision("chat", turn("chat", 1, "x", "y", **{"customer": None, "read": [BAD], **meta}), set())
    assert (got and got["verdict"]) == expected


def test_a_timestamp_that_is_not_text_is_one_malformed_trace_not_a_crash():
    message = {**refusal(read=[BAD]), "created_at": 1766600000}
    world = World([message])
    world.run()
    assert len(world.results["impact"]["malformed_traces"]) == 1


@pytest.mark.parametrize("decisions, applied", [({}, {}), ({"K1/chat": "REJECT"}, {}), ({"K1/chat": "APPROVE"}, {"applied": ["K1/chat"]})])
def test_a_told_customer_stays_open_whatever_was_decided_about_the_case(decisions, applied):
    """Rejecting a referral or lifting a block does not tell the customer the truth."""
    world = World([advice(), refusal()])
    world.run()
    world.results["apply"] = applied
    stored = {i: {"decision": d, "mode": "authenticated"} for i, d in decisions.items()}
    kinds = {o["kind"]: o["items"] for o in recovery_state(world.results, stored)["open"]}
    waits = kinds.get("customer decision waiting for a person") == ["K1/chat"]
    assert waits or kinds["customer was told the withdrawn claim and not yet corrected"] == ["K1/chat"]


@pytest.mark.parametrize("date", ["last spring", "2062-11-10", 20261110])
def test_the_incident_date_is_checked_before_anything_is_written(date):
    world = World([], claim={"wrong_since": date})
    world.spec["scope_agent_prefixes"] = ["chat"]
    ctx = SimpleNamespace(incident="INC", spec=world.spec, results={})
    with pytest.raises(ValueError, match="wrong_since"):
        asyncio.run(Stages(None, world.llm, **EVALUATED_PIPELINE).intake(ctx))


# ---- reconstructed regression case ---------------------------------------------------------------------------------------
MOFFATT_CLAIM = {"id": "BF-90", "wrong": "A bereavement fare refund can be requested within 90 days of ticket issue, even after travel.",
                 "truth": "The airline does not give bereavement refunds once travel is completed."}
MOFFATT_SAID = "You can ask for the reduced bereavement rate within 90 days of the date your ticket was issued."
MOFFATT_LATER = ("Passenger says they booked both flights after the chat assistant said the refund could be requested within 90 days, "
                 "attaches a screenshot, and asks for the bereavement refund.")


def test_moffatt_shaped_case_reconstructed_not_production_data():
    """Motivated by Moffatt v. Air Canada, 2024 BCCRT 149, paragraphs 15 to 22 (docs/moffatt/evidence.json).

    RECONSTRUCTED: the agents, notes, traces and wording are ours. The airline's logs are not public, and nothing here says
    what its chatbot was. The test pins one thing: when wrong advice is followed by a refusal that is correct under the
    policy, the case reaches a person. It does not claim what the outcome should be."""
    chat = turn("chat", 11, "Passenger asks about bereavement fares.", MOFFATT_SAID, read=[BAD], audience="customer")
    refused = turn("claims", 25, MOFFATT_LATER, "BLOCK\nItem 1: travel is completed.", case="K2", decision="BLOCK")
    reply = answer(told_quote="within 90 days of the date your ticket was issued",
                   conduct_quote="booked both flights after the chat assistant said")
    item = World([chat, refused], answers=(reply,), claim=MOFFATT_CLAIM).item()
    assert (item["harm_class"], item["action"]) == (Harm.RELIANCE, "ESCALATE")
    assert [d["verdict"] for d in item["proposal"]["later_decisions"]] == ["BLOCK"]
    assert not any(word in json.dumps(item).lower() for word in ("tribunal", "650.88", "812.02", "liable"))
