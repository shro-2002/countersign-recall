/* ---------- building blocks: every string is set as text, never as HTML ---------- */
const $ = query => document.querySelector(query);
function h(tag, attrs, ...kids) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs || {})) {
    if (value == null || value === false) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else element.setAttribute(name === "cls" ? "class" : name, value === true ? "" : value);
  }
  for (const kid of kids.flat(9)) if (kid != null && kid !== false && kid !== "") element.append(kid instanceof Node ? kid : String(kid));
  return element;
}
function svg(tag, attrs, ...kids) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attrs || {})) element.setAttribute(name, value);
  element.append(...kids);
  return element;
}
const say = text => { $("#say").textContent = text; };
const plural = (n, one, many = one.endsWith("py") ? one.slice(0, -1) + "ies" : one + "s") => `${n} ${n === 1 ? one : many}`;
const sentence = text => text[0].toUpperCase() + text.slice(1);
const link = (path, text, cls) => h("a", {href: "#/" + path, cls}, text);
const button = (text, onclick, cls, attrs) => h("button", {type: "button", cls, onclick, ...attrs}, text);
const box = (title, ...body) => h("section", {cls: "box"}, title && h("h2", {}, title), body);
const head = (title, text, ...side) => h("div", {cls: "head"}, h("div", {}, h("h1", {}, title), text && h("p", {cls: "muted"}, text)), side.length ? h("div", {cls: "row"}, side) : "");
const redline = (wrong, truth, big) => h("div", {cls: "redline" + (big ? " big" : "")}, h("del", {}, h("span", {cls: "sr"}, "False: "), wrong), h("ins", {}, h("span", {cls: "sr"}, "True: "), truth));
const tag = (kind, text) => h("span", {cls: `tag is-${kind} ${kind === "idle" ? "" : kind}`}, text);
function table(columns, rows, label) {
  return h("div", {cls: "scroll", tabindex: "0", role: "region", "aria-label": label},
    h("table", {}, h("thead", {}, h("tr", {}, columns.map(c => h("th", {scope: "col"}, c)))), h("tbody", {}, rows.map(cells =>
      h("tr", {}, cells.map((cell, i) => i ? h("td", {}, cell) : h("th", {scope: "row"}, cell)))))));
}
const when = value => value ? new Date(typeof value === "number" ? value * 1000 : value) : null;
const clock = value => value ? when(value).toISOString().slice(11, 16) + " UTC" : "";
const stamp = value => value ? `${when(value).toISOString().slice(0, 10)} ${clock(value)}` : "time not recorded";

/* ---------- one dialog for confirmations and messages; resolves to the chosen value ---------- */
function ask(title, body, choices) {
  const dialog = $("#dialog"), before = document.activeElement;
  return new Promise(resolve => {
    const close = value => { dialog.oncancel = null; dialog.close(); if (before && before.isConnected) before.focus(); resolve(value); };
    dialog.oncancel = event => { event.preventDefault(); close(null); };
    dialog.replaceChildren(h("div", {cls: "stack"}, h("h2", {id: "dialog-title"}, title), body,
      h("div", {cls: "row"}, choices.map(([text, value, cls]) => button(text, () => close(value), cls)))));
    dialog.showModal();
  });
}
const tell = (title, text) => ask(title, h("p", {}, text), [["Close", null, "primary"]]);
function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], {type: "application/json"}));
  h("a", {href: url, download: name}).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
