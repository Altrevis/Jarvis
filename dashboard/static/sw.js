// sw.js — the service worker of the JARVIS phone app.
//
// The rule of the app: it only runs while JARVIS runs on the PC. So the app
// itself is NEVER cached — every page comes from the PC. What is kept here is
// only what the "PC offline" screen needs to show itself (the page, its
// style, its fonts, the icon), so a launch with the PC off lands on that
// screen instead of the browser's error, and opens the app once the PC is back.
//
// Bump VERSION when this list changes: the old cache is then deleted.

const VERSION = 'jarvis-offline-v1';
const OFFLINE = '/offline';
const KEEP = [
  OFFLINE,
  '/static/hud.css',
  '/static/fonts/Rajdhani-600.ttf',
  '/static/fonts/Rajdhani-700.ttf',
  '/static/fonts/Inter-400.ttf',
  '/static/fonts/Inter-600.ttf',
  '/icons/icon-192.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then((cache) => cache.addAll(KEEP))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Refreshes the kept copy of the offline screen, so it follows a colour or
// theme change made on the PC.
function refreshOffline() {
  return caches.open(VERSION).then((cache) => cache.add(OFFLINE)).catch(() => {});
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Pages: always from the PC. No answer → the offline screen.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => { event.waitUntil(refreshOffline()); return res; })
        .catch(() => caches.match(OFFLINE).then((res) => res || new Response(
          'PC hors ligne — lance JARVIS sur ton PC.',
          { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } })))
    );
    return;
  }

  // What the offline screen uses: from the PC when it answers (and the copy
  // updated), from the cache when it does not.
  if (KEEP.includes(url.pathname)) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            event.waitUntil(caches.open(VERSION).then((cache) => cache.put(req, copy)));
          }
          return res;
        })
        .catch(() => caches.match(req))
    );
  }
  // Everything else (API, WebSocket, uploads) goes to the network untouched.
});
