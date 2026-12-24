"use strict";
// Hardware-tabblad. Gebruikt de hulpfuncties uit app.js.
let hardware = [], item = null;
const hwform = $("#hwform");

async function loadHardware() {
  hardware = await api("/api/hardware");
  const select = $("#hwplatform"), old = select.value;
  const platforms = [...new Set(hardware.map(h => h.platform).filter(Boolean))].sort(cmp);
  select.replaceChildren(new Option("Alle platforms", ""), ...platforms.map(p => new Option(p, p)));
  select.value = platforms.includes(old) ? old : "";
  renderHardware();
}
const describe = h => [h.color, h.status, `${h.quantity}x`].filter(Boolean).join(" · ");
function renderHardware() {
  const words = norm($("#hwq").value).split(/\s+/).filter(Boolean);
  const kind = $("#hwkind").value, platform = $("#hwplatform").value, status = $("#hwstatus").value;
  const matches = hardware.filter(h => (!kind || h.kind === kind) && (!platform || h.platform === platform)
    && (!status || h.status === status)
    && words.every(w => tight([h.name, h.platform, h.color, h.kind, h.notes].join(" ")).includes(w)));
  // Zelfde soort, platform, naam en kleur vormen samen één tegel.
  const groups = new Map();
  for (const h of matches) {
    const key = [h.kind, h.platform, h.name, h.color].map(v => tight(v || "")).join("|");
    groups.has(key) ? groups.get(key).push(h) : groups.set(key, [h]);
  }
  const sorted = [...groups.values()].sort((a, b) => cmp(a[0].platform || "", b[0].platform || "")
    || hwKindOrder(a[0]) - hwKindOrder(b[0]) || cmp(a[0].name, b[0].name));
  $("#hwcount").textContent = `${matches.reduce((n, h) => n + h.quantity, 0)} stuks`;
  $("#hwitems").replaceChildren(...sorted.map(hwCard));
  if (!sorted.length) $("#hwitems").append(el("p", "empty", hardware.length ? "Niets gevonden."
    : "Nog geen hardware. Voeg je eerste console toe met + Hardware."));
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
    el("span", "sub", [first.kind, first.color].filter(Boolean).join(" · ")),
    el("span", "status", [...new Set(group.map(h => h.status))].join(", ")));
  b.append(art, info);
  b.onclick = () => group.length > 1 ? hwChoose(group) : openHardware(first);
  return b;
}
function hwRow(h, label) {
  const row = el("button", "duprow");
  row.type = "button";
  row.append(el("span", "name", label), el("span", "sub", describe(h)));
  row.onclick = () => { $("#group").close(); openHardware(h); };
  return row;
}
function hwChoose(group) {
  $("#grouptitle").textContent = [group[0].name, group[0].color].filter(Boolean).join(" · ");
  $("#copies").replaceChildren(...group.map(h => {
    const parent = hardware.find(p => p.id === h.parent_id);
    return hwRow(h, parent ? `Bij ${parent.name}` : h.kind);
  }));
  $("#group").showModal();
}

function hwLocked(locked) {
  $("#hwlock").disabled = $("#hwsave").disabled = $("#hwdelete").disabled = $("#linkadd").disabled = locked;
}
function showPhoto() {
  const img = $("#hwimg");
  img.hidden = $("#hwphotodel").hidden = !item?.photo;
  if (item?.photo) img.src = `/api/hardware/${item.id}/cover?v=${item.photo}`;
  $("#hwcredit").textContent = item?.photo && item.credit ? "Foto: " + item.credit : "";
}
function openHardware(h, preset = {}) {
  item = h;
  hwform.reset();
  const data = h || {kind: "Console", quantity: 1, status: "Werkt", ...preset};
  fillPlatforms(data.platform || "", hwform.platform);
  const consoles = hardware.filter(p => p.kind === "Console" && p.id !== h?.id);
  hwform.parent_id.replaceChildren(new Option("Niet gekoppeld", ""), ...consoles.map(p =>
    new Option([p.name, p.color].filter(Boolean).join(" · "), p.id)));
  for (const input of hwform.elements)
    if (input.name) input.value = data[input.name] ?? "";
  $("#parentrow").hidden = data.kind === "Console";
  $("#hwtitle").textContent = h ? "Hardware bewerken" : "Hardware toevoegen";
  $("#hwdelete").hidden = $("#hwphoto").hidden = !h;
  $("#hwunlockrow").hidden = !h || !editLock;
  $("#hwunlock").checked = false;
  hwLocked(Boolean(h) && editLock);
  $("#hwresults").replaceChildren();
  $("#hwphotoq").value = "";
  showPhoto();
  webLink();
  $("#linked").hidden = !h || h.kind !== "Console";
  if (!$("#linked").hidden)
    $("#linkedlist").replaceChildren(...hardware.filter(c => c.parent_id === h.id)
      .map(c => {
        const row = hwRow(c, `${c.kind}: ${c.name}`);
        row.onclick = () => { $("#hweditor").close(); openHardware(c); };
        return row;
      }));
  if (!$("#hweditor").open) $("#hweditor").showModal();
  $("#hweditor").scrollTop = 0;
}
async function hwSaved(id) {
  await loadHardware();
  item = hardware.find(h => h.id === id);
}
hwform.kind.onchange = () => $("#parentrow").hidden = hwform.kind.value === "Console";
hwform.platform.onchange = newPlatform;
$("#hwunlock").onchange = e => hwLocked(!e.target.checked);
hwform.onsubmit = run(async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(hwform));
  const isNew = !item;
  const saved = await api(isNew ? "/api/hardware" : "/api/hardware/" + item.id, isNew ? "POST" : "PUT", data);
  await hwSaved(saved.id);
  $("#hweditor").close();
  // Na toevoegen direct openblijven, zodat je een foto en controllers kunt toevoegen.
  if (isNew) {
    openHardware(item);
    $("#hwunlock").checked = true;
    hwLocked(false);
  }
  toast("Opgeslagen");
});
$("#hwdelete").onclick = run(async () => {
  if (!confirm(`"${item.name}" verwijderen? Gekoppelde onderdelen blijven bewaard.`)) return;
  await api("/api/hardware/" + item.id, "DELETE");
  $("#hweditor").close();
  await loadHardware();
});
$("#linkadd").onclick = () => {
  const parent = item;
  $("#hweditor").close();
  openHardware(null, {kind: "Controller", platform: parent.platform, parent_id: parent.id});
};
function webLink() {
  const term = $("#hwphotoq").value || [item?.name, item?.platform, item?.color].filter(Boolean).join(" ");
  $("#hwweb").href = "https://www.google.com/search?tbm=isch&q=" + encodeURIComponent(term);
}
$("#hwphotoq").oninput = webLink;
async function findPhoto() {
  const target = item, box = $("#hwresults");
  box.replaceChildren(el("p", "note", "Zoeken…"));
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
      box.replaceChildren(); showPhoto(); toast("Foto opgeslagen");
    });
    return b;
  }));
  if (!found.results.length) box.append(el("p", "note", "Niets gevonden. Pas de zoekterm aan, of upload zelf een foto."));
}
$("#hwfind").onclick = run(findPhoto);
$("#hwphotoq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); run(findPhoto)(); } };
$("#hwfile").onchange = run(async e => {
  const file = e.target.files[0];
  if (!file) return;
  await api(`/api/hardware/${item.id}/cover`, "PUT", await shrink(file));
  await hwSaved(item.id); showPhoto(); toast("Foto opgeslagen");
});
$("#hwphotodel").onclick = run(async () => {
  await api(`/api/hardware/${item.id}/cover`, "DELETE");
  await hwSaved(item.id); showPhoto();
});

$("#tab-hw").onclick = run(async () => { showTab("hw"); await loadHardware(); });
$("#hwadd").onclick = () => openHardware(null);
$("#hwq").oninput = renderHardware;
$("#hwkind").onchange = $("#hwplatform").onchange = $("#hwstatus").onchange = renderHardware;
