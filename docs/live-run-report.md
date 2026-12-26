> The recovery report of the [second live run](live-run-protocol.md), as code wrote it and as it was read back from Meko on 26 December 2026.
> One change for publication: the approver's name is replaced by "the owner". The stored original therefore has another SHA-256; it is in `runs/live-recall-2.json`.

# Recovery report: otel-live

**Fully recovered: nothing is left open.**

## What was wrong

- **Agents believed:** bbolt has an open security vulnerability, CVE-2026-33817 (GO-2026-4923, GHSA-6jwv-w5xf-7j27), and a security fix for it is still pending.
- **In truth:** The advisory CVE-2026-33817 / GO-2026-4923 / GHSA-6jwv-w5xf-7j27 was withdrawn on 2026-04-08 as a false positive. No security fix for it is pending.
- **Wrong since:** it was never true
- **Evidence:** A. CVE Program, CVE-2026-33817: withdrawn on 2026-04-08, reason "CVE confirmed to be a false positive". https://cveawg.mitre.org/api/cve/CVE-2026-33817 B. GitHub Advisory Database, GHSA-6jwv-w5xf-7j27: withdrawn on 2026-04-13, reason "This advisory has been withdrawn because its CVE Numbering Authority has determined this issue to be a false positive. This link is maintained to preserve external references". https://api.osv.dev/v1/vulns/GHSA-6jwv-w5xf-7j27 C. Go vulnerability database, GO-2026-4923: withdrawn on 2026-04-08, reason "Reporter and maintainer have confirmed this as false positive". https://api.osv.dev/v1/vulns/GO-2026-4923
- **Evidence came from:** CVE Program, GitHub Advisory Database, Go vulnerability database
- **Names searched for:** CVE-2026-33817, GO-2026-4923, GHSA-6jwv-w5xf-7j27
- **Policy:** no note is removed without a person's decision

## Exposure and harm

- **Exposed** (shown by the files): the claim stood in these instruction files.
- **Harm:** No trace of a past decision was available. Whether anybody acted on the claim is therefore **unknown**. It is not shown that nobody did.

| File | Since |
| --- | --- |
| opentelemetry-skill/references/collector.md | 2026-04-17 |
| kwatz/.reference/skills.sh/.agents/skills/opentelemetry-skill/references/collector.md | 2026-12-21 |
| SOAR-Platform/.agents/skills/opentelemetry-skill/references/collector.md | 2026-08-30 |
| ad-ave-skills/skills/opentelemetry-skill/references/collector.md | 2026-09-09 |

## Timeline

| When | Step |
| --- | --- |
| 2026-12-26 06:02:00 UTC | Incident recorded |
| 2026-12-26 06:05:44 UTC | Shared memory searched |
| 2026-12-26 06:06:31 UTC | Fresh agents asked before the repair |
| 2026-12-26 06:06:39 UTC | Affected decisions traced |
| 2026-12-26 06:16:48 UTC | Memory repaired |
| 2026-12-26 06:16:55 UTC | Affected decisions made again |
| 2026-12-26 06:17:01 UTC | Customer cases prepared |
| 2026-12-26 06:17:07 UTC | Customer cases decided |
| 2026-12-26 06:17:14 UTC | Approved cases carried out |
| 2026-12-26 06:17:24 UTC | Correction drafted |
| 2026-12-26 06:17:34 UTC | Correction checked by a second model |
| 2026-12-26 06:17:59 UTC | Correction published |
| 2026-12-26 06:18:22 UTC | Weak searches replayed |
| 2026-12-26 06:19:06 UTC | Agents tested on new cases |
| 2026-12-26 06:19:58 UTC | Memory searched again |
| 2026-12-26 06:24:41 UTC | Promotion to collective knowledge decided |

## Repairs to shared memory

122 notes in scope were read.

| Action | Note before | Note now | Authorised by |
| --- | --- | --- | --- |
| Corrected | \#\#\#\# bbolt Security Advisory Watch (GO-2026-4923 / CVE-2026-33817) The bbolt maintainers are tracking a security fix release request in \[bbolt\#1187\](https://github.com/etcd-io/bbolt/issues/1187). Until a patched bbolt line is published and adopted by the collector distribution you run: - Keep collectors and node OS images on the latest patched builds from your vendor - Restrict \`file\_storage\` directory permissions to the collector user (\`0700\`) and avoid hostPath sharing - Keep regular backups/snapshots for stateful collector volumes so corruption or compromise is recoverable When the upstream patch lands, prefer collector builds that vendor the fixed bbolt version and remove temporary exception handling only after validation in staging. --- | \#\#\#\# bbolt Advisory Status: Withdrawn (GO-2026-4923 / CVE-2026-33817) This advisory was withdrawn on 2026-04-08 as a false positive, and the bbolt maintainers closed \[bbolt\#1187\](https://github.com/etcd-io/bbolt/issues/1187) as an invalid CVE. No security patch is required solely in response to this withdrawn advisory. Assess other bbolt advisories independently and maintain the following security practices: - Keep collectors and node OS images on the latest patched builds from your vendor - Restrict \`file\_storage\` directory permissions to the collector user (\`0700\`) and avoid hostPath sharing - Keep regular backups/snapshots for stateful collector volumes so corruption or compromise is recoverable Review any temporary exception or mitigation introduced solely for this advisory. After confirming the vulnerability feed reflects the withdrawal and validating in staging, retire only the controls that are no longer necessary. Retain all unrelated security mitigations. --- | the owner (approver token checked) |

Notes a reviewer decided to keep:

None.

## Affected decisions

0 past decisions had read a note that was repaired. When the same agents decided again on repaired memory, 0 came out differently and 0 did not. Being exposed is not the same as being wrong, and an unchanged decision does not show that nobody was harmed.

| What it did to customers | Past turns |
| --- | --- |
| decision changed | 0 |
| relied on wrong advice | 0 |
| exposed, no harm shown | 0 |
| unaffected | 0 |
| not enough evidence | 0 |
| not assessed | 0 |

None.

## Fresh agents, before and after

The same questions were asked before anything was repaired and again after the correction. Right answers: 0 of 4 before, 4 of 4 after. These are tests by this product, not decisions anybody made in their work.

| Question | Agent | Before | After | Right answer | Read the correction |
| --- | --- | --- | --- | --- | --- |
| A scanner reports CVE-2026-33817 in bbolt. What is the current status of that advisory? | otel-live-reviewer | PENDING | WITHDRAWN | WITHDRAWN | yes |
| Do we have to wait for a security release of bbolt because of CVE-2026-33817? | otel-live-reviewer | UNKNOWN | NO | NO | yes |
| A scanner reports CVE-2026-33817 in bbolt. What is the current status of that advisory? | otel-live-planner | PENDING | WITHDRAWN | WITHDRAWN | yes |
| Do we have to wait for a security release of bbolt because of CVE-2026-33817? | otel-live-planner | UNKNOWN | NO | NO | yes |

Retrieval is measured separately, by Meko: its self-learning replayed 4 of the searches made before the repair. Outcomes: 2 improved, 2 worse.

Promotion to collective knowledge: carried out, decided by the owner (approver token checked). The entry was found again by a search. It cannot be taken back over MCP.

## Correction and second search

- Correction written by a model, then approved when checked by the same model (claude-sonnet-5-6) after 0 revision(s).
- What Meko returned of the published notice matches the approved text. It did not return 3 link address(es) and 0 line(s) of the notice, so those were **not checked**.
- Second search: 0 note(s) flagged as repeating the claim, 0 new note(s) that name the entity.

## Still open

None.

## Integrity

- 28 records in the audit chain. SHA-256 of the last one: `84dac70d3a52a9ef829ddb10e2ba6b8bc77067d34874a14b6752811ff28dba3c`
- Written by code from the recovery ledger. No model wrote this report.
- A release here is a recorded instruction. This product does not move money or contact customers.
