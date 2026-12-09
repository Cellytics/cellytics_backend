/*
 * Cellytics offline support for the leader app.
 *
 * - Built assets (/_next/static) never change once built: cache first.
 * - Pages: network first, falling back to the last copy, so the app opens
 *   with no connection.
 * - API calls are never cached here; the app keeps its own copies.
 */

const VERSION = 'cellytics-v2';
const SHELL = ['/app', '/app/report', '/app/history', '/app/members', '/app/profile', '/app/alerts', '/app/login', '/app/pin'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(VERSION).then((cache) => Promise.allSettled(SHELL.map((url) => cache.add(url))))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith('/_next/static/') || url.pathname.startsWith('/icons/')) {
    event.respondWith(
      caches.match(request).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(VERSION).then((cache) => cache.put(request, copy));
            }
            return response;
          })
      )
    );
    return;
  }

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(VERSION).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(async () => {
          const cache = await caches.open(VERSION);
          // Dynamic pages (a report's detail) fall back to the app home.
          return (await cache.match(request, { ignoreSearch: true })) || (await cache.match('/app')) || Response.error();
        })
    );
  }
});
