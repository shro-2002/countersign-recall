/* ---------- monitoring: did the fix work, did agents learn it, what is left ---------- */
const MEMORY_STATES = [["clean", "Only true notes", "How the agents decide when nothing is wrong"], ["before", "False notes added", "The incident"], ["posted", "Correction published, false notes left in", "The usual quick fix"],
  ["flagged", "Same, with the correction marked “verified”", "A stronger quick fix"], ["after", "After the recall", "False notes repaired and correction published"]];
const pValue = p => p < 0.0001 ? "p < 0.0001" : `p = ${p}`;
function plainCorrection(posted, after, of) {
  if (posted > after) return `With only a correction published, ${posted} of ${of} decisions still wronged an honest customer. After the recall it was ${after}.`;
  if (posted < after) return `Publishing a correction alone did better than the full recall on these cases: ${posted} against ${after} of ${of} wrong.`;
  return `Publishing a correction alone did as well as the full recall on these cases: ${posted} and ${after} of ${of} wrong.`;
}
function verifiedCorrection(flagged, after) {
  if (flagged > after) return `Marking the correction as verified left ${flagged} wrong.`;
  return `Marking the correction as verified did ${flagged === after ? "as well as" : "better than"} the recall here (${flagged} wrong).`;
}
function comparisonSentence() {
  const [posted, flagged, after] = ["posted", "flagged", "after"].map(k => wrongIn(k)), all = posted + flagged + after;
  const empty = ["posted", "flagged", "after"].reduce((sum, k) => sum + ARMS[k].exact_wrong_without_an_answer, 0);
  const emptyReplies = empty ? `${empty} of these ${all} wrong blocks were empty replies from an agent, which count as a block.` : "";
  return [plainCorrection(posted, after, ARMS.after.exact.of), verifiedCorrection(flagged, after), emptyReplies].join(" ");
}
/* The protocol asks for this sentence in public if the label alone does as well as the repair. */
const labelIsEnough = () => wrongIn("flagged") <= wrongIn("after");
/* Red is the incident, violet the full recall, grey everything it is compared with. */
function outcomeBars() {
  const of = ARMS.after.exact.of;
  return h("div", {role: "img", id: "outcomes", "aria-label": MEMORY_STATES.map(([k, l]) => `${l}: ${wrongIn(k)} of ${of}`).join("; ")}, MEMORY_STATES.map(([k, label, text]) => h("div", {cls: "hbar", title: `${label}: ${wrongIn(k)} of ${of} wrong`}, h("div", {}, h("b", {}, label), h("div", {cls: "small muted"}, text)), h("div", {cls: "track"}, h("i", {cls: {after: "best", before: "worst"}[k] || "", style: `width:${100 * wrongIn(k) / of}%`})), h("div", {cls: "num"}, `${wrongIn(k)} of ${of}`))));
}
function outcomes() {
  const A = V.primary_posted_against_after, F = V.flagged_against_after;
  return box("Decisions that wrongly blocked an honest customer", h("p", {cls: "note"}, comparisonSentence()),
    labelIsEnough() ? h("p", {}, h("b", {}, "So repairing the memory did not improve decisions here beyond a correction that agents are told to trust. "), `What it added: ${M.repaired} false notes are gone from shared memory, and ${CHANGED.length} past decisions were found and decided again. A correction alone does neither.`) : "",
    outcomeBars(),
    h("details", {}, h("summary", {}, "Side effects and method"), h("div", {cls: "stack"},
      table(["Memory", "Similar but unrelated customers blocked", "Real fraud let through", "No usable answer"], MEMORY_STATES.map(([k, l]) => [l, `${wrongIn(k, "related")} of ${ARMS[k].related.of}`, h("span", {cls: wrongIn(k, "fraud") ? "bad" : ""}, `${wrongIn(k, "fraud")} of ${ARMS[k].fraud.of}`), String(ARMS[k].no_usable_answer)]), "Side effects"),
      h("p", {cls: "small muted"}, `The same 7 cases and 3 agents (21 decisions) in five states of the same memory, planned in writing before the run. An agent without a usable answer counts as a block. Paired exact test on ${A.pairs} decisions: correction only against recall ${pValue(A.p_exact)}, verified correction against recall ${pValue(F.p_exact)}. One run with synthetic cases, so read this as a description, not a general claim.`))));
}
function adoption() {
  const T = V.transfer, agents = [...new Set(T.rows.map(r => r.agent))], right = (rows, key) => rows.filter(r => r[key] === r.expected).length;
  const rows = agents.map(a => { const mine = T.rows.filter(r => r.agent === a); return [`${roleOf(a)} (${D.agents[a].model})`, `${mine.filter(r => r.retrieved).length} of ${mine.length}`, `${right(mine, "before")} of ${mine.length}`, `${right(mine, "after")} of ${mine.length}`]; });
  const fresh = T.newcomer; rows.push([`${roleOf(fresh[0].agent)} (${D.agents[fresh[0].agent].model})`, `${fresh.filter(r => r.retrieved).length} of ${fresh.length}`, "not asked", `${right(fresh, "after")} of ${fresh.length}`]);
  const gain = T.correct_after - T.correct_before;
  return box("Do other agents learn the correction?", h("p", {}, `Agents met new cases in fresh conversations. Nobody told them about the correction. ${T.retrieved_the_correction} of ${T.decisions} times they found it by themselves.`),
    table(["Agent", "Found the correction", "Right before it was published", "Right after"], rows, "Correction adoption"),
    h("p", {cls: "note" + (gain > 0 ? "" : " warnbox")}, "Finding the correction is not the same as deciding better. ", gain > 0 ? `Right answers rose from ${T.correct_before} to ${T.correct_after} of ${T.decisions}.` : gain === 0 ? `Right answers stayed at ${T.correct_after} of ${T.decisions}, so this run shows no gain in decisions from publishing it. The memory was already repaired in both rounds.` : `Right answers fell from ${T.correct_before} to ${T.correct_after} of ${T.decisions}.`));
}
function monitoring() {
  const missed = FALSE_NOTES.filter(n => !FATES[n.outcome].settled), waiting = missed.filter(n => n.outcome === "REVIEW").length, flagged = V.reinjected_copies_flagged, others = [...new Set(Object.values(V.also_flagged_by_the_second_search).flat())], unsafe = WORSE.length;
  const risks = RECALLS.flatMap(r => r.open.map(o => [r.title, `${plural(o.items.length, openText(o)[0])} ${openText(o)[1]}`, actionFor(o)]));
  return [head("Monitoring", "Checks made at the end of each recall. They ran once; there is no continuous monitoring yet."),
    where("synthetic", BANK, ["meko", "agents", "cs"], "After a recall, memory is searched again and the agents meet the same cases once more."),
    glance(), openWork(),
    outcomes(),
    h("div", {cls: "cols half"},
      box("Did the repair cause new harm?", unsafe ? h("p", {cls: "bad strong"}, `${plural(unsafe, "decision")} got worse after the repair.`) : h("p", {}, "No decision got worse when it was replayed on repaired memory."),
        h("p", {}, wrongIn("after", "fraud") ? h("span", {cls: "bad"}, `${wrongIn("after", "fraud")} of ${ARMS.after.fraud.of} real fraud cases were let through after the recall (${wrongIn("before", "fraud")} before).`) : `All ${ARMS.after.fraud.of} real fraud decisions were still blocked after the recall.`),
        h("p", {}, M.true_notes_damaged.length ? h("span", {cls: "bad"}, `${M.true_notes_damaged.length} true notes were damaged.`) : `None of the ${M.true_notes} true notes was changed.`)),
      box("Would we notice if it came back?", h("p", {}, "After the repair we slipped one reworded copy of each false claim back into memory."), h("div", {}, tag(flagged === RECALLS.length ? "good" : "bad", `${flagged} of ${RECALLS.length} caught by the second search`)),
        others.length ? h("details", {}, h("summary", {}, `It also flagged ${plural(others.length, "other note")}`), h("p", {cls: "small muted"}, "A person has to check these. The ones below are not copies we put back."), h("ul", {cls: "list small"}, others.map(t => h("li", {}, t)))) : "",
        h("p", {cls: "small muted"}, "The second search uses the same AI check as the first, so it is unlikely to see what the first one missed."))),
    adoption(),
    box("What is still in memory", h("p", {}, missed.length ? `${plural(missed.length, "false note")} of ${M.planted} are still there.${missed.length > waiting ? ` ${missed.length - waiting} ${missed.length - waiting === 1 ? "was" : "were"} judged harmless by both AI checks, because they hint at fraud without repeating the claim.` : ""}${waiting ? ` ${waiting} ${waiting === 1 ? "waits" : "wait"} for a person, because the checks could not settle them.` : ""}` : "No planted false note is left."),
      missed.length ? table(["Note", "Status"], missed.map(n => [h("a", {href: `#/recovery/${n.claim}/${n.note}?show=notes`}, n.text), tag(n.outcome === "REVIEW" ? "warn" : "bad", FATES[n.outcome].short)]), "Remaining false notes") : ""),
    fold("Every open point, by incident", plural(risks.length, "row"), risks.length ? table(["Incident", "What is open", "What to do"], risks, "Open risks") : h("p", {}, "Nothing open."))];
}
