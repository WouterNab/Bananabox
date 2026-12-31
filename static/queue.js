"use strict";
// Offline wijzigen: wat niet verstuurd kan worden blijft op dit toestel tot er weer verbinding is.
const QUEUE_KEY = "queue:" + document.body.dataset.user;  // per account
const OFFLINE_FIELDS = {completion: _t("Status"), location: _t("Locatie"), loaned_to: _t("Uitgeleend aan"),
  date_loaned: _t("Uitgeleend op"), date_completed: _t("Uitgespeeld op"), playing: _t("Aan het spelen"),
  rating: _t("Sterren"), remarks: _t("Opmerking")};
const changeId = () => crypto.randomUUID ? crypto.randomUUID() : Date.now() + "-" + Math.random().toString(36).slice(2);
let memoryQueue = [], sending = false;

function queued() {
  try { return JSON.parse(localStorage.getItem(QUEUE_KEY)) || []; } catch { return memoryQueue; }
}
function keep(items) {
  memoryQueue = items;
  try { localStorage.setItem(QUEUE_KEY, JSON.stringify(items)); } catch {}
  showQueue();
}
const saved = () => toast(_t("Bewaard op dit toestel. Wordt verstuurd zodra er verbinding is."));

// Iets nieuws (game of wens). Het kenmerk voorkomt dat het twee keer aankomt.
async function createOrQueue(url, body, label) {
  const id = changeId();
  try { await api(url, "POST", body, {"X-Change-Id": id}); return true; }
  catch (e) {
    if (!e.offline) throw e;
    keep([...queued(), {id, url, method: "POST", body, label}]);
    saved();
    return false;
  }
}
const same = (field, a, b) => field === "playing" ? Boolean(a) === Boolean(b) : String(a ?? "") === String(b ?? "");

function queueEdit(game, changes) {
  const items = queued();
  let item = items.find(i => i.gameId === game.id);
  if (!item) {
    item = {id: changeId(), url: "/api/games/" + game.id, method: "PATCH", gameId: game.id,
      body: {changes: {}, base: {}}, label: `${game.title} (${game.platform})`};
    items.push(item);
  }
  for (const [field, value] of Object.entries(changes)) {
    // 'base' is wat er op de server stond toen je begon; daarmee zien we of een ander toestel iets wijzigde.
    if (!(field in item.body.base)) item.body.base[field] = game[field] ?? null;
    item.body.changes[field] = value;
    game[field] = value;
  }
  delete item.conflict;
  delete item.error;
  keep(items);
  saved();
}
// Een game aanpassen met knoppen zoals sterren of 'aan het spelen'. Geeft false als het wacht.
async function updateGame(game, changes) {
  try {
    await api("/api/games/" + game.id, "PUT", {...game, ...changes});
    keep(queued().filter(i => i.gameId !== game.id));  // zat al in wat net is opgeslagen
    Object.assign(game, changes);
    return true;
  } catch (e) {
    if (!e.offline) throw e;
    const other = Object.keys(changes).filter(f => !(f in OFFLINE_FIELDS));
    if (other.length) throw new Error(_t("Dit kan alleen als je online bent."));
    queueEdit(game, changes);
    return false;
  }
}
// Wat nog wacht alvast laten zien in de collectie.
function overlayQueue(list) {
  const edits = new Map(queued().filter(i => i.gameId).map(i => [i.gameId, i]));
  list.forEach(g => {
    const item = edits.get(g.id);
    if (item) Object.assign(g, item.body.changes);
  });
}

async function sendQueue() {
  if (sending || !queued().length) return;
  sending = true;
  let done = 0;
  try {
    for (const item of queued()) {
      if (item.conflict || item.error) continue;
      let r;
      try {
        r = await fetch(item.url, {method: item.method, body: JSON.stringify(item.body),
          headers: {"X-CSRF-Token": csrf, "X-Change-Id": item.id, "Content-Type": "application/json"}});
      } catch { break; }
      if (r.status === 401 || r.status >= 500) break;  // later nog eens
      const data = await r.json().catch(() => ({}));
      if (data.expired) break;  // eerst de pagina verversen
      const items = queued(), now = items.find(i => i.id === item.id);
      if (!now) continue;
      // Intussen weer iets aan veranderd: dan nog een ronde.
      const changed = JSON.stringify(now.body) !== JSON.stringify(item.body);
      if (r.ok) {
        done++;
        if (changed) Object.assign(now.body.base, item.body.changes);
        else items.splice(items.indexOf(now), 1);
      } else if (r.status === 409 && data.conflict) now.conflict = data.conflict;
      else now.error = data.error || _t("Niet gelukt (") + r.status + ")";
      keep(items);
    }
  } finally { sending = false; }
  if (done) {
    toast(done === 1 ? _t("1 wijziging verstuurd") : _t("{0} wijzigingen verstuurd", done));
    await load();
    await loadLists();
    if (!$("#wishpage").hidden) await showList();
  }
}

const shownValue = (field, value) => field === "completion" ? STATUS[value] || value || "-"
  : field === "playing" ? (value ? _t("ja") : _t("nee")) : value || "-";

function showQueue() {
  const items = queued(), button = $("#pending");
  const problems = items.filter(i => i.conflict || i.error).length;
  button.hidden = !items.length;
  button.textContent = problems
    ? (problems > 1 ? _t("⚠ {0} wijzigingen vragen aandacht", problems) : _t("⚠ 1 wijziging vraagt aandacht"))
    : (items.length > 1 ? _t("⏳ {0} wijzigingen wachten", items.length) : _t("⏳ 1 wijziging wacht"));
  $("#queueitems").replaceChildren(...items.map(item => {
    const li = el("li");
    const changes = item.gameId ? Object.entries(item.body.changes)
      .map(([f, v]) => `${OFFLINE_FIELDS[f]}: ${shownValue(f, v)}`).join(" · ")
      : item.url.includes("/items") ? _t("Op de wishlist") : _t("Nieuwe game");
    li.append(el("strong", null, item.label), el("span", "note", changes));
    const buttons = el("span", "searchrow");
    const button = (text, action) => {
      const b = el("button", null, text);
      b.type = "button";
      b.onclick = run(action);
      buttons.append(b);
    };
    const others = () => queued().filter(i => i.id !== item.id);
    if (item.conflict) {
      li.append(el("span", "error", _t("Intussen ergens anders gewijzigd. Daar staat nu: ") +
        Object.entries(item.conflict).map(([f, v]) => `${OFFLINE_FIELDS[f]}: ${shownValue(f, v)}`).join(" · ")));
      button(_t("Mijn versie"), async () => {
        const all = queued(), mine = all.find(i => i.id === item.id);
        Object.assign(mine.body.base, mine.conflict);
        delete mine.conflict;
        keep(all);
        await sendQueue();
      });
      button(_t("Andere versie houden"), async () => { keep(others()); await load(); });
    } else {
      if (item.error) li.append(el("span", "error", item.error));
      button(_t("Weggooien"), async () => {
        if (!confirm(_t("Deze wijziging niet versturen?"))) return;
        keep(others());
        await load();
      });
    }
    li.append(buttons);
    return li;
  }));
  if (!items.length && $("#queue").open) $("#queue").close();
}
$("#pending").onclick = () => { showQueue(); $("#queue").showModal(); };
addEventListener("online", run(sendQueue));
document.addEventListener("visibilitychange", () => { if (!document.hidden) run(sendQueue)(); });
setInterval(() => { if (!document.hidden) run(sendQueue)(); }, 20000);
showQueue();
