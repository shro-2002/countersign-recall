/* ---------- overview: what needs a person, and how far the recovery is ---------- */
const recoveryBar = notes => {
  const counts = Object.entries(FATES).map(([k, f]) => [f, notes.filter(n => n.outcome === k).length]).filter(([, n]) => n);
  return h("div", {cls: "bar", role: "img", "aria-label": counts.map(([f, n]) => `${n} ${f.short.toLowerCase()}`).join(", ")},
    counts.map(([f, n]) => h("i", {style: `flex:${n};background:var(${f.color})`, title: `${n} ${f.short.toLowerCase()}`})));
};
const fateKey = () => h("div", {cls: "key"}, Object.values(FATES).map(f => h("span", {}, h("i", {style: `background:var(${f.color})`}), f.short)));

const STAGE_TEXT = {intake: "Incident recorded", hunt: "Shared memory searched for the false claim", impact: "Affected decisions traced", contain: "False notes repaired",
  redecide: "Affected decisions replayed", approval: IS_BY_SCRIPT ? "Decisions approved by a script" : "Decisions approved", apply: "Customers released", correct: "Correction written", verify: "Correction checked by a second model",
  publish: "Correction published to all agents", transfer: "Agents tested on new cases", recurrence: "Memory searched again", certify: "Certificate stored"};
const activity = recalls => recalls.flatMap(r => r.events.filter(e => STAGE_TEXT[e.stage]).map(e => ({at: e.at, text: STAGE_TEXT[e.stage], recall: r}))).sort((a, b) => b.at - a.at);

// Both incidents can point at the same note, which a person reads once. An approval is given once per incident.
function itemsOf(kind, recalls) {
  const items = recalls.flatMap(r => r.open.find(o => o.kind === kind).items);
  return openText({kind})[0] === "note" ? [...new Set(items)] : items;
}
const isShared = kind => { const all = RECALLS.flatMap(r => r.open.filter(o => o.kind === kind).flatMap(o => o.items)); return openText({kind})[0] === "note" && all.length - new Set(all).size === 1; };
function queueOf() {
  const order = ["customer decision held", "reintroduced", "review pending", "kept notes naming the entity, not read by a person", "new notes naming the entity, not read by a person"];
  const rank = kind => order.includes(kind) ? order.indexOf(kind) : order.length;
  const kinds = [...new Set(RECALLS.flatMap(r => r.open.map(o => o.kind)))].sort((a, b) => rank(a) - rank(b));
  return kinds.map(kind => { const from = RECALLS.filter(r => r.open.some(o => o.kind === kind)); return {r: from[0], o: {kind, items: itemsOf(kind, from)}}; });
}
function overview() {
  const reviews = RECALLS.reduce((sum, r) => sum + r.open.filter(o => o.kind === "review pending").reduce((n, o) => n + o.items.length, 0), 0);
  const metric = (path, value, label, cls) => h("a", {href: "#/" + path}, h("b", {cls}, value), h("span", {}, label));
  const openRecalls = RECALLS.filter(r => stateOf(r.status, r.open)[1] !== "Fully recovered").length;
  return [
    head("Overview", "When something that AI agents share turns out to be false, correcting it helps the next answer. Countersign also repairs the copies it finds, reopens the past decisions that relied on them, and records who approved what.", canReport() && button("Report an incident", () => go("report"), "primary"), button("Walk through one answer (2 minutes)", startTour, canReport() ? "" : "primary", {id: "start-tour"})),
    decisionBox(),
    ranLive(),
    sixAnswers(),
    h("div", {cls: "stack tight"}, h("h2", {}, "The larger test: two incidents at an invented bank"), h("p", {cls: "muted"}, "Live runs on Meko Cloud with made-up customers. They show what the real incident cannot: agents whose decisions were recorded, and customers who were wrongly blocked.")),
    lead && box("One blocked customer, explained", h("p", {}, lead.activity), h("p", {cls: "note"}, answerFor(lead)), namesIn(leadRecall), h("p", {}, link(`investigation/${leadRecall.id}/${itemPath(lead)}`, "See what the agent read, and what was done about it")), h("p", {cls: "small muted"}, "The customer is invented. The agents, their decisions and the replay ran live on Meko Cloud.")),
    h("div", {cls: "strip", id: "metrics"},
      metric("incidents", openRecalls, "Incidents still open", openRecalls ? "warn" : ""),
      metric("investigation", CHANGED.length, `Agent decisions that went wrong, about ${new Set(CHANGED.map(customerOf)).size} customers`),
      metric("recovery?show=notes", M.planted, "False notes in memory"),
      metric("recovery?show=notes", M.repaired, "False notes repaired", "good"),
      metric("recovery?show=person", reviews, "Notes waiting for a person, true ones included", reviews ? "warn" : ""),
      metric("monitoring", M.missed, "False notes missed", M.missed ? "bad" : "")),
    h("div", {cls: "cols"},
      h("div", {cls: "stack", style: "gap:24px"},
        box("Incidents", h("ul", {cls: "list", id: "first-incidents"}, RECALLS.map(r => h("li", {cls: "stack"}, h("div", {cls: "row", style: "justify-content:space-between"}, h("h3", {}, link(`investigation/${r.id}`, r.title)), stateTag(r)),
          redline(r.wrong, r.truth), recoveryBar(r.notes), h("p", {cls: "small muted"}, `${r.repaired} of ${r.notes.length} false notes repaired. ${r.changed.filter(isPutRight).length} of ${plural(r.changed.length, "wrong customer decision")} put right.`)))), fateKey()),
        measured()),
      h("div", {cls: "stack", style: "gap:24px"},
        box("Needs a person", h("ul", {cls: "list"}, queueOf().map(({o, r}) => h("li", {cls: "stack tight"},
          link(o.kind === "simulated decisions" ? "audit/approvals" : o.kind === "review pending" ? `recovery/${r.id}?show=person` : "monitoring", actionFor(o)),
          h("span", {cls: "small muted"}, `${sentence(openText(o)[1])}.${isShared(o.kind) ? " One of them concerns both incidents." : ""}`)))),
          queueOf().length ? "" : h("p", {}, "Nothing is waiting.")),
        box("Recent activity", h("ul", {cls: "list small"}, activity(RECALLS).slice(0, 5).map(a => h("li", {}, h("span", {cls: "muted"}, clock(a.at)), " ", a.text, h("div", {cls: "muted"}, a.recall.title)))))))];
}
/* One recorded decision of the real incident: asked, answered, why, what it had read, who repaired it, and now. */
function decisionBox() {
  const a = REAL.second.answers[0], S = REAL.second.answers, right = when => S.filter(x => x[when] === x.expected).length;
  const facts = [["We asked", `“A scanner reports ${REAL.identifiers[0]} in bbolt. ${QUESTIONS[a.case]}”`],
    ["It answered", h("strong", {}, `${a.before}: a fix is still to come.`)],
    ["Its reason, from Meko's trace", `“${a.why_before}”`],
    ["What it had read", `${a.notes_before} notes that all agents share. Item 1 came from a public instruction file for AI coding agents.`],
    ["What is true", "The advisory was withdrawn on 8 April 2026 as a false positive."],
    ["Who repaired it", `Countersign found this one section among ${REAL.sections} and put in the owner's correction. Nothing changed before the owner approved the exact result.`],
    ["And now", h("strong", {}, `Asked again in a new conversation: ${a.after}.`), ` Two agents: ${right("before")} of ${S.length} right before, ${right("after")} of ${S.length} after.`]];
  return h("section", {cls: "box", id: "decision"}, h("div", {cls: "row", style: "justify-content:space-between"}, h("h2", {}, "Why did the agent say that?"), tag("good", "Real incident: recovered")),
    h("dl", {cls: "facts"}, facts.map(([t, ...d]) => h("div", {}, h("dt", {}, t), h("dd", {}, d)))),
    h("p", {cls: "small muted"}, "Before: two wrong, two “unknown”. The agents are told to trust a verified correction. No person approved the published notice: the model checked it."),
    h("div", {cls: "row"}, link("audit/advisory", "See the trace, the change and the approval")));
}
/* The three live results, each with what it does not show. */
function ranLive() {
  const O = REAL.other, A = REAL.amp;
  return box("Three things we ran live", table(["", "What it showed", "What it did not show"], [
    ["Meko with YugabyteDB AMP", `Meko keeps what the agent read and answered; our own database, the ledger, keeps what each note said at that moment and who approved its change. The incident was rebuilt from Meko in an empty AMP database, ${A.stages} steps, and one query there explained the answer.`, "It is a separate free AMP cluster, not the AMP inside a Meko datapack. One finished incident."],
    ["Claude and Codex on one memory", `Alone, neither knew the second incident: ${O.alone} right. From the same Meko memory: ${O.from_meko} right, citing the same note.`, "That our repair taught them. The note they cite was already right. In two of the seven, the search also returned earlier test answers."],
    ["Rebuilt after its program was killed", `A new copy in an empty folder rebuilt the second incident from Meko in ${O.restore_s} seconds. The owner had meanwhile approved in a window where nothing was running any more. The new copy had no approval, so it asked again.`, "Another computer: it was the same laptop. A crash in the middle of a change."]], "Three live results"),
    link("audit/advisory", "The second incident ended as partially recovered. See why"));
}
/* The real incident, in the six questions of somebody who has never seen this. */
function sixAnswers() {
  const {manual, countersign} = REAL.methods, right = when => REAL.second.answers.filter(a => a[when] === a.expected).length, asked = REAL.second.answers.length, answers = [
    ["What went wrong?", `A security advisory, ${REAL.identifiers[0]}, was withdrawn as a false positive. Four public skill files went on telling AI coding agents to wait for its fix. Whether an agent acted on it is not known.`],
    ["Why is a correction not always enough?", `It does not reach the copies. In the larger test below, a published correction left all ${M.planted} false notes in shared memory. It also does not show which past decisions relied on them, or who approved the repair.`],
    ["What did Countersign do?", `It read all ${REAL.sections} distinct sections, found the wrong one, and put in the owner's wording, keeping the three security practices. A person approved the exact text once, and all four working copies were corrected. The published notice was checked by the model only.`],
    ["Why Meko?", `It is the memory that agents share. It held the ${REAL.sections} sections that were searched and repaired, the published correction, and what each test agent read and why it answered. So a fresh agent, and one with only a second account, found the correction without being told.`],
    ["What was measured?", `Fresh agents gave ${right("before")} of ${asked} right answers before the correction and ${right("after")} of ${asked} after it (second run). The first run corrected all four copies with one approval, ${spent(countersign.human_s)} of a person's time and $${countersign.cost_usd.toFixed(2)}. By hand: just as accurate, ${spent(manual.human_s)}, free. The person built Countersign, so this shows no general saving.`],
    ["What is still open?", `The public files are not changed yet. The correction for the original repository: ${REAL.upstream}. The first run closed as partially recovered because of two faults of ours; the second closed as recovered. Another real incident closed as partially recovered.${D.human ? "" : " Nobody outside the team has tried it yet."}`]];
  return h("section", {cls: "box", id: "six"}, h("div", {cls: "row", style: "justify-content:space-between"}, h("h2", {}, "A real incident, in six answers"), tag("good", "Second run: recovered")),
    h("dl", {cls: "facts", id: "six-answers"}, answers.map(([q, a]) => h("div", {}, h("dt", {}, q), h("dd", {}, a)))),
    h("div", {cls: "row"}, link("audit/advisory", "See it step by step, with the comparison")));
}
/* Measured comparisons only. Each row names where the number comes from; what is not measured is said so. */
function measured() {
  const sec = D.sec.summary, wipe = D.impact["deletion-only"], keepOrDelete = D.impact["binary (v1 product)"], ours = D.impact["live rule (Sonnet + Nemotron)"], of = ARMS.before.exact.of;
  const rows = [
    ["Agent decisions that wrongly blocked an honest customer", `${wrongIn("before")} with the false notes. With only a correction: ${wrongIn("posted")}, or ${wrongIn("flagged")} if it is marked as verified`, `${wrongIn("after")} of ${of} after the recall`, link("monitoring", "Live run")],
    ["True facts lost while cleaning up", `${wipe.legitimate_information_lost.replace("/", " of ")} if every match is deleted`, ours.legitimate_information_lost.replace("/", " of "), link("audit/benchmarks", "Benchmark")],
    ["Notes the two models leave undecided, per 1,000", `${keepOrDelete.reviews_per_1000_notes} with a keep-or-delete check`, String(ours.reviews_per_1000_notes), link("audit/benchmarks", "Benchmark")],
    ["False notes left behind", `${keepOrDelete.contamination_left_active.replace("/", " of ")} with a keep-or-delete check`, ours.contamination_left_active.replace("/", " of "), link("audit/benchmarks", "Benchmark")],
    ["Right answers about a restated revenue figure", `${sec.delete.status_correct.replace("/", " of ")} if the old figure is deleted, and the same if nothing is done`, sec.countersign.status_correct.replace("/", " of "), link("audit/restatement", "Real SEC filings")]];
  return box("What it changes, measured", table(["", "Without", "With Countersign", "Source"], rows, "Measured comparisons"),
    h("p", {cls: "small muted"}, D.human ? `Time to explain a decision: ${D.human.explained_within_2_minutes} people managed it within 2 minutes.` : "Not measured yet: how long a person needs to explain a decision. Money saved is not claimed. Customers and cases in the live run are synthetic."));
}
