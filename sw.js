// 오프라인에서도 앱이 열리도록 앱 파일만 캐시한다. 동기화 요청(Supabase)은 캐시하지 않는다.
const CACHE = 'workcal-v59';
const ASSETS = ['./', './index.html', './config.js', './vendor/codemirror.js', './vendor/read-excel-file.min.js', './vendor/contacts-template.xlsx', './manifest.webmanifest', './icons/icon.svg', './icons/icon-192.png', './icons/icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  // 네트워크 우선(업데이트 바로 반영), 오프라인이면 캐시
  e.respondWith(
    fetch(req, { cache: 'no-cache' }).then(res => {      // 브라우저 HTTP 캐시에 옛 파일이 남지 않게 매번 서버에 확인
      if (res.ok){ const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
      return res;
    }).catch(() => caches.match(req, { ignoreSearch: true }).then(r => r || caches.match('./index.html')))
  );
});
