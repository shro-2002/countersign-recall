# Judge quick start

## 2 minutes, nothing to install

Open **[shro-2002.github.io/countersign-recall](https://shro-2002.github.io/countersign-recall/)**. It needs no sign-in. The same file is in the repository: `dashboard/public/index.html`.

**The first panel answers the question of Challenge 07 for one real answer: why did the agent say that?** It shows what we asked, what it answered, its reason from Meko's trace, what is true, who approved the repair, and what agents say now. The page replays recorded runs; it is not a production service.

Press **Start the 2-minute walkthrough**: six steps follow one real decision from the wrong answer to the approved repair, and a map shows which part of the system did what. Press **Next step →** to move on; nothing moves by itself. At the end, **Inspect the evidence →** opens the record of this decision, and **Evidence tour** shows the records behind it in four stops: the answer, the change and its approval, fresh agents before and after, and a record that shows when somebody edits it. The walkthrough is about 460 words, two minutes at 230 words a minute (we have not timed readers); the evidence tour takes about two more.

Prefer to watch? [Demo film, 4:49](https://youtu.be/v3hfkzR-OqY). Prefer to read? [Ten slides](Countersign_Recall_Pitch_Deck.pdf).

Then, on your own:

| Question | Where |
|---|---|
| The agent's own words, before and after | **Audit and evidence**, *Incident 1*, first box |
| What did the note say at that moment, and who allowed the change? | Same page, *One answer, explained from two systems* |
| What went wrong in the second incident? | **Audit and evidence**, *Incident 2* |
| What does a false note do to people? (invented bank) | **Investigation**, press an agent, then a customer |
| Is posting a correction enough? | **Overview**, *Honest customers wrongly blocked*; method under **Monitoring** |
| What did each part of the system do, and where does it stop? | Press a part of the map on the **Overview**, or **Audit and evidence**, *Architecture* |

## 5 minutes: do a recovery yourself

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. No keys and no cost. The network is needed once, when `uv` downloads the packages.

```bash
uv run python scripts/demo_server.py
```

It prints an address and a token. Report the incident, press **Start investigation**, decide the unclear notes and the customer cases, and download the
report. Stop the server with Ctrl+C in the middle, start it again and press **Resume**: nothing is done twice.

This is the real application, ledger and approval check. Meko and the models are stand-ins that repeat the answers of the recorded Cloud run. If you
decide differently from the recording, the safety checks react for real, but recorded answers cannot change.

Three of the seven notes to decide are about a kiosk, not the payroll company. Both models would keep them; they are on the list because a safety rule sends notes with unusual characters or commands to a person.
Choose *Keep it*.

The demonstration ends as *Partially recovered* and says what is open. "Confirm 1 correction in Meko" is a fault of the recorded run that we have since fixed; the
stand-in still repeats what Meko answered then.

## 1 minute: do the approvals fit the files?

```bash
uv run python scripts/reconcile_approvals.py
```

It takes the original public files, puts in the texts that were approved, and compares the result with the files the runs left behind. [What it checks](../approval-record.md)

## 1 minute: replay the real incident

```bash
uv run python scripts/replay_skill_recovery.py
```

Ten steps, from one report to an audit record, on the real files and the recorded answers. It ends as *partially recovered*, because a script repeats the approval and a script is not a person.

To see how such a recall starts today, from the advisory's number, with the saved public records and a folder that holds the files as they were:

```bash
git init -q state/skills && cp data/skill-recovery/files/*.md state/skills/ && git -C state/skills add -A
```

```bash
uv run python scripts/recall_advisory.py start CVE-2026-33817 --name try-it --repo state/skills --records data/skill-recovery/records --out state/try-it
```

Or give it a git repository of your own with `--repo`.

It changes nothing and sends nothing to Meko or a model.

## 2 minutes: read what the agents and Meko said in the live run

| Question | Where |
|---|---|
| All eight answers with reasons, search steps and evidence ids | [`runs/live-recall-2.json`](../../runs/live-recall-2.json), `trace_as_meko_returned_it` |
| The recovery report that was stored in Meko | [live-run-report.md](../live-run-report.md) |
| What was fixed before the run, and what the result does not show | [live-run-protocol.md](../live-run-protocol.md) |
| Compared with doing it by hand, with a plain correction and with other products | [Three ways](../results-in-full.md#first-run-25-december-2026-the-same-job-done-three-ways), [alternatives](../competitive-differentiation.md), [when it is not worth it](../first-buyer.md) |

## 5 minutes: check the numbers

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. No keys.

```bash
uv sync
uv run pytest -q
uv run python scripts/validate_claims.py
```

The last command recomputes the 22 registered public claims from the raw run files.

## With YugabyteDB

Needs Docker with about 4 GB of memory.

```bash
docker compose --profile postgres up -d --wait
uv run pytest tests/test_ledger.py tests/test_schema_setup.py -q
```

This runs approvals, rejections, the audit chain and point-in-time queries on SQLite, YugabyteDB and PostgreSQL 16, and an interrupted first start on the two servers. The skipped tests
are the SQLite versions of checks that only a server can make.

## Not tested

No independent usability test with people has been done. That two minutes are enough is counted from the number of words, not measured with a visitor.

## What the labels mean

| Label | Meaning |
|---|---|
| Recorded run | Ran live on Meko Cloud; the page shows the saved results and connects to nothing |
| Practice | Your own decisions. They stay in your browser |
| A script (simulated) | A script approved this, not a person |
| Demonstration | The real application on recorded answers. Your decisions are real and stored on your computer |
| Live incident | Only in the protected live app: the server checks your token |

Customers, cases and notes of the bank are made up. The withdrawn advisory with its four public files is real, and so are the Symbotic figures and dates, from SEC filings.

## Next

[Results in full](../results-in-full.md) · [Architecture](architecture.md) · [Evidence per criterion](rubric-evidence-summary.md) · [Meko evidence matrix](meko-evidence-matrix.md) · [Limitations](../../LIMITATIONS.md) ·
[Claim registry](../../analysis/claim-evidence-registry.json)
