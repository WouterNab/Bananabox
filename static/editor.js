"use strict";
// Een game toevoegen en bewerken.
const editor = $("#editor"), form = $("#gameform");
FEATURES.forEach(f => {
  const label = el("label", "check"), box = el("input");
  box.type = "checkbox"; box.name = "features"; box.value = f;
  label.append(box, " " + f);
  $("#checks").append(label);
});
function showCover() {
  const img = $("#coverimg");
  img.hidden = $("#coverdel").hidden = !current?.cover;
  if (current?.cover) img.src = `/api/games/${current.id}/cover?v=${current.cover}`;
}
const COMMON_PLATFORMS = ["NES", "SNES", "N64", "Gamecube", "WII", "WII U", "Switch", "Switch 2", "GB", "GBC",
  "GBA", "DS", "3DS", "PS1", "PS2", "PS3", "PS4", "PS5", "PSP", "PS VITA", "XBOX", "XBOX 360", "XBOX ONE",
  "XBOX Series", "Sega MS", "Sega MD", "Sega Saturn", "Sega DC", "Atari 2600", "Evercade", "PC"];
const NEW_PLATFORM = "__nieuw__";
function fillPlatforms(selected, select = form.platform) {
  const own = values("platform");
  const known = new Set(own.map(p => p.toLowerCase()));
  const all = [...own, ...COMMON_PLATFORMS.filter(p => !known.has(p.toLowerCase()))].sort(cmp);
  if (selected && !all.includes(selected)) all.push(selected);
  select.replaceChildren(new Option(_t("Kies een platform"), ""), ...all.map(p => new Option(p, p)),
    new Option(_t("Ander platform…"), NEW_PLATFORM));
  select.value = selected || "";
}
function setLocked(locked) {
  $("#lock").disabled = $("#save").disabled = $("#delete").disabled = locked;
}
// Keuzelijst met de lijst waarin iets thuishoort; alleen de eigenaar kan verplaatsen.
// Iets nieuws kan in elke lijst die je mag bewerken.
function fillHome(select, kind, listId, own, isNew) {
  const home = myLists.find(l => l.id === listId);
  const options = isNew ? myLists.filter(l => l.kind === kind && l.role !== "read")
    : own ? ownLists(kind) : [home].filter(Boolean);
  select.replaceChildren(...options.map(l => new Option(listName(l), l.id)));
  if (!own && !isNew && !home) select.add(new Option(_t("Lijst van iemand anders"), listId));
  select.value = listId;
  select.disabled = !own && !isNew;
}
// De lijst voor iets nieuws: de gekozen lijst, of je eerste eigen lijst.
function newTarget(picker, kind) {
  return +$(picker).value || ownLists(kind)[0]?.id;
}
function openEditor(g) {
  current = g;
  form.reset();
  const mayEdit = !g || g.can_edit;
  $("#formtitle").textContent = !g ? _t("Game toevoegen") : mayEdit ? _t("Game bewerken") : g.title;
  $("#coverbox").hidden = !g || (!mayEdit && !g.cover);
  $("#delete").hidden = !g || !mayEdit;
  $("#save").hidden = !mayEdit;
  $("#readonly").hidden = mayEdit;
  $("#coverfile").hidden = !mayEdit;
  const lists = ["edition", "series", "genre", "location", "language", "region"]
    .map(f => [f, values(f)]);
  lists.push(["cond", ["Like new", "Very good", "Good", "Acceptable", "Unacceptable", "Missing", "Not available"]]);
  $("#lists").replaceChildren(...lists.map(([id, vals]) => {
    const list = el("datalist");
    list.id = "l-" + id;
    list.append(...vals.map(v => new Option("", v)));
    return list;
  }));
  fillPlatforms(g ? g.platform : $("[data-filter=platform]").value);
  const statuses = [...new Set([...Object.keys(STATUS), ...values("completion")])];
  form.completion.replaceChildren(new Option("-", ""), ...statuses.map(v => new Option(STATUS[v] || v, v)));
  const target = g ? g.list_id : newTarget("#listpick", "games");
  fillHome(form.list_id, "games", target, g?.own, !g);
  if (g) {
    for (const input of form.elements)
      if (input.name && input.type !== "checkbox") input.value = g[input.name] ?? "";
    $$("[name=features]", form).forEach(c => c.checked = g.features.includes(c.value));
    form.playing.checked = g.playing;
  } else {
    form.completion.value = "Not started";
    form.date_added.value = new Date().toLocaleDateString("sv");
  }
  setLocked(!mayEdit);
  $("#formscan").hidden = !mayEdit;
  $("#formfind").hidden = !mayEdit || !g;  // zoeken gaat op de opgeslagen titel
  $("#barcodehits").replaceChildren();
  showCover();
  $("#coverdel").hidden ||= !mayEdit;
  run(editorLists)(g);
  $("#coverresults").replaceChildren();
  $("#coverq").value = g ? g.title : "";
  $("#coversearch").hidden = !igdbReady || !mayEdit;
  resetMatch(g);
  $$("details", form).forEach(d => d.open = false);  // altijd rustig beginnen
  editor.showModal();
  editor.scrollTop = 0;
}
function newPlatform(e) {
  const select = e.target;
  if (select.value !== NEW_PLATFORM) return;
  const name = (prompt(_t("Naam van het platform:")) || "").trim();
  if (name) select.add(new Option(name, name));
  select.value = name;
}
form.platform.onchange = newPlatform;
// Een veld dat niet klopt in een dichte groep: openklappen, anders ziet niemand waarom opslaan niet lukt.
form.addEventListener("invalid", e => e.target.closest("details")?.setAttribute("open", ""), true);
form.onsubmit = run(async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  data.features = $$("[name=features]:checked", form).map(c => c.value);
  if (!current) {
    const label = `${data.title} (${data.platform})`;
    if (!await createOrQueue("/api/games", data, label)) return editor.close();
  } else {
    try {
      await api("/api/games/" + current.id, "PUT", data);
      keep(queued().filter(i => i.gameId !== current.id));
    } catch (e) {
      if (!e.offline) throw e;
      return saveOffline(data);
    }
  }
  // Nieuw in of verplaatst naar een andere lijst dan je bekijkt: ga daar dan heen.
  const moved = data.list_id && (!current || +data.list_id !== current.list_id);
  if (moved && +$("#listpick").value && $("#listpick").value !== data.list_id) {
    $("#listpick").value = data.list_id;
    await changeList();
  }
  editor.close();
  await load();
  await loadLists();
  toast(_t("Opgeslagen"));
});
// Zonder verbinding: alleen de velden die je onderweg aanpast, en alleen wat echt veranderde.
function saveOffline(data) {
  data.playing = form.playing.checked;
  data.features = data.features.join(",");
  const before = {...current, features: current.features.join(",")};
  const changed = [...form.elements].map(input => input.name)
    .filter((name, i, all) => name && all.indexOf(name) === i && name in data && !same(name, data[name], before[name]));
  if (changed.some(name => !(name in OFFLINE_FIELDS)))
    return toast(_t("Offline kun je alleen status, locatie, uitlenen, sterren en opmerking aanpassen."));
  if (changed.length) {
    if (changed.includes("loaned_to") && data.loaned_to && !data.date_loaned) {
      data.date_loaned = new Date().toLocaleDateString("sv");
      if (!changed.includes("date_loaned")) changed.push("date_loaned");
    }
    queueEdit(current, Object.fromEntries(changed.map(name => [name, data[name]])));
    redraw();
    renderPlaying();
  }
  editor.close();
}
$("#delete").onclick = run(async () => {
  const extra = current.own ? _t("\nOok van andere lijsten waarop deze game staat.") : "";
  if (!confirm(_t("\"{0}\" ({1}) definitief verwijderen?{2}", current.title, current.platform, extra))) return;
  await api("/api/games/" + current.id, "DELETE");
  editor.close();
  await load();
});
async function shrink(file, size = 700) {
  const bitmap = await createImageBitmap(file).catch(() => { throw new Error(_t("Dit beeldformaat wordt niet ondersteund.")); });
  const scale = Math.min(1, size / Math.max(bitmap.width, bitmap.height));
  const canvas = el("canvas");
  canvas.width = Math.round(bitmap.width * scale); canvas.height = Math.round(bitmap.height * scale);
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff";  // doorzichtige delen niet zwart maken
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise(done => canvas.toBlob(done, "image/jpeg", 0.85));
}
$("#coverfile").onchange = run(async e => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";  // dezelfde foto opnieuw kiezen na annuleren
  const blob = await crop(file, 0.04);
  if (!blob) return;
  await api(`/api/games/${current.id}/cover`, "PUT", blob);
  current.cover = Date.now();
  showCover(); redraw(); toast(_t("Foto opgeslagen"));
});
$("#coverdel").onclick = run(async () => {
  await api(`/api/games/${current.id}/cover`, "DELETE");
  current.cover = null;
  showCover(); redraw();
});

/* ---------- dashboard ---------- */
