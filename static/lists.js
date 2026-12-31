"use strict";
// Lijsten en wishlist. Gebruikt de hulpfuncties uit app.js.
let myLists = [], people = [], openList = null, listItems = [], listItem = null;
const ROLE = {own: "", read: _t("Alleen lezen"), edit: _t("Lezen en bewerken")};
const TYPE = {games: "Games", hardware: "Hardware", wishlist: "Wishlist"};
const NEW_LIST = "__nieuw__";
const ownLists = kind => myLists.filter(l => l.kind === kind && l.role === "own");
const listName = l => l.role === "own" ? l.name : _t("{0} (van {1})", l.name, l.owner);

// Je eigen lijsten samen, of één lijst.
function listChoices(kind) {
  const choices = myLists.filter(l => l.kind === kind).map(l => [String(l.id), listName(l)]);
  if (ownLists(kind).length > 1) choices.unshift(["all", _t("Alle mijn lijsten")]);
  return choices;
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
  for (const kind in picked) {  // een verwijderde lijst: terug naar de eerste
    const choices = listChoices(kind);
    if (!choices.some(([value]) => value === picked[kind])) picked[kind] = choices[0]?.[0] || "";
  }
  fillOwn($("#importlist"), [new Option(_t("+ Nieuwe lijst…"), NEW_LIST)]);
  $("#hwimportlist").replaceChildren(...ownLists("hardware").map(l => new Option(l.name, l.id)));
  const chosen = $("#exportlist").value;
  fillOwn($("#exportlist"));
  if (ownLists("games").length > 1) $("#exportlist").add(new Option(_t("Alle mijn lijsten"), "all"));
  if (chosen) $("#exportlist").value = chosen;
  exportLink();
  listButtons();
}
// De keuzelijst bovenaan Collectie en Hardware: de lijsten van die soort plus de wishlists.
function fillPicker(select, kind, wishing) {
  select.replaceChildren(...listChoices(kind).map(([value, label]) => new Option(label, value)),
    ...myLists.filter(l => l.kind === "wishlist").map(l => new Option("★ " + listName(l), "w:" + l.id)));
  select.value = wishing && openList ? "w:" + openList.id : picked[kind];
}
function listButtons() {
  fillPicker($("#homepick"), "games", home === "wish");
  fillPicker($("#hwhomepick"), "hardware", hwHome === "wish");
  const chosen = myLists.find(l => l.id === +picked.games);
  const main = tabNow === "collection", wish = home === "wish";
  $("#add").hidden = !main || (wish ? openList?.role : chosen?.role) === "read";
  $("#addlinked").hidden = !main || chosen?.role !== "own" || ownLists("games").length < 2;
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
  // Een wishlist heeft twee tegels: games en hardware staan los van elkaar.
  const tiles = l => l.kind === "wishlist" ? [tile(l, false), tile(l, true)] : [tile(l)];
  const tile = (l, gear) => {
    const b = el("button", "listtile");
    b.type = "button";
    const shared = Object.keys(l.shares).length;
    const count = gear === undefined ? l.items : gear ? l.gear : l.items - l.gear;
    b.append(el("span", "note", gear ? _t("Hardware-wishlist") : TYPE[l.kind]),
      el("strong", null, (l.kind === "wishlist" ? "★ " : "") + l.name),
      el("span", "sub", `${count} ${count === 1 ? "item" : "items"}`),
      el("span", "note", l.role === "own" ? (shared ? _t("Gedeeld met {0}", shared) : _t("Privé"))
        : _t("Van {0} · {1}", l.owner, ROLE[l.role])));
    b.onclick = run(() => openTile(l, gear));
    const wrap = el("div", "tilebox");
    wrap.append(b);
    if (l.role === "own") {
      const share = el("button", "tileshare", _t("Delen"));
      share.type = "button";
      share.setAttribute("aria-label", _t("{0} delen", l.name));
      share.onclick = run(async () => { await loadLists(); openShare(l.id); });
      wrap.append(share);
    }
    return wrap;
  };
  $("#ownlists").replaceChildren(...myLists.filter(l => l.role === "own").flatMap(tiles));
  const others = myLists.filter(l => l.role !== "own");
  $("#sharedhead").hidden = !others.length;
  $("#sharedlists").replaceChildren(...others.flatMap(tiles));
}
async function openTile(list, gear) {
  if (list.kind === "games") {
    pickList("games", list.id);
    $("#reset").onclick();
    rememberHome("games");
    showTab("collection");
    await changeList();
  } else if (list.kind === "hardware") {
    pickList("hardware", list.id);
    rememberHwHome("items");
    showTab("hw");
    await loadHardware();
  } else if (gear) await setHwHome("wish", list.id);
  else await setHome("wish", list.id);
}
async function setHome(name, listId) {
  rememberHome(name);
  $("#q").value = "";
  showTab("collection");
  if (name === "wish") await showList(listId);
  else apply();
}
async function setHwHome(name, listId) {
  rememberHwHome(name);
  $("#hwq").value = "";
  showTab("hw");
  if (name === "wish") await showList(listId);
  else await loadHardware();
}
// Haalt de wishlist op voor wat nu in beeld is: games of hardware.
async function showList(id) {
  const gear = tabNow === "hw", key = gear ? "hwwishlist" : "wishlist";
  const lists = myLists.filter(l => l.kind === "wishlist");
  let wanted = id;
  if (!wanted) try { wanted = +localStorage.getItem(key); } catch {}
  const list = lists.find(l => l.id === wanted) || lists.find(l => l.role === "own") || lists[0];
  if (!list) return;
  const round = ++wishRound;
  const data = await api(`/api/lists/${list.id}/items`);
  if (round !== wishRound || gear !== (tabNow === "hw")) return;  // intussen iets anders gekozen
  openList = data.list;
  listItems = data.items;
  try { localStorage.setItem(key, list.id); } catch {}
  $("#listsub").textContent = openList.role === "own" ? "" : _t("Van {0} · {1}", openList.owner, ROLE[openList.role]);
  listButtons();
  renderItems();
  run(fetchWishExtras)();
}
let wishRound = 0;
$("#hwhomepick").onchange = run(async e => {
  const value = e.target.value;
  if (value.startsWith("w:")) return setHwHome("wish", +value.slice(2));
  pickList("hardware", value);
  await setHwHome("items");
});
$("#homepick").onchange = run(async e => {
  const value = e.target.value;
  if (value.startsWith("w:")) return setHome("wish", +value.slice(2));
  const other = picked.games !== value;
  pickList("games", value);
  await setHome("games");
  if (other) await changeList();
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
      await api(`/api/lists/${picked.games}/games/${game.id}`, "POST");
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
// Een wishlist of gameslijst delen met iemand zonder account.
function linkSharing(list) {
  const box = el("div", "sharelink"), url = `/api/lists/${list.id}/link`;
  const show = link => {
    const wish = list.kind === "wishlist";
    const note = el("p", "note", link
      ? wish ? _t("Iedereen met deze link kan je wishlist bekijken, zonder prijzen en notities.")
        : _t("Iedereen met deze link kan deze lijst bekijken: titel, platform en cover, verder niets.")
      : wish ? _t("Deel je wishlist met iemand zonder account, bijvoorbeeld als verlanglijstje.")
        : _t("Laat iemand zonder account je games zien, alleen lezen."));
    if (!link) {
      const on = el("button", null, _t("Link aanmaken"));
      on.type = "button";
      on.onclick = run(async () => show((await api(url, "PUT")).url));
      return box.replaceChildren(note, on);
    }
    const field = el("input"), row = el("div", "bar");
    field.value = link; field.readOnly = true;
    field.setAttribute("aria-label", _t("Link om te delen"));
    field.onfocus = () => field.select();
    const copy = el("button", null, _t("Kopiëren")), off = el("button", "danger", _t("Link uitzetten"));
    copy.type = off.type = "button";
    copy.onclick = async () => {
      try { await navigator.clipboard.writeText(link); toast(_t("Link gekopieerd")); }
      catch { field.focus(); }  // zonder https: zelf kopiëren
    };
    off.onclick = run(async () => {
      if (!confirm(_t("Link uitzetten? De oude link werkt daarna niet meer."))) return;
      show((await api(url, "DELETE")).url);
    });
    if (navigator.share) {
      const send = el("button", "primary", _t("Versturen…"));
      send.type = "button";
      send.onclick = () => navigator.share({title: wish ? _t("Verlanglijstje") : list.name, url: link}).catch(() => {});  // geannuleerd
      row.append(send);
    }
    row.append(copy, off);
    box.replaceChildren(note, field, row);
  };
  run(async () => show((await api(url)).url))();
  return box;
}
// Alles om één lijst te delen; refresh tekent het venster opnieuw na een wijziging.
function shareControls(l, refresh) {
  const nodes = [];
  if (l.kind !== "hardware") nodes.push(el("h4", null, _t("Met iemand zonder account")), linkSharing(l),
    el("h4", null, _t("Met iemand met een account")));
  else nodes.push(el("p", "note", _t("Delen met")));
  for (const person of people.filter(person => l.shares[person.id])) {
    const label = el("label", "share"), select = el("select");
    select.append(new Option(_t("Niet delen"), ""), new Option(_t("Alleen lezen"), "read"), new Option(_t("Lezen en bewerken"), "edit"));
    select.value = l.shares[person.id] || "";
    select.onchange = run(async () => {
      try {
        await api(`/api/lists/${l.id}/shares/${person.id}`, "PUT", {role: select.value});
        toast(_t("Delen aangepast"));
      } finally { await loadLists(); refresh(); }
    });
    label.append(el("span", null, person.username), select);
    nodes.push(label);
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
    refresh();
  });
  nodes.push(add);
  return nodes;
}
// Het venster achter de knop Delen op het tabblad Lijsten.
function openShare(id) {
  const draw = () => {
    const list = myLists.find(l => l.id === id);
    if (!list) return $("#sharedialog").close();
    $("#sharetitle").textContent = _t("{0} delen", list.name);
    $("#sharebody").replaceChildren(...shareControls(list, () => { draw(); showOverview(); }));
  };
  draw();
  $("#sharedialog").showModal();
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
    box.append(...shareControls(l, renderManage));
    return box;
  }));
}

$("#tab-lists").onclick = run(async () => { showTab("lists"); await loadLists(); showOverview(); });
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
$("#pickq").oninput = renderPicker;

run(async () => { await loadLists(); await load(); await coverStatus(); })();
