'use strict';

const CACHE = 'marley-20',
  FILES = [
    '/',
    'style.css',
    'read.js',
    'start.js',
    'app.js',
    'smart.js',
    'account.js',
    'solve.js',
    'plan.js',
    'views.js',
    'today.js',
    'mail.js',
    'tour.js',
    'icon.svg',
    'fell.woff2',
    'sans400.woff2',
    'sans500.woff2',
    'sans700.woff2',
    'courier.woff2',
  ];
const good = (r) => r.status === 200 && r.type === 'basic' && !r.redirected;
self.addEventListener('install', (e) => {
  self.skipWaiting();
  e.waitUntil(
    caches.open(CACHE).then((c) =>
      Promise.all(
        FILES.map((f) =>
          fetch(f, { cache: 'reload' })
            .then((r) => good(r) && c.put(f, r))
            .catch(() => {})
        )
      )
    )
  );
});
self.addEventListener('activate', (e) =>
  e.waitUntil(
    caches
      .keys()
      .then((ks) =>
        Promise.all(
          ks
            .filter((k) => k.startsWith('marley-') && k !== CACHE && k !== 'marley-shared')
            .map((k) => caches.delete(k))
        )
      )
      .then(() => clients.claim())
  )
);
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url);
  if (u.origin !== location.origin) return;
  if (e.request.method === 'POST' && u.pathname === '/share') return e.respondWith(keep(e.request));
  if (e.request.method !== 'GET' || /^\/(api|readers|healthz)|\.mp4$/.test(u.pathname)) return;
  const key = e.request.mode === 'navigate' && !u.pathname.endsWith('.html') ? '/' : u.pathname;

  e.respondWith(
    (async () => {
      const c = await caches.open(CACHE),
        had = await c.match(key),
        net = fetch(e.request).then((r) => {
          if (good(r)) c.put(key, r.clone());
          return r;
        });
      if (!had) return net;
      return Promise.race([
        net.catch(() => had),
        new Promise((ok) => setTimeout(() => ok(had.clone()), 5000)),
      ]);
    })()
  );
});
async function keep(request) {
  const f = await request.formData(),
    c = await caches.open('marley-shared'),
    words = ['title', 'text', 'url']
      .map((k) => f.get(k))
      .filter(Boolean)
      .join('\n');
  let n = 0;
  for (const x of f.getAll('files'))
    if (x && x.size)
      await c.put(
        `/shared/${n++}`,
        new Response(x, {
          headers: {
            'X-Name': encodeURIComponent(x.name || 'Photo'),
            'Content-Type': x.type || 'application/octet-stream',
          },
        })
      );
  if (!n && words) await c.put('/shared/text', new Response(words));
  return Response.redirect('/?shared', 303);
}
