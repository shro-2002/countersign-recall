# An unchanged decision does not mean that nobody was harmed

Suppose an assistant tells a customer that a refund can wait, the customer relies on it, and another agent then refuses the refund. The refusal is right under the rule and stays the
same after memory is repaired. A tool that only looks for changed decisions sees nothing. A tribunal heard a case of this shape in
[*Moffatt v. Air Canada*, 2024 BCCRT 149](moffatt/evidence-audit.md). It is our motivation, not our data.

So every past decision or answer that read a repaired note gets one of these findings, and the rest are listed as unaffected or not assessed:

| Finding | Means | Who acts |
|---|---|---|
| **Decision changed** | The same agent decides differently on repaired memory | A person decides |
| **Acted on wrong advice** | The customer was told the false claim and the record shows them acting on it | A person decides, with a prepared case file |
| **The record cannot settle it** | A gap, a contradiction, or two models that disagree | A person looks |
| **Exposed, no harm shown** | A false note was read or passed on; nothing shows anybody acting on it | Nobody. Told but uncorrected customers stay on the open list |
| **Unaffected** | No repaired note was read, or it was still true at that time and the decision did not change | Nobody |

Two models from different families read what was said and what the customer did next. Code decides: a finding counts only if both agree and each quotes words that are really in the record.
Advice that was right on the day it was given is not held against anyone.

Try it on a **reconstructed** airline case. Its customers and the models' answers are invented; the application is real:

```bash
uv run python scripts/demo_server.py --incident BF-90
```

![What it did to customers: five findings, and one customer's timeline from wrong advice to refusal](screenshots/reliance-case.png)

**Not shown yet:** how often real models judge this correctly. The recorded Cloud run holds no conversations with customers, so it says nothing about reliance.
