/* ---------- real incident 1: a withdrawn security advisory that public skill files still taught to coding agents ---------- */
const REAL = D.real;
const spent = s => s >= 60 ? `${Math.floor(s / 60)} min ${s % 60} s` : `${s} s`;
const REAL_OPEN = {"published correction not identified in Meko": "It did not recognise its own published notice, because Meko drops link addresses. This was our fault; it is fixed since",
  "outside this incident's scope": "It listed two unrelated notes of another demonstration in the same workspace, because of a curly apostrophe. Also our fault, and fixed since"};
const QUESTIONS = {"fix-pending": "What is the current status of that advisory?", "must-wait": "Do we have to wait for a security release?"};
const moments = rows => h("ol", {cls: "time"}, rows.map(([at, cls, title, ...body]) => h("li", {cls}, h("time", {}, at), h("div", {}, h("h3", {}, title), body))));

function secondRun() {
  const S = REAL.second, right = when => S.answers.filter(a => a[when] === a.expected).length;
  return box("What agents say now", h("p", {}, `Two fresh agents, new conversations: ${right("before")} of ${S.answers.length} right before, ${right("after")} of ${S.answers.length} after.`),
    table(["Question", "Agent", "Before", "After"], S.answers.map(a => [QUESTIONS[a.case], a.agent, h("span", {cls: "verdict bad"}, a.before), h("span", {cls: "verdict good"}, a.after)]), "Answers before and after the correction"),
    h("p", {cls: "small muted"}, "Before: two wrong, two “unknown”. The agents are told to trust a verified correction, but not that there is one."));
}
function aboutSecondRun() {
  const S = REAL.second, count = kind => S.replay.filter(r => r === kind).length;
  return fold("What this run does not show", "", points([
    `${S.answers.filter(a => a.found).length} of ${S.answers.length} searches found the published correction. An agent with only a second Meko account answered ${S.second_account[0]} before and ${S.second_account[1]} after.`,
    "One incident and four answers show that it can work, not how often.",
    "The two agents are told to trust a verified correction. No person approved the published notice: the model that wrote it checked it. The program has asked a person since then.",
    "Both Meko accounts belong to the same person. The second one was invited as a viewer, and Meko refused its attempt to delete the correction.",
    `Meko's own replay of the earlier searches was mixed: ${count("improved")} matched better, ${count("worse")} slightly worse. Cost: about $${S.cost_usd.toFixed(2)}, part of it estimated.`]));
}
function traceBox() {
  const a = REAL.second.answers[0];
  return box("Why did the agent say that?", h("p", {}, "The agent's own words, read back from Meko's trace. “Item 1” is the note it was shown first, “item 7” the published correction."),
    h("div", {cls: "compare is-change"}, h("div", {}, h("span", {cls: "small muted"}, `Before the repair, after reading ${a.notes_before} notes`), h("span", {cls: "answer bad"}, a.before), h("p", {}, `“${a.why_before}”`)),
      h("div", {}, h("span", {cls: "small muted"}, `After the repair, with ${a.notes_after} notes and the correction`), h("span", {cls: "answer good"}, a.after), h("p", {}, `“${a.why_after}”`))),
    h("p", {cls: "small muted"}, "A trace is what the agent said about itself. It is not proof of cause."));
}
/* The two paragraphs that carry the claim, easier to read: without heading marks and link addresses. The exact text is below them. */
const opening = text => text.replace(/^#+ /, "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").split("\n\n").slice(0, 2).join("\n\n");
function changeBox() {
  const A = REAL.amp;
  return box("The note, and who approved the change", h("div", {cls: "compare is-change"}, h("div", {}, h("span", {cls: "small muted"}, "As the agent read it"), h("p", {cls: "lines"}, opening(REAL.before))),
      h("div", {}, h("span", {cls: "small muted"}, `Approved by ${A.approver}, with a token, ${A.approved_at} UTC`), h("p", {cls: "lines"}, opening(REAL.after)))),
    h("p", {}, "The owner had prepared this wording for the original project, with AI help. Countersign put it in, and the three security practices after it stayed."),
    h("details", {}, h("summary", {}, "The whole section, exactly as approved"), h("div", {cls: "compare"}, h("div", {}, h("p", {cls: "lines"}, REAL.before)), h("div", {}, h("p", {cls: "lines"}, REAL.after)))));
}
function firstTimeline() {
  const T = REAL.times;
  return box("26 December 2026, step by step", moments([
    [utc(T.searched), "is-bad", `${REAL.sections} sections searched, one false`],
    [utc(T.first_answers), "is-bad", "Two agents had answered", h("p", {cls: "muted"}, "0 of 4 right")],
    [utc(T.approved), "is-person", "A person approved the new text", h("p", {cls: "muted"}, "Fingerprint ", h("code", {}, T.text_hash))],
    [utc(T.changed), "is-good", "The section changed in Meko"],
    [utc(T.published), "", "The correction notice was published", h("p", {cls: "muted"}, "Checked by the model that wrote it, not by a person")],
    [utc(T.asked_again), "is-good", "The agents had answered again", h("p", {cls: "muted"}, "4 of 4 right")],
    [utc(T.promoted), "is-person", "A person approved a short correction for all agents"],
    [utc(T.copies), "is-good", "Four working copies were written"]]), h("p", {cls: "small muted"}, "From runs/live-recall-2.json and runs/approvals.json. A step carries the time at which it was finished."));
}
function twoSystems() {
  const A = REAL.amp;
  return fold("One answer, explained from two systems", "Meko and the ledger in YugabyteDB AMP", h("p", {}, "Meko keeps only the present text of a note. What it said when the agent read it, and who approved the change, comes from Countersign's ledger. One query in the ledger starts from the note ids in Meko:"),
    table(["From", "What it says"], [["Meko, the agent's turn", `Answer ${A.answer}, and the ids of the ${REAL.second.answers[0].notes_before} notes it had read`], ["Ledger in YugabyteDB AMP, the version at that moment", `Note ${A.note}: “${A.said_then}”`],
      ["Ledger, what became of it", `“${A.says_now}”`], ["Ledger, who allowed that", `${sentence(A.approver)}, ${A.approved_at} UTC, for exactly these words`], ["Joined on Meko's id", `The published correction, document ${A.correction}`]], "One answer from two systems"),
    h("p", {cls: "small muted"}, "The ledger was a file on our computer during the run. It was rebuilt from Meko in a separate YugabyteDB AMP cluster afterwards. That is not the AMP inside a Meko datapack. A trace is what the agent said about itself, not proof of cause."));
}
function background() {
  const facts = [
    ["What went wrong", `A security advisory (${REAL.identifiers.slice(0, 2).join(", ")}) was withdrawn on 8 April 2026 as a false positive. Nine days later an AI-written change taught a public skill file that it was real. Three other public repositories have copies.`],
    ["Why it matters", "Coding agents follow such files. They were told to wait for a security fix for something that its reporter and the maintainer both call a false positive."],
    ["How it was found", "The withdrawal was checked against the CVE record, the Go vulnerability database and the maintainer's own statement. That evidence was given to Countersign; it does not collect evidence itself."],
    ["What was repaired", `Countersign read all ${REAL.sections} distinct sections of the four files in Meko and changed one section, in all four copies.`],
    ["What a person approved", "The exact new wording, once in each run, with a token. Nothing was changed before that. Not the published notice: the model checked that."],
    ["What was kept", "The three valid security practices in that section, word for word, and every other section, byte for byte."],
    ["What is unresolved", [`The first run closed as partially recovered, the second as recovered. The four public repositories still show the old text: we repaired working copies. We proposed the correction to the original repository: `, outside(UPSTREAM, REAL.upstream), "."]],
    ["Why an organisation might use it", "One decision covers every copy, and the record shows who approved which exact text and what was checked and left alone. For four files that everybody can search, editing by hand is as good and free."]];
  return fold("Background: what happened, and what is unresolved", "", redline(REAL.wrong, REAL.truth), h("dl", {cls: "facts", id: "real-facts"}, facts.map(([t, d]) => h("div", {}, h("dt", {}, t), h("dd", {}, d)))));
}
function threeWays() {
  const M = REAL.methods, methods = ["manual", "conventional", "countersign"], row = (name, value) => [name, ...methods.map(m => value(M[m], m))], atMost = m => m === "conventional" ? "at most " : "";
  return fold("The same job, done three ways", "by hand, AI with review, Countersign", table(["First run", "By hand", "AI proposes, person reviews", "Countersign"], [
      ["Files correct", ...methods.map(m => `${REAL.accepted_files[m]} of 4`)], row("Active work, the person", (m, k) => atMost(k) + spent(m.human_s)), row("Active work, the machine", m => m.machine_s ? spent(m.machine_s) : "none"),
      row("Active work, both", (m, k) => atMost(k) + spent(m.active_s)), row("Waiting until the person came to review", m => m.waiting_s ? spent(m.waiting_s) : "none"), row("Approvals by the person", (m, k) => k === "manual" ? "4 files edited" : String(m.decisions)), row("Model cost", m => m.cost_usd ? `$${m.cost_usd.toFixed(2)}` : "none"),
      ["Sections with a recorded verdict", "none", "only lines the search found", `all ${REAL.sections}`]], "Three methods"),
    h("p", {cls: "small muted"}, "One incident, one run each, one person, who built Countersign and saw the same text three times, with Countersign last. That favours Countersign's 18 seconds. The review of the AI proposals includes an interruption, so it is an upper limit. Accuracy was the same. This shows no general saving."));
}
const firstRunOpen = () => fold("What the first run left open", plural(REAL.recorded_open.length, "point"), h("ul", {cls: "list"}, REAL.recorded_open.map(kind => h("li", {}, `${REAL_OPEN[kind]}.`))),
  h("p", {}, "The recorded result stays as it was. A replay of the recorded answers through the corrected code no longer has these two points; there only the approval stays open, because a script repeats it."), h("pre", {}, "uv run python scripts/replay_skill_recovery.py"));
function realCase() {
  return [where("real", "Real incident 1", ["agents", "meko", "cs", "person", "ledger"], `The bbolt advisory ${REAL.identifiers[0]}. Run twice; the answers here are from the second run, which closed as recovered.`),
    h("div", {id: "trace"}, traceBox()), h("div", {id: "change"}, changeBox()), h("div", {cls: "cols half"}, h("div", {id: "second-run"}, secondRun()), firstTimeline()),
    h("div", {cls: "stack"}, twoSystems(), background(), aboutSecondRun(), threeWays(), firstRunOpen())];
}
