// Notification clicks only. Never cache authenticated requests or intercept fetches.
self.addEventListener('notificationclick', event => {
  const { id, branch } = event.notification.data || {};
  if (!/^\d+$/.test(id)) return;
  const url = new URL('/', self.location.origin);
  url.searchParams.set('tab','roasting');
  if (/^\d+$/.test(branch)) url.searchParams.set('location',branch);
  url.hash = 'batch-' + id;
  event.notification.close();
  event.waitUntil(self.clients.openWindow(url.href));
});
