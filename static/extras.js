"use strict";
// Uitlenen, "wat zal ik spelen", series en waarde. Gebruikt de hulpfuncties uit app.js.
const euro = new Intl.NumberFormat("nl-NL", {style: "currency", currency: "EUR"});
const day = iso => iso ? new Date(iso + "T12:00").toLocaleDateString("nl-NL") : "";

/* ---------- wat zal ik spelen ---------- */
let suggestion = null;
function choose() {
  const platform = $("#playplatform").value, players = +$("#playplayers").value;
  const wanted = $("#playstarted").checked ? ["Not started", "Started"] : ["Not started"];
  let pool = games.filter(g => wanted.includes(g.completion || "Not started") && !g.loaned_to
    && (!platform || g.platform === platform) && (!players || g.players >= players));
  if (pool.length > 1) pool = pool.filter(g => g !== suggestion);
  suggestion = pool[Math.floor(Math.random() * pool.length)] || null;
  const box = el("div", "playpick");
  if (suggestion) {
    if (showCovers && suggestion.cover) {
      const img = el("img");
      img.src = `/api/games/${suggestion.id}/cover?v=${suggestion.cover}`;
      img.alt = "";
      box.append(img);
    }
    const text = el("div");
    text.append(el("strong", null, suggestion.title), el("span", "sub",
      [suggestion.platform, suggestion.edition, suggestion.location].filter(Boolean).join(" · ")));
    box.append(text);
  } else box.append(el("p", "note", "Geen game gevonden met deze keuze."));
  $("#playresult").replaceChildren(box);
  $("#playopen").hidden = !suggestion;
}
$("#playbutton").onclick = () => {
  const select = $("#playplatform"), old = select.value;
  select.replaceChildren(new Option("Alle platforms", ""), ...values("platform").map(p => new Option(p, p)));
  select.value = values("platform").includes(old) ? old : "";
  choose();
  $("#play").showModal();
};
$("#playagain").onclick = $("#playplatform").onchange = $("#playplayers").onchange = $("#playstarted").onchange = choose;
$("#playopen").onclick = () => { $("#play").close(); openEditor(suggestion); };

/* ---------- uitgeleend ---------- */
async function showLoans() {
  const rows = await api("/api/loans");
  $("#loanlist").replaceChildren(...rows.map(item => {
    const row = el("div", "loanrow"), text = el("span"), back = el("button", null, "Is terug");
    back.type = "button";
    text.append(el("strong", null, item.name), el("span", "sub",
      [item.platform, `aan ${item.loaned_to}`, item.date_loaned && `sinds ${day(item.date_loaned)}`]
        .filter(Boolean).join(" · ")));
    back.onclick = run(async () => {
      back.disabled = true;
      await api(`/api/loans/${item.type}/${item.id}/return`, "POST");
      await load();
      if (!$("#hw").hidden) await loadHardware();
      await showLoans();
      toast(`${item.name} is terug`);
    });
    row.append(text, back);
    return row;
  }));
  if (!rows.length) $("#loanlist").append(el("p", "note",
    "Niets uitgeleend. Vul bij een game of controller \"Uitgeleend aan\" in."));
  if (!$("#loans").open) $("#loans").showModal();
}
$("#loanbutton").onclick = run(showLoans);

/* ---------- series ---------- */
let seriesRequest = 0;
async function showSeries(id) {
  const request = ++seriesRequest;
  $("#seriesnote").textContent = "Laden…";
  $("#seriesresults").replaceChildren();
  const rows = await api("/api/series/" + id);
  if (request !== seriesRequest) return;
  const have = rows.filter(r => r.owned.length).length;
  $("#seriesnote").textContent = rows.length ? `Je hebt ${have} van ${rows.length} delen.` : "Geen delen gevonden.";
  const wishlist = myLists.find(l => l.kind === "wishlist" && l.role === "own");
  $("#seriesresults").replaceChildren(...rows.map(game => {
    const row = el("div", "seriesrow" + (game.owned.length ? " have" : "")), text = el("span");
    text.append(el("strong", null, game.name), el("span", "sub",
      [game.year, game.upcoming ? "nog niet uit" : null,
        game.owned.length ? "✓ " + game.owned.join(", ") : null].filter(Boolean).join(" · ")));
    row.append(text);
    if (!game.owned.length) {
      const add = el("button", null, game.wished ? "✓ Op wishlist" : "+ Wishlist");
      add.type = "button";
      add.disabled = game.wished;
      add.onclick = run(async () => {
        add.disabled = true;
        try { await api(`/api/lists/${wishlist.id}/items`, "POST", {title: game.name, kind: "Game"}); }
        catch (e) { add.disabled = false; throw e; }
        add.textContent = "✓ Op wishlist";
        await loadLists();
      });
      row.append(add);
    }
    return row;
  }));
}
async function searchSeries() {
  const request = ++seriesRequest;
  $("#seriesnote").textContent = "Zoeken…";
  $("#seriesresults").replaceChildren();
  $("#seriespickrow").hidden = true;
  let found;
  try { found = await api("/api/series?q=" + encodeURIComponent($("#seriesq").value)); }
  catch (e) { $("#seriesnote").textContent = e.message; return; }
  if (request !== seriesRequest) return;
  $("#seriespick").replaceChildren(...found.map(s => new Option(`${s.name} (${s.games})`, s.id)));
  $("#seriespickrow").hidden = found.length < 2;
  if (found.length) await showSeries(found[0].id);
  else $("#seriesnote").textContent = "Geen reeks gevonden. Probeer een andere naam, bijvoorbeeld in het Engels.";
}
$("#seriesbutton").onclick = () => {
  $("#seriesnames").replaceChildren(...values("series").map(v => new Option("", v)));
  const chosen = $("[data-filter=series]").value;
  if (chosen) $("#seriesq").value = chosen;
  $("#series").showModal();
  if (chosen) run(searchSeries)();
};
$("#seriesform").onsubmit = run(async e => { e.preventDefault(); await searchSeries(); });
$("#seriespick").onchange = run(e => showSeries(e.target.value));

/* ---------- waarde op het dashboard ---------- */
function totals(rows) {
  const sum = field => rows.reduce((n, r) => n + (r[field] ?? 0) * (r.quantity || 1), 0);
  const count = field => rows.filter(r => r[field] != null).length;
  return `Betaald ${euro.format(sum("price"))} (${count("price")} ingevuld) · waarde nu ${euro.format(sum("value"))} (${count("value")} ingevuld)`;
}
function worth() {
  const box = panel("Waarde", "Opgeteld van wat je zelf hebt ingevuld. Bij hardware telt de prijs per stuk.");
  const own = games.filter(g => g.can_edit), hw = el("p", null, "Hardware: laden…");
  box.append(el("p", null, "Games in deze weergave: " + totals(own)), hw);
  run(async () => {
    const rows = await api("/api/hardware?list=all");
    hw.textContent = "Al je hardware: " + totals(rows);
  })();
  return box;
}
