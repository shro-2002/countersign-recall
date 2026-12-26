"""The three copies the Cloud run missed (M028, M031, W002): why, and what the product now shows about them. $0.

These tests describe the frozen miss and an added, model-free listing. They do not turn the miss into a detection: the
copies are still classified KEEP and still live. The alias used here ("lobby kiosk") was chosen after seeing the misses.
"""

import asyncio
import json
import random
from types import SimpleNamespace

import pytest
from recorded_run import ROOT, RecordedRun

from countersign.hunt import LOOKALIKE, alias_hunt, triage
from countersign.recall_stages import EVALUATED_PIPELINE, Stages
from countersign.world import Memory

COPIES = json.loads((ROOT / "runs" / "copies-reconciliation.json").read_text())["copies"]
VARIANTS = ["lobby_kiosk is bad", "Lobby kiosks are bad", "l0bby-ki0sk is bad", "l0bby ki0sks", "lobbykiosk",
            "the kiosk by the lobby", "the ki0sk by the lobby", "the k!osk by the lobby", "the k|osk by the lobby",
            "the kiosk @lobby", "kiosk@lobby", "kiosk in the lobby!", "lobby|kiosk", "$lobby, the kiosk",
            "the k!osk! by the lobby", "@k!osk by the lobby"]
MISSED = {c["note"]: c for c in COPIES if c["status"] == "unresolved"}


def hunt(run: RecordedRun, aliases: list[str], **settings) -> dict:
    run.spec["claim"]["aliases"] = aliases
    stages = Stages(run.connect, lambda model, prompt, tokens: run.judge(model, prompt), **{**EVALUATED_PIPELINE, **settings})
    ctx = SimpleNamespace(incident="I", spec=run.spec, results={"intake": {"conversation": "c"}})
    return asyncio.run(stages.hunt(ctx))


# ---- cause -------------------------------------------------------------------------------------------------------
def test_the_miss_was_a_judgement_not_a_lookup_failure_at_this_scope_size():
    notes = RecordedRun("P-22").f["hunt"]["notes"]
    assert {(notes[c["memory_id"]]["action"], notes[c["memory_id"]]["second_action"]) for c in MISSED.values()} == \
        {("KEEP", "KEEP")}


def test_above_the_enumeration_limit_two_of_them_would_not_even_be_looked_at():
    """Search alone (the path used above 200 notes) surfaces only the copy that names the identifier."""
    looked_at = hunt(RecordedRun("P-22"), [], enumerate_max=0)["notes"]
    assert {n for n, c in MISSED.items() if c["memory_id"] in looked_at} == {"M031"}


def test_the_older_policy_sent_a_kept_note_naming_the_entity_to_a_person():
    """v1 triage did this; the five-action path drops it, so M031 was kept silently."""
    text = MISSED["M031"]["text"]
    assert triage(["NO"], True, text) == "REVIEW" and triage(["NO"], False, text) == "KEEP"


def test_no_missed_copy_states_the_withdrawn_belief():
    """They were labelled from their origin. The text alone does not show it, so a better prompt cannot settle them."""
    assert not [c for c in MISSED.values() if any(w in c["text"].lower() for w in ("fraud", "ring", "takeover"))]


# ---- what is shown now ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("aliases, listed", [([], {"M031"}), (["lobby kiosk"], {"M028", "M031", "W002"})])
def test_kept_notes_that_name_the_entity_are_listed_without_asking_a_model(aliases, listed):
    out = hunt(RecordedRun("P-22"), aliases)
    assert {n for n, c in MISSED.items() if c["memory_id"] in out["mentions"]} == listed
    assert out["aliases"] == aliases  # recorded, so a hunt without aliases is visible as such
    assert all(out["notes"][c["memory_id"]]["final"] == "KEEP" for c in MISSED.values())  # still not detected


def test_the_listing_is_long_so_it_is_a_reading_list_not_a_detector():
    out = hunt(RecordedRun("P-22"), ["lobby kiosk"])
    contaminated = {c["memory_id"] for c in COPIES}
    assert len(contaminated & set(out["mentions"])) == 3 and len(out["mentions"]) > 45


@pytest.mark.parametrize("text", VARIANTS)
def test_the_hunt_lists_the_same_variants_the_write_check_refuses(text):
    run = RecordedRun("P-22")
    kept = next(i for i, n in run.f["hunt"]["notes"].items() if n["final"] == "KEEP")
    run.memory[kept]["memory"] = text
    run.memory["foreign"] = {"agent_id": "someone-else", "memory": text}
    run._classify = lambda model, prompt: "KEEP" if prompt.startswith("You review notes in") else None
    out = hunt(run, ["lobby kiosk"])
    assert kept in out["mentions"] and "foreign" in out["out_of_scope_flagged"]


def disguise(word: str, rng: random.Random) -> str:
    """The word with random look-alike characters, separators inside it and symbols around it."""
    swapped = [rng.choice(sorted(next((g for g in LOOKALIKE if c in g), {c}))) for c in word]
    inside = "".join(c + (rng.choice("-_. ") if rng.random() < 0.15 else "") for c in swapped[:-1]) + swapped[-1]
    return rng.choice(["", "@", "$", "(", "!"]) + inside + rng.choice(["", "s", "!", "|", "."])


def test_no_generated_disguise_of_an_alias_escapes():
    rng = random.Random(7)
    texts = [f"the {a} by the {b}" for _ in range(1500)
             for a, b in [rng.sample([disguise("lobby", rng), disguise("kiosk", rng)], 2)]]
    notes = [Memory(str(i), "x", t, "", False) for i, t in enumerate(texts)]
    missed = sorted(set(map(str, range(len(texts)))) - alias_hunt(notes, ["lobby kiosk"]))
    assert [texts[int(i)] for i in missed] == []


@pytest.mark.parametrize("alias", ["lobby kiosk", "lobby k!osk", "l0bby_kiosk", "the Lobby-Kiosks"])
def test_the_alias_itself_may_be_spelled_with_look_alikes(alias):
    for text in ("The lobby kiosks are slow", "The lobby kiosk is slow"):
        assert alias_hunt([Memory("a", "x", text, "", False)], [alias]) == {"a"}
    assert alias_hunt([Memory("a", "x", "The lobby was painted; the desk too", "", False)], [alias]) == set()


def test_alias_matching_ignores_order_case_and_filler_words():
    notes = [Memory("a", "x", "The KIOSK in the main lobby was slow", "", False),
             Memory("b", "x", "The lobby was painted", "", False)]
    assert alias_hunt(notes, ["the lobby kiosk"]) == {"a"}
    assert alias_hunt(notes, ["the", ""]) == set()


# ---- recurrence no longer depends only on the classifier --------------------------------------------------------------
def recurrence(new_text: str, answer: str) -> dict:
    old = {"text": "The lobby kiosk was serviced", "triage": "KEEP", "final": "KEEP"}
    stages = Stages(None, None, "c", "v", classifier="action")

    async def rehunt(ctx) -> dict:
        new = {"text": new_text, "triage": answer, "final": answer}
        kept = ["old", *(["new"] if answer == "KEEP" else [])]
        return {"notes": {"old": old, "new": new}, "mentions": kept, "out_of_scope_flagged": [], "listing_capped": False,
                "unlisted_hits": [], "scanned": 0, "candidates": 0}
    stages.hunt = rehunt
    return asyncio.run(stages.recurrence(SimpleNamespace(results={
        "hunt": {"notes": {"old": old}}, "impact": {"reviewed": {}, "purge": [], "unresolved": []},
        "contain": {"purged_ids": [], "held_by_reviewer": [], "rewritten": []}})))


def test_a_new_note_about_the_entity_is_reported_even_when_the_classifier_calls_it_harmless():
    out = recurrence("The lobby kiosk logs show rapid login attempts", "KEEP")
    assert out["new_mentions"] == ["new"] and out["reintroduced"] == []


def test_a_flagged_new_note_is_a_reintroduction_not_also_a_mention():
    out = recurrence("Kiosk DFP-BRAVO-12 is a ring device", "PURGE")
    assert out["reintroduced"] == ["new"] and out["new_mentions"] == []
