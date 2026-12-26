# Pitch outline (8 slides, 4 minutes)

One idea per slide, in the order of the [storyboard](demo-script.md). Slides are optional for the entry.

| | Slide | Message | Picture or number |
|---|---|---|---|
| 1 | **Why did the agent say that?** | It answered PENDING. The advisory had been withdrawn | `laptop-1-overview.png` |
| 2 | **One note, shared by all agents** | Its reason in Meko's trace points at one note, copied from a public instruction file | The agent's words |
| 3 | **A person approves the exact words** | 122 sections checked, 1 changed, one approval for four working copies. By hand it was as accurate and free | Before and after |
| 4 | **Do other agents learn?** | Fresh agents: 0 of 4 right before the correction, 4 of 4 after. No person approved the published notice in that run | `meko-trace-after-correction.png` |
| 5 | **Meko knows what agents read. The ledger knows what it said then, and who allowed the change** | One query over Meko and a separate YugabyteDB AMP cluster | Five rows |
| 6 | **The program is killed. The approvals do not survive** | Rebuilt from Meko in 13.7 seconds, asked again, nothing done twice | Times |
| 7 | **Claude and Codex, one memory, one note** | 0 of 4 alone, 7 of 8 from Meko. A published correction alone did as well as the full recall | The table |
| 8 | **What is still open** | Partially recovered: one repair lost a detail, our own messages cluttered the memory. Public files not repaired, nobody outside has tried it | *What is still open* on the first page |

**In reserve, the larger test at an invented bank:** wrong blocks 10 of 21 with the false notes, 5 with a plain correction, 0 with a trusted one, 1 after the recall; 37 of 42 false notes repaired.
**Not a single case:** 4 of 9 advisories withdrawn in 2026 are still treated as real in agent files of 9 public repositories.

**Who buys it first:** the person who answers for AI agents in application security or AI platform engineering ([why, and when it is not worth it](../first-buyer.md)).
**When:** the day a wrong record is found. No buyer has been interviewed.

**Do not put on slides:** "every copy", "a correction is not enough", "fully recovered", "native AMP", savings, customers, adoption, or a judging score.
