"use strict";
// Tabbladen en de grafieken op het dashboard.
// De hoofdpagina toont je games of een wishlist; de keuze blijft bewaard.
let tabNow = "collection", home = "games";
let hwHome = "items";  // hetzelfde voor het tabblad Hardware
try {
  if (localStorage.getItem("home") === "wish") home = "wish";
  if (localStorage.getItem("hwhome") === "wish") hwHome = "wish";
} catch {}
function rememberHwHome(name) {
  hwHome = name;
  try { localStorage.setItem("hwhome", name); } catch {}
}
// Staat er nu een wishlist in beeld?
const wishShown = () => tabNow === "hw" ? hwHome === "wish" : tabNow === "collection" && home === "wish";
function rememberHome(name) {
  home = name;
  try { localStorage.setItem("home", name); } catch {}
}
function showTab(tab) {
  tabNow = tab;
  const main = tab === "collection", wish = main && home === "wish";
  $("#dash").hidden = tab !== "dash";
  $("#hw").hidden = tab !== "hw";
  $("#listpage").hidden = tab !== "lists";
  $("#settings").hidden = tab !== "settings";
  $("#menu").toggleAttribute("aria-current", tab === "settings");
  $$("#q, #scanbutton, header .filterwrap").forEach(n => n.hidden = !main);
  $("#collection").hidden = !main || wish;
  $("#wishpage").hidden = !wish;
  document.body.dataset.home = home;
  showHwMode();
  $("#q").placeholder = home === "wish" ? _t("Zoek in deze lijst…") : _t("Zoek titel, serie, editie…");
  $("#add").setAttribute("aria-label", home === "wish" ? _t("+ Nieuw item") : _t("Game toevoegen"));
  $("#add span").textContent = " " + (home === "wish" ? _t("Wens") : _t("Game"));
  listButtons();
  updateBulk();
  for (const name of ["collection", "hw", "lists", "dash"])
    $("#tab-" + name).toggleAttribute("aria-current", name === tab);
  if (tab === "dash") renderDash();
  scrollTo(0, 0);
}
function showHwMode() {
  const wish = hwHome === "wish";
  document.body.dataset.hwhome = hwHome;
  $("#hwq").placeholder = wish ? _t("Zoek in deze lijst…") : _t("Zoek hardware…");
  $("#hwadd").setAttribute("aria-label", wish ? _t("+ Nieuw item") : _t("+ Hardware"));
  $("#hwadd span").textContent = " " + (wish ? _t("Wens") : _t("Hardware"));
}
// Ga naar de collectie met precies deze selectie.
function drill(filter, value, ids) {
  $("#reset").onclick();
  pick = ids ? new Set(ids) : null;
  if (filter) $(`[data-filter=${filter}]`).value = value;
  rememberHome("games");
  showTab("collection");
  apply();
}
function panel(title, note) {
  const p = el("section", "panel-card");
  p.append(el("h3", null, title));
  if (note) p.append(el("p", "note", note));
  return p;
}
// Een blok zonder gegevens komt niet op het dashboard.
function blank(panelCard) { panelCard.dataset.empty = "1"; return panelCard; }
// Blokken die je minder vaak bekijkt staan ingeklapt.
function folded(panelCard) {
  const box = el("details", "panel-card"), head = el("summary");
  if (panelCard.dataset.empty) return panelCard;
  head.append(panelCard.firstChild);
  box.append(head, ...panelCard.childNodes);
  return box;
}
function bars(title, field, max, note) {
  const counts = new Map(), missing = games.filter(g => !g[field]).length;
  games.forEach(g => g[field] && counts.set(g[field], (counts.get(g[field]) || 0) + 1));
  const rows = [...counts].sort((a, b) => b[1] - a[1] || cmp(a[0], b[0])).slice(0, max || Infinity);
  const p = panel(title, [note, missing ? _t("{0} games zonder waarde niet meegeteld.", missing) : ""].filter(Boolean).join(" "));
  const top = rows.length ? rows[0][1] : 1;
  for (const [value, n] of rows) {
    const row = el("button", "barrow"), track = el("span", "track"), fill = el("span", "fill");
    fill.style.width = (n / top * 100) + "%";
    track.append(fill);
    row.title = _t("{0}: {1} van {2} games ({3}%)", STATUS[value] || value, n, games.length, Math.round(n / games.length * 100));
    row.append(el("span", "name", STATUS[value] || value), track, el("span", "num", n));
    row.onclick = () => drill(field in LABELS ? field : null, value,
      field in LABELS ? null : games.filter(g => g[field] === value).map(g => g.id));
    p.append(row);
  }
  return rows.length ? p : blank(p);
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
  p.append(box);
  return groups.length ? p : blank(p);
}
function renderDash() {
  const titleKey = g => norm(g.title).trim();
  const exact = groupBy(g => [titleKey(g), g.platform, norm(g.edition)].join("|")).filter(x => x.length > 1);
  const multi = groupBy(titleKey).filter(x => new Set(x.map(g => g.platform)).size > 1);
  const done = games.filter(g => ["Main story", "Story and DLC", "Completed 100%"].includes(g.completion)).length;
  const tiles = el("div", "tiles");
  for (const [label, value] of [[_t("Games"), games.length], [_t("Platforms"), values("platform").length],
      [_t("Uitgespeeld"), games.length ? Math.round(done / games.length * 100) + "%" : "0%"],
      [_t("Extra exemplaren"), exact.reduce((n, x) => n + x.length - 1, 0)]]) {
    const tile = el("div", "tile");
    tile.append(el("span", "note", label), el("strong", null, value));
    tiles.append(tile);
  }
  const panels = [
    worth(),
    bars(_t("Games per platform"), "platform"),
    backlog(),
    completeness(),
    genrePanel(),
    yearPanel(),
    recapPanel(),
    bars(_t("Voortgang"), "completion"),
    folded(bars(_t("Locatie"), "location")),
    folded(bars(_t("Grootste series"), "series", 10, _t("Top 10."))),
    folded(bars(_t("Staat van de game"), "cond_game")),
    folded(dupList(_t("Dubbel"), _t("Zelfde titel, platform en editie."), exact, x => `${x[0].platform} · ${x.length}x`)),
    folded(dupList(_t("Op meerdere platforms"), _t("Zelfde titel op verschillende platforms."), multi,
      x => [...new Set(x.map(g => g.platform))].join(", ")))];
  const grid = el("div", "panels");
  grid.append(...panels.filter(p => !p.dataset.empty));
  if (panels.some(p => p.dataset.empty))
    grid.append(el("p", "note full", _t("Vul bij je games bijvoorbeeld waarde, status, locatie of staat in, dan verschijnen hier meer overzichten.")));
  const pickRow = el("div", "filters"), select = el("select", "listpick");
  select.setAttribute("aria-label", _t("Lijst"));
  select.append(...[...$("#listpick").options].map(o => new Option(o.text, o.value)));
  select.value = $("#listpick").value;
  select.onchange = () => { $("#listpick").value = select.value; run(changeList)(); };
  pickRow.append(select);
  $("#dash").replaceChildren(pickRow, tiles, grid);
}
$("#tab-dash").onclick = () => showTab("dash");
$("#tab-collection").onclick = () => {
  showTab("collection");
  if (home === "wish") run(showList)();
};

/* ---------- cover art via IGDB ---------- */
