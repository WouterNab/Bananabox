"use strict";
// Lijsten en wishlist. Gebruikt de hulpfuncties uit app.js.
let myLists = [], people = [], openList = null, listItems = [], listItem = null;
const itemForm = $("#itemform");
const ROLE = {own: "", read: _t("Alleen lezen"), edit: _t("Lezen en bewerken")};
const TYPE = {games: "Games", hardware: "Hardware", wishlist: "Wishlist"};
const NEW_LIST = "__nieuw__";
const ownLists = kind => myLists.filter(l => l.kind === kind && l.role === "own");
const listName = l => l.role === "own" ? l.name : _t("{0} (van {1})", l.name, l.owner);

// Bovenaan Collectie en Hardware: alle eigen lijsten samen, of één lijst.
function fillPick(select, kind, key) {
  let old = select.value;
  if (!old) try { old = localStorage.getItem(key); } catch {}
  const options = myLists.filter(l => l.kind === kind).map(l => new Option(listName(l), l.id));
  if (ownLists(kind).length > 1) options.unshift(new Option(_t("Alle mijn lijsten"), "all"));
  select.replaceChildren(...options);
  select.value = options.some(o => o.value === old) ? old : options[0].value;
}
function fillOwn(select, extra = []) {
  const old = select.value;
  select.replaceChildren(...ownLists("games").map(l => new Option(l.name, l.id)), ...extra);
  if ([...select.options].some(o => o.value === old)) select.value = old;
}
async function loadLists() {
  const data = await api("/api/lists");
  myLists = data.lists;
  people = data.people;
  fillPick($("#listpick"), "games", "list");
  fillPick($("#hwpick"), "hardware", "hwlist");
  fillOwn($("#importlist"), [new Option(_t("+ Nieuwe lijst…"), NEW_LIST)]);
  $("#hwimportlist").replaceChildren(...ownLists("hardware").map(l => new Option(l.name, l.id)));
  const chosen = $("#exportlist").value;
  fillOwn($("#exportlist"));
  if (ownLists("games").length > 1) $("#exportlist").add(new Option(_t("Alle mijn lijsten"), "all"));
  if (chosen) $("#exportlist").value = chosen;
  exportLink();
  listButtons();
}
function listButtons() {
  const chosen = myLists.find(l => l.id === +$("#listpick").value);
  const hidden = $("#collection").hidden;
  $("#add").hidden = hidden || chosen?.role === "read";
  $("#addlinked").hidden = hidden || chosen?.role !== "own" || ownLists("games").length < 2;
}
function exportLink() {
  $("#exportlink").href = "/api/export?list=" + ($("#exportlist").value || "all")
    + ($("#exporthardware").checked ? "&hardware=1" : "");
}
$("#exportlist").onchange = $("#exporthardware").onchange = exportLink;
$("#importlist").onchange = run(async e => {
  const select = e.target;
  if (select.value !== NEW_LIST) return;
  const name = (prompt(_t("Naam van de nieuwe gameslijst:")) || "").trim();
  select.selectedIndex = 0;
  if (!name) return;
  const made = await api("/api/lists", "POST", {name, kind: "games"});
  await loadLists();
  select.value = made.id;
});

/* ---------- tabblad ---------- */
function showOverview() {
  openList = null;
  $("#listdetail").hidden = true;
  $("#listoverview").hidden = false;
  const tile = l => {
    const b = el("button", "listtile");
    b.type = "button";
    const shared = Object.keys(l.shares).length;
    b.append(el("span", "note", TYPE[l.kind]),
      el("strong", null, (l.kind === "wishlist" ? "★ " : "") + l.name),
      el("span", "sub", `${l.items} ${l.items === 1 ? "item" : "items"}`),
      el("span", "note", l.role === "own" ? (shared ? _t("Gedeeld met {0}", shared) : _t("Privé"))
        : _t("Van {0} · {1}", l.owner, ROLE[l.role])));
    b.onclick = run(() => openTile(l));
    return b;
  };
  $("#ownlists").replaceChildren(...myLists.filter(l => l.role === "own").map(tile));
  const others = myLists.filter(l => l.role !== "own");
  $("#sharedhead").hidden = !others.length;
  $("#sharedlists").replaceChildren(...others.map(tile));
}
async function openTile(list) {
  if (list.kind === "games") {
    $("#listpick").value = list.id;
    $("#reset").onclick();
    showTab("collection");
    await changeList();
  } else if (list.kind === "hardware") {
    $("#hwpick").value = list.id;
    showTab("hw");
    await changeHwList();
  } else await showList(list.id);
}
async function showList(id) {
  const data = await api(`/api/lists/${id}/items`);
  openList = data.list;
  listItems = data.items;
  $("#listoverview").hidden = true;
  $("#listdetail").hidden = false;
  $("#listtitle").textContent = openList.name;
  $("#listsub").textContent = openList.role === "own" ? "" : _t("Van {0} · {1}", openList.owner, ROLE[openList.role]);
  $("#additem").hidden = openList.role === "read";
  $("#listq").value = "";
  renderItems();
}
function renderItems() {
  const words = norm($("#listq").value).split(/\s+/).filter(Boolean);
  const found = listItems.filter(i => words.every(w => tight([i.title, i.platform, i.notes].join(" ")).includes(w)));
  $("#listitems").replaceChildren(...found.map(itemRow));
  if (!found.length) $("#listitems").append(el("p", "note", listItems.length ? _t("Niets gevonden.")
    : _t("Deze lijst is nog leeg.")));
}
const PRIORITY = {1: _t("Hoog"), 2: _t("Gemiddeld"), 3: _t("Laag")};
function wishText(item) {
  return [item.priority ? _t("Prioriteit ") + PRIORITY[item.priority].toLowerCase() : null,
    item.max_price != null ? _t("max. ") + euro.format(item.max_price) : null].filter(Boolean).join(" · ");
}
function itemRow(item) {
  const row = el("button", "item");
  row.type = "button";
  const art = el("span", "thumb h" + hue(item.platform || ""));
  const text = el("span", "itemtext");
  text.append(el("strong", null, item.title),
    el("span", "sub", [item.kind === "Game" ? null : _t(item.kind), item.platform].filter(Boolean).join(" · ")));
  const wish = wishText(item);
  if (wish) text.append(el("span", "wish", wish));
  if (item.notes) text.append(el("span", "note", item.notes));
  row.append(art, text);
  row.onclick = () => openItem(item);
  return row;
}

/* ---------- wens ---------- */
function openItem(item) {
  listItem = item;
  itemForm.reset();
  const mayEdit = openList.role !== "read";
  fillPlatforms(item?.platform || "", itemForm.platform);
  for (const input of itemForm.elements)
    if (input.name) input.value = item?.[input.name] ?? (input.name === "kind" ? "Game" : "");
  itemForm.platform.required = false;
  $("#itemtitle").textContent = !item ? _t("Toevoegen") : item.title;
  $("#itemfields").disabled = !mayEdit;
  $("#itemsave").hidden = !mayEdit;
  $("#itemdelete").hidden = !item || !mayEdit;
  $("#buybox").hidden = !item || openList.role !== "own";
  if (!$("#buybox").hidden) {
    const lists = ownLists(item.kind === "Game" ? "games" : "hardware");
    $("#buyto").replaceChildren(...lists.map(l => new Option(l.name, l.id)));
    $("#buyrow").hidden = lists.length < 2;
  }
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
  const data = Object.fromEntries(new FormData(itemForm));
  if (listItem) await api(itemUrl(), "PUT", data);
  else if (!await createOrQueue(itemUrl(), data, data.title)) return $("#itemform").closest("dialog").close();
  await refreshList();
  toast(_t("Opgeslagen"));
});
$("#itemdelete").onclick = run(async () => {
  if (!confirm(_t("\"{0}\" van de wishlist halen?", listItem.title))) return;
  await api(itemUrl(), "DELETE");
  await refreshList();
});
$("#itembought").onclick = run(async () => {
  const button = $("#itembought");
  button.disabled = true;
  try {
    const r = await api(itemUrl() + "/bought", "POST", {list_id: $("#buyto").value});
    await refreshList();
    await load();
    toast(_t("Toegevoegd aan ") + r.list);
  } finally { button.disabled = false; }
});

/* ---------- game uit een andere lijst erbij zetten ---------- */
let pickable = [];
function renderPicker() {
  const words = norm($("#pickq").value).split(/\s+/).filter(Boolean);
  const onList = new Set(games.map(g => g.id));
  const found = words.length ? pickable.filter(g => words.every(w => g.tight.includes(tight(w)))) : [];
  $("#pickresults").replaceChildren(...found.slice(0, 50).map(game => {
    const row = el("button", "duprow");
    row.type = "button";
    row.disabled = onList.has(game.id);
    row.append(el("span", "name", game.title), el("span", "sub",
      [game.platform, game.edition, onList.has(game.id) ? _t("✓ op lijst") : null].filter(Boolean).join(" · ")));
    row.onclick = run(async () => {
      row.disabled = true;
      await api(`/api/lists/${$("#listpick").value}/games/${game.id}`, "POST");
      await load();
      await loadLists();
      renderPicker();
    });
    return row;
  }));
  if (words.length && !found.length) $("#pickresults").append(el("p", "note", _t("Geen games gevonden.")));
  if (found.length > 50) $("#pickresults").append(el("p", "note", _t("Typ verder om de lijst korter te maken.")));
}
$("#addlinked").onclick = run(async () => {
  pickable = await api("/api/games?list=all");
  pickable.forEach(g => g.tight = [g.title, g.series, g.edition, g.platform].map(v => tight(v || "")).join(" "));
  $("#pickq").value = "";
  renderPicker();
  $("#picker").showModal();
});

/* ---------- vinkjes in het bewerkscherm van een game ---------- */
async function editorLists(game) {
  const box = $("#gamelists"), list = $("#gamelistchecks");
  box.hidden = true;
  list.replaceChildren();
  if (!game?.own) return;
  const rows = await api(`/api/games/${game.id}/lists`);
  if (current !== game) return;
  box.hidden = !rows.length;
  list.replaceChildren(...rows.map(l => {
    const label = el("label", "check"), check = el("input");
    check.type = "checkbox";
    check.checked = l.member;
    check.onchange = run(async () => {
      try {
        await api(`/api/lists/${l.id}/games/${game.id}`, check.checked ? "POST" : "DELETE");
        toast(check.checked ? _t("Op {0} gezet", l.name) : _t("Van {0} gehaald", l.name));
        await load();
        await loadLists();
      } catch (e) { check.checked = !check.checked; throw e; }
    });
    label.append(check, " " + l.name);
    return label;
  }));
}

/* ---------- beheer in Instellingen ---------- */
async function afterManage() {
  await loadLists();
  renderManage();
  await load();  // de gekozen lijst kan verdwenen of hernoemd zijn
}
async function removeList(l) {
  const what = l.kind === "hardware" ? "hardware" : "games";
  if (!l.items) {
    if (!confirm(_t("Lege lijst \"{0}\" verwijderen?", l.name))) return;
  } else {
    const typed = prompt(_t("LET OP: alle {0} die in \"{1}\" thuishoren worden definitief verwijderd, ", what, l.name)
      + _t("met foto's. Typ de naam van de lijst om door te gaan."));
    if (typed === null) return;
    if (typed.trim() !== l.name) return toast(_t("Naam klopt niet, niets verwijderd."));
  }
  await api("/api/lists/" + l.id, "DELETE");
  await afterManage();
}
function renderManage() {
  $("#managelists").replaceChildren(...myLists.filter(l => l.role === "own").map(l => {
    const box = el("section", "box");
    box.append(el("p", "note", `${TYPE[l.kind]} · ${l.items} ${l.items === 1 ? "item" : "items"}`));
    if (l.kind === "wishlist") box.append(el("h3", null, "★ " + l.name));
    else {
      const form = el("form", "rename"), input = el("input"), save = el("button", null, _t("Naam opslaan"));
      input.value = l.name; input.required = true; input.maxLength = 80; input.setAttribute("aria-label", _t("Naam van de lijst"));
      form.onsubmit = run(async e => {
        e.preventDefault();
        await api("/api/lists/" + l.id, "PUT", {name: input.value});
        await afterManage(); toast(_t("Naam opgeslagen"));
      });
      form.append(input, save);
      if (ownLists(l.kind).length > 1) {
        const remove = el("button", "danger", _t("Verwijderen"));
        remove.type = "button";
        remove.onclick = run(() => removeList(l));
        form.append(remove);
      }
      box.append(form);
    }
    box.append(el("p", "note", _t("Delen met")));
    for (const person of people.filter(person => l.shares[person.id])) {
      const label = el("label", "share"), select = el("select");
      select.append(new Option(_t("Niet delen"), ""), new Option(_t("Alleen lezen"), "read"), new Option(_t("Lezen en bewerken"), "edit"));
      select.value = l.shares[person.id] || "";
      select.onchange = run(async () => {
        try {
          await api(`/api/lists/${l.id}/shares/${person.id}`, "PUT", {role: select.value});
          toast(_t("Delen aangepast"));
        } finally { await loadLists(); renderManage(); }
      });
      label.append(el("span", null, person.username), select);
      box.append(label);
    }
    const add = el("form", "shareadd"), who = el("input"), role = el("select"), go = el("button", null, _t("Delen"));
    who.required = true;
    who.placeholder = _t("Gebruikersnaam of Google-adres");
    who.setAttribute("aria-label", _t("Delen met wie"));
    who.autocapitalize = "none";
    role.setAttribute("aria-label", _t("Rechten"));
    role.append(new Option(_t("Alleen lezen"), "read"), new Option(_t("Lezen en bewerken"), "edit"));
    add.append(who, role, go);
    add.onsubmit = run(async e => {
      e.preventDefault();
      const r = await api(`/api/lists/${l.id}/shares`, "POST", {who: who.value, role: role.value});
      toast(_t("Gedeeld met ") + r.username);
      await loadLists();
      renderManage();
    });
    box.append(add);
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
  await loadLists(); renderManage(); toast(_t("Lijst aangemaakt"));
});
$("#listq").oninput = renderItems;
$("#additem").onclick = () => openItem(null);
$("#pickq").oninput = renderPicker;

run(async () => { await loadLists(); await load(); await coverStatus(); })();
