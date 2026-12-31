"use strict";
// Uitlenen, "wat zal ik spelen", series en waarde. Gebruikt de hulpfuncties uit app.js.
const euro = new Intl.NumberFormat(LOCALE, {style: "currency", currency: "EUR"});
const day = iso => iso ? new Date(iso + "T12:00").toLocaleDateString(LOCALE) : "";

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
  } else box.append(el("p", "note", _t("Geen game gevonden met deze keuze.")));
  $("#playresult").replaceChildren(box);
  $("#playopen").hidden = !suggestion;
}
$("#playbutton").onclick = () => {
  const select = $("#playplatform"), old = select.value;
  select.replaceChildren(new Option(_t("Alle platforms"), ""), ...values("platform").map(p => new Option(p, p)));
  select.value = values("platform").includes(old) ? old : "";
  choose();
  $("#play").showModal();
};
$("#playagain").onclick = $("#playplatform").onchange = $("#playplayers").onchange = $("#playstarted").onchange = choose;
$("#playopen").onclick = () => { $("#play").close(); openView(suggestion); };

/* ---------- uitgeleend ---------- */
async function showLoans() {
  const rows = await api("/api/loans");
  $("#loanlist").replaceChildren(...rows.map(item => {
    const row = el("div", "loanrow"), text = el("span"), back = el("button", null, _t("Is terug"));
    back.type = "button";
    text.append(el("strong", null, item.name), el("span", "sub",
      [item.platform, _t("aan {0}", item.loaned_to), item.date_loaned && _t("sinds {0}", day(item.date_loaned))]
        .filter(Boolean).join(" · ")));
    back.onclick = run(async () => {
      back.disabled = true;
      await api(`/api/loans/${item.type}/${item.id}/return`, "POST");
      await load();
      if (!$("#hw").hidden) await loadHardware();
      await showLoans();
      toast(_t("{0} is terug", item.name));
    });
    row.append(text, back);
    return row;
  }));
  if (!rows.length) $("#loanlist").append(el("p", "note",
    _t("Niets uitgeleend. Vul bij een game of controller \"Uitgeleend aan\" in.")));
  if (!$("#loans").open) $("#loans").showModal();
}
$("#loanbutton").onclick = run(showLoans);

/* ---------- series ---------- */
let seriesRequest = 0;
async function showSeries(id) {
  const request = ++seriesRequest;
  $("#seriesnote").textContent = _t("Laden…");
  $("#seriesresults").replaceChildren();
  const rows = await api("/api/series/" + id);
  if (request !== seriesRequest) return;
  const have = rows.filter(r => r.owned.length).length;
  $("#seriesnote").textContent = rows.length ? _t("Je hebt {0} van {1} delen.", have, rows.length) : _t("Geen delen gevonden.");
  const wishlist = myLists.find(l => l.kind === "wishlist" && l.role === "own");
  $("#seriesresults").replaceChildren(...rows.map(game => {
    const row = el("div", "seriesrow" + (game.owned.length ? " have" : "")), text = el("span");
    text.append(el("strong", null, game.name), el("span", "sub",
      [game.year, game.upcoming ? _t("nog niet uit") : null,
        game.owned.length ? "✓ " + game.owned.join(", ") : null].filter(Boolean).join(" · ")));
    row.append(text);
    if (!game.owned.length) {
      const add = el("button", null, game.wished ? _t("✓ Op wishlist") : _t("+ Wishlist"));
      add.type = "button";
      add.disabled = game.wished;
      add.onclick = run(async () => {
        add.disabled = true;
        try { await api(`/api/lists/${wishlist.id}/items`, "POST", {title: game.name, kind: "Game"}); }
        catch (e) { add.disabled = false; throw e; }
        add.textContent = _t("✓ Op wishlist");
        await loadLists();
      });
      row.append(add);
    }
    return row;
  }));
}
async function searchSeries() {
  const request = ++seriesRequest;
  $("#seriesnote").textContent = _t("Zoeken…");
  $("#seriesresults").replaceChildren();
  $("#seriespickrow").hidden = true;
  let found;
  try { found = await api("/api/series?q=" + encodeURIComponent($("#seriesq").value)); }
  catch (e) { $("#seriesnote").textContent = e.message; return; }
  if (request !== seriesRequest) return;
  $("#seriespick").replaceChildren(...found.map(s => new Option(`${s.name} (${s.games})`, s.id)));
  $("#seriespickrow").hidden = found.length < 2;
  if (found.length) await showSeries(found[0].id);
  else $("#seriesnote").textContent = _t("Geen reeks gevonden. Probeer een andere naam, bijvoorbeeld in het Engels.");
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
  return _t("Betaald {0} ({1} ingevuld) · waarde nu {2} ({3} ingevuld)", euro.format(sum("price")), count("price"), euro.format(sum("value")), count("value"));
}
function worth() {
  const box = panel(_t("Waarde"), _t("Opgeteld van wat je zelf hebt ingevuld. Bij hardware telt de prijs per stuk."));
  const own = games.filter(g => g.can_edit), hw = el("p", null, _t("Hardware: laden…"));
  box.append(el("p", null, _t("Games in deze weergave: ") + totals(own)), hw);
  const platforms = new Map();
  for (const g of own) {
    const p = platforms.get(g.platform) || {sum: 0, filled: 0, total: 0};
    p.total++;
    if (g.value != null) { p.sum += g.value; p.filled++; }
    platforms.set(g.platform, p);
  }
  const rows = [...platforms].filter(([, p]) => p.filled).sort((a, b) => b[1].sum - a[1].sum || cmp(a[0], b[0]));
  if (rows.length) box.append(el("h4", null, _t("Waarde per platform")));
  for (const [name, p] of rows) {
    const row = el("button", "barrow money"), track = el("span", "track"), fill = el("span", "fill");
    fill.style.width = (rows[0][1].sum ? p.sum / rows[0][1].sum * 100 : 0) + "%";
    track.append(fill);
    row.type = "button";
    row.title = _t("{0}: {1}, {2} van {3} games ingevuld", name, euro.format(p.sum), p.filled, p.total);
    const amount = el("span", "num", euro.format(p.sum));
    amount.append(el("small", null, _t("{0} van {1}", p.filled, p.total)));
    row.append(el("span", "name", name), track, amount);
    row.onclick = () => drill("platform", name);
    box.append(row);
  }
  run(async () => {
    const rows = await api("/api/hardware?list=all");
    hw.textContent = _t("Al je hardware: ") + totals(rows);
    if (rows.some(h => h.price != null || h.value != null)) box.hidden = false;
  })();
  box.hidden = !own.some(g => g.price != null || g.value != null);
  return box;
}
