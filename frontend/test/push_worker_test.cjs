const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
function worker() {
  const handlers = {}, notifications = [];
  const self = {addEventListener: (event, handler) => handlers[event] = handler,
    location: new URL('https://cgo.example/cgo-push-sw.js'),
    registration: {showNotification: async (title, options) => notifications.push({title, ...options})}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../web/cgo-push-sw.js'), 'utf8'), {self, URL});
  return {handlers, notifications};
}
test('worker renders fixed aggregate fields and ignores supplied financial/body/link fields', async () => {
  const {handlers, notifications} = worker(); let work;
  handlers.push({data: {json: () => ({event:'operational_summary', unit:'autos',
    counts:{agenda:42, hoy:10, manana:12, futuro:20}, tag:'a'.repeat(32),
    body:'PRIVATE IDENTITY S/999', url:'https://evil.invalid/'})}, waitUntil: promise => work = promise});
  await work;
  assert.equal(notifications.length, 1);
  assert.equal(notifications[0].body, 'Agenda: 42 · Hoy: 10 · Mañana: 12 · D+2: 20');
  assert.equal(JSON.stringify(notifications).includes('PRIVATE'), false);
  assert.equal(notifications[0].data.url, 'https://cgo.example/');
});
test('worker rejects malformed counts, unknown events and invalid units', () => {
  const {handlers, notifications} = worker();
  for (const data of [{unit:'shared',event:'technical_alert'}, {unit:'autos',event:'commission'},
      {unit:'motos',event:'operational_summary',counts:{agenda:-1,hoy:0,manana:0,futuro:0}},
      {unit:'autos',event:'operational_summary',counts:{agenda:'999',hoy:0,manana:0,futuro:0}}]) {
    handlers.push({data:{json:()=>data},waitUntil:()=>assert.fail('Unexpected notification')});
  }
  assert.equal(notifications.length, 0);
});
test('technical alert uses fixed direction only', async () => {
  const {handlers, notifications} = worker(); let work;
  handlers.push({data:{json:()=>({unit:'motos', event:'technical_alert', body:'secret'})},waitUntil:p=>work=p});
  await work;
  assert.equal(notifications[0].body, 'Revise el estado de integraciones en CGO.');
});
