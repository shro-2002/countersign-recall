/* ---------- overview: one real decision on the map, then the numbers, the incidents and what is not shown ---------- */
const recoveryBar = notes => {
  const counts = Object.entries(FATES).map(([k, f]) => [f, notes.filter(n => n.outcome === k).length]).filter(([, n]) => n);
  return h("div", {cls: "bar", role: "img", "aria-label": counts.map(([f, n]) => `${n} ${f.short.toLowerCase()}`).join(", ")},
    counts.map(([f, n]) => h("i", {style: `flex:${n};background:var(${f.color})`, title: `${n} ${f.short.toLowerCase()}`})));
};
const fateKey = () => h("div", {cls: "key"}, Object.values(FATES).map(f => h("span", {}, h("i", {style: `background:var(${f.color})`}), f.short)));
const section = (title, text, ...body) => h("section", {cls: "section"}, h("div", {cls: "head"}, h("div", {}, h("h2", {}, title), text && h("p", {cls: "muted"}, text))), body);
const ofText = fraction => fraction.replace("/", " of ");

function overview(rest, query) {
  return [
    h("div", {cls: "hero"}, h("h1", {}, "Recall false knowledge from your AI agents"), h("p", {}, "Countersign finds a false note in shared memory, repairs the copies it finds, reopens the decisions that read it, and records who approved what."),
      h("div", {cls: "row"}, canReport() && button("Report an incident", () => go("report"), "primary"), button("Start the 2-minute walkthrough", startWalkthrough, canReport() ? "" : "primary", {id: "start-walkthrough"}))),
    storyPanel(query),
    keyNumbers(),
    section("Incidents", "Two happened in public files. Two are staged at an invented bank, where wrong decisions could be counted. Open one to see the claim and what is left.", incidentCases()),
    measured(),
    realAndSynthetic(),
    sixAnswers()];
}

/* Four numbers. Each says which experiment it belongs to, and what goes against it. */
function keyNumbers() {
  const S = REAL.second.answers, right = when => S.filter(a => a[when] === a.expected).length, metric = (path, kind, label, value, small, what, scope) =>
    h("a", {cls: "metric", href: "#/" + path}, origin(kind, label), h("span", {cls: "value"}, value, " ", h("small", {}, small)), h("span", {cls: "what"}, what), h("span", {cls: "scope"}, scope));
  return h("section", {cls: "metrics", id: "metrics", "aria-label": "Key results"},
    metric("audit/advisory", "real", "Real incident 1", `${right("after")} of ${S.length}`, `from ${right("before")}`, "Right answers after the recall", "Two test agents, two questions each. They are told to trust a verified correction."),
    metric("audit/advisory", "real", "Real incident 1", `1 of ${REAL.sections}`, "", "Sections found false, then corrected in all four working copies", "Editing by hand was just as accurate, and free."),
    metric("audit/second", "real", "Real incident 2", REAL.other.from_meko, "", "Right answers by Claude and Codex, once connected to Meko", "0 of 4 without it. This is the effect of shared memory, not of a repair."),
    metric("monitoring", "synthetic", "Synthetic bank", `${wrongIn("after")} of ${ARMS.after.exact.of}`, `from ${wrongIn("before")}`, "Agent decisions that wrongly blocked an honest customer", `A correction marked as verified reached ${wrongIn("flagged")}. The recall also repairs the false notes it finds, ${M.repaired} of ${M.planted}, and reopens past decisions.`));
}

function incidentCases() {
  const card = r => h("details", {cls: `case is-${r.origin}`}, h("summary", {}, h("div", {cls: "row between"}, origin(r.origin), tag(...r.state)), h("h3", {}, r.title), h("p", {}, r.lead), h("p", {cls: "small muted"}, `${r.facts.at(-1)}.`), h("span", {cls: "more"}, "Show the claim and what is left")),
    h("div", {cls: "case-body"}, r.body, r.bar, points(r.points), h("div", {cls: "row"}, link(r.path, r.origin === "real" ? "Open the full record" : "Investigate"), r.origin === "synthetic" && link(`recovery/${r.id}`, "Review the fixes"))));
  return h("div", {cls: "cases", id: "first-incidents"}, recordedIncidents().map(card));
}

/* Measured comparisons only. Each names where the number comes from; what is not measured is said so. */
function comparisons() {
  const sec = D.sec.summary, wipe = D.impact["deletion-only"], keepOrDelete = D.impact["binary (v1 product)"], ours = D.impact[LIVE_METHOD];
  return [["True facts lost while cleaning up", "Delete every match", wipe.legitimate_information_lost, ours.legitimate_information_lost, "audit/benchmarks", "Benchmark"],
    ["Notes left for a person, per 1,000", "Keep-or-delete check", `${keepOrDelete.reviews_per_1000_notes}/1000`, `${ours.reviews_per_1000_notes}/1000`, "audit/benchmarks", "Benchmark"],
    ["False notes left behind", "Keep-or-delete check", keepOrDelete.contamination_left_active, ours.contamination_left_active, "audit/benchmarks", "Benchmark"],
    ["Right answers about a restated revenue figure", "Delete the old figure, or do nothing", sec.delete.status_correct, sec.countersign.status_correct, "audit/restatement", "Real filings, simulated analyst"]];
}
const LIVE_METHOD = "live rule (Sonnet + Nemotron)";
function measured() {
  const line = (who, fraction, isOurs) => { const [n, of] = fraction.split("/").map(Number); return h("div", {cls: "pair" + (isOurs ? " is-ours" : ""), title: `${who}: ${ofText(fraction)}`}, h("span", {cls: "who"}, who), h("div", {cls: "track"}, h("i", {style: `width:${100 * n / of}%`})), h("span", {cls: "num"}, of === 1000 ? n : ofText(fraction))); };
  return section("What it changes, measured", "One chart from the synthetic bank test, four comparisons from benchmarks. Money saved is not claimed.",
    box("Honest customers wrongly blocked", outcomeBars(), h("p", {cls: "small muted"}, `${ARMS.after.exact.of} decisions in five states of the same memory. A correction marked as verified did ${wrongIn("flagged") <= wrongIn("after") ? "at least as well as" : "worse than"} the full recall for the next decision. The recall also repairs the false notes it finds, ${M.repaired} of ${M.planted}, and reopens past decisions.`), link("monitoring", "Side effects and method")),
    box("", h("div", {cls: "versus"}, comparisons().map(([title, other, without, own, path, source]) => h("div", {}, h("h3", {}, title), line(other, without), line("Countersign", own, true), h("span", {cls: "small"}, link(path, source))))),
      h("details", {}, h("summary", {}, "The same numbers as a table"), table(["", "Without", "With Countersign", "Source"], [["Agent decisions that wrongly blocked an honest customer", `${wrongIn("before")} with the false notes. With only a correction: ${wrongIn("posted")}, or ${wrongIn("flagged")} if it is marked as verified`, `${wrongIn("after")} of ${ARMS.after.exact.of} after the recall`, link("monitoring", "Live run")],
        ...comparisons().map(([title, other, without, own, path, source]) => [title, `${ofText(without)} (${other.toLowerCase()})`, ofText(own), link(path, source)])], "Measured comparisons"))),
    h("p", {cls: "small muted"}, D.human ? `Time to explain a decision: ${D.human.explained_within_2_minutes} people managed it within 2 minutes.` : "Not measured yet: how long a person needs to explain a decision."));
}

function realAndSynthetic() {
  return section("What is real, and what is staged", "",
    h("div", {cls: "truth"}, h("div", {cls: "is-real"}, h("div", {}, origin("real", "Real")), points(["Two security advisories, withdrawn in 2026, that public instruction files still taught to coding agents.", "The files, the CVE records and the pull request to the original project.", "Every answer, trace and approval shown for these incidents. Traces come from Meko Cloud, approvals from Countersign's own ledger.", "The SEC filings in the revenue case."])),
      h("div", {cls: "is-synthetic"}, h("div", {}, origin("synthetic", "Staged or simulated")), points(["The bank, its customers and the two false claims about a kiosk and a payroll company.", IS_BY_SCRIPT ? "Approvals in the bank test: a script gave them, not a person." : "", "The analyst agent in the revenue case."]))),
    h("p", {cls: "small muted"}, "The agents that read the real files were our own, running live. Whether anybody else's agent acted on those files is not known."));
}

/* The real incident, in the six questions of somebody who has never seen this. */
function sixAnswers() {
  const {manual, countersign} = REAL.methods, right = when => REAL.second.answers.filter(a => a[when] === a.expected).length, asked = REAL.second.answers.length, answers = [
    ["What went wrong?", `A security advisory, ${REAL.identifiers[0]}, was withdrawn as a false positive. Skill files in four public repositories went on telling AI coding agents to wait for its fix. Whether an agent acted on it is not known.`],
    ["Why is a correction not always enough?", `It does not reach the copies. In the synthetic bank test, a published correction left all ${M.planted} false notes in shared memory. It also does not show which past decisions relied on them, or who approved the repair.`],
    ["What did Countersign do?", `It read all ${REAL.sections} distinct sections, found the wrong one, and put in the wording that the owner had prepared with AI help, keeping the three security practices. A person approved the exact text once, and all four working copies were corrected. The published notice was checked by the model only.`],
    ["Why Meko?", `It is the memory that agents share. It held the ${REAL.sections} sections that were searched and repaired, the published correction, and what each test agent read and why it answered. So a fresh agent, and one with only a second account, found the correction without being told.`],
    ["What was measured?", `The first real incident was run twice. In the first run, one approval corrected all four copies, with ${spent(countersign.human_s)} of a person's time and $${countersign.cost_usd.toFixed(2)}. By hand it was just as accurate, took ${spent(manual.human_s)} and cost nothing. The person built Countersign, so this shows no general saving. In the second run, fresh agents gave ${right("before")} of ${asked} right answers before the correction and ${right("after")} of ${asked} after it.`],
    ["What is still open?", `The public files are not changed yet. The correction for the original project was ${REAL.upstream}. The first run of incident 1 closed as partially recovered because of two faults of ours; its second run closed as recovered. Incident 2 closed as partially recovered.${D.human ? "" : " Nobody outside the team has tried it yet."}`]];
  return section("Common questions", "", h("div", {cls: "asks", id: "six-answers"}, answers.map(([q, a]) => fold(q, "", h("p", {}, a)))));
}

/* What waits for a person, and what happened last: shown under Monitoring. */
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
function glance() {
  const reviews = RECALLS.reduce((sum, r) => sum + r.open.filter(o => o.kind === "review pending").reduce((n, o) => n + o.items.length, 0), 0), openRecalls = RECALLS.filter(r => stateOf(r.status, r.open)[1] !== "Fully recovered").length;
  const metric = (path, value, label, cls) => h("a", {href: "#/" + path}, h("b", {cls}, value), h("span", {}, label));
  return h("div", {cls: "strip"}, metric("incidents", openRecalls, "Incidents still open", openRecalls ? "warn" : ""), metric("investigation", CHANGED.length, `Agent decisions that went wrong, about ${new Set(CHANGED.map(customerOf)).size} customers`), metric("recovery?show=notes", M.planted, "False notes planted in memory"),
    metric("recovery?show=notes", M.repaired, "False notes repaired", "good"), metric("recovery?show=person", reviews, "Notes waiting for a person, true ones included", reviews ? "warn" : ""), metric("monitoring", M.missed, "False notes missed", M.missed ? "bad" : ""));
}
const openWork = () => h("div", {cls: "cols half"}, box("Needs a person", h("ul", {cls: "list"}, queueOf().map(({o, r}) => h("li", {cls: "stack tight"}, link(o.kind === "simulated decisions" ? "audit/approvals" : o.kind === "review pending" ? `recovery/${r.id}?show=person` : "monitoring", actionFor(o)),
    h("span", {cls: "small muted"}, `${sentence(openText(o)[1])}.${isShared(o.kind) ? " One of them concerns both incidents." : ""}`)))), queueOf().length ? "" : h("p", {}, "Nothing is waiting.")),
  box("Recent activity", h("ul", {cls: "list small"}, activity(RECALLS).slice(0, 5).map(a => h("li", {}, h("span", {cls: "muted"}, clock(a.at)), " ", a.text, h("div", {cls: "muted"}, a.recall.title))))));
