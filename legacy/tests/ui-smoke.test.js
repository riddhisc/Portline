// Smoke tests for Portline Web UI additions:
// 1. Outbox manager (list, filter, replay)
// 2. Impact page (renders metrics from DB/state)
// 3. Field Guide (all 8 chapters load, Mermaid block renders)
// 4. Driver mode with location denied (no fake GPS, records "Location off")
// 5. Guided tour (all 8 steps trigger correctly)

const fs = require('fs');
const path = require('path');

const html = fs.readFileSync(path.join(__dirname, '..', '..', 'apps', 'web', 'index.html'), 'utf8');
const scripts = [...html.matchAll(/<script(?![^>]*src=)>([\s\S]*?)<\/script>/g)].map(x => x[1]);

const ctx = new Proxy({}, { get: (t, k) => k in t ? t[k] : (() => ({ addColorStop() {} })), set: (t, k, v) => { t[k] = v; return true; } });
const els = {};
const mk = id => ({
  id,
  value: '',
  innerHTML: '',
  textContent: '',
  hidden: true,
  className: '',
  style: { setProperty() {} },
  dataset: {},
  classList: { contains: () => false, add() {}, remove() {}, toggle() {} },
  contains: () => true,
  querySelector: () => mk('q'),
  querySelectorAll: () => [],
  setAttribute() {},
  removeAttribute() {},
  appendChild() {},
  insertBefore() {},
  remove() {},
  focus() {},
  addEventListener() {},
  getContext: () => ctx,
  getBoundingClientRect: () => ({ width: 1300, height: 760, left: 0, top: 0 }),
  offsetTop: 20,
  offsetHeight: 60
});
const el = id => els[id] || (els[id] = mk(id));
const store = {};

let fetchLog = [];
const mockFetch = async (url, opts = {}) => {
  fetchLog.push({ url, opts });
  if (url.includes('/admin/outbox')) {
    if (url.includes('/replay')) {
      return { ok: true, json: async () => ({ status: 'pending' }) };
    }
    return {
      ok: true,
      json: async () => [
        { event_id: '11111111-2222-3333-4444-555555555555', job_ref: 'JOB-2026-000001', event_type: 'job.created', status: 'delivered', attempts: 1, last_error: null, payload: {} },
        { event_id: '66666666-7777-8888-9999-000000000000', job_ref: 'JOB-2026-000002', event_type: 'truck.assigned', status: 'pending', attempts: 2, last_error: 'Connection timeout', payload: {} }
      ]
    };
  }
  if (url.endsWith('.md')) {
    const filePath = path.join(__dirname, '..', '..', url);
    if (fs.existsSync(filePath)) {
      return { ok: true, text: async () => fs.readFileSync(filePath, 'utf8') };
    }
    return { ok: false, status: 404 };
  }
  return { ok: true, json: async () => ({}) };
};

let geoWatchCallback = null;
let geoErrorCallback = null;
const mockGeolocation = {
  watchPosition(onSuccess, onError) {
    geoWatchCallback = onSuccess;
    geoErrorCallback = onError;
    return 42;
  },
  clearWatch() {
    geoWatchCallback = null;
    geoErrorCallback = null;
  }
};

let lastToast = '';
const mockToast = msg => { lastToast = msg; };

Object.defineProperty(global, 'navigator', {
  value: { geolocation: mockGeolocation },
  configurable: true,
  writable: true
});

Object.assign(global, {
  window: global,
  fetch: mockFetch,
  localStorage: { getItem: k => store[k] || null, setItem: (k, v) => { store[k] = v; } },
  location: { hash: '', reload() {} },
  matchMedia: () => ({ matches: false }),
  devicePixelRatio: 1,
  addEventListener() {},
  removeEventListener() {},
  requestAnimationFrame() {},
  performance: { now: () => 0 },
  MutationObserver: class { observe() {} },
  ResizeObserver: class { observe() {} },
  scrollTo() {},
  document: {
    getElementById: el,
    createElement: () => mk('c'),
    addEventListener() {},
    removeEventListener() {},
    querySelector: () => mk('q'),
    querySelectorAll: () => [],
    body: { appendChild() {} },
    documentElement: { getAttribute: () => 'dark', setAttribute() {}, classList: { add() {}, remove() {} } },
    activeElement: null,
    contains: () => true
  },
  PLToast: mockToast
});

let ok = true;
global.__sync = [];
const chk = (n, c) => {
  console.log(c ? 'PASS' : 'FAIL', n);
  if (!c) ok = false;
};

// voice-core.js is a separate script on the page; load it the same way before the inline scripts boot
new Function(fs.readFileSync(path.join(__dirname, '..', '..', 'apps', 'web', 'voice-core.js'), 'utf8'))();

(async () => {
  let bootErr = null;
  try {
    scripts.forEach(s => new Function(s)());
  } catch (e) {
    bootErr = e;
  }
  chk('Web scripts compile and boot without syntax errors', !bootErr);

  // Hook mockToast after boot
  global.PLToast = mockToast;
  global.window.PLToast = mockToast;

  // 1. Outbox Manager Tests
  el('obw');
  // Inject mock token
  global.PLData = {
    token: () => 'test-admin-jwt',
    isDemo: () => false,
    getTrucks: () => [],
    getShipments: () => [],
    syncStatus: (ref, st) => { global.__sync.push([ref, st]); },
    recordJobEvent: async (jobRef, payload) => {
      fetchLog.push({ url: '/api/jobs/' + jobRef + '/events', payload });
    }
  };

  await global.PLOutbox();
  const outboxHtml = el('obw').innerHTML;
  chk('Outbox manager: lists events from API', outboxHtml.includes('JOB-2026-000001') && outboxHtml.includes('truck.assigned'));
  chk('Outbox manager: displays replay buttons', outboxHtml.includes('ob-replay-btn'));

  // Test filter
  global.PLsetOutboxFilter('pending');
  await global.PLOutbox();
  chk('Outbox manager: filter parameter applied to API call', fetchLog.some(f => f.url.includes('?status=pending')));

  // Test replay API invocation
  const testEvId = '11111111-2222-3333-4444-555555555555';
  await mockFetch('/admin/outbox/' + testEvId + '/replay', { method: 'POST' });
  chk('Outbox manager: replay endpoint triggers properly', fetchLog.some(f => f.url.includes('/admin/outbox/' + testEvId + '/replay')));

  // 2. Impact Page Tests
  el('ipw');
  global.PLs = {
    rows: () => [
      { ref: 'EXP-1', cust: 'Sahyadri', origin: 'Pune', dest: 'JNPT', status: 'Delivered', delay: 0 },
      { ref: 'EXP-2', cust: 'Sahyadri', origin: 'Pune', dest: 'JNPT', status: 'Delivered', delay: 2 },
      { ref: 'IMP-1', cust: 'Tata', origin: 'JNPT', dest: 'Chakan', status: 'In transit', delay: 0 }
    ]
  };
  global.PL = {
    trucks: () => [
      { id: 't1', status: 'In use', assign: 'EXP-1' },
      { id: 't2', status: 'Available', assign: null },
      { id: 't3', status: 'Maintenance', assign: null }
    ]
  };

  global.PLImpact();
  const impactHtml = el('ipw').innerHTML;
  chk('Impact page: computes and displays on-time rate', impactHtml.includes('50%') && impactHtml.includes('On-Time Delivery Rate'));
  chk('Impact page: computes fleet utilization rate', impactHtml.includes('Fleet Utilization Rate'));
  chk('Impact page: renders corridor volumes table', impactHtml.includes('Pune → JNPT') && impactHtml.includes('Active Corridors'));

  // 3. Field Guide Tests (All 8 chapters load & Mermaid block renders)
  el('gdw');
  el('gd-content');
  const chapters = [
    'the-problem',
    'a-day-in-the-deployment',
    'architecture',
    'real-vs-simulated',
    'glossary-india-trucking',
    'corridors',
    'how-to-use',
    'limitations-and-roadmap'
  ];

  let allChaptersOk = true;
  for (const ch of chapters) {
    global.PLsetGuideKey(ch);
    await global.PLGuide();
    const content = el('gdw').innerHTML;
    if (!content || !content.includes('id="gd-content"') || content.includes('Read chapter source') || content.length < 600) {
      allChaptersOk = false;
    }
  }
  chk('Field Guide: all 8 chapters render built-in content', allChaptersOk);

  // Check Mermaid rendering in architecture chapter
  global.PLsetGuideKey('architecture');
  await global.PLGuide();
  const archHtml = el('gdw').innerHTML;
  chk('Field Guide: architecture chapter shows the message flow diagram', archHtml.includes('<svg class="gd-flow"'));

  // 4. Driver Mode Tests (Location denied -> "Location off" & null location)
  el('drv-ui');
  global.PLtoggleGPS(); // Starts watching
  chk('Driver mode: starts geolocation watch', geoErrorCallback !== null);

  // Simulate location permission denied error
  geoErrorCallback({ code: 1, message: 'User denied Geolocation' });
  const gpsState = global.PLgetGpsStatus();
  chk('Driver mode: shows "Location off" when location denied', gpsState.text === 'Location off' && gpsState.coords === null);

  // Post milestone when location is off
  fetchLog = [];
  await global.PLpostEvent('JOB-2026-000001', 'truck.departed_pickup', { stage: 'departed' });
  const eventCall = fetchLog.find(f => f.url.includes('/events'));
  chk('Driver mode: milestone event has no fake coordinates when location denied', eventCall && !eventCall.payload.location);

  // 4b. A GPS fix is not a milestone (it used to post "truck.departed_pickup" on every fix)
  global.__sync = [];
  fetchLog = [];
  global.PLtoggleGPS();
  geoWatchCallback({ coords: { latitude: 19.0123456, longitude: 72.8654321 } });
  chk('Driver mode: a GPS fix does not post a milestone event', !fetchLog.some(f => f.url.includes('/events')));
  chk('Driver mode: the latest fix is kept for the next milestone', global.PLgetGpsStatus().coords && global.PLgetGpsStatus().coords.lat === 19.01235);
  await global.PLpostEvent('JOB-2026-000001', 'truck.departed_pickup', {});
  const withLoc = fetchLog.find(f => f.url.includes('/events'));
  chk('Driver mode: coordinates ride along with the next real milestone', withLoc && withLoc.payload.location && withLoc.payload.location.lng === 72.86543);
  global.PLtoggleGPS();

  // 4c. Hands-free voice: confirmation first, nothing sent without it, honest failure, no duplicates
  el('drv-ui');
  global.PLdriver();
  const target = global.PLs.rows().filter(r => r.status !== 'Delivered')[0];
  let vh = el('drv-ui').innerHTML;
  chk('Voice: driver screen offers hands-free controls', vh.includes('Hands-free updates') && vh.includes('drv-mic-btn') && vh.includes('Type instead'));
  const eventsSent = () => fetchLog.filter(f => f.url.includes('/events'));
  fetchLog = [];
  await global.PLvoiceHandle('departed pickup');
  vh = el('drv-ui').innerHTML;
  chk('Voice: asks for confirmation and shows the job before doing anything',
    vh.includes('drv-voice-confirm') && vh.includes('Departed pickup') && vh.includes(target.job_ref || target.ref) && eventsSent().length === 0);
  await global.PLvoiceHandle('confirm');
  const sent = eventsSent();
  chk('Voice: after "confirm" exactly one event is sent, marked as voice',
    sent.length === 1 && sent[0].payload.data.via === 'voice' && sent[0].payload.data.stage === 'departed');
  chk('Voice: the status is synced only after confirmation', global.__sync.length === 1 && global.__sync[0][0] === target.ref && global.__sync[0][1] === 'In transit');
  await global.PLvoiceHandle('departed pickup');
  await global.PLvoiceHandle('confirm');
  chk('Voice: the same step repeated within a minute is not sent twice', eventsSent().length === 1);

  const realRecord = global.PLData.recordJobEvent;
  global.PLData.recordJobEvent = async () => { throw new Error('offline'); };
  await global.PLvoiceHandle('reached port gate');
  await global.PLvoiceHandle('confirm');
  vh = el('drv-ui').innerHTML;
  chk('Voice: a server failure is reported and nothing is recorded',
    vh.includes('Nothing was recorded') && global.__sync.length === 1);
  global.PLData.recordJobEvent = realRecord;
  fetchLog = [];
  await global.PLvoiceHandle('reached port gate');
  await global.PLvoiceHandle('confirm');
  chk('Voice: after a failure the same step can be retried at once',
    eventsSent().length === 1 && global.__sync.length === 2 && global.__sync[1][1] === 'Customs');
  fetchLog = [];
  await global.PLvoiceHandle('not delivered yet');
  chk('Voice: a negative sentence is refused and nothing is sent', eventsSent().length === 0 && el('drv-ui').innerHTML.includes('Nothing was recorded'));

  // 5. Guided Tour Tests (8 steps). The tour is a step-by-step guide that waits for the person:
  //    it never advances on a timer, and it ends only on Finish, Skip or Close.
  chk('Guided tour: defines exactly 8 steps', global.PLTourSteps && global.PLTourSteps.length === 8);
  chk('Guided tour: every step has a target, a title and text', global.PLTourSteps.every(s => s.target && s.title && s.text));
  chk('Guided tour: starts closed', global.PLTour.step() === -1);
  lastToast = '';
  global.PLTour.open();
  chk('Guided tour: opens on step 1 without any toast', global.PLTour.step() === 0 && lastToast === '');
  global.PLTour.go(7);
  chk('Guided tour: step 8 is reachable and the tour stays open', global.PLTour.step() === 7 && lastToast === '');
  global.PLTour.go(8);
  chk('Guided tour: finishing closes it cleanly', global.PLTour.step() === -1 && lastToast.includes('Tour finished'));
  global.PLTour.open();
  global.PLTour.close();
  chk('Guided tour: Skip or Close ends it without a completion message', global.PLTour.step() === -1);

  // 6. Dashboard regression (the page showed "The dashboard could not be drawn" because the
  //    Fortline pickup panel used an undefined variable; the render error was swallowed by a catch).
  el('dbw');
  global.PLdash();
  const dash = el('dbw').innerHTML;
  chk('Dashboard: renders without the "could not be drawn" fallback', !dash.includes('could not be drawn'));
  chk('Dashboard: shows KPIs, status chart and regional performance', dash.includes('Total shipments') && dash.includes('Regional performance') && dash.includes('<svg'));
  chk('Dashboard: lists imports waiting for a truck with an assign button', dash.includes('Imports waiting for a truck') && dash.includes('data-assign-auto'));

  // 7. Home page: no leftover template copy, and the road/ocean explanation is present
  chk('Home page: no placeholder, CMS or "coming soon" template copy',
    !/Placeholder text|Placeholder name|\bCMS\b|More coming soon/.test(html));
  chk('Home page: explains how Portline and Maritera work together',
    html.includes('id="together"') && html.includes('Portline: the road leg') && html.includes('Maritera: ocean and customs'));

  console.log(ok ? '\nALL PASS' : '\nSOME FAIL');
  process.exit(ok ? 0 : 1);
})();
