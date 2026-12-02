self.addEventListener("push", event => {
  const payload = event.data?.json() || {};
  event.waitUntil(self.registration.showNotification(
    payload.title || "MindPulse", { body: payload.body, icon: "/assets/mark.svg", tag: "mindpulse-checkin" }
  ));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    if (windows.length) return windows[0].focus();
    return self.clients.openWindow("/");
  })());
});
