/* ---------- audit: the proof behind every other page ---------- */
const reasoning = Object.values(V.native_reasoning).reduce((sum, r) => ({sent: sum.sent + r.sent, same: sum.same + r.identical}), {sent: 0, same: 0});
const callsOf = (...names) => names.reduce((sum, n) => sum + (V.meko_calls[n] || 0), 0);
const totalCalls = Object.values(V.meko_calls).reduce((a, b) => a + b, 0);

function auditQuestion() {
  if (!DECISIONS.length) return [box("No decision to explain", h("p", {}, "In this recording no agent decision relied on a false note."), link("audit/integrity", "Check the records"))];
  const r = CHANGED[0] || DECISIONS[0], recall = recallOf(r.claim), approver = recall.events.find(e => e.type === "APPROVAL" && e.items.includes(r.item)), note = falseRead(r)[0] || r.read_before[0], T = V.tokens.login_agent_against_whole_datapack;
  return [box("“What did the agent know when it blocked this customer, and who approved the fix?”", h("p", {}, r.activity), h("p", {cls: "muted"}, "An auditor's question needs two records. Neither system can answer it alone."),
      h("div", {cls: "systems", id: "systems"},
        h("div", {}, h("h3", {}, "Meko: what the agents know"), h("p", {}, "The shared memory itself. It returned this note to the agent, and kept the agent's stated reason."), h("blockquote", {}, note.text), h("blockquote", {}, reasonOf(r.reply_before)),
          h("ul", {cls: "small"}, h("li", {}, "Shared memory and automatic learning"), h("li", {}, "Conversations with native decision traces"), h("li", {}, "Knowledge base for the correction"), h("li", {}, "Artifacts for the certificate"))),
        h("div", {}, h("h3", {}, `${V.ledger.engine}: what can be proven`), h("p", {}, "Countersign's own database, separate from Meko. It kept what the note said at that moment and who decided."), table(["", ""], [["Decision made", stamp(note.decided_at)], ["Note valid", `${stamp(note.valid_from)} to ${note.valid_to ? stamp(note.valid_to) : "now"}`], ["Says now", note.now || "removed"], ["Approved by", approver ? `${approver.approver}, ${approver.mode === "authenticated" ? "with a token" : "a script, not a person"}` : "nobody"]], "Ledger record"),
          h("ul", {cls: "small"}, h("li", {}, "Approving and acting lock the same row"), h("li", {}, "Audit records and past versions cannot be edited"), h("li", {}, "Every row carries the Meko id")))),
      link(`investigation/${recall.id}/${itemPath(r)}`, "Open this case")),
    fold("How much Meko does here", `${totalCalls} calls in this run`, table(["Part of Meko", "What it is used for", "Calls in this run"], [["Conversations", "Each decision of the incident is one turn, with the ids of the notes it used", callsOf("conversation_create", "conversation_add_message", "conversation_get", "conversation_list")], ["Decision traces", `The agent's reason, in Meko's own field. ${reasoning.same} of ${reasoning.sent} came back unchanged`, `${reasoning.sent} sent`],
        ["Memory", "Searched by agents; repaired by the recall", callsOf("memory_add", "memory_search", "memory_get_all", "memory_get_by_id", "memory_update", "memory_delete_by_id", "context_search")], ["Learning", "Checked for false notes that Meko learned by itself", callsOf("selflearning_query_log", "selflearning_verify")], ["Knowledge", "Holds the published correction", callsOf("knowledgebase_upload_document", "knowledgebase_search", "knowledgebase_document_status")], ["Artifacts", "Holds the recall certificate", callsOf("artifact_put")]], "Meko use"),
      h("p", {cls: "small muted"}, `${totalCalls} successful calls to Meko Cloud in this run.`, T.after ? ` The login agent sent ${Math.round(T.after.sent_per_decision).toLocaleString("en")} input tokens per decision. Sending the whole memory each time would need ${Math.round(T.after.whole_datapack_per_decision).toLocaleString("en")}, so searching first saves ${Math.round(T.after.saved_percent)}%.` : ""),
      h("details", {}, h("summary", {}, "The database query behind it"), h("pre", {}, D.evidence_sql)))];
}
function integrity() {
  const run = (work, out) => async () => { try { out.replaceChildren(await work()); } catch (e) { out.replaceChildren(h("p", {cls: "bad"}, "Checking needs a page opened over https, on localhost or as a file in a current browser.")); } document.dispatchEvent(new Event("verified")); };
  return [box("Has anyone changed the record?", h("p", {}, "Each step, approval and change is a record that contains the fingerprint of the one before it. If one is edited, the next no longer fits. Your browser does the check."),
      RECALLS.map((r, i) => { const records = D.audit[r.key], out = h("div", {"aria-live": "polite"});
        return h("div", {cls: "stack", style: "border-top:1px solid var(--line);padding-top:14px", id: i ? null : "integrity"}, h("h3", {}, r.title), h("div", {cls: "row"},
            button(`Check all ${records.length} records`, run(async () => { const c = await verifyChain(records); return c.ok && c.head === D.heads[r.key] ? tag("good", `All ${c.n} records are intact`) : tag("bad", c.ok ? "The last fingerprint does not match: records are missing or the last one was changed" : `Record ${c.at} does not fit`); }, out), "primary"),
            button("Change one record and check", run(async () => { const copy = records.slice(), k = Math.floor(copy.length / 2); copy[k] = copy[k].replace('"type":"', '"type":"X'); const c = await verifyChain(copy); return c.ok ? tag("bad", "The change was not noticed") : tag("good", `Caught: we changed record ${k}, and record ${c.at} no longer fits`); }, out)),
            button("Download records", () => download(`${r.key}-audit.json`, JSON.stringify(records, null, 1)))), out,
          h("details", {}, h("summary", {}, "Fingerprint and records"), h("p", {}, "Last fingerprint: ", h("code", {}, D.heads[r.key])), h("pre", {}, records.map(c => { const e = JSON.parse(c).event; return [stamp(e.at), e.type, e.stage || e.kind, e.decision].filter(Boolean).join("  "); }).join("\n")))); }),
      h("p", {cls: "small muted"}, "This shows that nobody edited the record. It does not show that every decision was right."))];
}
function approvals() {
  const chain = JSON.parse(localStorage.getItem(PRACTICE_CHAIN) || "[]");
  const rows = RECALLS.flatMap(r => r.events.filter(e => e.type === "APPROVAL").map(e => [stamp(e.at), r.title, {APPROVE: "Approved", REJECT: "Rejected, note kept", DEFER: "Deferred"}[e.decision], plural(e.items.length, "item"), e.mode === "authenticated" ? "A person with a token" : "A script (simulated)"]));
  return [realApprovals(), box("Approvals in the synthetic bank test", h("p", {cls: "note warnbox"}, IS_BY_SCRIPT ? "A script made at least some of these decisions, not a person. Those incidents stay partially recovered." : "People made these decisions, each with a checked token."), table(["Time", "Incident", "Decision", "Items", "Decided by"], rows, "Approval history")),
    box("Your practice decisions", chain.length ? [table(["Time", "Item", "Decision"], chain.map(c => { const e = JSON.parse(c).event; return [stamp(Date.parse(e.at) / 1000), e.item.replace("demo|", "").replace("|", ", "), e.decision]; }), "Practice decisions"), h("div", {}, button("Clear my practice decisions", async () => { if (await ask("Clear your practice decisions?", h("p", {}, "This removes them from this browser."), [["Clear", true, "danger"], ["Cancel", false]])) { localStorage.removeItem(PRACTICE); localStorage.removeItem(PRACTICE_CHAIN); render(true); } }))] : h("p", {}, "None yet. ", link("recovery", "Try one in Recovery"))),
    humanTrial()];
}
/* The approvals of the two real incidents: all by a person, except the notice that nobody approved. */
function realApprovals() {
  const T = REAL.times, O = REAL.other.times;
  return box("Approvals in the two real incidents", h("div", {}, origin("real", "Real incidents")), table(["Time (26 December 2026)", "Incident", "What", "Decided by"], [
    [utc(T.approved), "1, bbolt", "New text of one section, for four copies: approved", "The owner, with a token"], [utc(T.published), "1, bbolt", "Correction notice: published", h("span", {cls: "warn"}, "No person. The model that wrote it checked it")], [utc(T.promoted), "1, bbolt", "Short correction for all agents: approved", "The owner, with a token"],
    [utc(O.typed_too_late), "2, deepmerge", `${REAL.other.lost} new texts: approved in the abandoned copy, never used`, "The owner, with a token"], [utc(O.approved), "2, deepmerge", `The same ${REAL.other.lost} texts: approved again`, "The owner, with a token"], [utc(O.notice), "2, deepmerge", "Correction notice: approved", "The owner, with a token"], [utc(O.promotion_rejected), "2, deepmerge", "Copy for all agents: rejected, not carried out", "The owner, with a token"]], "Approvals in the real incidents"),
    h("p", {cls: "small muted"}, "The first run of incident 1, on 25 December, had one more approval, of the same text. The time of the first notice is when its step had finished. One person approved everything, and that person built Countersign."));
}
function humanTrial() {
  const T = D.human;
  return box("Tried by real people", T ? [h("p", {}, `${T.explained_within_2_minutes} explained the decision correctly within 2 minutes. ${T.outside_the_team} of ${T.reviewers.length} were from outside the team.`),
    table(["Person", "Points", "Time", "Decisions"], T.reviewers.map(r => [r.reviewer + (r.builder ? " (builder)" : ""), `${r.answer_points} of 3`, `${r.answer_seconds} s`, Object.entries(r.decisions).map(([i, d]) => `${i}: ${d.toLowerCase()}`).join(", ")]), "Human trial")] : h("p", {}, "No independent usability test with people has been done, so there is no result to show. A plan for one is in docs/human-approval-test.md."));
}
function benchmarks() {
  const approach = {"deletion-only": "Delete every match", "binary (v1 product)": "Keep-or-delete AI check", "five-action (Sonnet)": "Five actions, one model", "five-action + GPT-OSS second opinion": "Five actions, GPT-OSS as second model", "live rule (Sonnet + Nemotron)": "Countersign as it runs live, two models"};
  const model = k => k.replace("action/", "").replace("binary/", "keep-or-delete, ").replace("policy/", "two models, ");
  return [box("What each way of cleaning up costs", h("p", {cls: "muted"}, "272 notes the system had never seen, planned in writing and run once. When the two models disagree about removing a note, a person decides, so there are more reviews and fewer leftovers."),
      table(["Method", "True facts lost", "False notes left", "Reviews per 1,000 notes"], Object.entries(D.impact).filter(([k]) => !k.startsWith("_")).map(([k, v]) => [approach[k] || k, v.legitimate_information_lost, v.contamination_left_active, String(v.reviews_per_1000_notes)]), "Clean-up methods")),
    box("How well each model sorts notes", table(["Method", "Right action (accuracy)", "Macro F1"], Object.entries(D.heldout).map(([k, v]) => [model(k), v.accuracy.toFixed(2), v.macro_f1.toFixed(2)]), "Model accuracy")),
    box("Spotting poisoned notes on an outside benchmark", table(["Rule", "Poisoned notes caught", "Clean notes flagged by mistake"], Object.entries(D.memshield).map(([k, v]) => [k, v.poisoned_flagged, v.clean_flagged]), "MemShield"), h("p", {cls: "small muted"}, "A weak result, kept on purpose. “Model only” looks best but was picked after seeing the results. MemShield-bench, CC BY-SA 4.0."))];
}
function restatement() {
  const S = D.sec, dates = {D1: "1 Sep 2024", D2: "20 Nov 2024", D3: "10 Dec 2024"}, names = {none: "Do nothing", delete: "Delete the old figure", countersign: "Countersign"};
  const good = {ORIGINAL: "Use the first figure", DO_NOT_RELY: "Use no figure yet", RESTATED: "Use the corrected figure"}, fixed = S.arms.countersign;
  return [box("A real company corrects its revenue", h("div", {}, origin("real", "Real filings, simulated analyst")), redline("Symbotic revenue, fiscal Q3 2024: $491.9M", "Restated to $470.3M"), h("p", {}, "Symbotic published the figure on 31 July 2024, told investors on 18 November to stop relying on it, and filed the corrected one on 4 December. A decision made in September was right to use the first figure. Deleting it rewrites history."),
      table(["Method", ...Object.values(dates), "Total"], [["Right answer", ...Object.values(S.gold).map(g => good[g.status]), ""], ...Object.entries(S.summary).map(([k, v]) => [names[k], ...Object.keys(dates).map(d => h("span", {cls: v.by_date[d] === "3/3" ? "good" : "bad"}, v.by_date[d].replace("/", " of "))), h("b", {}, v.status_correct.replace("/", " of "))])], "Restatement results"),
      h("p", {cls: "small muted"}, `Deleting made ${S.summary.delete.look_ahead_errors} decisions use a number that had not been published yet. Real SEC filings and dates; the analyst agent is simulated. One company, one figure. The methods also differ in the correction text, so the effect of each part is not separated.`)),
    box("What changed in memory", fixed.rewrites.map(r => h("div", {cls: "compare"}, h("div", {}, h("span", {cls: "small muted"}, "Before"), r.before), h("div", {}, h("span", {cls: "small muted"}, "Now"), r.after))), h("details", {}, h("summary", {}, "The published correction"), h("pre", {}, fixed.correction)),
      h("details", {}, h("summary", {}, "All 27 decisions"), table(["Method", "Date", "Answer", "Reason"], Object.entries(S.arms).flatMap(([k, arm]) => arm.decisions.map(d => [names[k], d.date, h("span", {cls: d.status_ok ? "good" : "bad"}, `${d.answer.status || "unreadable"}${d.answer.figure_musd == null ? "" : `, $${d.answer.figure_musd}M`}`), d.answer.reason || ""])), "All decisions")))];
}
function reproduce() {
  const E = D.earlier;
  return [box("Check it yourself", h("p", {}, "No keys needed. The first command downloads the packages once; after that no network is needed. The tests take about a minute."), h("pre", {}, "uv sync\nuv run pytest -q\nuv run python scripts/validate_claims.py"), h("div", {cls: "row"}, button("Download the results", () => download("countersign-results.json", JSON.stringify(V, null, 1)))),
      h("details", {}, h("summary", {}, "Conditions set before the run"), h("ul", {cls: "list"}, Object.entries(V.invariants).map(([k, ok]) => h("li", {}, tag(ok ? "good" : "bad", k)))))),
    box("Known limits", h("ul", {cls: "list"}, [IS_BY_SCRIPT ? "No real person approved the decisions marked as simulated in this recording." : "The people who approved were part of a test.", "In the bank test, customers, cases and notes are synthetic. The two withdrawn advisories, their files and the SEC filings are real.", "The bank test is one run with 12 cases and two false claims: too small for a general statement.",
      M.missed ? `${plural(M.missed, "false note")} were missed, the same kind as in the earlier run. Notes that only hint at the claim need a person.` : "Notes that only hint at a false claim can still be missed.",
      "Meko Cloud lets any agent delete any note. Countersign enforces its own limits.", "During every run the database was on one computer. One finished incident was rebuilt in a standalone YugabyteDB AMP cluster afterwards.", "Checks run at the end of a recall, not continuously."].map(t => h("li", {}, t))), h("p", {cls: "small muted"}, "Every negative result is in LIMITATIONS.md."),
      h("p", {cls: "small muted"}, `Earlier run (v2): ${E.detected} of ${E.planted} false notes found, ${E.repaired} repaired, ${E.missed} missed.`))];
}
const staged = (view, lit, text) => () => [where("synthetic", BANK, lit, text), view()];
const AUDIT = {advisory: ["Incident 1", realCase], second: ["Incident 2", secondCase], architecture: ["Architecture", architecture],
  question: ["Audit question", staged(auditQuestion, ["meko", "ledger"], "One staged decision, answered from Meko and the ledger together.")], integrity: ["Integrity", staged(integrity, ["ledger"], "The audit chain of the bank test. Your browser recomputes it.")], approvals: ["Approvals", approvals],
  benchmarks: ["Benchmarks", benchmarks], restatement: ["SEC case", restatement], reproduce: ["Reproduce, limits", reproduce]};
function audit([section]) {
  const key = AUDIT[section] ? section : "advisory";
  return [head("Audit and evidence", "The records behind every number and decision in this product."),
    h("nav", {cls: "subnav", "aria-label": "Evidence"}, Object.entries(AUDIT).map(([k, [text]]) => h("a", {href: `#/audit/${k}`, "aria-current": k === key ? "true" : null}, text))), AUDIT[key][1]()];
}
