"use strict";
// Eigen beoordeling, "nu aan het spelen", eigen foto als cover en extra dashboardpanelen.

/* ---------- nu aan het spelen ---------- */
function renderPlaying() {
  // Alleen op de onbewerkte collectie; bij zoeken of filteren staat het in de weg.
  const list = $("#reset").hidden ? games.filter(g => g.playing) : [];
  $("#nowplaying").hidden = !list.length;
  $("#playingrow").replaceChildren(...list.sort((a, b) => cmp(a.title, b.title)).map(g => {
    const b = el("button", "playing"), art = el("span", "art h" + hue(g.platform));
    b.type = "button";
    if (showCovers && g.cover) {
      const img = el("img");
      img.src = `/api/games/${g.id}/cover?v=${g.cover}`;
      img.alt = "";
      art.append(img);
    } else art.append(el("span", "arttitle", g.title));
    b.append(art, el("span", "name", g.title), el("span", "note", g.platform));
    b.onclick = () => openView(g);
    return b;
  }));
}

/* ---------- beoordeling en spelen, in het overzicht van een game ---------- */
let scanShot = null;  // foto van de voorkant waarmee deze game net gevonden is: {id, file}

async function saveOwn(change) {
  const g = viewing;
  if (await updateGame(g, change)) await load();
  else { redraw(); renderPlaying(); }
  if (viewing?.id !== g.id) return;
  viewing = games.find(x => x.id === g.id) || {...g, ...change};
  showOwn(viewing);
  ownStatus(viewing);
}
// De status in het lijstje met gegevens bijwerken zonder de rest opnieuw op te halen.
function ownStatus(g) {
  const label = $$("#viewfacts dt").find(dt => dt.textContent === _t("Status"));
  if (label) label.nextSibling.textContent = STATUS[g.completion] || g.completion || "-";
}
function showOwn(g) {
  $("#viewstars").replaceChildren(...[1, 2, 3, 4, 5].map(n => {
    const b = el("button", n <= (g.rating || 0) ? "on" : "", n <= (g.rating || 0) ? "★" : "☆");
    b.type = "button";
    b.disabled = !g.can_edit;
    b.setAttribute("aria-label", _t("{0} van 5 sterren", n));
    b.setAttribute("aria-pressed", n === g.rating);
    b.onclick = run(() => saveOwn({rating: viewing.rating === n ? null : n}));
    return b;
  }));
  const playing = $("#viewplaying");
  playing.hidden = !g.can_edit;
  playing.setAttribute("aria-pressed", g.playing);
  playing.textContent = g.playing ? _t("✓ Nu aan het spelen") : _t("▶ Nu aan het spelen");
  $("#viewbarcode").hidden = !g.can_edit;
  $("#viewbarcode").textContent = g.barcode ? _t("📷 Andere streepjescode scannen") : _t("📷 Streepjescode scannen");
  $("#viewfind").hidden = !g.can_edit || Boolean(g.barcode);
  const mayAddCover = g.can_edit && !g.cover;
  $("#viewphoto").hidden = !mayAddCover;
  $("#viewshot").hidden = !mayAddCover || scanShot?.id !== g.id;
}
$("#viewplaying").onclick = run(async () => {
  const playing = !viewing.playing;
  const started = playing && viewing.completion === "Not started" ? {completion: "Started"} : {};
  await saveOwn({playing, ...started});
});

/* ---------- eigen foto als cover ---------- */
const cropper = $("#crop"), cropImage = $("#cropimg");
let frame, cropDone = null, drag = null;

function placeFrame() {
  const s = $("#cropbox").style;
  s.left = frame.x1 * 100 + "%"; s.top = frame.y1 * 100 + "%";
  s.width = (frame.x2 - frame.x1) * 100 + "%"; s.height = (frame.y2 - frame.y1) * 100 + "%";
}
// Geeft het uitgesneden deel als JPEG, of null bij annuleren.
async function crop(file) {
  const url = URL.createObjectURL(file);
  cropImage.src = url;
  try { await cropImage.decode(); }
  catch { URL.revokeObjectURL(url); throw new Error(_t("Dit beeldformaat wordt niet ondersteund.")); }
  frame = {x1: 0.12, y1: 0.12, x2: 0.88, y2: 0.88};
  placeFrame();
  cropper.showModal();
  const result = await new Promise(resolve => cropDone = resolve);
  URL.revokeObjectURL(url);
  return result;
}
$("#cropbox").onpointerdown = e => {
  e.preventDefault();
  e.currentTarget.setPointerCapture(e.pointerId);
  drag = {corner: e.target.dataset.corner, x: e.clientX, y: e.clientY, start: {...frame}};
};
$("#cropbox").onpointermove = e => {
  if (!drag) return;
  const area = cropImage.getBoundingClientRect(), s = drag.start;
  let dx = (e.clientX - drag.x) / area.width, dy = (e.clientY - drag.y) / area.height;
  const limit = (v, low, high) => Math.min(high, Math.max(low, v));
  if (!drag.corner) {  // het hele kader verschuiven
    dx = limit(dx, -s.x1, 1 - s.x2); dy = limit(dy, -s.y1, 1 - s.y2);
    frame = {x1: s.x1 + dx, x2: s.x2 + dx, y1: s.y1 + dy, y2: s.y2 + dy};
  } else {
    if (drag.corner.includes("w")) frame.x1 = limit(s.x1 + dx, 0, s.x2 - 0.15);
    else frame.x2 = limit(s.x2 + dx, s.x1 + 0.15, 1);
    if (drag.corner.includes("n")) frame.y1 = limit(s.y1 + dy, 0, s.y2 - 0.15);
    else frame.y2 = limit(s.y2 + dy, s.y1 + 0.15, 1);
  }
  placeFrame();
};
$("#cropbox").onpointerup = $("#cropbox").onpointercancel = () => drag = null;
$("#cropok").onclick = () => {
  const w = cropImage.naturalWidth, h = cropImage.naturalHeight;
  const sw = (frame.x2 - frame.x1) * w, sh = (frame.y2 - frame.y1) * h;
  const scale = Math.min(1, 700 / Math.max(sw, sh)), canvas = el("canvas");
  canvas.width = Math.round(sw * scale); canvas.height = Math.round(sh * scale);
  canvas.getContext("2d").drawImage(cropImage, frame.x1 * w, frame.y1 * h, sw, sh, 0, 0, canvas.width, canvas.height);
  const done = cropDone;
  cropDone = null;
  canvas.toBlob(blob => { cropper.close(); done?.(blob); }, "image/jpeg", 0.85);
};
cropper.addEventListener("close", () => {
  // Bij "Als cover gebruiken" is cropDone al leeg.
  cropDone?.(null);
  cropDone = null;
});
async function useAsCover(file) {
  const g = viewing, blob = await crop(file);
  if (!blob) return;
  await api(`/api/games/${g.id}/cover`, "PUT", blob);
  await load();
  toast(_t("Cover opgeslagen"));
  if (viewing?.id !== g.id || !$("#gameview").open) return;
  viewing = games.find(x => x.id === g.id) || g;
  const img = el("img");
  img.src = `/api/games/${g.id}/cover?v=${viewing.cover || Date.now()}`;
  img.alt = _t("Hoes");
  $("#viewart .art").replaceChildren(img);
  showOwn(viewing);
}
$("#viewshot").onclick = run(() => useAsCover(scanShot.file));
$("#viewphotofile").onchange = run(async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (file) await useAsCover(file);
});

/* ---------- dashboard ---------- */
// Balken voor zelfgemaakte groepen: [naam, games].
function tally(title, rows, note) {
  const p = panel(title, note), top = Math.max(1, ...rows.map(r => r[1].length));
  for (const [name, list] of rows) {
    const row = el("button", "barrow"), track = el("span", "track"), fill = el("span", "fill");
    row.type = "button";
    fill.style.width = (list.length / top * 100) + "%";
    track.append(fill);
    row.title = _t("{0}: {1} games", name, list.length);
    row.append(el("span", "name", name), track, el("span", "num", list.length));
    row.onclick = () => drill(null, null, list.map(g => g.id));
    p.append(row);
  }
  if (!rows.length) p.append(el("p", "note", _t("Nog geen gegevens.")));
  return p;
}
function completeness() {
  const known = games.filter(g => g.cond_game && g.cond_case && g.cond_manual);
  const missing = field => known.filter(g => g[field] === "Missing");
  const complete = known.filter(g => ![g.cond_game, g.cond_case, g.cond_manual].includes("Missing"));
  const rows = [[_t("Compleet"), complete], [_t("Game ontbreekt"), missing("cond_game")],
    [_t("Doosje ontbreekt"), missing("cond_case")], [_t("Boekje ontbreekt"), missing("cond_manual")]];
  return tally(_t("Compleetheid"), known.length ? rows.filter(r => r[1].length) : [],
    _t("Van de {0} games waarbij de staat van game, doosje en boekje is ingevuld. ", known.length) +
    _t("\"Not available\" telt niet als ontbrekend."));
}
function backlog() {
  const open = games.filter(g => g.completion === "Not started");
  const titles = [...new Map(open.map(g => [g.key, g])).values()];  // dubbele maar één keer
  const timed = titles.filter(g => g.hours != null);
  const total = Math.round(timed.reduce((sum, g) => sum + g.hours, 0));
  const p = panel(_t("Nog te spelen ({0})", titles.length), timed.length
    ? _t("Ongeveer {0} uur, bij {1} titels waarvan de speeltijd bekend is.", total, timed.length)
    : _t("Haal de game-informatie op om te zien hoeveel uur dit is."));
  const best = titles.filter(g => g.score != null).sort((a, b) => b.score - a.score || cmp(a.title, b.title)).slice(0, 10);
  const box = el("div", "dups");
  if (best.length) p.append(el("p", "note", _t("Best beoordeeld en nog niet gespeeld:")));
  for (const g of best) {
    const row = el("button", "duprow");
    row.type = "button";
    row.append(el("span", "name", g.title),
      el("span", "sub", [g.platform, g.score, g.hours != null && _t("{0} uur", Math.max(1, Math.round(g.hours)))].filter(Boolean).join(" · ")));
    row.onclick = () => openView(g);
    box.append(row);
  }
  p.append(box);
  return p;
}
function collectBy(keys) {
  const map = new Map();
  for (const g of games)
    for (const key of keys(g)) map.has(key) ? map.get(key).push(g) : map.set(key, [g]);
  return [...map];
}
function genrePanel() {
  // Genres van IGDB; zonder die informatie het genre uit je eigen lijst.
  const rows = collectBy(g => g.genres?.length ? g.genres : g.genre ? [g.genre] : [])
    .sort((a, b) => b[1].length - a[1].length || cmp(a[0], b[0]));
  const without = games.filter(g => !g.genres?.length && !g.genre).length;
  return tally(_t("Genres"), rows.slice(0, 12), [rows.length > 12 ? _t("Top 12.") : "",
    without ? _t("{0} games zonder genre.", without) : ""].filter(Boolean).join(" "));
}
function yearPanel() {
  const rows = collectBy(g => g.year ? [Math.floor(g.year / 5) * 5] : [])
    .sort((a, b) => a[0] - b[0]).map(([from, list]) => [`${from}–${from + 4}`, list]);
  const without = games.filter(g => !g.year).length;
  return tally(_t("Jaar van uitgave"), rows, without ? _t("{0} games nog zonder jaartal (komt uit de game-informatie).", without) : "");
}

/* ---------- jaaroverzicht ---------- */
let recapYear = null;
function recapPanel() {
  const year = g => (g || "").slice(0, 4);
  const years = [...new Set(games.flatMap(g => [year(g.date_added), year(g.date_completed)]).filter(Boolean))]
    .sort().reverse();
  const box = panel(_t("Jaaroverzicht"));
  if (!years.length) {
    box.append(el("p", "note", _t("Nog geen datums van toevoegen of uitspelen ingevuld.")));
    return box;
  }
  const now = String(new Date().getFullYear());
  const select = el("select"), body = el("div");
  select.setAttribute("aria-label", _t("Jaar"));
  select.append(...years.map(y => new Option(y, y)));
  select.value = years.includes(recapYear) ? recapYear : years.includes(now) ? now : years[0];
  const fill = () => {
    const added = games.filter(g => year(g.date_added) === select.value);
    const done = games.filter(g => year(g.date_completed) === select.value);
    const spent = added.filter(g => g.price != null);
    const counts = new Map();
    added.forEach(g => counts.set(g.platform, (counts.get(g.platform) || 0) + 1));
    const top = [...counts].sort((a, b) => b[1] - a[1] || cmp(a[0], b[0])).slice(0, 5);
    body.replaceChildren();
    const line = (label, found) => {
      const row = el("button", "duprow");
      row.type = "button";
      row.disabled = !found.length;
      row.append(el("span", "name", label), el("span", "sub", String(found.length)));
      row.onclick = () => drill(null, null, found.map(g => g.id));
      body.append(row);
    };
    line(_t("Toegevoegd"), added);
    line(_t("Uitgespeeld"), done);
    if (spent.length) body.append(el("p", null,
      _t("Uitgegeven: {0} ({1} van {2} met prijs)", euro.format(spent.reduce((n, g) => n + g.price, 0)), spent.length, added.length)));
    if (top.length) body.append(el("p", "note", _t("Meest toegevoegd: ") + top.map(([p, n]) => `${p} (${n})`).join(", ")));
    if (done.length) body.append(el("h4", null, _t("Uitgespeeld")),
      ...done.sort((a, b) => cmp(a.date_completed, b.date_completed)).map(g => el("p", "note", `${g.title} · ${g.platform}`)));
  };
  select.onchange = () => { recapYear = select.value; fill(); };
  fill();
  box.append(select, body);
  return box;
}
