"use strict";

$("#langpick").onchange = async e => {
  try {
    await api("/api/preferences/language", "PUT", {lang: e.target.value});
    location.reload();
  } catch (error) { toast(error.message); }
};
// Instellingen: cover art, gebruikers, import en wachtwoord.
let igdbReady = false, coverTimer = null, coverRunning = false;
async function coverStatus() {
  clearTimeout(coverTimer);
  const s = await api("/api/covers/status");
  igdbReady = s.configured;
  $("#fetchcovers").hidden = !s.configured || s.running;
  $("#stopcovers").hidden = !s.running;
  const missing = games.filter(g => !g.cover).length;
  $("#coverstatus").textContent = !s.configured
    ? _t("Automatisch ophalen staat uit: vul IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container.")
    : s.running ? _t("Bezig: {0} van {1} bekeken, {2} covers gevonden. Je kunt dit venster sluiten.", s.done, s.total, s.found)
    : s.error ? s.error
    : s.done ? _t("Klaar: {0} covers gevonden. Nog zonder cover: {1}. Die kies je via de game zelf.", s.found, missing)
    : _t("Nog zonder cover: {0}.", missing);
  if (s.running) coverTimer = setTimeout(run(coverStatus), 3000);
  if (coverRunning && !s.running) await load();
  coverRunning = s.running;
}
$("#fetchcovers").onclick = run(async () => { await api("/api/covers/fetch", "POST"); coverRunning = true; await coverStatus(); });
$("#stopcovers").onclick = run(async () => { await api("/api/covers/stop", "POST"); await coverStatus(); });

async function findCover() {
  const game = current, box = $("#coverresults");
  box.replaceChildren(el("p", "note", _t("Zoeken…")));
  let results;
  try { results = await api(`/api/games/${game.id}/cover/search?q=${encodeURIComponent($("#coverq").value)}`); }
  catch (e) { box.replaceChildren(el("p", "note", e.message)); return; }
  if (current !== game) return;
  box.replaceChildren(...results.map(r => {
    const b = el("button", "choice"), img = el("img");
    b.type = "button";
    img.src = `https://images.igdb.com/igdb/image/upload/t_cover_small/${r.image}.jpg`;
    img.alt = "";
    b.append(img, el("span", null, r.name + (r.year ? ` (${r.year})` : "")));
    b.onclick = run(async () => {
      await api(`/api/games/${game.id}/cover/igdb`, "POST", {image: r.image});
      game.cover = Date.now();
      box.replaceChildren();
      showCover(); redraw(); toast(_t("Cover opgeslagen"));
    });
    return b;
  }));
  if (!results.length) box.append(el("p", "note", _t("Niets gevonden. Probeer een andere zoekterm.")));
}
$("#coverfind").onclick = run(findCover);
$("#coverq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(findCover)(); } };

/* ---------- beheer ---------- */
async function loadUsers() {
  if (document.body.dataset.admin !== "1") return;
  const users = await api("/api/users");
  $("#users").replaceChildren(...users.map(u => {
    const li = el("li", null, u.username + (u.is_admin ? _t(" (beheerder) ") : u.approved ? " " : _t(" · wacht op goedkeuring ")));
    if (!u.approved) {
      const ok = el("button", "primary", _t("Goedkeuren"));
      ok.type = "button";
      ok.onclick = run(async () => {
        await api(`/api/users/${u.id}/approve`, "POST");
        await loadUsers();
        toast(u.username + _t(" kan nu inloggen"));
      });
      li.append(ok);
    }
    const mail = el("input"), save = el("button", null, _t("Bewaar"));
    mail.type = "email";
    mail.value = u.email || "";
    mail.placeholder = _t("Google-adres");
    mail.setAttribute("aria-label", _t("Google-adres van ") + u.username);
    save.type = "button";
    save.onclick = run(async () => {
      await api(`/api/users/${u.id}/email`, "PUT", {email: mail.value});
      await loadUsers();
      toast(_t("Adres opgeslagen"));
    });
    const row = el("span", "searchrow");
    row.append(mail, save);
    li.append(row);
    if (!u.is_admin) {
      const b = el("button", "danger", _t("Verwijder"));
      b.onclick = run(async () => {
        if (!confirm(_t("{0} en alle games van deze gebruiker verwijderen?", u.username))) return;
        await api("/api/users/" + u.id, "DELETE");
        await loadUsers();
      });
      li.append(b);
    }
    return li;
  }));
  const waiting = users.filter(u => !u.approved).length;
  $(".settings-nav [data-page=users]").textContent = waiting ? _t("Gebruikers ({0})", waiting) : _t("Gebruikers");
  $("#menu").classList.toggle("waiting", waiting > 0);
}
async function loadStats() {
  if (document.body.dataset.admin !== "1") return;
  const s = await api("/api/stats");
  $("#stats").replaceChildren(...[[_t("Gebruikers"), s.users], [_t("Wacht op goedkeuring"), s.waiting],
    [_t("Lijsten in totaal"), s.lists], [_t("Gameslijsten"), s.game_lists], [_t("Hardwarelijsten"), s.hardware_lists],
    [_t("Wishlists"), s.wishlists], [_t("Gedeelde lijsten"), s.shared], [_t("Games"), s.games],
    [_t("Stuks hardware"), s.hardware], [_t("Wensen"), s.wishes]].map(([label, value]) => {
    const tile = el("div", "tile");
    tile.append(el("span", "note", label), el("strong", null, value));
    return tile;
  }));
}
$("#menu").onclick = run(async () => { closeSection(); showTab("settings"); await loadLists(); await coverStatus(); await loadUsers(); });
$("#restoreform").onsubmit = run(async e => {
  e.preventDefault();
  const form = e.target, button = $("button", form), status = $("#restorestatus");
  if (!confirm(_t("Back-up terugzetten? Lijsten met dezelfde naam worden vervangen."))) return;
  button.disabled = true;
  status.textContent = _t("Bezig met terugzetten, laat dit scherm open…");
  try {
    const done = await api("/api/backup/restore", "POST", new FormData(form));
    status.textContent = _t("Teruggezet — games: {0}, hardware: {1}, wensen: {2}.", done.games, done.hardware, done.wishes);
    form.reset();
    await loadLists();
    await load();
  } catch (error) {
    status.textContent = "";
    throw error;
  } finally { button.disabled = false; }
});
async function loadAbout() {
  const a = await api("/api/about");
  const day = text => text ? new Date(text.replaceAll(".", "-")).toLocaleDateString(document.documentElement.lang) : "";
  const facts = [[_t("Geïnstalleerde versie"), a.version ? `${a.version} (${a.commit})` : _t("Onbekend (zelf gebouwd)")],
    [_t("Gebouwd op"), day(a.built)]].filter(([, value]) => value);
  $("#aboutfacts").replaceChildren(...facts.flatMap(([label, value]) => [el("dt", null, label), el("dd", null, value)]));
  $("#aboutupdate").textContent = a.newer === true ? _t("Er is een nieuwere versie. Werk bij in Unraid via Check for Updates → apply update.")
    : a.newer === false ? _t("Je hebt de nieuwste versie.") : "";
  $("#aboutlinks").replaceChildren(...[[_t("Project op GitHub"), ""], [_t("Wat is er veranderd"), "/commits/main"],
    [_t("Probleem of idee melden"), "/issues"]].map(([text, path]) => {
    const link = el("a", null, text);
    link.href = a.repo + path;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  }));
}
if ($("#ebayform")) $("#ebayform").onsubmit = run(async e => {
  e.preventDefault();
  const button = $("button", e.target), out = $("#ebayresult");
  button.disabled = true;
  out.replaceChildren(el("p", "note", _t("Bezig…")));
  try {
    const found = await api("/api/ebay/test", "POST", {q: e.target.q.value});
    const line = found.error_text || (found.items.length
      ? _t("Het werkt. Aantal aanbiedingen: {0}. De eerste:", found.total)
      : _t("Het werkt, maar eBay geeft hiervoor geen aanbiedingen."));
    out.replaceChildren(el("p", null, line), ...(found.items || []).map(i =>
      el("p", "note", `${i.currency} ${i.price} — ${i.title}`)));
  } catch (error) {
    out.replaceChildren();
    throw error;
  } finally { button.disabled = false; }
});
function openSection(page) {
  const button = $(`.settings-nav [data-page=${page}]`);
  $$(".settings-nav button").forEach(b => b.toggleAttribute("aria-current", b === button));
  $$("[data-section]").forEach(n => n.hidden = n.dataset.section !== page);
  $("#settings").classList.add("open");
  $("#settingsback").hidden = false;
  if (page === "stats") run(loadStats)();
  if (page === "about") run(loadAbout)();
  scrollTo(0, 0);
}
function closeSection() {
  $("#settings").classList.remove("open");
  $("#settingsback").hidden = true;
}
$$(".settings-nav button").forEach(button => button.onclick = () => openSection(button.dataset.page));
$("#settingsback").onclick = closeSection;
$("#showcovers").onchange = run(async e => {
  const box = e.target;
  try { await api("/api/preferences", "PUT", {covers: box.checked}); }
  catch (error) { box.checked = showCovers; throw error; }
  showCovers = box.checked;
  render();
});
if ($("#signupmode")) $("#signupmode").onchange = run(async e => {
  await api("/api/settings/signup", "PUT", {mode: e.target.value});
  $("#signupwarn").hidden = e.target.value !== "open";
  toast(_t("Opgeslagen"));
});
$("#showbarcodes").onchange = run(async e => {
  const box = e.target;
  try { await api("/api/preferences", "PUT", {barcodes: box.checked}); }
  catch (error) { box.checked = showBarcodes; throw error; }
  showBarcodes = box.checked;
});
$("#showprices").onchange = run(async e => {
  const box = e.target;
  try { await api("/api/preferences", "PUT", {prices: box.checked}); }
  catch (error) { box.checked = showPrices; throw error; }
  showPrices = box.checked;
});
/* ---------- import ---------- */
let pending = null;  // bestand en controlegetal van de getoonde verschillen
async function doImport(data) {
  const r = await api("/api/import", "POST", data);
  const list = data.get("list_id");
  $("#importform").reset(); $("#diff").close();
  await loadLists();
  pickList("games", list);
  rememberHome("games");
  showTab("collection");
  await changeList();
  toast(_t("{0} toegevoegd, {1} bijgewerkt, {2} verwijderd", r.imported, r.updated, r.deleted)
    + (r.warnings.length ? _t(", {0} waarschuwing(en)", r.warnings.length) : ""));
  if (r.warnings.length) alert(r.warnings.join("\n"));
}
function diffSection(title, items, checked, key, describe) {
  if (!items.length) return [];
  const head = el("label", "check diffhead"), all = el("input"), list = el("div");
  all.type = "checkbox"; all.checked = checked;
  head.append(all, ` ${title} (${items.length})`);
  list.append(...items.map(item => {
    const row = el("label", "diffrow"), box = el("input"), text = el("span");
    box.type = "checkbox"; box.checked = checked; box.value = key(item);
    text.append(el("strong", null, item.title), el("span", "sub", " · " + [item.platform, item.edition].filter(Boolean).join(" · ")));
    for (const line of describe ? describe(item) : []) text.append(el("span", "change", line));
    row.append(box, text);
    return row;
  }));
  all.onchange = () => $$("input", list).forEach(b => b.checked = all.checked);
  list.onchange = () => all.checked = $$("input", list).every(b => b.checked);
  return [head, list];
}
function showDiff(d, file, list) {
  pending = {file, list, fingerprint: d.fingerprint};
  $("#diffsummary").textContent = _t("{0} games zijn gelijk. Vink aan wat je wilt doorvoeren.", d.same);
  $("#diffbody").replaceChildren(
    ...diffSection(_t("Gewijzigd"), d.changed, true, i => "c" + i.id,
      i => i.changes.map(c => `${c.field}: ${c.old || "(leeg)"} → ${c.new || "(leeg)"}`)),
    ...diffSection(_t("Nieuw in het bestand"), d.new, true, i => "n" + i.index),
    ...diffSection(_t("Alleen in Bananabox: aanvinken om te verwijderen"), d.removed, false, i => "r" + i.id));
  const nothing = !d.changed.length && !d.new.length && !d.removed.length;
  if (nothing) $("#diffsummary").textContent = _t("Geen verschillen: het bestand is gelijk aan \"{0}\".", d.list);
  $("#diffapply").hidden = nothing;
  $("#diff").showModal();
  $("#diff").scrollTop = 0;
}
$("#importform").onsubmit = run(async e => {
  e.preventDefault();
  const f = e.target, file = f.file.files[0], mode = f.mode.value;
  const data = new FormData(), list = $("#importlist").value;
  if (!+list) return toast(_t("Kies eerst een lijst."));
  data.append("file", file);
  data.append("list_id", list);
  const button = $("button", f);
  button.disabled = true;
  try {
    const d = await api("/api/import/preview", "POST", data);
    if (mode === "select" && d.current) return showDiff(d, file, list);
    if (mode === "wipe" && d.current && !confirm(_t("De {0} games in \"{1}\" en hun hoesfoto's worden gewist. Daarna worden {2} games geïmporteerd. Doorgaan?", d.current, d.list, d.total))) return;
    if (mode === "overwrite" && d.current && !confirm(_t("Lijst: {0}\nOverschreven: {1}\nToegevoegd: {2}\nNiet in het bestand, blijft bewaard: {3}\n\nDoorgaan?", d.list, d.changed.length, d.new.length, d.removed.length))) return;
    data.append("mode", mode === "select" ? "overwrite" : mode);
    await doImport(data);
  } finally { button.disabled = false; }
});
$("#diffapply").onclick = run(async () => {
  const selected = $$("#diffbody .diffrow input:checked").map(b => b.value);
  if (!selected.length) return toast(_t("Niets aangevinkt."));
  const removals = selected.filter(v => v[0] === "r").length;
  if (removals && !confirm(_t("{0} game(s) definitief verwijderen en de overige keuzes doorvoeren?", removals))) return;
  const data = new FormData();
  data.append("file", pending.file);
  data.append("list_id", pending.list);
  data.append("mode", "select");
  data.append("fingerprint", pending.fingerprint);
  data.append("selected", JSON.stringify(selected));
  $("#diffapply").disabled = true;
  try { await doImport(data); } finally { $("#diffapply").disabled = false; }
});
$("#hwimportform").onsubmit = run(async e => {
  e.preventDefault();
  const form = e.target, data = new FormData(form);
  if (form.exact.checked && !confirm(_t("Hardware in deze lijst die niet in het bestand staat wordt verwijderd. Doorgaan?"))) return;
  const r = await api("/api/hardware/import", "POST", data);
  form.reset();
  await loadLists();
  await loadHardware();
  toast(_t("{0} toegevoegd, {1} bijgewerkt, {2} verwijderd", r.imported, r.updated, r.deleted));
  if (r.warnings.length) alert(r.warnings.join("\n"));
});
$("#nameform").onsubmit = run(async e => {
  e.preventDefault();
  const input = e.target.username;
  const {username} = await api("/api/account/username", "PUT", {username: input.value});
  input.value = input.defaultValue = username;
  $(".profile strong").textContent = username;
  $(".profile .avatar").textContent = username.slice(0, 1).toUpperCase();
  toast(_t("Naam opgeslagen"));
});
if ($("#passwordform")) $("#passwordform").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/password", "PUT", Object.fromEntries(new FormData(e.target)));
  e.target.reset(); toast(_t("Wachtwoord gewijzigd"));
});
if ($("#userform")) $("#userform").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/users", "POST", Object.fromEntries(new FormData(e.target)));
  e.target.reset(); await loadUsers(); toast(_t("Gebruiker toegevoegd"));
});
