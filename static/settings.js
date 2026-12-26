"use strict";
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
    ? "Automatisch ophalen staat uit: vul IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container."
    : s.running ? `Bezig: ${s.done} van ${s.total} bekeken, ${s.found} covers gevonden. Je kunt dit venster sluiten.`
    : s.error ? s.error
    : s.done ? `Klaar: ${s.found} covers gevonden. Nog zonder cover: ${missing}. Die kies je via de game zelf.`
    : `Nog zonder cover: ${missing}.`;
  if (s.running) coverTimer = setTimeout(run(coverStatus), 3000);
  if (coverRunning && !s.running) await load();
  coverRunning = s.running;
}
$("#fetchcovers").onclick = run(async () => { await api("/api/covers/fetch", "POST"); coverRunning = true; await coverStatus(); });
$("#stopcovers").onclick = run(async () => { await api("/api/covers/stop", "POST"); await coverStatus(); });

async function findCover() {
  const game = current, box = $("#coverresults");
  box.replaceChildren(el("p", "note", "Zoeken…"));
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
      showCover(); redraw(); toast("Cover opgeslagen");
    });
    return b;
  }));
  if (!results.length) box.append(el("p", "note", "Niets gevonden. Probeer een andere zoekterm."));
}
$("#coverfind").onclick = run(findCover);
$("#coverq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(findCover)(); } };

/* ---------- beheer ---------- */
async function loadUsers() {
  if (document.body.dataset.admin !== "1") return;
  const users = await api("/api/users");
  $("#users").replaceChildren(...users.map(u => {
    const li = el("li", null, u.username + (u.is_admin ? " (beheerder) " : u.approved ? " " : " · wacht op goedkeuring "));
    if (!u.approved) {
      const ok = el("button", "primary", "Goedkeuren");
      ok.type = "button";
      ok.onclick = run(async () => {
        await api(`/api/users/${u.id}/approve`, "POST");
        await loadUsers();
        toast(u.username + " kan nu inloggen");
      });
      li.append(ok);
    }
    const mail = el("input"), save = el("button", null, "Bewaar");
    mail.type = "email";
    mail.value = u.email || "";
    mail.placeholder = "Google-adres";
    mail.setAttribute("aria-label", "Google-adres van " + u.username);
    save.type = "button";
    save.onclick = run(async () => {
      await api(`/api/users/${u.id}/email`, "PUT", {email: mail.value});
      await loadUsers();
      toast("Adres opgeslagen");
    });
    const row = el("span", "searchrow");
    row.append(mail, save);
    li.append(row);
    if (!u.is_admin) {
      const b = el("button", "danger", "Verwijder");
      b.onclick = run(async () => {
        if (!confirm(`${u.username} en alle games van deze gebruiker verwijderen?`)) return;
        await api("/api/users/" + u.id, "DELETE");
        await loadUsers();
      });
      li.append(b);
    }
    return li;
  }));
  const waiting = users.filter(u => !u.approved).length;
  $(".settings-nav [data-page=users]").textContent = waiting ? `Gebruikers (${waiting})` : "Gebruikers";
  $("#menu").classList.toggle("waiting", waiting > 0);
}
async function loadStats() {
  if (document.body.dataset.admin !== "1") return;
  const s = await api("/api/stats");
  $("#stats").replaceChildren(...[["Gebruikers", s.users], ["Wacht op goedkeuring", s.waiting],
    ["Lijsten in totaal", s.lists], ["Gameslijsten", s.game_lists], ["Hardwarelijsten", s.hardware_lists],
    ["Wishlists", s.wishlists], ["Gedeelde lijsten", s.shared], ["Games", s.games],
    ["Stuks hardware", s.hardware], ["Wensen", s.wishes]].map(([label, value]) => {
    const tile = el("div", "tile");
    tile.append(el("span", "note", label), el("strong", null, value));
    return tile;
  }));
}
$("#menu").onclick = run(async () => { closeSection(); showTab("settings"); await loadLists(); await coverStatus(); await loadUsers(); });
function openSection(page) {
  const button = $(`.settings-nav [data-page=${page}]`);
  $$(".settings-nav button").forEach(b => b.toggleAttribute("aria-current", b === button));
  $$("[data-section]").forEach(n => n.hidden = n.dataset.section !== page);
  $("#settings").classList.add("open");
  $("#settingsback").hidden = false;
  if (page === "stats") run(loadStats)();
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
  toast("Opgeslagen");
});
$("#editlock").onchange = run(async e => {
  const box = e.target;
  try { await api("/api/preferences", "PUT", {edit_lock: box.checked}); }
  catch (error) { box.checked = editLock; throw error; }
  editLock = box.checked;
});
/* ---------- import ---------- */
let pending = null;  // bestand en controlegetal van de getoonde verschillen
async function doImport(data) {
  const r = await api("/api/import", "POST", data);
  const list = data.get("list_id");
  $("#importform").reset(); $("#diff").close();
  await loadLists();
  $("#listpick").value = list;
  showTab("collection");
  await changeList();
  toast(`${r.imported} toegevoegd, ${r.updated} bijgewerkt, ${r.deleted} verwijderd`
    + (r.warnings.length ? `, ${r.warnings.length} waarschuwing(en)` : ""));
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
  $("#diffsummary").textContent = `${d.same} games zijn gelijk. Vink aan wat je wilt doorvoeren.`;
  $("#diffbody").replaceChildren(
    ...diffSection("Gewijzigd", d.changed, true, i => "c" + i.id,
      i => i.changes.map(c => `${c.field}: ${c.old || "(leeg)"} → ${c.new || "(leeg)"}`)),
    ...diffSection("Nieuw in het bestand", d.new, true, i => "n" + i.index),
    ...diffSection("Alleen in Bananabox: aanvinken om te verwijderen", d.removed, false, i => "r" + i.id));
  const nothing = !d.changed.length && !d.new.length && !d.removed.length;
  if (nothing) $("#diffsummary").textContent = `Geen verschillen: het bestand is gelijk aan "${d.list}".`;
  $("#diffapply").hidden = nothing;
  $("#diff").showModal();
  $("#diff").scrollTop = 0;
}
$("#importform").onsubmit = run(async e => {
  e.preventDefault();
  const f = e.target, file = f.file.files[0], mode = f.mode.value;
  const data = new FormData(), list = $("#importlist").value;
  if (!+list) return toast("Kies eerst een lijst.");
  data.append("file", file);
  data.append("list_id", list);
  const button = $("button", f);
  button.disabled = true;
  try {
    const d = await api("/api/import/preview", "POST", data);
    if (mode === "select" && d.current) return showDiff(d, file, list);
    if (mode === "wipe" && d.current && !confirm(`De ${d.current} games in "${d.list}" en hun hoesfoto's worden gewist. Daarna worden ${d.total} games geïmporteerd. Doorgaan?`)) return;
    if (mode === "overwrite" && d.current && !confirm(`Lijst: ${d.list}\nOverschreven: ${d.changed.length}\nToegevoegd: ${d.new.length}\nNiet in het bestand, blijft bewaard: ${d.removed.length}\n\nDoorgaan?`)) return;
    data.append("mode", mode === "select" ? "overwrite" : mode);
    await doImport(data);
  } finally { button.disabled = false; }
});
$("#diffapply").onclick = run(async () => {
  const selected = $$("#diffbody .diffrow input:checked").map(b => b.value);
  if (!selected.length) return toast("Niets aangevinkt.");
  const removals = selected.filter(v => v[0] === "r").length;
  if (removals && !confirm(`${removals} game(s) definitief verwijderen en de overige keuzes doorvoeren?`)) return;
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
  if (form.exact.checked && !confirm("Hardware in deze lijst die niet in het bestand staat wordt verwijderd. Doorgaan?")) return;
  const r = await api("/api/hardware/import", "POST", data);
  form.reset();
  await loadLists();
  await loadHardware();
  toast(`${r.imported} toegevoegd, ${r.updated} bijgewerkt, ${r.deleted} verwijderd`);
  if (r.warnings.length) alert(r.warnings.join("\n"));
});
if ($("#passwordform")) $("#passwordform").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/password", "PUT", Object.fromEntries(new FormData(e.target)));
  e.target.reset(); toast("Wachtwoord gewijzigd");
});
if ($("#userform")) $("#userform").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/users", "POST", Object.fromEntries(new FormData(e.target)));
  e.target.reset(); await loadUsers(); toast("Gebruiker toegevoegd");
});
