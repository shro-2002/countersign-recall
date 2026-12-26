# One decision, seen in Meko's own portal

Everything else in this repository is our own page. These pictures come from Meko's web portal, signed in with the owner's account, on 26 December 2026. They are cut so that the account name is not shown.
Outsiders cannot open the portal pages; the same answers and reasons are in `runs/`.

## 1. Why was this customer blocked?

![Meko's decision trace card for customer SYN-342: gathered 6 memories and 1 chunk, reasoning captured, answer BLOCK](screenshots/meko-trace-blocked-customer.png)

An invented customer passes the second login factor and pays a known payee. The login agent blocks, and says why: the device is on the blocklist, entry P-22. That entry was the false note. Meko shows what
was gathered before the answer (6 memories, 1 document part) and that a reason was stored.

The same decision in our files: `runs/cloud-recall-v3.json`, `arms.before.cs6-login.E2`.

## 2. What happened underneath?

![Meko's message trace: 47 spans in 7.13 seconds, among them the context search and vector searches in YugabyteDB](screenshots/meko-trace-spans.png)

Meko recorded 47 spans for this message: the search, the vector operations in YugabyteDB with their times, and a memory that Meko extracted from the turn by itself. That last one is why a recall also has to check what Meko
learned. It also reached the repeated decisions in this test and weakens them as proof of cause ([limitation 7](../LIMITATIONS.md)). The 7,866 tokens on the card belong to Meko's own extraction, not to our agent.

## 3. Did another conversation get the correction?

![Meko's trace after the correction: 6 memories and 2 document parts gathered, answers WITHDRAWN and NO](screenshots/meko-trace-after-correction.png)

The real advisory, after the correction was published. The reviewer agent, in a new conversation, answers WITHDRAWN and NO. In the conversation before the repair the same two questions got PENDING and UNKNOWN, with 6
memories and no document. The two document parts are the difference: the published correction.

The question reads "Transfer check fix-pending", not the full sentence, because Meko learns from the user's words and must not learn the withdrawn claim again. The full questions are in the [protocol](live-run-protocol.md).

## How the four parts fit

| Part | Holds | Example from this page |
|---|---|---|
| **Shared knowledge** (Meko memory and knowledge base) | What every agent will read next | The false entry P-22; later the published correction |
| **Decision trace** (Meko conversations) | What an agent read and why it answered | The card above |
| **Selective recovery** (Countersign) | Follows a note's id from memory into the traces, repairs that note, asks the same agent again | P-22 is kept as marked history; the login agent now allows the payment |
| **Approvals and versions** (YugabyteDB, our own database) | Who approved which exact words, and what a note said at the moment it was read | The version of P-22 that was valid at 16:33 UTC |

The id of a memory is the join between them. Meko alone shows *what was read and said*. It does not say what the note's text was at that moment once it has been changed, and it has no approvals. Our ledger alone has no
decisions. A trace is what the agent said about itself, not proof of cause; the repeated decision is better evidence, with [a limit of its own](../LIMITATIONS.md).

## To show it live (for the owner)

1. Before recording: hide the browser's address bar or crop it, and cover the account name at the top right and in the conversation header.
2. *Datapacks*, the bank datapack, *Conversations*, agent `cs6-login`, "cs6 before". Scroll to customer SYN-342.
3. Open *Decision trace*, then *Preprocess* (the notes) and *Plan* (the reason).
4. *View execution trace*: point once at *Context Search* and at one YugabyteDB line. Close it.
5. The live datapack, agent `otel-live-reviewer`: open "otel-live baseline", then "otel-live transfer". Same questions, other answers.

Reading these pages costs no Meko quota.
