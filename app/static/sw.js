/*
 * 体序 PWA Service Worker
 *
 * 策略：只缓存同源 /static/ 下的 GET 资源（cache-first，命中即返回并后台不更新）。
 * 绝不缓存页面 HTML 与 /api 接口 —— 否则登录态、数据更新会读到旧内容。
 * 升级静态资源时改 CACHE 版本号即可，旧缓存会在 activate 时清除。
 */
const CACHE = 'sh-static-v40';
const STATIC_PREFIX = '/static/';

self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (!url.pathname.startsWith(STATIC_PREFIX)) return;

  event.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const hit = await cache.match(req);
      if (hit) return hit;
      try {
        const res = await fetch(req);
        if (res && res.ok) cache.put(req, res.clone());
        return res;
      } catch (err) {
        return hit || Response.error();
      }
    })
  );
});

