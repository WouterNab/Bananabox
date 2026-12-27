"use strict";
// Streepjescode scannen. Gebruikt de hulpfuncties uit app.js.
const scanner = $("#scan"), video = $("#scanvideo");
let stream = null, scanRound = 0;  // elke keer openen of sluiten maakt oudere acties ongeldig
let pendingCode = null;  // gescande streepjescode die nog bij geen game hoort
let lastCode = null;  // net verwerkt: de camera ziet hetzelfde doosje nog
let scanned = [];  // bij "reeks scannen": wat er al voorbij is gekomen
const inSeries = () => $("#scanseries").checked;

function showLog() {
  $("#scanlogbox").hidden = !scanned.length;
  const linked = scanned.filter(s => s.linked).length;
  $("#scanlogtitle").textContent = _t("{0} gescand", scanned.length) + (linked ? _t(" · {0} gekoppeld", linked) : "");
  $("#scanlog").replaceChildren(...scanned.map(s => el("li", null, s.text)));
}
// Bij een reeks: onthouden en door naar de volgende.
async function next(text, linked = false) {
  scanned.unshift({text, linked});
  showLog();
  await openScan();
}
const gameLabel = g => [g.title, g.platform, g.edition].filter(Boolean).join(" · ");

function stopCamera() {
  stream?.getTracks().forEach(t => t.stop());
  stream = null;
  video.srcObject = null;
  video.hidden = true;
}
async function startCamera(round) {
  // Rechtstreeks meekijken kan alleen als de browser zelf codes leest (o.a. Chrome op Android).
  if (!("BarcodeDetector" in window) || !navigator.mediaDevices?.getUserMedia) return false;
  let detector, camera;
  try {
    detector = new BarcodeDetector({formats: ["ean_13", "ean_8", "upc_a", "upc_e"]});
    camera = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}});
  } catch { return false; }
  if (round !== scanRound) { camera.getTracks().forEach(t => t.stop()); return true; }
  stream = camera;
  video.srcObject = camera;
  video.hidden = false;
  await video.play().catch(() => {});
  const look = async () => {
    if (round !== scanRound || !stream) return;
    const [found] = await detector.detect(video).catch(() => []);
    if (round !== scanRound) return;
    if (found && !(inSeries() && normalCode(found.rawValue) === lastCode)) run(lookUp)(found.rawValue);
    else setTimeout(look, 250);
  };
  look();
  return true;
}
async function openScan() {
  const round = ++scanRound;
  stopCamera();
  scanner.classList.remove("linking");
  pendingCode = null;
  $("#scanresults").replaceChildren();
  $("#scancode").value = "";
  $("#scannote").textContent = "";
  if (!scanner.open) scanner.showModal();
  if (await startCamera(round)) $("#scannote").textContent = _t("Richt de camera op de streepjescode.");
}
const normalCode = text => {
  const digits = text.replace(/\D/g, "");
  return digits.length === 12 ? "0" + digits : digits;
};
function resultRow(g, onclick) {
  const row = el("button", "duprow");
  row.type = "button";
  row.append(el("span", "name", g.title), el("span", "sub", [g.platform, g.edition, g.location].filter(Boolean).join(" · ")));
  row.onclick = run(onclick);
  return row;
}
function show(g) {
  scanner.close();
  openView(g);
}
async function lookUp(text) {
  const code = normalCode(text), box = $("#scanresults");
  if (code.length < 6) { toast(_t("Dit is geen volledige streepjescode.")); return; }
  const round = ++scanRound;
  stopCamera();
  $("#scancode").value = code;
  const all = await api("/api/games?list=all");  // al je eigen games, los van de gekozen lijst
  if (round !== scanRound) return;
  // Je eigen games, plus wat je in de gekozen (gedeelde) lijst mag bewerken.
  const pool = new Map(games.concat(all).map(g => [g.id, g]));
  const known = [...pool.values()].filter(g => g.barcode === code);
  lastCode = code;
  if (!known.length) {
    const wished = await wishFor(code);
    if (round !== scanRound) return;
    linkTo(code, pool);
    if (wished) $("#scannote").textContent = _t("☆ Staat op je wishlist: {0}. Heb je hem nu? Koppel hem hieronder.", [wished.title, wished.platform, wishText(wished)].filter(Boolean).join(" · "));
    return;
  }
  if (inSeries()) return next(_t("✓ Heb je al: ") + known.map(gameLabel).join(", "));
  $("#scannote").textContent = _t("✓ Deze heb je al:");
  const other = el("button", null, _t("Aan een andere game koppelen"));
  other.type = "button";
  other.onclick = () => linkTo(code, pool);
  box.replaceChildren(...known.map(g => resultRow(g, () => show(g))), againButton(), other);
}
// Tik op een game: hoort er een nieuwe code bij, dan koppelen; anders openen.
async function pickGame(g, shot) {
  if (shot) scanShot = {id: g.id, file: shot};
  const code = pendingCode;
  if (!code || !g.can_edit) return inSeries() ? next(_t("✓ Heb je al: ") + gameLabel(g)) : show(g);
  if (g.barcode && g.barcode !== code && !confirm(_t("Deze game heeft al een andere streepjescode. Vervangen?"))) return;
  await api("/api/games/" + g.id, "PUT", {...g, barcode: code});
  await load();
  toast(_t("Streepjescode gekoppeld"));
  if (inSeries()) return next(_t("🔗 Gekoppeld: ") + gameLabel(g), true);
  show(games.find(x => x.id === g.id) || {...g, barcode: code});
}
function coverRow(g, shot) {
  const row = resultRow(g, () => pickGame(g, shot));
  if (g.cover) {
    const img = el("img");
    img.src = `/api/games/${g.id}/cover?v=${g.cover}`;
    img.alt = "";
    row.classList.add("withcover");
    row.prepend(img);
  }
  return row;
}
// Zoeken op een deel van de naam.
function nameSearch(pool) {
  const search = el("input"), found = el("div");
  search.type = "search";
  search.placeholder = _t("Naam van de game…");
  search.setAttribute("aria-label", _t("Naam van de game"));
  search.autocomplete = "off";
  search.oninput = () => {
    const words = norm(search.value).split(/\s+/).filter(Boolean);
    const matches = f => [...pool.values()].filter(g => words.every(w => f(prepare(g), w)));
    let hits = words.length ? matches(exactly) : [];
    if (words.length && !hits.length) hits = matches(roughly);
    hits.sort((a, b) => cmp(a.title, b.title) || cmp(a.platform, b.platform));
    found.replaceChildren(...hits.slice(0, 50).map(g => resultRow(g, () => pickGame(g))));
    if (hits.length > 50) found.append(el("p", "note", _t("Er zijn er meer. Typ iets preciezer.")));
    if (words.length && !hits.length) found.append(el("p", "note", _t("Niet in je collectie.")));
  };
  return [search, found];
}
function addButton() {
  const code = pendingCode, add = el("button", "primary", code ? _t("+ Nieuwe game met deze code") : _t("+ Nieuwe game"));
  add.type = "button";
  add.onclick = () => {
    scanner.close();
    openEditor(null);
    if (code) form.barcode.value = code;
  };
  return add;
}
const wishlistId = () => myLists.find(l => l.kind === "wishlist" && l.role === "own")?.id;
async function wishFor(code) {
  const id = wishlistId();
  if (!id) return null;
  try { return (await api(`/api/lists/${id}/items`)).items.find(i => i.barcode === code); }
  catch { return null; }
}
// Niet in je collectie: op de wishlist zetten, met de streepjescode erbij.
function wishButton() {
  const code = pendingCode, button = el("button", null, _t("☆ Op wishlist"));
  button.type = "button";
  button.hidden = !wishlistId();
  button.onclick = () => {
    const box = $("#scanresults"), typed = box.querySelector("input[type=search]")?.value || "";
    const wish = el("form"), title = el("input"), platform = el("input"), save = el("button", "primary", _t("Op wishlist zetten"));
    title.required = true;
    title.value = typed;
    title.placeholder = _t("Naam van de game");
    title.setAttribute("aria-label", _t("Naam van de game"));
    platform.placeholder = _t("Platform");
    platform.setAttribute("aria-label", _t("Platform"));
    platform.setAttribute("list", "l-platform");
    wish.id = "wishform";
    wish.append(title, platform, save);
    wish.onsubmit = run(async e => {
      e.preventDefault();
      save.disabled = true;
      try {
        if (await createOrQueue(`/api/lists/${wishlistId()}/items`,
          {title: title.value, platform: platform.value, kind: "Game", barcode: code}, title.value)) {
          await loadLists();
          toast(_t("Op je wishlist gezet"));
        }
      } finally { save.disabled = false; }
      if (inSeries()) return next(_t("☆ Op wishlist: ") + title.value);
      scanner.close();
    });
    $("#scannote").textContent = _t("Wat wil je op je wishlist zetten?");
    box.replaceChildren(wish, againButton());
    title.focus();
  };
  return button;
}
// Typ een deel van de naam en tik de game aan waar de code bij hoort.
function linkTo(code, pool) {
  pendingCode = code;
  scanner.classList.add("linking");  // de knoppen voor de streepjescode zijn nu niet meer nodig
  $("#scannote").textContent = _t("Code {0}. Bij welke game hoort hij? Typ een deel van de naam en tik de game aan, of maak een foto van de voorkant.", code);
  const [search, found] = nameSearch(pool);
  $("#scanresults").replaceChildren(search, found, addButton(), wishButton(), againButton());
  search.focus();
}
// Foto van de voorkant: de server leest de tekst en zoekt de titels erbij.
$("#scanfront").onchange = run(async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const round = ++scanRound;
  stopCamera();
  $("#scanresults").replaceChildren();
  $("#scannote").textContent = _t("Voorkant bekijken…");
  let ids, all;
  try {
    ids = (await api("/api/frontcover", "POST", await shrink(file, 2400))).ids;
    all = await api("/api/games?list=all");
  } catch (error) {
    if (round === scanRound) $("#scannote").textContent = "";
    throw error;
  }
  if (round !== scanRound) return;
  const pool = new Map(games.concat(all).map(g => [g.id, g]));
  const hits = ids.map(id => pool.get(id)).filter(Boolean);
  $("#scannote").textContent = hits.length ? _t("Is het een van deze? Tik hem aan.")
    : _t("Niets herkend. Probeer het recht van voren met goed licht, of typ een deel van de naam.");
  scanner.classList.add("linking");  // zodat de gevonden games meteen in beeld staan
  const [search, found] = nameSearch(pool);
  $("#scanresults").replaceChildren(...hits.map(g => coverRow(g, file)), search, found, addButton(), wishButton(), againButton());
});
function prepare(g) {
  if (!g.hay) {
    g.fuzzy = [g.title, g.series, g.edition, g.platform].map(tight).join(" ");
    g.hay = norm([g.title, g.series, g.edition, g.platform].join(" "));
    g.tight = g.fuzzy;
  }
  return g;
}
function againButton() {
  const b = el("button", null, _t("Nog een scannen"));
  b.type = "button";
  b.onclick = run(async () => {
    if (inSeries() && pendingCode) return next(_t("– Overgeslagen: ") + pendingCode);
    await openScan();
  });
  return b;
}
// Foto van de code: de server leest hem (werkt ook op iPhone).
$("#scanfile").onchange = run(async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const round = ++scanRound;
  stopCamera();
  scanner.classList.remove("linking");
  $("#scanresults").replaceChildren();
  $("#scannote").textContent = _t("Foto lezen…");
  let code = null;
  try { code = (await api("/api/barcode", "POST", await shrink(file, 1600))).code; }
  finally { if (round === scanRound) $("#scannote").textContent = ""; }
  if (round !== scanRound) return;
  if (code) await lookUp(code);
  else $("#scannote").textContent = _t("Geen streepjescode herkend. Houd de code recht, scherp en goed verlicht, of typ het nummer.");
});
$("#scanform").onsubmit = run(async e => { e.preventDefault(); await lookUp($("#scancode").value); });
$("#scanbutton").onclick = run(async () => {
  scanned = [];
  lastCode = scanShot = null;
  showLog();
  await openScan();
});
scanner.addEventListener("close", () => { if (!scanner.open) { scanRound++; stopCamera(); } });
document.addEventListener("visibilitychange", () => { if (document.hidden) stopCamera(); });
