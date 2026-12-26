# Who this is for first

A judgement by the team. No buyer has been interviewed and nobody has paid for it.

**The first buyer:** the person who answers for AI agents at a company whose agents share instructions or memory, usually the head of application security or of AI platform engineering. They
already receive advisories, and they have to show an auditor what was done about a wrong one.

**Their problem:** something that agents rely on turns out to be false: an advisory is withdrawn, a rule is changed, a record was wrong. Copies of it sit in several files and memories, agents may
already have acted on it, and somebody will ask who corrected what.

## How they solve it today, and what changes

| Today | Good enough when | What Countersign adds |
|---|---|---|
| Search the repositories, edit each copy by hand | There are a few files with a name to search for. In our real case this was just as accurate, faster from start to finish, and free | One approval for every copy, tied to the exact words; a verdict on every section, also on those left alone |
| Publish a correction and tell the agents to trust it | Only the next decision matters | The false notes themselves are repaired. A correction left all 42 in shared memory |
| Search the logs, let the agents decide every hit again | There are complete traces and a unique name. A script [did this as well as Countersign](incident-workload.md) | The memory behind those decisions is repaired, and each case waits for a named person |
| Write up who approved what | Nobody will check it later | A record that shows later edits, with what is still open |

**How common is it?** Of 9 advisories from 2026 that both authorities withdrew, 4 are still treated as real in the agent files of 9 public repositories ([method and limits](withdrawn-advisories.md)). That shows
that the mistake happens and stays. It does not show that somebody would pay to repair it.

## Value we have shown

| Shown | How strong |
|---|---|
| One real withdrawn advisory: 122 sections checked, 1 wrong one found, 4 of 4 working copies corrected with 1 approval, valid advice kept word for word | Live on Meko Cloud, twice, by the person who built it |
| Fresh agents that used the shared memory gave 0 of 4 right answers before the correction and 4 of 4 after it. An agent with only a second account found the correction too | Live, one incident; both accounts belong to one person |
| 18 seconds of a person's active time, against 4 min 43 s by hand; $0.90 against nothing | The same person, who knew the text and did Countersign last. No general saving |
| 37 of 42 false notes repaired, no true note damaged | Live, one run, invented bank data |
| The correction was submitted to the project that owns the file | [Open](https://github.com/o11y-dev/opentelemetry-skill/pull/132), not reviewed |

## How we would sell it

Three things have to be true for a team to need it: several agents share a memory or instructions, they keep traces, and somebody has to show later what was done.

| Step | What the customer gets | What it needs |
|---|---|---|
| 1. A recall drill, one week | One known false claim of their own, recalled in working copies: which copies, which decisions, one approval, one report | Read access to a few repositories or one datapack; nothing is changed without approval |
| 2. A pilot, one quarter | The same for real incidents of one team, with their own approver | Traces of that team's agents |
| 3. Use in the team | A recall whenever a source is withdrawn | A price. **We have none yet**: it has to come from pilots |

The first sentence to a buyer: *"When something your agents rely on turns out to be false, can you show which agents used it and who approved the repair?"* If the answer is yes, they do not need this.

## What we do not know

- Whether anybody would pay, and how much.
- Whether other people are faster or make fewer mistakes with it.
- Whether an agent or a team acted on the withdrawn advisory. A repository does not record that.
- How often such incidents happen in a company.

## When it is not worth it

- A few files, one owner and no need for a record.
- Agents that keep no traces. Then nobody can say which decisions read the false claim, and Countersign cannot either.
- A correction that every agent is sure to obey, when only the next decision matters. It did as well as the recall in our test.

## What would show that somebody needs it

The [comparison with six people](comparison-study/skill-files.md) measures time, errors and the quality of the record. If the people who edit by hand are as accurate and can answer an auditor's
questions afterwards, the case for Countersign is weak for incidents of this size.
