"use strict";
// De wishlist: tegels, overzicht en bewerken van een wens. Gebruikt app.js, view.js en lists.js.
const itemForm = $("#itemform");
const PRIORITY = {1: _t("Hoog"), 2: _t("Gemiddeld"), 3: _t("Laag")};
const itemsUrl = () => `/api/lists/${openList.id}/items`;
const itemUrl = () => itemsUrl() + (listItem ? "/" + listItem.id : "");
const photoUrl = item => `${itemsUrl()}/${item.id}/cover?v=${item.photo}`;

function wishText(item) {
  return [item.priority ? _t("Prioriteit ") + PRIORITY[item.priority].toLowerCase() : null,
    item.max_price != null ? _t("max. ") + euro.format(item.max_price) : null].filter(Boolean).join(" · ");
}
function wishArt(item) {
  const art = el("span", "art h" + hue(item.platform || ""));
  if (item.photo) {
    const img = el("img");
    img.src = photoUrl(item);
    img.alt = ""; img.loading = "lazy";
    art.append(img);
  } else art.append(el("span", "arttitle", item.title));
  return art;
}
function wishCard(item) {
  const card = el("button", "card"), art = wishArt(item), info = el("span", "info");
  card.type = "button";
  if (item.platform) art.append(el("span", "badge", item.platform));
  info.append(el("span", "title", item.title));
  if (item.kind !== "Game") info.append(el("span", "sub", _t(item.kind)));
  const coming = upcoming(item);
  if (coming) info.append(el("span", "soon", coming));
  const wish = wishText(item);
  if (wish) info.append(el("span", "status", wish));
  card.append(art, info);
  card.onclick = () => viewWish(item);
  return card;
}
// Alleen voor games die nog moeten verschijnen: de datum en hoeveel dagen het nog duurt.
function upcoming(item) {
  if (item.kind !== "Game" || !item.released) return "";
  const days = Math.round((Date.parse(item.released) - Date.parse(new Date().toLocaleDateString("sv"))) / 86400000);
  if (days < 0) return "";
  if (days === 0) return _t("Verschijnt vandaag");
  return days === 1 ? _t("Verschijnt morgen") : _t("Verschijnt {0} · over {1} dagen", day(item.released), days);
}
const isGear = i => i.kind !== "Game";
function renderItems() {
  if (!wishShown()) return;
  const gear = tabNow === "hw";
  const [search, platform, priority, count, box] = (gear ? ["#hwq", "#hwplatform", "#hwpriority", "#hwcount", "#hwitems"]
    : ["#q", "#wishplatform", "#wishpriority", "#wishcount", "#listitems"]).map(s => $(s));
  const mine = listItems.filter(i => isGear(i) === gear);
  const words = norm(search.value).split(/\s+/).filter(Boolean), old = platform.value;
  const platforms = [...new Set(mine.map(i => i.platform).filter(Boolean))].sort(cmp);
  platform.replaceChildren(new Option(_t("Platform"), ""), ...platforms.map(p => new Option(p, p)));
  platform.value = platforms.includes(old) ? old : "";
  const found = mine.filter(i => (!platform.value || i.platform === platform.value)
    && (!priority.value || String(i.priority) === priority.value)
    && words.every(w => tight([i.title, i.platform, i.notes, i.barcode].join(" ")).includes(w)));
  count.textContent = found.length === 1 ? _t("1 wens") : _t("{0} wensen", found.length);
  box.replaceChildren(...found.map(wishCard));
  if (!found.length) box.append(el("p", "empty", mine.length ? _t("Niets gevonden.") : _t("Deze lijst is nog leeg.")));
}
// Games zonder cover of releasedatum krijgen die vanzelf, een voor een en één keer per bezoek.
const coverTried = new Set(), dateTried = new Set();
async function fetchWishExtras() {
  const list = openList, mine = () => openList === list && wishShown();
  const now = id => listItems.find(i => i.id === id);
  for (const item of [...listItems]) {
    if (!mine()) return;
    if (list.role === "read" || item.photo || item.kind !== "Game" || !item.platform || coverTried.has(item.id)) continue;
    coverTried.add(item.id);
    let found;
    try { ({found} = await api(`/api/lists/${list.id}/items/${item.id}/cover/auto`, "POST")); }
    catch { return; }  // zonder verbinding of sleutel: stil laten
    if (found && mine() && now(item.id)) { now(item.id).photo = Date.now(); renderItems(); }
  }
  for (const item of [...listItems]) {
    if (!mine()) return;
    if (!item.stale || item.kind !== "Game" || dateTried.has(item.id)) continue;
    dateTried.add(item.id);
    let data;
    try { data = await api(`/api/lists/${list.id}/items/${item.id}/info`); }
    catch { return; }
    if (!data.configured) return;
    const current = mine() && now(item.id);
    if (current && current.released !== (data.info.released || null)) {
      current.released = data.info.released || null;
      renderItems();
    }
  }
}

/* ---------- overzicht ---------- */
async function viewWish(item) {
  listItem = item;
  $("#wishtitle").textContent = item.title;
  $("#wishsub").textContent = [item.platform, openList.name].filter(Boolean).join(" · ");
  $("#wishsoon").textContent = upcoming(item);
  $("#wishart").replaceChildren(wishArt(item));
  const box = $("#wishprice");
  box.hidden = !showPrices || item.max_price == null;
  box.replaceChildren(...item.max_price == null ? [] : [euro.format(item.max_price), el("small", null, _t("maximaal"))]);
  showBarcode(item.barcode, $("#wishcode"));
  $("#wishfacts").replaceChildren(...[[_t("Soort"), item.kind !== "Game" && _t(item.kind)],
    [_t("Prioriteit"), item.priority && PRIORITY[item.priority]],
    [_t("Maximumprijs"), !showPrices && item.max_price != null && euro.format(item.max_price)],
    [_t("Opmerkingen"), item.notes]].filter(([, v]) => v).flatMap(([label, v]) => [el("dt", null, label), el("dd", null, v)]));
  for (const id of ["#wishmore", "#wishsource"]) $(id).replaceChildren();
  $("#wishnote").textContent = "";
  const term = encodeURIComponent(`${item.title} ${item.platform || ""}`.trim());
  $("#wishebay").href = `https://www.ebay.nl/sch/i.html?_nkw=${term}&LH_Sold=1&LH_Complete=1`;
  $("#wishmarkt").href = `https://www.marktplaats.nl/q/${term}/`;
  $("#wishchart").href = `https://www.pricecharting.com/search-products?type=videogames&q=${term}`;
  $("#wishedit").hidden = openList.role === "read";
  $("#wishbuy").hidden = openList.role !== "own";
  if (!$("#wishbuy").hidden) {
    const lists = ownLists(item.kind === "Game" ? "games" : "hardware");
    $("#buyto").replaceChildren(...lists.map(l => new Option(l.name, l.id)));
    $("#buyrow").hidden = lists.length < 2;
  }
  $("#wishview").showModal();
  $("#wishview").scrollTop = 0;
  if (item.kind !== "Game") return;
  $("#wishnote").textContent = _t("Informatie laden…");
  try {
    const data = await api(`${itemsUrl()}/${item.id}/info`);
    if (listItem !== item) return;
    if (data.configured) showInfo({title: item.title, platform: item.platform}, data, "wish");
    else $("#wishnote").textContent = "";
  } catch (e) {
    if (listItem === item) $("#wishnote").textContent = e.message;
  }
}

/* ---------- bewerken ---------- */
function showWishPhoto() {
  const img = $("#wishimg");
  img.hidden = $("#wishphotodel").hidden = !listItem?.photo;
  if (listItem?.photo) img.src = photoUrl(listItem);
  $("#wishcredit").textContent = listItem?.photo && listItem.credit ? _t("Foto: ") + listItem.credit : "";
}
function openItem(item) {
  listItem = item;
  itemForm.reset();
  fillPlatforms(item?.platform || "", itemForm.platform);
  const gear = item ? isGear(item) : tabNow === "hw";
  for (const option of itemForm.kind.options) option.hidden = option.disabled = (option.value !== "Game") !== gear;
  const first = [...itemForm.kind.options].find(o => !o.disabled).value;
  for (const input of itemForm.elements)
    if (input.name) input.value = item?.[input.name] ?? (input.name === "kind" ? first : "");
  $("#kindrow").hidden = !gear;
  itemForm.platform.required = false;
  $("#itemtitle").textContent = !item ? _t("Toevoegen") : _t("Wens bewerken");
  $("#itemdelete").hidden = !item;
  $("#wish-photo").hidden = !item;
  $("#wishresults").replaceChildren();
  $("#wishhits").replaceChildren();
  $("#wishphotoq").value = item?.title || "";
  showWishPhoto();
  $$("details", itemForm).forEach(d => d.open = false);
  $("#itemeditor").showModal();
  $("#itemeditor").scrollTop = 0;
}
async function refreshList() {
  $("#itemeditor").close();
  $("#wishview").close();
  await showList(openList.id);
  await loadLists();
}
// Na een nieuwe of verwijderde foto: het venster open laten en de tegels bijwerken.
async function photoChanged(present) {
  listItem.photo = present ? Date.now() : null;
  if (!present) listItem.credit = null;
  coverTried.add(listItem.id);
  showWishPhoto();
  const data = await api(itemsUrl());
  listItems = data.items;
  listItem = listItems.find(i => i.id === listItem.id) || listItem;
  showWishPhoto();
  renderItems();
  toast(present ? _t("Foto opgeslagen") : _t("Foto verwijderd"));
}
async function findWishPhoto() {
  const item = listItem, box = $("#wishresults");
  box.replaceChildren(el("p", "note", _t("Zoeken…")));
  let found;
  try { found = await api(`${itemUrl()}/cover/search?q=${encodeURIComponent($("#wishphotoq").value)}`); }
  catch (e) { box.replaceChildren(el("p", "note", e.message)); return; }
  if (listItem !== item) return;
  $("#wishphotoq").value = found.term;
  box.replaceChildren(...found.results.map(r => {
    const b = el("button", "choice"), img = el("img");
    b.type = "button";
    img.src = r.thumb; img.alt = "";
    b.append(img, el("span", "note", r.label));
    b.onclick = run(async () => {
      await api(itemUrl() + "/cover/choose", "POST", {ref: r.ref});
      box.replaceChildren();
      await photoChanged(true);
    });
    return b;
  }));
  if (!found.results.length) box.append(el("p", "note", _t("Niets gevonden. Probeer een andere zoekterm.")));
}
$("#wishfind").onclick = run(findWishPhoto);
$("#wishphotoq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(findWishPhoto)(); } };
$("#wishfile").onchange = run(async e => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  const blob = await crop(file, 0.04);
  if (!blob) return;
  await api(itemUrl() + "/cover", "PUT", blob);
  await photoChanged(true);
});
$("#wishphotodel").onclick = run(async () => {
  await api(itemUrl() + "/cover", "DELETE");
  await photoChanged(false);
});
$("#wishscan").onclick = run(() => scanInto(itemForm.elements.barcode, itemForm.elements.title.value || _t("dit item")));
// Zoekt op wat er nu in het venster staat, dus ook voor een wens die nog niet is opgeslagen.
$("#wishfindcode").onclick = run(async e => {
  const item = listItem, {title, platform, barcode} = itemForm.elements;
  const name = title.value.trim();
  if (!name) return $("#wishhits").replaceChildren(el("p", "note", _t("Vul eerst een naam in.")));
  await findCodes(e.currentTarget, $("#wishhits"),
    "/api/barcode/search?" + new URLSearchParams({title: name, platform: platform.value}), {
      current: () => listItem === item && title.value.trim() === name,
      pick: code => { barcode.value = code; toast(_t("Ingevuld. Tik op Opslaan om te bewaren.")); return true; },
      none: _t("Geen code gevonden.")});
});
$("#wishedit").onclick = () => { $("#wishview").close(); openItem(listItem); };
itemForm.platform.onchange = newPlatform;
itemForm.onsubmit = run(async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(itemForm));
  if (listItem) {
    coverTried.delete(listItem.id);  // andere titel of platform: opnieuw proberen
    dateTried.delete(listItem.id);
    await api(itemUrl(), "PUT", data);
  } else if (!await createOrQueue(itemUrl(), data, data.title)) return $("#itemeditor").close();
  await refreshList();
  toast(_t("Opgeslagen"));
});
$("#itemdelete").onclick = run(async () => {
  if (!confirm(_t("\"{0}\" van de wishlist halen?", listItem.title))) return;
  await api(itemUrl(), "DELETE");
  await refreshList();
});
$("#itembought").onclick = run(async () => {
  const button = $("#itembought");
  button.disabled = true;
  try {
    const r = await api(itemUrl() + "/bought", "POST", {list_id: $("#buyto").value});
    await refreshList();
    await load();
    if (tabNow === "hw") hardware = await api("/api/hardware?list=" + (picked.hardware || "all"));
    toast(_t("Toegevoegd aan ") + r.list);
  } finally { button.disabled = false; }
});
$("#wishplatform").onchange = $("#wishpriority").onchange = renderItems;
// Zoeken en + bovenaan horen bij wat de hoofdpagina toont.
$("#q").oninput = () => home === "wish" ? renderItems() : apply();
$("#add").onclick = () => home === "wish" ? openItem(null) : openEditor(null);
showTab("collection");
$("#hwpriority").onchange = renderItems;
if (home === "wish") run(async () => { await loadLists(); await showList(); })();
