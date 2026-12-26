"use strict";
const key = document.querySelector("meta[name=board-key]").content;
const $ = id => document.getElementById(id);
const VIEWS = { priority: "Priorität", status: "Status", questions: "Fragen an mich", faults: "Hinweise", archive: "Archiv", history: "Verlauf" };
let data = null, view = localStorage.getItem("board-view") || "priority", chips = new Set(), held = null, shut = true, dirty = false;
if (!(view in VIEWS)) view = "priority";

// text of the list only ever becomes text, never markup
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "data") Object.assign(e.dataset, v);
    else if (k in e) e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...kids.filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

function say(text, bad = false) {
  $("saved").textContent = text;
  $("saved").classList.toggle("bad", bad);
}

let seen = "";
function take(got) {
  data = { areas: {}, ...got };  // a service started before the areas came does not send them
  seen = got.stamp + got.session.stamp;
  draw();
}

async function load() {
  const r = await fetch("/api/state");
  const got = await r.json();
  if (!r.ok) throw new Error(got.error);
  take(got);
}

async function send(what) {
  say("speichert …");
  try {
    const r = await fetch("/api/do", { method: "POST", headers: { "Content-Type": "application/json", "X-Board": key }, body: JSON.stringify(what) });
    const got = await r.json();
    if (!r.ok) {
      await load();
      say("Nicht gespeichert: " + got.error, true);
      return false;
    }
    take(got);
    say("gespeichert " + new Date().toLocaleTimeString("de-DE"));
    return true;
  } catch (e) {
    say("Nicht gespeichert, das Board läuft nicht mehr", true);
    return false;
  }
}

const need = (c, k) => c.fields[k] || "";
const tests = {
  noue: c => need(c, "UE5") === "nein",
  nogpu: c => need(c, "GPU") === "keine",
  side: c => need(c, "UE5") === "nein" && need(c, "GPU") === "keine" && need(c, "Tokens") !== "hoch" && need(c, "Dauer") !== "lang",
  blocked: c => c.status === "Blockiert",
  check: c => c.status === "Prüfung offen",
};

function shown(from = data.cards) {
  const words = $("find").value.toLowerCase().split(/\s+/).filter(Boolean), cat = $("category").value, state = $("state").value, pr = $("priority").value;
  return from.filter(c => {
    const all = [c.id, c.text, c.category, area(c.category).label, ...c.notes, ...c.subs.map(s => s.text), ...Object.values(c.fields)].join(" ").toLowerCase();
    return words.every(w => all.includes(w)) && (!cat || c.category === cat) && (!state || c.status === state) && (!pr || c.priority === pr) && [...chips].every(x => tests[x](c));
  }).sort(place);
}

// the same order as `next` goes by
const place = (a, b) => !!need(b, "Fest") - !!need(a, "Fest") || a.rank - b.rank;

function hue(text) {
  let n = 0;
  for (const x of text) n = (n * 31 + x.charCodeAt(0)) % 360;
  return n;
}

// an area without a color of its own in board.json gets one from its name
const area = name => data.areas[name] || { short: "", label: name, symbol: "•", color: `${hue(name)} 40% 50%` };

function paint(e, category) {
  e.classList.add("area");
  e.style.setProperty("--k", `hsl(${area(category).color})`);
  return e;
}

// symbol and name beside the color: nobody has to tell the areas apart by color alone
const sign = category => [el("span", { class: "sym", ariaHidden: "true" }, area(category).symbol), el("span", { class: "area-name" }, area(category).label)];

function tile(c, drag = true) {
  const open = c.subs.filter(s => !s.done).length;
  const waits = c.waits, big = data.cards.find(x => x.id === c.parent);
  const tags = el("div", { class: "tags" },
    el("span", { class: "tag" + (c.status === "Blockiert" ? " warn" : "") }, view === "status" ? c.priority : c.status),
    need(c, "UE5") === "ja" && el("span", { class: "tag" }, "UE5"), need(c, "GPU") && need(c, "GPU") !== "keine" && el("span", { class: "tag" }, "GPU " + need(c, "GPU")),
    need(c, "Tokens") === "hoch" && el("span", { class: "tag" }, "Tokens hoch"), need(c, "Dauer") && el("span", { class: "tag" }, need(c, "Dauer")),
    need(c, "Prüfstufe") && el("span", { class: "tag", title: "Prüfstufe" }, "Stufe " + need(c, "Prüfstufe")),
    c.subs.length > 0 && el("span", { class: "tag" }, `${c.subs.length - open}/${c.subs.length} Teile`),
    need(c, "Fest") && el("span", { class: "tag on" }, "fest zuerst"), need(c, "Zurück") && el("span", { class: "tag" }, "zurückgestellt"),
    need(c, "Freigabe") && el("span", { class: "tag warn" }, "braucht dein Ja"), waits.length > 0 && el("span", { class: "tag warn" }, "wartet auf " + waits.join(", ")),
    need(c, "Regression") && el("span", { class: "tag warn" }, "wieder aufgetreten"), c.bad.length > 0 && el("span", { class: "tag warn" }, "Eintrag prüfen"));
  const open_ = (id, text) => el("button", { class: "kin-link", onclick: e => { e.stopPropagation(); detail(id); } }, text);
  const card = el("article", { class: "card" + (c.parts.length ? " big" : ""), tabIndex: 0, data: { id: c.id, family: c.parts.length ? c.id : c.parent }, onmouseenter: () => glow(c), onmouseleave: () => glow(), onfocusin: () => glow(c), onfocusout: () => glow(), onclick: () => c.id && detail(c.id), onkeydown: e => { if (e.key === "Enter" && e.target === card) detail(c.id); } },
    el("div", { class: "top" }, sign(c.category)[0], el("b", {}, c.id || "ohne Nummer"), sign(c.category)[1], c.id === data.session.task && data.session.active && el("span", { class: "tag on" }, "läuft gerade"),
      c.id && el("button", { title: "Verschieben", "aria-label": "Menü für " + c.id, onclick: e => { e.stopPropagation(); menu(c, e.currentTarget); } }, "⋯")),
    big && open_(big.id, `↳ gehört zu ${big.id} ${big.title}`),
    el("p", {}, c.title), tags, c.parts.length > 0 && family(c, open_));
  if (drag && c.id) {
    card.draggable = true;
    card.addEventListener("dragstart", e => { held = c; card.classList.add("held"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.id); });
    card.addEventListener("dragend", () => { held = null; draw(); });
  }
  return paint(card, c.category);
}

const done = c => c.parts.filter(p => p.status === "Erledigt").length;

// all parts of a big card with where they stand, whatever column they are in
function family(c, link) {
  return el("div", { class: "parts" }, el("b", {}, `Unterkarten: ${done(c)} von ${c.parts.length} fertig`),
    ...c.parts.map(p => { const known = data.cards.some(x => x.id === p.id), say = `${p.status === "Erledigt" ? "✓ " : ""}${p.id} ${p.title}`; return el("div", { class: p.status === "Erledigt" ? "over" : "" }, known ? link(p.id, say) : say + " (Archiv)", el("small", {}, `${p.status}, ${p.priority}`)); }));
}

// what belongs together lights up while the mouse or the keyboard is on one of it
function glow(c) {
  const name = c && (c.parts.length ? c.id : c.parent);
  document.querySelectorAll(".card").forEach(x => x.classList.toggle("kin", !!name && x.dataset.family === name));
}

const clear = () => document.querySelectorAll(".before, .end.cards").forEach(x => x.classList.remove("before", "end"));

// drops before the card whose middle the mouse is above
function target(box, y) {
  return [...box.querySelectorAll(".card:not(.held)")].find(x => { const r = x.getBoundingClientRect(); return y < r.top + r.height / 2; }) || null;
}

function column(name, cards, drop, closed = false) {
  const box = el("div", { class: "cards" }, ...(closed ? [] : cards.length ? cards.map(c => tile(c)) : [el("div", { class: "empty" }, "leer")]));
  const col = el("section", { class: "column" + (closed ? " shut" : ""), "aria-label": name },
    el("h2", {}, name, el("span", {}, String(cards.length)), name === "Erledigt" && el("button", { onclick: () => { shut = !shut; draw(); } }, shut ? "zeigen" : "zu")), box);
  col.addEventListener("dragover", e => {
    if (!held) return;
    e.preventDefault();
    clear();
    if (view !== "priority") return;
    const at = target(box, e.clientY);
    (at || box).classList.add(at ? "before" : "end");
  });
  col.addEventListener("drop", e => { e.preventDefault(); const c = held, at = target(box, e.clientY); clear(); if (c) drop(c, at && at.dataset.id); });
  return col;
}

function move(c, priority, before) {
  return send({ do: "move", id: c.id, priority, before, expect: { "Priorität": c.priority } });
}

function drop(c, priority, before) {
  if (before === c.id) return;
  // a filter hides cards: the place is then the one before the next visible card, or behind the last visible one
  if (!before) {
    const col = data.cards.filter(x => x.priority === priority && x.id !== c.id && x.status !== "Erledigt").sort(place);
    const seen = shown().filter(x => x.priority === priority && x.id !== c.id && x.status !== "Erledigt");
    const last = seen[seen.length - 1];
    if (last) before = (col[col.findIndex(x => x.id === last.id) + 1] || {}).id;
  }
  move(c, priority, before);
}

function status(c, to) {
  if (to === c.status) return;
  const values = { Status: to };
  if (to === "Blockiert") {
    detail(c.id, "Grund", to);
    return;
  }
  send({ do: "set", id: c.id, values, expect: { Status: c.status } });
}

function menu(c, at) {
  const m = $("menu"), col = data.cards.filter(x => x.priority === c.priority && x.status !== "Erledigt").sort(place), i = col.findIndex(x => x.id === c.id);
  const go = (text, work) => el("button", { role: "menuitem", onclick: () => { close(); work(); } }, text);
  m.replaceChildren(...[el("small", {}, "Priorität"), ...data.priorities.filter(p => p !== c.priority).map(p => go("nach " + p, () => move(c, p))),
    i > 0 && go("ganz nach oben", () => move(c, c.priority, col[0].id)), i > 0 && go("eins höher", () => move(c, c.priority, col[i - 1].id)),
    i >= 0 && i < col.length - 1 && go("eins tiefer", () => move(c, c.priority, (col[i + 2] || {}).id)),
    el("small", {}, "Status"), ...data.states.filter(s => s !== c.status).map(s => go(s, () => status(c, s)))].filter(Boolean));
  m.hidden = false;
  const r = at.getBoundingClientRect(), b = m.getBoundingClientRect();
  m.style.left = Math.max(4, Math.min(r.right - b.width, innerWidth - b.width - 4)) + "px";
  m.style.top = Math.max(4, Math.min(r.bottom + 4, innerHeight - b.height - 4)) + "px";
  m.querySelector("button").focus();
  function close() { m.hidden = true; document.removeEventListener("click", out, true); document.removeEventListener("keydown", esc, true); }
  const out = e => { if (!m.contains(e.target)) close(); };
  const esc = e => {
    const all = [...m.querySelectorAll("button")], n = all.indexOf(document.activeElement);
    if (e.key === "Escape") { close(); at.focus(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); all[(n + (e.key === "ArrowDown" ? 1 : all.length - 1)) % all.length].focus(); }
  };
  document.addEventListener("click", out, true);
  document.addEventListener("keydown", esc, true);
}

const CHOICES = { UE5: ["ja", "nein"], GPU: ["keine", "mittel", "hoch"], Tokens: ["niedrig", "mittel", "hoch"], Dauer: ["kurz", "mittel", "lang"], Fest: ["ja"], "Zurück": ["ja"], CPU: ["gering", "hoch"], Unterbrechbar: ["ja", "nein"], "Prüfstufe": ["schnell", "sichtbar", "Kern"] };
const NAMES = { Fest: "Fest zuerst", "Zurück": "Zurückgestellt", Freigabe: "Erst mit Ja von" };
const LONG = ["Abnahme", "Prüfungen", "Nächster Schritt", "Grund", "Nachweis", "Frage"];

function detail(id, focus, state) {
  let c = data.cards.find(x => x.id === id);
  if (!c) return;
  const d = $("card"), inputs = {};
  const was = k => ({ "Priorität": c.priority, Status: c.status, Kategorie: c.category })[k] ?? need(c, k);
  // a value written by hand that is not on the list stays to be chosen, or saving anything else would take it away
  const pick = (k, list, empty = true) => { if (was(k) && !list.includes(was(k))) list = [...list, was(k)]; inputs[k] = el("select", {}, empty && el("option", { value: "" }, "–"), ...list.map(x => el("option", { value: x }, x))); inputs[k].value = was(k); return el("label", {}, NAMES[k] || k, inputs[k]); };
  const write = k => { inputs[k] = el("input", { type: "text", value: was(k) }); return el("label", { class: LONG.includes(k) ? "wide" : "" }, NAMES[k] || k, inputs[k]); };
  const text = el("textarea", { value: c.text, "aria-label": "Text" }), note = el("input", { type: "text", placeholder: "Notiz anhängen", "aria-label": "Notiz" }), part = el("input", { type: "text", placeholder: "Neue Teilaufgabe", "aria-label": "Neue Teilaufgabe" });
  // the card stays as it is on the screen, with all that is typed but not saved
  const tick = async (s, box) => { if (!await send({ do: "tick", id, text: s.text, done: box.checked })) box.checked = !box.checked; };
  const save = async () => {
    const values = {}, expect = {};
    for (const [k, i] of Object.entries(inputs)) if (i.value.trim() !== was(k)) { values[k] = i.value.trim(); expect[k] = was(k); }
    if (text.value.trim() !== c.text && !await send({ do: "text", id, text: text.value, expect: c.text })) return;
    // what is saved is not sent again when a later part is refused
    c = data.cards.find(x => x.id === id) || c;
    if (Object.keys(values).length && !await send({ do: "set", id, values, expect })) return;
    c = data.cards.find(x => x.id === id) || c;
    if (part.value.trim() && !await send({ do: "add", parent: id, text: part.value })) return;
    part.value = "";
    if (note.value.trim() && !await send({ do: "note", id, text: note.value })) return;
    dirty = false;
    d.close();
  };
  // what is typed in the other fields is not thrown away by a button beside them
  const leave = async (what, own) => {
    if (text.value.trim() !== c.text || Object.entries(inputs).some(([k, i]) => i.value.trim() !== was(k)) || [part, note, into].some(i => i !== own && i.value.trim())) { say("Erst speichern, dann noch einmal", true); return; }
    if (await send(what)) { dirty = false; d.close(); }
  };
  const into = el("input", { type: "text", placeholder: "Nummer", "aria-label": "Zusammenführen mit" });
  into.style.width = "90px";
  const past = el("ul", {});
  fetch("/api/history?id=" + encodeURIComponent(id)).then(r => r.json()).then(all => past.replaceChildren(...(all.length ? all.map(e => el("li", {}, `${e.at.replace("T", " ")}, ${e.who}: ${event(e)}`)) : [el("li", {}, "noch nichts geändert")]))).catch(() => past.replaceChildren(el("li", {}, "nicht lesbar")));
  d.replaceChildren(...[el("h2", {}, `${c.id}: ${c.title}`), el("div", { class: "tags" }, `Abschnitt „${c.section}“, Zeile ${c.line}`), ...c.bad.map(b => el("div", { class: "tag warn" }, b)),
    el("h3", {}, "Text"), text,
    el("h3", {}, "Steuerung"), el("div", { class: "fields" }, pick("Priorität", data.priorities, false), pick("Status", data.states, false), Object.keys(data.areas).length ? pick("Kategorie", Object.keys(data.areas), false) : write("Kategorie"), write("Gehört zu"), ...Object.entries(CHOICES).map(([k, v]) => pick(k, v)), pick("Freigabe", [data.owner]), write("Braucht"), write("Programme"), write("Tags")),
    ...LONG.map(write),
    c.parts.length > 0 && el("h3", {}, "Unterkarten"), c.parts.length > 0 && family(c, (to, text) => el("button", { class: "kin-link", onclick: () => { if (dirty) say("Erst speichern, dann noch einmal", true); else detail(to); } }, text)),
    el("h3", {}, "Teilaufgaben"), el("ul", { class: "subs" }, ...c.subs.map(s => el("li", {}, el("label", {}, el("input", { type: "checkbox", checked: s.done, oninput: e => e.stopPropagation(), onchange: e => tick(s, e.target) }), s.text)))), part,
    el("h3", {}, "Notizen"), el("ul", {}, ...c.notes.map(n => el("li", {}, n))), note,
    el("h3", {}, "Verlauf"), past,
    el("div", { class: "end" }, el("button", { class: "main", onclick: save }, "Speichern"), el("button", { onclick: () => { dirty = false; d.close(); } }, "Schließen"), el("span", { class: "gap" }),
      ...(c.fields.Siehe ? [el("button", { onclick: () => leave({ do: "unmerge", id }) }, "Wieder trennen von " + c.fields.Siehe)] : [into, el("button", { onclick: () => { if (into.value.trim()) leave({ do: "merge", id, into: into.value.trim() }, into); } }, "Zusammenführen")]),
      c.status === "Erledigt" && !c.fields.Siehe && el("button", { onclick: () => leave({ do: "reopen", id, why: note.value }, note) }, "Wieder öffnen"),
      c.status === "Erledigt" && el("button", { onclick: () => leave({ do: "archive", id }) }, "Ins Archiv"))].filter(Boolean));
  dirty = false;
  d.oninput = () => { dirty = true; };
  if (state) { inputs.Status.value = state; dirty = true; }
  if (!d.open) d.showModal();
  if (focus) inputs[focus].focus();
}

function add() {
  const d = $("card"), text = el("textarea", { "aria-label": "Text", placeholder: "Was soll erreicht werden?" }), pr = el("select", {}, ...data.priorities.map(x => el("option", {}, x))), cat = Object.keys(data.areas).length ? el("select", { "aria-label": "Bereich" }, el("option", { value: "" }, "bitte wählen"), ...Object.entries(data.areas).map(([k, a]) => el("option", { value: k }, `${a.symbol} ${a.label}`))) : el("input", { type: "text", placeholder: "wie vorhandene", "aria-label": "Kategorie" }), ok = el("input", { type: "text", "aria-label": "Abnahme" }), big = el("input", { type: "text", placeholder: "Nummer der großen Karte", "aria-label": "Gehört zu" });
  pr.value = "Mittel";
  const like = el("div", { class: "tags" });
  text.addEventListener("input", () => {
    // names likely doubles while one writes
    const words = text.value.toLowerCase().match(/[a-zäöüß0-9]{5,}/g) || [];
    const hits = data.cards.map(c => [words.filter(w => (c.text + c.notes.join(" ")).toLowerCase().includes(w)).length, c]).filter(([n]) => n >= 2).sort((a, b) => b[0] - a[0]).slice(0, 4);
    like.replaceChildren(...(hits.length ? ["Ähnlich: ", ...hits.map(([, c]) => el("span", { class: "tag" }, `${c.id} ${c.title} (${c.status})`))] : []));
  });
  d.replaceChildren(el("h2", {}, "Neue Aufgabe"), text, like, el("div", { class: "fields" }, el("label", {}, "Priorität", pr), el("label", {}, "Bereich", cat), el("label", {}, "Gehört zu", big)), el("label", { class: "wide" }, "Fertig ist es, wenn", ok),
    el("div", { class: "end" }, el("button", { class: "main", onclick: async () => {
      if (await send({ do: "add", text: text.value, values: { "Priorität": pr.value, Kategorie: cat.value.trim(), "Gehört zu": big.value.trim(), Abnahme: ok.value.trim() } })) { dirty = false; d.close(); }
    } }, "Anlegen"), el("button", { onclick: () => { dirty = false; d.close(); } }, "Abbrechen")));
  d.oninput = () => { dirty = true; };
  d.showModal();
  text.focus();
}

function event(e) {
  if (e.kind === "set") return Object.entries(e.new).map(([k, v]) => `${k}: ${e.old[k] || "leer"} → ${v || "leer"}`).join(", ") + (e.why ? ` (${e.why})` : "");
  if (e.kind === "clash") return `Widerspruch bei ${e.field}: jetzt „${e.now}“, gewollt war „${e.wanted}“`;
  if (e.kind === "text") return `Text geändert, vorher: ${e.old}`;
  return ({ note: "Notiz: ", add: "angelegt: ", part: "Teilaufgabe: ", tick: e.done ? "abgehakt: " : "wieder offen: ", archive: "ins Archiv: ", unarchive: "aus dem Archiv: ", ahead: "vorgezogen: " }[e.kind] || "") + (e.text || "");
}

function facts() {
  const s = data.session, at = s.at ? new Date(s.at).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "unbekannt";
  const f = (k, v, bad) => el("span", { class: bad ? "bad" : "" }, k + ": ", el("b", {}, v));
  $("facts").replaceChildren(...[f("Modus", s.mode), f("Aktuell", s.task ? s.task + (s.active ? " (läuft)" : " (kein Lebenszeichen seit über 45 Minuten)") : "gerade keine Karte"), f("Letzte Meldung", at),
    ...(x => x.length ? [f("Liegt angefangen da", x.map(c => c.id).join(", "), true)] : [])(data.cards.filter(c => c.status === "In Arbeit" && c.id !== s.task)),
    f("Als Nächstes", data.next ? `${data.next.id} ${data.next.title.slice(0, 60)} (${data.next.why})` : "nichts ausführbar"), f("Verbrauchsgrenze", "nicht messbar"), data.readonly && f("Nur lesen", data.readonly, true), data.faults.length > 0 && f("Hinweise", String(data.faults.length), true)].filter(Boolean));
}

function options(select, first, list, name = x => x) {
  const now = select.value;
  select.replaceChildren(el("option", { value: "" }, first), ...list.map(x => el("option", { value: x }, name(x))));
  select.value = list.includes(now) ? now : "";
}

let turn = 0;
async function draw() {
  const mine = ++turn, places = Object.fromEntries([...document.querySelectorAll(".column")].map(c => [c.ariaLabel, c.querySelector(".cards").scrollTop]));
  document.title = "Board " + data.name;
  $("name").textContent = data.name;
  $("views").replaceChildren(...Object.entries(VIEWS).map(([k, v]) => el("button", { "aria-pressed": String(k === view), onclick: () => { view = k; localStorage.setItem("board-view", k); draw(); } }, v)));
  options($("category"), "Alle Kategorien", [...new Set(data.cards.map(c => c.category))].sort((a, b) => area(a).label.localeCompare(area(b).label, "de")), x => `${area(x).symbol} ${area(x).label}`);
  $("legend").replaceChildren(...Object.entries(data.areas).map(([k, a]) => paint(el("button", { class: "key", "aria-pressed": String($("category").value === k), title: "Nur diesen Bereich zeigen", onclick: () => { const s = $("category"); s.value = s.value === k ? "" : k; draw(); } }, `${a.symbol} `, el("b", {}, a.short), ` ${a.label}`), k)));
  options($("state"), "Jeder Status", data.states);
  options($("priority"), "Jede Priorität", data.priorities);
  facts();
  const cards = shown(), main = $("main"), open = cards.filter(c => c.status !== "Erledigt");
  $("count").textContent = `${open.length} offen, ${cards.length - open.length} erledigt`;
  $("filters").hidden = $("legend").hidden = !["priority", "status", "archive"].includes(view);
  let parts;
  if (view === "priority") parts = data.priorities.map(p => column(p, open.filter(c => c.priority === p), (c, before) => drop(c, p, before)));
  else if (view === "status") parts = data.states.map(s => column(s, cards.filter(c => c.status === s), c => status(c, s), s === "Erledigt" && shut));
  else {
    let rows;
    if (view === "questions") rows = data.cards.filter(c => c.status !== "Erledigt" && (need(c, "Frage") || need(c, "Freigabe"))).map(c => { const t = tile(c, false); if (need(c, "Frage")) t.append(el("p", {}, need(c, "Frage"))); return t; });
    else if (view === "faults") rows = data.faults.map(([id, text]) => el("article", { class: "card", onclick: () => id && detail(id) }, el("b", {}, id || "–"), " ", text));
    else if (view === "archive") rows = shown(await (await fetch("/api/archive")).json()).map(c => paint(el("article", { class: "card" }, el("div", { class: "top" }, sign(c.category)[0], el("b", {}, c.id), sign(c.category)[1], el("button", { onclick: () => send({ do: "unarchive", id: c.id }) }, "zurückholen")), el("p", {}, c.title), c.proof && el("div", { class: "tags" }, "Nachweis: " + c.proof)), c.category));
    else rows = (await (await fetch("/api/history")).json()).map(e => el("article", { class: "card" }, el("div", { class: "top" }, el("b", {}, e.id || "Liste"), el("span", {}, e.at.replace("T", " ")), el("span", {}, e.who)), el("p", {}, event(e))));
    if (mine !== turn) return;
    parts = [el("div", { class: "list" }, ...(rows.length ? rows : [el("div", { class: "empty" }, "nichts")]))];
  }
  main.replaceChildren(...parts);
  document.querySelectorAll(".column").forEach(c => { c.querySelector(".cards").scrollTop = places[c.ariaLabel] || 0; });
}

$("undo").onclick = () => send({ do: "undo" });
$("add").onclick = add;
$("find").oninput = $("category").onchange = $("state").onchange = $("priority").onchange = () => draw();
$("theme").onclick = () => { const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = t; localStorage.setItem("board-theme", t); };
document.documentElement.dataset.theme = localStorage.getItem("board-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
document.querySelectorAll(".chip").forEach(b => { b.onclick = () => { const k = b.dataset.chip; chips.has(k) ? chips.delete(k) : chips.add(k); b.setAttribute("aria-pressed", chips.has(k)); draw(); }; });
$("stop").onclick = async () => {
  await fetch("/api/stop", { method: "POST", headers: { "Content-Type": "application/json", "X-Board": key }, body: "{}" });
  clearInterval(timer);
  document.body.replaceChildren(el("p", { class: "empty" }, "Das Board ist beendet. Dieses Fenster kann zu. Neu starten: Board.bat"));
};
// words typed into a card are not lost by a slip of the key
$("card").addEventListener("cancel", e => { if (dirty) { e.preventDefault(); say("Erst speichern oder schließen", true); } });

const timer = setInterval(async () => {
  if (held || !$("menu").hidden || $("card").open) return;
  try {
    const s = await (await fetch("/api/stamp")).json(), now = s.stamp + s.session;
    if (data && now !== seen) await load();
    if ($("saved").textContent.startsWith("Keine Verbindung")) say("");
  } catch (e) {
    say("Keine Verbindung, Board.bat neu starten", true);
  }
}, 3000);
load().catch(e => say(e.message, true));
