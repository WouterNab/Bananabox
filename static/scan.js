"use strict";
// Streepjescode scannen. Gebruikt de hulpfuncties uit app.js.
const scanner = $("#scan"), video = $("#scanvideo");
let target = null;  // vanuit het bewerkscherm: de code hoort bij deze game
let stream = null, scanRound = 0;  // elke keer openen of sluiten maakt oudere acties ongeldig
let pendingCode = null;  // gescande streepjescode die nog bij geen game hoort
let codeHint = null;  // wat ScanDex of UPCitemdb over die code weet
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
  $("#scantorch").hidden = true;
  $("#scantorch").classList.remove("on");
}
async function startCamera(round) {
  // Rechtstreeks meekijken kan alleen als de browser zelf codes leest (o.a. Chrome op Android).
  if (!("BarcodeDetector" in window) || !navigator.mediaDevices?.getUserMedia) return false;
  let detector, camera;
  try {
    detector = new BarcodeDetector({formats: ["ean_13", "ean_8", "upc_a", "upc_e"]});
    camera = await navigator.mediaDevices.getUserMedia(
      {video: {facingMode: "environment", width: {ideal: 1920}, height: {ideal: 1080}}});
  } catch { return false; }
  if (round !== scanRound) { camera.getTracks().forEach(t => t.stop()); return true; }
  stream = camera;
  video.srcObject = camera;
  video.hidden = false;
  await video.play().catch(() => {});
  tuneCamera(camera.getVideoTracks()[0]);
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
// Doorlopend scherpstellen en een zaklampknop, als de telefoon dat kan.
function tuneCamera(track) {
  const can = track.getCapabilities?.() || {}, torch = $("#scantorch");
  if (can.focusMode?.includes("continuous"))
    track.applyConstraints({advanced: [{focusMode: "continuous"}]}).catch(() => {});
  torch.hidden = !can.torch;
  let on = false;
  torch.onclick = () => {
    on = !on;
    torch.classList.toggle("on", on);
    track.applyConstraints({advanced: [{torch: on}]}).catch(() => { torch.hidden = true; });
  };
}
async function openScan() {
  const round = ++scanRound;
  stopCamera();
  scanner.classList.remove("linking", "gear");
  scanner.classList.toggle("fortarget", Boolean(target));
  pendingCode = codeHint = null;
  $("#scanresults").replaceChildren();
  $("#scancode").value = "";
  $("#scannote").textContent = "";
  if (!scanner.open) scanner.showModal();
  if (target) $("#scannote").textContent = _t("Scan de streepjescode van {0}.", target.title);
  if (await startCamera(round) && !target) $("#scannote").textContent = _t("Richt de camera op de streepjescode.");
}
// In het formulier zetten; pas met Opslaan staat hij vast.
function fillBarcode(code, others) {
  const other = others.find(x => x.id !== target?.id && x.barcode === code && tight(x.title) !== tight(form.title.value));
  if (other && !confirm(_t("Deze code hoort al bij {0}. Toch koppelen?", gameLabel(other)))) return false;
  const old = form.barcode.value;
  if (old && old !== code && !confirm(_t("Deze game heeft al een andere streepjescode. Vervangen?"))) return false;
  form.barcode.value = code;
  toast(_t("Barcode ingevuld. Tik op Opslaan."));
  return true;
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
  // Voor een invulveld (hardware): de code erin zetten en klaar; Opslaan legt hem vast.
  if (target?.field) {
    target.field.value = code;
    scanner.close();
    toast(_t("Barcode ingevuld. Tik op Opslaan."));
    return;
  }
  const round = ++scanRound;
  stopCamera();
  $("#scancode").value = code;
  const all = await api("/api/games?list=all");  // al je eigen games, los van de gekozen lijst
  if (round !== scanRound) return;
  // Je eigen games, plus wat je in de gekozen (gedeelde) lijst mag bewerken.
  const pool = new Map(games.concat(all).map(g => [g.id, g]));
  if (target) return fillBarcode(code, [...pool.values()]) ? scanner.close() : openScan();
  const known = [...pool.values()].filter(g => g.barcode === code);
  const gear = await hardwarePool();
  if (round !== scanRound) return;
  const owned = [...gear.values()].filter(h => h.barcode === code);
  lastCode = code;
  if (!known.length && !owned.length) {
    const wished = await wishFor(code);
    if (round !== scanRound) return;
    linkTo(code, pool);
    if (wished) $("#scannote").textContent = _t("☆ Staat op je wishlist: {0}. Heb je hem nu? Koppel hem hieronder.", [wished.title, wished.platform, wishText(wished)].filter(Boolean).join(" · "));
    return;
  }
  if (inSeries()) return next(_t("✓ Heb je al: ") + [...known.map(gameLabel), ...owned.map(h => h.name)].join(", "));
  $("#scannote").textContent = _t("✓ Deze heb je al:");
  const other = el("button", null, _t("Aan een andere game koppelen"));
  other.type = "button";
  other.onclick = () => linkTo(code, pool);
  box.replaceChildren(...known.map(g => resultRow(g, () => show(g))),
    ...owned.map(h => hardwareResult(h, () => showScanned(h))), againButton(), other);
}
/* ---------- hardware ---------- */
// Je eigen hardware, plus wat in de gekozen (gedeelde) lijst staat. Zonder verbinding: wat al geladen is.
async function hardwarePool() {
  const all = await api("/api/hardware?list=all").catch(() => []);
  return new Map(hardware.concat(all).map(h => [h.id, h]));
}
function hardwareResult(h, onclick) {
  const row = el("button", "duprow");
  row.type = "button";
  row.append(el("span", "name", h.name), el("span", "sub", [_t(h.kind), h.platform, h.color].filter(Boolean).join(" · ")));
  row.onclick = run(onclick);
  return row;
}
async function showScanned(h) {
  scanner.close();
  if (listChoices("hardware").some(([value]) => +value === h.list_id)) pickList("hardware", h.list_id);
  rememberHwHome("items");
  showTab("hw");
  await loadHardware();
  viewHardware(hardware.find(x => x.id === h.id) || h);
}
async function pickHardware(h) {
  const code = pendingCode;
  if (h.barcode && h.barcode !== code && !confirm(_t("Dit item heeft al een andere streepjescode. Vervangen?"))) return;
  await api("/api/hardware/" + h.id, "PUT", {...h, barcode: code});
  toast(_t("Streepjescode gekoppeld"));
  if (inSeries()) return next(_t("🔗 Gekoppeld: ") + h.name, true);
  await showScanned({...h, barcode: code});
}
// De code hoort niet bij een game maar bij een console, controller of accessoire.
function hardwareButton() {
  const button = el("button", null, _t("🎮 Het is hardware"));
  button.type = "button";
  button.onclick = run(async () => {
    const code = pendingCode, round = scanRound;
    const items = [...(await hardwarePool()).values()].filter(h => h.can_edit).sort((a, b) => cmp(a.name, b.name));
    if (round !== scanRound) return;
    const search = el("input"), found = el("div"), add = el("button", "primary", _t("+ Nieuwe hardware met deze code"));
    search.type = "search";
    search.placeholder = _t("Naam van de hardware…");
    search.setAttribute("aria-label", _t("Naam van de hardware"));
    const fill = () => {
      const words = norm(search.value).split(/\s+/).filter(Boolean);
      const hits = items.filter(h => words.every(w => tight([h.name, h.platform, h.color, h.kind].join(" ")).includes(w)));
      found.replaceChildren(...hits.slice(0, 50).map(h => hardwareResult(h, () => pickHardware(h))));
      if (!hits.length) found.append(el("p", "note", _t("Niets gevonden.")));
    };
    search.oninput = fill;
    add.type = "button";
    add.onclick = () => {
      const name = codeHint?.name || "";
      scanner.close();
      rememberHwHome("items");
      showTab("hw");
      run(loadHardware)().then(() => {
        openHardware(null, {barcode: code, name});
        $("#hw-barcode").open = true;
      });
    };
    scanner.classList.add("gear");  // de foto van de voorkant zoekt alleen games
    $("#scannote").textContent = _t("Code {0}. Tik de hardware aan waar hij bij hoort.", code);
    $("#scanresults").replaceChildren(search, found, add, againButton());
    fill();
  });
  return button;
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
    if (!code) return;
    form.barcode.value = code;
    $("#barcodebox").open = true;
    if (!codeHint) return;
    form.title.value = codeHint.name;
    const option = [...form.platform.options].find(o => tight(o.value) === codeHint.platform);
    if (option) form.platform.value = option.value;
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
    title.value = typed || codeHint?.name || "";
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
          if (wishShown()) await showList();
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
  codeHint = null;
  scanner.classList.add("linking");  // de knoppen voor de streepjescode zijn nu niet meer nodig
  $("#scannote").textContent = _t("Code {0}. Bij welke game hoort hij? Typ een deel van de naam en tik de game aan, of maak een foto van de voorkant.", code);
  const [search, found] = nameSearch(pool);
  $("#scanresults").replaceChildren(search, found, addButton(), hardwareButton(), wishButton(), againButton());
  search.focus();
  lookupHint(code, pool, scanRound).catch(() => {});  // geen verbinding: dan zonder voorstel
}
// Games uit je collectie die bij de gevonden naam passen.
function hintMatches(pool, found) {
  const wanted = tight(found.name), words = new Set(norm(found.name).split(/[^\p{L}\p{N}]+/u));
  const all = [...pool.values()];
  let hits = all.filter(g => tight(g.title) === wanted);
  if (!hits.length) {  // productnaam met extra woorden: de langste titel die erin past
    hits = all.filter(g => norm(g.title).split(/[^\p{L}\p{N}]+/u).filter(Boolean).every(w => words.has(w)));
    const longest = Math.max(0, ...hits.map(g => tight(g.title).length));
    hits = hits.filter(g => tight(g.title).length === longest);
  }
  const same = hits.filter(g => tight(g.platform) === found.platform);
  return (same.length ? same : hits).slice(0, 10);
}
async function lookupHint(code, pool, round) {
  const found = await api("/api/barcode/lookup?code=" + code);
  if (round !== scanRound || pendingCode !== code || !$("#scanresults input[type=search]")) return;
  if (found.error) toast(found.error);
  if (!found.name) return;
  codeHint = found;
  const hits = hintMatches(pool, found);
  $("#scannote").textContent = hits.length
    ? _t("Volgens {0} is dit: {1}. Tik de game aan om te koppelen.", found.source, found.name)
    : _t("Volgens {0} is dit: {1}. Niet gevonden in je collectie.", found.source, found.name);
  $("#scanresults").prepend(...hits.map(g => coverRow(g)));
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
  try { code = (await api("/api/barcode", "POST", await shrink(file, 2400))).code; }
  finally { if (round === scanRound) $("#scannote").textContent = ""; }
  if (round !== scanRound) return;
  if (code) await lookUp(code);
  else $("#scannote").textContent = _t("Geen streepjescode herkend. Houd de code recht, scherp en goed verlicht, of typ het nummer.");
});
$("#scanform").onsubmit = run(async e => { e.preventDefault(); await lookUp($("#scancode").value); });
// Zonder doosje: codes op naam zoeken; de gebruiker kiest de juiste uitgave.
// Toont de gevonden codes in box; pick krijgt de gekozen code en zegt of hij is ingevuld.
async function findCodes(button, box, url, {current: still, pick, none}) {
  button.disabled = true;
  box.replaceChildren(el("p", "note", _t("Zoeken…")));
  try {
    const {results, error} = await api(url);
    if (!still()) return;
    const rows = results.map(found => {
      const row = el("button", "duprow");
      row.type = "button";
      row.append(el("span", "name", found.code), el("span", "sub", found.name));
      row.onclick = () => { if (pick(found.code)) box.replaceChildren(); };
      return row;
    });
    const note = error || (rows.length ? _t("Controleer of de uitgave klopt: er kunnen Amerikaanse codes tussen staan. Tik de juiste aan.") : none);
    box.replaceChildren(el("p", "note", note), ...rows);
  } catch (error) {
    box.replaceChildren();
    throw error;
  } finally { button.disabled = false; }
}
$("#formfind").onclick = run(async e => {
  const g = current;
  await findCodes(e.currentTarget, $("#barcodehits"), `/api/games/${g.id}/barcode/search`, {
    current: () => current?.id === g.id,
    pick: code => fillBarcode(code, games),
    none: _t("Geen code gevonden. Scan het doosje om hem toe te voegen.")});
});
$("#formscan").onclick = run(() => scanFor({id: current?.id, title: form.title.value || _t("deze game")}));
const scanInto = (field, title) => scanFor({field, title});
async function scanFor(aim) {
  target = aim;
  $("#scanseries").checked = false;
  scanned = [];
  lastCode = scanShot = null;
  showLog();
  await openScan();
}
$("#scanbutton").onclick = run(async () => {
  target = null;
  scanned = [];
  lastCode = scanShot = null;
  showLog();
  await openScan();
});
$("#hwscanbutton").onclick = () => $("#scanbutton").click();
scanner.addEventListener("close", () => { if (!scanner.open) { scanRound++; target = null; stopCamera(); } });
document.addEventListener("visibilitychange", () => { if (document.hidden) stopCamera(); });
