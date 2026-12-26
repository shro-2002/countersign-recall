/* ---------- recovery: each proposed fix, its evidence, and the decision a person has to make ---------- */
const SHOW = {person: "Needs a person", cases: "Customer cases", notes: "Memory", all: "Everything"};
function recoveryItems(recall) {
  const cases = recall.decisions.map(r => ({id: r.item, slug: itemPath(r), type: "case", kind: "case", row: r, label: `${decisionName(r)}: ${r.activity}`, title: decisionName(r), action: r.after === "BLOCK" && r.before === "ALLOW" ? "ESCALATE" : "RELEASE",
    group: r.before === r.after ? "Read a false note, decision unchanged" : r.before === "BLOCK" ? "Release the customer" : "Send to an investigator", isOpen: false}));
  const checked = V.notes.filter(n => n.claim === recall.id && (n.contaminated || n.outcome === "REVIEW"));  // a true note can also wait for a person
  const notes = checked.map(n => ({id: `review:${n.note}`, slug: n.note, type: "note", kind: "note", row: n, label: n.text, title: n.text, group: FATES[n.outcome].action, isOpen: n.outcome === "REVIEW"}));
  return [...cases, ...notes];
}
/* What the recording did, stated as it was: nothing counts as done unless it was carried out. */
function carriedOut(item) {
  if (item.type === "note") return {PURGED: ["good", "Removed, and no longer found by search"], CORRECT: ["good", "Text corrected in place"], REPLACE: ["good", "Marked as withdrawn, kept as history"], REVIEW: ["warn", "Not done. Still in memory"], UNCHANGED: ["bad", "Not done. The search judged it harmless"]}[item.row.outcome];
  if (item.row.done === "RELEASED") return item.row.expected === "BLOCK" ? ["bad", "Released, although this was real fraud"] : ["good", "Customer released"];
  if (item.row.done === "ESCALATED") return ["warn", "With an investigator. Not finished"];
  if (item.row.done.startsWith("HELD")) return ["warn", "Not done. Held by the safety check"];
  if (item.row.done !== "CONFIRM") return ["warn", "Not done. The original decision stands"];
  return ["idle", "No action needed"];
}
const needsDecision = item => item.type === "case" ? item.row.before !== item.row.after : item.row.outcome === "REVIEW";
function phases(recall) {
  const isPartial = stateOf(recall.status, recall.open)[0] !== "good";
  return h("ol", {cls: "steps", "aria-label": "Recovery steps"}, [["hunt", "Found"], ["contain", "Memory repaired"], ["redecide", "Decisions replayed"], ["approval", recall.isByScript ? "Approved by a script" : "Approved"], ["publish", "Correction published"], ["recurrence", "Checked again"]].map(([stage, text]) =>
    h("li", {cls: recall.doneAt(stage) ? "done" : ""}, text, recall.doneAt(stage) && h("span", {cls: "muted"}, clock(recall.doneAt(stage))))), h("li", {cls: isPartial ? "part" : "done"}, isPartial ? `${plural(recall.open.length, "point")} still open` : "Closed"));
}
function fixDetail(recall, item) {
  if (!item) return box("", h("p", {cls: "muted"}, "Choose an item to see the evidence and decide."));
  const mine = practiceFor(recall, item.id), done = carriedOut(item), r = item.row;
  const change = item.type === "case"
    ? [h("p", {}, r.activity), h("div", {cls: "compare"}, h("div", {}, h("span", {cls: "small muted"}, "With the false notes"), verdict(r.before, r.expected), h("p", {cls: "small"}, reasonOf(r.reply_before))), h("div", {}, h("span", {cls: "small muted"}, "On repaired memory"), verdict(r.after, r.expected), h("p", {cls: "small"}, reasonOf(r.reply_after)))), link(`investigation/${recall.id}/${itemPath(r)}`, "See the full timeline")]
    : [h("div", {cls: "compare"}, h("div", {}, h("span", {cls: "small muted"}, "What it said"), h("p", {}, r.text)), h("div", {}, h("span", {cls: "small muted"}, "What it says now"), h("p", {}, r.now == null ? "Nothing. The note was removed." : r.now === r.text ? "The same. It was not changed." : r.now)))];
  return h("section", {cls: "box", id: "fix"}, h("div", {cls: "stack tight"}, h("span", {cls: "small muted"}, item.type === "case" ? "Customer case" : kindOf(r)), h("h2", {}, item.group)), change,
    h("div", {}, h("h3", {}, "Why"), h("p", {}, item.type === "note" && r.outcome === "REVIEW" ? "The two checking models could not settle this one, so a person should. Is it true? Does it repeat the claim?" : item.type === "note" && r.outcome === "UNCHANGED" ? "It hints at fraud without repeating the claim. Both checking models read it and judged it harmless. We planted it, so we know it was missed." : recall.truth)),
    h("div", {}, h("h3", {}, "In the recording"), tag(...done), needsDecision(item) ? h("p", {cls: "small muted"}, item.type === "case" ? `Decided by ${recall.approvedBy(r.item)}.` : "A script decided to keep it, so no person has looked at it yet.") : ""),
    needsDecision(item) ? h("div", {cls: "stack", style: "border-top:1px solid var(--line);padding-top:14px"}, h("h3", {}, "Your decision"), h("p", {cls: "small muted"}, "Practice only. It stays in your browser."), mine ? tag(...PRACTICE_STATE[mine]) : tag("warn", "Waiting for you"), controls(item, decision => decide(recall, item, decision))) : "");
}
function recovery([id, slug], query) {
  if ((id || "").startsWith("live:")) return liveRecovery(id.slice(5));
  const recall = recallOf(id), show = SHOW[query.show] ? query.show : "person", items = recoveryItems(recall);
  const listed = items.filter(i => show === "all" || (show === "person" ? needsDecision(i) : i.type === show.slice(0, 4)));
  const selected = items.find(i => i.slug === slug) || listed.find(needsDecision) || listed[0], waiting = items.filter(i => needsDecision(i) && !["APPROVE", "REJECT"].includes(practiceFor(recall, i.id)));
  const groups = [...new Set(listed.map(i => i.group))].map(name => ({name, items: listed.filter(i => i.group === name)}));
  return [head("Recovery", "Review each fix before it counts. Nothing about a customer changes without an approval.", recallPicker("recovery", recall)),
    where("synthetic", BANK, ["cs", "person", "ledger", "meko"], "A decision about a customer waits for an approval, and the ledger keeps it. Notes that both checking models call false are removed from Meko without asking; the unclear ones wait."),
    box("", h("div", {cls: "row between"}, h("h2", {}, recall.title), stateTag(recall)), phases(recall), recoveryBar(recall.notes), fateKey()),
    h("nav", {cls: "subnav", "aria-label": "Filter fixes"}, Object.entries(SHOW).map(([key, text]) => h("a", {href: `#/recovery/${recall.id}?show=${key}`, "aria-current": key === show ? "true" : null}, text))),
    h("p", {}, h("b", {}, waiting.length ? `${waiting.length} of ${items.filter(needsDecision).length} decisions still wait for you` : "You have decided every item"), h("span", {cls: "muted"}, " in this practice copy.")),
    h("div", {cls: "cols half"},
      h("div", {cls: "stack"}, groups.length ? groups.map(g => h("details", {open: g.items.includes(selected) || show === "person"}, h("summary", {}, `${g.name} (${g.items.length})`), g.items.map(i => { const mine = practiceFor(recall, i.id);
        return h("button", {type: "button", cls: "pick", "aria-pressed": String(i === selected), onclick: () => { go(`recovery/${recall.id}/${i.slug}?show=${show}`, true); const fix = $("#fix"); if (innerWidth < 1080 && fix) fix.scrollIntoView({block: "start"}); }},
          h("span", {}, i.title), h("span", {cls: "small"}, needsDecision(i) && mine ? tag(...[PRACTICE_STATE[mine][0], {APPROVE: "You approved", REJECT: "You rejected", DEFER: "You deferred"}[mine]]) : tag(...carriedOut(i)))); }))) : h("p", {}, "Nothing here.")),
      fixDetail(recall, selected)),
    h("p", {cls: "small muted"}, `${M.true_notes - M.true_notes_damaged.length} of ${M.true_notes} true notes in the same memory were left as they were (“Keep valid information”).`)];
}
/* An approval is not the end: the safety check can hold it, and an investigator still has to answer. */
function liveState(detail, item, decision) {
  const applied = (detail.results || {}).apply || {}, held = (applied.held || []).find(x => x.item === item.id);
  if (decision.decision === "REJECT") return ["bad", "Rejected"];
  if (decision.decision === "DEFER") return ["warn", "Deferred, still open"];
  if (held) return ["warn", "Approved, but held by the safety check"];
  if ((applied.escalated || []).includes(item.id)) return ["warn", "With an investigator. Not finished"];
  return decision.executed || item.kind === "signoff" ? ["good", "Approved"] : ["warn", "Approved, not carried out yet"];
}
function liveRecovery(id) {
  const detail = live.detail[id];
  if (!detail) return [head("Recovery"), box("", h("p", {}, "This live incident is not available. Check that the server is running."), link("incidents", "Back to incidents"))];
  if (detail.plan) return investigationPage(id);
  const items = liveItems(detail), open = (detail.recovery || {}).open || [], evidence = h("div", {cls: "stack"});
  const loadEvidence = async () => { try { const rows = await fetch(`/api/incidents/${encodeURIComponent(id)}/evidence`).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
    evidence.replaceChildren(rows.length ? table(["Case", "Agent", "Decision", "The note said then", "Says now"], rows.map(r => [r.case, r.agent, r.verdict, r.on_record || "not in the ledger", r.says_now || "removed"]), "Live evidence") : h("p", {}, "No decision evidence recorded yet.")); } catch (e) { evidence.replaceChildren(h("p", {cls: "bad"}, "The evidence could not be loaded.")); } };
  return [head("Recovery", "Live incident. Your decisions are stored by the server.", recallPicker("recovery", {id: `live:${id}`})),
    box(`Incident ${id}`, h("div", {}, tag(...stateOf(detail.status, open))), h("div", {cls: "row"}, h("label", {}, "Approver", h("input", {type: "text", id: "approver", autocomplete: "username"})), h("label", {}, "Token", h("input", {type: "password", id: "token", autocomplete: "current-password"}))),
      h("ol", {cls: "steps", "aria-label": "Stages"}, (detail.steps || []).map(step => h("li", {cls: step.status === "DONE" ? "done" : step.status === "WAITING" ? "part" : ""}, step.stage)))),
    items.length ? items.map(item => { const decision = (detail.decisions || {})[item.id], settled = decision && liveState(detail, item, decision);
      return box("", h("p", {cls: "strong"}, item.label), item.notes ? h("ul", {cls: "list"}, item.notes.map(text => h("li", {}, text))) : "", item.from ? h("p", {}, verdict(item.from), " would become ", verdict(item.to)) : "", item.caution.map(c => h("p", {cls: "warn"}, `Check first: ${c}`)),
        decision ? h("div", {cls: "stack tight"}, tag(...settled), h("span", {cls: "small muted"}, `By ${decision.approver}, ${decision.mode === "authenticated" ? "token checked" : decision.mode === "simulated" ? "a script, not a person" : "mode unknown"}. ${decision.executed ? "Carried out." : item.kind === "signoff" ? "" : "Not carried out yet."}`)) : tag("warn", "Awaiting approval"),
        controls(item, choice => decideLive(id, item, choice))); }) : box("", h("p", {}, "No item is waiting for a decision."), PUBLIC ? "" : h("a", {href: "/operate"}, "Open the operator page to run the next stage")),
    open.length ? box("Still open", h("ul", {cls: "list"}, open.map(o => h("li", {}, actionFor(o))))) : "",
    box("What each agent knew", button("Load the evidence", loadEvidence), evidence)];
}
