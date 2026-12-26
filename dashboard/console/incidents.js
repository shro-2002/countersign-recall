/* ---------- incidents: one row per false claim ---------- */
const filters = {origin: "All", severity: "All", state: "All", text: ""};
const ORIGIN_NAMES = {real: "Real", synthetic: "Synthetic", live: "This server"};
const LIVE_NEXT = {WAITING: "Decide the deferred items", FAILED: "Read the error on the operator page, then run the stage again", PAUSED: "Read why it paused on the operator page", CLOSED: "Nothing left to do", CLOSED_PARTIAL: "Open it to see what is left"};
/* The two real incidents. Severity follows from harm that was shown, and here none is known. */
function realIncidents() {
  const O = REAL.other, unrated = {level: "Not rated", why: "whether anybody's agent acted on it is not known"};
  return [{id: "advisory", origin: "real", title: `Withdrawn bbolt advisory, ${REAL.identifiers[0]}`, body: redline(REAL.wrong, REAL.truth), claim: [REAL.wrong, REAL.truth, ...REAL.identifiers].join(" "), severity: unrated, state: ["good", "Recovered in the second run"], next: "Wait for the review of the public correction", path: "audit/advisory", bar: "",
      lead: "Four public instruction files still told AI coding agents to wait for a security fix.", facts: ["2 test agents affected", `1 of ${REAL.sections} sections false`, `${REAL.accepted_files.countersign} of 4 working copies repaired, the public files not yet. The first run ended as partially recovered`],
      points: ["The first run closed as partially recovered, because of two faults of ours. Both are fixed.", `The public files still show the old text. The correction for the original project was ${REAL.upstream}.`]},
    {id: "second", origin: "real", title: `Withdrawn deepmerge advisory, ${O.identifiers[0]}`, body: redline(O.wrong, O.truth), claim: [O.wrong, O.truth, ...O.identifiers].join(" "), severity: unrated, state: ["warn", "Partially recovered"], next: `Check ${plural(O.flagged, "note")} from the second search`, path: "audit/second", bar: "",
      lead: "Three of four Japanese instruction files were out of date. The fourth was already right.", facts: [`${O.files} files read`, `${O.corrected} of ${O.corrected} outdated files repaired, the right one untouched`],
      points: [`The second search flagged ${plural(O.flagged, "note")} that Meko had learned from our own messages. That is our fault, and it is not fixed.`, "No person had confirmed the fourth file, which was right.", `Separately, ${O.purpose_lost} of the ${O.corrected} files no longer says what its patch prevents.`, "The full recall did no better than a published correction."]}];
}
const bankIncidents = () => RECALLS.map(r => ({id: r.id, origin: "synthetic", title: r.title, body: redline(r.wrong, r.truth), claim: `${r.wrong} ${r.truth}`, severity: severityOf(r), state: stateOf(r.status, r.open), next: nextAction(r), path: `investigation/${r.id}`,
  lead: `${plural(r.changed.length, "customer decision")} went wrong after agents had read false notes. Memory held ${r.notes.length} of them.`, points: [`${r.repaired} of ${r.notes.length} false notes repaired.`, lead && lead.claim === r.id ? answerFor(lead) : "", `Next: ${nextAction(r).toLowerCase()}.`],
  facts: [`${plural(r.agents.length, "agent")} affected`, `${plural(r.changed.length, "decision")} went wrong, ${r.decisions.length} exposed`, `${r.repaired} of ${r.notes.length} false notes repaired`, `${r.changed.filter(isPutRight).length} of ${plural(r.changed.length, "wrong customer decision")} put right`], bar: recoveryBar(r.notes)}));
const recordedIncidents = () => [...realIncidents(), ...bankIncidents()];
function incidentRows() {
  const recorded = recordedIncidents().map(r => ({...r, search: [r.title, r.lead, r.claim].join(" ")}));
  const running = live.incidents.map(i => {
    const detail = live.detail[i.id] || {}, open = (detail.recovery || {}).open || [], isWaiting = (detail.steps || []).some(step => step.status === "WAITING");
    const isDone = stage => (detail.steps || []).some(step => step.stage === stage && step.status === "DONE");
    const status = i.status !== "OPEN" ? i.status : isWaiting ? "WAITING" : isDone("contain") ? "CONTAINED" : isDone("hunt") ? "OPEN" : "DETECTED";
    const undecided = liveItems(detail).filter(x => !(detail.decisions || {})[x.id]).length;
    const {reported, needed} = detail.plan || {};
    if (reported) return {origin: "live", title: `Live incident ${i.id}`, body: redline(reported.wrong, reported.truth), severity: {level: "Not rated", why: "rated once decisions are replayed"}, state: needed.length ? STATES.WAITING : stateOf(status, open), path: `recovery/live:${i.id}`, search: i.id + reported.wrong,
      next: detail.running ? "Nothing yet: the investigation is running" : needed.length ? `Decide ${plural(needed.length, "item")}` : open.length ? actionFor(open[0]) : status.startsWith("CLOSED") ? "Nothing left to do" : "Resume the investigation", facts: [], bar: ""};
    return {origin: "live", title: `Live incident ${i.id}`, body: "", severity: {level: "Not rated", why: "rated once decisions are replayed"}, state: stateOf(status, open), path: `recovery/live:${i.id}`, search: i.id,
      next: undecided ? `Approve or reject ${plural(undecided, "item")}` : open.length ? actionFor(open[0]) : LIVE_NEXT[status] || "Run the next stage on the operator page", facts: [], bar: ""};
  });
  return [...running, ...recorded];
}
function incidents() {
  const all = incidentRows(), pickFrom = (name, key, values) => h("label", {}, name, h("select", {onchange: e => { filters[key] = e.target.value; render(true); }}, ["All", ...new Set(values)].map(v => h("option", {selected: filters[key] === v}, v))));
  const shown = all.filter(r => (filters.origin === "All" || ORIGIN_NAMES[r.origin] === filters.origin) && (filters.severity === "All" || r.severity.level === filters.severity) && (filters.state === "All" || r.state[1] === filters.state) && r.search.toLowerCase().includes(filters.text.toLowerCase()));
  const search = h("input", {type: "search", value: filters.text, id: "find", oninput: e => { filters.text = e.target.value; render(true); const box = $("#find"); box.focus(); box.setSelectionRange(filters.text.length, filters.text.length); }});
  return [head("Incidents", "Each incident is one false claim that got into the memory your agents share."),
    h("div", {cls: "row"}, h("label", {}, "Find an incident", search), pickFrom("Origin", "origin", all.map(r => ORIGIN_NAMES[r.origin])), pickFrom("Severity", "severity", all.map(r => r.severity.level)), pickFrom("Status", "state", all.map(r => r.state[1]))),
    shown.length ? shown.map((r, i) => h("section", {cls: "box", id: i ? null : "incident-first"},
      h("div", {cls: "head"}, h("h2", {}, link(r.path, r.title)), h("div", {cls: "row"}, r.origin !== "live" && origin(r.origin), h("span", {cls: "sev " + (r.severity.level === "High" ? "bad" : "muted")}, r.severity.level === "Not rated" ? "Severity not rated" : `${r.severity.level} severity`), tag(...r.state))),
      r.body, r.facts.length ? h("p", {cls: "muted"}, r.facts.join(", "), ".") : "", r.bar,
      h("div", {cls: "head"}, h("p", {}, h("span", {cls: "muted"}, "Next: "), r.next), h("div", {cls: "row"}, h("a", {href: "#/" + r.path}, r.path.startsWith("recovery") ? "Open recovery" : r.origin === "real" ? "Open the full record" : "Investigate"))),
      h("p", {cls: "small muted"}, `${r.severity.level}: ${r.severity.why}.`)))
    : box("", h("p", {}, "No incident matches these filters."), h("div", {}, button("Clear filters", () => { Object.assign(filters, {origin: "All", severity: "All", state: "All", text: ""}); render(true); })))];
}
