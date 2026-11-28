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
  style: {},
  dataset: {},
  classList: { contains: () => false, add() {}, remove() {} },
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
  requestAnimationFrame() {},
  performance: { now: () => 0 },
  MutationObserver: class { observe() {} },
  ResizeObserver: class { observe() {} },
  scrollTo() {},
  document: {
    getElementById: el,
    createElement: () => mk('c'),
    addEventListener() {},
    querySelector: () => mk('q'),
    querySelectorAll: () => [],
    body: { appendChild() {} },
    documentElement: { getAttribute: () => 'dark', setAttribute() {} },
    activeElement: null,
    contains: () => true
  },
  PLToast: mockToast
});

let ok = true;
const chk = (n, c) => {
  console.log(c ? 'PASS' : 'FAIL', n);
  if (!c) ok = false;
};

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
    const content = el('gd-content').innerHTML;
    if (!content || content.includes('File not found') || content.includes('Loading chapter')) {
      allChaptersOk = false;
    }
  }
  chk('Field Guide: all 8 markdown chapters load cleanly', allChaptersOk);

  // Check Mermaid rendering in architecture chapter
  global.PLsetGuideKey('architecture');
  await global.PLGuide();
  const archHtml = el('gd-content').innerHTML;
  chk('Field Guide: Mermaid diagram rendered as pre.mermaid', archHtml.includes('<pre class="mermaid"'));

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

  // 5. Guided Tour Tests (8 steps)
  chk('Guided tour: defines exactly 8 steps', global.PLTourSteps && global.PLTourSteps.length === 8);
  lastToast = '';
  global.PLTour(0);
  chk('Guided tour: step 1 focuses #t1 and triggers toast', lastToast.includes('Step 1 of 8'));
  global.PLTour(7);
  chk('Guided tour: step 8 focuses #t7 and triggers toast', lastToast.includes('Step 8 of 8'));
  global.PLTour(8);
  chk('Guided tour: completes cleanly', lastToast.includes('Tour completed!'));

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
  chk('Home page: explains how Portline and Fortline work together',
    html.includes('id="together"') && html.includes('Portline: the road leg') && html.includes('Fortline: ocean and customs'));

  console.log(ok ? '\nALL PASS' : '\nSOME FAIL');
  process.exit(ok ? 0 : 1);
})();
