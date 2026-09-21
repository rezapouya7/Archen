// PATH: /Archen/static/serviceworker.js
/* Safe, minimal service worker for django-pwa
 * - Queue allowed POST/PUT/DELETE when offline
 * - Keep HTML navigations network-first with cache fallback
 * - Make install robust even if some assets 404
 */

// Bump version to invalidate old caches after policy and feature changes
// Bump when static pipeline/CSP changes to force clients to refetch assets
// v18: widen offline coverage and prefetch core pages
const CACHE_NAME = 'archen-static-v18';
const PAGE_CACHE_NAME = 'archen-pages-v8';

// App routes allowed for offline request queueing (same-origin)
const ROUTE_ALLOWLIST = [
  '/',
  '/dashboard',
  '/orders',
  '/inventory',
  '/production_line',
  '/jobs',
  '/reports',
  '/maintenance',
  // Accounting screens should be available offline after a first online visit.
  '/accounting',
  '/users',
];

const QUEUE_ALLOW_ALL = true;

function isAllowedPath(pathname) {
  if (QUEUE_ALLOW_ALL) return true;
  return ROUTE_ALLOWLIST.some(prefix => pathname === prefix || pathname.startsWith(prefix + '/') || (prefix === '/' && pathname === '/'));
}

// Cache HTML pages broadly to enable full offline navigation after first visit.
const PAGE_CACHE_ALLOW_ALL = true;
const PAGE_PREFETCH_URLS = [
  '/',
  '/dashboard/',
  '/orders/',
  '/inventory/',
  '/production_line/',
  '/jobs/',
  '/reports/',
  '/maintenance/',
  '/accounting/',
  '/users/',
  '/admin/',
];

function isPageCacheAllowed(pathname) {
  if (PAGE_CACHE_ALLOW_ALL) return true;
  return isAllowedPath(pathname);
}

// Pages that must never be cached (auth endpoints)
const HTML_BYPASS = ['/users/login', '/users/logout', '/admin/login', '/admin/logout'];
function isHtmlBypass(pathname) {
  return HTML_BYPASS.some(prefix => pathname === prefix || pathname.startsWith(prefix + '/'));
}

// Never queue/bypass auth endpoints; these must hit network immediately
const QUEUE_BYPASS = ['/users/logout', '/users/login', '/admin/login', '/admin/logout'];
function isQueueBypass(pathname) {
  return QUEUE_BYPASS.some(prefix => pathname === prefix || pathname.startsWith(prefix + '/'));
}

// Precache only stable, existing assets and the offline page
// Note: '/offline/' is served by django-pwa using the offline.html template.
const PRECACHE_URLS = [
  // Core app shell
  '/offline/',
  '/manifest.json',
  // Static assets (full project)
  '/static/accounting/dashboard.js',
  '/static/css/app.min.css',
  '/static/css/fallback.css',
  '/static/css/pdf.css',
  '/static/favicon.ico',
  '/static/fonts/Vazirmatn/Vazirmatn-Bold.ttf',
  '/static/fonts/Vazirmatn/Vazirmatn-Bold.woff2',
  '/static/fonts/Vazirmatn/Vazirmatn-Regular.ttf',
  '/static/fonts/Vazirmatn/Vazirmatn-Regular.woff2',
  '/static/icons/999G.png',
  '/static/icons/BG-01.jpg',
  '/static/icons/BG-02.jpg',
  '/static/icons/archen_instagram_qr.png',
  '/static/icons/archen_pattern.png',
  '/static/icons/carpentry_assembly.png',
  '/static/icons/carpentry_cnc_tools.png',
  '/static/icons/carpentry_cutting.png',
  '/static/icons/dashboard_accounting.png',
  '/static/icons/dashboard_inventory.png',
  '/static/icons/dashboard_jobs.png',
  '/static/icons/dashboard_maintenance.png',
  '/static/icons/dashboard_orders.png',
  '/static/icons/dashboard_production_line.png',
  '/static/icons/dashboard_reports.png',
  '/static/icons/dashboard_users.png',
  '/static/icons/default.png',
  '/static/icons/icon-192x192.png',
  '/static/icons/icon-512x512.png',
  '/static/icons/inventory_materials.png',
  '/static/icons/inventory_models.png',
  '/static/icons/inventory_parts.png',
  '/static/icons/inventory_products.png',
  '/static/icons/unit_carpentry.png',
  '/static/icons/unit_packaging.png',
  '/static/icons/unit_painting.png',
  '/static/icons/unit_undercoating.png',
  '/static/icons/unit_upholstery.png',
  '/static/icons/unit_workpage.png',
  '/static/icons/upholstery_sewing.png',
  '/static/icons/upholstery_upholstery.png',
  '/static/js/chart.lite.js',
  '/static/js/chart.lite.v2.js',
  '/static/js/jquery-ui.min.js',
  '/static/js/jquery.min.js',
  '/static/js/select-all-on-focus.js',
  '/static/js/sort.js',
  '/static/js/validation-fa.js',
  '/static/manifest.json',
  '/static/orders/css/persian-datepicker.min.css',
  '/static/orders/css/persian-datepicker.min.css.map',
  '/static/orders/js/persian-date.min.js',
  '/static/orders/js/persian-datepicker.min.js',
  '/static/orders/js/qrcode.min.js',
  '/static/orders/js/qrcodegen.min.js',
  '/static/serviceworker.js',
  // Versioned aliases referenced by templates
  '/static/icons/archen_pattern.png?v=20251012a',
  '/static/js/sort.js?v=20251115a',
  '/static/js/chart.lite.v2.js?v=20251016',
];

// Allowlist of external CDNs we intentionally cache for offline usage
// This keeps Tailwind CDN available after first online visit.
const CDN_ALLOWLIST = [
  // No external CSS in production; keep jQuery CDN as optional future use
  'https://code.jquery.com',
];

async function prefetchPages() {
  const pageCache = await caches.open(PAGE_CACHE_NAME);
  await Promise.all(
    PAGE_PREFETCH_URLS.map(async (path) => {
      try {
        const res = await fetch(path, { cache: 'no-store', credentials: 'same-origin' });
        if (!res || !res.ok || res.type !== 'basic') return;
        if (res.redirected && (res.url.includes('/users/login') || res.url.includes('/admin/login'))) return;
        await pageCache.put(path, res.clone());
      } catch (_) {
        // Ignore prefetch failures; cache will fill during normal use
      }
    })
  );
}

// Install: try to cache known URLs, but don't fail the install if any 404
self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE_NAME);
      await Promise.all(
        PRECACHE_URLS.map(async (url) => {
          try {
            await cache.add(url);
          } catch (_) {
            // Ignore individual precache failures
          }
        })
      );
      try {
        await prefetchPages();
      } catch (e) {
        // Ignore errors during install page prefetch
      }
      self.skipWaiting();
    })()
  );
});

// Activate: cleanup old caches
self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys.map((key) => {
          if (key !== CACHE_NAME && key !== PAGE_CACHE_NAME) return caches.delete(key);
        })
      );
      self.clients.claim();
    })()
  );
});

// Fetch: network-first for HTML navigations to avoid stale pages after POST
// Cache-first only for static assets and allowed CDNs
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  const isSameOrigin = url.origin === self.location.origin;
  const accept = req.headers.get('accept') || '';
  const isHTML = accept.includes('text/html') || req.mode === 'navigate';
  const isStatic = url.pathname.startsWith('/static/') || url.pathname.endsWith('/manifest.json');
  const isAllowedCDN = CDN_ALLOWLIST.some(prefix => req.url.startsWith(prefix));

  // Navigations: network-first → cache fallback (prevents stale after POST/PUT)
  if (isHTML) {
    if (isHtmlBypass(url.pathname)) {
      event.respondWith((async () => {
        try { return await fetch(req, { cache: 'no-store' }); }
        catch (e) {
          const staticCache = await caches.open(CACHE_NAME);
          const offline = await staticCache.match('/offline/');
          if (offline) return offline;
          throw e;
        }
      })());
      return;
    }
    event.respondWith((async () => {
      const pageCache = await caches.open(PAGE_CACHE_NAME);
      const allowCache = isSameOrigin && isPageCacheAllowed(url.pathname);
      try {
        const fresh = await fetch(req, { cache: 'no-store' });
        if (allowCache && fresh && fresh.ok && fresh.type === 'basic') {
          pageCache.put(req, fresh.clone());
        }
        return fresh;
      } catch (e) {
        if (allowCache) {
          const cached = await pageCache.match(req, { ignoreVary: true });
          if (cached) return cached;
        }
        const staticCache = await caches.open(CACHE_NAME);
        const offline = await staticCache.match('/offline/');
        if (offline) return offline;
        throw e;
      }
    })());
    return;
  }

  // Network-first for frequently-changing chart assets (same origin only)
  if (isSameOrigin && (url.pathname.includes('/static/accounting/') || url.pathname.includes('/static/js/chart.lite'))) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      try {
        const fresh = await fetch(req, { cache: 'no-store' });
        if (fresh && fresh.ok) { cache.put(req, fresh.clone()); }
        return fresh;
      } catch (e) {
        const cached = await cache.match(req);
        if (cached) return cached;
        throw e;
      }
    })());
    return;
  }

  // Cache-first for local static files and allowed CDN assets
  if (isStatic || isAllowedCDN) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      const cached = await cache.match(req, { ignoreVary: true });
      if (cached) return cached;
      const fresh = await fetch(req);
      if (fresh && (fresh.ok || fresh.type === 'opaque')) {
        // Store opaque responses too (e.g., no-cors from CDNs)
        cache.put(req, fresh.clone());
      }
      return fresh;
    })());
  }
});

// -------------------------------
// Offline POST queue (Background Sync)
// -------------------------------
// Minimal IndexedDB helpers
const DB_NAME = 'archen-sync-db';
const DB_STORE = 'queue';

function idbOpen() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(DB_STORE)) db.createObjectStore(DB_STORE, { keyPath: 'id', autoIncrement: true });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function queuePut(entry) {
  const db = await idbOpen();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(DB_STORE, 'readwrite');
    tx.objectStore(DB_STORE).add(entry);
    tx.oncomplete = () => resolve(true);
    tx.onerror = () => reject(tx.error);
  });
}

async function queueAll() {
  const db = await idbOpen();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(DB_STORE, 'readonly');
    const req = tx.objectStore(DB_STORE).getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

async function queueDelete(id) {
  const db = await idbOpen();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(DB_STORE, 'readwrite');
    tx.objectStore(DB_STORE).delete(id);
    tx.oncomplete = () => resolve(true);
    tx.onerror = () => reject(tx.error);
  });
}

// Intercept POST/PUT/DELETE for allowed routes to queue when offline
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (!['POST', 'PUT', 'DELETE'].includes(req.method)) return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (!isAllowedPath(url.pathname)) return;
  if (isQueueBypass(url.pathname)) return;

  event.respondWith((async () => {
    try {
      // Try online first
      return await fetch(req);
    } catch (e) {
      // On failure, queue the request body and metadata for later sync
      try {
        const headers = {};
        req.headers.forEach((v, k) => { headers[k] = v; });
        const body = await req.clone().arrayBuffer();
        await queuePut({
          url: req.url,
          method: req.method,
          headers,
          body: body ? Array.from(new Uint8Array(body)) : null,
          ts: Date.now(),
        });
        // Register a background sync if supported
        if ('sync' in self.registration) {
          try { await self.registration.sync.register('archen-sync'); } catch (_) {}
        }
      } catch (_) {}
      // Inform the client that the request is queued
      return new Response('<html lang="fa" dir="rtl"><body style="font-family:sans-serif;padding:1rem"><h1>درخواست شما در صف همگام‌سازی قرار گرفت</h1><p>به محض اتصال اینترنت، عملیات ارسال می‌شود.</p></body></html>', {
        status: 202,
        headers: { 'Content-Type': 'text/html; charset=utf-8' }
      });
    }
  })());
});

async function flushQueue() {
  const entries = await queueAll();
  for (const entry of entries) {
    try {
      const body = entry.body ? new Uint8Array(entry.body) : undefined;
      const res = await fetch(entry.url, {
        method: entry.method,
        headers: entry.headers || {},
        body,
        credentials: 'include',
      });
      if (res && res.ok) await queueDelete(entry.id);
    } catch (_) { /* keep in queue */ }
  }
  // Notify clients (best-effort)
  try {
    const allClients = await self.clients.matchAll({ includeUncontrolled: true });
    allClients.forEach(c => c.postMessage({ type: 'sync-complete' }));
  } catch (_) {}
}

self.addEventListener('sync', (event) => {
  if (event.tag === 'archen-sync') {
    event.waitUntil(flushQueue());
  }
});

self.addEventListener('message', (event) => {
  if (!event || !event.data || !event.data.type) return;
  if (event.data.type === 'sync-queue') {
    event.waitUntil(flushQueue());
    return;
  }
  if (event.data.type === 'prefetch-pages') {
    event.waitUntil(prefetchPages());
  }
});
