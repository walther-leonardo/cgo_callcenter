'use strict';
self.addEventListener('push', event => {
  // Render only predefined aggregate fields, never a server-supplied title/body/URL.
  let data;
  try { data = event.data.json(); } catch (_) { return; }
  if (!data || !['autos', 'motos'].includes(data.unit)) return;
  let body;
  if (data.event === 'operational_summary') {
    const counts = data.counts;
    if (!counts || !['agenda', 'hoy', 'manana', 'futuro'].every(
        key => Number.isSafeInteger(counts[key]) && counts[key] >= 0)) return;
    body = `Agenda: ${counts.agenda} · Hoy: ${counts.hoy} · Mañana: ${counts.manana} · D+2: ${counts.futuro}`;
  } else if (data.event === 'technical_alert') {
    body = 'Revise el estado de integraciones en CGO.';
  } else return;
  const tag = typeof data.tag === 'string' && /^[a-f0-9]{32}$/.test(data.tag) ? data.tag : 'cgo';
  event.waitUntil(self.registration.showNotification(`CGO · ${data.unit === 'autos' ? 'Autos' : 'Motos'}`, {
    body, tag, data: {url: new URL('./', self.location.href).href}
  }));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const home = new URL('./', self.location.href).href;
  event.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(async windows => {
    const existing = windows.find(client => new URL(client.url).origin === self.location.origin);
    if (existing) return existing.focus();
    return self.clients.openWindow(home);
  }));
});
