# Architecture

Meko holds **what the agents know**. YugabyteDB (or PostgreSQL) holds **what people approved and what the memory said at any
moment**. "Why did the agent do that?" needs both, joined on Meko's own ids. The database is always a separate one: a container here, or a [free cluster in YugabyteDB AMP](../amp-ledger.md), where a real incident
was rebuilt from Meko on 26 December 2026. It is not the AMP inside a Meko datapack.

```mermaid
flowchart LR
  subgraph Agents["Agents that share one memory"]
    A1["Login agent"]
    A2["Payments agent"]
    A3["Disputes agent"]
  end

  FILES["Instruction files<br/>such as agent skills"]

  subgraph Meko["Meko Cloud: what the agents know"]
    MEM[("Memory")]
    CONV[("Conversations +<br/>native decision traces")]
    LEARN["Learning"]
    KB[("Knowledge base")]
    ART[("Artifacts")]
  end

  subgraph CS["Countersign Recall: one orchestrator, runs by itself until a person is needed"]
    CONTAIN["Contain"] --> REM["Remediate"] --> TEACH["Learn"] --> PROVE["Prove"]
  end

  subgraph DB["Ledger, outside Meko: YugabyteDB, PostgreSQL,<br/>or a cluster in YugabyteDB AMP: what can be proven"]
    APP[("Approvals<br/>row locks")]
    AUD[("Audit chain<br/>append-only")]
    VAL[("Memory validity<br/>valid_from / valid_to")]
    EV[("Decision evidence<br/>Meko ids")]
  end

  OPERATOR["Operator: one report<br/>claim, truth, evidence"] --> CONTAIN
  PLAN["One recovery plan<br/>automatic · unclear · consequential"]
  CONTAIN --> PLAN
  REM --> PLAN
  PLAN --> PERSON["Person with a token:<br/>one decision for each item"] --> APP
  AUD -- "written by code" --> REPORT["Recovery report"]
  FILES -- "section by section" --> MEM
  MEM -- "approved text only" --> FILES
  A1 & A2 & A3 <--> MEM
  A1 & A2 & A3 --> CONV
  A1 & A2 & A3 --> KB
  CONV --> LEARN --> MEM
  CONV -- "which decisions read it?" --> CONTAIN
  CONTAIN <--> MEM
  REM <--> APP
  REM -- "remove, correct, supersede" --> MEM
  REM --> VAL
  TEACH -- "checked correction" --> KB
  PROVE -- "certificate" --> ART
  CS --> AUD
  CONV --> EV
  EV --- VAL
```

## The 15 stages

| Phase | Stages | What makes it safe |
|---|---|---|
| Contain | intake, hunt, impact, contain | In the bank workflow two models from different vendors must agree before a note is removed; otherwise a person decides. The advisory workflow uses one model family and removes or rewrites nothing without a person. Each change is read back from Meko. |
| Remediate | re-decide, queue, approval, apply | The same agent decides the same case again on repaired memory. A customer's case changes only after an approval. |
| Learn | correct, verify, publish | One model writes the correction, another checks it against the evidence (in the runs on the real advisory both roles were Claude Sonnet). It is published as a document that can be deleted. |
| Prove | self-learning, transfer, recurrence, certify | Agents meet unseen cases without being told; memory is hunted again; the certificate goes to Meko artifacts. |

Two more stages run only if the incident asks for them. **Baseline**, after hunt: fresh agents answer the questions that transfer asks again after the correction. **Promote**, before certify: the
correction becomes collective knowledge, after a person has approved its exact words.

## From an advisory's number to the corrected file

| Step | What makes it safe | Where |
|---|---|---|
| Look the number up at the CVE Program, the Go vulnerability database and GitHub | Fixed addresses only; every record must be withdrawn, two authorities must say so, and a record withdrawn in favour of another is refused | `advisory.py` |
| Find the files that name it | Only the repositories given; links are not followed; files with a credential are refused | `working_copies.py` |
| Recall | As above, resumable from checkpoints in Meko that are signed with a key Meko never sees | `scripts/recall_advisory.py`, `checkpoint.py` |
| Write the approved text back | Only if the file is still byte for byte the one that was reviewed; no commit, no push | `working_copies.py` |

These steps ran live on 26 December 2026, from the number to four corrected working copies ([result](../live-run-protocol.md)). On the same day the second incident was [continued from Meko](../second-incident-protocol.md#after-the-machine-was-lost) after its program had been killed while it waited for a person.

## From a report to a record

| Step | Who | Where |
|---|---|---|
| Check the report: complete, and the evidence names the entity | Code, before anything is stored | `workflow.py` |
| Take agents, datapack and scope from the workspace settings; a report cannot widen them | Code | `workspace.example.json` |
| Run stages in the background on a second database connection, so pages stay readable | Orchestrator | `app.py` |
| Remove notes both models call false | Standing policy, chosen in the report and stored with it | `recall_stages.py` |
| Decide unclear notes, read kept notes that name the entity, decide each customer case | A person | One plan, two stops |
| Continue when nothing is left undecided; resume after a crash | Orchestrator | `orchestrator.py` |
| Write the recovery report from the ledger | Code, no model | `report.py` |

There are two stops, not one, because the customer cases are only known after memory has been repaired and the agents have decided again.

## What each Meko primitive does here

| Primitive | Job | Calls |
|---|---|---|
| Conversations | Each decision of the incident is one turn, with the ids of the memories it used | `conversation_create`, `conversation_add_message`, `conversation_list` |
| Decision traces | The agent's verdict, stated reason and evidence ids, in Meko's native `reasoning` field | `conversation_add_message(reasoning=…)`, `conversation_get` |
| Memory | Read by the agents; listed, removed and rewritten by the recall | `memory_search`, `context_search`, `memory_get_all`, `memory_update`, `memory_delete_by_id` |
| Learning | Meko turns conversations into memories by itself, so the recall checks what it learned | `selflearning_query_log`, `selflearning_verify` |
| Knowledge | The checked correction, found by agents on their own | `knowledgebase_upload_document`, `knowledgebase_search`, `knowledgebase_delete_document` |
| Artifacts | The recall certificate, stored under its own SHA-256, and the readable report | `artifact_put`, `artifact_get` |

How strong the proof for each is: [Meko evidence matrix](meko-evidence-matrix.md).

### What a trace has to say

| Field | Where | Used for |
|---|---|---|
| `case`, `decision`, `memory_ids`, `memories` | turn metadata | Which decision read which note, in which words |
| `audience`: `customer` or `internal` | turn metadata, optional | `customer`: the turn's `output` is what the customer was told, and the turn may have no decision. With any other value a decision is still examined and marked as unclear; a turn without a decision is reported as a trace that could not be read |
| `customer` | turn metadata, optional | Links the turns about one person across agents and cases |

`src/countersign/harm.py` compares what was said with everything recorded later about the same customer. Two models answer; code checks their quotes against the record, compares
them, and applies the dates (`claim.wrong_since`). A date alone never clears a decision that came out differently, and advice it clears stays open until a person confirms the date. Without the optional fields only decisions are examined, as in the recorded run.

## What the database does that Meko does not

| Guarantee | How |
|---|---|
| A rejection cannot slip in between an approval and the action | Approving and acting take the same row lock (`select … for update`); REJECT beats APPROVE, DEFER waits |
| The audit chain cannot be edited or cut | Triggers refuse a certificate that does not link to the last one, and every update or delete |
| We know what a note said when an agent read it | `memory_validity` keeps each version with `valid_from` and `valid_to`; a trigger lets a version be ended once and never changed |
| Agent claims are checked | `decision_evidence` stores the text the trace claims; the join shows whether the ledger agrees |

The join behind the console's audit question is `EVIDENCE_SQL` in `src/countersign/validity.py`, served by
`GET /api/incidents/<id>/evidence`. SQLite runs the same code without a server, for tests and a quick start; it locks the whole file
instead of a row, so use a database server when several people approve.

YugabyteDB commits each `create` statement on its own by default, even inside a transaction
([its documentation](https://docs.yugabyte.com/stable/architecture/transactions/transactional-ddl/)). So every statement in `postgres.sql` can be repeated, and an interrupted first start is finished by the next one.

A database owner can still drop a trigger. The protection is against the application, its users and mistakes.

## Code map

| Part | Where |
|---|---|
| Orchestrator: once-only writes, crash recovery, approvals | `src/countersign/orchestrator.py` |
| The stages against Meko | `src/countersign/recall_stages.py` |
| Ledger: SQLite, PostgreSQL, YugabyteDB | `src/countersign/store.py`, `src/countersign/postgres.sql` |
| Point-in-time evidence | `src/countersign/validity.py` |
| Closing rule: what counts as still open | `src/countersign/recovery.py` |
| Live app, background runs, tokens, Host and Origin checks | `src/countersign/app.py` |
| From a report to an investigation, and the plan | `src/countersign/workflow.py` |
| Recovery report; what is taken out of it | `src/countersign/report.py`, `src/countersign/redaction.py` |
| From an advisory's number to an incident; authorised repositories | `src/countersign/advisory.py`, `src/countersign/working_copies.py` |
| Readers before and after, promotion; checkpoints | `src/countersign/learning.py`, `src/countersign/checkpoint.py` |
| Instruction files as memory; the rule for keeping a section unseen | `src/countersign/documents.py`, `src/countersign/guard.py` |
| The real advisory on recorded answers | `scripts/replay_skill_recovery.py` |
| The whole application on recorded answers | `scripts/demo_server.py` |
| Console, built from committed runs | `dashboard/console/`, `scripts/build_judge_app.py` |

## Trust boundaries

1. Memory text is untrusted: shown as text only, never as HTML, and never followed as an instruction.
2. Countersign changes only memories owned by the agents in the incident's scope. Meko Cloud itself lets any agent delete any
   memory, so this rule lives in our code.
3. `memory_promote` cannot be undone over MCP, so it needs a person's approval of the exact words.
4. A checkpoint in Meko counts only with a valid signature. Whoever can delete artifacts can hide the newest ones, so a restored recall looks every unknown action up in Meko before it runs it, and
   approvals that were not carried out have to be given again.
5. The public console is one static file with a hash-pinned content policy. It has no credentials and makes no network request.
