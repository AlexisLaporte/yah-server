// Le service worker de yah : il reçoit les notifications poussées par yah (yah/push.py) et ouvre le
// message dans la boîte quand on touche la notification. Il ne touche à aucune requête.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('push', (event) => {
  const data = event.data ? event.data.json() : {};
  const url = typeof data.url === 'string' && data.url.startsWith('/') ? data.url : '/a-faire';
  event.waitUntil(self.registration.showNotification(data.title || 'yah', {
    body: data.body || '', tag: data.tag, data: { url }, icon: '/icon-192.png', badge: '/icon-192.png',
  }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL((event.notification.data && event.notification.data.url) || '/a-faire', self.location.origin).href;
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((windows) => {
    const open = windows.find((one) => one.url === url);
    return open ? open.focus() : self.clients.openWindow(url);
  }));
});
