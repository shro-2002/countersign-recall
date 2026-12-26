/* ---------- two minutes: why did the agent say that? One recorded decision on the real pages ---------- */
const lead = CHANGED.find(r => r.done === "RELEASED" && r.expected === "ALLOW"), leadRecall = lead && recallOf(lead.claim);
/* wait: the event that finishes a step the user does; Skip moves on without it. */
const TOUR = [
  ["overview", "#decision", "Why did the agent say that?", "It relied on item 1, a note that all agents share."],
  ["audit/advisory", "#change", "Who changed the note?", "A person approved these exact words before anything was changed."],
  ["audit/advisory", "#second-run", "What do agents say now?", "Nobody told them that there was a correction."],
  ["audit/integrity", "#integrity", "Can the record be changed later?", "Change one record of the larger test and see it caught.", "verified"]];
const tour = {step: -1, done: new Set()};
function endTour() { tour.step = -1; $("#tour").hidden = true; document.querySelectorAll(".spot").forEach(e => e.classList.remove("spot")); $("#guide").focus(); }
function spotlight() {
  document.querySelectorAll(".spot").forEach(e => e.classList.remove("spot"));
  if (tour.step < 0) return;
  const target = $(TOUR[tour.step][1]);
  if (target) { target.classList.add("spot"); target.scrollIntoView({block: target.offsetHeight > innerHeight * .6 ? "start" : "center"}); if (target.offsetHeight > innerHeight * .6) scrollBy(0, -80); }
}
function showStep(i, isMove = true) {
  if (i < 0 || i >= TOUR.length) return endTour();
  tour.step = i;
  const [path, , title, text, wait] = TOUR[i], isLast = i === TOUR.length - 1, mustAct = wait && !tour.done.has(i);
  if (isMove) go(path);
  const next = button(isLast ? "Finish" : "Next", () => showStep(i + 1), "primary", {disabled: mustAct, id: "tour-next"});
  $("#tour").replaceChildren(h("div", {cls: "stack"}, h("div", {cls: "small muted"}, `Step ${i + 1} of ${TOUR.length}`), h("h2", {id: "tour-title"}, title), h("p", {}, text), wait && tour.done.has(i) ? h("p", {cls: "small"}, "Done. Go on when you are ready.") : "",
    h("div", {cls: "row"}, button("Back", () => showStep(i - 1), "", {disabled: i === 0}), next, mustAct && button("Skip", () => showStep(i + 1)), h("span", {cls: "grow"}), button("Exit", endTour))));
  $("#tour").hidden = false;
  if (isMove) { setTimeout(spotlight, 60); (mustAct ? $("#tour button:not([disabled])") : next).focus(); }
}
document.addEventListener("verified", () => {
  if (tour.step >= 0 && TOUR[tour.step][4] === "verified") { tour.done.add(tour.step); showStep(tour.step, false); setTimeout(spotlight, 60); }
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && tour.step >= 0 && !$("#dialog").open) endTour(); });
function startTour() { tour.done.clear(); showStep(0); }
