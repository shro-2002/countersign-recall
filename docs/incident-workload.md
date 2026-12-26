# How much work does an incident leave to a person?

**Status: a scripted count. No person took part. No time, cost or accuracy of people was measured.** Written on 2026-12-25.

Four ways to investigate, on the same notes and decision traces. All start after the same verified correction has been published.

| Way | What the person does |
|---|---|
| **read everything** | Reads every note in scope and every trace |
| **search the logs** | Reads every trace that a full-text search for the entity's names returns. Repairs nothing |
| **search, ask again** | The same search. The agents then decide every hit again, told to trust the correction, and the person reads only the traces whose answer changed. The new answers were recorded live in the Cloud v3 run |
| **Countersign** | Decides what the real application asks for, and reads the list of kept notes |

The search gets the same names that Countersign gets. That is generous to the search: real incidents are often described in other words.

## Result

| Incident | Way | Traces to read | Notes to read | Cases reached | False leads | False notes left | Facts already established |
|---|---|---:|---:|---|---|---|---|
| P-22 | read everything | 36 | 127 | depends on the person | depends on the person | depends on the person | 0 of 5 |
| P-22 | search the logs | 27 | 0 | 7 of 7 | 20 | 25 of 25 | 1 of 5 |
| P-22 | search, ask again | 7 | 0 | 7 of 7 | 0 | 25 of 25 | 2 of 5 |
| P-22 | Countersign | 7 | 52 | 7 of 7 | 0 | 5 of 25 | 3 of 5 |
| RC-31 | read everything | 36 | 120 | depends on the person | depends on the person | depends on the person | 0 of 5 |
| RC-31 | search the logs | 7 | 0 | 3 of 3 | 4 | 17 of 17 | 1 of 5 |
| RC-31 | search, ask again | 3 | 0 | 3 of 3 | 0 | 17 of 17 | 2 of 5 |
| RC-31 | Countersign | 3 | 20 | 3 of 3 | 0 | 0 of 17 | 3 of 5 |
| BF-90 | read everything | 19 | 14 | depends on the person | depends on the person | depends on the person | 0 of 5 |
| BF-90 | search the logs | 15 | 0 | 6 of 6 | 9 | 7 of 7 | 1 of 5 |
| BF-90 | Countersign | 6 | 3 | 6 of 6 | 0 | 0 of 7 | 5 of 5 |

RC-31 and P-22: synthetic notes, model answers recorded on Meko Cloud. BF-90: invented data with scripted answers, so Countersign reaches every case there
**by construction**. Only its workload means anything. No agent was asked again there, so that row is missing.

*Cases reached*: decisions or answers that need action, by the labels fixed when the data was made. *Facts*: what the agent had read; the answer on repaired
memory; whether harm is shown and why; what the customer was told and then did; later decisions about the same customer.

## What it says

**Against us**

- **A plain search reached every case.** On this data nobody needs Countersign to *find* the affected decisions.
- **On both recorded incidents the search leaves fewer records in total.** Countersign asks for more reading, because it also repairs the notes.

- **Asking the agents again does as well as Countersign at finding the wrong decisions.** The same 10 cases, no false lead, and no notes to read. It took 34
  repeated decisions. An organisation that already has a correction its agents trust, complete traces and a unique name to search for can do this with a script.

**For us**

- **Fewer traces to judge than after a search alone:** 7 instead of 27, and 3 instead of 7. Asking the agents again closes that gap.
- **The false notes are repaired.** After a search, with or without asking again, all 42 are still in memory. Agents that were told to trust the correction decided
  0 of 21 cases wrongly beside those notes. Agents that found the same correction as an ordinary document decided 5 of 21 wrongly.
- **The evidence is there when the person looks.** A search shows what the agent had read. Countersign adds the answer on repaired memory, the class and its basis and,
  where the trace records them, the customer's own words and later decisions.

**Not shown:** that a person is faster, cheaper or more often right. The data sets are small, and all of them were made by us.

## How it would be measured with people

The [comparison study](comparison-study/README.md) already tests the second way against Countersign, with five people. Its protocol is fixed and stays as it is. Its "manual" arm
is a verified correction plus full-text search. To add the first way:

| | |
|---|---|
| **Arms** | Read everything (lists only, no search); correction plus log search; Countersign |
| **People** | At least six, new to the product, each doing two arms on different incidents, so that every pair of arms occurs twice |
| **Incidents** | RC-31 and P-22. BF-90 only as a separate exercise, because its answers are scripted |
| **Measured** | Submissions and records opened; seconds until "done", at most 15 minutes; cases reached; right remedy for each; true notes harmed; report points out of 8; whether each stated reason is supported by a quoted record |
| **Counts for the product** | More right remedies, or the same in less time, for at least 5 of 6 people, and no true note harmed |
| **Counts against it** | Equal or worse than the log search for 2 or more people |
| **Reported** | Every session, by incident, as counts and medians |

Until sessions have run, we do not say that Countersign saves time or money.

Reproduce: `uv run python scripts/incident_workload.py`. Raw: [runs/incident-workload.json](../runs/incident-workload.json).
