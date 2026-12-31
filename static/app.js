"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const csrf = $('meta[name=csrf]').content;
const FEATURES = document.body.dataset.features.split(",");
const STATUS = {"Not started": _t("Niet begonnen"), "Started": _t("Begonnen"), "Main story": _t("Verhaal uit"),
  "Story and DLC": _t("Verhaal + DLC"), "Completed 100%": _t("100% voltooid"), "Unending": _t("Eindeloos")};
const LABELS = {platform: _t("Alle platforms"), completion: _t("Elke status"), location: _t("Alle locaties"),
  series: _t("Alle series"), genre: _t("Alle genres"), features: _t("Alle kenmerken")};
const PAGE = 120;
let games = [], shown = [], limit = PAGE, current = null, listView = false, pick = null;
let selection = null;  // gekozen game-id's tijdens "Selecteren" (zie bulk.js)
let showCovers = document.body.dataset.covers === "1";
let showBarcodes = document.body.dataset.barcodes === "1";
let showPrices = document.body.dataset.prices === "1";
try { listView = localStorage.getItem("view") === "list"; } catch {}

const norm = s => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/['’.:\-_!,]/g, "");
// Zonder spaties en leestekens, zodat "blackflag" ook "Black Flag" vindt.
const tight = s => norm(s).replace(/[^\p{L}\p{N}]/gu, "");
const cmp = new Intl.Collator(document.documentElement.lang || "nl", {numeric: true, sensitivity: "base"}).compare;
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
function offlineError() {
  const error = new Error(_t("Geen verbinding. Dit kan alleen als je online bent."));
  error.offline = true;
  return error;
}
async function api(url, method = "GET", body, headers) {
  const opts = {method, headers: {"X-CSRF-Token": csrf, ...headers}};
  if (body instanceof FormData || body instanceof Blob) opts.body = body;
  else if (body) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  let r;
  // Bij een heel trage verbinding niet eindeloos wachten (uploads wel de tijd geven).
  if (method !== "GET" && typeof opts.body === "string" && AbortSignal.timeout) opts.signal = AbortSignal.timeout(20000);
  try { r = await fetch(url, opts); }
  catch { throw offlineError(); }
  if ([502, 503, 504].includes(r.status)) throw offlineError();
  if (method === "GET") $("#offline").hidden = !r.headers.has("X-Offline");
  if (r.status === 401) { location.href = "/login"; throw new Error(_t("Niet ingelogd")); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || _t("Er ging iets mis (") + r.status + ")");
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
  // Platform staat altijd in beeld; de rest zit achter de knop, dus daar telt het aantal.
  const tucked = active.filter(([f]) => f !== "platform").length + ranges.length;
  $("#filterbutton").textContent = tucked ? _t("Filters ({0})", tucked) : _t("Filters");
  const total = new Set(games.map(g => g.key)).size, copies = shown.length;
  shown = group(shown);
  $("#count").textContent = (shown.length === total ? _t("{0} titels", total) : _t("{0} van {1} titels", shown.length, total))
    + _t(" · {0} exemplaren", copies);
  if (guessed && copies) $("#count").textContent = _t("Niets precies zo gevonden, wel dit: ") + $("#count").textContent;
  // Score en speeltijd zijn er pas als de informatie is opgehaald.
  const unknown = [["hours", _t("speeltijd")], ["score", "score"]]
    .filter(([field]) => sort === field || ranges.some(r => r[0] === field))
    .map(([field, name]) => [games.filter(g => g[field] == null).length, name])
    .filter(([without]) => without).map(([without, name]) => _t("{0} zonder {1}", without, name));
  if (unknown.length) $("#count").textContent += _t(" · {0} (ophalen via ☰ → Game-informatie)", unknown.join(", "));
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
  if (copies.some(c => queued().some(i => i.gameId === c.id))) info.append(el("span", "waiting", _t("⏳ Nog niet verstuurd")));
  if (copies.some(c => c.loaned_to)) info.append(el("span", "loaned", _t("Uitgeleend")));
  b.append(art, info);
  if (selection) {
    const mine = found.filter(c => c.can_edit), all = () => mine.length && mine.every(c => selection.has(c.id));
    b.classList.toggle("selected", Boolean(all()));
    b.setAttribute("aria-pressed", Boolean(all()));
  }
  b.onclick = () => {
    if (selection) {
      const mine = found.filter(c => c.can_edit), on = !mine.every(c => selection.has(c.id));
      if (!mine.length) return toast(_t("Deze mag je niet aanpassen."));
      mine.forEach(c => on ? selection.add(c.id) : selection.delete(c.id));
      b.classList.toggle("selected", on);
      b.setAttribute("aria-pressed", on);
      return updateBulk();
    }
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
    const inList = picked.games === "all" && ownLists("games").length > 1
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
  $("#view").textContent = listView ? _t("▦ Tegels") : _t("☰ Lijst");
  box.replaceChildren(...shown.slice(0, limit).map(card));
  if (!shown.length) box.append(games.length ? el("p", "empty", _t("Geen games gevonden.")) : welcome());
  watchMore();
}
// Een lege lijst: meteen de drie manieren om te beginnen.
function welcome() {
  const box = el("div", "empty welcome");
  box.append(el("h2", null, _t("Welkom bij Bananabox")), el("p", null, _t("Deze lijst is nog leeg. Hoe wil je beginnen?")));
  for (const [text, action] of [[_t("+ Game toevoegen"), () => openEditor(null)],
    [_t("📷 Streepjescode scannen"), () => $("#scanbutton").click()],
    [_t("Excel importeren"), () => { $("#menu").click(); openSection("excel"); }]]) {
    const b = el("button", null, text);
    b.type = "button";
    b.onclick = action;
    box.append(b);
  }
  return box;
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

// Welke lijst er open staat: een id of "all". Blijft bewaard op dit toestel.
const PICK_KEY = {games: "list", hardware: "hwlist"};
const picked = {games: "", hardware: ""};
try { for (const kind in PICK_KEY) picked[kind] = localStorage.getItem(PICK_KEY[kind]) || ""; } catch {}
function pickList(kind, id) {
  picked[kind] = String(id);
  try { localStorage.setItem(PICK_KEY[kind], picked[kind]); } catch {}
}

async function load() {
  const y = scrollY, again = games.length > 0;
  const chosen = picked.games || "all";
  const loaded = await api("/api/games?list=" + chosen);
  if (chosen !== (picked.games || "all")) return;  // intussen een andere lijst gekozen
  games = loaded;
  overlayQueue(games);
  if (selection) selection = new Set(games.filter(g => selection.has(g.id)).map(g => g.id));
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
$$("[data-close]").forEach(b => b.onclick = () => b.closest("dialog").close());
$("#add").onclick = () => openEditor(null);
$("#morebutton").onclick = () => toggleTools();
function toggleTools(open = $("#moretools").hidden) {
  $("#moretools").hidden = !open;
  $("#morebutton").setAttribute("aria-expanded", open);
}
$("#moretools").addEventListener("click", () => toggleTools(false));
async function changeList() {
  pick = null; limit = PAGE; games = [];
  setSelecting(false);
  listButtons();
  await load();
}
$("#q").oninput = apply;
$$("[data-filter], [data-range], #sort").forEach(s => s.onchange = apply);
$("#reset").onclick = () => { pick = null; $("#q").value = ""; $$("[data-filter], [data-range]").forEach(s => s.value = ""); apply(); };
$("#filterbutton").onclick = () => {
  const open = $("#morefilters").hidden;
  $("#morefilters").hidden = !open;
  $("#filterbutton").setAttribute("aria-expanded", open);
};
$("#view").onclick = () => {
  listView = !listView;
  try { localStorage.setItem("view", listView ? "list" : "grid"); } catch {}
  render();
};
// Het opstarten staat onderaan lists.js, omdat eerst de lijsten nodig zijn.
