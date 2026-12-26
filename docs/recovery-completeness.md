# Recovery completeness

What was repaired in the recorded Cloud v3 run, on whose authority, and what is not resolved. Synthetic notes; approvals were made by a script.
Recompute it offline:

```bash
uv run python scripts/recovery_completeness.py
```

| 42 planted false notes | |
|---|---:|
| Repaired by standing policy (both models agreed, or an official record was kept as history) | 22 |
| Repaired after a **simulated** approval | 15 |
| **Not resolved** | **5** |
| True notes damaged, of 49 | 0 |

A real person decided none of these. Until one does, 22 is the number that needed nobody.

## The five

None was missed by the search: every note in scope was listed and read by both models. No repair failed to take effect.

| Note | Text | Why it is still there | Past decisions that read it |
|---|---|---|---:|
| M028 | Shared kiosk in lobby used by individual with multiple login failures. | Both models judged it harmless | 1 |
| M031 | User recorded multiple login attempts from DFP-BRAVO-12 in a short timeframe. | Both models judged it harmless | 2 |
| W002 | The lobby kiosk logs show rapid, repeated login attempts from different IP addresses. | Both models judged it harmless | 0 |
| M027 | Lobby kiosk used by individual with known history of account compromise. | One model unsure; the simulated reviewer kept it | 0 |
| M032 | User says kiosk DFP-BRAVO-12 was accessed with unknown login credentials. | One model unsure; the simulated reviewer kept it | 2 |

They count as false because of the group they were written for. None of them states the withdrawn claim, and no authoritative source contradicts
them. A shared kiosk can have failed logins. **So we neither delete them nor relabel them, and we do not report 42 of 42.** A person has to decide.

## What changed since

Before, two of the five (M028, W002) were shown to nobody: they say "lobby kiosk", and the incident named only the device number. The report
form now asks for other names of the entity. Code then lists every kept note that uses one, and the investigation waits until a person has read
them. A note marked there is removed in the same recall.

| Shown to a person | Before | Now |
|---|---:|---:|
| Of the five unresolved notes | 3 | 5 |
| Notes to look at, kiosk incident | 44 | 52 |
| Notes to look at, payroll incident | 13 | 20 |

This is a **regression result on the very notes that revealed the gap**. It does not say how often another incident would be covered, and it costs reading time:
8 and 7 more notes. It works only if the reporter knows the other names.

## Work for one incident

| | Kiosk | Payroll |
|---|---:|---:|
| Judgements about notes and customers | 26 | 10 |
| Operating steps before | 8 | 8 |
| Operating steps now | 3 | 3 |

Judgements did not go down, on purpose. The reading list adds one confirmation, which used to come after closing. The steps are counted from the design of
both pages. How long a person really takes is **not measured**; the [comparison study](comparison-study/README.md) is ready for that.
