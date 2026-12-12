/**
 * GET /sw.js (the owner's host): the installed app's start from the phone itself (12 Dec 2026: its 1 MB page had to come over the
 * network before anything showed: a white screen for 1 s on a good route, 4-70 s on a bad one). The page keeps its newest copy in the
 * store "iq-page" and registers this script (frontend/index.html pvKeep); this only answers the app's own address with that copy.
 * Everything else — every data file, every API, the sign-in, any other address ("/?in") — goes to the network untouched.
 * Off switch: ship a script that unregisters itself; a phone takes it at its next start.
 */
export const SW = `"use strict";
addEventListener("install", () => skipWaiting());
addEventListener("activate", (e) => e.waitUntil(clients.claim()));
addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.mode !== "navigate" || u.pathname !== "/" || u.search) return;
  e.respondWith(caches.open("iq-page").then((c) => c.match("/")).catch(() => null).then((h) => h || fetch(e.request)));
});
`;
