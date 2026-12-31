"use strict";
// Offline bekijken: bewaart wat je het laatst hebt geladen, op dit toestel.
const STATIC = "bb-static", DATA = "bb-data";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

const offlineCopy = async response => {
  const headers = new Headers(response.headers);
  headers.set("X-Offline", "1");
  return new Response(await response.blob(), {status: response.status, headers});
};
async function networkFirst(request) {
  const cache = await caches.open(DATA);
  try {
    const response = await fetch(request, {signal: AbortSignal.timeout(20000)});
    // Niet (meer) ingelogd: dan hoort hier niets bewaard te blijven.
    if (response.status === 401 || response.redirected || response.type === "opaqueredirect")
      await caches.delete(DATA);
    else if (response.ok) await cache.put(request.url, response.clone());
    else if (response.status >= 500) {
      const kept = await cache.match(request.url);
      if (kept) return offlineCopy(kept);
    }
    return response;
  } catch (error) {
    const kept = await cache.match(request.url);
    if (kept) return offlineCopy(kept);
    throw error;
  }
}
async function cacheFirst(request, name) {
  const cache = await caches.open(name);
  const kept = await cache.match(request.url);
  if (kept) return kept;
  const response = await fetch(request);
  if (response.ok && !response.redirected) {
    // Een oudere versie van hetzelfde bestand kan weg.
    await cache.delete(request.url, {ignoreSearch: true});
    await cache.put(request.url, response.clone());
  }
  return response;
}
self.addEventListener("fetch", event => {
  const {request} = event, url = new URL(request.url), path = url.pathname;
  if (url.origin !== location.origin) return;
  // Uitloggen of opnieuw inloggen: wis de bewaarde gegevens van de vorige.
  if (path === "/login" || path === "/logout" || path.startsWith("/auth/")) {
    event.waitUntil(caches.delete(DATA));
    return;
  }
  if (request.method !== "GET") return;  // wijzigingen regelt queue.js
  const versioned = url.searchParams.has("v");
  if (path.startsWith("/static/"))
    event.respondWith(versioned ? cacheFirst(request, STATIC) : networkFirst(request));
  else if (path.endsWith("/cover") && versioned) event.respondWith(cacheFirst(request, DATA));
  else if (path === "/" || (path.startsWith("/api/") && !/\/(export|backup|status|search|photos|cover|stats|users|passkeys|link)$/.test(path)))
    event.respondWith(networkFirst(request));
});
