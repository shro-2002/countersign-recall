/* ---------- the architecture as it was used: parts are buttons, routes light up with the story ---------- */
const PARTS = {
  files: {name: "Instruction files", sub: "Public, for coding agents", icon: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6", does: "Files that tell AI coding agents how to work. Copies spread between repositories.",
    did: "In each real incident Countersign read four such files, section by section, and wrote corrected working copies.", limit: "Only our working copies changed. The public files still show the old text."},
  memory: {name: "Shared memory", sub: "Searched by every agent", does: "The notes that all agents read before they answer.",
    did: "Held all 122 sections of the first incident. The approved text was written here first.", limit: "Meko keeps only the present text of a note. The ledger keeps what it said before."},
  traces: {name: "Decision traces", sub: "What it read, and why", does: "Each answer is stored with the notes that the agent had read and the reason it gave.",
    did: "Returned the notes and the stated reason behind the wrong answer PENDING.", limit: "A trace is what the agent said about itself. It is not proof of cause."},
  knowledge: {name: "Knowledge base", sub: "Published corrections", does: "Holds the correction as a document that every agent can find.",
    did: "In the first incident all four searches after the repair found the correction.", limit: "In the first incident no person approved the published notice. The model that wrote it checked it."},
  artifacts: {name: "Artifacts", sub: "Checkpoints, certificates", does: "Stores the state of a running recovery and its certificate.",
    did: "A new copy of the program rebuilt the second incident from here.", limit: "It was the same laptop, and the program was killed while it waited, not in the middle of a change."},
  test: {name: "Test agents", sub: "Reviewer and planner", icon: "M7 9h10v9H7zM12 9V5M10 13v1M14 13v1M4 12v3M20 12v3", does: "Two fresh agents of the program that answer the same questions before and after a repair.",
    did: "First incident: 0 of 4 right before, 4 of 4 after.", limit: "They are told to trust a verified correction, but not that there is one."},
  claude: {name: "Claude", sub: "Second incident", does: "An agent from Anthropic, connected to the same Meko memory.", did: "0 of 2 right alone, 3 of 4 from Meko before any repair, 4 of 4 after it.", limit: "Before the repair it cited a note that was already right. This does not show that the repair taught it."},
  codex: {name: "Codex", sub: "Second incident", does: "An agent from OpenAI, connected to the same Meko memory.", did: "0 of 2 right alone, 4 of 4 from Meko before any repair, 4 of 4 after it.", limit: "In two of its right answers the search also returned earlier test answers."},
  person: {name: "A person", sub: "Approves with a token", icon: "M12 4a3.800 3.800 0 1 1 0 7.600A3.800 3.800 0 0 1 12 4M4.500 20.500c.6-4.200 3.600-6.300 7.500-6.300s6.900 2.100 7.500 6.300", does: "Reads the exact new wording and approves or rejects it.",
    did: "Every rewrite in the two real incidents was approved before it was carried out.", limit: "One person approved everything, and that person built Countersign."},
  cs: {name: "Countersign", sub: "Runs by itself until a person is needed", icon: "M4 12a8 8 0 1 1 2.600 5.900M4 20v-5h5", does: "Finds the false note, traces who read it, repairs it, publishes the correction and tests the agents again. In the real incidents every repair waited for an approval.",
    did: "First incident: 122 sections read, one found wrong, one changed.", limit: "It is given the evidence. It does not collect evidence itself."},
  ledger: {name: "Ledger", sub: "A file in the runs. Incident 1 later rebuilt in YugabyteDB AMP", icon: "M5 6.500C5 4.600 8.100 3 12 3s7 1.600 7 3.500S15.900 10 12 10 5 8.400 5 6.500M5 6.500v11C5 19.400 8.100 21 12 21s7-1.600 7-3.500v-11M5 12c0 1.900 3.100 3.500 7 3.500s7-1.600 7-3.500", does: "Countersign's own database, separate from Meko. It keeps what each note said at any moment and who approved its change.",
    did: "During the run it was a file on our computer. The finished first incident was then rebuilt from Meko in a standalone YugabyteDB AMP cluster, 17 of 17 steps.", limit: "One finished incident was rebuilt this way. This is not the AMP inside a Meko datapack."}};
const PHASES = {contain: "Contain", remediate: "Remediate", learn: "Learn", prove: "Prove"};
const MEKO_PARTS = ["memory", "traces", "knowledge", "artifacts"];

/* Each route as corner points, from the measured boxes b. The lanes keep lines out of the boxes. */
const LANE = {cs: 10, files: 19, agents: 14, ledger: 26};
const toAgent = (from, to, shift = 0) => b => { const x = b.agents.left - LANE.agents + shift; return [[b[from].right, b[from].cy], [x, b[from].cy], [x, b[to].cy + shift], [b[to].left, b[to].cy + shift]]; };
const toCell = (to, shift = 0) => b => { const x = b.meko.left - LANE.cs + shift; return [[x, b.cs.top], [x, b[to].cy + 6], [b[to].left, b[to].cy + 6]]; };
const fromCell = (from, shift = 0) => b => { const x = b.meko.right + LANE.cs + shift; return [[b[from].right, b[from].cy + 6], [x, b[from].cy + 6], [x, b.cs.top]]; };
const toLedger = (from, y) => b => { const x = b.ledger.left - LANE.ledger; return [[b[from].right, b[from].cy], [x, b[from].cy], [x, b.ledger.top + y], [b.ledger.left, b.ledger.top + y]]; };
const across = (from, to) => b => [[b[from].right, b[from].cy], [b[to].left, b[from].cy]];
const fromFiles = b => { const x = b.files.right + LANE.files, y = b.memory.cy - 6; return [[b.files.right, b.files.cy], [x, b.files.cy], [x, y], [b.memory.left, y]]; };
const ROUTES = {"files-memory": fromFiles, "memory-files": b => fromFiles(b).reverse(), "memory-test": toAgent("memory", "test"), "memory-claude": toAgent("memory", "claude"), "memory-codex": toAgent("memory", "codex"), "test-traces": b => toAgent("traces", "test", 7)(b).reverse(), "knowledge-test": toAgent("knowledge", "test", 7),
  "cs-memory": toCell("memory"), "cs-knowledge": toCell("knowledge", 6), "traces-cs": fromCell("traces"), "artifacts-cs": fromCell("artifacts", -5), "person-cs": across("person", "cs"), "cs-ledger": across("cs", "ledger"),
  "traces-ledger": toLedger("traces", 16), "artifacts-ledger": toLedger("artifacts", 16)};
const IDLE = ["files-memory", "memory-test", "memory-claude", "memory-codex", "test-traces", "knowledge-test", "cs-memory", "cs-knowledge", "traces-cs", "artifacts-cs", "person-cs", "cs-ledger", "artifacts-ledger"];
const CORNER = 9, FRESH_MS = 2600;
function rounded(corners) {
  const toward = ([x1, y1], [x2, y2], d) => { const length = Math.hypot(x2 - x1, y2 - y1) || 1, r = Math.min(d, length / 2) / length; return `${x1 + (x2 - x1) * r} ${y1 + (y2 - y1) * r}`; };
  return corners.map((p, i) => !i ? `M${p[0]} ${p[1]}` : i === corners.length - 1 ? `L${p[0]} ${p[1]}` : `L${toward(p, corners[i - 1], CORNER)}Q${p[0]} ${p[1]} ${toward(p, corners[i + 1], CORNER)}`).join("");
}

/* view: {lit, routes: [[id, kind]], facts: {part: [kind, text]}, phases, gone}. show() changes the map in place. */
function architectureMap(onPick) {
  const lines = svg("svg", {"aria-hidden": "true"}), parts = {}, phases = Object.fromEntries(Object.entries(PHASES).map(([key, name]) => [key, h("i", {}, name)]));
  const markers = svg("defs", {}, ...["bad", "good", "act", "infra", "person"].map(kind => svg("marker", {id: `tip-${kind}`, class: `r-${kind}`, viewBox: "0 0 8 8", refX: 7, refY: 4, markerWidth: 5, markerHeight: 5, orient: "auto"}, svg("path", {d: "M0 0L8 4L0 8z"}))));
  const part = (id, ...more) => parts[id] = h("button", {type: "button", cls: `unit p-${id}`, "aria-pressed": "false", "data-node": id, onclick: () => onPick(id)}, h("b", {}, PARTS[id].name), h("span", {}, PARTS[id].sub), more);
  const meko = h("div", {cls: "meko"}, h("h4", {}, "Meko", h("span", {}, "what the agents know")), MEKO_PARTS.map(id => part(id)));
  const agents = h("div", {cls: "agents"}, ["test", "claude", "codex"].map(id => part(id)));
  const host = h("div", {cls: "map", id: "map", role: "group", "aria-label": "Architecture. Choose a part to read what it did."}, lines, part("files"), meko, agents, part("person"), part("cs", h("span", {cls: "phases"}, Object.values(phases))), part("ledger"));
  let view = {}, timer;
  const draw = () => {
    if (getComputedStyle(lines).display === "none") return;
    const at = host.getBoundingClientRect(), boxes = {};
    for (const [id, element] of Object.entries({...parts, meko, agents})) { const r = element.getBoundingClientRect(); boxes[id] = {left: r.left - at.left, right: r.right - at.left, top: r.top - at.top, cy: r.top - at.top + r.height / 2}; }
    const line = (id, kind) => svg("path", {d: rounded(ROUTES[id](boxes)), ...(kind ? {class: `is-on r-${kind}`, "marker-end": `url(#tip-${kind})`} : {})});
    lines.replaceChildren(markers, ...IDLE.map(id => line(id)), ...(view.routes || []).map(([id, kind]) => line(id, kind)));
  };
  new ResizeObserver(draw).observe(host);
  const show = (next, picked) => {
    view = next;
    for (const [id, element] of Object.entries(parts)) {
      element.classList.toggle("is-on", (view.lit || []).includes(id)); element.classList.toggle("is-gone", (view.gone || []).includes(id)); element.setAttribute("aria-pressed", String(id === picked));
      element.querySelectorAll(".fact").forEach(e => e.remove());
      const fact = (view.facts || {})[id]; element.classList.remove("for-bad", "for-good", "for-person"); if (fact && fact[0]) element.classList.add(`for-${fact[0]}`); if (fact) element.append(h("span", {cls: `fact is-${fact[0]}`}, fact[1]));
    }
    for (const [key, element] of Object.entries(phases)) element.classList.toggle("is-on", (view.phases || []).includes(key));
    host.classList.toggle("has-focus", !!(view.lit || []).length); host.classList.add("is-fresh"); clearTimeout(timer); timer = setTimeout(() => host.classList.remove("is-fresh"), FRESH_MS);
    requestAnimationFrame(draw);
  };
  return {host, show};
}

/* The same system in one line, on top of the working pages: which parts this page is about, and whether its data is real. */
const WHERE = [["agents", "Agents", PARTS.test.icon, "act"], ["meko", "Meko", "M12 3l8 4.500v9L12 21l-8-4.500v-9zM4 7.500l8 4.500 8-4.500M12 12v9", "act"], ["cs", "Countersign", PARTS.cs.icon, "act"], ["person", "Person", PARTS.person.icon, "c-review"], ["ledger", "Ledger", PARTS.ledger.icon, "infra"]];
const where = (kind, label, lit, text) => h("div", {cls: "where"}, origin(kind, label), h("ul", {"aria-label": "Parts of the system on this page"}, WHERE.map(([key, name, path, colour]) =>
  h("li", {cls: lit.includes(key) ? "is-on" : "", style: `--part:var(--${colour})`}, icon(path), name, lit.includes(key) && h("span", {cls: "sr"}, " (used here)")))), h("p", {}, text));
const BANK = "Synthetic test: invented bank, live agents";
