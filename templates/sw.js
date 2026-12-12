const CACHE_VERSION = "smartkids-v4";
const SHELL_CACHE = `${CACHE_VERSION}-shell`;
const RUNTIME_CACHE = `${CACHE_VERSION}-runtime`;
const PAGE_CACHE = "smartkids-runtime-pages";

// Public, non-redirecting URLs & core static assets (never login-protected routes!)
const PRECACHE_URLS = [
  "/",
  "/smarttube/",
  "/financeliteracy/",
  "/cbt/",
  "/offline/",
  "/manifest.json",
  "/static/css/style.css",
  "/static/js/main.js",
  "/static/js/offline_queue.js",
  "/static/js/cbt_offline_exam.js",
  "/static/image/smartkids_logo.jpeg",
  "/static/image/smartcbt.jpeg",
  "/static/image/icon-192.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL_CACHE).then(async (cache) => {
      for (const url of PRECACHE_URLS) {
        try {
          const response = await fetch(url, { cache: "reload", credentials: "same-origin" });
          if (response.ok && response.type === "basic" && !response.redirected) {
            await cache.put(url, response);
          }
        } catch (err) {
          // Skip failed or redirected route instead of aborting the entire install
        }
      }
    })
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter(
            (key) =>
              key !== SHELL_CACHE &&
              key !== RUNTIME_CACHE &&
              key !== PAGE_CACHE
          )
          .map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const { request } = event;

  // Never intercept non-GET requests or cross-origin media streams (e.g., Cloudinary video)
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // 1. HTML page navigations (launching the installed PWA or opening routes offline)
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok && !response.redirected) {
            const copyForRuntime = response.clone();
            const copyForPages = response.clone();
            caches.open(RUNTIME_CACHE).then((cache) => {
              cache.put(request, copyForRuntime).catch(() => {});
            });
            caches.open(PAGE_CACHE).then((cache) => {
              cache.put(url.pathname, copyForPages).catch(() => {});
            });
          }
          return response;
        })
        .catch(async () => {
          const pageCache = await caches.open(PAGE_CACHE);
          const cachedPage =
            (await pageCache.match(request, { ignoreSearch: true })) ||
            (await pageCache.match(url.pathname)) ||
            (await caches.match(request, { ignoreSearch: true })) ||
            (await caches.match(url.pathname)) ||
            (await caches.match("/")) ||
            (await caches.match("/offline/"));
          return cachedPage || new Response("Offline", { status: 503 });
        })
    );
    return;
  }

  // 2. HTMX partial GET requests & JSON/data endpoints: Network-first with cache fallback
  const isHtmx = request.headers.get("HX-Request") === "true";
  if (isHtmx || url.pathname.startsWith("/cbt/") || url.pathname.startsWith("/club/")) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok && response.type === "basic" && !response.redirected) {
            const copy = response.clone();
            caches.open(RUNTIME_CACHE).then((cache) => cache.put(request, copy).catch(() => {}));
          }
          return response;
        })
        .catch(async () => {
          const cached =
            (await caches.match(request)) ||
            (await caches.match(request, { ignoreSearch: true }));
          return (
            cached ||
            new Response("", {
              status: 204,
              statusText: "Cached Offline Fallback",
            })
          );
        })
    );
    return;
  }

  // 3. Static files & same-origin assets: Cache-first with background update (never return HTML for JS/CSS/images)
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached;
      return fetch(request)
        .then((response) => {
          if (response.ok && response.type === "basic") {
            const copy = response.clone();
            caches.open(RUNTIME_CACHE).then((cache) => cache.put(request, copy).catch(() => {}));
          }
          return response;
        })
        .catch(() => new Response("", { status: 504, statusText: "Asset Offline" }));
    })
  );
});