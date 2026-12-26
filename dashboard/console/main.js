/* ---------- shell: sidebar, routes, theme, start ---------- */
const WORKSPACES = {
  overview: ["Overview", overview, "M4 5h7v7H4zM13 5h7v4h-7zM13 12h7v7h-7zM4 15h7v4H4z"], report: ["Report an incident", report, "M12 5v14M5 12h14"], incidents: ["Incidents", incidents, "M12 4 21 19H3zM12 10v4M12 16.6v.2"],
  investigation: ["Investigation", investigation, "M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13M15.5 15.5 21 21"], recovery: ["Recovery", recovery, "M4 12a8 8 0 1 1 2.6 5.9M4 20v-5h5"],
  monitoring: ["Monitoring", monitoring, "M3 12h4l3-7 4 14 3-7h4"], audit: ["Audit and evidence", audit, "M12 3 20 6v6c0 5-3.6 7.8-8 9-4.4-1.2-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-5"]};
function route() {
  const [path, search] = location.hash.replace(/^#\/?/, "").split("?"), [workspace, ...rest] = path.split("/").map(decodeURIComponent);
  return {workspace: WORKSPACES[workspace] ? workspace : "overview", rest, query: Object.fromEntries(new URLSearchParams(search || ""))};
}
let keepScroll = false;
function go(path, isSamePlace) {
  keepScroll = !!isSamePlace;
  if (location.hash === "#/" + path) render(keepScroll); else location.hash = "#/" + path;
}
/* Drawing a page again replaces its elements; this finds the one that had the keyboard focus. */
const nameOf = element => [element.tagName, element.id, element.dataset.node, element.getAttribute("aria-label"), element.id ? "" : element.firstChild && element.firstChild.textContent].join("|");
function render(isSamePlace) {
  const {workspace, rest, query} = route(), [title, view] = WORKSPACES[workspace], main = $("#main"), y = scrollY;
  let content;
  try { content = view(rest, query); }
  catch (error) { console.error(error); content = [head(title), box("This page could not be shown", h("p", {}, "The recorded data for it is missing or damaged. The other workspaces still work."), link("overview", "Back to overview"))]; }
  const focused = main.contains(document.activeElement) && isSamePlace ? nameOf(document.activeElement) : null;
  main.replaceChildren(...[content].flat(9).filter(x => x instanceof Node));
  document.title = `${title}, Countersign Recall`;
  document.querySelectorAll("#nav a").forEach(a => a.dataset.key === workspace ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  main.querySelectorAll(".subnav [aria-current]").forEach(a => { a.parentElement.scrollLeft = a.offsetLeft - a.parentElement.offsetLeft - 40; });
  menu(false);
  if (isSamePlace) {
    const again = focused && [...main.querySelectorAll("a,button,input,select,summary")].find(e => nameOf(e) === focused);
    if (focused) (again || main).focus({preventScroll: true});
    return scrollTo(0, y);
  }
  scrollTo(0, 0); say(title);
  if (tour.step < 0 && render.started) main.focus({preventScroll: true});
  render.started = true;
}
addEventListener("hashchange", () => { render(keepScroll); keepScroll = false; });

function menu(isOpen) { document.body.classList.toggle("menu-open", isOpen); $("#menu").setAttribute("aria-expanded", String(isOpen)); }
$("#menu").onclick = event => { event.stopPropagation(); menu(!document.body.classList.contains("menu-open")); };
document.addEventListener("click", e => { if (!$("#side").contains(e.target)) menu(false); });
document.addEventListener("keydown", e => { if (e.key === "Escape") menu(false); });
$("#nav").append(...Object.entries(WORKSPACES).map(([key, [title, , path]]) => h("a", {href: "#/" + key, "data-key": key, title, hidden: key === "report"}, icon(path), h("span", {cls: "label"}, title), key === "monitoring" && pending() ? h("span", {cls: "count", title: "open points"}, pending()) : "")));
const setNarrow = isNarrow => { document.body.classList.toggle("is-narrow", isNarrow); localStorage.setItem("countersign.narrow", isNarrow ? "1" : ""); $("#collapse").replaceChildren(icon(isNarrow ? "M9 5l7 7-7 7" : "M15 5l-7 7 7 7"), h("span", {cls: "label"}, "Collapse")); $("#collapse").setAttribute("aria-label", isNarrow ? "Expand the sidebar" : "Collapse the sidebar"); };
$("#collapse").onclick = () => setNarrow(!document.body.classList.contains("is-narrow"));
setNarrow(!!localStorage.getItem("countersign.narrow"));
$("#guide").append(icon("M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18M9.5 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-.9.7-.9 1.4M12 16.6v.2"), h("span", {cls: "label"}, "2-minute walkthrough")); $("#guide").title = "One real decision, step by step"; $("#guide").onclick = () => { menu(false); startWalkthrough(); };
$("#evidence").append(icon("M9 4h6v3H9zM7 5.500H5V21h14V5.500h-2M9 13l2 2 4-4"), h("span", {cls: "label"}, "Evidence tour")); $("#evidence").title = "Four stops at the original records"; $("#evidence").onclick = () => { menu(false); startTour(); };
$("#source").href = REPOSITORY;

const THEMES = {dark: "Dark", light: "Light", auto: "Auto"};  // dark first: it is the design; auto follows the computer
function setTheme(theme) { document.documentElement.dataset.theme = theme; localStorage.setItem("countersign.theme", theme); $("#theme").textContent = `Theme: ${THEMES[theme].toLowerCase()}`; $("#theme").setAttribute("aria-label", `Colour theme: ${THEMES[theme]}. Press to change`); $("#theme").title = "Colour theme"; }
$("#theme").onclick = () => { const keys = Object.keys(THEMES); setTheme(keys[(keys.indexOf(document.documentElement.dataset.theme) + 1) % keys.length]); };
setTheme(THEMES[localStorage.getItem("countersign.theme")] ? localStorage.getItem("countersign.theme") : "dark");

function showMode() {
  $("#mode").textContent = live.on ? live.health.is_recorded ? "Demonstration" : "Live and recorded" : "Recorded run"; $("#mode").classList.toggle("live", live.on);
  $("#mode").onclick = () => tell(live.on ? "Live server connected" : "You are looking at a recording", live.on ? `Incidents marked “Live” come from this server (Meko: ${live.health.meko_target}, ledger: ${live.health.database}). Decisions on them need an approver name and token. ${isRecordedServer() ? "Their models and Meko are stand-ins that repeat recorded answers. " : ""}Everything else is a recording.`
    : `The bank test was recorded on Meko Cloud on ${stamp(RECALLS[0].opened).slice(0, 10)}, the two real incidents on 25 and 26 December 2026. The benchmarks ran separately. This page connects to nothing. ${IS_BY_SCRIPT ? "Approvals in the bank test were made by a script; a person approved the repairs in the real incidents. " : ""}Your own decisions are practice and stay in this browser.${PUBLIC ? " Real approvals happen only in the separate, protected live app." : ""}`);
}
$("#sample").hidden = !D.sample;
showMode(); render();
connect().then(() => { if (live.on) { $("#nav [data-key=report]").hidden = !canReport(); showMode(); render(true); } });
