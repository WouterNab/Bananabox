"use strict";
// Overzicht van één game met extra informatie. Gebruikt de hulpfuncties uit app.js.
let shownParts = new Set(document.body.dataset.info.split(",").filter(Boolean));
let viewing = null;

const hours = seconds => seconds ? _t("{0} uur", Math.max(1, Math.round(seconds / 3600))) : null;
function link(href, text) {
  const a = el("a", null, text);
  a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer";
  return a;
}
function fact(label, value) {
  if (!value) return;
  $("#viewfacts").append(el("dt", null, label), el("dd", null, value));
}
// De streepjes van een EAN-13 (ook UPC, met een 0 ervoor) of EAN-8.
const EAN_LEFT = ["0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111",
  "0111011", "0110111", "0001011"];
const EAN_PARITY = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG",
  "LGLGGL", "LGGLGL"];
function eanBars(code) {
  if (!/^(\d{8}|\d{13})$/.test(code)) return null;
  const right = EAN_LEFT.map(bits => bits.replace(/./g, b => b === "1" ? "0" : "1"));
  const mirrored = right.map(bits => [...bits].reverse().join(""));
  const long = code.length === 13, half = long ? 6 : 4, start = long ? 1 : 0;
  const parity = long ? EAN_PARITY[code[0]] : "LLLL";
  let bits = "101";
  for (let i = 0; i < half; i++) bits += (parity[i] === "L" ? EAN_LEFT : mirrored)[code[start + i]];
  bits += "01010";
  for (let i = 0; i < half; i++) bits += right[code[start + half + i]];
  return bits + "101";
}
function showBarcode(code, box = $("#viewcode")) {
  box.replaceChildren();
  box.hidden = !showBarcodes || !code;
  if (box.hidden) return;
  const bits = eanBars(normalCode(code));  // UPC van 12 cijfers krijgt de 0 ervoor
  if (bits) {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", `0 0 ${bits.length} 40`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", [...bits].map((b, i) => b === "1" ? `M${i} 0h1v40h-1z` : "").join(""));
    svg.append(path);
    box.append(svg);
  }
  box.append(el("span", null, code));
}
// Wat al in je eigen database staat.
function ownFacts(g) {
  $("#viewfacts").replaceChildren();
  fact(_t("Status"), STATUS[g.completion] || g.completion);
  fact(_t("Locatie"), g.location);
  fact(_t("Uitgeleend aan"), g.loaned_to && [g.loaned_to, day(g.date_loaned)].filter(Boolean).join(" · "));
  if (g.market && g.value === g.market.price)
    fact(_t("Waarde van eBay"), _t("gemiddelde van {0} vraagprijzen, {1}", g.market.listings,
      new Date(g.market.checked * 1000).toLocaleDateString(document.documentElement.lang)));
}
/* ---------- screenshot groot ---------- */
const shotUrl = (size, id) => `https://images.igdb.com/igdb/image/upload/${size}/${id}.jpg`;
let shotList = [], shotAt = 0;
function showShot(i) {
  shotAt = (i + shotList.length) % shotList.length;
  $("#shotimg").src = shotUrl("t_1080p", shotList[shotAt]);
  $("#shotcount").textContent = `${shotAt + 1} / ${shotList.length}`;
}
function openShot(ids, i) {
  shotList = ids;
  $("#shotprev").hidden = $("#shotnext").hidden = ids.length < 2;
  showShot(i);
  $("#shotview").showModal();
}
$("#shotprev").onclick = () => showShot(shotAt - 1);
$("#shotnext").onclick = () => showShot(shotAt + 1);
// Naast de foto tikken sluit; vegen en de pijltjestoetsen bladeren.
$("#shotview").onclick = e => { if (e.target === e.currentTarget || e.target.id === "shotstage") e.currentTarget.close(); };
$("#shotview").onkeydown = e => {
  if (e.key === "ArrowLeft") showShot(shotAt - 1);
  if (e.key === "ArrowRight") showShot(shotAt + 1);
};
let shotTouch = null;
$("#shotstage").ontouchstart = e => { shotTouch = e.touches.length === 1 ? e.touches[0].clientX : null; };
$("#shotstage").ontouchend = e => {
  const moved = shotTouch === null ? 0 : e.changedTouches[0].clientX - shotTouch;
  if (Math.abs(moved) > 50 && shotList.length > 1) showShot(shotAt + (moved < 0 ? 1 : -1));
};

// at: "view" voor een game, "wish" voor een wens; die heeft zijn eigen velden al ingevuld.
function showInfo(game, data, at = "view") {
  const part = name => $(`#${at}${name}`);
  const fact = (label, value) => { if (value) part("facts").append(el("dt", null, label), el("dd", null, value)); };
  if (at === "view") ownFacts(game);
  part("more").replaceChildren();
  const info = data.info, more = part("more");
  const sources = [];
  if (!data.configured) {
    part("note").textContent = _t("Extra informatie staat uit: vul de IGDB-sleutel in bij de container.");
  } else {
    const on = key => shownParts.has(key);
    if (on("score") && info.metacritic) fact(_t("Metacritic"), `${info.metacritic.score} / 100`);
    else if (on("score") && info.critics) fact(_t("Critici"), _t("{0} / 100 ({1}x, IGDB)", info.critics, info.critics_count));
    if (on("time") && info.time) {
      const parts = [[_t("Snel"), info.time.hastily], [_t("Normaal"), info.time.normally], ["100%", info.time.completely]]
        .filter(([, s]) => s).map(([label, s]) => `${label} ${hours(s)}`);
      fact(_t("Uitspeeltijd"), parts.join(" · "));
    }
    if (on("publisher")) fact(_t("Uitgever"), info.publisher?.join(", "));
    if (on("developer")) fact(_t("Ontwikkelaar"), info.developer?.join(", "));
    if (on("released")) fact(_t("Eerste release"), day(info.released));
    if (on("genres")) fact(_t("Genres"), info.genres?.join(", "));
    if (on("modes")) fact(_t("Spelmodi"), info.modes?.join(", "));
    if (on("age")) fact(_t("PEGI"), info.age);
    if (on("summary") && info.summary) more.append(el("p", "summary", info.summary));
    if (on("screenshots") && info.screenshots?.length) {
      const shots = el("div", "shots");
      info.screenshots.forEach((id, i) => {
        const open = el("button"), img = el("img");
        img.src = shotUrl("t_screenshot_med", id);
        img.alt = _t("Screenshot"); img.loading = "lazy";
        open.type = "button";
        open.setAttribute("aria-label", _t("Screenshot vergroten"));
        open.onclick = () => openShot(info.screenshots, i);
        open.append(img);
        shots.append(open);
      });
      more.append(shots);
    }
    if (on("similar") && info.similar?.length) more.append(el("p", "note", _t("Vergelijkbaar: ") + info.similar.join(", ")));
    if (on("trailer") && info.video)
      more.append(el("p")), more.lastChild.append(link("https://www.youtube.com/watch?v=" + encodeURIComponent(info.video), _t("Bekijk de trailer")));
    part("note").textContent = info.found ? ""
      : _t("Niet automatisch gevonden bij IGDB.") + (at === "view" && game.can_edit ? _t(" Kies de juiste game via \"Bewerken\".") : "");
    if (info.found) sources.push(link("https://www.igdb.com", "IGDB"));
    if (info.metacritic && on("score")) sources.push(link("https://rawg.io", "RAWG"));
  }
  if (shownParts.has("hltb")) {
    const p = el("p");
    p.append(link("https://howlongtobeat.com/?q=" + encodeURIComponent(game.title), _t("Zoek op HowLongToBeat")));
    more.append(p);
  }
  part("source").replaceChildren(...(sources.length ? [_t("Gegevens van "), ...sources.flatMap((a, i) => i ? [_t(" en "), a] : [a])] : []));
}
// Zoeklinks: de gebruiker kijkt zelf en vult het bedrag in.
function priceLinks(g) {
  const term = encodeURIComponent(`${g.title} ${g.platform}`);
  $("#priceebay").href = `https://www.ebay.nl/sch/i.html?_nkw=${term}&LH_Sold=1&LH_Complete=1`;
  $("#pricemarkt").href = `https://www.marktplaats.nl/q/${term}/`;
  $("#pricechart").href = `https://www.pricecharting.com/search-products?type=videogames&q=${term}`;
  $("#valueform").hidden = !g.can_edit;
  $("#valueform").elements.value.value = g.value ?? "";
  showWorth(g);
}
// Wat het nu waard is; heb je dat niet ingevuld, dan wat je betaalde (met dat woord erbij).
function priceBox(box, thing) {
  const amount = thing.value ?? thing.price;
  box.hidden = !showPrices || amount == null;
  box.replaceChildren(...amount == null ? []
    : [euro.format(amount), ...thing.value == null ? [el("small", null, _t("betaald"))] : []]);
}
function showWorth(g) {
  priceBox($("#viewprice"), g);
  // Staat het bedrag al onder de cover, dan niet nog eens bij het uitklapblok.
  $("#worthnow").textContent = g.value == null || showPrices ? "" : "· " + euro.format(g.value);
}
$("#valueform").onsubmit = run(async e => {
  e.preventDefault();
  const g = viewing, input = e.target.elements.value;
  const value = input.value === "" ? null : Number(input.value);
  await api("/api/games/" + g.id, "PUT", {...g, value});
  await load();
  if (viewing?.id === g.id) viewing = games.find(x => x.id === g.id) || {...g, value};
  showWorth({...g, value});
  toast(_t("Waarde opgeslagen"));
});
// Zodat sorteren en filteren meteen kloppen, zonder alles opnieuw te laden.
function remember(id, data) {
  const g = games.find(x => x.id === id);
  if (g && data.configured)
    Object.assign(g, {score: data.score, hours: data.hours, genres: data.genres, year: data.year});
}
async function openView(g) {
  viewing = g;
  $("#viewtitle").textContent = g.title;
  const list = myLists.find(l => l.id === g.list_id);
  $("#viewsub").textContent = [g.platform, g.edition, list && listName(list)].filter(Boolean).join(" · ");
  const art = el("span", "art h" + hue(g.platform));
  if (showCovers && g.cover) {
    const img = el("img");
    img.src = `/api/games/${g.id}/cover?v=${g.cover}`;
    img.alt = _t("Hoes");
    art.append(img);
  } else art.append(el("span", "arttitle", g.title));
  $("#viewart").replaceChildren(art);
  showBarcode(g.barcode);
  ownFacts(g);
  $("#viewworth").open = false;
  priceLinks(g);
  showOwn(g);
  $("#viewmore").replaceChildren();
  $("#viewsource").replaceChildren();
  $("#viewedit").hidden = !g.can_edit;
  $("#viewnote").textContent = _t("Informatie laden…");
  $("#gameview").showModal();
  $("#gameview").scrollTop = 0;
  try {
    const data = await api(`/api/games/${g.id}/info`);
    if (viewing?.id !== g.id) return;
    showInfo(g, data);
    remember(g.id, data);
  } catch (e) {
    if (viewing?.id === g.id) $("#viewnote").textContent = e.message;
  }
}
/* ---------- in het bewerkscherm: de juiste game bij IGDB kiezen ---------- */
function resetMatch(g) {
  $("#matchbox").hidden = !g || !g.can_edit || !igdbReady;
  $("#matchopen").hidden = false;
  $("#matchsearch").hidden = true;
  $("#matchresults").replaceChildren();
  $("#matchq").value = g ? g.title : "";
}
async function searchMatch() {
  const g = current, box = $("#matchresults");
  box.replaceChildren(el("p", "note", _t("Zoeken…")));
  let results;
  try { results = await api(`/api/games/${g.id}/info/search?q=${encodeURIComponent($("#matchq").value)}`); }
  catch (e) { box.replaceChildren(el("p", "note", e.message)); return; }
  if (current !== g) return;
  box.replaceChildren(...results.map(r => {
    const row = el("button", "duprow");
    row.type = "button";
    row.append(el("span", "name", r.name), el("span", "sub", r.year || ""));
    row.onclick = run(async () => {
      row.disabled = true;
      const data = await api(`/api/games/${g.id}/info`, "POST", {id: r.id});
      remember(g.id, data);
      toast(_t("Informatie aangepast"));
      if (current !== g) return;
      box.replaceChildren(el("p", "note", _t("Gekozen: ") + r.name));
    });
    return row;
  }));
  if (!results.length) box.append(el("p", "note", _t("Niets gevonden. Probeer een andere titel.")));
}
$("#matchopen").onclick = () => {
  $("#matchopen").hidden = true;
  $("#matchsearch").hidden = false;
  run(searchMatch)();
};
$("#matchfind").onclick = run(searchMatch);
$("#matchq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(searchMatch)(); } };
$("#viewedit").onclick = () => { $("#gameview").close(); openEditor(viewing); };
$("#infoparts").onchange = run(async e => {
  const chosen = $$("#infoparts input:checked").map(b => b.value);
  try { await api("/api/preferences/info", "PUT", {parts: chosen}); }
  catch (error) { e.target.checked = !e.target.checked; throw error; }
  shownParts = new Set(chosen);
});

/* ---------- informatie voor alle games ophalen ---------- */
let infoTimer = null, infoRunning = false;
async function infoStatus() {
  clearTimeout(infoTimer);
  const s = await api("/api/info/status");
  $("#fetchinfo").hidden = !s.configured || s.running;
  $("#stopinfo").hidden = !s.running;
  const missing = games.filter(g => g.hours == null && g.score == null).length;
  $("#infostatus").textContent = !s.configured
    ? _t("Staat uit: vul IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container.")
    : s.running && !s.total ? _t("Bezig…")
    : s.running ? _t("Bezig: {0} van {1} bekeken, {2} gevonden. Je kunt dit venster sluiten.", s.done, s.total, s.found)
    : s.error ? _t("{0} Start opnieuw om verder te gaan.", s.error)
    : s.done ? _t("Klaar: {0} van {1} gevonden.", s.found, s.done)
    : _t("Zonder score en speeltijd in deze lijst: {0}.", missing);
  if (s.running) infoTimer = setTimeout(run(infoStatus), 4000);
  if (infoRunning && !s.running) await load();
  infoRunning = s.running;
}
$("#fetchinfo").onclick = run(async () => { await api("/api/info/fetch", "POST"); infoRunning = true; await infoStatus(); });
$("#stopinfo").onclick = run(async () => { await api("/api/info/stop", "POST"); await infoStatus(); });
$("#menu").addEventListener("click", run(infoStatus));

/* ---------- prijzen voor alle games ophalen ---------- */
let priceTimer = null, priceRunning = false;
async function priceStatus() {
  clearTimeout(priceTimer);
  const s = await api("/api/prices/status");
  $("#fetchprices").hidden = !s.configured || s.running;
  $("#stopprices").hidden = !s.running;
  $("#pricestatus").textContent = !s.configured
    ? _t("Staat uit: vul EBAY_APP_ID en EBAY_CERT_ID in bij de container in Unraid.")
    : s.running && !s.total ? _t("Bezig…")
    : s.running ? _t("Bezig: {0} van {1} bekeken, {2} prijzen gevonden. Je kunt dit venster sluiten.", s.done, s.total, s.found)
    : s.error ? _t("{0} Start opnieuw om verder te gaan.", s.error)
    : s.done ? _t("Klaar: {0} van {1} gevonden.", s.found, s.done)
    : _t("Klaar om op te halen: {0} games.", s.waiting);
  if (s.running) priceTimer = setTimeout(run(priceStatus), 4000);
  if (priceRunning && !s.running) await load();
  priceRunning = s.running;
}
$("#fetchprices").onclick = run(async () => { await api("/api/prices/fetch", "POST"); priceRunning = true; await priceStatus(); });
$("#stopprices").onclick = run(async () => { await api("/api/prices/stop", "POST"); await priceStatus(); });
$("#menu").addEventListener("click", run(priceStatus));
