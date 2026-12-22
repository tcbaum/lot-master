/* Lot Master service worker: notifications only.
   It has no fetch handler and stores nothing on purpose, so the app always loads the way it would without it.
   Don't add caching here: a mistake can leave phones stuck on an old version. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

self.addEventListener('push', e => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch (_) { m = {}; }
  // iPhone turns notifications off for an app that receives one and shows nothing, so always show something
  e.waitUntil(self.registration.showNotification(m.title || 'Lot Master', {
    body: m.body || 'Open Lot Master to see what’s new.',
    tag: m.tag || undefined,
    data: { alert: m.alert || null },   // which alert to open when it's tapped
    icon: 'icons/icon-192.png'
  }));
});

self.addEventListener('notificationclick', e => {
  e.notification.close();
  const id = (e.notification.data && e.notification.data.alert) || null;
  e.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    const app = open.find(c => new URL(c.url).pathname.endsWith('/lot-master.html')) || open[0];
    if (app) { try { if (id) app.postMessage({ lmAlert: id }); return await app.focus(); } catch (_) { /* fall through and open it */ } }
    return self.clients.openWindow('lot-master.html' + (id ? '?alert=' + encodeURIComponent(id) : ''));
  })());
});
