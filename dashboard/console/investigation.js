/* ---------- investigation: what went wrong, how it spread, why an agent decided as it did ---------- */
const graphState = {kind: null, agent: null};
const itemPath = r => `${r.case}~${r.agent}`;
const decisionAt = (recall, slug) => recall.decisions.find(r => itemPath(r) === slug);
const falseRead = r => r.read_before.filter(n => n.fate || r.wrong_notes_read.includes(n.text));

/* Four columns of buttons: claim, notes, agents, decisions. Groups open when pressed; lines are drawn between what is shown. */
function spreadGraph(recall, selected) {
  const reach = note => recall.decisions.filter(r => r.wrong_notes_read.includes(note.text));
  const kinds = [...new Set(recall.notes.map(kindOf))].map(kind => ({kind, notes: recall.notes.filter(n => kindOf(n) === kind)}));
  const agent = selected ? selected.agent : graphState.agent, shownDecisions = agent ? recall.decisions.filter(r => r.agent === agent) : [];
  const nodes = {}, edges = [];
  const node = (id, cls, isPressed, onclick, ...text) => nodes[id] = h("button", {type: "button", cls: "gnode " + cls, "aria-pressed": String(!!isPressed), onclick, "data-node": id}, text);
  const reopen = change => { Object.assign(graphState, change); if (selected) go(`investigation/${recall.id}`); else render(true); };
  const claimColumn = [node("claim", "is-bad", false, () => reopen({kind: null, agent: null}), h("b", {}, "The false claim"), h("span", {cls: "small"}, recall.wrong))];
  const noteNodes = [];
  if (selected) falseRead(selected).forEach((n, i) => { noteNodes.push(node(`n${i}`, "is-bad", true, () => reopen({}), n.text)); edges.push(["claim", `n${i}`, true], [`n${i}`, agent, true]); });
  else kinds.forEach(({kind, notes}) => {
    const reached = notes.filter(n => reach(n).length), isOpen = graphState.kind === kind, id = "k" + kind;
    noteNodes.push(node(id, reached.length ? "is-bad" : "is-off", isOpen, () => reopen({kind: isOpen ? null : kind}), h("b", {}, plural(notes.length, kind.toLowerCase())), h("span", {cls: "small muted"}, `${reached.length} reached a decision`)));
    edges.push(["claim", id, isOpen]);
    recall.agents.filter(a => reached.some(n => reach(n).some(r => r.agent === a))).forEach(a => edges.push([id, a, isOpen || a === agent]));
    if (isOpen) noteNodes.push(h("ul", {cls: "list small"}, notes.map(n => h("li", {}, n.text, h("div", {cls: "muted"}, reach(n).length ? `Read for ${plural(reach(n).length, "decision")}` : "Never read for a decision")))));
  });
  const agentNodes = recall.agents.map(a => { const mine = recall.decisions.filter(r => r.agent === a);
    return node(a, "", a === agent, () => reopen({agent: a === graphState.agent ? null : a}), h("b", {}, roleOf(a)), h("span", {cls: "small muted"}, `${plural(mine.filter(wasPutRight).length, "wrong decision")} of ${mine.length} exposed`)); });
  const decisionNodes = agent ? shownDecisions.map(r => { edges.push([agent, itemPath(r), !selected || r === selected]);
    return node(itemPath(r), wasPutRight(r) ? "is-bad" : "", r === selected, () => go(`investigation/${recall.id}/${itemPath(r)}`), h("b", {}, customerOf(r)), h("span", {cls: "small muted"}, isPutRight(r) ? "Went wrong, now put right" : wasPutRight(r) ? "Went wrong, not put right yet" : wasMadeWorse(r) ? "Got worse after the repair" : "Same answer without the note")); })
    : [node("all", "is-off", false, () => reopen({agent: recall.agents[0]}), h("b", {}, plural(recall.decisions.length, "decision")), h("span", {cls: "small"}, "Choose an agent to see them"))];
  if (!agent) recall.agents.forEach(a => edges.push([a, "all", false]));
  const lines = svg("svg", {"aria-hidden": "true"});
  const host = h("div", {cls: "graph", id: "graph", role: "group", "aria-label": "How the false claim reached decisions"}, lines, [["Claim", claimColumn], [selected ? "False notes this agent read" : "Notes in shared memory", noteNodes], ["Agents", agentNodes], ["Decisions", decisionNodes]]
    .map(([title, items]) => h("div", {cls: "gcol"}, h("h3", {}, title), items)));
  const draw = () => {
    const origin = host.getBoundingClientRect();
    lines.replaceChildren(...edges.map(([from, to, isHot]) => {
      const a = nodes[from].getBoundingClientRect(), b = nodes[to].getBoundingClientRect(), x1 = a.right - origin.left, x2 = b.left - origin.left, y1 = a.top + a.height / 2 - origin.top, y2 = b.top + b.height / 2 - origin.top, mid = (x1 + x2) / 2;
      return svg("path", {d: `M${x1} ${y1}C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}`, class: isHot ? "hot" : ""});
    }));
  };
  new ResizeObserver(draw).observe(host);
  return host;
}

function timeline(recall, r) {
  const notes = falseRead(r), first = r.read_before[0] || {}, released = recall.events.find(e => e.type === "ACTION" && [`release:${r.item}`, `escalate:${r.item}`].includes(e.key));
  const stored = notes.map(n => n.valid_from).filter(Boolean).sort()[0], repaired = notes.map(n => n.valid_to).filter(Boolean).sort().at(-1);
  const steps = [
    [stored, "is-bad", `${plural(notes.length, "false note")} in shared memory`, "Every agent that searched for this device or payee could find them."],
    [first.decided_at, r.before === "BLOCK" ? "is-bad" : "", h("span", {}, "First decision: ", verdict(r.before, r.expected)), h("blockquote", {}, reasonOf(r.reply_before))],
    [recall.opened, "", "Recall opened", D.claims[recall.id].source],
    [repaired, "is-good", "False notes repaired", h("ul", {cls: "list small"}, notes.map(n => h("li", {}, n.text, h("div", {cls: "muted"}, {REMOVED: "Removed", CORRECTED: "Corrected", SUPERSEDED: "Kept as history, marked withdrawn"}[n.fate] || "Repaired"))))],
    [recall.doneAt("redecide"), wasPutRight(r) ? "is-good" : wasMadeWorse(r) ? "is-bad" : "", h("span", {}, "Same agent, same case, repaired memory: ", verdict(r.after, r.expected)), h("blockquote", {}, reasonOf(r.reply_after))],
    released && [released.at, r.done === "RELEASED" && r.expected === "BLOCK" ? "is-bad" : "is-good", r.done === "RELEASED" ? "Customer released" : "Sent to an investigator", `Approved by ${recall.approvedBy(r.item)} in this recording.`]];
  return h("ol", {cls: "time", id: "timeline"}, steps.filter(Boolean).map(([at, cls, title, body]) => h("li", {cls}, h("time", {title: stamp(at)}, at ? clock(at) : "not recorded"), h("div", {}, h("h3", {}, title), body))));
}
function answerFor(r) {
  const who = roleOf(r.agent).toLowerCase(), notes = plural(falseRead(r).length, "false note"), did = {BLOCK: "blocked", ALLOW: "allowed"};
  if (r.before !== r.after) return `The ${who} ${did[r.before]} this customer after reading ${notes}. Asked again on repaired memory, the same agent ${did[r.after]} them. That points to the false notes as the cause.`;
  return `The ${who} read ${notes} and ${did[r.before]} this customer. Asked again on repaired memory, it gave the same answer. The false notes were read, but nothing shows they caused the decision.`;
}
/* The records keep their own codes. Whoever reads one for the first time needs to know what they stand for. */
const CODES = {"P-22": "DFP-BRAVO-12 is the device number of the lobby kiosk, and P-22 is the wrong blocklist entry about it.", "RC-31": "NPS-4471 is the payroll company's account, and RC-31 is the wrong risk rating of it."};
const namesIn = recall => CODES[recall.id] ? h("p", {cls: "small muted"}, `${CODES[recall.id]} Names that start with SYN are customers. “Items” are the notes the agent was shown, by number.`) : "";
function decisionCase(recall, r) {
  return h("div", {cls: "stack wide-gap"},
    box(`Why did the ${roleOf(r.agent).toLowerCase()} do that?`, h("p", {}, r.activity), h("p", {cls: "note", id: "answer"}, answerFor(r)), namesIn(recall), timeline(recall, r)),
    box("", h("details", {}, h("summary", {}, `Everything the agent read (${plural(r.read_before.length, "note")})`), h("ul", {cls: "list"}, r.read_before.map(n => h("li", {}, n.text, h("div", {cls: "small " + (falseRead(r).includes(n) ? "bad" : "muted")}, falseRead(r).includes(n) ? "False, since repaired" : "Ordinary note"))))),
      h("details", {}, h("summary", {}, "Technical trace"), table(["Field", "Value"], [["Model", D.agents[r.agent].model], ["Decision id", h("code", {}, r.item)], ["Decided", stamp((r.read_before[0] || {}).decided_at)],
        ["Text in the agent's trace matches the ledger", r.read_before.every(n => n.matches_ledger !== false) ? "Yes" : "No"], ["Full reply", h("pre", {}, r.reply_before)]], "Technical trace"), link("audit/question", "How this is proven"))),
    h("div", {cls: "row"}, h("a", {href: `#/recovery/${recall.id}/${itemPath(r)}`}, "See the proposed fix")));
}
function investigation([id, slug]) {
  const recall = recallOf(id), selected = slug && decisionAt(recall, slug), [mattered, harmless] = [true, false].map(isFirst => recall.decisions.filter(r => (r.before !== r.after) === isFirst));
  const decisionTable = rows => table(["Customer case", "Agent", "First decision", "On repaired memory"], rows.map(r => [link(`investigation/${recall.id}/${itemPath(r)}`, r.activity), roleOf(r.agent), verdict(r.before, r.expected), verdict(r.after, r.expected)]), "Decisions");
  const correction = V.corrections[recall.id];
  return [head("Investigation", "Find out what went wrong, how it spread, and which decisions it changed.", recallPicker("investigation", recall)),
    where("synthetic", BANK, selected ? ["agents", "meko", "ledger"] : ["agents", "meko"], selected ? "What this agent read comes from Meko. What the note said at that moment comes from the ledger." : "Shows how a false note in Meko reached the agents and their decisions."),
    h("section", {cls: "box", id: "claim"}, h("div", {cls: "row between"}, h("h2", {}, recall.title), stateTag(recall)), redline(recall.wrong, recall.truth, true),
      h("details", {}, h("summary", {}, "How do we know it was false?"), h("div", {cls: "stack"}, h("blockquote", {}, recall.evidence), h("p", {cls: "small muted"}, "The team that owned the record withdrew it. Synthetic scenario.")))),
    box("How it spread", h("p", {cls: "muted"}, `${plural(recall.notes.length, "false note")} said this in different words. Agents read them for ${plural(recall.decisions.length, "customer decision")}; ${recall.changed.length} went wrong, and came out right when the same agent decided again on repaired memory. Press a box to look closer.`), spreadGraph(recall, selected)),
    selected ? decisionCase(recall, selected) : box("Decisions the false notes changed", mattered.length ? decisionTable(mattered) : h("p", {}, "None. Every decision stayed the same on repaired memory."),
      h("details", {}, h("summary", {}, `${plural(harmless.length, "more decision")} read a false note, but stayed the same`), decisionTable(harmless)),
      h("details", {}, h("summary", {}, "How we tell the difference"), h("p", {}, "The same agent decides the same case again after the false notes are repaired. If the answer changes, that points to the notes. It is not proof: AI answers vary from run to run, and in this run the agents also saw notes that Meko had learned from their first turn on the same case."))),
    selected ? "" : fold("The correction that agents can now find", "", h("pre", {}, correction.notice))];
}
const recallPicker = (workspace, current) => h("label", {}, "Incident", h("select", {onchange: e => go(`${workspace}/${e.target.value}`)}, RECALLS.map(r => h("option", {value: r.id, selected: r.id === current.id}, r.title)),
  live.incidents.map(i => workspace === "recovery" && h("option", {value: `live:${i.id}`, selected: current.id === `live:${i.id}`}, `${isRecordedServer() ? "Demonstration" : "Live"}: ${i.id}`))));
