# Limitations and negative results

Everything here is also visible in the console. Numbers come from `runs/cloud-v3-summary.json` unless another file is named.

## The seven that matter most

1. **A trusted correction alone did as well as the recall.** With the false notes left in memory and the correction marked as verified, agents
   wronged 0 of 21 honest customers; after the recall it was 1 of 21 (an empty reply). With an unmarked correction it was 5 of 21, but 4 of
   those were empty replies too, and the difference is not statistically clear (p = 0.125). So this run does **not** show that repairing the
   memory improves decisions beyond a correction that agents are told to trust. The recall also removed 37 false notes and found and put right
   10 wrong past decisions. A correction alone does not do that, but a correction, a log search and asking the agents again
   [finds the same 10](docs/incident-workload.md) with less reading. We did not test agents that ignore the label.
2. **No real person approved anything in the recorded bank runs.** A script did, following a model's recommendation. Both incidents
   therefore end as `CLOSED_PARTIAL`. The live app takes real approvals with a token; the
   optional [trial for three people](docs/human-approval-test.md) and the [usability test for five](docs/usability-study/README.md) are ready
   and **not run**.
3. **Three false notes were missed**, the same three as in the run before (M028, M031, W002). They hint at fraud without repeating
   the claim, and both checking models read them and judged them harmless. Two more were sent for review and are still in memory. Notes
   like these need a person. We did not tune anything for them.
4. **The second search cannot see what the first one missed.** It uses the same AI check. It catches a new copy of the claim, not
   the old blind spots, and it raises false alarms.
5. **Customers, cases and notes are synthetic.** Only the SEC filings are real. One run, 12 cases, two false claims and three
   agents are too few for a general statement.
6. **Publishing the correction did not improve decisions on new cases.** All 18 unseen decisions found it, and 17 of 18 were right both before
   and after. The memory had already been repaired.
7. **The replay is not a clean experiment.** Meko learns from conversations by itself. It had turned the earlier turn on a case into notes such as "Customer SYN-342 logged in from device DFP-BRAVO-12, passed MFA, and paid a
   utility bill", and in all 20 repeated decisions the agent saw at least one such note about its own customer. Some agents then cited it as the customer's history. So a changed answer can come from the repair, from these
   notes, or from both. The comparison of the three states after the incident stays fair: all their decisions saw such notes. The best evidence that the false notes did the damage is the state with only true notes, where no decision saw one:
   there 11 of the 12 decisions about the affected customers were right, and the twelfth was an empty reply. Found on 26 December 2026 in the raw file, after two outside reviews had missed it; `scripts/validate_claims.py` counts it. The run on
   the real advisory hides the question from Meko's learning and is not affected in this way.

## The live run

- **A bug changed one condition of the experiment.** The recall did not recognise the Meko id of its own published correction, so the
  state after the recall ran with an ordinary, unverified document, which is harder than planned. We found it before the affected
  comparison ran, fixed it and [amended the protocol](docs/cloud-recall-v3-protocol.md) in writing first.
- **Empty answers count as a block.** The disputes model sometimes returned nothing. That caused the one wrong block after the recall,
  4 of the 5 with a plain correction, and the one wrong unseen case.
- **Repair depends on review.** 15 of the 37 repairs were removals that needed an approval, simulated here. Without it, 22 of
  42 would have been repaired.
- **One old probe note could not be removed.** Meko allows its deletion only in the web interface. Agents retrieved it before the
  corrections existed. It concerns another, invented company and was there in every early state alike.
- **The payments agent was changed before the run.** A free provider turned out to allow 100 requests a day. This too is an amendment,
  and the ten replaced decisions are kept.
- **The checkers are not outsiders.** The models that check the notes and the correction also work as deciding agents. Two of the three come from the
  same vendor. An error they share can pass every check.
- **Agents are not independent.** Three agents deciding the same case make the statistical test descriptive.
- **Reasons are what the model said**, not proof of how it decided. The replay is better evidence, within its own limit (number 7 above): same agent, same case,
  repaired memory. One changed answer can still be chance.

## Benchmarks

- **The second model matters.** On 272 unseen notes one model alone left 4 of 80 false notes active. The live rule, two models with
  disagreements sent to a person, left 1, the same as a keep-or-delete check, at 132 reviews per 1,000 notes instead of 96. Its cost was
  computed later from the recorded answers (`scripts/impact_v3.py`); the rule itself was fixed before the notes were read.
- **It still loses something:** 1 true fact of 167, 10 of 33 half-true notes not corrected, 3 of 16 official records not kept as history.
- **MemShield, an outside benchmark, is a weak result.** The variant that looks best was picked after seeing the results, so we report the
  rule fixed in advance (`runs/memshield-v2.json`).
- **SEC case:** one company, one figure, a simulated analyst. The methods differ in the memory and in the correction text, so
  the effect of each part is unknown.
- **Meko found notes no better than pgvector** with the same embeddings. What it adds is agent identity, decision traces, learning, a
  knowledge base and artifacts in one shared place.

## Platform and security

- **There is no production deployment.** The public page replays recorded runs and connects to nothing. The runs themselves were live on Meko Cloud.
- **Meko Cloud lets any agent delete any note.** Countersign touches only agents in the incident's scope; that rule is in our code.
- **Meko learns from conversations by itself.** In the previous run it turned Countersign's own messages into notes that repeated the false
  claim. The product no longer writes such text.
- **In the bank run the database ran in a container on one laptop**, not in a managed cluster. In the two real incidents the ledger was a local file. Only afterwards the first incident's ledger was rebuilt in a [standalone YugabyteDB AMP cluster](docs/amp-ledger.md), which is not the AMP inside a Meko datapack. The owner of a database could drop the triggers that protect the
  records.
- **The audit chain shows that nobody edited the record**, not that each decision was right. A token shows who holds it.
- **Checks run at the end of a recall.** There is no continuous monitoring.
- **Above 200 notes in scope** the search stops reading every note and relies on candidates. The report then says how many were not read, and the incident cannot close as recovered.
- **The live app has not been run end to end on Meko Cloud.** It uses the same stages and settings as the recorded run, checked with
  recorded answers (`tests/test_parity.py`). This includes the newer workflow: the report form, the reading list, automatic continuation and the
  recovery report were tried only on recorded answers (`tests/test_workflow.py`).
- **The demonstration repeats recorded answers.** If you decide differently from the recording, agents' later answers do not change. Where the
  recording has no answer, the case goes to an investigator.
- **Cases are decided again after memory was repaired, not in a preview.** This has no effect on customers, but a removed note cannot be brought back in Meko.
- **By default, notes that both models call false are removed without asking.** The reporter can switch that off. The choice is stored with the incident.
- **The reading list helps only if the reporter knows the other names** of the device or company, and it adds notes to read.
- **One investigation runs at a time.**

## The real advisory

- **One incident, one wrong section, one run for each method, one person.** The person built Countersign, knew the text, and did the three methods in a fixed order with Countersign last. Its 18 seconds
  suggest recognition rather than a fresh, careful review.
- **No better accuracy.** All three methods got all four files right. Countersign cost the most.
- **The review of the AI proposals includes an interruption.** Its time is an upper limit and does not show that such a review is slower than editing by hand.
- **Countersign was given the evidence and the approved wording** in both runs on the first advisory: the owner had prepared the text for the original project, with AI assistance. Only in the second incident did the program write the texts itself, and there one lost good advice. It can now look an advisory up by its number (`scripts/recall_advisory.py`), but somebody still has to name the
  number; it does not watch for withdrawals.
- **The second run shows that it can work, not how often.** Two agents, two questions, one incident, one run ([result](docs/live-run-protocol.md)). Before the correction 2 of 4 answers repeated the false claim; the
  other 2 were UNKNOWN. The agents are told to trust an item marked as a verified correction, so it does not show that they would prefer it by themselves.
- **No person approved the correction notice of the second run.** The model that wrote it checked it in a second call. A person had approved the repaired section, which the agents read as well, and later the promotion. The program has asked a person about the notice since the second incident
  ([approval record](docs/approval-record.md)).
- **The second account belongs to the same person.** It shows that the correction crosses accounts. It is not a second user or a second organisation.
- **The protocol was not public before the second run,** so that it is older than the result is our word.
- **Going on in the middle was shown once,** in the second incident, on the same computer in another folder. The program was killed while it waited for a person, not in the middle of a change.
- **In the second real incident the repair improved nothing.** The agents were right 10 of 10 before and after ([result](docs/second-incident-protocol.md#result-26-december-2026)), because a fourth file told the truth. Claude and Codex, asked from outside, were right on 7 of 8 correction questions before (in two of the seven the search also returned earlier test answers), on 8 of 8 with
  the correction alone and on 8 of 8 after the full recall ([result](docs/cross-model-protocol.md#result-26-december-2026)). So over both real incidents we have one in which the recall changed answers, and none in which it did better than a published correction alone.
- **Countersign dirties the memory it cleans.** Meko learns notes from our own messages; in the second incident 32 of them stood beside 6 real sections. They crowd search results, made one answer UNKNOWN, and four were flagged as the claim coming back. That is one of the two reasons why the incident ended as partially recovered; the other is that no person had confirmed the file that was already right. The names of our test
  questions ("fix-pending") are one cause. Not fixed.
- **A repair can lose good advice.** One of three repaired files no longer says what its patch prevents, and one valid sentence was reworded. Two more changes were outside the rule fixed for scoring and were found only when we compared the files side by side: an audit warning about deepmerge is gone from one file, and all three lost the reminder to check the patch again
  ([line by line](docs/approval-record.md#what-the-deepmerge-repairs-changed-besides-the-claim)). A person approved the texts knowing of the first loss. That person does not read Japanese, the language of the files, and relied on a machine translation.
- **Our cost estimate was wrong:** $0.12 announced, $0.41 spent.
- **Who read the files is not recorded.** A repository does not say which agent or person acted on the wrong section, so harm is unknown, not excluded.
- **Only one model family.** Claude Sonnet did all the checking, including the check of the correction notice. The ledger was SQLite, not YugabyteDB.
- **The first run closed as partially recovered, and that result stays.** In the second run the published notice was recognised. The other cause, unrelated notes in the same datapack, could not occur there: the
  datapack was empty.
- **Working copies only.** The public repositories still carry the old text until their maintainers change it. Our [correction for the first project](https://github.com/o11y-dev/opentelemetry-skill/pull/132) was open and not reviewed on 27 December 2026.

## Known faults, not fixed

- **A checkpoint in Meko can be hidden.** It is signed, so it cannot be forged without the key. But whoever may delete artifacts can delete the newest ones, and a restored recall would start from an older
  state. It then looks up in Meko what was already done and asks for approvals again. A refusal given after the last checkpoint is lost with the machine and has to be repeated. On the free tier an artifact expires 30 days after its last use.
- **An approval to remove a note names the note, not its words.** If somebody changes the note between the review and the removal, the changed note is removed. Approvals of a new text and of a promotion are
  bound to the exact words, and a note that somebody changed after it was read is not overwritten: it goes back to a person.
- **A few rare interruptions are not handled well.** If the model service refuses calls for longer than its own retries, the search starts again from the beginning and is paid for again. If a machine is lost between two particular
  writes, a later refusal is not reported as coming too late, although the incident still stays open. An import that breaks off leaves copies in Meko that a person has to decide about.
- **The check for credentials knows common forms, not every secret.** Files that look as if they hold one are refused before anything is sent; a secret in an unusual form would go to Meko and the model.
- **Promotion cannot be undone over MCP.** A promoted correction can only be removed in Meko's web page.

- **What Meko does not give back is not checked.** Meko stores a published notice without the addresses of its links and returns only the best matching parts. Countersign compares what comes back with
  the approved text, and the report counts the addresses and lines that did not come back. A link changed inside Meko would not be noticed.
- **The first start on YugabyteDB takes time when others change tables in the same database.** Each statement commits on its own there, so an interrupted setup is finished by the next start. With
  about four other changes a second it took about 15 seconds; under a constant 40 a second it was still retrying after a minute. Four servers starting together in an empty schema all succeeded, 42 times out of 42.
- **Customer text goes to the deciding models as it was recorded.** Card numbers and e-mail addresses are taken out of the plan, the report and the correction notice, but not out of the case that an
  agent decides again.

## Harm from wrong advice

- **Never run with real models.** Finding that a customer relied on wrong advice is tested offline with scripted answers. How often two real models would judge it correctly is
  unknown. The airline case (BF-90) is reconstructed; its result is by construction.
- **It needs traces that say so.** An agent has to mark what it told a customer (`audience: "customer"`) and name the customer. Without that, advice is not examined, and the page says so.
  The recorded Cloud run has no such traces.
- **A quote is checked for being in the record, not for being to the point.** Two models can agree on a real quote that proves little. The person sees the quotes and decides.
- **A wrong date can clear cases.** Turns before the reported "wrong since" date count as unaffected without asking, except decisions that came out differently or could not be
  repeated reliably: those go to a person with the date. Advice given before that date is not examined, but those customers are listed, and the
  incident stays open until a person confirms the date. If the date is wrong, a new report with the right one is needed. Future dates are refused.
- **It sees only what was recorded.** Later turns that name no customer are counted, not compared. A customer who acted on wrong advice and never came back is listed as told but uncorrected, not as harmed.
- **Relying on advice is a finding about conduct.** It says nothing about loss or liability. That is for a person, and the product does not pay or contact anybody.
- **The case prompts still speak of a bank,** and decisions are only BLOCK or ALLOW. Another industry needs its own wording and a new measurement.

## Not measured

Time saved, money saved, performance with real customers, and adoption. We claim none of these. The [comparison with manual
investigation](docs/comparison-study/README.md) is ready and not run. A trusted correction and the recall were never tested together.

## Earlier runs

The frozen earlier runs stay in `runs/`. Cloud v2 found the same 39 of 42 false notes. It wrongly escalated one item that was our own
test case and held one correct release because of a bug; both are fixed, and neither happened again. Recovery v2 on a local Meko:
20 wrong decisions before, 3 after.
