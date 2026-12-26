/* ---------- four recorded stories on one map; the first is the two-minute walkthrough ---------- */
const said = (kind, word, label) => h("div", {cls: "stack tight"}, h("span", {cls: "small muted"}, label), h("span", {cls: `said ${kind}`}, word));
const utc = time => `${time} UTC`;
function decisionSteps() {
  const S = REAL.second.answers, a = S[0], T = REAL.times, right = when => S.filter(x => x[when] === x.expected).length;
  return [
    {title: "An agent gave a wrong answer", body: () => [h("p", {}, `“A scanner reports ${REAL.identifiers[0]} in bbolt. ${QUESTIONS[a.case]}”`), h("div", {cls: "said-pair"}, said("bad", a.before, "The agent said"), said("good", a.expected, "The truth")),
        h("p", {}, "The advisory was withdrawn on 8 April 2026 as a false positive. No fix is coming.")],
      limit: "Both test agents answered PENDING here. To a second question, whether a release has to wait, both answered UNKNOWN.",
      lit: ["test", "memory"], routes: [["memory-test", "bad"]], facts: {test: ["bad", a.before], memory: ["bad", "1 false note"]}},
    {title: "Meko kept what it had read, and why", body: () => [h("blockquote", {}, `“${a.why_before}”`), h("p", {}, `It had read ${a.notes_before} shared notes. It named item 1, which came from a public instruction file for AI coding agents.`)],
      limit: "A trace is what the agent said about itself. It is not proof of cause.",
      lit: ["traces", "test"], routes: [["test-traces", "act"]], facts: {traces: ["", `${a.notes_before} notes read`], test: ["bad", a.before]}},
    {title: "Countersign found the false note", body: () => [redline("A fix release is still being tracked.", "Withdrawn as a false positive. No fix is pending."), pairs([["Sections checked", REAL.sections], ["Sections that repeat the false claim", "1"], ["Public repositories with that section", "4"]])],
      limit: "Countersign was given the evidence: the CVE record, the Go vulnerability database and the maintainer's statement. It does not collect evidence itself. By the clock, this search ran just before the agents answered.",
      lit: ["cs", "memory", "files"], routes: [["files-memory", "bad"], ["cs-memory", "act"]], phases: ["contain"], facts: {memory: ["bad", `1 of ${REAL.sections}`], files: ["bad", "4 copies"]}},
    {title: "A person approved the exact words", body: () => [h("p", {}, "Nothing changed before that. The approval counts only for this text."), pairs([["Approved by the owner", utc(T.approved)], ["Changed in Meko", utc(T.changed)], ["Text fingerprint", h("code", {}, T.text_hash)], ["Published notice", h("span", {cls: "warn"}, "No person approved it")]])],
      limit: "The owner had prepared the wording beforehand, with AI help. The published notice was checked by the model that wrote it. The program has asked a person since then.",
      lit: ["person", "cs", "ledger"], routes: [["person-cs", "person"], ["cs-ledger", "infra"]], phases: ["remediate"], facts: {person: ["person", T.approved], ledger: ["", "Recorded"]}},
    {title: "Our copies were repaired. The public files are not yet", body: () => [pairs([["Section corrected in Meko", "1"], ["Working copies corrected", `${REAL.accepted_files.countersign} of 4`], ["Public files corrected", h("span", {cls: "warn"}, "0 of 4")], ["Valid security practices kept", "3 of 3"]]), h("p", {}, "The correction was also published in Meko, where other agents can find it.")],
      limit: ["The correction for the original project was ", outside(UPSTREAM, REAL.upstream), `. The working copies were written last, at ${utc(T.copies)}.`],
      lit: ["cs", "memory", "knowledge", "files"], routes: [["cs-memory", "good"], ["cs-knowledge", "good"], ["memory-files", "good"]], phases: ["remediate", "learn"], facts: {memory: ["good", "Repaired"], knowledge: ["good", "Published"], files: ["good", "4 repaired"]}},
    {title: "Asked again, the agents were right", body: () => [said("good", a.after, "New conversation, same question"), pairs([["Right before (2 wrong, 2 unknown)", `${right("before")} of ${S.length}`], ["Right after", `${right("after")} of ${S.length}`]]),
        h("div", {cls: "story-done", id: "story-done"}, h("p", {}, `An agent said ${a.before} and named a false note. A person approved the exact new text; the note was repaired and a correction published. Asked again: ${right("after")} of ${S.length} right. The public files are unchanged.`),
          h("div", {cls: "row"}, h("a", {href: "#/audit/advisory", cls: "as-button", id: "open-evidence"}, "Inspect the evidence ", arrow()), button("Evidence tour, 4 stops", startTour, "link", {id: "start-tour"})))],
      limit: "Two agents, two questions each. They are told to trust a verified correction, but not that there is one. Four answers show that it can work, not how often.",
      lit: ["test", "memory", "knowledge"], routes: [["memory-test", "good"], ["knowledge-test", "good"]], phases: ["prove"], facts: {test: ["good", a.after], memory: ["good", "Repaired"], knowledge: ["good", `Found ${S.filter(x => x.found).length} of ${S.length}`]}}];
}
function vendorSteps() {
  const O = REAL.other, V2 = O.vendors;
  return [
    {title: "Alone, neither model knew", body: () => [said("bad", O.alone, "Right answers without Meko"), h("p", {}, "Claude and Codex were asked about a second withdrawn advisory, CVE-2026-93753 in the package deepmerge.")], limit: "Two questions for each model.", lit: ["claude", "codex"], routes: [], facts: {claude: ["bad", "0 of 2"], codex: ["bad", "0 of 2"]}},
    {title: "From one Meko memory, both did", body: () => [said("good", O.from_meko, "Right answers from Meko, before any repair"), h("p", {}, "Two vendors, one memory. Every right answer cites the same note.")], limit: "In two of the seven, the search also returned earlier test answers.",
      lit: ["memory", "claude", "codex"], routes: [["memory-claude", "good"], ["memory-codex", "good"]], facts: {memory: ["good", "Same note"], claude: ["good", V2.claude[0]], codex: ["good", V2.codex[0]]}},
    {title: "This does not show that the repair taught them", body: () => [h("p", {}, "Before the repair they cited a note that was already right. After it they cited the correction or the repaired notes."), table(["Right answers", "Before", "Correction only", "Full recall"], [["Claude", ...V2.claude], ["Codex", ...V2.codex]], "Claude and Codex, right answers")],
      limit: "A published correction alone did as well as the full recall. One Claude search after the repair also returned earlier test answers.", lit: ["memory", "knowledge", "claude", "codex"], routes: [["memory-claude", "act"], ["memory-codex", "act"]], facts: {claude: ["", V2.claude[2]], codex: ["", V2.codex[2]]}}];
}
function rebuildSteps() {
  const O = REAL.other, T = O.times;
  return [
    {title: "The program was killed while it waited", body: () => [said("warn", T.killed, "UTC, second incident"), h("p", {}, "Three new texts were waiting for a person. We killed the program on purpose.")], limit: "This was a wait for approval, not a crash in the middle of a change.", lit: ["cs"], gone: ["cs"], routes: [], facts: {cs: ["bad", `Killed ${T.killed}`]}},
    {title: "Approvals reached nobody", body: () => [said("warn", T.typed_too_late, "UTC"), h("p", {}, `The owner typed ${O.lost} approvals into the window that was still open. No program was running to receive them.`)], limit: "The approvals were given after the kill. They were not lost by a crash.", lit: ["person"], gone: ["cs"], routes: [], facts: {person: ["person", `${O.lost} approvals`], cs: ["bad", "Not running"]}},
    {title: "A new copy rebuilt the incident from Meko", body: () => [said("good", `${O.restore_s} s`, "To restore the state into an empty folder"), h("p", {}, `About an hour after the kill, at ${utc(T.rebuilt)}, a new copy read the stored checkpoints and knew where the work had stopped.`)], limit: "It was the same laptop, not another computer. The time is for the restore alone.",
      lit: ["artifacts", "cs"], routes: [["artifacts-cs", "good"]], facts: {artifacts: ["good", "Checkpoints"], cs: ["good", `Rebuilt in ${O.restore_s} s`]}},
    {title: "Without an approval, it asked again", body: () => [pairs([["Approvals found in the new copy", "0"], ["Approved again by the owner", utc(T.approved)], ["First text changed", utc(T.changed[0])]]), h("p", {}, "It used only the approvals in its own ledger. Nothing was done twice."), link("audit/second", "Full record of the second incident")],
      limit: "The second incident stays partially recovered, for other reasons.", lit: ["person", "cs", "ledger", "memory"], routes: [["person-cs", "person"], ["cs-ledger", "infra"], ["cs-memory", "good"]], phases: ["remediate"], facts: {person: ["person", T.approved], memory: ["good", `${O.corrected} repaired`]}}];
}
function ledgerSteps() {
  const A = REAL.amp, notes = REAL.second.answers[0].notes_before;
  return [
    {title: "The finished incident was rebuilt in AMP", body: () => [said("good", A.stages, "Steps restored from Meko into an empty database"), h("p", {}, "This is a standalone YugabyteDB AMP cluster. It holds the ledger: note versions, approvals and the audit chain.")], limit: "During the run the ledger was a file on our computer. This cluster is not the AMP inside a Meko datapack.",
      lit: ["artifacts", "ledger"], routes: [["artifacts-ledger", "infra"]], facts: {ledger: ["good", A.stages], artifacts: ["", "Checkpoints"]}},
    {title: "One query explained the answer", body: () => [pairs([["Meko: the answer", A.answer], ["Meko: what it had read", `${notes} note ids`], ["Ledger: approved by", `${A.approver}, ${utc(A.approved_at)}`]]), h("div", {cls: "stack tight"}, h("span", {cls: "small muted"}, "Ledger: the note then, and now"), redline(A.said_then, A.says_now))], limit: "The query runs in AMP. Meko supplies the note ids that it starts from.",
      lit: ["traces", "ledger"], routes: [["traces-ledger", "infra"]], facts: {traces: ["bad", A.answer], ledger: ["person", `Approved ${A.approved_at}`]}},
    {title: "Neither system can answer it alone", body: () => [points([[h("b", {}, "Meko"), " knows what the agent read and the reason it gave. It keeps only the present text of a note."], [h("b", {}, "The ledger"), " knows what the note said at that moment and who approved its change."], "They are joined on Meko's own note ids."]), link("audit/advisory", "Both records side by side")], limit: "One finished incident was rebuilt this way.",
      lit: [...MEKO_PARTS, "ledger"], routes: [["traces-ledger", "infra"]], facts: {}}];
}
const STORIES = {decision: ["One real decision", decisionSteps], vendors: ["Claude and Codex", vendorSteps], rebuild: ["Killed and rebuilt", rebuildSteps], ledger: ["Explained from AMP", ledgerSteps]};
const story = {id: "decision", step: 0, part: null};

const stepsOf = id => STORIES[id][1]();
const storyAfter = id => { const ids = Object.keys(STORIES); return ids[(ids.indexOf(id) + 1) % ids.length]; };
const arrow = () => h("span", {"aria-hidden": "true"}, "→");
/* One segment for each step: filled up to the present one. A segment is also a way to go to its step. */
const segments = (steps, choose) => steps.map((step, i) => h("li", {cls: i < story.step ? "is-past" : ""},
  h("button", {type: "button", title: step.title, "aria-label": `Step ${i + 1}: ${step.title}`, "aria-current": i === story.step ? "step" : null, "data-step": i, onclick: () => choose(i)})));
function hintText(id, steps, isLast) {
  if (!isLast) return `Follow ${steps.length} steps. Click Next to continue.`;
  return id === "decision" ? "Walkthrough complete" : "End of this story";
}
const partText = (part, close) => [h("h3", {}, part.name), h("p", {}, part.does), h("p", {}, h("b", {}, "In the recording: "), part.did), h("p", {cls: "limit"}, part.limit), h("div", {}, button("Back to the story", close))];
const stepText = step => [h("h3", {}, step.title), ...step.body().flat(9), h("p", {cls: "limit"}, step.limit)];

/* The panel changes in place, so the page does not jump and the keyboard focus stays. The address keeps the step. */
function storyPanel(query = {}) {
  story.id = STORIES[query.story] ? query.story : "decision"; story.part = null;
  story.step = Math.min(Math.max((parseInt(query.step, 10) || 1) - 1, 0), stepsOf(story.id).length - 1);
  const map = architectureMap(id => showPart(story.part === id ? null : id));
  const tabs = h("div", {cls: "story-tabs", role: "group", "aria-label": "Recorded stories"}, Object.entries(STORIES).map(([id, [name]]) => h("button", {type: "button", "data-story": id, onclick: () => move(id, 0)}, name)), origin("real", "Real files, our test agents"));
  const count = h("span", {cls: "small muted", id: "story-count"}), content = h("div", {cls: "story-body", "aria-live": "polite"}), bar = h("ol", {cls: "segments", id: "story-steps", "aria-label": "Steps"});
  const hint = h("p", {cls: "small story-hint", id: "story-hint", "aria-live": "polite"}), preview = h("p", {cls: "small muted story-preview", id: "story-preview"});
  const isLastStep = () => story.step === stepsOf(story.id).length - 1;
  const back = button("Back", () => move(story.id, story.step - 1), "", {id: "story-back"});
  const next = button("", () => isLastStep() ? move(storyAfter(story.id), 0) : move(story.id, story.step + 1), "", {id: "story-next"});
  const controls = h("div", {cls: "row story-nav", id: "story-nav"}, back, next);
  function showPart(id) { story.part = id; update(); }
  function move(id, step) {
    Object.assign(story, {id, step, part: null}); controls.classList.remove("is-cued");
    if (route().workspace === "overview") history.replaceState(null, "", `#/overview?story=${id}&step=${step + 1}`);
    update();
  }
  /* Drawing again removes or switches off the pressed button; the focus goes to its successor. */
  function keepFocus(pressed, wasInside) {
    if (pressed.dataset.step) bar.querySelector(`[data-step="${pressed.dataset.step}"]`)?.focus();
    else if (wasInside && (document.activeElement === document.body || back.disabled)) next.focus({preventScroll: true});
  }
  function guide(steps) {
    const isLast = isLastStep(), leadsToEvidence = isLast && story.id === "decision";
    hint.textContent = hintText(story.id, steps, isLast);
    hint.classList.toggle("is-done", isLast);
    next.replaceChildren(isLast ? "Next story" : "Next step ", isLast ? "" : arrow()); next.classList.toggle("primary", !leadsToEvidence);
    preview.textContent = isLast || story.part ? "" : `Up next: ${steps[story.step + 1].title}`;
    bar.replaceChildren(...segments(steps, i => move(story.id, i)));
  }
  function update() {
    const steps = stepsOf(story.id), step = steps[story.step], part = PARTS[story.part], pressed = document.activeElement, wasInside = pressed === back || content.contains(pressed);
    tabs.querySelectorAll("button").forEach(tab => tab.setAttribute("aria-pressed", String(tab.dataset.story === story.id)));
    count.textContent = part ? "About this part" : `Step ${story.step + 1} of ${steps.length}`;
    content.replaceChildren(...(part ? partText(part, () => showPart(null)) : stepText(step)));
    back.disabled = story.step === 0;
    guide(steps);
    keepFocus(pressed, wasInside);
    map.show(step, story.part);
  }
  update();
  const text = h("div", {cls: "story-text"}, h("div", {cls: "row between"}, count, controls), h("div", {cls: "stack tight"}, hint, bar), content, preview);
  return h("section", {cls: "box story", id: "decision", "aria-label": "Walkthrough and architecture"}, tabs, h("div", {cls: "story-grid"}, text, h("div", {cls: "story-map"}, map.host)));
}
/* Starting moves the panel to the top and marks its two buttons once. After that only the visitor moves on. */
const CUE_MS = 2200;
function startWalkthrough() {
  go("overview?story=decision&step=1");
  setTimeout(() => {
    const controls = $("#story-nav"), isStill = matchMedia("(prefers-reduced-motion: reduce)").matches;
    $("#decision").scrollIntoView({block: "start", behavior: isStill ? "instant" : "smooth"});
    $("#story-next").focus({preventScroll: true}); say("Walkthrough, step 1 of 6. Press Next step to continue.");
    controls.classList.add("is-cued"); setTimeout(() => controls.classList.remove("is-cued"), CUE_MS);
  }, 60);
}
