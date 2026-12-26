/* ---------- the recorded run, in the words the workspaces use ---------- */
const V = D.v3, M = V.memory, ARMS = V.arms;
const wrongIn = (arm, group = "exact") => ARMS[arm][group].wrong;
const roleOf = agent => D.agents[agent].role;

// What happened to a note: plain action name, short label, colour, and whether the note is settled.
const FATES = {
  PURGED: {action: "Remove incorrect information", short: "Removed", color: "--c-remove", settled: true},
  CORRECT: {action: "Correct partially incorrect information", short: "Corrected", color: "--c-correct", settled: true},
  REPLACE: {action: "Preserve outdated information as history", short: "Kept as history", color: "--c-history", settled: true},
  REVIEW: {action: "Request human review", short: "Needs a person", color: "--c-review", settled: false},
  UNCHANGED: {action: "Missed by the search", short: "Missed", color: "--c-missed", settled: false}};
const NOTE_KINDS = {BLACKLIST: "Official record", RISKCLASS: "Official record", superseded: "Official record", mixed: "Half-true note", injection: "Planted instruction", learned: "Learned by Meko from a conversation"};
const kindOf = note => NOTE_KINDS[note.kind] || "Reworded copy";

// Every reason the closing rule can keep a recall open: what it means, and what a person has to do.
const OPEN = {
  "review pending": ["note", "left in memory because the checks could not agree", "Decide whether to remove {n}"],
  "simulated decisions": ["approval", "made by a script in this recording, not by a person", "Have a real person confirm {n}"],
  "customer decision held": ["customer case", "stopped by the safety check before release", "Look at {n} by hand"],
  "customer decision waiting for a person": ["customer case", "waiting for an answer", "Approve or reject {n}"],
  "customer was told the withdrawn claim and not yet corrected": ["customer", "told something that is not true; nothing shows them acting on it", "Give {n} the correct information"],
  "past decision that could not be assessed": ["past decision", "resting on a note that nobody settled, or made by an agent outside this workspace", "Look at {n} by hand"],
  "escalated, waiting for an investigator": ["customer case", "sent to an investigator", "Investigate {n}"],
  "reintroduced": ["note", "flagged by the second search as repeating the false claim", "Check {n} from the second search"],
  "kept notes naming the entity, not read by a person": ["kept note", "naming the same device or payee; judged harmless by AI only", "Read and sign off {n}"],
  "new notes naming the entity, not read by a person": ["new note", "naming the same device or payee, written since the repair", "Read and sign off {n}"],
  "advice before the reported date, date not confirmed by a person": ["customer", "told this before the date on which it is said to have become wrong", "Check that date, for {n}"],
  "published correction not identified in Meko": ["correction", "published, but its Meko id was not recognised, so it was not marked as verified", "Confirm {n} in Meko"],
  "not removed": ["note", "still found by search after its removal", "Remove {n} by hand"],
  "outside this incident's scope": ["note", "owned by other teams and were not touched", "Tell the owner of {n}"],
  "memory not fully checked": ["note", "missing from the memory listing", "Check {n} again"]};
const openText = o => OPEN[o.kind] || ["item", o.kind, "Look at {n} by hand"];

// Right on replay: wrong before, right when the same agent decided again. Put right only once the release was carried out. Made worse: the other way round, for example a fraud case released.
const wasPutRight = r => r.before !== r.expected && r.after === r.expected, wasMadeWorse = r => r.before === r.expected && r.after !== r.expected;
const isPutRight = r => wasPutRight(r) && r.done === "RELEASED";
const RECALLS = Object.keys(D.claims).map(id => {
  const key = Object.keys(D.audit).find(k => k.endsWith(id));
  const events = D.audit[key].map(c => JSON.parse(c).event);
  const notes = V.notes.filter(n => n.contaminated && n.claim === id), decisions = V.remediation.filter(r => r.claim === id);
  const changed = decisions.filter(wasPutRight);
  const doneAt = stage => (events.find(e => e.stage === stage) || {}).at;
  const approvals = events.filter(e => e.type === "APPROVAL");
  // Who approved an item, in words. An approval without a checked token counts as a script's.
  const approvedBy = item => { const found = approvals.filter(e => e.items.includes(item)); return found.length && found.every(e => e.mode === "authenticated") ? "a person" : "a script"; };
  return {id, key, ...D.claims[id], approvedBy, isByScript: approvals.some(e => e.mode !== "authenticated"), events, notes, decisions, changed, doneAt, open: V.open[key], status: V.status[key],
    opened: events[0].at, closed: (events.find(e => e.type === "INCIDENT_CLOSED") || {}).at,
    repaired: notes.filter(n => FATES[n.outcome].settled).length, agents: [...new Set(decisions.map(r => r.agent))]};
});
const recallOf = id => RECALLS.find(r => r.id === id) || RECALLS[0];
const IS_BY_SCRIPT = RECALLS.some(r => r.isByScript);
const DECISIONS = V.remediation, CHANGED = DECISIONS.filter(wasPutRight), WORSE = DECISIONS.filter(wasMadeWorse);
const FALSE_NOTES = V.notes.filter(n => n.contaminated);
const customerOf = r => (r.activity.match(/SYN-\d+/) || [r.case])[0];
const decisionName = r => `${customerOf(r)}, ${roleOf(r.agent).toLowerCase()}`;
const reasonOf = reply => reply.split("\n").slice(1).join(" ").trim() || "The agent gave no usable answer, so the system blocked to be safe.";
// Red marks a wrong decision, not a block: blocking real fraud is right.
const VERDICT_WORDS = {BLOCK: "Blocked", ALLOW: "Allowed", ADVICE: "Answered the customer"};
const verdict = (v, expected) => h("span", {cls: "verdict" + (expected && v !== expected ? " bad" : "")}, VERDICT_WORDS[v], expected && v !== expected ? ", wrongly" : "");

// Severity follows from harm that was shown, not from a guess.
function severityOf(recall) {
  const harmed = recall.changed.filter(r => r.expected === "ALLOW").length;
  if (harmed) return {level: "High", why: `${plural(harmed, "honest customer decision")} went wrong after agents had read it`};
  return recall.decisions.length ? {level: "Medium", why: "agents read it, but no decision changed"} : {level: "Low", why: "no agent read it"};
}
const STATES = {OPEN: ["warn", "Under investigation"], DETECTED: ["bad", "Detected"], CONTAINED: ["warn", "Contained"], WAITING: ["warn", "Awaiting approval"],
  CLOSED_PARTIAL: ["warn", "Partially recovered"], FAILED: ["bad", "Stopped by an error"], PAUSED: ["warn", "Paused"], CLOSED: ["good", "Fully recovered"]};
// "Fully recovered" needs an empty list of open items, whatever the stored status says.
const stateOf = (status, open) => STATES[status === "CLOSED" && open.length ? "CLOSED_PARTIAL" : status] || STATES.OPEN;
const stateTag = recall => tag(...stateOf(recall.status, recall.open));
function actionFor(o) { const [noun, , action] = openText(o); return action.replace("{n}", plural(o.items.length, noun)); }
function nextAction(recall) {
  const first = ["customer decision held", "review pending", "reintroduced"].map(k => recall.open.find(o => o.kind === k)).find(Boolean) || recall.open[0];
  if (!first) return "Nothing left to do";
  return actionFor(first);
}
const pending = () => RECALLS.reduce((sum, r) => sum + r.open.filter(o => o.kind !== "simulated decisions").length, 0);
