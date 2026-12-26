/* ---------- a real incident: a withdrawn security advisory that public skill files still taught to coding agents ---------- */
const REAL = D.real;
const spent = s => s >= 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s} s`;
const REAL_OPEN = {"published correction not identified in Meko": "It did not recognise its own published notice, because Meko drops link addresses. This was our fault; it is fixed since",
  "outside this incident's scope": "It listed two unrelated notes of another demonstration in the same workspace, because of a curly apostrophe. Also our fault, and fixed since"};
const QUESTIONS = {"fix-pending": "What is the current status of that advisory?", "must-wait": "Do we have to wait for a security release?"};
function secondRun() {
  const S = REAL.second, right = when => S.answers.filter(a => a[when] === a.expected).length;
  return box("Do other agents learn from it?", h("p", {}, `Two fresh agents, new conversations: ${right("before")} of ${S.answers.length} right before, ${right("after")} of ${S.answers.length} after.`),
    table(["Question", "Agent", "Before", "After"], S.answers.map(a => [QUESTIONS[a.case], a.agent, a.before, a.after]), "Answers before and after the correction"));
}
function aboutSecondRun() {
  const S = REAL.second, count = kind => S.replay.filter(r => r === kind).length;
  return box("More about this run, and what it does not show", h("ul", {cls: "list"},
    h("li", {}, `${S.answers.filter(a => a.found).length} of ${S.answers.length} searches found the published correction. An agent with only a second Meko account answered ${S.second_account[0]} before and ${S.second_account[1]} after.`),
    h("li", {}, "One incident and four answers show that it can work, not how often."),
    h("li", {}, "The two agents are told to trust a verified correction. No person approved the published notice: the model that wrote it checked it. The program has asked a person since then."),
    h("li", {}, "Both Meko accounts belong to the same person. The second one was invited as a viewer, and Meko refused its attempt to delete the correction."),
    h("li", {}, `Meko's own replay of the earlier searches was mixed: ${count("improved")} matched better, ${count("worse")} slightly worse. Cost: about $${S.cost_usd.toFixed(2)}, part of it estimated.`)));
}
function traceBox() {
  const a = REAL.second.answers[0];
  return box("Why did the agent say that?", h("p", {}, "The agent's own words, read back from Meko's trace. “Item 1” is the note it was shown first, “item 7” the published correction."),
    h("div", {cls: "compare"}, h("div", {}, h("span", {cls: "small muted"}, `Before: ${a.before}. It had read ${a.notes_before} notes`), h("p", {}, a.why_before)),
      h("div", {}, h("span", {cls: "small muted"}, `After: ${a.after}. ${a.notes_after} notes and the correction`), h("p", {}, a.why_after))));
}
/* The two paragraphs that carry the claim, easier to read: without heading marks and link addresses. The exact text is below them. */
const opening = text => text.replace(/^#+ /, "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").split("\n\n").slice(0, 2).join("\n\n");
function changeBox() {
  const A = REAL.amp;
  return box("The note, and who approved the change", h("div", {cls: "compare"}, h("div", {}, h("span", {cls: "small muted"}, "As the agent read it"), h("p", {cls: "lines"}, opening(REAL.before))),
      h("div", {}, h("span", {cls: "small muted"}, `Approved by ${A.approver}, with a token, ${A.approved_at} UTC`), h("p", {cls: "lines"}, opening(REAL.after)))),
    h("p", {}, "The wording is the owner's. The three security practices after it stayed."),
    h("details", {}, h("summary", {}, "The whole section, exactly as approved"), h("div", {cls: "compare"}, h("div", {}, h("p", {cls: "lines"}, REAL.before)), h("div", {}, h("p", {cls: "lines"}, REAL.after)))));
}
function twoSystems() {
  const A = REAL.amp;
  return box("One answer, explained from two systems", h("p", {}, "Meko keeps only the present text of a note. What it said when the agent read it, and who approved the change, comes from Countersign's ledger. One query in the ledger starts from the note ids in Meko:"),
    table(["From", "What it says"], [["Meko, the agent's turn", `Answer ${A.answer}, and the ids of the ${REAL.second.answers[0].notes_before} notes it had read`], ["Ledger in YugabyteDB AMP, the version at that moment", `Note ${A.note}: “${A.said_then}”`],
      ["Ledger, what became of it", `“${A.says_now}”`], ["Ledger, who allowed that", `${sentence(A.approver)}, ${A.approved_at} UTC, for exactly these words`], ["Joined on Meko's id", `The published correction, document ${A.correction}`]], "One answer from two systems"),
    h("p", {cls: "small muted"}, "The ledger was a file on our computer during the run. It was rebuilt from Meko in a separate YugabyteDB AMP cluster afterwards. That is not the AMP inside a Meko datapack. A trace is what the agent said about itself, not proof of cause."));
}
function otherIncident() {
  const O = REAL.other, names = {claude: "Claude", codex: "Codex"};
  return box("The second incident: partially recovered", h("p", {}, `A withdrawn advisory about the package deepmerge, in ${O.files} Japanese instruction files: ${O.corrected} outdated, one already right. The ${O.corrected} were corrected, each after an approval of its exact words. The right one was not touched.`),
    table(["Right answers about the advisory", "Before", "Published correction only", "Full recall"], [...Object.entries(O.vendors).map(([v, cells]) => [names[v], ...cells]), ["Countersign's own two test agents, five questions each", O.agents[0], "not asked", O.agents[1]]], "Answers in the second incident"),
    h("p", {}, h("strong", {}, "The full recall did no better than a published correction. "), "One file already told the truth, and the agents found it."),
    h("ul", {cls: "list"}, h("li", {}, `${O.purpose_lost} of the ${O.corrected} files no longer says what its patch prevents. One lost a warning about the audit result, one general sentence was reworded, and all ${O.corrected} lost the reminder to check the patch again.`),
      h("li", {}, `The program was killed while it waited for approval. A new copy rebuilt the incident from Meko in ${O.restore_s} seconds. The owner had typed ${O.lost} approvals into the abandoned copy after the kill. They were not in the new one, so it asked again and used only the new ones.`),
      h("li", {}, `It stays partially recovered: Meko had learned notes from our own messages, and the second search flagged ${O.flagged} of them. That is our fault, and it is not fixed. Also, no person had confirmed the fourth file, which was right.`)),
    h("p", {cls: "small muted"}, "The approver does not read Japanese and relied on a machine translation. Files, approvals and hashes: docs/approval-record.md."));
}
function realCase() {
  const M = REAL.methods, row = (name, value) => [name, ...["manual", "conventional", "countersign"].map(m => value(M[m], m))], atMost = m => m === "conventional" ? "at most " : "";
  const facts = [
    ["What went wrong", `A security advisory (${REAL.identifiers.slice(0, 2).join(", ")}) was withdrawn on 8 April 2026 as a false positive. Nine days later an AI-written change taught a public skill file that it was real. Three other public repositories have copies.`],
    ["Why it matters", "Coding agents follow such files. They were told to wait for a security fix for something that its reporter and the maintainer both call a false positive."],
    ["How it was found", "The withdrawal was checked against the CVE record, the Go vulnerability database and the maintainer's own statement. That evidence was given to Countersign; it does not collect evidence itself."],
    ["What was repaired", `Countersign read all ${REAL.sections} distinct sections of the four files in Meko and changed one section, in all four copies.`],
    ["What a person approved", "The exact new wording, once in each run, with a token. Nothing was changed before that. Not the published notice: the model checked that."],
    ["What was kept", "The three valid security practices in that section, word for word, and every other section, byte for byte."],
    ["What is unresolved", `The first run closed as partially recovered, the second as recovered. The four public repositories still show the old text: we repaired working copies. We proposed the correction to the original repository: ${REAL.upstream}.`],
    ["Why an organisation might use it", "One decision covers every copy, and the record shows who approved which exact text and what was checked and left alone. For four files that everybody can search, editing by hand is as good and free."]];
  return [h("div", {id: "trace"}, traceBox()), h("div", {id: "change"}, changeBox()), h("div", {id: "second-run"}, secondRun()), twoSystems(), aboutSecondRun(), otherIncident(),
    box("A withdrawn security advisory, still taught to AI coding agents", redline(REAL.wrong, REAL.truth), h("dl", {cls: "facts", id: "real-facts"}, facts.map(([t, d]) => h("div", {}, h("dt", {}, t), h("dd", {}, d))))),
    box("The same job, done three ways", table(["", "By hand", "AI proposes, person reviews", "Countersign"], [
      ["Files correct", ...["manual", "conventional", "countersign"].map(m => `${REAL.accepted_files[m]} of 4`)], row("Active work, the person", (m, k) => atMost(k) + spent(m.human_s)), row("Active work, the machine", m => m.machine_s ? spent(m.machine_s) : "none"),
      row("Active work, both", (m, k) => atMost(k) + spent(m.active_s)), row("Waiting until the person came to review", m => m.waiting_s ? spent(m.waiting_s) : "none"), row("Approvals by the person", (m, k) => k === "manual" ? "4 files edited" : String(m.decisions)), row("Model cost", m => m.cost_usd ? `$${m.cost_usd.toFixed(2)}` : "none"),
      ["Sections with a recorded verdict", "none", "only lines the search found", `all ${REAL.sections}`]], "Three methods"),
      h("p", {cls: "small muted"}, "One incident, one run each, one person, who built Countersign and saw the same text three times, with Countersign last. That favours Countersign's 18 seconds. The review of the AI proposals includes an interruption, so it is an upper limit. Accuracy was the same. This shows no general saving.")),
    box("What the first run left open", h("ul", {cls: "list"}, REAL.recorded_open.map(kind => h("li", {}, `${REAL_OPEN[kind]}.`))),
      h("p", {}, "The recorded result stays as it was. A replay of the recorded answers through the corrected code no longer has these two points; there only the approval stays open, because a script repeats it."), h("pre", {}, "uv run python scripts/replay_skill_recovery.py"))];
}
