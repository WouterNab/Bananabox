"use strict";
// De terugknop (of veeg) van je telefoon sluit eerst wat open staat, in plaats van de site te verlaten.
const opened = [];  // open vensters, in volgorde van openen
let goingBack = false;

// Alles wat je met "terug" dichtdoet, van onder naar boven.
function layers() {
  for (let i = opened.length - 1; i >= 0; i--) if (!opened[i].open) opened.splice(i, 1);
  for (const d of $$("dialog[open]")) if (!opened.includes(d)) opened.push(d);
  const found = [];
  if (home === "wish") found.push(() => run(setHome)("games"));
  if (tabNow !== "collection") found.push(() => $("#tab-collection").click());
  if (tabNow === "hw" && hwHome === "wish") found.push(() => run(setHwHome)("items"));
  // Op een telefoon gaat 'terug' eerst van een onderdeel naar de lijst met instellingen.
  if (!$("#settings").hidden && !$("#settingsback").hidden && matchMedia("(max-width:700px)").matches)
    found.push(closeSection);
  return found.concat(opened.map(d => () => d.close()));
}
// Houd de geschiedenis even diep als het aantal lagen.
function syncHistory() {
  if (goingBack) return;
  const want = layers().length, have = history.state?.depth || 0;
  for (let depth = have + 1; depth <= want; depth++) history.pushState({depth}, "");
  if (want < have) { goingBack = true; history.go(want - have); }
}
addEventListener("popstate", () => {
  if (goingBack) { goingBack = false; syncHistory(); return; }  // zelf teruggestapt
  const depth = history.state?.depth || 0, open = layers();
  if (open.length > depth) open.slice(depth).reverse().forEach(close => close());
  else if (open.length < depth) history.replaceState({depth: open.length}, "");  // vooruit: niets heropenen
});
history.replaceState({depth: 0}, "");
new MutationObserver(syncHistory).observe(document.body,
  {subtree: true, attributes: true, attributeFilter: ["open", "hidden"]});
