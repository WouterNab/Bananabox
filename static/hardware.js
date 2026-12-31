"use strict";
// Hardware-tabblad. Gebruikt de hulpfuncties uit app.js.
let hardware = [], item = null;
const hwform = $("#hwform");

async function loadHardware() {
  hardware = await api("/api/hardware?list=" + ($("#hwpick").value || "all"));
  if (hwHome === "wish") {
    if (tabNow === "hw") await showList();
    return;
  }
  const chosen = myLists.find(l => l.id === +$("#hwpick").value);
  $("#hwadd").hidden = chosen?.role === "read";
  const select = $("#hwplatform"), old = select.value;
  const platforms = [...new Set(hardware.map(h => h.platform).filter(Boolean))].sort(cmp);
  select.replaceChildren(new Option(_t("Alle platforms"), ""), ...platforms.map(p => new Option(p, p)));
  select.value = platforms.includes(old) ? old : "";
  renderHardware();
}
const describe = h => [h.color, _t(h.status), `${h.quantity}x`].filter(Boolean).join(" · ");
function renderHardware() {
  if (hwHome === "wish") return renderItems();
  const words = norm($("#hwq").value).split(/\s+/).filter(Boolean);
  const kind = $("#hwkind").value, platform = $("#hwplatform").value, status = $("#hwstatus").value;
  const barcode = $("#hwbarcode").value, value = $("#hwvalue").value;
  const has = (field, wanted) => !wanted || (field != null && field !== "") === (wanted === "set");
  const matches = hardware.filter(h => has(h.barcode, barcode) && has(h.value, value) && (!kind || h.kind === kind) && (!platform || h.platform === platform)
    && (!status || h.status === status)
    && words.every(w => tight([h.name, h.platform, h.color, h.kind, h.notes, h.barcode].join(" ")).includes(w)));
  const tucked = [kind, status, barcode, value].filter(Boolean).length;
  $("#hwfilterbutton").textContent = tucked ? _t("Filters ({0})", tucked) : _t("Filters");
  // Zelfde soort, platform, naam en kleur vormen samen één tegel.
  const groups = new Map();
  for (const h of matches) {
    const key = [h.kind, h.platform, h.name, h.color].map(v => tight(v || "")).join("|");
    groups.has(key) ? groups.get(key).push(h) : groups.set(key, [h]);
  }
  const sorted = [...groups.values()].sort((a, b) => cmp(a[0].platform || "", b[0].platform || "")
    || hwKindOrder(a[0]) - hwKindOrder(b[0]) || cmp(a[0].name, b[0].name));
  $("#hwcount").textContent = _t("{0} stuks", matches.reduce((n, h) => n + h.quantity, 0));
  $("#hwitems").replaceChildren(...sorted.map(hwCard));
  if (!sorted.length) $("#hwitems").append(el("p", "empty", hardware.length ? _t("Niets gevonden.")
    : _t("Nog geen hardware in deze lijst. Voeg iets toe met + Hardware.")));
}
const hwKindOrder = h => [...hwform.kind.options].findIndex(o => o.value === h.kind);
function hwCard(group) {
  const first = group[0], withPhoto = group.find(h => h.photo);
  const b = el("button", "card"), art = el("span", "art h" + hue(first.platform || ""));
  b.type = "button";
  if (withPhoto) {
    const img = el("img");
    img.src = `/api/hardware/${withPhoto.id}/cover?v=${withPhoto.photo}`;
    img.alt = ""; img.loading = "lazy";
    art.append(img);
  } else art.append(el("span", "arttitle", first.name));
  const total = group.reduce((n, h) => n + h.quantity, 0);
  if (first.platform) art.append(el("span", "badge", first.platform));
  if (total > 1) art.append(el("span", "amount", total + "x"));
  const info = el("span", "info");
  info.append(el("span", "title", first.name),
    el("span", "sub", [_t(first.kind), first.color].filter(Boolean).join(" · ")),
    el("span", "status", [...new Set(group.map(h => _t(h.status)))].join(", ")));
  if (group.some(h => h.loaned_to)) info.append(el("span", "loaned", _t("Uitgeleend")));
  b.append(art, info);
  b.onclick = () => group.length > 1 ? hwChoose(group) : viewHardware(first);
  return b;
}
function hwRow(h, label) {
  const row = el("button", "duprow");
  row.type = "button";
  row.append(el("span", "name", label), el("span", "sub", describe(h)));
  row.onclick = () => { $("#group").close(); viewHardware(h); };
  return row;
}
function hwChoose(group) {
  $("#grouptitle").textContent = [group[0].name, group[0].color].filter(Boolean).join(" · ");
  $("#copies").replaceChildren(...group.map(h => {
    const parent = hardware.find(p => p.id === h.parent_id);
    return hwRow(h, parent ? _t("Bij {0}", parent.name) : _t(h.kind));
  }));
  $("#group").showModal();
}

// Overzicht van één item, net als bij een game; aanpassen gaat via Bewerken.
let viewedHardware = null;
function viewHardware(h) {
  viewedHardware = h;
  $("#hwvtitle").textContent = h.name;
  const list = myLists.find(l => l.id === h.list_id);
  $("#hwvsub").textContent = [h.platform, list && listName(list)].filter(Boolean).join(" · ");
  const art = el("span", "art h" + hue(h.platform || ""));
  if (h.photo) {
    const img = el("img");
    img.src = `/api/hardware/${h.id}/cover?v=${h.photo}`;
    img.alt = _t("Foto");
    art.append(img);
  } else art.append(el("span", "arttitle", h.name));
  $("#hwvart").replaceChildren(art);
  priceBox($("#hwvprice"), h);
  showBarcode(h.barcode, $("#hwvcode"));
  const parent = hardware.find(p => p.id === h.parent_id);
  $("#hwvfacts").replaceChildren(...[[_t("Soort"), _t(h.kind)], [_t("Kleur"), h.color], [_t("Aantal"), h.quantity],
    [_t("Status"), _t(h.status)], [_t("Waarde nu"), !showPrices && h.value != null && euro.format(h.value)],
    [_t("Aankoopprijs"), h.price != null && (h.value != null || !showPrices) && euro.format(h.price)],
    [_t("Gekoppeld aan"), parent && [parent.name, parent.color].filter(Boolean).join(" · ")],
    [_t("Uitgeleend aan"), h.loaned_to && [h.loaned_to, day(h.date_loaned)].filter(Boolean).join(" · ")],
    [_t("Opmerkingen"), h.notes]].filter(([, v]) => v).flatMap(([label, v]) => [el("dt", null, label), el("dd", null, v)]));
  const linked = hardware.filter(c => c.parent_id === h.id);
  $("#linked").hidden = h.kind !== "Console" || (!h.can_edit && !linked.length);
  $("#linkadd").hidden = !h.can_edit;
  $("#linkedlist").replaceChildren(...linked.map(c => hwRow(c, `${_t(c.kind)}: ${c.name}`)));
  $("#hwvedit").hidden = !h.can_edit;
  if (!$("#hwview").open) $("#hwview").showModal();
  $("#hwview").scrollTop = 0;
}
function showPhoto() {
  const img = $("#hwimg");
  img.hidden = $("#hwphotodel").hidden = !item?.photo;
  if (item?.photo) img.src = `/api/hardware/${item.id}/cover?v=${item.photo}`;
  $("#hwcredit").textContent = item?.photo && item.credit ? _t("Foto: ") + item.credit : "";
}
// Koppelen kan alleen aan een console in dezelfde lijst.
function fillConsoles(selected) {
  const list = +hwform.list_id.value;
  const consoles = hardware.filter(p => p.kind === "Console" && p.id !== item?.id && p.list_id === list);
  hwform.parent_id.replaceChildren(new Option(_t("Niet gekoppeld"), ""), ...consoles.map(p =>
    new Option([p.name, p.color].filter(Boolean).join(" · "), p.id)));
  hwform.parent_id.value = consoles.some(p => p.id === selected) ? selected : "";
}
function openHardware(h, preset = {}) {
  item = h;
  hwform.reset();
  const mayEdit = !h || h.can_edit;
  const data = h || {kind: "Console", quantity: 1, status: "Werkt",
    list_id: newTarget("#hwpick", "hardware"), ...preset};
  fillHome(hwform.list_id, "hardware", data.list_id, h?.own, !h);
  fillPlatforms(data.platform || "", hwform.platform);
  for (const input of hwform.elements)
    if (input.name) input.value = data[input.name] ?? "";
  fillConsoles(data.parent_id);
  $("#parentrow").hidden = data.kind === "Console";
  $("#hwtitle").textContent = !h ? _t("Hardware toevoegen") : mayEdit ? _t("Hardware bewerken") : h.name;
  $("#hwdelete").hidden = !h || !mayEdit;
  $("#hwphoto").hidden = !h || (!mayEdit && !h.photo);
  $("#hwsave").hidden = $("#linkadd").hidden = !mayEdit;
  $("#hwreadonly").hidden = mayEdit;
  for (const n of $$("#hwphoto .searchrow, #hwphoto p:not(#hwcredit), #hwfile")) n.hidden = !mayEdit;
  $("#hwlock").disabled = $("#hwsave").disabled = $("#hwdelete").disabled = !mayEdit;
  $("#hwresults").replaceChildren();
  $("#hwphotoq").value = "";
  showPhoto();
  $("#hwphotodel").hidden ||= !mayEdit;
  webLink();
  $$("details", hwform).forEach(d => d.open = false);
  if (!$("#hweditor").open) $("#hweditor").showModal();
  $("#hweditor").scrollTop = 0;
}
async function hwSaved(id) {
  await loadHardware();
  item = hardware.find(h => h.id === id);
}
hwform.kind.onchange = () => $("#parentrow").hidden = hwform.kind.value === "Console";
hwform.platform.onchange = newPlatform;
hwform.list_id.onchange = () => fillConsoles(+hwform.parent_id.value);
hwform.addEventListener("invalid", e => e.target.closest("details")?.setAttribute("open", ""), true);
hwform.onsubmit = run(async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(hwform));
  const isNew = !item;
  const saved = await api(isNew ? "/api/hardware" : "/api/hardware/" + item.id, isNew ? "POST" : "PUT", data);
  await hwSaved(saved.id);
  // Staat het nu in een andere lijst dan je bekijkt, ga daar dan heen.
  if (!item && data.list_id) {
    $("#hwpick").value = data.list_id;
    await hwSaved(saved.id);
  }
  $("#hweditor").close();
  // Na toevoegen direct openblijven, zodat je een foto en controllers kunt toevoegen.
  if (isNew) {
    openHardware(item);
    $("#hwphoto").open = true;
  }
  toast(_t("Opgeslagen"));
});
$("#hwdelete").onclick = run(async () => {
  if (!confirm(_t("\"{0}\" verwijderen? Gekoppelde onderdelen blijven bewaard.", item.name))) return;
  await api("/api/hardware/" + item.id, "DELETE");
  $("#hweditor").close();
  await loadHardware();
});
$("#hwvedit").onclick = () => { $("#hwview").close(); openHardware(viewedHardware); };
$("#linkadd").onclick = () => {
  const parent = viewedHardware;
  $("#hwview").close();
  openHardware(null, {kind: "Controller", platform: parent.platform, parent_id: parent.id,
    list_id: parent.list_id});
};
function webLink() {
  const term = $("#hwphotoq").value || [item?.name, item?.platform, item?.color].filter(Boolean).join(" ");
  $("#hwweb").href = "https://www.google.com/search?tbm=isch&q=" + encodeURIComponent(term);
}
$("#hwphotoq").oninput = webLink;
async function findPhoto() {
  const target = item, box = $("#hwresults");
  box.replaceChildren(el("p", "note", _t("Zoeken…")));
  let found;
  try { found = await api(`/api/hardware/${target.id}/photos?q=${encodeURIComponent($("#hwphotoq").value)}`); }
  catch (e) { box.replaceChildren(el("p", "note", e.message)); return; }
  if (item !== target) return;
  $("#hwphotoq").value = found.term;
  webLink();
  box.replaceChildren(...found.results.map(r => {
    const b = el("button", "choice"), img = el("img");
    b.type = "button"; b.title = r.credit;
    img.src = r.thumb; img.alt = r.title.replace(/^File:/, "");
    b.append(img, el("span", "note", r.credit));
    b.onclick = run(async () => {
      await api(`/api/hardware/${target.id}/photos`, "POST", {title: r.title});
      await hwSaved(target.id);
      box.replaceChildren(); showPhoto(); toast(_t("Foto opgeslagen"));
    });
    return b;
  }));
  if (!found.results.length) box.append(el("p", "note", _t("Niets gevonden. Pas de zoekterm aan, of upload zelf een foto.")));
}
$("#hwfind").onclick = run(findPhoto);
$("#hwscan").onclick = run(() => scanInto(hwform.barcode, hwform.elements.name.value || _t("dit item")));
$("#hwphotoq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(findPhoto)(); } };
$("#hwfile").onchange = run(async e => {
  const file = e.target.files[0];
  if (!file) return;
  await api(`/api/hardware/${item.id}/cover`, "PUT", await shrink(file));
  await hwSaved(item.id); showPhoto(); toast(_t("Foto opgeslagen"));
});
$("#hwphotodel").onclick = run(async () => {
  await api(`/api/hardware/${item.id}/cover`, "DELETE");
  await hwSaved(item.id); showPhoto();
});

async function changeHwList() {
  try { localStorage.setItem("hwlist", $("#hwpick").value); } catch {}
  await loadHardware();
}
$("#hwpick").onchange = run(changeHwList);
$("#tab-hw").onclick = run(async () => { showTab("hw"); await loadHardware(); });
$("#hwadd").onclick = () => hwHome === "wish" ? openItem(null) : openHardware(null);
$("#hwq").oninput = renderHardware;
$("#hwkind").onchange = $("#hwplatform").onchange = $("#hwstatus").onchange = $("#hwbarcode").onchange = $("#hwvalue").onchange = renderHardware;
$("#hwfilterbutton").onclick = () => {
  const open = $("#hwmore").hidden;
  $("#hwmore").hidden = !open;
  $("#hwfilterbutton").setAttribute("aria-expanded", open);
};
