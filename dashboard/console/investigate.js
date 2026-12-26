/* ---------- a live investigation: report once, follow it, decide one plan ---------- */
const typed = {operator: "", approver: "", token: ""}, drafts = {}, POLL_MS = 700;  // kept in memory only: gone when the page is closed
const FIELDS = [["reference", "Reference of the withdrawn record", "RC-31"], ["wrong", "What did the agents wrongly believe?", "", 2], ["truth", "What is true?", "", 2],
  ["evidence", "Which evidence proves it?", "The text of the correction. It has to name the device, account or person.", 4], ["source", "Who issued the evidence?", "Payments Risk, 15 December"],
  ["identifiers", "Identifiers, separated by commas", "NPS-4471"], ["aliases", "Other names people use for it, separated by commas", "Northgate Payroll"]];
const PROGRESS = [["Read shared memory", ["intake", "hunt"]], ["Trace the decisions it touched", ["impact"]], ["Repair the memory", ["contain"]], ["Decide those cases again", ["redecide", "queue"]],
  ["Carry out what you approved", ["approval", "apply"]], ["Publish a checked correction", ["correct", "verify", "publish", "selflearn"]], ["Test the agents, search again", ["transfer", "recurrence"]], ["Store the evidence", ["certify"]]];
const canReport = () => live.on && live.settings && live.settings.is_ready;
const isRecordedServer = () => !!(live.settings && live.settings.is_recorded);
async function post(path, body, headers = {}) {
  let response, answer;
  try { response = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json", ...headers}, body: JSON.stringify(body)}); answer = await response.json(); }
  catch (e) { throw new Error("The server could not be reached. Nothing was changed by this page."); }
  if (!response.ok) throw new Error(answer.detail || answer.error);
  return answer;
}
const recordedNote = isReconstructed => isReconstructed ? h("p", {cls: "note"}, h("b", {}, "Reconstructed case. "), "The application is real and runs now. The airline, its customers, the conversations and the models' answers are invented: no model was asked. Your decisions are real and are stored on this computer.") : h("p", {cls: "note"}, h("b", {}, "Demonstration. "), "The application is real and runs now. Meko and the models are stand-ins that repeat the answers of the recorded Cloud run, about invented customers. Your decisions are real and are stored on this computer.");

function report() {
  if (!canReport()) return [head("Report an incident"), box("This needs the live application", h("p", {}, "This page is showing a recording, so nothing can be started here. Run this on your computer to try the whole recovery without keys or cost:"), h("pre", {}, "uv run python scripts/demo_server.py"), link("overview", "Back to overview"))];
  const {report: prefill, agents, scope} = live.settings, isFixed = isRecordedServer(), error = h("p", {cls: "bad", role: "alert"});
  const show = value => Array.isArray(value) ? value.join(", ") : value || "";
  const inputs = FIELDS.map(([name, label, hint, rows]) => { const attrs = {id: `f-${name}`, required: name !== "aliases", readonly: isFixed, placeholder: isFixed ? null : hint}, value = show((prefill || {})[name]);
    return h("label", {cls: "field"}, label, rows ? h("textarea", {...attrs, rows}, value) : h("input", {...attrs, type: "text", value})); });
  const since = h("input", {type: "date", id: "f-since", readonly: isFixed});
  const policy = h("input", {type: "checkbox", id: "f-policy", checked: true}), token = h("input", {type: "password", id: "f-token", autocomplete: "off", required: true, value: typed.operator});
  const start = button("Start investigation", null, "primary", {type: "submit", id: "start"});
  const form = h("form", {cls: "stack", onsubmit: async event => { event.preventDefault(); start.disabled = true; error.textContent = "";
    const read = name => $(`#f-${name}`).value, list = name => read(name).split(",").map(x => x.trim()).filter(Boolean);
    typed.operator = token.value;
    try {
      const {id} = await post("/api/investigations", {...Object.fromEntries(FIELDS.slice(0, 5).map(([name]) => [name, read(name)])), identifiers: list("identifiers"), aliases: list("aliases"), wrong_since: since.value, remove_when_both_models_agree: policy.checked}, {"X-Countersign-Operator": token.value});
      live.incidents = await fetch("/api/incidents").then(r => r.json()); await loadLive(id); go(`recovery/live:${id}`);
    } catch (e) { error.textContent = e.message; start.disabled = false; } }},
    inputs, h("label", {cls: "field"}, "Since when is it wrong (UTC)? Leave empty if it was never true.", since), h("label", {cls: "check"}, policy, h("span", {}, h("b", {}, "Remove a note without asking when both checking models call it false."), " Unsure notes and every customer case always come to you.")),
    h("label", {cls: "field"}, "Operator token", token), error, h("div", {cls: "row"}, start));
  return [head("Report an incident", "Say what was wrong and what proves it. Countersign does the rest and stops only where a person has to decide."), isFixed ? recordedNote(live.settings.is_reconstructed) : "",
    h("div", {cls: "cols"}, box("What happened", form, isFixed ? h("p", {cls: "small muted"}, "The text is fixed here, because the recorded answers belong to exactly this report.") : ""),
      h("div", {cls: "stack", style: "gap:24px"}, box("What will be checked", h("p", {}, `The memory of ${plural(agents.length, "agent")}: ${agents.join(", ")}.`), h("p", {cls: "small muted"}, `Memory owners in scope: ${scope.join(", ")}. This is a workspace setting. A report cannot change it.`)),
        box("What happens next", h("ol", {cls: "plain"}, ["Every note in scope is read, and past decisions are traced.", "You decide the unclear notes.", "Memory is repaired, and the affected cases are decided again.", "What customers were told is compared with what they did next.", "You decide the cases where somebody was harmed, or where the record cannot tell.", "A correction is published, memory is searched again, and you get a report."].map(t => h("li", {}, t))))))];
}

function progress(detail) {
  const status = Object.fromEntries(detail.steps.map(s => [s.stage, s.status])), isDone = stages => stages.every(s => status[s] === "DONE"), now = PROGRESS.findIndex(([, stages]) => !isDone(stages));
  const word = i => i < now || now < 0 ? "Done" : i > now ? "" : detail.running ? "Working" : detail.status === "WAITING" ? "Waiting for you" : "Stopped";
  return h("ol", {cls: "steps", id: "progress", "aria-label": "Progress"}, PROGRESS.map(([text], i) => h("li", {cls: {Done: "done", "": "", Working: "part"}[word(i)] ?? "part"}, text, h("span", {cls: "muted"}, word(i)))));
}
const draftOf = id => drafts[id] || (drafts[id] = {});
function choice(id, item, options) {
  const draft = draftOf(id);
  return h("fieldset", {cls: "choice"}, h("legend", {cls: "sr"}, `Your decision: ${item.text || item.activity}`), options.map(([value, label]) =>
    h("label", {}, h("input", {type: "radio", name: item.id, value, checked: draft[item.id] === value, onchange: () => { draft[item.id] = value; countDrafts(id); }}), label)));
}
const OPINION = {PURGE: "false", CORRECT: "half true", REPLACE: "an old record", REVIEW: "unclear", KEEP: "fine"};
const readBy = note => note.read_by.length ? `Read by ${plural(note.read_by.length, "past decision")}: ${note.read_by.slice(0, 4).map(r => `${r.agent} ${{BLOCK: "blocked", ALLOW: "allowed", ADVICE: "answered"}[r.verdict]} ${r.case}`).join(", ")}${note.read_by.length > 4 ? " and more" : ""}.` : "No past decision read it.";
const noteItem = (id, n) => h("li", {cls: "stack tight"}, h("p", {cls: "strong"}, n.text),
  h("p", {cls: "small muted"}, `${n.first === "KEEP" && n.second === "KEEP" ? "Both models call it fine, but a safety rule sends notes with unusual characters or commands to a person" : `First model: ${OPINION[n.first] || "no answer"}. Second model: ${OPINION[n.second] || "no answer"}`}. ${n.recommended_by === "both checking models" ? "" : `Reviewing model suggests: ${n.recommendation === "PURGE" ? "remove" : "keep"}. `}${readBy(n)}`), choice(id, n, [["APPROVE", "Remove it"], ["REJECT", "Keep it"], ["DEFER", "Decide later"]]));
/* What a wrong note did to a customer. The server decides the class (harm.py); these are its words for people. */
const HARM = {"decision changed": ["bad", "Decision changed", "The same agent decides differently on repaired memory. You decide what happens."],
  "relied on wrong advice": ["bad", "Acted on wrong advice", "The customer was told the false claim and acted on it. No decision has to change for this to be harm. You decide."],
  "not enough evidence": ["warn", "The record cannot settle it", "The trace has a gap, contradicts itself, or the two models disagree. You decide."],
  "exposed, no harm shown": ["idle", "Exposed, no harm shown", "A false note was read or passed on. Nothing shows a customer acting on it. Nobody is asked."],
  "unaffected": ["good", "Unaffected", "No repaired note was read, or it was still true at that time and the decision did not change."],
  "not assessed": ["warn", "Not assessed", "Rests on a note that nobody settled, or the agent is not in this workspace. Stays open."]};
const told = p => h("ol", {cls: "time"}, h("li", {cls: "is-bad"}, h("time", {}, stamp(p.told_at)), h("div", {}, h("b", {}, "The customer was told"), h("blockquote", {}, p.told))),
  h("li", {}, h("time", {}, stamp(p.acted_at)), h("div", {}, h("b", {}, "The record then says"), h("blockquote", {}, p.acted))),
  p.later_decisions.map(d => h("li", {}, h("time", {}, stamp(d.at)), h("div", {}, h("span", {}, verdict(d.verdict), ` by the ${d.agent}`), h("span", {cls: "small muted"}, "This decision can be right under the true rule. It does not undo what the customer was told.")))));
const finding = c => HARM[c.harm_class] ? h("div", {cls: "stack tight"}, tag(...HARM[c.harm_class].slice(0, 2)), h("p", {cls: "small"}, c.basis)) : "";
const caseDecision = (id, c) => h("div", {cls: "stack tight agent"}, c.before === "ADVICE" ? h("p", {}, `${sentence(c.agent)}: `, verdict(c.before), h("span", {cls: "muted"}, ". There was no decision to make again.")) : h("p", {}, `${sentence(c.agent)}: `, verdict(c.before), h("span", {cls: "muted"}, " before, "), c.is_answered ? [verdict(c.after), h("span", {cls: "muted"}, " when decided again on repaired memory.")] : h("span", {cls: "warn"}, "no usable answer when asked again.")),
  finding(c), c.proposal ? [told(c.proposal), h("div", {cls: "note"}, h("b", {}, "Proposed next steps"), h("ul", {cls: "plain"}, c.proposal.next.map(t => h("li", {}, t))))] : "",
  c.reason ? h("p", {cls: "small"}, h("b", {}, "Reason now: "), c.reason) : "", h("details", {cls: "small"}, h("summary", {}, `What it had relied on (${c.relied_on.length})`), h("ul", {cls: "list"}, c.relied_on.map(t => h("li", {}, t)))),
  c.caution.map(t => h("p", {cls: "small warn"}, `Check first: ${t}`)), choice(id, c, c.action === "ESCALATE" ? [["APPROVE", c.proposal ? "Send to an investigator with this proposal" : "Send to an investigator"], ["REJECT", "Leave as it was"], ["DEFER", "Decide later"]] : [["APPROVE", "Release the customer"], ["REJECT", "Keep the block"], ["DEFER", "Decide later"]]));
/* Lists a person confirms after closing. Leaving one open keeps the recall partly recovered. */
const LATE_LISTS = {
  "new-mentions": {of: plan => plan.new_mentions, title: n => `Notes written since the repair that name the same thing (${n})`, hint: () => "If one of them is wrong, leave this open and report a new incident.", yes: n => `I have read these ${n} notes and none is wrong.`},
  "reported-date": {of: plan => plan.before_date, title: n => `Customers who were told this before the reported date (${n})`, hint: plan => `They count as unaffected only because the report says the claim was still true until ${stamp(plan.reported.wrong_since)}. If that date is wrong, leave this open and report a new incident.`, yes: () => "I have checked the date against the evidence, and it is right."}};
function lateList(id, plan, item, list) {
  const draft = draftOf(id), entries = list.of(plan);
  return h("details", {open: true}, h("summary", {}, list.title(entries.length)), h("ul", {cls: "list"}, entries.map(n => h("li", {}, n.text))), h("p", {cls: "small muted"}, list.hint(plan)),
    h("label", {cls: "check"}, h("input", {type: "checkbox", id: `read-${item}`, checked: draft[item] === "APPROVE", onchange: e => { if (e.target.checked) draft[item] = "APPROVE"; else delete draft[item]; countDrafts(id); }}), h("b", {}, list.yes(entries.length))));
}
function mentionList(id, plan) {
  const draft = draftOf(id);
  if (plan.needed.some(i => LATE_LISTS[i])) return h("div", {cls: "stack"}, Object.entries(LATE_LISTS).filter(([item]) => plan.needed.includes(item)).map(([item, list]) => lateList(id, plan, item, list)));
  return h("details", {open: true}, h("summary", {}, `Notes that were kept and name the same thing (${plan.mentions.length})`), h("p", {cls: "small muted"}, "Both models call these fine. Mark any that should go. Those that past decisions read most come first."),
    h("ul", {cls: "list"}, plan.mentions.map(n => h("li", {}, h("label", {cls: "check"}, h("input", {type: "checkbox", "data-mention": n.id, checked: draft[n.id] === "APPROVE", onchange: e => { if (e.target.checked) draft[n.id] = "APPROVE"; else delete draft[n.id]; countDrafts(id); }}), h("span", {}, n.text, h("span", {cls: "small muted"}, ` ${readBy(n)}`)))))),
    h("label", {cls: "check"}, h("input", {type: "checkbox", id: "read-all", checked: draft.mentions === "APPROVE", onchange: e => { if (e.target.checked) draft.mentions = "APPROVE"; else delete draft.mentions; countDrafts(id); }}), h("b", {}, `I have read these ${plan.mentions.length} notes. The ones I did not mark are fine.`)));
}
/* Several agents may have decided the same customer activity: shown once, decided for each agent. */
const caseItems = (id, cases) => [...new Set(cases.map(c => c.activity))].map(activity => h("li", {cls: "stack"}, h("p", {cls: "strong"}, activity), cases.filter(c => c.activity === activity).map(c => caseDecision(id, c))));
/* The button says what will be sent; nothing is chosen in advance. */
function countDrafts(id) {
  const {needed} = live.detail[id].plan, draft = draftOf(id), chosen = needed.filter(i => draft[i]).length, left = $("#left"), send = $("#send");
  if (!send) return;
  left.textContent = `${chosen} of ${needed.length} decided`; send.disabled = !chosen;
  send.textContent = needed.every(i => ["APPROVE", "REJECT"].includes(draft[i])) ? live.detail[id].status.startsWith("CLOSED") ? "Record my decisions" : "Record my decisions and continue" : "Record what I have decided so far";
}
async function sendPlan(id) {
  const {plan} = live.detail[id], draft = draftOf(id), count = (items, value) => items.filter(i => draft[i.id] === value).length, notes = [...plan.notes, ...plan.mentions];
  const removal = live.detail[id].status.startsWith("CLOSED") ? "should go. This needs a new incident report: this recall is over" : "will be deleted from shared memory. Meko cannot bring it back";
  const releases = plan.cases.filter(c => c.action !== "ESCALATE"), effects = [[count(notes, "APPROVE"), "note", removal], [count(plan.notes, "REJECT"), "note", "will stay in shared memory"],
    [count(releases, "APPROVE"), "customer", "will be released"], [count(plan.cases, "APPROVE") - count(releases, "APPROVE"), "case", "will go to an investigator"], [count(plan.cases, "REJECT"), "case", "will stay as decided. A rejection is final"], [Object.values(draft).filter(d => d === "DEFER").length, "item", "will wait"]];
  typed.approver = $("#approver").value.trim(); typed.token = $("#token").value;
  if (!await ask("Record these decisions?", h("ul", {cls: "list"}, effects.filter(([n]) => n).map(([n, noun, what]) => h("li", {}, `${plural(n, noun)} ${what}.`)), draft["reported-date"] && h("li", {}, "You confirm that the reported date is right."), (draft.mentions || draft["new-mentions"]) && h("li", {}, "You confirm that you read the listed notes.")), [["Record", true, "primary"], ["Go back", false]])) return;
  try {
    const out = await post(`/api/incidents/${encodeURIComponent(id)}/decisions`, {approver: typed.approver, token: typed.token, decisions: draft});
    drafts[id] = {}; await loadLive(id); render(true); scrollTo(0, 0); follow(id); say("The server stored your decisions");
    if ((out.ignored || []).length) await tell("Partly recorded", `An earlier decision stands for ${plural(out.ignored.length, "item")}.`);
  } catch (e) { await tell("Nothing was recorded", e.message); }
}
/* While stages run, ask the server for news and draw the page again only when something changed. */
async function follow(id) {
  if (follow.id === id) return;
  follow.id = id;
  try {
    while (live.detail[id].running && location.hash.includes(encodeURIComponent(`live:${id}`).replace("%3A", ":"))) {
      const before = JSON.stringify(live.detail[id]);
      await new Promise(done => setTimeout(done, POLL_MS));
      await loadLive(id);
      if (JSON.stringify(live.detail[id]) !== before) { render(true); say(`${live.detail[id].plan.needed.length ? "Your decision is needed" : "Progress updated"}`); }
    }
  } catch (e) { say("The server did not answer. Reload the page to go on."); }
  finally { follow.id = null; }
}
async function resume(id) {
  const token = h("input", {type: "password", value: typed.operator, autocomplete: "off"});
  if (!await ask("Resume the investigation?", h("div", {cls: "stack"}, h("p", {}, "It goes on at the first unfinished step. Nothing that was finished is done twice."), h("label", {cls: "field"}, "Operator token", token)), [["Resume", true, "primary"], ["Cancel", false]])) return;
  typed.operator = token.value;
  try { await post(`/api/incidents/${encodeURIComponent(id)}/resume`, {}, {"X-Countersign-Operator": token.value}); await loadLive(id); render(true); follow(id); }
  catch (e) { await tell("Not resumed", e.message); }
}
function needsYou(id, plan) {
  const waiting = kind => plan[kind].filter(x => plan.needed.includes(x.id)), notes = waiting("notes"), cases = waiting("cases"), isReading = plan.needed.some(i => i === "mentions" || LATE_LISTS[i]);
  if (isRecordedServer()) { typed.approver ||= "reviewer"; typed.token ||= typed.operator; }  // the demonstration prints one token for both roles
  setTimeout(() => countDrafts(id));
  return box("Needs your decision", notes.length ? h("div", {cls: "stack"}, h("h3", {}, `Unclear notes (${notes.length})`), h("ul", {cls: "list"}, notes.map(n => noteItem(id, n)))) : "", isReading ? mentionList(id, plan) : "",
    cases.length ? h("div", {cls: "stack"}, h("h3", {}, `Customer cases (${cases.length})`), h("p", {cls: "small muted"}, "Nothing happens to a customer unless you say so."), h("ul", {cls: "list"}, caseItems(id, cases))) : "",
    h("div", {cls: "row submit"}, h("label", {}, "Your approver name", h("input", {type: "text", id: "approver", autocomplete: "username", value: typed.approver})), h("label", {}, "Approver token", h("input", {type: "password", id: "token", autocomplete: "current-password", value: typed.token})),
      button("Record what I have decided so far", () => sendPlan(id), "primary", {id: "send", disabled: true}), h("span", {id: "left", cls: "muted", "aria-live": "polite"})));
}
function byItself(plan) {
  const isAutomatic = plan.reported.remove_when_both_models_agree, planned = plan.false_notes, done = plan.repairs;
  const rows = planned ? [[isAutomatic ? planned.remove : 0, "false note", "will be removed: both checking models agree, and the reporter allowed it"], [planned.correct, "half-true note", "will be corrected: the false half goes, the true half stays"], [planned.history, "old record", "will be marked as withdrawn and kept as history"]]
    : done ? [[done.removed_by_policy, "false note", "removed, because both checking models agreed"], [done.removed_by_decision, "note", "removed, because you decided so"], [done.corrected, "half-true note", "corrected"], [done.kept_as_history, "old record", "marked as withdrawn and kept as history"]] : [];
  return box(planned ? "What it will do by itself" : "What was repaired", h("p", {}, plan.unread ? `${plan.scanned - plan.unread} of ${plan.scanned} notes were read. The other ${plan.unread} were only searched by name and by meaning.` : `${plan.scanned} notes were read.`), h("ul", {cls: "list"}, rows.filter(([n]) => n).map(([n, noun, what]) => h("li", {}, h("b", {}, plural(n, noun)), ` ${what}.`))));
}
function consequencesBox(plan) {
  const {impact} = plan, {classes, exposed, changed, unanswered, answers, advice_examined} = impact, rows = Object.entries(HARM).filter(([key]) => classes[key]);
  return box("What it did to customers", h("p", {}, h("b", {}, plural(exposed, "past decision")), answers ? [" and ", h("b", {}, plural(answers, "answer")), " to customers"] : "", " had read a note that was repaired.", exposed ? [" Decided again on repaired memory, ", h("b", {}, `${changed} came out differently`), "."] : "", unanswered ? ` For ${unanswered} the agent gave no usable answer.` : ""),
    rows.length ? h("ul", {cls: "harm"}, rows.map(([key, [kind, name, meaning]]) => h("li", {}, h("b", {cls: "num"}, classes[key]), tag(kind, name), h("span", {cls: "small muted"}, meaning)))) : "",
    plan.reported.wrong_since && plan.reported.wrong_since.length ? h("p", {cls: "small"}, `Turns before ${stamp(plan.reported.wrong_since)} count as unaffected, because the claim was still true then, unless the decision came out differently: those go to a person. This rests only on the date in the report.`) : "",
    h("p", {cls: "small muted"}, advice_examined ? "Two models from different families compared each answer with what the customer did next. A finding counts only if both agree and quote the record. Whether a quote is to the point is for you to judge." : plan.before_date.length ? "What customers were told before the reported date was not examined." : "These traces do not record what customers were told, so reliance on wrong advice could not be examined."));
}
function investigationPage(id) {
  const detail = live.detail[id], {plan} = detail, open = (detail.recovery || {}).open || [], isClosed = detail.status.startsWith("CLOSED"), stopped = !detail.running && !isClosed && !plan.needed.length, failed = detail.steps.find(s => s.error && s.status !== "DONE");
  if (detail.running) follow(id);
  return [head("Recovery plan", `Incident ${id}`, recallPicker("recovery", {id: `live:${id}`})), plan.is_recorded ? recordedNote(plan.is_reconstructed) : "",
    box("", h("div", {cls: "row", style: "justify-content:space-between"}, redline(plan.reported.wrong, sentence(plan.reported.truth)), h("div", {id: "state", role: "status"}, detail.running ? tag("warn", "Investigating") : plan.needed.length && !isClosed ? tag("warn", "Waiting for you") : tag(...stateOf(detail.status, open)))), progress(detail),
      stopped ? h("div", {cls: "note warnbox stack"}, h("p", {}, failed ? `It stopped: ${failed.error}` : "It was interrupted. Everything finished so far is safe."), h("div", {}, button("Resume", () => resume(id), "primary", {id: "resume"}))) : ""),
    plan.impact ? consequencesBox(plan) : "",
    plan.needed.length && !detail.running ? needsYou(id, plan) : "",
    plan.scanned ? byItself(plan) : "",
    isClosed ? box("Still open", open.length ? h("ul", {cls: "list"}, open.map(o => h("li", {}, h("b", {}, actionFor(o)), h("div", {cls: "small muted"}, `${sentence(openText(o)[1])}.`)))) : h("p", {}, "Nothing is left open.")) : "",
    plan.scanned ? box("Report", h("p", {}, isClosed ? "What was wrong, what was repaired, who decided, and what is still open. Written by code from the stored records." : "You can read the state so far at any time."), h("div", {}, h("a", {href: `/api/incidents/${encodeURIComponent(id)}/report`, id: "report"}, "Download the recovery report"))) : ""];
}
