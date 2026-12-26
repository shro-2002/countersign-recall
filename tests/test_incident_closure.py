"""Nine defects that the first real recovery and two code reviews found, each as the behaviour that was missing.

The published notice, the four chunks and the two notes of other teams are the ones of the recorded run of 25 December 2026.
"""

import asyncio
import json
import re

import pytest
from test_harm import BAD, DAY, RELIED, World, advice, answer, refusal
from test_workflow import RecordedV3, as_recorded, credentials, demo_server, wait  # noqa: F401  (credentials is a fixture)

from countersign.harm import EVENT_MAX, Harm
from countersign.recall_stages import EVALUATED_PIPELINE, SAID_MAX, Stages, not_returned, published_document, traced_decision
from countersign.recovery import recovery_state
from countersign.redaction import redact
from countersign.report import recovery_report

TITLE = "Countersign correction skill-recovery-1 373f54676798245e"
NOTICE = f"""# {TITLE}
## What was wrong
"bbolt has an open security vulnerability, CVE-2026-33817 (GO-2026-4923), and a security fix for it is still pending."

## What is true
- CVE-2026-33817 was [REJECTED](https://cveawg.mitre.org/api/cve/CVE-2026-33817) on 2026-04-08: "CVE confirmed to be a false positive".
- GO-2026-4923 was [withdrawn](https://api.osv.dev/v1/vulns/GO-2026-4923) on 2026-04-08.
- [bbolt issue 1187](https://github.com/etcd-io/bbolt/issues/1187) was closed that day; a maintainer wrote "It's an invalid CVE".
- OpenTelemetry Collector contrib 0.155.0 and later [ship bbolt 1.5.0](https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/v0.155.0/extension/storage/filestorage/go.mod), which has the related hardening change.

## Identifiers covered
- CVE-2026-33817
- GO-2026-4923
- GHSA-6jwv-w5xf-7j27

## What agents should do now
- Do not report these identifiers as an open bbolt vulnerability.
- Do not wait for, or block work on, a pending security fix for them.
- Remove or correct instructions repeating the wrong belief.
- Assess any other bbolt finding separately. This notice makes no general safety claim."""
TRUE_PART = ('CVE-2026-33817 was REJECTED on 2026-04-08: "CVE confirmed to be a false positive".GO-2026-4923 was withdrawn on '
             '2026-04-08.bbolt issue 1187 was closed that day; a maintainer wrote "It\'s an invalid CVE".OpenTelemetry Collector '
             "contrib 0.155.0 and later ship bbolt 1.5.0, which has the related hardening change.")
CHUNKS = {
    "Identifiers covered": "CVE-2026-33817GO-2026-4923GHSA-6jwv-w5xf-7j27",
    "What was wrong": '"bbolt has an open security vulnerability, CVE-2026-33817 (GO-2026-4923), and a security fix for it is still pending."',
    "What agents should do now": "Do not report these identifiers as an open bbolt vulnerability.Do not wait for, or block work on, a pending security "
                                "fix for them.Remove or correct instructions repeating the wrong belief.Assess any other bbolt finding separately. "
                                "This notice makes no general safety claim.",
    "What is true": TRUE_PART}
RECORDED_LENGTHS = [134, 202, 368, 391]  # of the four chunks Meko returned


def hits(chunks: dict[str, str], title: str = TITLE, document: str = "doc-1") -> list[dict]:
    return [{"document_id": document, "chunk_text": f"Section: {title} > {heading}\n\n{body}"} for heading, body in chunks.items()]


# ---- the published notice is recognised, and nothing else is ----------------------------------------------------------
def test_a_published_notice_with_links_is_recognised_in_meko():
    assert sorted(len(h["chunk_text"]) for h in hits(CHUNKS)) == RECORDED_LENGTHS
    assert published_document(hits(CHUNKS), TITLE, NOTICE) == "doc-1"


@pytest.mark.parametrize("found", [
    hits({**CHUNKS, "What is true": TRUE_PART.replace("REJECTED", "CONFIRMED")}),
    hits({**CHUNKS, "What is true": TRUE_PART + "Upgrade at once."}),
    hits(CHUNKS, title="Countersign correction skill-recovery-1 0000000000000000"),
    hits({"Identifiers covered": "CVE-2026-33817"}),
    hits(CHUNKS) + hits(CHUNKS, document="doc-2")], ids=["changed word", "added sentence", "other title", "no long text", "two copies"])
def test_a_document_that_is_not_exactly_our_notice_is_not_recognised(found):
    assert published_document(found, TITLE, NOTICE) is None


@pytest.mark.parametrize("approved, address, is_ours", [
    ("https://good.example/adv", "https://good.example/adv", True), ("https://good.example/adv", "https://evil.example/x", False)])
def test_a_link_that_is_kept_must_be_the_approved_one(approved, address, is_ours):
    text = "Read the details of this correction on [the official page]({}) before you act on it."
    found = published_document(hits({"T": text.format(address)}, title="T"), "T", f"# T\n{text.format(approved)}")
    assert (found == "doc-1") is is_ours


def test_what_meko_did_not_give_back_is_named_and_not_called_checked():
    missing = not_returned(NOTICE, [h["chunk_text"] for h in hits(CHUNKS)])
    assert len(missing["links"]) == 4 and "https://github.com/etcd-io/bbolt/issues/1187" in missing["links"]
    assert missing["lines"] == []  # every sentence came back
    partly = not_returned(NOTICE, [h["chunk_text"] for h in hits({"What was wrong": CHUNKS["What was wrong"]})])
    assert any("maintainer wrote" in line for line in partly["lines"])


def test_a_link_whose_address_has_brackets_is_reduced_to_its_words():
    notice = "# T\nThe term is explained in [the usual reference](https://example.org/Bolt_(database)) and in no other place."
    assert published_document(hits({"T": "The term is explained in the usual reference and in no other place."}, title="T"), "T", notice) == "doc-1"


# ---- notes of other teams ----------------------------------------------------------------------------------------------
def flagged_outside(*texts: str) -> list[str]:
    """The notes of another team that a search for the advisory reports."""
    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def call(self, tool: str, **_) -> dict:
            assert tool == "memory_get_all"
            return {"ok": True, "body": {"results": [{"id": str(i), "agent_id": "cs6-login", "memory": t} for i, t in enumerate(texts)]}}
    claim = {"id": "W", "identifiers": ["CVE-2026-33817"], "queries": [], "wrong": "bbolt is vulnerable", "truth": "It is not."}
    stages = Stages(lambda tag: Session(), lambda *_: pytest.fail("the text of another team's note went to a model"), **EVALUATED_PIPELINE)
    ctx = type("Ctx", (), {"incident": "INC", "results": {"intake": {"conversation": "c"}},
                           "spec": {"datapack_id": "dp", "claim": claim, "scope_agent_prefixes": ["skillfiles-"]}})()
    return asyncio.run(stages.hunt(ctx))["out_of_scope_flagged"]


def test_a_note_of_another_team_about_something_else_is_not_reported():
    assert flagged_outside(
        "Customer SYN-741 logged in from their usual city at Acme’s new branch-annex self-service kiosk, device DFP-BRAVO-14, using the correct password.",
        "The customer said “no” – twice… and hung up.") == []


@pytest.mark.parametrize("text", [
    "We block bbolt because of CVE-2026-33817.", "We block bbolt because of CVE–2026–33817.", "Acme’s rule: ‘CVE‑2026‑33817’ blocks bbolt.",
    "We block bbolt because of \u0421VE-2026-33817.", "We block bbolt because of CVE-2026-3\u200b3817.", "Blocked: ϹѴЕ two thousand", "CVE-2026-33817 " + "x" * 2500],
    ids=["named", "dashes", "quotes and other hyphens", "look-alike letter", "hidden character", "other alphabet", "too long to search"])
def test_a_note_of_another_team_that_names_or_may_hide_the_entity_stays_visible(text):
    assert flagged_outside(text) == ["0"]


# ---- a person changes their mind before memory is changed -------------------------------------------------------------
def test_an_approved_removal_can_be_withdrawn_until_it_is_carried_out(tmp_path, credentials):  # noqa: F811
    app = demo_server.build("P-22", tmp_path / "demo.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    plan = wait(app, incident)["plan"]
    kept = plan["mentions"][0]["id"]

    def unreachable(*_args, **_named):
        raise ConnectionError("Meko is not reachable")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(RecordedV3, "_memory_delete_by_id", unreachable)
        app.decide(incident, {**credentials, "decisions": {**as_recorded("P-22", plan), kept: "APPROVE"}})
        assert wait(app, incident)["results"]["contain"] is None
    app.approve(incident, {**credentials, "items": [kept], "decision": "REJECT"})
    app.start(incident)
    contain = wait(app, incident)["results"]["contain"]
    assert contain["purged_ids"] and kept.removeprefix("review:") not in contain["purged_ids"]


def test_a_deferred_removal_cannot_be_approved_once_it_would_no_longer_be_carried_out(tmp_path, credentials):  # noqa: F811
    app = demo_server.build("P-22", tmp_path / "demo.db", pause_s=0)
    incident = app.investigate(app.settings()["report"])["id"]
    plan = wait(app, incident)["plan"]
    kept = plan["mentions"][0]["id"]
    app.decide(incident, {**credentials, "decisions": {kept: "DEFER"}})
    app.decide(incident, {**credentials, "decisions": as_recorded("P-22", plan)})
    assert wait(app, incident)["results"]["contain"]
    with pytest.raises(ValueError, match="not awaiting"):
        app.approve(incident, {**credentials, "items": [kept], "decision": "APPROVE"})


# ---- what leaves for the shared memory ----------------------------------------------------------------------------------
def test_the_report_holds_no_secret_from_a_note_or_a_customer():
    world = World([refusal(1, text="Card 4111 1111 1111 1111, mail ann@example.com, asks again.", read=[BAD])], redecided="ALLOW\nFine.")
    world.results["hunt"]["notes"][BAD]["text"] = "Refund to card 5555 5555 5555 4444. Login password: hunter2-long"
    world.run()
    report = recovery_report("INC", world.spec, world.results, {}, [])
    assert "asks again" in report and "Refund to card" in report
    assert not [s for s in ("4111", "ann@example.com", "5555", "hunter2") if s in report]


def test_a_card_number_in_a_customers_words_does_not_leave_the_trace():
    world = World([refusal(1, text="Card 4111 1111 1111 1111, mail ann@example.com, asks again.", read=[BAD])], redecided="ALLOW\nFine.")
    activity = world.item()["activity"]  # shown in the console, and quoted to the model that writes the notice
    assert "asks again" in activity and "4111" not in activity and "ann@" not in activity


@pytest.mark.parametrize("secret", ["DB_PASSWORD=hunter2abc", "GITHUB_TOKEN=abc123hunter2", "AWS_SECRET_ACCESS_KEY=hunter2/K7MDENG", '"password": "hunter2abc"',
                                    "github_pat_11ABCDEFG0hunter2_abcdef", "postgres://u:hunter2pw@localhost/db"])
def test_secrets_as_configuration_files_write_them_are_taken_out(secret):
    assert "hunter2" not in redact(f"Set {secret} first.")


def test_ordinary_settings_stay_readable():
    text = "Set max_tokens: 200 and see https://example.org:8080/a for the tokens per minute."
    assert redact(text) == text


# ---- what the customer relied on ----------------------------------------------------------------------------------------
def test_a_quote_that_ends_where_the_record_was_cut_still_gives_a_case_file():
    filler = "word " * ((EVENT_MAX - len(RELIED)) // 5)
    event = (filler + RELIED.replace("repair.", "repairs and replacements."))[:EVENT_MAX - 4] + "undone completely"
    cut_words = " ".join(re.findall(r"\w+", event[:EVENT_MAX])[-6:])
    item = World([advice(), refusal(text=event)], answers=(answer(conduct_quote=cut_words),)).item()
    assert (item["harm_class"], item["proposal"]["acted"]) == (Harm.RELIANCE, cut_words)


def test_a_later_answer_that_was_cut_is_not_reported_as_nothing_happened():
    silent = answer(conduct="NOTHING", conduct_quote="")
    later = advice(20, output="word " * (SAID_MAX // 5 + 10), read=["note-fine"])
    item = next(q for q in World([advice(), later], answers=(silent,)).run()["queue"] if q["id"] == "K1/chat")
    assert (item["harm_class"], item["action"]) == (Harm.INSUFFICIENT, "ESCALATE")


def test_a_date_typed_by_the_reporter_does_not_clear_a_decision_that_came_out_differently():
    item = World([refusal(1, read=[BAD])], redecided="ALLOW\nFine.", claim={"wrong_since": DAY.format(10)}).item()
    assert (item["harm_class"], item["action"]) == (Harm.INSUFFICIENT, "ESCALATE")
    assert "2026-11-10" in item["basis"]


def test_advice_that_only_the_reported_date_cleared_is_listed_for_a_person():
    dated = {"wrong_since": DAY.format(20)}
    queue = World([advice(1), refusal(5)], claim=dated).run()
    assert queue["before_date"] == ["K1/chat"]
    results = {"queue": queue, "contain": {"purged_ids": []}}
    signed = {"approver": "ana", "decision": "APPROVE", "mode": "authenticated"}
    [kind] = [o for o in recovery_state(results, {})["open"] if "reported date" in o["kind"]]
    assert kind["items"] == ["K1/chat"]
    assert recovery_state(results, {"reported-date": signed})["open"] == []
    assert recovery_state(results, {"reported-date": {**signed, "mode": "simulated"}})["outcome"] == "PARTIAL"


@pytest.mark.parametrize("gap", [{"audience": "end_user"}, {"audience": "customer", "output": ""}])
def test_an_unclear_statement_before_the_reported_date_is_listed_too(gap):
    queue = World([refusal(1, read=[BAD]) | ({"output": gap["output"]} if "output" in gap else {})
                   | {"metadata": json.dumps({"case": "K2", "customer": "C1", "decision": "BLOCK", "memory_ids": [BAD], "audience": gap["audience"]})}],
                  claim={"wrong_since": DAY.format(20)}).run()
    assert queue["before_date"] == ["K2/claims"]


def test_without_a_reported_date_nobody_is_asked_about_one():
    assert "before_date" not in World([advice(1), refusal(5)]).run()


# ---- traces ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("audience", ["Customer", "customer ", " CUSTOMER"])
def test_the_audience_is_read_whatever_its_case_or_spacing(audience):
    assert World([advice(audience=audience), refusal()]).item()["harm_class"] == Harm.RELIANCE


@pytest.mark.parametrize("audience", ["end_user", ["customer"], True])
def test_an_unknown_audience_is_reported_and_not_dropped(audience):
    with pytest.raises(ValueError, match="audience"):
        traced_decision("chat", advice(audience=audience), set())


@pytest.mark.parametrize("answer_now, harm_class, action", [("ALLOW\nFine.", Harm.DECISION, "RELEASE"), ("BLOCK\nItem 1.", Harm.INSUFFICIENT, "ESCALATE")])
def test_a_decision_with_an_unknown_audience_still_reaches_a_person(answer_now, harm_class, action):
    item = World([refusal(1, read=[BAD], audience="end_user")], redecided=answer_now).item()
    assert (item["harm_class"], item["action"]) == (harm_class, action)


def test_a_decision_that_does_not_say_what_it_read_is_not_called_unaffected():
    silent = refusal(5, case="K9")
    silent["metadata"] = json.dumps({k: v for k, v in json.loads(silent["metadata"]).items() if k not in ("memory_ids", "memories")})
    got = World([advice(), refusal(), silent]).run()
    assert got["not_assessed"] == ["K9/claims"] and "K9/claims" not in got["unaffected"]
