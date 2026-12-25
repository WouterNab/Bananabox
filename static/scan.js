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
  const known = new Map(games.concat(all).filter(g => g.barcode === code).map(g => [g.id, g]));
  if (known.size) {
    $("#scannote").textContent = "✓ Deze heb je al:";
    box.replaceChildren(...[...known.values()].map(g => resultRow(g, () => show(g))), againButton());
    return;
  }
  $("#scannote").textContent = "Deze code is nog niet bekend. Heb je de game al? Zoek hem en tik erop om de code te koppelen.";
  const search = el("input"), found = el("div");
  search.type = "search";
  search.placeholder = "Zoek in je games…";
  search.setAttribute("aria-label", "Zoek in je games");
  search.oninput = () => {
    const words = norm(search.value).split(/\s+/).filter(Boolean);
    const matches = f => all.filter(g => words.every(w => f(prepare(g), w)));
    let hits = words.length ? matches(exactly) : [];
    if (words.length && !hits.length) hits = matches(roughly);
    found.replaceChildren(...hits.slice(0, 20).map(g => resultRow(g, async () => {
      if (g.barcode && !confirm("Deze game heeft al een andere streepjescode. Vervangen?")) return;
      await api("/api/games/" + g.id, "PUT", {...g, barcode: code});
      await load();
      toast("Streepjescode gekoppeld");
      show(games.find(x => x.id === g.id) || {...g, barcode: code});
    })));
    if (words.length && !hits.length) found.append(el("p", "note", "Niet in je collectie."));
  };
  const add = el("button", "primary", "+ Nieuwe game met deze code");
  add.type = "button";
  add.onclick = () => {
    scanner.close();
    openEditor(null);
    form.barcode.value = code;
  };
  box.replaceChildren(search, found, add, againButton());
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
