"use strict";
// Meerdere games tegelijk aanpassen. De keuze zelf ('selection') staat in app.js.
function updateBulk() {
  const on = selection !== null;
  $("#bulkbar").hidden = !on || $("#collection").hidden;
  $("#selectbutton").textContent = on ? _t("Klaar met selecteren") : _t("☑ Selecteren");
  if (!on) return;
  $("#bulkcount").textContent = _t("{0} {1} gekozen", selection.size, selection.size === 1 ? _t("exemplaar") : _t("exemplaren"));
  $("#bulkedit").disabled = !selection.size;
}
function setSelecting(on) {
  if (on === (selection !== null)) return updateBulk();
  selection = on ? new Set() : null;
  redraw();
  updateBulk();
}
$("#selectbutton").onclick = () => setSelecting(selection === null);
$("#bulkdone").onclick = () => setSelecting(false);
$("#bulkall").onclick = () => {
  shown.forEach(t => t.found.forEach(g => g.can_edit && selection.add(g.id)));
  redraw();
  updateBulk();
};
$("#bulknone").onclick = () => { selection.clear(); redraw(); updateBulk(); };
$("#bulkedit").onclick = () => {
  const form = $("#bulkform");
  form.reset();
  $("#bulklocations").replaceChildren(...values("location").map(v => new Option(v, v)));
  form.completion.replaceChildren(new Option(_t("Niet wijzigen"), ""),
    ...Object.entries(STATUS).map(([value, label]) => new Option(label, value)));
  // Verplaatsen kan alleen als alle gekozen games van jezelf zijn.
  const own = games.filter(g => selection.has(g.id)).every(g => g.own);
  form.list_id.replaceChildren(new Option(_t("Niet verplaatsen"), ""),
    ...(own ? ownLists("games").map(l => new Option(l.name, l.id)) : []));
  $("#bulktitle").textContent = $("#bulkcount").textContent;
  $("#bulk").showModal();
};
$("#bulkform").onsubmit = run(async e => {
  e.preventDefault();
  const form = e.target, changes = {};
  if (form.clear.checked) changes.location = "";
  else if (form.location.value.trim()) changes.location = form.location.value;
  if (form.completion.value) changes.completion = form.completion.value;
  if (form.list_id.value) changes.list_id = +form.list_id.value;
  if (!Object.keys(changes).length) return toast(_t("Kies eerst wat je wilt wijzigen."));
  if (!confirm(_t("{0} exemplaren aanpassen?", selection.size))) return;
  const r = await api("/api/games/bulk", "POST", {ids: [...selection], changes});
  $("#bulk").close();
  selection = null;
  await load();
  await loadLists();
  updateBulk();
  toast(`${r.changed} exemplaren aangepast`);
});
