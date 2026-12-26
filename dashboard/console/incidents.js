/* ---------- incidents: one row per false claim ---------- */
const filters = {severity: "All", state: "All", text: ""};
const LIVE_NEXT = {WAITING: "Decide the deferred items", FAILED: "Read the error on the operator page, then run the stage again", PAUSED: "Read why it paused on the operator page", CLOSED: "Nothing left to do", CLOSED_PARTIAL: "Open it to see what is left"};
function incidentRows() {
  const recorded = RECALLS.map(r => ({title: r.title, body: redline(r.wrong, r.truth), severity: severityOf(r), state: stateOf(r.status, r.open), next: nextAction(r), path: `investigation/${r.id}`, search: r.title + r.wrong,
    facts: [`${plural(r.agents.length, "agent")} affected`, `${plural(r.changed.length, "decision")} went wrong, ${r.decisions.length} exposed`, `${r.repaired} of ${r.notes.length} false notes repaired`], bar: recoveryBar(r.notes)}));
  const running = live.incidents.map(i => {
    const detail = live.detail[i.id] || {}, open = (detail.recovery || {}).open || [], isWaiting = (detail.steps || []).some(step => step.status === "WAITING");
    const isDone = stage => (detail.steps || []).some(step => step.stage === stage && step.status === "DONE");
    const status = i.status !== "OPEN" ? i.status : isWaiting ? "WAITING" : isDone("contain") ? "CONTAINED" : isDone("hunt") ? "OPEN" : "DETECTED";
    const undecided = liveItems(detail).filter(x => !(detail.decisions || {})[x.id]).length;
    const {reported, needed} = detail.plan || {};
    if (reported) return {title: `Live incident ${i.id}`, body: redline(reported.wrong, reported.truth), severity: {level: "Not rated", why: "rated once decisions are replayed"}, state: needed.length ? STATES.WAITING : stateOf(status, open), path: `recovery/live:${i.id}`, search: i.id + reported.wrong,
      next: detail.running ? "Nothing yet: the investigation is running" : needed.length ? `Decide ${plural(needed.length, "item")}` : open.length ? actionFor(open[0]) : status.startsWith("CLOSED") ? "Nothing left to do" : "Resume the investigation", facts: [], bar: ""};
    return {title: `Live incident ${i.id}`, body: "", severity: {level: "Not rated", why: "rated once decisions are replayed"}, state: stateOf(status, open), path: `recovery/live:${i.id}`, search: i.id,
      next: undecided ? `Approve or reject ${plural(undecided, "item")}` : open.length ? actionFor(open[0]) : LIVE_NEXT[status] || "Run the next stage on the operator page", facts: [], bar: ""};
  });
  return [...running, ...recorded];
}
function incidents() {
  const all = incidentRows(), pickFrom = (name, key, values) => h("label", {}, name, h("select", {onchange: e => { filters[key] = e.target.value; render(true); }}, ["All", ...new Set(values)].map(v => h("option", {selected: filters[key] === v}, v))));
  const shown = all.filter(r => (filters.severity === "All" || r.severity.level === filters.severity) && (filters.state === "All" || r.state[1] === filters.state) && r.search.toLowerCase().includes(filters.text.toLowerCase()));
  const search = h("input", {type: "search", value: filters.text, id: "find", oninput: e => { filters.text = e.target.value; render(true); const box = $("#find"); box.focus(); box.setSelectionRange(filters.text.length, filters.text.length); }});
  return [head("Incidents", "Each incident is one false claim that got into the memory your agents share."),
    h("div", {cls: "row"}, h("label", {}, "Find an incident", search), pickFrom("Severity", "severity", all.map(r => r.severity.level)), pickFrom("Status", "state", all.map(r => r.state[1]))),
    shown.length ? shown.map((r, i) => h("section", {cls: "box", id: i ? null : "incident-first"},
      h("div", {cls: "head"}, h("h2", {}, link(r.path, r.title)), h("div", {cls: "row"}, h("span", {cls: "sev " + (r.severity.level === "High" ? "bad" : "")}, `${r.severity.level} severity`), tag(...r.state))),
      r.body, r.facts.length ? h("p", {cls: "muted"}, r.facts.join(", "), ".") : "", r.bar,
      h("div", {cls: "head"}, h("p", {}, h("span", {cls: "muted"}, "Next: "), r.next), h("div", {cls: "row"}, h("a", {href: "#/" + r.path}, r.path.startsWith("recovery") ? "Open recovery" : "Investigate"))),
      h("p", {cls: "small muted"}, `${r.severity.level}: ${r.severity.why}.`)))
    : box("", h("p", {}, "No incident matches these filters."), h("div", {}, button("Clear filters", () => { Object.assign(filters, {severity: "All", state: "All", text: ""}); render(true); })))];
}
