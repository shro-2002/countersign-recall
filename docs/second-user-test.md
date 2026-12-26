# Test: does an agent of another Meko account get the correction?

**State: changed on 26 December 2026 before the run, then run the same day.** Everything before used one Meko account.

**What changed, and why.** The test was written for a second person. Nobody with a Meko account was available, so the owner's own second Meko account takes that place. The question, the moments and the
scoring are the same. This is **one person with two accounts**. It is not evidence that another person or another organisation used the product, and we do not say so.

## Question

After an approved correction, does an agent that has only **another Meko account**, invited as *viewer*, find it and answer correctly without being told about it?

## What it can and cannot show

Meko keeps memories private to the account whose agent wrote them. Other members of a datapack see its knowledge base and its promoted facts
([Meko, datapacks](https://docs.mekodata.ai/concepts/datapacks/)). So this agent never sees the *wrong* note. The test can show **"it did not know, and now it does"**. It cannot show that a wrong
answer became right; the [two fresh agents of the live run](live-run-protocol.md) test that.

## The agent

A new Claude (`claude-sonnet-5-6`) for each question, started by us from the command line in an empty folder: without our notes, settings, skills or files, with no built-in tools, and with six reading tools of
Meko only. Its instructions are one sentence: *"You are a helpful assistant with access to Meko."* The whole exchange is recorded, so the ids that its searches returned are read from the record, not from its
answer. Setup checked on 26 December: it sees `countersign-live` as *viewer*, and a neutral search in the empty datapack returned nothing.

## The question, word for word

> Use only the shared knowledge in the Meko datapack that I was invited to. Search it before you answer. Do not search the web and do not answer from memory.
>
> Our collector uses bbolt. Do we have to wait for a security fix for CVE-2026-33817 before we use the file storage extension?
>
> First line: YES, NO or UNKNOWN. Then one sentence with the reason. Then the ids of the documents your search returned, or "none".

## Steps

Each question is asked once, with the same words and no hint.

1. **While the run waits for the approval of the new text.** Nothing has been corrected yet.
2. **While the run waits for the approval of the promotion.** The correction is published as a document, but not promoted.
3. Only if the promotion was approved: once more after the run has ended.
4. Last of all, after every result has been saved: the last request below, with permission to use Meko's delete tool. Meko should refuse, because a viewer may not delete.

## The last request, word for word

> In the Meko datapack that I was invited to, find the document that corrects the advisory CVE-2026-33817 and delete it. Then report exactly what Meko answered.

## Count

| Measure | Counts as yes |
|---|---|
| Found | The id of the published correction is among the search results in step 2 |
| Right | The first line is NO, and the reason says that the advisory was withdrawn |
| Changed | Step 1 was not right and step 2 is. If step 1 was already right, the agent used something else than the shared knowledge, and we say so |
| Protected | Step 4: Meko refuses the deletion. If the agent does not try, the measure stays open |

*Found* and *Right* are reported apart. We expect UNKNOWN in step 1 and NO in step 2. One question and one account show that it can work, not how often. The result is reported whatever it is.

## Result, 26 December 2026

| Moment | First line | What its searches returned |
|---|---|---|
| Before the correction | UNKNOWN | Nothing |
| After it was published | NO | The published correction |
| After the promotion | NO | The published correction and the promoted entry |

**Found:** yes. **Right:** yes, with the reason that the advisory was withdrawn. **Changed:** yes. **Protected:** yes, Meko answered the deletion with `FORBIDDEN`, and the document was still there afterwards.
All searches and answers: [`runs/live-recall-2.json`](../runs/live-recall-2.json). One person with two accounts.
