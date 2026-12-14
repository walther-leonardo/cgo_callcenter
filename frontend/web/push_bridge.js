'use strict';
// A separate scope keeps Flutter's offline worker independent of push registration.
window.cgoPushPermission = async function () {
  if (!window.isSecureContext || !('serviceWorker' in navigator) ||
      !('PushManager' in window) || !('Notification' in window)) return false;
  return (await Notification.requestPermission()) === 'granted';
};
window.cgoPushSubscribe = async function (publicKey) {
  const bytes = Uint8Array.from(atob(publicKey.replace(/-/g, '+').replace(/_/g, '/') +
      '='.repeat((4 - publicKey.length % 4) % 4)), c => c.charCodeAt(0));
  const registration = await navigator.serviceWorker.register('cgo-push-sw.js', {scope: 'cgo-push/'});
  await new Promise((resolve, reject) => {
    if (registration.active) return resolve();
    const worker = registration.installing || registration.waiting;
    if (!worker) return reject(new Error('worker unavailable'));
    worker.addEventListener('statechange', () => {
      if (worker.state === 'activated') resolve();
      if (worker.state === 'redundant') reject(new Error('worker unavailable'));
    });
  });
  let subscription = await registration.pushManager.getSubscription();
  if (subscription) {
    // Rotated VAPID keys require a fresh browser subscription.
    const old = new Uint8Array(subscription.options.applicationServerKey || []);
    if (old.length !== bytes.length || old.some((value, i) => value !== bytes[i])) {
      await subscription.unsubscribe(); subscription = null;
    }
  }
  subscription = subscription || await registration.pushManager.subscribe({
    userVisibleOnly: true, applicationServerKey: bytes
  });
  return JSON.stringify(subscription.toJSON());
};
window.cgoPushCurrent = async function () {
  if (!('serviceWorker' in navigator)) return '';
  const registration = await navigator.serviceWorker.getRegistration(new URL('cgo-push/', document.baseURI));
  const subscription = registration && await registration.pushManager.getSubscription();
  return subscription ? subscription.endpoint : '';
};
window.cgoPushDisable = async function () {
  if (!('serviceWorker' in navigator)) return;
  const registration = await navigator.serviceWorker.getRegistration(new URL('cgo-push/', document.baseURI));
  const subscription = registration && await registration.pushManager.getSubscription();
  if (subscription) await subscription.unsubscribe();
};
window.cgoPushStatus = async function () {
  const registration = 'serviceWorker' in navigator && await navigator.serviceWorker.getRegistration(new URL('cgo-push/', document.baseURI));
  const subscription = registration && await registration.pushManager.getSubscription();
  const notifications = registration ? await registration.getNotifications() : [];
  return JSON.stringify({permission: 'Notification' in window ? Notification.permission : 'unsupported',
    subscribed: !!subscription, active: !!(registration && registration.active), displayed: notifications.length});
};
window.cgoPushLocalTest = async function () {
  if (!('Notification' in window) || Notification.permission !== 'granted') throw new Error('Permission required');
  const registration = await navigator.serviceWorker.getRegistration(new URL('cgo-push/', document.baseURI));
  if (!registration || !registration.active) throw new Error('Registration required');
  await registration.showNotification('CGO · Prueba local', {
    body: 'Prueba de visualización en este dispositivo.', tag: 'cgo-local-display-test'
  });
};
