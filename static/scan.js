"use strict";
// Streepjescode scannen. Gebruikt de hulpfuncties uit app.js.
const scanner = $("#scan"), video = $("#scanvideo");
let stream = null, scanRound = 0;  // elke keer openen of sluiten maakt oudere acties ongeldig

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
    if (found) run(lookUp)(found.rawValue);
    else setTimeout(look, 250);
  };
  look();
  return true;
}
async function openScan() {
  const round = ++scanRound;
  stopCamera();
  scanner.classList.remove("linking");
  $("#scanresults").replaceChildren();
  $("#scancode").value = "";
  $("#scannote").textContent = "";
  if (!scanner.open) scanner.showModal();
  if (await startCamera(round)) $("#scannote").textContent = "Richt de camera op de streepjescode.";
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
  if (code.length < 6) { toast("Dit is geen volledige streepjescode."); return; }
  const round = ++scanRound;
  stopCamera();
  $("#scancode").value = code;
  const all = await api("/api/games?list=all");  // al je eigen games, los van de gekozen lijst
  if (round !== scanRound) return;
  // Je eigen games, plus wat je in de gekozen (gedeelde) lijst mag bewerken.
  const pool = new Map(games.concat(all).map(g => [g.id, g]));
  const known = [...pool.values()].filter(g => g.barcode === code);
  if (!known.length) return linkTo(code, pool);
  $("#scannote").textContent = "✓ Deze heb je al:";
  const other = el("button", null, "Aan een andere game koppelen");
  other.type = "button";
  other.onclick = () => linkTo(code, pool);
  box.replaceChildren(...known.map(g => resultRow(g, () => show(g))), againButton(), other);
}
// Typ een deel van de naam en tik de game aan waar de code bij hoort.
function linkTo(code, pool) {
  scanner.classList.add("linking");  // alleen nog het zoeken in beeld
  $("#scannote").textContent = `Code ${code}. Bij welke game hoort hij? Typ een deel van de naam en tik de game aan.`;
  const search = el("input"), found = el("div");
  search.type = "search";
  search.placeholder = "Naam van de game…";
  search.setAttribute("aria-label", "Naam van de game");
  search.autocomplete = "off";
  const mine = [...pool.values()].filter(g => g.can_edit && g.barcode !== code);
  search.oninput = () => {
    const words = norm(search.value).split(/\s+/).filter(Boolean);
    const matches = f => mine.filter(g => words.every(w => f(prepare(g), w)));
    let hits = words.length ? matches(exactly) : [];
    if (words.length && !hits.length) hits = matches(roughly);
    hits.sort((a, b) => cmp(a.title, b.title) || cmp(a.platform, b.platform));
    found.replaceChildren(...hits.slice(0, 50).map(g => resultRow(g, async () => {
      if (g.barcode && !confirm("Deze game heeft al een andere streepjescode. Vervangen?")) return;
      await api("/api/games/" + g.id, "PUT", {...g, barcode: code});
      await load();
      toast("Streepjescode gekoppeld");
      show(games.find(x => x.id === g.id) || {...g, barcode: code});
    })));
    if (hits.length > 50) found.append(el("p", "note", "Er zijn er meer. Typ iets preciezer."));
    if (words.length && !hits.length) found.append(el("p", "note", "Niet in je collectie."));
  };
  const add = el("button", "primary", "+ Nieuwe game met deze code");
  add.type = "button";
  add.onclick = () => {
    scanner.close();
    openEditor(null);
    form.barcode.value = code;
  };
  $("#scanresults").replaceChildren(search, found, add, againButton());
  search.focus();
}
function prepare(g) {
  if (!g.hay) {
    g.fuzzy = [g.title, g.series, g.edition, g.platform].map(tight).join(" ");
    g.hay = norm([g.title, g.series, g.edition, g.platform].join(" "));
    g.tight = g.fuzzy;
  }
  return g;
}
function againButton() {
  const b = el("button", null, "Nog een scannen");
  b.type = "button";
  b.onclick = run(openScan);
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
  $("#scannote").textContent = "Foto lezen…";
  let code = null;
  try { code = (await api("/api/barcode", "POST", await shrink(file, 1600))).code; }
  finally { if (round === scanRound) $("#scannote").textContent = ""; }
  if (round !== scanRound) return;
  if (code) await lookUp(code);
  else $("#scannote").textContent = "Geen streepjescode herkend. Houd de code recht, scherp en goed verlicht, of typ het nummer.";
});
$("#scanform").onsubmit = run(async e => { e.preventDefault(); await lookUp($("#scancode").value); });
$("#scanbutton").onclick = run(openScan);
scanner.addEventListener("close", () => { if (!scanner.open) { scanRound++; stopCamera(); } });
document.addEventListener("visibilitychange", () => { if (document.hidden) stopCamera(); });
