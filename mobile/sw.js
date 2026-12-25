/* 低位优选 PWA service worker：离线壳 + 数据网络优先 */
const CACHE = 'lowprice-quality-v1.0.0';
const SHELL = ['./','./index.html','./style.css','./app.js','./data.js','./data.json','./manifest.webmanifest','./icons/icon-192.png','./icons/icon-512.png','./icons/icon-maskable-512.png','./icons/apple-touch-icon.png'];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('lowprice-quality-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const isData = url.pathname.endsWith('/data.json') || url.pathname.endsWith('/data.js');
  if (isData) {
    // 网络优先：拿到新数据就更新本地缓存；断网时退回上次缓存
    event.respondWith(fetch(req, {cache:'no-store'}).then(res => {
      if (res && res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(isData && url.pathname.endsWith('/data.json') ? './data.json' : req, copy)); }
      return res;
    }).catch(() => caches.match(req, {ignoreSearch:true}).then(hit => hit || caches.match('./data.json'))));
    return;
  }
  // 应用壳缓存优先，后台更新
  event.respondWith(caches.match(req, {ignoreSearch:true}).then(hit => hit || fetch(req).then(res => {
    if (res && res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
    return res;
  })));
});
