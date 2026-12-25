"use strict";
// Wishlist en eigen lijsten. Gebruikt de hulpfuncties uit app.js.
let myLists = [], people = [], openList = null, listItems = [], listItem = null;
const itemForm = $("#itemform");
const ROLE = {own: "", read: "Alleen lezen", edit: "Lezen en bewerken"};

async function loadLists() {
  const data = await api("/api/lists");
  myLists = data.lists;
  people = data.people;
}

/* ---------- tabblad ---------- */
function showOverview() {
  openList = null;
  $("#listdetail").hidden = true;
  $("#listoverview").hidden = false;
  const tile = l => {
    const b = el("button", "listtile");
    b.type = "button";
    const shared = Object.keys(l.shares).length;
    b.append(el("strong", null, (l.kind === "wishlist" ? "★ " : "") + l.name),
      el("span", "sub", `${l.items} ${l.items === 1 ? "item" : "items"}`),
      el("span", "note", l.role === "own" ? (shared ? `Gedeeld met ${shared}` : "Privé")
        : `Van ${l.owner} · ${ROLE[l.role]}`));
    b.onclick = run(() => showList(l.id));
    return b;
  };
  $("#ownlists").replaceChildren(...myLists.filter(l => l.role === "own").map(tile));
  const others = myLists.filter(l => l.role !== "own");
  $("#sharedhead").hidden = !others.length;
  $("#sharedlists").replaceChildren(...others.map(tile));
}
async function showList(id) {
  const data = await api(`/api/lists/${id}/items`);
  openList = data.list;
  listItems = data.items;
  $("#listoverview").hidden = true;
  $("#listdetail").hidden = false;
  $("#listtitle").textContent = openList.name;
  $("#listsub").textContent = openList.role === "own" ? "" : `Van ${openList.owner} · ${ROLE[openList.role]}`;
  $("#additem").hidden = openList.role === "read";
  $("#addowned").hidden = openList.role !== "own" || openList.kind === "wishlist";
  $("#listq").value = "";
  renderItems();
}
function renderItems() {
  const words = norm($("#listq").value).split(/\s+/).filter(Boolean);
  const found = listItems.filter(i => words.every(w => tight([i.title, i.platform, i.notes].join(" ")).includes(w)));
  $("#listitems").replaceChildren(...found.map(itemRow));
  if (!found.length) $("#listitems").append(el("p", "note", listItems.length ? "Niets gevonden."
    : "Deze lijst is nog leeg."));
}
function itemRow(item) {
  const row = el("button", "item");
  row.type = "button";
  const art = el("span", "thumb h" + hue(item.platform || ""));
  if (showCovers && item.cover) {
    const img = el("img");
    img.src = `/api/lists/${openList.id}/items/${item.id}/cover?v=${item.cover}`;
    img.alt = ""; img.loading = "lazy";
    art.append(img);
  }
  const text = el("span", "itemtext");
  text.append(el("strong", null, item.title),
    el("span", "sub", [item.kind === "Game" ? null : item.kind, item.platform, item.edition,
      item.game_id ? "uit collectie" : null].filter(Boolean).join(" · ")));
  if (item.notes) text.append(el("span", "note", item.notes));
  row.append(art, text);
  row.onclick = () => openItem(item);
  return row;
}

/* ---------- item ---------- */
function openItem(item) {
  listItem = item;
  itemForm.reset();
  const mayEdit = openList.role !== "read", linked = Boolean(item?.game_id);
  fillPlatforms(item?.platform || "", itemForm.platform);
  for (const input of itemForm.elements)
    if (input.name) input.value = item?.[input.name] ?? (input.name === "kind" ? "Game" : "");
  itemForm.platform.required = false;
  $("#itemtitle").textContent = !item ? "Toevoegen" : item.title;
  $("#itemfields").disabled = !mayEdit;
  $$(".freeonly", itemForm).forEach(n => n.hidden = linked);
  itemForm.title.required = !linked;
  $("#itemsave").hidden = !mayEdit;
  $("#itemdelete").hidden = !item || !mayEdit;
  $("#itembought").hidden = !item || openList.kind !== "wishlist" || openList.role !== "own";
  $("#itemopen").hidden = !linked || openList.role !== "own";
  $("#itemeditor").showModal();
}
async function refreshList() {
  $("#itemeditor").close();
  await showList(openList.id);
  await loadLists();
}
const itemUrl = () => `/api/lists/${openList.id}/items` + (listItem ? "/" + listItem.id : "");
itemForm.platform.onchange = newPlatform;
itemForm.onsubmit = run(async e => {
  e.preventDefault();
  await api(itemUrl(), listItem ? "PUT" : "POST", Object.fromEntries(new FormData(itemForm)));
  await refreshList();
  toast("Opgeslagen");
});
$("#itemdelete").onclick = run(async () => {
  if (!confirm(`"${listItem.title}" van deze lijst halen?`)) return;
  await api(itemUrl(), "DELETE");
  await refreshList();
});
$("#itembought").onclick = run(async () => {
  const button = $("#itembought");
  button.disabled = true;
  try {
    const r = await api(itemUrl() + "/bought", "POST");
    await refreshList();
    await load();
    toast(r.kind === "Game" ? "Toegevoegd aan je collectie" : "Toegevoegd aan je hardware");
  } finally { button.disabled = false; }
});
$("#itemopen").onclick = () => {
  const game = games.find(g => g.id === listItem.game_id);
  $("#itemeditor").close();
  if (game) openEditor(game);
};

/* ---------- uit de collectie toevoegen ---------- */
function renderPicker() {
  const words = norm($("#pickq").value).split(/\s+/).filter(Boolean);
  const onList = new Set(listItems.map(i => i.game_id));
  const found = words.length ? games.filter(g => words.every(w => g.hay.includes(w) || g.tight.includes(w))) : [];
  $("#pickresults").replaceChildren(...found.slice(0, 50).map(game => {
    const row = el("button", "duprow");
    row.type = "button";
    row.disabled = onList.has(game.id);
    row.append(el("span", "name", game.title), el("span", "sub",
      [game.platform, game.edition, onList.has(game.id) ? "✓ op lijst" : null].filter(Boolean).join(" · ")));
    row.onclick = run(async () => {
      row.disabled = true;
      await api(`/api/lists/${openList.id}/items`, "POST", {game_id: game.id});
      await showList(openList.id);
      await loadLists();
      renderPicker();
    });
    return row;
  }));
  if (words.length && !found.length) $("#pickresults").append(el("p", "note", "Geen games gevonden."));
  if (found.length > 50) $("#pickresults").append(el("p", "note", "Typ verder om de lijst korter te maken."));
}

/* ---------- lijstjes in het bewerkscherm van een game ---------- */
async function editorLists(game) {
  const box = $("#gamelists"), list = $("#gamelistchecks");
  box.hidden = !game;
  list.replaceChildren();
  if (!game) return;
  const rows = await api(`/api/games/${game.id}/lists`);
  if (current !== game) return;
  list.replaceChildren(...rows.map(l => {
    const label = el("label", "check"), check = el("input");
    check.type = "checkbox";
    check.checked = l.member;
    check.onchange = run(async () => {
      try {
        if (check.checked) await api(`/api/lists/${l.id}/items`, "POST", {game_id: game.id});
        else await api(`/api/lists/${l.id}/games/${game.id}`, "DELETE");
        toast(check.checked ? `Op ${l.name} gezet` : `Van ${l.name} gehaald`);
      } catch (e) { check.checked = !check.checked; throw e; }
    });
    label.append(check, " " + l.name);
    return label;
  }));
  if (!rows.length) list.append(el("p", "note", "Maak eerst een lijst via Instellingen → Lijsten."));
}

/* ---------- beheer in Instellingen ---------- */
function renderManage() {
  $("#managelists").replaceChildren(...myLists.filter(l => l.role === "own").map(l => {
    const box = el("section", "box");
    if (l.kind === "wishlist") box.append(el("h3", null, "★ " + l.name));
    else {
      const form = el("form", "rename"), input = el("input"), save = el("button", null, "Naam opslaan"),
        remove = el("button", "danger", "Verwijderen");
      input.value = l.name; input.required = true; input.maxLength = 80; input.setAttribute("aria-label", "Naam van de lijst");
      remove.type = "button";
      form.onsubmit = run(async e => {
        e.preventDefault();
        await api("/api/lists/" + l.id, "PUT", {name: input.value});
        await loadLists(); renderManage(); toast("Naam opgeslagen");
      });
      remove.onclick = run(async () => {
        if (!confirm(`Lijst "${l.name}" verwijderen? Je games blijven in je collectie.`)) return;
        await api("/api/lists/" + l.id, "DELETE");
        await loadLists(); renderManage();
      });
      form.append(input, save, remove);
      box.append(form);
    }
    box.append(el("p", "note", "Delen met"));
    for (const person of people) {
      const label = el("label", "share"), select = el("select");
      select.append(new Option("Niet delen", ""), new Option("Alleen lezen", "read"), new Option("Lezen en bewerken", "edit"));
      select.value = l.shares[person.id] || "";
      select.onchange = run(async () => {
        try {
          await api(`/api/lists/${l.id}/shares/${person.id}`, "PUT", {role: select.value});
          toast("Delen aangepast");
        } finally { await loadLists(); renderManage(); }
      });
      label.append(el("span", null, person.username), select);
      box.append(label);
    }
    if (!people.length) box.append(el("p", "note", "Er zijn nog geen andere gebruikers."));
    return box;
  }));
}

$("#tab-lists").onclick = run(async () => { showTab("lists"); await loadLists(); showOverview(); });
$("#listback").onclick = run(async () => { await loadLists(); showOverview(); });
$("#managebutton").onclick = run(async () => {
  showTab("settings");
  $(".settings-nav [data-page=lists]").click();
});
$(".settings-nav [data-page=lists]").addEventListener("click", run(async () => { await loadLists(); renderManage(); }));
$("#newlist").onsubmit = run(async e => {
  e.preventDefault();
  await api("/api/lists", "POST", Object.fromEntries(new FormData(e.target)));
  e.target.reset();
  await loadLists(); renderManage(); toast("Lijst aangemaakt");
});
$("#listq").oninput = renderItems;
$("#additem").onclick = () => openItem(null);
$("#addowned").onclick = () => { $("#pickq").value = ""; renderPicker(); $("#picker").showModal(); };
$("#pickq").oninput = renderPicker;
