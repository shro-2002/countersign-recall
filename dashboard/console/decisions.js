/* ---------- decisions: practice ones stay in this browser, live ones go to the server ---------- */
const PRACTICE = "countersign.decisions.v1", PRACTICE_CHAIN = "countersign.chain.v1";
const practice = () => JSON.parse(localStorage.getItem(PRACTICE) || "{}");
const practiceKey = (recall, item) => `demo|${recall.id}|${item}`;
const practiceFor = (recall, item) => (practice()[practiceKey(recall, item)] || {}).decision;
const live = {on: false, incidents: [], detail: {}};

async function sha(text) {
  if (!(window.crypto && crypto.subtle)) throw new Error("SubtleCrypto unavailable");
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(bytes)].map(x => x.toString(16).padStart(2, "0")).join("");
}
async function verifyChain(records) {
  let previous = null;
  for (let i = 0; i < records.length; i++) {
    const record = JSON.parse(records[i]);
    if (record.seq !== i || record.prev !== previous) return {ok: false, at: i};
    previous = await sha(records[i]);
  }
  return {ok: true, head: previous, n: records.length};
}
async function appendPractice(event) {
  const chain = JSON.parse(localStorage.getItem(PRACTICE_CHAIN) || "[]");
  const prev = chain.length ? await sha(chain[chain.length - 1]) : null;
  chain.push(JSON.stringify({v: 1, seq: chain.length, prev, event: {...event, at: new Date().toISOString()}}));
  localStorage.setItem(PRACTICE_CHAIN, JSON.stringify(chain));
}

/* What each choice would do. A note is removed from Meko; a customer case is released or sent on. */
function consequences(item) {
  if (item.kind === "signoff") return {APPROVE: ["I have read them", "You confirm that you read every note in this list and that none of them repeats the claim."], DEFER: ["Decide later", "Nothing happens. The list stays open."]};
  if (item.kind === "note") return {APPROVE: ["Remove note", "The note is deleted from shared memory. Meko cannot bring it back.", true],
    REJECT: ["Keep note", "The note stays in shared memory and agents keep reading it."], DEFER: ["Decide later", "Nothing happens. The incident stays open."]};
  const go = item.action === "ESCALATE" ? ["Approve", "The case goes to an investigator. The original decision stands until they answer."]
    : ["Approve", "The block is lifted and the customer's transaction goes through."];
  return {APPROVE: go, REJECT: ["Reject", "The original decision stands. A rejection is final."], DEFER: ["Decide later", "Nothing happens. The case keeps waiting."]};
}
async function confirmChoice(item, decision, isLive, extra) {
  const [label, effect, isDestructive] = consequences(item)[decision];
  return ask(`${label}?`, h("div", {cls: "stack"}, h("p", {cls: "strong"}, item.label), h("p", {}, effect), extra && h("p", {cls: "warn"}, extra),
    h("p", {cls: "muted"}, isLive ? "The server checks your token and records this decision." : "This is practice. It stays in your browser and changes nothing in Meko.")),
  [[label, true, isDestructive ? "danger" : "primary"], ["Cancel", false]]);
}
async function decide(recall, item, decision) {
  const earlier = practiceFor(recall, item.id);
  // Same rule as the server: REJECT is final, APPROVE stands unless rejected, DEFER never overrides a decision.
  if (earlier === "REJECT" || (earlier === "APPROVE" && decision !== "REJECT"))
    return tell("An earlier decision stands", earlier === "REJECT" ? "You rejected this item. A rejection is final." : "You approved this item. Only a rejection can change that.");
  if (!await confirmChoice(item, decision, false)) return;
  const all = practice(), key = practiceKey(recall, item.id);
  all[key] = {decision, by: "practice", at: new Date().toISOString(), mode: "browser demo"};
  localStorage.setItem(PRACTICE, JSON.stringify(all));
  try { await appendPractice({type: "APPROVAL", item: key, decision, by: "practice", mode: "browser demo"}); } catch (e) { say("Saved without a hash chain: this page has no SubtleCrypto."); }
  render(true); say(`${consequences(item)[decision][0]} recorded for practice`);
}
const PRACTICE_STATE = {APPROVE: ["good", "Approved in practice. Not carried out: this is a replay."], REJECT: ["bad", "Rejected in practice. The original decision stands."],
  DEFER: ["warn", "Deferred in practice. Still open."]};
function controls(item, onDecide) {
  return h("div", {cls: "row", id: "controls"}, Object.entries(consequences(item)).map(([decision, [label, , isDestructive]]) =>
    button(label, () => onDecide(decision), decision === "APPROVE" ? (isDestructive ? "danger" : "primary") : "", {"aria-label": `${label}: ${item.label}`})));
}

/* ---------- live server ---------- */
async function decideLive(incident, item, decision) {
  const name = ($("#approver").value || "").trim(), token = $("#token").value;
  const against = item.kind === "note" && decision === "APPROVE" && item.recommended !== "PURGE" ? `The reviewing model recommended: ${item.recommended || "nothing"}.` : "";
  if (!await confirmChoice(item, decision, true, against)) return;
  let response, body;
  try {
    response = await fetch(`/api/incidents/${encodeURIComponent(incident)}/approve`, {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({approver: name, token, items: [item.id], decision})});
    body = await response.json();
  } catch (e) { return tell("Nothing was recorded", "The server could not be reached. Check that it is running, then try again."); }
  if (!response.ok) await tell("Nothing was recorded", response.status === 409 ? "An earlier decision stands for this item." : `The server refused: ${body.detail || body.error}`);
  else if ((body.after_execution || []).length) await tell("Recorded, but too late", "The action had already run. Rejecting now does not undo it: follow up by hand.");
  else if ((body.indeterminate || []).length) await tell("Recorded, but the outcome is unknown", "The action was interrupted halfway. Its state is unknown until the server has checked it.");
  else if ((body.ignored || []).length) await tell("Partly recorded", `An earlier decision stands for: ${body.ignored.join(", ")}.`);
  else say("The server stored your decision");
  try { await loadLive(incident); }
  catch (e) { return tell("Reload this page", "The server has answered, but the new state could not be loaded. What you see here may be out of date."); }
  const typed = ["#approver", "#token"].map(id => [id, ($(id) || {}).value]);  // the next item needs them again
  render(true);
  for (const [id, value] of typed) if ($(id) && value) $(id).value = value;
}
async function loadLive(id) {
  const response = await fetch(`/api/incidents/${encodeURIComponent(id)}`);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  live.detail[id] = await response.json();
}
function liveItems(detail) {
  const queue = ((detail.results || {}).queue || {}).queue || [];
  return queue.filter(q => q.action !== "CONFIRM").map(q => ({id: q.id, kind: "case", action: q.action, label: q.activity || q.id, from: q.verdict_before, to: q.verdict_after, caution: q.caution || []}))
    .concat((detail.review || []).map(r => ({id: `review:${r.memory_id}`, kind: "note", label: r.text || r.memory_id, recommended: r.recommendation, caution: []})), signOffs(detail));
}
/* Notes the recall left alone because AI judged them harmless: the server waits for a person to read the list. */
function signOffs(detail) {
  const open = (detail.recovery || {}).open || [], results = detail.results || {};
  const textOf = id => { const note = ((results.hunt || {}).notes || {})[id] || ((results.recurrence || {}).notes || {})[id]; return (note && note.text) || note || id; };
  return [["mentions", "kept notes naming the entity, not read by a person", "Notes that were kept"], ["new-mentions", "new notes naming the entity, not read by a person", "Notes written since the repair"], ["reported-date", "advice before the reported date, date not confirmed by a person", "Reported date"]]
    .flatMap(([id, kind, label]) => open.filter(o => o.kind === kind).map(o => ({id, kind: "signoff", label: `${label}: read and sign off`, notes: o.items.map(textOf), caution: []})));
}
async function connect() {
  if (PUBLIC || !location.protocol.startsWith("http") || location.pathname !== "/") return;
  try {
    const health = await fetch("/health").then(r => r.ok ? r.json() : null);
    if (!health || health.mode !== "live") return;
    live.incidents = await fetch("/api/incidents").then(r => r.json());
    live.settings = await fetch("/api/workspace").then(r => r.ok ? r.json() : null);
    live.on = true; live.health = health;
    await Promise.all(live.incidents.map(i => loadLive(i.id)));
  } catch (e) { say("The live server did not answer. Showing the recorded run only."); }
}
