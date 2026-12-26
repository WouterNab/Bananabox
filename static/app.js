"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const csrf = $('meta[name=csrf]').content;
const FEATURES = document.body.dataset.features.split(",");
const STATUS = {"Not started": "Niet begonnen", "Started": "Begonnen", "Main story": "Verhaal uit",
  "Story and DLC": "Verhaal + DLC", "Completed 100%": "100% voltooid", "Unending": "Eindeloos"};
const LABELS = {platform: "Alle platforms", completion: "Elke status", location: "Alle locaties",
  series: "Alle series", genre: "Alle genres", features: "Alle kenmerken"};
const PAGE = 120;
let games = [], shown = [], limit = PAGE, current = null, listView = false, pick = null;
let showCovers = document.body.dataset.covers === "1";
let editLock = document.body.dataset.editlock === "1";
try { listView = localStorage.getItem("view") === "list"; } catch {}

const norm = s => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/['’.:\-_!,]/g, "");
// Zonder spaties en leestekens, zodat "blackflag" ook "Black Flag" vindt.
const tight = s => norm(s).replace(/[^\p{L}\p{N}]/gu, "");
const cmp = new Intl.Collator("nl", {numeric: true, sensitivity: "base"}).compare;
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
function toast(message) {
  const t = $("#toast");
  t.textContent = message;
  if (t.matches(":popover-open")) t.hidePopover();
  t.showPopover();  // blijft ook boven een open venster zichtbaar
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.hidePopover(), 4000);
}
async function api(url, method = "GET", body) {
  const opts = {method, headers: {"X-CSRF-Token": csrf}};
  if (body instanceof FormData || body instanceof Blob) opts.body = body;
  else if (body) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(url, opts); }
  catch { throw new Error("Geen verbinding. Wijzigen kan niet zolang je offline bent."); }
  if (method === "GET") $("#offline").hidden = !r.headers.has("X-Offline");
  if (r.status === 401) { location.href = "/login"; throw new Error("Niet ingelogd"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "Er ging iets mis (" + r.status + ")");
  return data;
}
const run = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };

function values(field) {
  const all = games.flatMap(g => field === "features" ? g.features : (g[field] ? [g[field]] : []));
  return [...new Set(all)].sort(cmp);
}
function fillFilters() {
  for (const select of $$("[data-filter]")) {
    const field = select.dataset.filter, old = select.value;
    const counts = {};
    games.forEach(g => [].concat(g[field] || []).forEach(v => counts[v] = (counts[v] || 0) + 1));
    select.replaceChildren(new Option(LABELS[field], ""),
      ...values(field).map(v => new Option(`${STATUS[v] || v} (${counts[v]})`, v)));
    select.value = old in counts ? old : "";
  }
}
// Komt 'word' ergens in 'text' voor met hooguit 'max' typfouten (ook verwisselde letters)?
function near(text, word, max) {
  let before = null, prev = Array.from({length: word.length + 1}, (_, i) => i);
  for (let j = 0; j < text.length; j++) {
    const row = [0];
    for (let i = 1; i <= word.length; i++) {
      let d = Math.min(prev[i - 1] + (word[i - 1] === text[j] ? 0 : 1), prev[i] + 1, row[i - 1] + 1);
      if (before && i > 1 && word[i - 1] === text[j - 1] && word[i - 2] === text[j])
        d = Math.min(d, before[i - 2] + 1);
      row[i] = d;
    }
    if (row[word.length] <= max) return true;
    before = prev; prev = row;
  }
  return false;
}
const exactly = (g, w) => g.hay.includes(w) || g.tight.includes(w);
// Korte woorden en woorden met cijfers (FIFA 19) moeten precies kloppen.
function roughly(g, w) {
  const word = tight(w);
  if (exactly(g, w)) return true;
  if (word.length < 4 || /\d/.test(word)) return false;
  return near(g.fuzzy, word, word.length < 8 ? 1 : 2);
}
// "0-10" = tot en met 10, "40-" = meer dan 40, "set" = ingevuld, "none" = leeg.
function inRange(field, value, spec) {
  if (spec === "none") return value == null;
  if (value == null) return false;
  if (spec === "set") return true;
  const [from, to] = spec.split("-");
  if (field === "score") return value >= +from;
  return to ? value <= +to : value > +from;
}
// keep = true: na opslaan op dezelfde plek in de lijst blijven.
function apply(keep) {
  const words = norm($("#q").value).split(/\s+/).filter(Boolean);
  const active = $$("[data-filter]").filter(s => s.value).map(s => [s.dataset.filter, s.value]);
  const ranges = $$("[data-range]").filter(s => s.value).map(s => [s.dataset.range, s.value]);
  const chosen = games.filter(g => (!pick || pick.has(g.id)) &&
    active.every(([f, v]) => f === "features" ? g.features.includes(v) : g[f] === v) &&
    ranges.every(([f, v]) => inRange(f, g[f], v)));
  shown = chosen.filter(g => words.every(w => exactly(g, w)));
  // Niets gevonden: kijk of er iets met een typfout bedoeld is.
  const guessed = words.length > 0 && !shown.length;
  if (guessed) shown = chosen.filter(g => words.every(w => roughly(g, w)));
  const sort = $("#sort").value, byTitle = (a, b) => cmp(a.title, b.title);
  const missingLast = (a, b, order) => (a == null) - (b == null) || (a == null ? 0 : order * (a - b));
  if (sort === "new") shown.sort((a, b) => cmp(b.date_added || "", a.date_added || "") || b.id - a.id);
  else if (sort === "value" || sort === "score" || sort === "rating")
    shown.sort((a, b) => missingLast(a[sort], b[sort], -1) || byTitle(a, b));
  else if (sort === "hours") shown.sort((a, b) => missingLast(a.hours, b.hours, 1) || byTitle(a, b));
  else shown.sort((a, b) => cmp(a[sort] || "\uffff", b[sort] || "\uffff") || byTitle(a, b));
  $("#reset").hidden = !active.length && !ranges.length && !words.length && !pick;
  const total = new Set(games.map(g => g.key)).size, copies = shown.length;
  shown = group(shown);
  $("#count").textContent = (shown.length === total ? `${total} titels` : `${shown.length} van ${total} titels`)
    + ` · ${copies} exemplaren`;
  if (guessed && copies) $("#count").textContent = "Niets precies zo gevonden, wel dit: " + $("#count").textContent;
  // Score en speeltijd zijn er pas als de informatie is opgehaald.
  const unknown = [["hours", "speeltijd"], ["score", "score"]]
    .filter(([field]) => sort === field || ranges.some(r => r[0] === field))
    .map(([field, name]) => [games.filter(g => g[field] == null).length, name])
    .filter(([without]) => without).map(([without, name]) => `${without} zonder ${name}`);
  if (unknown.length) $("#count").textContent += ` · ${unknown.join(", ")} (ophalen via ☰ → Game-informatie)`;
  if (keep !== true) limit = PAGE;
  render();
  renderPlaying();
}
// Eén tegel per titel. De volgorde volgt het eerste gevonden exemplaar.
function group(matches) {
  const all = new Map();
  games.forEach(g => all.has(g.key) ? all.get(g.key).push(g) : all.set(g.key, [g]));
  const seen = new Map();
  for (const g of matches) seen.has(g.key) ? seen.get(g.key).push(g) : seen.set(g.key, [g]);
  return [...seen].map(([key, found]) => ({found, copies: all.get(key)}));
}
function hue(text) {
  const p = text.toUpperCase();
  if (/^PS/.test(p)) return 222;
  if (/XBOX/.test(p)) return 120;
  if (/SWITCH/.test(p)) return 355;
  if (/SEGA/.test(p)) return 195;
  if (/WII|GAMECUBE|NES|N64|^GB|DS/.test(p)) return 280;
  return 32;
}
function card({found, copies}) {
  const g = found[0];
  const withCover = found.find(c => c.cover) || copies.find(c => c.cover);
  const platforms = [...new Set(copies.map(c => c.platform))].sort(cmp);
  const b = el("button", "card");
  b.type = "button";
  b.dataset.key = g.key;
  const art = el("span", "art h" + hue(g.platform));
  if (showCovers && withCover) {
    const img = el("img");
    img.src = `/api/games/${withCover.id}/cover?v=${withCover.cover}`;
    img.loading = "lazy"; img.alt = "";
    art.append(img);
  } else art.append(el("span", "arttitle", g.title));
  const badges = el("span", "badges");
  platforms.slice(0, 3).forEach(p => badges.append(el("span", "badge", p)));
  if (platforms.length > 3) badges.append(el("span", "badge", "+" + (platforms.length - 3)));
  art.append(badges);
  if (copies.length > 1) art.append(el("span", "amount", copies.length + "x"));
  const info = el("span", "info");
  info.append(el("span", "title", g.title));
  info.append(el("span", "sub", copies.length > 1
    ? platforms.join(", ")
    : [listView ? g.platform : null, g.edition, g.location].filter(Boolean).join(" · ")));
  if (copies.length === 1 && g.completion)
    info.append(el("span", "status s-" + g.completion.split(" ")[0], STATUS[g.completion] || g.completion));
  const stars = Math.max(0, ...copies.map(c => c.rating || 0));
  if (stars) info.append(el("span", "rated", "★".repeat(stars)));
  if (copies.some(c => c.loaned_to)) info.append(el("span", "loaned", "Uitgeleend"));
  b.append(art, info);
  b.onclick = () => {
    anchor = {key: g.key, top: b.getBoundingClientRect().top};
    copies.length > 1 ? openGroup(copies) : openView(g);
  };
  return b;
}
function openGroup(copies) {
  $("#grouptitle").textContent = copies[0].title;
  const sorted = [...copies].sort((a, b) => cmp(a.platform, b.platform) || cmp(a.edition || "", b.edition || ""));
  $("#copies").replaceChildren(...sorted.map(g => {
    const row = el("button", "duprow");
    row.type = "button";
    const inList = $("#listpick").value === "all" && ownLists("games").length > 1
      ? myLists.find(l => l.id === g.list_id)?.name : null;
    row.append(el("span", "name", [g.platform, g.edition].filter(Boolean).join(" · ")),
      el("span", "sub", [inList, g.location, STATUS[g.completion] || g.completion].filter(Boolean).join(" · ")));
    row.onclick = () => { $("#group").close(); openView(g); };
    return row;
  }));
  $("#group").showModal();
}
let anchor = null;  // de laatst geopende tegel en waar die op het scherm stond
function restore(y) {
  const card = anchor && $$("#games .card").find(c => c.dataset.key === anchor.key);
  // Is de tegel weg (verwijderd of titel gewijzigd), dan dezelfde scrollhoogte.
  if (!card) return scrollTo(0, y);
  const move = () => scrollBy(0, card.getBoundingClientRect().top - anchor.top);
  move();
  requestAnimationFrame(move);  // nogmaals, nadat de tegels hun echte hoogte hebben
}
function redraw() {
  const y = scrollY;
  render();
  if (!$("#collection").hidden) restore(y);
}
function render() {
  const box = $("#games");
  box.className = listView ? "list" : "grid";
  $("#view").textContent = listView ? "Tegels" : "Lijst";
  box.replaceChildren(...shown.slice(0, limit).map(card));
  if (!shown.length) box.append(el("p", "empty", games.length ? "Geen games gevonden."
    : "Nog geen games in deze lijst. Open ☰ om een Excelbestand te importeren, of voeg een game toe met +."));
  watchMore();
}
const loader = new IntersectionObserver(entries => {
  if (entries[0].isIntersecting && limit < shown.length) {
    $("#games").append(...shown.slice(limit, limit + PAGE).map(card));
    limit += PAGE;
    watchMore();
  }
}, {rootMargin: "600px"});
// Opnieuw aanmelden, zodat ook gemeld wordt dat het einde al in beeld is.
function watchMore() {
  loader.unobserve($("#more"));
  loader.observe($("#more"));
}

async function load() {
  const y = scrollY, again = games.length > 0;
  const chosen = $("#listpick").value || "all";
  const loaded = await api("/api/games?list=" + chosen);
  if (chosen !== ($("#listpick").value || "all")) return;  // intussen een andere lijst gekozen
  games = loaded;
  games.forEach(g => {
    g.key = tight(g.title) || g.title;
    g.fuzzy = [g.title, g.series, g.edition, g.platform].map(tight).join(" ");
    const fields = [g.title, g.series, g.edition, g.platform, g.genre, g.remarks, g.barcode];
    g.hay = norm(fields.join(" "));
    g.tight = fields.map(tight).join(" ");  // per veld, niet over velden heen
  });
  fillFilters();
  apply(again);
  if (again && !$("#collection").hidden) restore(y);
  if (!$("#dash").hidden) renderDash();
}

/* ---------- bewerken ---------- */
const editor = $("#editor"), form = $("#gameform");
FEATURES.forEach(f => {
  const label = el("label", "check"), box = el("input");
  box.type = "checkbox"; box.name = "features"; box.value = f;
  label.append(box, " " + f);
  $("#checks").append(label);
});
function showCover() {
  const img = $("#coverimg");
  img.hidden = $("#coverdel").hidden = !current?.cover;
  if (current?.cover) img.src = `/api/games/${current.id}/cover?v=${current.cover}`;
}
const COMMON_PLATFORMS = ["NES", "SNES", "N64", "Gamecube", "WII", "WII U", "Switch", "Switch 2", "GB", "GBC",
  "GBA", "DS", "3DS", "PS1", "PS2", "PS3", "PS4", "PS5", "PSP", "PS VITA", "XBOX", "XBOX 360", "XBOX ONE",
  "XBOX Series", "Sega MS", "Sega MD", "Sega Saturn", "Sega DC", "Atari 2600", "Evercade", "PC"];
const NEW_PLATFORM = "__nieuw__";
function fillPlatforms(selected, select = form.platform) {
  const own = values("platform");
  const known = new Set(own.map(p => p.toLowerCase()));
  const all = [...own, ...COMMON_PLATFORMS.filter(p => !known.has(p.toLowerCase()))].sort(cmp);
  if (selected && !all.includes(selected)) all.push(selected);
  select.replaceChildren(new Option("Kies een platform", ""), ...all.map(p => new Option(p, p)),
    new Option("Ander platform…", NEW_PLATFORM));
  select.value = selected || "";
}
function setLocked(locked) {
  $("#lock").disabled = $("#save").disabled = $("#delete").disabled = locked;
}
// Keuzelijst met de lijst waarin iets thuishoort; alleen de eigenaar kan verplaatsen.
// Iets nieuws kan in elke lijst die je mag bewerken.
function fillHome(select, kind, listId, own, isNew) {
  const home = myLists.find(l => l.id === listId);
  const options = isNew ? myLists.filter(l => l.kind === kind && l.role !== "read")
    : own ? ownLists(kind) : [home].filter(Boolean);
  select.replaceChildren(...options.map(l => new Option(listName(l), l.id)));
  if (!own && !isNew && !home) select.add(new Option("Lijst van iemand anders", listId));
  select.value = listId;
  select.disabled = !own && !isNew;
}
// De lijst voor iets nieuws: de gekozen lijst, of je eerste eigen lijst.
function newTarget(picker, kind) {
  return +$(picker).value || ownLists(kind)[0]?.id;
}
function openEditor(g) {
  current = g;
  form.reset();
  const mayEdit = !g || g.can_edit;
  $("#formtitle").textContent = !g ? "Game toevoegen" : mayEdit ? "Game bewerken" : g.title;
  $("#coverbox").hidden = !g || (!mayEdit && !g.cover);
  $("#delete").hidden = !g || !mayEdit;
  $("#save").hidden = !mayEdit;
  $("#readonly").hidden = mayEdit;
  $("#coverfile").hidden = !mayEdit;
  const lists = ["edition", "series", "genre", "location", "language", "region"]
    .map(f => [f, values(f)]);
  lists.push(["cond", ["Like new", "Very good", "Good", "Acceptable", "Unacceptable", "Missing", "Not available"]]);
  $("#lists").replaceChildren(...lists.map(([id, vals]) => {
    const list = el("datalist");
    list.id = "l-" + id;
    list.append(...vals.map(v => new Option("", v)));
    return list;
  }));
  fillPlatforms(g ? g.platform : $("[data-filter=platform]").value);
  const statuses = [...new Set([...Object.keys(STATUS), ...values("completion")])];
  form.completion.replaceChildren(new Option("-", ""), ...statuses.map(v => new Option(STATUS[v] || v, v)));
  const target = g ? g.list_id : newTarget("#listpick", "games");
  fillHome(form.list_id, "games", target, g?.own, !g);
  if (g) {
    for (const input of form.elements)
      if (input.name && input.type !== "checkbox") input.value = g[input.name] ?? "";
    $$("[name=features]", form).forEach(c => c.checked = g.features.includes(c.value));
    form.playing.checked = g.playing;
  } else {
    form.completion.value = "Not started";
    form.date_added.value = new Date().toLocaleDateString("sv");
  }
  setLocked(!mayEdit);
  showCover();
  $("#coverdel").hidden ||= !mayEdit;
  run(editorLists)(g);
  $("#coverresults").replaceChildren();
  $("#coverq").value = g ? g.title : "";
  $("#coversearch").hidden = !igdbReady || !mayEdit;
  resetMatch(g);
  editor.showModal();
  editor.scrollTop = 0;
}
function newPlatform(e) {
  const select = e.target;
  if (select.value !== NEW_PLATFORM) return;
  const name = (prompt("Naam van het platform:") || "").trim();
  if (name) select.add(new Option(name, name));
  select.value = name;
}
form.platform.onchange = newPlatform;
form.onsubmit = run(async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  data.features = $$("[name=features]:checked", form).map(c => c.value);
  await api(current ? "/api/games/" + current.id : "/api/games", current ? "PUT" : "POST", data);
  // Nieuw in of verplaatst naar een andere lijst dan je bekijkt: ga daar dan heen.
  const moved = data.list_id && (!current || +data.list_id !== current.list_id);
  if (moved && +$("#listpick").value && $("#listpick").value !== data.list_id) {
    $("#listpick").value = data.list_id;
    await changeList();
  }
  editor.close();
  await load();
  await loadLists();
  toast("Opgeslagen");
});
$("#delete").onclick = run(async () => {
  const extra = current.own ? "\nOok van andere lijsten waarop deze game staat." : "";
  if (!confirm(`"${current.title}" (${current.platform}) definitief verwijderen?${extra}`)) return;
  await api("/api/games/" + current.id, "DELETE");
  editor.close();
  await load();
});
async function shrink(file, size = 700) {
  const bitmap = await createImageBitmap(file).catch(() => { throw new Error("Dit beeldformaat wordt niet ondersteund."); });
  const scale = Math.min(1, size / Math.max(bitmap.width, bitmap.height));
  const canvas = el("canvas");
  canvas.width = Math.round(bitmap.width * scale); canvas.height = Math.round(bitmap.height * scale);
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff";  // doorzichtige delen niet zwart maken
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise(done => canvas.toBlob(done, "image/jpeg", 0.85));
}
$("#coverfile").onchange = run(async e => {
  const file = e.target.files[0];
  if (!file) return;
  const blob = await shrink(file);
  await api(`/api/games/${current.id}/cover`, "PUT", blob);
  current.cover = Date.now();
  showCover(); redraw(); toast("Foto opgeslagen");
});
$("#coverdel").onclick = run(async () => {
  await api(`/api/games/${current.id}/cover`, "DELETE");
  current.cover = null;
  showCover(); redraw();
});

/* ---------- dashboard ---------- */
function showTab(tab) {
  $("#dash").hidden = tab !== "dash";
  $("#hw").hidden = tab !== "hw";
  $("#listpage").hidden = tab !== "lists";
  $("#settings").hidden = tab !== "settings";
  $("#menu").toggleAttribute("aria-current", tab === "settings");
  $$("#q, #add, header .filters, #collection").forEach(n => n.hidden = tab !== "collection");
  listButtons();
  for (const name of ["collection", "hw", "lists", "dash"])
    $("#tab-" + name).toggleAttribute("aria-current", name === tab);
  if (tab === "dash") renderDash();
  scrollTo(0, 0);
}
// Ga naar de collectie met precies deze selectie.
function drill(filter, value, ids) {
  $("#reset").onclick();
  pick = ids ? new Set(ids) : null;
  if (filter) $(`[data-filter=${filter}]`).value = value;
  showTab("collection");
  apply();
}
function panel(title, note) {
  const p = el("section", "panel-card");
  p.append(el("h3", null, title));
  if (note) p.append(el("p", "note", note));
  return p;
}
function bars(title, field, max, note) {
  const counts = new Map(), missing = games.filter(g => !g[field]).length;
  games.forEach(g => g[field] && counts.set(g[field], (counts.get(g[field]) || 0) + 1));
  const rows = [...counts].sort((a, b) => b[1] - a[1] || cmp(a[0], b[0])).slice(0, max || Infinity);
  const p = panel(title, [note, missing ? `${missing} games zonder waarde niet meegeteld.` : ""].filter(Boolean).join(" "));
  const top = rows.length ? rows[0][1] : 1;
  for (const [value, n] of rows) {
    const row = el("button", "barrow"), track = el("span", "track"), fill = el("span", "fill");
    fill.style.width = (n / top * 100) + "%";
    track.append(fill);
    row.title = `${STATUS[value] || value}: ${n} van ${games.length} games (${Math.round(n / games.length * 100)}%)`;
    row.append(el("span", "name", STATUS[value] || value), track, el("span", "num", n));
    row.onclick = () => drill(field in LABELS ? field : null, value,
      field in LABELS ? null : games.filter(g => g[field] === value).map(g => g.id));
    p.append(row);
  }
  if (!rows.length) p.append(el("p", "note", "Nog niets ingevuld."));
  return p;
}
function groupBy(key) {
  const map = new Map();
  games.forEach(g => { const k = key(g); map.has(k) ? map.get(k).push(g) : map.set(k, [g]); });
  return [...map.values()];
}
function dupList(title, note, groups, describe) {
  const p = panel(`${title} (${groups.length})`, note), box = el("div", "dups");
  groups.sort((a, b) => cmp(a[0].title, b[0].title));
  for (const group of groups) {
    const row = el("button", "duprow");
    row.append(el("span", "name", group[0].title), el("span", "sub", describe(group)));
    row.onclick = () => drill(null, null, group.map(g => g.id));
    box.append(row);
  }
  if (!groups.length) box.append(el("p", "note", "Geen gevonden."));
  p.append(box);
  return p;
}
function renderDash() {
  const titleKey = g => norm(g.title).trim();
  const exact = groupBy(g => [titleKey(g), g.platform, norm(g.edition)].join("|")).filter(x => x.length > 1);
  const multi = groupBy(titleKey).filter(x => new Set(x.map(g => g.platform)).size > 1);
  const done = games.filter(g => ["Main story", "Story and DLC", "Completed 100%"].includes(g.completion)).length;
  const tiles = el("div", "tiles");
  for (const [label, value] of [["Games", games.length], ["Platforms", values("platform").length],
      ["Uitgespeeld", games.length ? Math.round(done / games.length * 100) + "%" : "0%"],
      ["Extra exemplaren", exact.reduce((n, x) => n + x.length - 1, 0)]]) {
    const tile = el("div", "tile");
    tile.append(el("span", "note", label), el("strong", null, value));
    tiles.append(tile);
  }
  const grid = el("div", "panels");
  grid.append(
    worth(),
    bars("Games per platform", "platform"),
    backlog(),
    completeness(),
    genrePanel(),
    yearPanel(),
    bars("Voortgang", "completion"),
    bars("Locatie", "location"),
    bars("Grootste series", "series", 10, "Top 10."),
    bars("Staat van de game", "cond_game"),
    dupList("Dubbel", "Zelfde titel, platform en editie.", exact, x => `${x[0].platform} · ${x.length}x`),
    dupList("Op meerdere platforms", "Zelfde titel op verschillende platforms.", multi,
      x => [...new Set(x.map(g => g.platform))].join(", ")));
  const pickRow = el("div", "filters"), select = el("select", "listpick");
  select.setAttribute("aria-label", "Lijst");
  select.append(...[...$("#listpick").options].map(o => new Option(o.text, o.value)));
  select.value = $("#listpick").value;
  select.onchange = () => { $("#listpick").value = select.value; run(changeList)(); };
  pickRow.append(select);
  $("#dash").replaceChildren(pickRow, tiles, grid);
}
$("#tab-dash").onclick = () => showTab("dash");
$("#tab-collection").onclick = () => showTab("collection");

/* ---------- cover art via IGDB ---------- */
let igdbReady = false, coverTimer = null, coverRunning = false;
async function coverStatus() {
  clearTimeout(coverTimer);
  const s = await api("/api/covers/status");
  igdbReady = s.configured;
  $("#fetchcovers").hidden = !s.configured || s.running;
  $("#stopcovers").hidden = !s.running;
  const missing = games.filter(g => !g.cover).length;
  $("#coverstatus").textContent = !s.configured
    ? "Automatisch ophalen staat uit: vul IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container."
    : s.running ? `Bezig: ${s.done} van ${s.total} bekeken, ${s.found} covers gevonden. Je kunt dit venster sluiten.`
    : s.error ? s.error
    : s.done ? `Klaar: ${s.found} covers gevonden. Nog zonder cover: ${missing}. Die kies je via de game zelf.`
    : `Nog zonder cover: ${missing}.`;
  if (s.running) coverTimer = setTimeout(run(coverStatus), 3000);
  if (coverRunning && !s.running) await load();
  coverRunning = s.running;
}
$("#fetchcovers").onclick = run(async () => { await api("/api/covers/fetch", "POST"); coverRunning = true; await coverStatus(); });
$("#stopcovers").onclick = run(async () => { await api("/api/covers/stop", "POST"); await coverStatus(); });

async function findCover() {
  const game = current, box = $("#coverresults");
  box.replaceChildren(el("p", "note", "Zoeken…"));
  let results;
  try { results = await api(`/api/games/${game.id}/cover/search?q=${encodeURIComponent($("#coverq").value)}`); }
  catch (e) { box.replaceChildren(el("p", "note", e.message)); return; }
  if (current !== game) return;
  box.replaceChildren(...results.map(r => {
    const b = el("button", "choice"), img = el("img");
    b.type = "button";
    img.src = `https://images.igdb.com/igdb/image/upload/t_cover_small/${r.image}.jpg`;
    img.alt = "";
    b.append(img, el("span", null, r.name + (r.year ? ` (${r.year})` : "")));
    b.onclick = run(async () => {
      await api(`/api/games/${game.id}/cover/igdb`, "POST", {image: r.image});
      game.cover = Date.now();
      box.replaceChildren();
      showCover(); redraw(); toast("Cover opgeslagen");
    });
    return b;
  }));
  if (!results.length) box.append(el("p", "note", "Niets gevonden. Probeer een andere zoekterm."));
}
$("#coverfind").onclick = run(findCover);
$("#coverq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(findCover)(); } };

/* ---------- beheer ---------- */
async function loadUsers() {
  if (document.body.dataset.admin !== "1") return;
  const users = await api("/api/users");
  $("#users").replaceChildren(...users.map(u => {
    const li = el("li", null, u.username + (u.is_admin ? " (beheerder) " : " "));
    const mail = el("input"), save = el("button", null, "Bewaar");
    mail.type = "email";
    mail.value = u.email || "";
    mail.placeholder = "Google-adres";
    mail.setAttribute("aria-label", "Google-adres van " + u.username);
    save.type = "button";
    save.onclick = run(async () => {
      await api(`/api/users/${u.id}/email`, "PUT", {email: mail.value});
      await loadUsers();
      toast("Adres opgeslagen");
    });
    const row = el("span", "searchrow");
    row.append(mail, save);
    li.append(row);
    if (!u.is_admin) {
      const b = el("button", "danger", "Verwijder");
      b.onclick = run(async () => {
        if (!confirm(`${u.username} en alle games van deze gebruiker verwijderen?`)) return;
        await api("/api/users/" + u.id, "DELETE");
        await loadUsers();
      });
      li.append(b);
    }
    return li;
  }));
}
$("#menu").onclick = run(async () => { showTab("settings"); await loadLists(); await coverStatus(); await loadUsers(); });
$$(".settings-nav button").forEach(button => button.onclick = () => {
  $$(".settings-nav button").forEach(b => b.toggleAttribute("aria-current", b === button));
  $$("[data-section]").forEach(n => n.hidden = n.dataset.section !== button.dataset.page);
});
$("#showcovers").onchange = run(async e => {
  const box = e.target;
  try { await api("/api/preferences", "PUT", {covers: box.checked}); }
  catch (error) { box.checked = showCovers; throw error; }
  showCovers = box.checked;
  render();
});
$("#editlock").onchange = run(async e => {
  const box = e.target;
  try { await api("/api/preferences", "PUT", {edit_lock: box.checked}); }
  catch (error) { box.checked = editLock; throw error; }
  editLock = box.checked;
});
/* ---------- import ---------- */
let pending = null;  // bestand en controlegetal van de getoonde verschillen
async function doImport(data) {
  const r = await api("/api/import", "POST", data);
  const list = data.get("list_id");
  $("#importform").reset(); $("#diff").close();
  await loadLists();
  $("#listpick").value = list;
  showTab("collection");
  await changeList();
  toast(`${r.imported} toegevoegd, ${r.updated} bijgewerkt, ${r.deleted} verwijderd`
    + (r.warnings.length ? `, ${r.warnings.length} waarschuwing(en)` : ""));
  if (r.warnings.length) alert(r.warnings.join("\n"));
}
function diffSection(title, items, checked, key, describe) {
  if (!items.length) return [];
  const head = el("label", "check diffhead"), all = el("input"), list = el("div");
  all.type = "checkbox"; all.checked = checked;
  head.append(all, ` ${title} (${items.length})`);
  list.append(...items.map(item => {
    const row = el("label", "diffrow"), box = el("input"), text = el("span");
    box.type = "checkbox"; box.checked = checked; box.value = key(item);
    text.append(el("strong", null, item.title), el("span", "sub", " · " + [item.platform, item.edition].filter(Boolean).join(" · ")));
    for (const line of describe ? describe(item) : []) text.append(el("span", "change", line));
    row.append(box, text);
    return row;
  }));
  all.onchange = () => $$("input", list).forEach(b => b.checked = all.checked);
  list.onchange = () => all.checked = $$("input", list).every(b => b.checked);
  return [head, list];
}
function showDiff(d, file, list) {
  pending = {file, list, fingerprint: d.fingerprint};
  $("#diffsummary").textContent = `${d.same} games zijn gelijk. Vink aan wat je wilt doorvoeren.`;
  $("#diffbody").replaceChildren(
    ...diffSection("Gewijzigd", d.changed, true, i => "c" + i.id,
      i => i.changes.map(c => `${c.field}: ${c.old || "(leeg)"} → ${c.new || "(leeg)"}`)),
    ...diffSection("Nieuw in het bestand", d.new, true, i => "n" + i.index),
    ...diffSection("Alleen in Bananabox: aanvinken om te verwijderen", d.removed, false, i => "r" + i.id));
  const nothing = !d.changed.length && !d.new.length && !d.removed.length;
  if (nothing) $("#diffsummary").textContent = `Geen verschillen: het bestand is gelijk aan "${d.list}".`;
  $("#diffapply").hidden = nothing;
  $("#diff").showModal();
  $("#diff").scrollTop = 0;
}
$("#importform").onsubmit = run(async e => {
  e.preventDefault();
  const f = e.target, file = f.file.files[0], mode = f.mode.value;
  const data = new FormData(), list = $("#importlist").value;
  if (!+list) return toast("Kies eerst een lijst.");
  data.append("file", file);
  data.append("list_id", list);
  const button = $("button", f);
  button.disabled = true;
  try {
    const d = await api("/api/import/preview", "POST", data);
    if (mode === "select" && d.current) return showDiff(d, file, list);
    if (mode === "wipe" && d.current && !confirm(`De ${d.current} games in "${d.list}" en hun hoesfoto's worden gewist. Daarna worden ${d.total} games geïmporteerd. Doorgaan?`)) return;
    if (mode === "overwrite" && d.current && !confirm(`Lijst: ${d.list}\nOverschreven: ${d.changed.length}\nToegevoegd: ${d.new.length}\nNiet in het bestand, blijft bewaard: ${d.removed.length}\n\nDoorgaan?`)) return;
    data.append("mode", mode === "select" ? "overwrite" : mode);
    await doImport(data);
  } finally { button.disabled = false; }
});
$("#diffapply").onclick = run(async () => {
  const selected = $$("#diffbody .diffrow input:checked").map(b => b.value);
  if (!selected.length) return toast("Niets aangevinkt.");
  const removals = selected.filter(v => v[0] === "r").length;
  if (removals && !confirm(`${removals} game(s) definitief verwijderen en de overige keuzes doorvoeren?`)) return;
  const data = new FormData();
  data.append("file", pending.file);
  data.append("list_id", pending.list);
  data.append("mode", "select");
  data.append("fingerprint", pending.fingerprint);
  data.append("selected", JSON.stringify(selected));
  $("#diffapply").disabled = true;
  try { await doImport(data); } finally { $("#diffapply").disabled = false; }
});
$("#hwimportform").onsubmit = run(async e => {
  e.preventDefault();
  const form = e.target, data = new FormData(form);
  if (form.exact.checked && !confirm("Hardware in deze lijst die niet in het bestand staat wordt verwijderd. Doorgaan?")) return;
  const r = await api("/api/hardware/import", "POST", data);
  form.reset();
  await loadLists();
  await loadHardware();
  toast(`${r.imported} toegevoegd, ${r.updated} bijgewerkt, ${r.deleted} verwijderd`);
  if (r.warnings.length) alert(r.warnings.join("\n"));
});
$("#passwordform").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/password", "PUT", Object.fromEntries(new FormData(e.target)));
  e.target.reset(); toast("Wachtwoord gewijzigd");
});
if ($("#userform")) $("#userform").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/users", "POST", Object.fromEntries(new FormData(e.target)));
  e.target.reset(); await loadUsers(); toast("Gebruiker toegevoegd");
});

$$("[data-close]").forEach(b => b.onclick = () => b.closest("dialog").close());
$("#add").onclick = () => openEditor(null);
async function changeList() {
  try { localStorage.setItem("list", $("#listpick").value); } catch {}
  pick = null; limit = PAGE; games = [];
  listButtons();
  await load();
}
$("#listpick").onchange = run(changeList);
$("#q").oninput = apply;
$$("[data-filter], [data-range], #sort").forEach(s => s.onchange = apply);
$("#reset").onclick = () => { pick = null; $("#q").value = ""; $$("[data-filter], [data-range]").forEach(s => s.value = ""); apply(); };
$("#view").onclick = () => {
  listView = !listView;
  try { localStorage.setItem("view", listView ? "list" : "grid"); } catch {}
  render();
};
// Het opstarten staat onderaan lists.js, omdat eerst de lijsten nodig zijn.
