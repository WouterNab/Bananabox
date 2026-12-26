"use strict";
// Zorgt dat je collectie ook zonder bereik te bekijken is (zie sw.js).
if ("serviceWorker" in navigator) {
  // Alvast ophalen wat je offline wilt kunnen zien.
  const prime = async () => {
    const files = $$("script[src], link[rel=stylesheet]").map(n => n.getAttribute("src") || n.getAttribute("href"));
    const data = await (await fetch("/api/lists")).json();
    const lists = data.lists.map(l => l.kind === "wishlist" ? `/api/lists/${l.id}/items`
      : `/api/${l.kind === "games" ? "games" : "hardware"}?list=${l.id}`);
    for (const url of ["/", ...files, "/api/games?list=all", "/api/hardware?list=all", ...lists]) await fetch(url);
  };
  navigator.serviceWorker.register("/sw.js").then(() => navigator.serviceWorker.ready).then(() => {
    const start = () => setTimeout(() => prime().catch(() => {}), 2000);
    if (navigator.serviceWorker.controller) start();
    else navigator.serviceWorker.addEventListener("controllerchange", start, {once: true});
  }).catch(() => {});
}
addEventListener("online", () => { $("#offline").hidden = true; run(async () => { await sendQueue(); await load(); })(); });
addEventListener("offline", () => $("#offline").hidden = false);
