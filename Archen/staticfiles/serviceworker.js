// PATH: /Archen/static/serviceworker.js
/* Safe, minimal service worker for django-pwa
 * - Never queue state-changing requests while offline
 * - Keep HTML navigations network-first without caching authenticated pages
 * - Make install robust even if some assets 404
 */

// Bump version to invalidate old caches after policy and feature changes
// Bump when static pipeline/CSP changes to force clients to refetch assets
// v19: remove unsafe offline write replay and purge cached HTML pages
const CACHE_NAME = 'archen-static-v19';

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
      if (key !== CACHE_NAME) return caches.delete(key);
        })
      );
  // Discard requests queued by older workers so they can never replay later.
  indexedDB.deleteDatabase('archen-sync-db');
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
    event.respondWith((async () => {
      try {
        return await fetch(req, { cache: 'no-store' });
      } catch (e) {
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
