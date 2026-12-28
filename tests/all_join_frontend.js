// All companies (plan 3b) stage 1, the page side, run for real: the dashboard script (frontend/index.html's largest
// <script>) in a node vm with stub browser globals, a recording DOM and a scripted fetch that serves each company's tree
// (the root at "/", a partner at "/t/beta/") the way the owner host does. Checked: N1 load + join (classes, schema guard),
// N2 router + N2b unit files per company, N3 names, N6 build key + chip, N7 moved account, the failure lines, the dropdown,
// and every tab opening on the All page.
// SYNTHETIC data only (made up here; the mock build passed in is the engine's own mock). QA_SITE (when set) is read for
// its key paths only, never copied or printed.
//   usage: node all_join_frontend.js <script.js> [mock dashboard.json.gz | ""] [empty dashboard.json]     Prints ONE JSON report.
//   (the empty dashboard: the engine's own empty_dashboard() as JSON, for C-U13)
'use strict';
const fs = require('fs'), vm = require('vm'), zlib = require('zlib'), crypto = require('crypto');
const [scriptPath, mockPath, emptyPath] = process.argv.slice(2);
const errors = [];
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});

// ── a recording DOM: every element keeps its innerHTML / textContent (scanned for texts); anything else is `any` ─────
const RECS = [], ELS = {};
function rec(tag) {
  const cls = new Set(), o = { tagName: String(tag || 'div').toUpperCase(), dataset: {}, _innerHTML: '', _textContent: '', hidden: false };
  o.style = new Proxy({}, { get: (s, k) => (k in s ? s[k] : any), set: (s, k, v) => { s[k] = v; return true; } });
  o.classList = { add: (...a) => a.forEach(x => cls.add(x)), remove: (...a) => a.forEach(x => cls.delete(x)), contains: x => cls.has(x),
    toggle: (x, f) => { const on = f === undefined ? !cls.has(x) : !!f; on ? cls.add(x) : cls.delete(x); return on; } };
  const p = new Proxy(o, {
    get: (t, k) => (k === 'innerHTML' || k === 'textContent' ? t['_' + k] : k === Symbol.toPrimitive ? () => '' : k === 'then' ? undefined : (k in t ? t[k] : any)),
    set: (t, k, v) => { if (k === 'innerHTML' || k === 'textContent') t['_' + k] = String(v); else { t[k] = v; if (k === 'id') ELS[v] = p; } return true; },
  });
  RECS.push(o); return p;
}
const DOC_ROOT = rec('html');
const QS = { '.screen[data-screen=reportcard]': 1 };   // the screens a step draws into
const document = new Proxy({
  getElementById: id => ELS[id] || (ELS[id] = rec('div')), createElement: rec, body: rec('body'), head: rec('head'), documentElement: DOC_ROOT,
  cookie: '', querySelector: sel => (QS[sel] ? (ELS['qs:' + sel] || (ELS['qs:' + sel] = rec('section'))) : null), querySelectorAll: () => [], addEventListener() {}, removeEventListener() {},
}, { get: (t, k) => (k in t ? t[k] : any), set: (t, k, v) => { t[k] = v; return true; } });
const texts = () => RECS.map(o => o._innerHTML + ' ' + o._textContent).join('\n');

// ── the trees and the scripted fetch ──────────────────────────────────────────────────────────────────────────────────
const sha12 = s => crypto.createHash('sha1').update(String(s), 'utf8').digest('hex').slice(0, 12);
const gz = v => zlib.gzipSync(Buffer.from(typeof v === 'string' ? v : JSON.stringify(v)));
let FILES = {}, STATUS = {}, API = {}, FETCHED = [];
function resp(status, buf) {
  buf = buf || Buffer.alloc(0);
  return { ok: status >= 200 && status < 300, status, type: 'basic', arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length),
    json: async () => JSON.parse(buf.toString('utf8')), text: async () => buf.toString('utf8') };
}
// a file is unzipped on zlib's own threads: settle() waits for it, however busy the machine is
let UNZIPPING = 0;
function Unzip(f) {
  const d = new DecompressionStream(f), t = new TransformStream({ flush() { UNZIPPING--; } });
  UNZIPPING++; d.readable.pipeTo(t.writable).catch(() => { UNZIPPING--; });
  return { writable: d.writable, readable: t.readable };
}
const ctx = {};
async function fetchStub(url, opt) {
  url = String(url);
  let p = url.split('?')[0];
  if (!p.startsWith('/')) p = ctx.location.pathname.replace(/[^/]*$/, '') + p;   // a relative name: next to the page, as a browser does
  FETCHED.push(((opt && opt.method) || 'GET') + ' ' + p + (url.includes('?') ? '?' + url.split('?')[1] : ''));
  if (p.startsWith('/api/')) {
    const h = API[p]; if (typeof h === 'function') return h(url, opt);
    if (h) return resp(h[0], Buffer.from(JSON.stringify(h[1])));
    if (/[?&]t=all\b/.test(url) && !p.startsWith('/api/marks')) return resp(400, Buffer.from(JSON.stringify({ error: 'bad_request', msg: 'Galat request (t)', field: 't' })));
    return resp(404, Buffer.from(JSON.stringify({ error: 'not_found', msg: 'Nahi mila' })));
  }
  if (STATUS[p] === 'net') throw new TypeError('network');
  if (STATUS[p] === 'body') return Object.assign(resp(200), { arrayBuffer: async () => { throw new TypeError('network'); } });   // the body cut off mid-way
  if (STATUS[p]) return resp(STATUS[p], Buffer.from('<html>x</html>'));
  return p in FILES ? resp(200, FILES[p]) : resp(404, Buffer.from('<html>not found</html>'));
}
Object.assign(ctx, {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  document, localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  navigator: any, location: { href: '', search: '', hash: '', pathname: '/', origin: 'https://owner.example.test', reload() {}, replace() {} },
  history: { state: null, pushState() {}, replaceState() {}, go() {}, back() {}, forward() {}, length: 1 },
  fetch: fetchStub, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {}, matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: Unzip, Response, Blob, AbortController,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean,
  RegExp, Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat,
  encodeURIComponent, decodeURIComponent, unescape, escape, btoa, atob, performance: { now: () => 0 }, getComputedStyle: () => any,
  innerWidth: 1280, innerHeight: 900, scrollY: 0, scrollTo() {}, alert() {}, confirm: () => false, prompt: () => null,
  IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
});
ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx);
let REJ = [];
process.on('unhandledRejection', e => { REJ.push(String(e && (e.stack || e.message) || e)); });
const settle = async (n = 30) => { for (let i = 0; i < n; i++) { await new Promise(r => setImmediate(r)); if (UNZIPPING) i = 0; } };
const out = {};
const step = async (name, fn) => { try { out[name] = await fn(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
const canon = v => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map(q => [q, x[q]])) : x));

// ── synthetic companies (made-up names, ids and money; ids shaped like AdMob's) ───────────────────────────────────────
const pubN = d => 'pub-' + String(d).repeat(10), PA = pubN(1), PB = pubN(2), PM = pubN(3);   // (built at run time: no pub-<digits> literal in the repo)
const DAYS = Array.from({ length: 30 }, (_, i) => '2026-11-' + String(i + 1).padStart(2, '0'));
const ALPHA = { id: 'alpha', name: 'Alpha Demo', base: '' }, BETA = { id: 'beta', name: 'Beta Demo', base: '/t/beta' }, ALL = { id: 'all', name: 'All companies', base: '/t/all' };
const acctOf = id => id.slice(7).split('~')[0];
const uidOf = a => 'ca-app-' + acctOf(a.id) + '/' + a.id.split('~')[1] + '1';
function dash(apps, o = {}) {
  const accts = [...new Set(apps.map(a => acctOf(a.id)))];
  return {
    kpis: { revenue: 9, ecpm: 1, match_rate: 0.9, arpdau: 0, accounts: accts.length, apps: apps.length }, currency: 'USD', is_demo: false,
    kpis_by_range: {}, revenue_trend: [],
    placements: apps.map((a, k) => ({ id: uidOf(a), name: 'Banner ' + k, app: a.name, account: acctOf(a.id), format: 'BANNER', revenue: 5 + k,
      by_country: [{ country: 'US', revenue: 1 }], daily: DAYS.map((d, j) => [d, 1 + j + k, 100, 90, 80, 2]) })),
    apps: apps.map(a => ({ name: a.name, account: acctOf(a.id), revenue: 3 })),
    movers: { increasing: apps.map(a => ({ name: 'x', app: a.name, change_pct: 1 })), decreasing: [], steady: 0 },
    alerts: { counts: { critical: 1, warning: apps.length, watch: 0 }, items: [{ id: uidOf(apps[0]), app: apps[0].name, severity: 'critical', lost: 5 }],
      min_share: 0.005, min_usd: 10, floor: Object.fromEntries(apps.map(a => [a.name, 10])) },
    deductions: { rows: [], avg_pct: 0, at_risk_monthly: 0, ivt_example: null, decay_example: null },
    mediation: { summary: {}, rows: [], by_app: {}, suggestions: [] }, recommendations: { total_uplift: 0, items: [], root_cause: [] },
    account_health: { status: o.health || 'green', issues: [['warning', '1 placement(s) with invalid-traffic risk']], per_app: apps.map(a => ({ app: a.name, ivt: 'clean' })) },
    accounts: accts.map(x => ({ account_id: x, label: x, connected: true, token: 'Valid', apps: [], last_sync: '—' })), known_accounts: accts,
    countries: [], countries_by_app: Object.fromEntries(apps.map(a => [a.name, [['US', 1]]])),
    countries_daily: Object.fromEntries(apps.map(a => [a.name, { US: [1] }])), country_tier: { US: 1 }, country_window: { from: '2026-11-01', to: '2026-11-30', days: 30 },
    today_date: '2026-11-30', latest_complete: '2026-11-29', bqu: Object.fromEntries(apps.map(a => [a.name, 'bqu_' + sha12(a.id) + '.json.gz'])), bqu_sum: {},
    range_alerts: [], has_baseline: !!o.baseline, report_tz: 'Asia/Calcutta', report_tz_label: 'Asia/Calcutta (IST)', notify: { dry_run: true, telegram: false, email: false },
    generated_at: o.gen || '2026-11-30T10:00:00+00:00', data_quality: { ok: true }, apps_catalog: apps.map(a => ({ account_id: acctOf(a.id), app_id: a.id, app_name: a.name, rev: 1, selected: true })),
    app_store_ids: {}, app_icons: {}, usd_inr: 88,
    active: { v: 1, status: 'ok', asset_v: 'av' + (o.tag || ''), data_till_max: o.till || '2026-11-28', counts: { apps: apps.length, ret: { whole: apps.length } },
      apps: apps.map(a => ({ app_id: a.id, app: a.name, key: sha12(a.id), file: 'active_' + sha12(a.id) + '.json.gz' })), alerts: [], info: [], closed: [], no_ga4: [],
      studio: { file: 'active_studio.json.gz', v: 'st' + (o.tag || '') } },
    cpi: { v: 1, t: '2026-11-29', unlinked: { d0: o.d0 || '2026-11-01', inr: o.inr || [1, 2, 3] }, counts: { alarm: 1, ok: 2 }, apps: Object.fromEntries(apps.map(a => [a.id, { k: 1 }])), alerts: [], closed: [] },
    build_faults: o.faults || [],
    ...(o.extra || {}),
  };
}
const A1 = { id: 'ca-app-' + PA + '~101', name: 'Calc' }, A2 = { id: 'ca-app-' + PA + '~102', name: "Bob's Notes" };
const B1 = { id: 'ca-app-' + PB + '~201', name: 'Calc' }, B2 = { id: 'ca-app-' + PB + '~202', name: 'Bob’s Notes' }, B3 = { id: 'ca-app-' + PB + '~203', name: 'Weather' };
const M1 = { id: 'ca-app-' + PM + '~301', name: 'Moved App' };
const acd = (apps, seed) => ({ dates: DAYS, data: Object.fromEntries(apps.map((a, k) => [uidOf(a), { US: [[28, 10 + seed, 9, 8, 0, 1000000 * (seed + k + 1)]], IN: [[28, 5, 4, 3, 0, 500000 * (seed + 1)]] }])) });
const bdaily = (apps, seed) => ({ units: Object.fromEntries(apps.map(a => [uidOf(a), { d: ['2026-11-29'], rev: [seed], req: [1], ctr: [0], match: [1], show: [1], ecpm: [seed] }])), old: null });

function world(o = {}) {
  FILES = {}; STATUS = {}; FETCHED = []; REJ = [];
  const a = o.a || dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', tag: 'a', faults: [{ kind: 'step', steps: [{ name: 'be guard', error: 'DataWarning' }, { name: 'gads fetch', error: 'KeyError' }] }] });
  const b = o.b || dash([B1, B2, B3], { gen: '2026-11-30T09:30:00+00:00', tag: 'b', health: 'amber', d0: '2026-11-02', inr: [10, 20, null], faults: [{ kind: 'step', steps: [{ name: 'be guard', error: 'DataWarning' }] }] });
  const put = (base, d, apps, seed) => {
    if (d) FILES[base + '/dashboard.json.gz'] = gz(d);
    FILES[base + '/adunit_country_daily.json.gz'] = gz(acd(apps, seed));
    FILES[base + '/baseline_daily.json.gz'] = gz(bdaily(apps, seed));
    FILES[base + '/selected_apps.json'] = Buffer.from(JSON.stringify({ accounts: { [acctOf(apps[0].id)]: [apps[0].id] } }));
    FILES[base + '/app_names.json'] = Buffer.from(JSON.stringify({}));
    FILES[base + '/mediation_daily.json'] = Buffer.from(JSON.stringify({ dates: DAYS, names: {}, by_app: { [apps[0].name]: [[0, 1]] } }));
    FILES[base + '/review/index.json'] = Buffer.from(JSON.stringify({ v: 1, open_day: '2026-11-30', days: [] }));
    apps.forEach(x => { FILES[base + '/value_' + sha12(x.id) + '.json.gz'] = gz({ v: 1, key: sha12(x.id), app: x.name, s: [seed] }); });
    FILES[base + '/cpi.json.gz'] = gz({ v: 1, apps: { [apps[0].id]: { n: seed } } });
  };
  put('', a, [A1, A2], 1); put('/t/beta', b, [B1, B2, B3], 2);
  API = { '/api/me': [200, o.me || { email: 'o@example.test', role: 'owner', admin: true, admin_api: true, ro: false, tenant: null, locked: false,
      sections: [], sec: [], tabs_off: [], stores: true, bases: [ALL, ALPHA, BETA] }],
    '/api/admin/tenants': o.tenants || [200, { tenants: [{ id: 'alpha', name: 'Alpha Demo', accounts: [PA] }, { id: 'beta', name: 'Beta Demo', accounts: [PB] }], sections: [] }],
    '/api/config/status': [200, { server_save: true, admin: true }], '/api/marks': [200, { ok: true, marks: [], compares: [] }] };
  return { a, b };
}
const RESET = 'DATA=null; ME=null; CO=[]; ALL_LINES=[]; ALL_LAZY={}; UCO=""; for(const k in UCS) delete UCS[k]; ACD=null; ACDLOADING=false; BGEO=null; BGLOADING=false;'
  + ' BDAILY=null; BDLOADING=false; BDOLDPTR=null; BDOLD=false; BDOLDLOADING=false; TABS_OFF=new Set(); RANGE="yesterday"; window.__ax=null; MED=null; MEDB=null;'
  + ' WINM=null; AXM=null;';   // (the all_key memos: two made-up worlds can share one key, real builds never do)
async function open(pathname) {   // the page at `pathname` loads its data (loadDashboardData) → DATA
  ctx.location.pathname = pathname; run(RESET);
  return run('(async()=>{ DATA=await loadDashboardData(); window.__ax=null; return DATA; })()');
}
const lines = () => JSON.parse(run('JSON.stringify(ALL_LINES.concat(Object.values(ALL_LAZY)))'));
const tAll = () => FETCHED.filter(u => / \/t\/all\//.test(u));

(async () => {
  await settle(60); REJ = []; FETCHED = [];
  // ── C-A1: one company (the root alone) → the All page's DATA = the root page's, plus all_key; each lazy file the same ──
  await step('one_company', async () => {
    const w = world(); API['/api/me'][1].bases = [ALPHA];
    const root = canon(await open('/'));
    const rootLazy = {};
    for (const f of ['value_' + sha12(A1.id) + '.json.gz', 'cpi.json.gz', 'adunit_country_daily.json.gz']) rootLazy[f] = canon(await run(`fetchGzJson(${JSON.stringify(f + '?v=1')})`));
    for (const f of ['mediation_daily.json', 'selected_apps.json', 'review/index.json']) rootLazy[f] = canon(await run(`dfetch(${JSON.stringify(f + '?t=1')}).then(r=>r.json())`));
    FETCHED = [];
    const all = JSON.parse(canon(await open('/t/all/')));
    const key = all.all_key; delete all.all_key;
    const allLazy = {};
    for (const f of ['value_' + sha12(A1.id) + '.json.gz', 'cpi.json.gz', 'adunit_country_daily.json.gz']) allLazy[f] = canon(await run(`fetchGzJson(${JSON.stringify(f + '?v=1')})`));
    for (const f of ['mediation_daily.json', 'selected_apps.json', 'review/index.json']) allLazy[f] = canon(await run(`dfetch(${JSON.stringify(f + '?t=1')}).then(r=>r.json())`));
    return { same: canon(all) === root, same_as_file: canon(all) === canon(w.a), key, lazy_same: Object.keys(rootLazy).filter(f => rootLazy[f] !== allLazy[f]).length === 0 && Object.keys(rootLazy).length === 6,
      fetched: FETCHED.slice(), lines: lines() };
  });

  // ── the join of two companies: classes, lines, maps ─────────────────────────────────────────────────────────────────
  await step('two_companies', async () => {
    const w = world();
    const before = [canon(w.a), canon(w.b)];
    const D = await open('/t/all/');
    const co = JSON.parse(run('JSON.stringify(CO.map(c=>({id:c.id,st:c.st,base:c.base})))'));
    return {
      co, apps: D.apps.map(a => a.name), placements: D.placements.map(p => p.app), cat: D.apps_catalog.map(c => c.app_name),
      kpis: D.kpis, alerts_counts: D.alerts.counts, active_counts: D.active.counts, floor: Object.keys(D.alerts.floor),
      cd: Object.keys(D.countries_daily), gen: D.generated_at, key: D.all_key, today: D.today_date, health: D.account_health.status,
      issues: D.account_health.issues, unlinked: D.cpi.unlinked, faults: D.build_faults, asset_v: D.active.asset_v, studio: D.active.studio,
      is_demo: D.is_demo, report_tz_label: D.report_tz_label, usd_inr: D.usd_inr,
      co_of: run(`[${JSON.stringify(uidOf(B3))},${JSON.stringify(B3.id)},'Weather',${JSON.stringify(sha12(B1.id))},${JSON.stringify(uidOf(A1))},'ca-app-${PB}~999','nope'].map(allCo)`),
      lines: lines(), med_build: run('medBuild()'),
      chip: (run('updateFreshness()'), { title: ELS.freshness ? ELS.freshness.title : null, txt: ELS['fresh-txt'] ? ELS['fresh-txt'].textContent : null }),
      co_same: [0, 1].map(i => canon(JSON.parse(run(`JSON.stringify(CO[${i}].D)`))) === before[i]),
    };
  });

  // ── (12 Dec) the root's dashboard in parts (dash_split.py): the same joined page, its whole file not asked for ────────────
  await step('root_in_parts', async () => {
    let w = world(); const whole = canon(await open('/t/all/'));
    w = world(); FILES['/dashboard_new.json.gz'] = gz({ ...w.a, __old__: { whole: [], n: 0, v: [] } });
    return { same: canon(await open('/t/all/')) === whole, asked: FETCHED.map(u => u.split(' ')[1]).filter(u => /dashboard/.test(u)).sort() };
  });

  // ── C-A15: names: same name / look-alike → " · Beta Demo" in the later company; root's stay; gone once the clash is gone ─
  await step('names', async () => {
    const w = world();
    const D = await open('/t/all/');
    const r = { apps: D.apps.map(a => a.name), cat: D.apps_catalog.map(c => c.app_name), cd: Object.keys(D.countries_daily), floor: Object.keys(D.alerts.floor),
      active: D.active.apps.map(a => a.app), bqu: Object.keys(D.bqu), lines: lines(),
      co_same: [canon(JSON.parse(run('JSON.stringify(CO[0].D)'))) === canon(w.a), canon(JSON.parse(run('JSON.stringify(CO[1].D)'))) === canon(w.b)],
      name_co: run(`['Calc','Calc · Beta Demo',"Bob's Notes",'Bob’s Notes · Beta Demo'].map(allCo)`) };
    // a beta per-app file that names the app: read through the router with beta's names
    r.lazy = await run(`fetchGzJson('value_${sha12(B1.id)}.json.gz?v=1')`);
    r.lazy_url = FETCHED.filter(u => u.includes('value_' + sha12(B1.id))).pop();
    // next tick: beta renamed its apps (a new build) → no suffix, no line
    const b2 = dash([{ ...B1, name: 'Calc Pro' }, { ...B2, name: 'Notes Two' }, B3], { gen: '2026-11-30T10:30:00+00:00', tag: 'b2' });
    FILES['/t/beta/dashboard.json.gz'] = gz(b2);
    const D2 = await run('loadDashboardData()');
    r.next = { apps: D2.apps.map(a => a.name), lines: lines().filter(l => /naam/.test(l.t)) };
    return r;
  });

  // ── C-A17: a key with no join class → red line (top level and nested), its value from the company that has it ──────────
  await step('guard', async () => {
    const w = world({ b: dash([B3], { gen: '2026-11-30T09:30:00+00:00', extra: { zz_new: 7, active: { ...dash([B3]).active, zz_sub: 2 }, kpis: { ...dash([B3]).kpis, zz_k: 1 } } }) });
    const D = await open('/t/all/');
    const clean = (await (async () => { world(); await open('/t/all/'); return lines().filter(l => /jod tay nahi/.test(l.t)); })());
    let site = null;
    if (process.env.QA_SITE) {   // the real build's keys (paths only): every one must have a class
      try {
        const real = JSON.parse(zlib.gunzipSync(fs.readFileSync(process.env.QA_SITE + '/dashboard.json.gz')).toString('utf8'));
        run('ALL_LINES=[]'); ctx.__real = real; run('allGuard(ALL_JOIN,__real,"")'); ctx.__real = null;
        site = lines().filter(l => /jod tay nahi/.test(l.t)).map(l => l.t);
      } catch (e) { site = ['error ' + e.message]; }
    }
    let mock = null;
    if (mockPath) { const m = JSON.parse(zlib.gunzipSync(fs.readFileSync(mockPath)).toString('utf8')); run('ALL_LINES=[]'); ctx.__m = m; run('allGuard(ALL_JOIN,__m,"")'); ctx.__m = null; mock = lines().map(l => l.t); }
    return { red: (await (async () => { world({ b: w.b }); await open('/t/all/'); return lines().filter(l => /jod tay nahi/.test(l.t)); })()),
      zz_new: D.zz_new, zz_sub: D.active.zz_sub, zz_k: D.kpis.zz_k, clean, site, mock };
  });

  // ── C-A18: per-app files from their own company, unit files per company in their own cache, never /t/all/<file> ─────────
  await step('router', async () => {
    world();
    // each company's own page first (the owner host serves beta's tree at /t/beta/): the reference answers
    const ref = {};
    for (const [pg, a] of [['/', A1], ['/t/beta/', B1]]) {
      await open(pg); run(`RANGE='yesterday'; window.__ax=null;`);
      const p = run(`JSON.stringify(DATA.placements.find(x=>x.id===${JSON.stringify(uidOf(a))}))`);
      await new Promise(res => { run('loadACD')(res); }); await new Promise(res => { run('loadBaselineDaily')(res); });
      ref[a.id] = { geo: canon(run(`placementGeo(${p})`)), daily: canon(run(`BDAILY[${JSON.stringify(uidOf(a))}]`)) };
    }
    await open('/t/all/'); FETCHED = [];
    const seq = [], see = async a => {
      run(`RANGE='yesterday'; window.__ax=null; goPlacement(${JSON.stringify(uidOf(a))})`); await settle();
      run(`goPlacement(${JSON.stringify(uidOf(a))})`);
      const p = run(`JSON.stringify(DATA.placements.find(x=>x.id===${JSON.stringify(uidOf(a))}))`);
      const geo = canon(run(`placementGeo(${p})`));
      run(`bDailyPanel({id:${JSON.stringify(uidOf(a))},name:'x'})`); await settle();
      const daily = canon(run(`(allUnit(${JSON.stringify(uidOf(a))}), BDAILY&&BDAILY[${JSON.stringify(uidOf(a))}])`));
      seq.push({ unit: a.id, geo_same: geo === ref[a.id].geo, windowed: JSON.parse(geo).windowed, daily_same: daily === ref[a.id].daily, uco: run('UCO') });
    };
    await see(A1); await see(B1); await see(A1);
    const keyed = {};
    for (const a of [A1, B1]) { await run(`fetchGzJson('value_${sha12(a.id)}.json.gz?v=1')`); keyed[a.name + '@' + acctOf(a.id)] = FETCHED.filter(u => u.includes('value_' + sha12(a.id))).pop(); }
    let unknown; try { await run(`fetchGzJson('value_${'f'.repeat(12)}.json.gz?v=1')`); unknown = 'resolved'; } catch (e) { unknown = 'rejected'; }
    const sel = await run(`dfetch('selected_apps.json?t=1').then(r=>r.json())`);
    const acdGets = FETCHED.filter(u => u.includes('adunit_country_daily')), bdGets = FETCHED.filter(u => u.includes('baseline_daily'));
    // a load that lands after the view moved to another company's unit: into its own company's copy, never the one in view
    run('UCO=""; for(const k in UCS) delete UCS[k]; ACD=null; ACDLOADING=false;');
    run(`allUnit(${JSON.stringify(uidOf(B1))}); loadACD(()=>{}); allUnit(${JSON.stringify(uidOf(A1))});`); await settle();
    const race = { in_view: run('UCO'), view_acd: run('ACD===null&&!ACDLOADING'), beta_acd: run(`!!(UCS.beta&&UCS.beta.ACD&&UCS.beta.ACD.data[${JSON.stringify(uidOf(B1))}])&&!UCS.beta.ACDLOADING`) };
    // beta has only baseline_daily.json (no .gz): its fallback fetch starts after the view moved to alpha's unit — still beta's file, into beta's copy
    run('UCO=""; for(const k in UCS) delete UCS[k]; BDAILY=null; BDLOADING=false;');
    delete FILES['/t/beta/baseline_daily.json.gz']; FILES['/t/beta/baseline_daily.json'] = Buffer.from(JSON.stringify(bdaily([B1, B2, B3], 2)));
    const n0 = FETCHED.length;
    run(`allUnit(${JSON.stringify(uidOf(B1))}); loadBaselineDaily(()=>{}); allUnit(${JSON.stringify(uidOf(A1))});`); await settle();
    const fallback = { gets: FETCHED.slice(n0).filter(u => u.includes('baseline_daily')).map(u => u.split('?')[0]), in_view: run('UCO'), view_bd: run('BDAILY===null'),
      beta_bd: run(`!!(UCS.beta&&UCS.beta.BDAILY&&UCS.beta.BDAILY[${JSON.stringify(uidOf(B1))}])&&!UCS.beta.BDLOADING`) };
    return { seq, race, fallback, acd_gets: acdGets, bd_gets: bdGets, keyed, unknown,
      unknown_tries: FETCHED.filter(u => u.includes('value_ffff')), selected: sel, t_all: tAll(), lines: lines() };
  });

  // ── C-A19: a company 404 / 500 / old → its line, the rest shows; a refresh failure keeps the last good copy; all fail → error ─
  await step('failures', async () => {
    const r = {};
    world(); STATUS['/t/beta/dashboard.json.gz'] = 404; let D = await open('/t/all/');
    r.s404 = { apps: D.apps.map(a => a.name), lines: lines() };
    // D27 (C-U9): once the owner's partner + user lists are in, that line names the company's next step (here: no user yet)
    await settle();   // (the line above asked the lists too: its answers land first, never into the case below)
    world(); STATUS['/t/beta/dashboard.json.gz'] = 404;
    API['/api/admin/tenants'] = [200, { tenants: [{ id: 'alpha', name: 'Alpha Demo', accounts: [PA], locked: false },
      { id: 'beta', name: 'Beta Demo', accounts: [PB], locked: true, why: 'no_build', run: { lines: ['x'], k: 'connect' } }], sections: [] }];
    API['/api/admin/users'] = [200, { users: [] }];
    run('PU.t=null; PU.u=null;'); D = await open('/t/all/'); await settle();
    r.s404step = { lines: lines(), html: run('allLinesHtml()'), asked: FETCHED.filter(u => /\/api\/admin\//.test(u)) };
    // the 5-minute refresh of the same page (PU kept): both lists are asked again, so the line follows the partner's set-up (here: a login)
    world(); STATUS['/t/beta/dashboard.json.gz'] = 404; FETCHED.length = 0;
    API['/api/admin/tenants'] = [200, { tenants: [{ id: 'alpha', name: 'Alpha Demo', accounts: [PA], locked: false },
      { id: 'beta', name: 'Beta Demo', accounts: [PB], locked: true, why: 'no_build', run: { lines: ['x'], k: 'connect' } }], sections: [] }];
    API['/api/admin/users'] = [200, { users: [{ email: 'b@example.test', role: 'partner_admin', disabled: false, tenants: ['beta'], logins: { beta: '2026-12-05T10:00:00.000Z' } }] }];
    D = await open('/t/all/'); await settle();
    r.s404again = { html: run('allLinesHtml()'), asked: FETCHED.filter(u => /\/api\/admin\//.test(u)) };
    run('PU.t=null; PU.u=null;');
    world(); STATUS['/t/beta/dashboard.json.gz'] = 500; D = await open('/t/all/');
    r.s500 = { apps: D.apps.map(a => a.name), lines: lines() };
    world(); STATUS['/t/beta/dashboard.json.gz'] = 'net'; D = await open('/t/all/');
    r.net = { lines: lines() };
    world(); FILES['/t/beta/dashboard.json.gz'] = Buffer.from('not gzip, not json'); D = await open('/t/all/');
    r.bad = { lines: lines() };
    world(); STATUS['/t/beta/dashboard.json.gz'] = 'body'; D = await open('/t/all/');
    r.body = { apps: D.apps.map(a => a.name), lines: lines() };
    world({ a: dash([A1], { gen: new Date(Date.now() - 5 * 60000).toISOString() }), b: dash([B3], { gen: new Date(Date.now() - 200 * 60000).toISOString() }) }); D = await open('/t/all/');
    r.old = { html: run('allLinesHtml()'), gen: D.generated_at };
    // a refresh that fails for beta: beta's last good copy stays, with its line
    world(); D = await open('/t/all/'); const k1 = D.all_key;
    STATUS['/t/beta/dashboard.json.gz'] = 500; const D2 = await run('loadDashboardData()');
    r.refresh = { apps: D2.apps.map(a => a.name), same_key: D2.all_key === k1, lines: lines(), st: run('CO.map(c=>c.st)') };
    // a lazy file only one company has: the other's part left out, with a line naming it
    delete FILES['/t/beta/mediation_daily.json'];
    const med = await run(`dfetch('mediation_daily.json?t=1').then(r=>r.json())`);
    r.lazy = { by_app: Object.keys(med.by_app || {}), lines: lines().filter(l => /mediation_daily/.test(l.t)) };
    // every company fails: loadDashboardData rejects and the page shows its load-error note
    world(); STATUS['/dashboard.json.gz'] = 500; STATUS['/t/beta/dashboard.json.gz'] = 404;
    ctx.location.pathname = '/t/all/'; run(RESET);
    try { await run('loadDashboardData()'); r.all_fail = 'resolved'; } catch (e) { r.all_fail = e.message; }
    run(RESET); ELS.content = rec('div'); await run('load()'); r.all_fail_note = ELS.content.innerHTML;
    return r;
  });

  // ── C-A20: a moved account (in both trees): shown only from its D1 owner's tree, with a line; D1 down → red line ──────────
  await step('moved', async () => {
    const a = dash([A1, M1], { gen: '2026-11-30T10:00:00+00:00' }), b = dash([B3, M1], { gen: '2026-11-30T09:00:00+00:00' });
    a.alerts = { ...a.alerts, counts: { critical: 1, warning: 1, watch: 0 }, items: [a.alerts.items[0], { id: uidOf(M1), app: M1.name, severity: 'warning', lost: 3 }] };   // every alpha alert listed: its counts rebuild exactly
    const r = {};
    const T = [200, { tenants: [{ id: 'alpha', accounts: [PA] }, { id: 'beta', accounts: [PB, PM] }], sections: [] }];
    world({ a, b, tenants: T }); let D = await open('/t/all/');
    const m = D.placements.filter(p => p.id === uidOf(M1));
    r.owned = { cat: D.apps_catalog.map(c => c.app_name), units: m.length, active: D.active.apps.filter(x => x.app_id === M1.id).length,
      cd: Object.keys(D.countries_daily), bqu: Object.keys(D.bqu), cpi: Object.keys(D.cpi.apps).filter(k => k === M1.id).length, known: D.known_accounts,
      kpis: D.kpis, alerts_counts: D.alerts.counts, alerts: D.alerts.items.map(x => x.app),
      lines: lines(), co_same: canon(JSON.parse(run('JSON.stringify(CO[0].D)'))) === canon(a), app_co: run(`allCo(${JSON.stringify(M1.id)})`), key_co: run(`allCo(${JSON.stringify(sha12(M1.id))})`) };
    world({ a, b, tenants: [500, { error: 'x', msg: 'x' }] }); D = await open('/t/all/');
    r.no_d1 = { cat: D.apps_catalog.map(c => c.app_name), lines: lines() };
    // D1 says the account is gamma's, a company with no tree yet: the first old tree's copy stays, with a line
    world({ a, b, tenants: [200, { tenants: [{ id: 'gamma', accounts: [PM] }], sections: [] }] }); D = await open('/t/all/');
    r.owner_not_built = { cat: D.apps_catalog.map(c => c.app_name), lines: lines() };
    return r;
  });

  // ── C-A16: the dropdown, no read-only, every tab opens on the All page (as it opens on the root page) ──────────────────
  await step('tabs', async () => {
    const r = {};
    world(); ctx.location.pathname = '/t/all/'; run(RESET);
    await run('loadMe()');
    r.tpick = ELS.tpick ? ELS.tpick.innerHTML : null; r.ro = DOC_ROOT.classList.contains('ro'); r.tabs_off = run('TABS_OFF.size');
    const SCREENS = ['overview', 'placements', 'ecpm', 'active', 'uninstall', 'value', 'audience', 'firstopen', 'scr', 'mediation', 'roas', 'cpx',
      'baseline', 'deductions', 'health', 'movers', 'alerts', 'review', 'reco', 'settings'];
    const tryAll = async (pathname, setup) => {
      setup(); ctx.location.pathname = pathname; run(RESET); RECS.length = 0; REJ = []; FETCHED = []; for (const k of Object.keys(ELS)) delete ELS[k];
      const res = {}; let boot = null;
      try { await run('load()'); await settle(80); } catch (e) { boot = e.message; }
      for (const s of SCREENS) {
        REJ = [];
        try { run(`show(${JSON.stringify(s)})`); await settle(40); res[s] = REJ.length ? 'async: ' + REJ[0].split('\n')[0] : 'ok'; } catch (e) { res[s] = 'throw: ' + String(e.message).split('\n')[0]; }
      }
      return { boot, res, data: run('!!DATA&&DATA.placements.length'), dikkat: /Server me dikkat/.test(texts()), t_all: tAll(), ro: DOC_ROOT.classList.contains('ro'),
        note: ELS.content ? ELS.content.innerHTML : '', last_build: run('LAST_BUILD===(DATA.all_key||DATA.generated_at)'), apps_shown: run('DATA.apps.map(a=>a.name)').filter(n => texts().includes(n)).length, lines: lines().map(l => l.t),
        red: lines().filter(l => l.red).map(l => l.t), lazy_joined: FETCHED.filter(u => / \/t\/beta\/(?!dashboard)/.test(u)).map(u => u.split(' ')[1].split('?')[0]).filter((u, i, A) => A.indexOf(u) === i).sort() };
    };
    let mock = null; if (mockPath) mock = zlib.gunzipSync(fs.readFileSync(mockPath)).toString('utf8');
    const reB = t => t.replace(/pub-mock/g, 'pub-mockb').replace(/app~/g, 'appb~').replace(/"ca~/g, '"cb~').replace(/Photo Editor Pro/g, 'Photo Studio');
    const mockB = mock && reB(mock), site = mockPath ? require('path').dirname(mockPath) : null;
    const setupW = (one) => () => {
      if (mock) world({ a: JSON.parse(mock), b: JSON.parse(mockB) }); else world();
      // the mock build's own lazy (config) files for both companies, so the tabs join them too (each tab's joiner runs)
      if (site) for (const f of fs.readdirSync(site).filter(f => /\.json$/.test(f) && !f.startsWith('_'))) { const t = fs.readFileSync(site + '/' + f, 'utf8'); FILES['/' + f] = Buffer.from(t); FILES['/t/beta/' + f] = Buffer.from(reB(t)); }
      if (one) API['/api/me'][1].bases = [ALPHA];
    };
    r.root = await tryAll('/', setupW(true));
    r.all = await tryAll('/t/all/', setupW(false));
    r.all_apps = run('DATA&&DATA.apps.map(a=>a.name)');
    r.all_syn = await tryAll('/t/all/', () => world());   // the synthetic companies: their lazy files (mediation, config, review, units, cpi) joined while the tabs open
    r.mock = !!mock;
    return r;
  });


  // ══ stage 2 (per-company semantics) ════════════════════════════════════════════════════════════════════════════════
  // the company page's answer vs the All page's answer to the same page function: f runs on '/' (alpha), '/t/beta/' (beta)
  // and '/t/all/' (the join); setup(world) makes the trees. ev(code) = the page expression to compare.
  const pageVals = async (setup, codes) => {
    const out = {};
    for (const pg of ['/', '/t/beta/', '/t/all/']) {
      setup(); if (pg === '/') API['/api/me'][1].bases = [ALPHA];
      await open(pg); run('window.__ax=null; WINM=null;');
      out[pg] = {};
      for (const [k, c] of Object.entries(codes)) { try { out[pg][k] = JSON.parse(JSON.stringify(run(c) ?? null)); } catch (e) { out[pg][k] = 'ERR ' + e.message; } }
    }
    return out;
  };
  const ADS = (apps, o = {}) => ({ configured: true, currency_src: o.ccy || 'INR', spend_fx: 'month', fx: { INR: 0.0113 }, note: o.note || null, unmatched_count: 0,
    d0: { fixed_till: o.ft || '2026-11-27' }, unmatched_spend_usd: o.unm || 0, unmatched_apps: o.unmApps || [],
    by_app: Object.fromEntries(apps.map((a, k) => [a.name, { store_id: 'com.' + a.id.split('~')[1], campaigns: [{ id: 'c' + k, account: o.acct || 'ads-1' }],
      daily: Object.fromEntries(DAYS.map((d, j) => [d, 1000000 * (j + 1 + k)])), daily_dated: Object.fromEntries(DAYS.map((d, j) => [d, 990000 * (j + 1 + k)])),
      installs_daily: Object.fromEntries(DAYS.map(d => [d, 3])), convval_daily: Object.fromEntries(DAYS.map((d, j) => [d, 0.5 * (j + 1)])),
      convval_day1_daily: Object.fromEntries(DAYS.map((d, j) => [d, 0.25 * (j + 1)])) }])) });
  const FXM = (r, prov = '2026-11') => ({ v: 1, r, src: Object.fromEntries(Object.keys(r).map(m => [m, 'finance'])), prov, fin_at: '2026-11-30T00:00:00Z', cfg: { manual: {} } });
  const cut = (d, last) => Object.assign(d, { placements: d.placements.map(p => Object.assign({}, p, { daily: p.daily.filter(r => r[0] <= last) })) });

  // ── C-A2: the root + its re-keyed copy (names, ids, accounts made new; pooled numbers made different) ─────────────────
  await step('ca2', async () => {
    const r = {};
    // the live root (QA_SITE, read at run time only) or the engine's mock build; its copy: every name, AdMob account and id made new
    let base = null; r.real = false;
    if (process.env.QA_SITE) { try { base = JSON.parse(zlib.gunzipSync(fs.readFileSync(process.env.QA_SITE + '/dashboard.json.gz')).toString('utf8')); r.real = true; } catch (e) { base = null; } }
    if (!base && mockPath) base = JSON.parse(zlib.gunzipSync(fs.readFileSync(mockPath)).toString('utf8'));
    const rekey = d => { let t = JSON.stringify(d); const names = [...new Set([].concat((d.apps_catalog || []).map(c => c.app_name), (d.apps || []).map(x => x.name), (d.placements || []).map(x => x.app),
        Object.keys(d.countries_daily || {}), Object.keys(d.bqu || {})).filter(x => typeof x === 'string' && x))].sort((a, b) => b.length - a.length);
      names.forEach(n => { t = t.split(JSON.stringify(n)).join(JSON.stringify(n + ' Two')); });
      t = t.replace(/pub-(\d+)/g, 'pub-$10').replace(/pub-mock/g, 'pub-mockb').replace(/app~/g, 'appb~').replace(/"ca~/g, '"cb~'); return JSON.parse(t); };
    const A = base || dash([A1, A2]), B = rekey(A);
    // the copy's pooled numbers, all different from the root's
    B.alerts = Object.assign({}, B.alerts, { min_share: 0.02, min_usd: 25 });
    B.active = Object.assign({}, B.active, { market: { latest: { pct: -7 }, weeks: [] } });
    B.value = Object.assign({}, B.value || {}, { horizon: 60, spend_ccy: 'USD' });
    B.be = Object.assign({}, B.be || {}, { pv: 0.3, lag: 4, origin: '2026-10-01', calib: '2026-10-02' });
    B.cpi = Object.assign({}, B.cpi || {}, { t: '2026-11-25', agent: { v: 1, mode: 'off' } });
    B.roas = Object.assign({}, B.roas || {}, { note: 'beta note', d0: { fixed_till: '2026-11-20' } });
    B.notify = { dry_run: false, telegram: true, email: true }; B.generated_at = '2026-11-30T09:00:00+00:00';
    const pooled = 'JSON.stringify([DATA.alerts.min_share,DATA.alerts.min_usd,DATA.active&&DATA.active.market,DATA.value&&DATA.value.horizon,DATA.value&&DATA.value.spend_ccy,'
      + '[DATA.be&&DATA.be.pv,DATA.be&&DATA.be.lag,DATA.be&&DATA.be.origin,DATA.be&&DATA.be.calib],DATA.cpi&&DATA.cpi.t,DATA.cpi&&DATA.cpi.agent,DATA.roas&&DATA.roas.note,DATA.roas&&DATA.roas.d0,DATA.notify])';
    world({ a: A, b: B });
    // the per-app portfolio files with their own pooled parts (f4c, lateness, bench) and an index-based file on other dates
    const PF = (base, seed) => {
      FILES[base + '/roi.json.gz'] = gz({ v: 1, T: [0, 1, 7], ccy: seed === 1 ? 'INR' : 'USD', f4c: { live: seed }, apps: [{ app: 'x' + seed }], life: [['2026-11-01', 1, 2, 3], ['2026-11-0' + (1 + seed), 10, 20, 30], ['2026-11-2' + (1 + seed), 100 * seed, 0, 0]],   // (the last: a day after its own till)
        life_till: '2026-11-2' + seed, mix: { adm: { '2026-11': 5 }, m: { '2026-11': { a: 1 } }, sp: { '2026-11': [1, 2] }, till: '2026-11-2' + seed }, months: [['2026-11', 1, 2, [1, 2], 3, 4, 5]], rows: [['2026-11-01', 1, 2, [3], 4, 5, 6]] });
      FILES[base + '/uninstall.json.gz'] = gz({ v: 1, apps: [{ app: 'u' + seed }], consts: { k: 1 }, lateness: { fetches: seed }, no_ga4: [] });
      FILES[base + '/scr_all.json.gz'] = gz({ v: 1, apps: { ['id' + seed]: {} }, bench: { apps: seed, min: { req: seed } } });
      FILES[base + '/deductions_daily.json'] = Buffer.from(JSON.stringify({ dates: seed === 1 ? ['2026-11-27', '2026-11-28'] : ['2026-11-26', '2026-11-28'], units: { ['u' + seed]: { app_name: 'x' } }, data: { ['u' + seed]: [[0, 5, 4], [1, 7, 6]] } }));
    };
    PF('', 1); PF('/t/beta', 2);
    await open('/t/all/');
    const D = run('DATA');
    const n = x => x === undefined ? null : JSON.parse(JSON.stringify(x));
    r.sum = { kpis: n(D.kpis), alerts: n(D.alerts.counts), active: n(D.active && D.active.counts), a: [n(A.kpis), n(A.alerts.counts), n(A.active && A.active.counts)] };
    const byId = (L, k) => Object.fromEntries((L || []).map(x => [x[k], canon(x)]));
    const jp = byId(D.placements, 'id'), bp = byId(B.placements, 'id'), ap = byId(A.placements, 'id');
    r.rows_same = Object.keys(bp).every(k => jp[k] === bp[k]) && Object.keys(ap).every(k => jp[k] === ap[k]) && D.placements.length === A.placements.length + B.placements.length;
    r.rows_bad = [Object.keys(ap).filter(k => jp[k] !== ap[k]).length, Object.keys(bp).filter(k => jp[k] !== bp[k]).length, D.placements.length - A.placements.length - B.placements.length];   // (counts only: no ids in the report)
    r.maps_same = ['countries_daily', 'bqu', 'app_icons'].every(m => Object.keys(B[m] || {}).every(k => canon(D[m][k]) === canon(B[m][k])))
      && Object.keys((B.roas || {}).by_app || {}).every(k => canon(D.roas.by_app[k]) === canon(B.roas.by_app[k]));
    r.gen = D.generated_at; r.gen_want = [A.generated_at, B.generated_at].sort((x, y) => Date.parse(x) - Date.parse(y))[0]; r.key = D.all_key;
    const bApp = B.apps_catalog[0].app_name, aApp = A.apps_catalog[0].app_name;
    ctx.__b = bApp; ctx.__a = aApp;
    r.pooled = { b_ctx: run(`allAt(__b,()=>${pooled})`), a_ctx: run(`allAt(__a,()=>${pooled})`), b_app: run(`(APP=__b, (()=>{ const v=${pooled}; APP=''; return v; })())`),
      want_b: JSON.stringify([0.02, 25, B.active.market, 60, 'USD', [0.3, 4, '2026-10-01', '2026-10-02'], '2026-11-25', B.cpi.agent, 'beta note', B.roas.d0, B.notify]),
      want_a: JSON.stringify([A.alerts.min_share, A.alerts.min_usd, (A.active || {}).market, (A.value || {}).horizon, (A.value || {}).spend_ccy,
        [(A.be || {}).pv, (A.be || {}).lag, (A.be || {}).origin, (A.be || {}).calib], (A.cpi || {}).t, (A.cpi || {}).agent, (A.roas || {}).note, (A.roas || {}).d0, A.notify]) };
    r.valH = run(`[valH({app_id:${JSON.stringify(B.apps_catalog[0].app_id)}}),valH({app_id:${JSON.stringify(A.apps_catalog[0].app_id)}})]`);
    // the lazy pooled parts: each app's company's own (f4c, lateness, bench), and summed / re-indexed parts
    const roi = await run(`fetchGzJson('roi.json.gz?t=1')`), uni = await run(`fetchGzJson('uninstall.json.gz?t=1')`), scr = await run(`fetchGzJson('scr_all.json.gz?t=1')`);
    ctx.__roi = roi; ctx.__uni = uni; ctx.__scr = scr;
    r.lazy_pooled = run(`JSON.stringify([allAt(__b,()=>[__roi.f4c.live,__uni.lateness.fetches,__scr.bench.apps]),allAt(__a,()=>[__roi.f4c.live,__uni.lateness.fetches,__scr.bench.apps])])`);
    r.roi = { ccy: roi.ccy, life: n(roi.life), till: roi.life_till, mix: n(roi.mix), months: n(roi.months), apps: roi.apps.map(x => x.app) };
    const ded = await run(`dfetch('deductions_daily.json?t=1').then(r=>r.json())`);
    r.ded = n(ded);
    r.lines = lines().map(l => l.t);
    return r;
  });

  // ── C-A14: money and windows: $ per company, a partner's own 💱 month, a non-INR Ads company, a UTC-8 partner ───────────
  await step('ca14', async () => {
    const r = {};
    const B4 = { id: 'ca-app-' + PB + '~204', name: 'Sky' };
    const setup = () => {
      const a = dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00' });
      Object.assign(a, { fx_month: FXM({ '2026-10': 88, '2026-11': 89 }), usd_inr: 89, roas: ADS([A1, A2], { ccy: 'INR' }) });
      const b = cut(dash([B3, B4], { gen: '2026-11-30T09:30:00+00:00' }), '2026-11-29');
      Object.assign(b, { fx_month: FXM({ '2026-10': 95, '2026-11': 89 }), usd_inr: 90, roas: ADS([B3, B4], { ccy: 'EUR', acct: 'ads-2' }),
        today_date: '2026-11-29', latest_complete: '2026-11-28', report_tz: 'America/Los_Angeles' });
      world({ a, b });
    };
    const codes = {};
    for (const R of ['7d', 'yesterday', 'month']) {
      for (const v of ['USD', 'INR']) {
        const k = R + '_' + v, pre = `RANGE=${JSON.stringify(R)}; CURVIEW=${JSON.stringify(v)}; window.__ax=null; WINM=null;`;
        // money as the page prints it (× cfx()): All apps on the first company's rates; an app (its context) on its own
        codes[k] = `(()=>{ ${pre} const o={}, oc={}; (DATA.placements||[]).forEach(p=>{ o[p.id]=sumDaily(p.daily,winOf(p.app)||curWin()).earn*cfx();`
          + ` oc[p.id]=allAt(p.app,()=>sumDaily(p.daily,curWin()).earn*cfx()); });`
          + ` const sp=spendByApp(curWin()), cv=convvalByApp(curWin()), tot=Object.values(o).reduce((a,b)=>a+b,0);`
          + ` const dw=dateWiseRows(curWinArr(),undefined,curWinArr); return {units:o,uctx:oc,spend:sp,cv,tot,dw:dw.reduce((a,x)=>a+x.rev,0)*cfx(),dws:dw.reduce((a,x)=>a+x.spend,0),dwn:dw.reduce((a,x)=>a+x.newrev,0),lbl:curWinLabel(),win:(w=>[w[0],w[w.length-1]])(curWinArr())}; })()`;
      }
    }
    codes.fx_b = `(CURVIEW='INR', allAt('Weather',()=>[fxM('2026-10-10'),kR('2026-10-10'),cfx()]))`;
    codes.fx_a = `(CURVIEW='INR', allAt('Calc',()=>[fxM('2026-10-10'),kR('2026-10-10'),cfx()]))`;
    codes.fx_page = `(CURVIEW='INR', [fxM('2026-10-10'),kR('2026-10-10'),cfx()])`;
    const P = await pageVals(setup, codes);
    r.P = P;
    r.lines = lines().map(l => l.t); r.html = run('allLinesHtml()');
    r.end = run(`allDayEnd('2026-11-29','America/Los_Angeles')`);
    return r;
  });

  // ── C-U20 (D32): companies on different windows → the label most companies with data share (as on one company's page) +
  //    only the others' "name: days"; a tie: the first; no data in the range: "is range me data nahi"; all the same: '' ──────
  await step('cu20', async () => {
    world(); await open('/t/all/'); run('window.__ax=null; WINM=null; APP=""; __CO=CO; __aa=allAt; __n=ALLN; 1');
    const T = 'Today · 8 Dec · live', Y = 'Today · 7 Dec · live', N = 'is range me data nahi', d8 = ['2026-12-08'], d7 = ['2026-12-07'];
    // each company: [name, its window (first … last day), its own label, its own dates label]
    const at = cos => { run(`CO=${JSON.stringify(cos.map(c => ({ name: c[0], D: {} })))}; ALLN=${cos.length};
      __W=${JSON.stringify(cos.map(c => c[1]))}; __L=${JSON.stringify(cos.map(c => c[2]))}; __D=${JSON.stringify(cos.map(c => c[3]))};
      allAt=(i,f)=>f===curWinArr?__W[i]:f===curWinDates?__D[i]:__L[i]; 1`);
      try { return [run('allWinLbl(curWinLabel)'), run('allWinLbl(curWinDates)')]; } finally { run('CO=__CO; allAt=__aa; ALLN=__n; 1'); } };
    return {
      two_one: at([['Alpha', d8, T, '8 Dec · live'], ['Beta', d8, T, '8 Dec · live'], ['Gamma', d7, Y, '7 Dec · live']]),
      one_two: at([['Alpha', d8, T, '8 Dec · live'], ['Beta', d7, Y, '7 Dec · live'], ['Gamma', d7, Y, '7 Dec · live']]),
      tie: at([['Alpha', ['2026-11-09', '2026-12-08'], '9 Nov–8 Dec · 30d', '9 Nov–8 Dec · 30d'],
        ['Gamma', ['2026-11-08', '2026-12-07'], '8 Nov–7 Dec · 30d', '8 Nov–7 Dec · 30d']]),
      empty: at([['Alpha', d8, T, '8 Dec · live'], ['Beta', d8, T, '8 Dec · live'], ['Gamma', [], N, N]]),
      most_empty: at([['Alpha', d8, T, '8 Dec · live'], ['Beta', [], N, N], ['Gamma', [], N, N]]),
      same: at([['Alpha', d8, T, '8 Dec · live'], ['Gamma', d8, T, '8 Dec · live']]),
    };
  });

  // ── "Last year" (28 Dec 2026): a company without a day of it — its app's row says "—", never "$0"; the other's numbers stay ──
  await step('years', async () => {
    const a = dash([A1]), b = dash([B3]); a.placements[0].daily.unshift(['2025-11-05', 5e6, 1000, 90, 80, 2]);
    world({ a, b }); await open('/t/all/'); await settle();
    const at = k => { run(`RANGE='${k}'; window.__ax=null; WINM=null; 1`); return [...run('renderOverview().innerHTML').matchAll(/<tr class="clk"[^>]*>([\s\S]*?)<\/tr>/g)]
      .map(m => [...m[1].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map(x => x[1].replace(/<[^>]+>/g, ' ').trim()).slice(1, 3)); };
    const cards = () => [...run('renderPlacements().innerHTML').matchAll(/<div class="appstat"[^>]*>([\s\S]*?)<div class="hbar">/g)]   // the app cards of Revenue & Ad units
      .map(m => [...m[1].matchAll(/<div class="[nt]"[^>]*>([\s\S]*?)<\/div>/g)].map(x => x[1]).slice(0, 4));
    run(`__cv=CURVIEW; CURVIEW='USD'; 1`); const r = { last: at('lastyear'), lastc: cards(), year: at('year'), yearc: cards() }; run(`CURVIEW=__cv; RANGE='7d'; window.__ax=null; WINM=null; 1`); return r;
  });

  // ── C-A20 (second half): an unmatched Google Ads app of one company that another company's app spends on (same store, same
  //    Ads account): not counted twice; a different Ads account stays ────────────────────────────────────────────────────
  await step('ca20b', async () => {
    const r = {};
    const u = (sid, acct, v) => ({ store_id: sid, spend_usd_micros: 3 * v, n_campaigns: 1, sample: ['x'], campaigns: [{ id: 'q', account: acct }],
      daily: { '2026-11-01': v, '2026-11-02': 2 * v }, daily_dated: { '2026-11-01': v - 1, '2026-11-02': 2 * v - 1 } });
    const a = dash([A1, A2]); a.roas = Object.assign(ADS([A1, A2]), { unmatched_spend_usd: 1000, unmatched_spend_dated: 900,
      unmatched_apps: [u('com.201', 'ads-2', 100), u('com.203', 'ads-9', 50), u('com.999', 'ads-2', 10)] });
    const b = dash([B1, B3]); b.roas = ADS([B1, B3], { acct: 'ads-2' });
    world({ a, b }); const D = await open('/t/all/');
    r.kept = D.roas.unmatched_apps.map(x => x.store_id); r.usd = D.roas.unmatched_spend_usd; r.dated = D.roas.unmatched_spend_dated;
    r.lines = lines().map(l => l.t);
    r.a_same = canon(JSON.parse(run('JSON.stringify(CO[0].D.roas)'))) === canon(a.roas);
    return r;
  });

  // ── C-A20 + D26: a partner's campaign read through the owner's Google Ads (account "owner-1", via) that the root's
  //    unmatched app spends on — the same campaign id: not counted twice; the alias alone never matches ──────────────────────
  await step('ca20c', async () => {
    const r = {};
    const u = (sid, camps, v) => ({ store_id: sid, spend_usd_micros: 3 * v, n_campaigns: camps.length, sample: ['x'], campaigns: camps,
      daily: { '2026-11-01': v, '2026-11-02': 2 * v }, daily_dated: { '2026-11-01': v - 1, '2026-11-02': 2 * v - 1 } });
    const a = dash([A1, A2]); a.roas = Object.assign(ADS([A1, A2]), { unmatched_spend_usd: 1000, unmatched_spend_dated: 900,
      unmatched_apps: [u('com.201', [{ id: 'c0', account: 'ads-7' }], 100), u('com.203', [{ id: 'z9', account: 'owner-1', via: 'owner' }], 50)] });
    const b = dash([B1, B3]); b.roas = ADS([B1, B3], { acct: 'owner-1' });
    Object.values(b.roas.by_app).forEach(e => e.campaigns.forEach(c => { c.via = 'owner'; }));
    world({ a, b }); const D = await open('/t/all/');
    r.kept = D.roas.unmatched_apps.map(x => x.store_id); r.usd = D.roas.unmatched_spend_usd; r.dated = D.roas.unmatched_spend_dated;
    r.lines = lines().map(l => l.t);
    return r;
  });

  // ── N20: the Studio files on one span (a partner a day behind) and the older-days file; the series code round trip ─────
  await step('studio', async () => {
    const r = {};
    const enc = v => run(`allEnc(${JSON.stringify(v)})`), dec = s => run(`allDec(${JSON.stringify(s)})`);
    r.rt = [[1, 2, 3, null, -5, 1000000, 999], [null, null], [], [0, 0, 7]].map(v => JSON.stringify(dec(enc(v))) === JSON.stringify(v));
    const st = (S, E, n, ids, seed) => ({ v: 1, meta: { S, E, n, H0: '2026-11-0' + seed, gen: 'g' + seed, hist: 'active_studio_old.json.gz', bandDays: 3, today: '2026-11-3' + (seed - 1), lag: 2 },
      apps: ids.map((id, k) => ({ id, nw: enc(Array.from({ length: n }, (_, i) => 10 * seed + i)), a1: enc(Array.from({ length: n }, (_, i) => i + k)), pre: enc([7, 8, 9]),
        bnd: { lo: enc([1, 2, 3]), hi: enc([4, 5, 6]), med: enc([2, 3, 4]) } })), alerts: [{ a: 0, kind: 'x' }], noga: [{ id: 'n' + seed }] });
    world();
    FILES['/active_studio.json.gz'] = gz(st('2026-11-20', '2026-11-27', 8, ['ia1'], 1));
    FILES['/t/beta/active_studio.json.gz'] = gz(st('2026-11-19', '2026-11-26', 8, ['ib1', 'ib2'], 2));
    const hist = (S, n, ids, seed) => ({ v: 1, S, n, gen: 'g' + seed, apps: Object.fromEntries(ids.map(id => [id, { nw: enc(Array.from({ length: n }, (_, i) => 100 * seed + i)), a1: enc(Array.from({ length: n }, (_, i) => -i)), bnd: { lo: enc([9]) } }])) });
    FILES['/active_studio_old.json.gz'] = gz(hist('2026-11-01', 19, ['ia1'], 1));
    FILES['/t/beta/active_studio_old.json.gz'] = gz(hist('2026-11-02', 17, ['ib1', 'ib2'], 2));
    await open('/t/all/');
    const J = await run(`fetchGzJson('active_studio.json.gz?t=1')`), H = await run(`fetchGzJson('active_studio_old.json.gz?t=1')`);
    r.meta = { S: J.meta.S, E: J.meta.E, n: J.meta.n, H0: J.meta.H0, gen: J.meta.gen, bandDays: J.meta.bandDays, apps: J.meta.apps, today: J.meta.today };
    r.ia1 = { nw: dec(J.apps[0].nw), a1: dec(J.apps[0].a1), pre: dec(J.apps[0].pre), lo: dec(J.apps[0].bnd.lo) };
    r.ib1 = { nw: dec(J.apps[1].nw), lo: dec(J.apps[1].bnd.lo) };
    r.alerts = J.alerts.map(x => x.a); r.noga = J.noga.map(x => x.id);
    r.hist = { S: H.S, n: H.n, gen: H.gen, ia1: dec(H.apps.ia1.nw).length, ib1: dec(H.apps.ib1.nw), ib1lo: dec(H.apps.ib1.bnd.lo) };
    r.lines = lines().map(l => l.t);
    // the 5-minute refresh (same builds, the Studio files not fetched again): the Studio's line stays with its still-joined data
    await run('loadDashboardData()');
    r.after_refresh = run('allLinesHtml()').includes('Beta Demo: active_studio.json.gz ka today 2026-11-31 — All me 2026-11-30');
    return r;
  });


  // ══ stage 3 (stores and writes, §5 'Kept') ═══════════════════════════════════════════════════════════════════
  // a recording store API: answer(store, sub, url, body) per request; every request kept as {store, path, t, body}
  const REQS = [], qT = u => { const m = /[?&]t=([^&]*)/.exec(u); return m ? decodeURIComponent(m[1]) : null; };
  const store = (prefix, answer) => async (url, opt) => {
    const t = qT(url), st = t === null ? 'alpha' : t, body = opt && opt.body ? JSON.parse(opt.body) : null, sub = url.split('?')[0].slice(prefix.length);
    REQS.push({ store: st, method: (opt && opt.method) || 'GET', sub, t, body });
    const [code, j] = await answer(st, sub, url, body);
    return resp(code, Buffer.from(JSON.stringify(j)));
  };
  const D30 = '2026-11-30', D29 = '2026-11-29', kOf = a => sha12(a.id);

  // ── C-A11: Review in All: every company's frozen cards and own state together; each write to its card's company ────────
  await step('ca11', async () => {
    const r = {};
    const card = (a, k7, o = {}) => ({ key: kOf(a), app_id: a.id, name: a.name, dname: a.name, acct: '', pkg: '', size: o.small ? 'chhoti' : 'badi', small: !!o.small, k7, kp7: k7,
      y: 1, us: 1, spend: 0, paisa: 0, tier: o.tier || 'normal', nb: o.nb || [], head: { text: 'x', chip: null, age: null }, f: {} });
    const doc = (cards, order, built, n) => ({ v: 1, day: D30, weekday: 'Mon', built_at: built, ready_ist: '09:00', built_from: { generated_at: 'g' }, data: { admob_till: D29, w7: { from: '2026-11-23', to: D29 } },
      fx: 88, feats: [['rev', 'Revenue']], consts: {}, counts: { apps: cards.length, attn: order.top.length, ok: order.ok.length, small: order.small.length, nb: n, red: order.top.length, amber: 0, failed: 0 },
      order, how: ['Har app ka ek card.', 'Sab ' + cards.length + ' apps review hote hi Summary khulta hai.'], apps: cards });
    const stf = (cards, card_at) => ({ v: 1, day: D30, card_built_at: card_at, built_at: card_at.replace('03:', '04:'), meta: { counts: { apps: cards.length }, how: ['Sab ' + cards.length + ' apps review hote hi Summary khulta hai.'], gen: 'g' + card_at.slice(14, 16) },
      feats: [['rev', 'Revenue']], apps: cards.map((c, i) => ({ key: c.key, id: c.app_id, name: c.name, grp: c.small ? 'small' : (c.tier === 'red' ? 'top' : 'ok'), gi: 0, rank: i + 1, k7: c.k7, nb: c.nb, small: c.small, f: {} })) });
    const ca = [card(A1, 50, { tier: 'red' }), card(A2, 8)], cb = [card(B1, 70, { tier: 'red', nb: ['rev'] }), card(B2, 20), card(B3, 1, { small: true })];
    const A_AT = '2026-11-30T03:00:00Z', B_AT = '2026-11-30T03:30:00Z';
    const idx = (days, card_at, open, stv) => ({ v: 1, go_live: days[0].d, open_day: open, today_ist: D30, ready_ist: '09:00', pending_today: false, retry: false, next_snapshot: '2026-12-01T09:00:00+05:30',
      days: days.map(x => ({ ...x, file: 'review/days/' + x.d + '.json.gz' })), open_apps: {}, studio: { [D30]: { file: 'review/studio/' + D30 + '.json.gz', v: stv, card: card_at } } });
    const files = () => {
      FILES['/review/index.json'] = Buffer.from(JSON.stringify(idx([{ d: '2026-11-28', apps: 2, top: 1, small: 0 }, { d: D30, apps: 2, top: 1, small: 0 }], A_AT, D30, 'va')));
      FILES['/t/beta/review/index.json'] = Buffer.from(JSON.stringify(idx([{ d: D29, apps: 3, top: 1, small: 1 }, { d: D30, apps: 3, top: 1, small: 1 }], B_AT, D30, 'vb')));
      FILES['/review/days/' + D30 + '.json.gz'] = gz(doc(ca, { top: [kOf(A1)], ok: [kOf(A2)], small: [] }, A_AT, 0));
      FILES['/t/beta/review/days/' + D30 + '.json.gz'] = gz(doc(cb, { top: [kOf(B1)], ok: [kOf(B2)], small: [kOf(B3)] }, B_AT, 1));
      FILES['/review/studio/' + D30 + '.json.gz'] = gz(stf(ca, A_AT)); FILES['/t/beta/review/studio/' + D30 + '.json.gz'] = gz(stf(cb, B_AT));
    };
    // each company's store: the same ids (1) in both, so a join that kept them would collide
    let FAIL = {};
    const dayOf = (st, d) => { const k = st === 'beta' ? kOf(B1) : kOf(A1);
      return { d, open_day: D30, writable: d === D30, rev: st === 'beta' ? 7 : 4, states: { [k]: { st: 'ok', who: 'x@example.test', at: '2026-11-30T05:00:00Z' } },
        notes: [{ id: 1, app: k, text: st + ' note', who: 'x@example.test', at: '2026-11-30T05:00:00Z' }], flags: [{ id: 1, app: k, feature: 'rev', status: 'open', day: D30, raised_by: 'x@example.test' }],
        snoozes: [], prev: { d: D29, kal: [k] }, log: [{ id: st === 'beta' ? 7 : 4, at: st === 'beta' ? '2026-11-30T06:00:00Z' : '2026-11-30T05:00:00Z', who: 'x@example.test', act: 'ok', app: k }] }; };
    const rvAns = async (st, sub, url, body) => {
      if (FAIL[st]) return [FAIL[st], { error: 'server_error', msg: 'x' }];
      if (st === 'all') return [400, { error: 'bad_request', msg: 'Galat request (t)', field: 't' }];
      const d = new URLSearchParams(url.split('?')[1] || '').get('d') || D30;
      if (sub === 'me') return [200, { email: 'o@example.test', admin: true, open_day: D30, go_live: st === 'beta' ? D29 : '2026-11-28', server_time: 'now' }];
      if (sub === 'day') return [200, dayOf(st, d)];
      if (sub === 'calendar') return [200, { days: { [D29]: { rev: st === 'beta' ? 3 : 0, kal: 0, flag: 0, notes: 0, people: 1 }, [D30]: { rev: 2, kal: 1, flag: 0, notes: 1, people: 1 } } }];
      if (sub === 'decide') return [200, { ok: true, rev: 9, flag: { id: body.flag_id, app: 'x', feature: 'rev', status: 'closed', decision: 'ok' } }];
      if (body.act === 'bulk_ok') return [200, { ok: true, rev: 9, d: body.d, changed: body.apps, states: Object.fromEntries(body.apps.map(k => [k, { st: 'ok' }])) }];
      return [200, { ok: true, rev: 9, d: body.d, app: body.app, state: { st: 'ok' }, notes: [{ id: 2, app: body.app, text: 'n' }], flags: [{ id: 3, app: body.app, feature: 'rev', status: 'open', day: D30 }], snoozes: [] }];
    };
    world(); files(); REQS.length = 0;
    for (const n of ['me', 'day', 'calendar', 'action', 'decide']) API['/api/review/' + n] = store('/api/review/', rvAns);
    await open('/t/all/');
    // the index, the open day's cards and its Studio file, as the Review tab loads them
    const ir = await run('rvFetchIndex()'); ctx.__idx = ir.idx; run('RV.idx=__idx');
    r.idx = { days: ir.idx.days, open_day: ir.idx.open_day, go_live: ir.idx.go_live, studio: ir.idx.studio[D30], on: ir.idx._on };
    const D = await run(`rvLoadDoc('${D30}')`);
    r.doc = { order: D.order, apps: D.apps.map(a => a.name), counts: D.counts, how: D.how[D.how.length - 1], built_at: D.built_at };
    const P = ir.idx.studio[D30], S = await run(`fetchGzJson(${JSON.stringify(P.file + '?v=' + encodeURIComponent(P.v))})`);
    r.studio = { apps: S.apps.map(a => [a.name, a.grp, a.gi, a.rank]), counts: S.meta.counts, how: S.meta.how[0], card: S.card_built_at,
      valid: !!(S && S.v === 1 && S.day === D30 && S.card_built_at === P.card && S.meta && Array.isArray(S.apps) && Array.isArray(S.feats)), same_as_doc: S.card_built_at === D.built_at,
      file_gets: FETCHED.filter(u => /review\/studio\//.test(u)).map(u => u.split(' ')[1]) };
    // the state: every company's store, merged; ids never collide; each store's writable its own
    REQS.length = 0;
    const me = await run('rvApi("GET","me")'), day = await run(`rvApi("GET","day?d=${D30}")`), cal = await run(`rvApi("GET","calendar?from=2026-11-28&to=${D30}")`);
    ctx.__me = me.data; ctx.__day = day.data; run('RV.me=__me; RV.auth=true; RV.newDay=null; rvSetS(__day)');
    r.state = { me_open: me.data.open_day, go_live: me.data.go_live, notes: day.data.notes.map(n => [n.id, n.text]), flags: day.data.flags.map(f => f.id), rev: day.data.rev, w: day.data._w,
      kal: day.data.prev.kal.length, log: day.data.log.map(x => x._i), cal: cal.data.days, gets: REQS.map(q => q.store + ' ' + q.sub) };
    r.can = run(`[${JSON.stringify(kOf(A1))},${JSON.stringify(kOf(B1))}].map(k=>rvCanWrite(k))`);
    // writes: each to its card's company, with the store's own ids
    REQS.length = 0;
    const nB = day.data.notes.find(n => n.text === 'beta note'), fA = day.data.flags.find(f => f.app === kOf(A1));
    const w1 = await run(`rvApi("POST","action",{d:'${D30}',app:${JSON.stringify(kOf(B1))},act:'ok',live:true})`);
    await run(`rvApi("POST","action",{d:'${D30}',app:${JSON.stringify(kOf(A2))},act:'kal',live:true})`);
    await run(`rvApi("POST","action",{d:'${D30}',app:${JSON.stringify(kOf(B1))},act:'note_edit',note_id:${nB.id},note:'x',live:true})`);
    await run(`rvApi("POST","action",{d:'${D30}',app:${JSON.stringify(kOf(A1))},act:'unflag',flag_id:${fA.id},feature:'rev',live:true})`);
    const dc = await run(`rvApi("POST","decide",{flag_id:${day.data.flags.find(f => f.app === kOf(B1)).id},decision:'ok',note:''})`);
    const bk = await run(`rvApi("POST","action",{d:'${D30}',act:'bulk_ok',apps:${JSON.stringify([kOf(A2), kOf(B2), kOf(B3)])}})`);
    r.writes = REQS.map(q => ({ store: q.store, method: q.method, sub: q.sub, t: q.t, body: q.body }));
    r.w1 = { notes: w1.data.notes.map(n => n.id), flags: w1.data.flags.map(f => f.id) }; r.decide_flag = dc.data.flag.id;
    r.bulk = { changed: bk.data.changed, states: Object.keys(bk.data.states).length };
    // one store failing: only its cards read-only, with a line; the others still write
    FAIL = { beta: 500 }; REQS.length = 0;
    const d2 = await run(`rvApi("GET","day?d=${D30}")`); ctx.__day = d2.data; run('rvSetS(__day)');
    r.fail = { ok: d2.ok, w: d2.data._w, notes: d2.data.notes.length, can: run(`[${JSON.stringify(kOf(A1))},${JSON.stringify(kOf(B1))}].map(k=>rvCanWrite(k))`),
      lines: lines().map(l => l.t).filter(t => /Review/.test(t)) };
    FAIL = {};
    // the whole tab, end to end (index → me → the open day's cards → the merged day)
    run('rvReload()'); await settle(80);
    r.e2e = { keys: run('RV.doc?RV.doc.apps.map(a=>a.key).length:-1'), w: run('JSON.stringify(RV.S&&RV.S._w)'), err: run('RV.err||RV.idxErr||RV.meErr||null') };
    // a company whose Review has not started (404): left out with one line
    world(); files(); delete FILES['/t/beta/review/index.json'];
    for (const n of ['me', 'day', 'calendar', 'action', 'decide']) API['/api/review/' + n] = store('/api/review/', rvAns);
    await open('/t/all/'); const i2 = await run('rvFetchIndex()');
    r.not_started = { ok: i2.ok, days: i2.idx.days.map(x => x.d), lines: lines().map(l => l.t).filter(t => /Review/.test(t)) };
    r.t_all = FETCHED.filter(u => /\/api\/review\//.test(u) && /[?&]t=all\b/.test(u));
    return r;
  });

  // ── C-A12: 📌/📅 and CPI levels: every company store + All's own; '*' scoped; each write to its store ────────────────────
  await step('ca12', async () => {
    const r = {};
    const mk = (id, app, name) => ({ id, app_id: app, date: '2026-11-20', name, who: 'o@example.test', at: '2026-11-21T00:00:00Z' });
    const MK = { alpha: [mk(1, A1.id, 'a1'), mk(2, '*', 'a-star')], beta: [mk(1, B3.id, 'b3'), mk(2, '*', 'b-star')], all: [mk(1, '*', 'all-star')] };
    let FAIL = {};
    const mAns = async (st, sub, url, body) => {
      if (FAIL[st]) return [FAIL[st], { ok: false, error: 'x', msg: 'x' }];
      if (sub === '') { if (!body) return [200, { marks: MK[st], compares: [], me: 'o@example.test', admin: true }];
        const m = mk(9, body.app_id, body.name); return [200, { ok: true, mark: m, dup: false, marks: MK[st].concat([m]), compares: [] }]; }
      return [200, { ok: true, id: body.id, kind: 'date', marks: MK[st].filter(x => x.id !== body.id), compares: [] }];
    };
    world(); API['/api/marks'] = store('/api/marks', mAns); API['/api/marks/delete'] = store('/api/marks', mAns);
    await open('/t/all/'); REQS.length = 0;
    await run('(UANY.marks=null, UANY.marksErr="", UANYP.marks=null, anyMarksP())');
    r.gets = REQS.map(q => q.t);
    r.ids = run('UANY.marks.map(m=>m.id)');
    r.for_a1 = run(`anyMarksFor(${JSON.stringify(A1.id)}).map(m=>m.name)`); r.for_b3 = run(`anyMarksFor(${JSON.stringify(B3.id)}).map(m=>m.name)`);
    r.label = run(`anyMarksHtml({app_id:${JSON.stringify(B3.id)}})`).match(/b-star[^<]*/)[0];
    REQS.length = 0;
    const addB = await run(`anyApi('POST','',{app_id:${JSON.stringify(B3.id)},date:'2026-11-22',name:'pin b'})`);
    await run(`anyApi('POST','',{app_id:'*',date:'2026-11-22',name:'pin all'})`);
    await run(`anyApi('POST','',{app_id:${JSON.stringify(A2.id)},date:'2026-11-22',name:'pin a'})`);
    const rowB = run(`UANY.marks.find(m=>m.name==='b3').id`), rowAll = run(`UANY.marks.find(m=>m.name==='all-star').id`);
    await run(`anyApi('POST','/delete',{id:${rowB}})`); await run(`anyApi('POST','/delete',{id:${rowAll}})`);
    r.writes = REQS.map(q => ({ store: q.store, method: q.method, t: q.t, sub: q.sub, body: q.body }));
    r.add_b = { id: addB.data.mark.id, s: addB.data.mark._s, n: addB.data.marks.length };
    FAIL = { beta: 500 }; REQS.length = 0;
    await run('(UANY.marks=null, UANY.marksErr="", UANYP.marks=null, anyMarksP())');
    r.fail = { names: run('UANY.marks.map(m=>m.name)'), lines: lines().map(l => l.t).filter(t => /📌/.test(t)) };
    // CPI levels
    const LV = { alpha: [{ id: 'a-aaa', at: '2026-11-20T00:00:00Z', act: 'pin', app: A1.id, fam: 'CPI' }], beta: [{ id: 'a-bbb', at: '2026-11-21T00:00:00Z', act: 'pin', app: B3.id, fam: 'CPI' }] };
    let LFAIL = {};
    const lAns = async (st, sub, url, body) => {
      if (LFAIL[st]) return [LFAIL[st], { error: 'x', msg: 'x' }];
      if (st === 'all') return [400, { error: 'bad_request', field: 't' }];
      if (!body) return [200, { actions: LV[st], me: 'o@example.test', admin: true, server_save: true }];
      const a = { id: 'a-new' + st, at: 'now', by: 'o@example.test', ...body }; return [200, { ok: true, action: a, actions: LV[st].concat([a]) }];
    };
    API['/api/levels'] = store('/api/levels', lAns); API['/api/levels/act'] = store('/api/levels', lAns);
    const LVR = 'CPX._.set({LVQ:{st:null,admin:false,save:false,acts:[]},PEND:[],LVBUSY:false})';
    REQS.length = 0; run(LVR); run('CPX._.lvLoad()'); await settle();
    r.lv = { gets: REQS.map(q => q.t), acts: run('CPX._.LVQ().acts.map(a=>a.id+"@"+a._s)'), off: run('JSON.stringify(CPX._.LVQ().off)') };
    run(`CPX._.set({OPEN:${JSON.stringify(B3.id)}})`); r.lv.can_b = run('CPX._.canAct()');
    REQS.length = 0;
    await run(`CPX._.lvSend({act:'auto',app:${JSON.stringify(B3.id)},fam:'CPI',from:'2026-11-29'})`);
    await run(`CPX._.lvSend({act:'undo',ref:'a-bbb'})`);
    run(`CPX._.set({OPEN:${JSON.stringify(A1.id)}})`);
    await run(`CPX._.lvSend({act:'auto',app:${JSON.stringify(A1.id)},fam:'CPI',from:'2026-11-29'})`);
    await run(`CPX._.lvSend({act:'undo',ref:'a-aaa'})`);
    r.lv.writes = REQS.map(q => ({ store: q.store, method: q.method, t: q.t, act: q.body.act, ref: q.body.ref || null }));
    r.lv.after = run('CPX._.LVQ().acts.map(a=>a.id+"@"+a._s)');
    LFAIL = { beta: 500 }; REQS.length = 0; run(LVR); run('CPX._.lvLoad()'); await settle();
    r.lv.fail = { acts: run('CPX._.LVQ().acts.map(a=>a.id)'), off: run('JSON.stringify(CPX._.LVQ().off)'), lines: lines().map(l => l.t).filter(t => /levels/.test(t)) };
    run(`CPX._.set({OPEN:${JSON.stringify(B3.id)}})`); r.lv.fail.can_b = run('CPX._.canAct()');
    run(`CPX._.set({OPEN:${JSON.stringify(A1.id)}})`); r.lv.fail.can_a = run('CPX._.canAct()');
    r.t_all = FETCHED.filter(u => /\/api\/(marks|levels)/.test(u) && /[?&]t=all\b/.test(u)).map(u => u.split(' ')[0] + ' ' + u.split(' ')[1].split('?')[0]);
    return r;
  });

  // ── C-A13: Settings / approvals / 💱 / forecast start from All: only the changed company's file, through its own ?t= ────────
  await step('ca13', async () => {
    const r = {};
    const FXA = FXM({ '2026-10': 88, '2026-11': 89 }), FXB = FXM({ '2026-10': 95, '2026-11': 89 });
    const a = dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', extra: { fx_month: FXA, roi: { starts: { [A1.id]: '2026-09-01' } } } });
    const b = dash([B1, B2, B3], { gen: '2026-11-30T09:30:00+00:00', extra: { fx_month: FXB, roi: { starts: { [B3.id]: '2026-10-01' } } } });
    world({ a, b });
    const SRV = {
      '/approved_ranges.json': { placements: { [uidOf(A1)]: { metrics: { ctr: { range: [0, 1] } } } }, note: 'alpha' },
      '/t/beta/approved_ranges.json': { placements: { [uidOf(B1)]: { metrics: { ctr: { range: [0, 2] } } } } },
      '/account_names.json': { [PA]: 'Alpha main' }, '/t/beta/account_names.json': { [PB]: 'Beta main' },
      '/app_names.json': {}, '/t/beta/app_names.json': { [B3.id]: 'Calc' },   // beta's own name for an app = a root app's name (N3 shows it with a suffix)
      '/selected_apps.json': { accounts: { [PA]: { decided: true, selected: [A1.id] } } }, '/t/beta/selected_apps.json': { accounts: { [PB]: { decided: true, selected: [B1.id] } } },
    };
    for (const [k, v] of Object.entries(SRV)) FILES[k] = Buffer.from(JSON.stringify(v));
    const cfg = store('/api/config/', async () => [200, { ok: true, commit_url: 'x' }]);
    API['/api/config/save'] = cfg;
    await open('/t/all/');
    run('loadApprovals(); loadAccNames(); loadAppNames(); loadAppSel();'); await settle(60);
    r.joined_name = run(`APPNAMES[${JSON.stringify(B3.id)}]`);   // N3: beta's own name shows with its suffix in All
    const saves = async code => { REQS.length = 0; await run(code); await settle(); return REQS.map(q => ({ t: q.t, file: q.body.file, content: q.body.content })); };
    r.acc = await saves(`(accNameSet(${JSON.stringify(PB)},'Beta renamed'), accNameSave())`);
    ELS['ad-nameinput'] = rec('input'); ELS['ad-nameinput'].value = 'Notes Pro';
    r.app = await saves(`(ADAPP=${JSON.stringify(B2.name + ' · Beta Demo')}, appNameSave())`);
    r.appr = await saves(`ghCommit([{path:['placements',${JSON.stringify(uidOf(A1))},'metrics','ctr','range'],value:[0,3]}],'',${JSON.stringify(uidOf(A1))})`);   // the ops bSetMetric builds
    r.sel = await saves(`(APPSEL.accounts[${JSON.stringify(PB)}]={decided:true,selected:[${JSON.stringify(B1.id)},${JSON.stringify(B2.id)}]}, APPSELDIRTY[${JSON.stringify(PB)}]=1, appPickSave())`);
    r.fc = await saves(`ROI._.fcSaveStart(${JSON.stringify(B3.id)},'2026-11-10')`);
    ELS['fxm-in'] = rec('input'); ELS['fxm-in'].value = '91.25';
    r.fx = await saves(`(FXCO=1, fxmSave('2026-10',false))`);
    r.none = await saves('accNameSave()');   // nothing changed since: no file sent
    // a company whose served file could not be read (500): never written over; the other company still saved
    STATUS['/t/beta/account_names.json'] = 500; run('loadAccNames()'); await settle(40);
    REQS.length = 0; r.unread_ok = await run(`(accNameSet(${JSON.stringify(PA)},'Alpha two'), accNameSet(${JSON.stringify(PB)},'Beta three'), cfgOps('config/account_names.json',[${JSON.stringify(PA)},${JSON.stringify(PB)}].map(k=>({path:[k],value:ACCNAMES[k]})),o=>o.path[0]))`); await settle();
    r.unread = REQS.map(q => ({ t: q.t, content: q.body.content }));
    r.t_all = FETCHED.filter(u => /\/api\/config\//.test(u) && /[?&]t=all\b/.test(u));
    return r;
  });


  // ── C-A13, one company built (a newly connected partner before its first build, or the root's file missing): ALLN = 1 → the
  // built company's own file through its own ?t= (the root: none), never ?t=all; nothing built (ALLN = 0): refused, nothing sent
  await step('ca13_one', async () => {
    const r = {};
    const cfg = store('/api/config/', async () => [200, { ok: true, commit_url: 'x' }]);
    for (const [gone, key] of [['/t/beta/dashboard.json.gz', 'root'], ['/dashboard.json.gz', 'beta']]) {
      world(); delete FILES[gone]; API['/api/config/save'] = cfg;
      await open('/t/all/'); await settle(40);
      const k = JSON.stringify(key === 'root' ? PA : PB);
      REQS.length = 0;
      const ok = await run(`cfgOps('config/account_names.json',[{path:[${k}],value:'One co'}],o=>o.path[0])`); await settle();
      r[key] = { alln: run('ALLN'), ok, reqs: REQS.map(q => ({ t: q.t, file: q.body.file, content: q.body.content })) };
    }
    run('ALLN=0'); REQS.length = 0;
    r.none_ok = await run(`cfgOps('config/account_names.json',[{path:[${JSON.stringify(PB)}],value:'x'}],o=>o.path[0])`); await settle();
    r.none_reqs = REQS.length;
    r.t_all = FETCHED.filter(u => /\/api\/config\//.test(u) && /[?&]t=all\b/.test(u));
    return r;
  });

  // ══ fix round 1 ══════════════════════════════════════════════════════════════════════════════════════════════════
  // ── C-A2 rerank: lists the engine sorted per company are sorted again on the join (a partner's bigger loss / mover first) ─
  await step('rerank', async () => {
    const a = dash([A1, A2]), b = dash([B3]);
    const al = (x, lost, sev) => ({ id: uidOf(x), app: x.name, place: 'P' + lost, severity: sev, lost, base_rev: 1, metrics: [] });
    a.alerts = { ...a.alerts, items: [al(A1, 50, 'warning'), al(A2, 40, 'warning'), al(A1, 30, 'watch'), al(A2, 20, 'watch'), al(A1, 10, 'watch')] };
    b.alerts = { ...b.alerts, items: [al(B3, 500, 'critical')] };
    a.movers = { increasing: [{ name: 'a1', app: A1.name, change_pct: 0.5 }, { name: 'a2', app: A2.name, change_pct: 0.3 }], decreasing: [{ name: 'a3', app: A1.name, change_pct: -0.2 }, { name: 'a4', app: A2.name, change_pct: -0.1 }], steady: 0 };
    b.movers = { increasing: [{ name: 'b1', app: B3.name, change_pct: 0.9 }, { name: 'b0', app: B3.name, change_pct: 0.4 }], decreasing: [{ name: 'b2', app: B3.name, change_pct: -0.8 }], steady: 0 };
    a.range_alerts = [{ id: 'ra1', app: A1.name, place: 'x', severity: 'warning', rev: 5, dir: 'below', message: 'm' }, { id: 'ra2', app: A2.name, place: 'x', severity: 'watch', rev: 100, dir: 'below', message: 'm' }];
    b.range_alerts = [{ id: 'rb1', app: B3.name, place: 'x', severity: 'warning', rev: 50, dir: 'below', message: 'm' }, { id: 'rb2', app: B3.name, place: 'x', severity: 'watch', rev: 1, dir: 'below', message: 'm' }];
    world({ a, b }); const D = await open('/t/all/');
    let ov = null; try { ov = run('renderOverview().innerHTML'); } catch (e) { ov = 'ERR ' + e.message; }
    const attn = ov && ov.indexOf('Needs attention') >= 0 ? (ov.slice(ov.indexOf('Needs attention')).match(/<b>P\d+<\/b>/g) || []).slice(0, 4) : ov;
    return { items: D.alerts.items.map(x => x.lost), inc: D.movers.increasing.map(x => x.name), dec: D.movers.decreasing.map(x => x.name), ra: D.range_alerts.map(x => x.id),
      attn, co_same: canon(JSON.parse(run('JSON.stringify(CO[0].D.alerts)'))) === canon(a.alerts) };
  });

  // ── C-A2 (N12 / N15 inside an app's views): a partner on another CPI final day with its own agent and 4-forms calibration;
  //    C-A14: the Today eCPM tile's through-the-day chart, one per company ────────────────────────────────────────────────────
  await step('per_app', async () => {
    const r = {};
    const cpiP = (x, t, n) => ({ v: 1, t, at: t + 'T06:00:00Z', day0: '2026-10-01', unlinked: { d0: '2026-11-01', inr: [1] }, counts: { ok: 1 }, alerts: [], closed: [],
      agent: { v: 1, mode: 'on', since: '2026-11-0' + n, n: { accepted: n } },
      apps: { [x.id]: { name: x.name, key: sha12(x.id), file: 'cpi_' + sha12(x.id) + '.json.gz', v: 'v' + n, st: 'ok', nrm: {}, open: [] } } });
    const intra = n => ({ v: 1, today: '2026-11-30', yday: '2026-11-29', since: '2026-11-0' + n, t: [[600, 5e6 * n, 5000], [660, 6e6 * n, 6000]], y: [[600, 4e6, 4000], [660, 5e6, 5000]], apps: {} });
    const e = { s: 0.4, bl: 1.2, paid: [1, 1.1, 1.2], inc: [0.8, 0.9, 1], mar: [0.7, 0.8, 0.9], gap: [0.2, 0.25, 0.3], sp: 100, spi: 8800, n: 10 };
    const roiF = (x, gap, p) => ({ v: 1, T: [0, 1, 7], ccy: 'USD', f4c: { gap, ages: [7, 30, 90], pa: 30, p, b: [0.3, 0.2, 0.1], beta: [0.5, 0.6, 0.7] },
      apps: [{ app_id: x.id, app: x.name, ads: true, f4: { h: 90, by: { 30: e }, dec: { v: 'up', a: 30, mar: [1.1, 1.2, 1.3] } } }], life: [], life_till: '2026-11-20', months: [], rows: [] });
    const a = dash([A1], { gen: '2026-11-30T10:00:00+00:00' }), b = dash([B3], { gen: '2026-11-30T09:30:00+00:00' });
    Object.assign(a, { cpi: cpiP(A1, '2026-11-29', 3), roas: ADS([A1]), ecpm_intraday: intra(1) });
    Object.assign(b, { cpi: cpiP(B3, '2026-11-25', 7), roas: ADS([B3], { acct: 'ads-2' }), ecpm_intraday: intra(2) });
    world({ a, b });
    for (const [base, x] of [['', A1], ['/t/beta', B3]]) FILES[base + '/cpi_' + sha12(x.id) + '.json.gz'] = gz({ v: 1, key: sha12(x.id), day0: '2026-10-01', d: {}, ep: [] });
    FILES['/roi.json.gz'] = gz(roiF(A1, 0.3, [1.5, 2, 2.5])); FILES['/t/beta/roi.json.gz'] = gz(roiF(B3, 0.2, [1.4, 1.9, 2.4]));
    await open('/t/all/'); run('APPSEL={}');   // (an earlier step's app picks: none here)
    // N15: All apps' CPI list — each app's Last 14 days end on its own company's final day
    run("CPX._.set({PER:'14',PREAD:true,OPEN:null,TAB:'ch'})");
    r.rows = Object.fromEntries(JSON.parse(run('JSON.stringify(CPX._.rows(...CPX._.rng()).map(x=>[x.name,[x.lo,x.hi,x.def]]))')));
    // the partner app opened from the All apps list (no app picked in the top bar): its History tab = its own company's agent board
    ctx.__cpx = run('CPX.render()');
    run(`CPX._.set({OPEN:${JSON.stringify(B3.id)},TAB:'hi'})`); run('CPX.paint()'); await settle(); run('CPX.paint()');
    const h = ctx.__cpx.innerHTML;
    r.drill = { open: h.includes('data-cpx-det="' + B3.id + '"'), acc: h.match(/\d+ accepted/g) || [], head: (h.match(/<p class="cpx-dt">Data till [^<]*/g) || []).map(x => x.replace('<p class="cpx-dt">', '')),
      names: ['Alpha Demo', 'Beta Demo'].filter(n => h.slice(0, h.indexOf('cpx-ctl')).includes(n)) };
    r.lines = lines().map(l => l.t);
    // N12: the 4 forms on All apps — each app judged on its own company's calibration; the research note per company
    const roi = await run("fetchGzJson('roi.json.gz?t=1')"); ctx.__roi = roi; run('ROI._.setAll(__roi)');
    const fh = run('ROI._.f4All(__roi.apps)');
    r.f4 = { flag: [...fh.matchAll(/<tr class="clk roi-flag" data-roi-app="([^"]+)"/g)].map(m => m[1]), big: (fh.match(/Organic-heavy <b>(\d+)<\/b>/) || [])[1] || null,
      notes: ['<b>Alpha Demo:</b>', '<b>Beta Demo:</b>'].filter(n => fh.includes(n)), gap: /blended se Alpha Demo [^·]+ · Beta Demo /.test(fh) };
    // N10 / R5: the live tile's chart on All apps — one per company, named
    const sp = run("ecTodaySpark('',1)");
    r.spark = { svgs: (sp.match(/<svg /g) || []).length, names: ['Alpha Demo', 'Beta Demo'].filter(n => sp.includes(n)), one: run(`allAt(${JSON.stringify(B3.id)},()=>(ecTodaySpark('',1).match(/<svg /g)||[]).length)`) };
    // outside All a missing DATA never throws in the value helpers (C-G1)
    r.val_null = run("(()=>{ const d=DATA, p=location.pathname; DATA=null; location.pathname='/'; try{ return [valH({}),valSrcCcy({})]; }catch(e){ return 'ERR '+e.message; }finally{ DATA=d; location.pathname=p; } })()");
    // a company with no gap set: its part of the gap line says it is the default
    FILES['/t/beta/roi.json.gz'] = gz(roiF(B3, undefined, [1.4, 1.9, 2.4])); await open('/t/all/'); run('APPSEL={}');
    ctx.__roi = await run("fetchGzJson('roi.json.gz?t=1')"); run('ROI._.setAll(__roi)');
    r.gap_default = (run('ROI._.f4All(__roi.apps)').match(/blended se Alpha Demo [^<]*/) || [''])[0];
    return r;
  });

  // ══ batched fix 1 ═══════════════════════════════════════════════════════════════════════════════════════════════
  // ── C-A2: portJ in All reads the audience row's own company (rows carry the app id in `id`, not app_id / app) ────────────
  await step('fix1_portj', async () => {
    world(); await open('/t/all/');
    const j = (v, w) => ({ 1: [v, 0, 0, w], 7: [v, 0, 0, w], 30: [v, 0, 0, w] });
    ctx.__apps = [{ id: A1.id, n: 'a1', k: 'x', j: j(0.5, 10) }, { id: B1.id, n: 'b1', k: 'y', j: j(0.1, 10) }, { id: B2.id, n: 'b2', k: 'z', j: j(0.3, 30) }];
    run('(()=>{ const A=AU._.APPS(); A.length=0; A.push(...__apps); })()');   // (the module's own array: the fallback pools these)
    const f = id => run(`AU._.wakeDays({id:${JSON.stringify(id)},k:'q',n:'q'})`);   // an audience row with no curve of its own: days = 1 + 29 × the pooled share
    return { beta: f(B2.id), alpha: f(A1.id), pooled: run('AU._.wakeDays(null)') };
  });

  // ── C-A2: cpi.unlinked joined by date: usd, n and runs too (two companies, different d0) ────────────────────────────────
  // ── C-A16: a company with no Google Ads data (no cpi) never breaks the CPX tab ───────────────────────────────────────────
  // ── C-A20: the not-linked card says a shared Ads account can be counted twice ────────────────────────────────────────────
  await step('fix1_cpx', async () => {
    const r = {};
    const cpiP = (x, t, n, unl) => ({ v: 1, t, at: t + 'T06:00:00Z', day0: '2026-10-01', unlinked: unl, counts: { ok: 1 }, alerts: [], closed: [],
      agent: { v: 1, mode: 'on', since: '2026-11-0' + n, n: { accepted: n } },
      apps: { [x.id]: { name: x.name, key: sha12(x.id), file: 'cpi_' + sha12(x.id) + '.json.gz', v: 'v' + n, st: 'ok', nrm: {}, open: [] } } });
    const U = { a: { d0: '2026-11-20', inr: [1, 2], usd: [0.1, 0.2], n: 2, runs: [[[0, 1]], [[1, 1]]] }, b: { d0: '2026-11-18', inr: [10, 20, 30, 40], usd: [1, 2, 3, 4], n: 3, runs: [[[0, 3]], [[2, 3]], [[0, 0]]] } };
    const set = (noCpi) => {
      const a = dash([A1], { gen: '2026-11-30T10:00:00+00:00' }), b = dash([B3], { gen: '2026-11-30T09:30:00+00:00' });
      Object.assign(a, { cpi: cpiP(A1, '2026-11-29', 3, U.a), roas: ADS([A1]), ecpm_intraday: { v: 1, today: '2026-11-30', yday: '2026-11-29', since: '2026-11-01', t: [], y: [], apps: {} } });
      Object.assign(b, { cpi: cpiP(B3, '2026-11-29', 7, U.b), roas: ADS([B3], { acct: 'ads-2' }), ecpm_intraday: { v: 1, today: '2026-11-30', yday: '2026-11-29', since: '2026-11-01', t: [], y: [], apps: {} } });
      if (noCpi) delete b.cpi;
      world({ a, b });
      for (const [base, x] of [['', A1], ['/t/beta', B3]]) FILES[base + '/cpi_' + sha12(x.id) + '.json.gz'] = gz({ v: 1, key: sha12(x.id), day0: '2026-10-01', d: {}, ep: [] });
    };
    const CPXS = "CPX._.set({PER:'14',PREAD:true,OPEN:null,TAB:'ch'})";
    const paint = async () => { const el = run('CPX.render()'); run('CPX.paint()'); await settle(); run('CPX.paint()'); return el.innerHTML; };
    const card = h => (h.match(/Not linked spend:[\s\S]*?<\/p>/) || [''])[0].replace(/<[^>]+>/g, '');
    set(false); const D = await open('/t/all/'); run('APPSEL={}');
    r.unl = JSON.parse(JSON.stringify(D.cpi.unlinked));
    run(CPXS); r.card = card(await paint());
    run("CURVIEW='USD'"); r.card_usd = card(await paint()); run("CURVIEW='INR'");
    set(false); API['/api/me'][1].bases = [ALPHA]; await open('/'); run('APPSEL={}'); run(CPXS); r.one = card(await paint());
    // beta has no cpi section at all (no Google Ads data)
    set(true); await open('/t/all/'); run('APPSEL={}'); run(CPXS);
    let h = ''; try { h = await paint(); r.nocpi_err = null; } catch (e) { r.nocpi_err = e.message; }
    r.nocpi = { head: (h.match(/Data till [^<]*/g) || []), rows: (h.match(/data-cpx-det="[^"]*"/g) || []).length, title: h.includes('CPI vs eCPM') };
    r.nocpi_rows = (() => { try { return JSON.parse(run('JSON.stringify(CPX._.rows(...CPX._.rng()).map(x=>x.name))')); } catch (e) { return 'ERR ' + e.message; } })();
    return r;
  });

  // ── C-A2: Install value: each row's own company's payback target (pay-loss line, portfolio tile) ───────────────────────────
  await step('fix1_val', async () => {
    const r = {};
    const val = h => ({ v: 1, status: 'ok', asset_v: 'v' + h, horizon: h, spend_ccy: 'USD', settled_till_max: '2026-11-25', apps: [], alerts: [], info: [], closed: [], no_ga4: [], counts: {}, consts: {} });
    const a = dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', extra: { value: val(30) } }), b = dash([B1, B3], { gen: '2026-11-30T09:30:00+00:00', extra: { value: val(60) } });
    world({ a, b }); await open('/t/all/');
    const row = x => ({ app_id: x.id, app: x.name, status: 'ok', key: sha12(x.id), pay: { st: 'ok', p: 45, obs: true }, summary: { kind: 'ok' }, s: {} });
    ctx.__rows = [row(A1), row(B3)];
    r.loss = [A1.id, B3.id].map(id => run(`smpValFact({family:'pay_loss',p:100,app_id:${JSON.stringify(id)}})`));
    let h = ''; try { h = run('valSumPortfolio(__rows)'); } catch (e) { h = 'ERR ' + e.message; }
    r.tile = (h.match(/data-m="ok"[^>]*>.*?<\/div><div class="c">[^<]*/) || [''])[0].replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
    r.label = (h.match(/data-m="ok"><div class="l"[^>]*>([^<]*)/) || [])[1] || h.slice(0, 200);
    r.tip = (h.match(/data-m="ok"><div class="l" title="([^"]*)"/) || [])[1] || '';
    // one company (or rows of one company): the plain number, as ever
    ctx.__rows1 = [row(B3)];
    r.one = (run('valSumPortfolio(__rows1)').match(/data-m="ok"><div class="l"[^>]*>([^<]*)/) || [])[1];
    return r;
  });

  // ── C-A14: the All apps eCPM tiles: each company's own windows, then added (beta a day behind) ───────────────────────────
  await step('fix1_ec', async () => {
    const r = {};
    const B4 = { id: 'ca-app-' + PB + '~204', name: 'Sky' };
    const a = dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00' }), b = cut(dash([B3, B4], { gen: '2026-11-30T09:30:00+00:00' }), '2026-11-29');
    Object.assign(b, { today_date: '2026-11-29', latest_complete: '2026-11-28' });
    world({ a, b }); await open('/t/all/'); run("RANGE='yesterday'; window.__ax=null; WINM=null;");
    const h = run('ecKpis(ecAgg().pf,ecWin(),null)');
    r.html = h.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
    // what each company's own page gives for its windows, added
    const own = run(`(()=>{ let y=[0,0], w7=[0,0]; ${JSON.stringify([0, 1])}.forEach(i=>allAt(i,()=>{ const W=ecWin(), T=allD(i).today_date;
      (CO[i].D.placements||[]).forEach(p=>(p.daily||[]).forEach(q=>{ if(q[0]===T) return; if(W.y.includes(q[0])){ y[0]+=q[1]; y[1]+=q[2]; } if(W.d7.includes(q[0])){ w7[0]+=q[1]; w7[1]+=q[2]; } })); })); return {y,w7}; })()`);
    r.own = JSON.parse(JSON.stringify(own));
    // C-A2 (L3): RE-DERIVE — the All eCPM = the summed earnings ÷ impressions of every company's complete days
    r.rederive = JSON.parse(JSON.stringify(run(`(()=>{ let e=0,i=0; [0,1].forEach(c=>{ const T=CO[c].D.today_date; CO[c].D.placements.forEach(p=>p.daily.forEach(q=>{ if(q[0]!==T){ e+=q[1]; i+=q[2]; } })); });
      const S=ecSum(ecAgg().pf,Object.keys(ecAgg().pf)); return {want:e/(i*1000), got:S.ec, e:S.e, i:S.i, we:e, wi:i}; })()`)));
    return r;
  });

  // ── C-A2: D0 header + joined max dates + the unit's company month (Keep old) ──────────────────────────────────────────────
  await step('fix1_misc', async () => {
    const r = {};
    const mon = (cm) => Buffer.from(JSON.stringify({ units: [], market: {}, market_by_app: {}, apps: {}, apps_meta: {}, current_month: cm, low_sample_impr: 1, approval_counts: {}, approval_metric_counts: {},
      data_range: { first: '2026-01', last: '2026-10', months_n: 10, current_month: cm, current_end: cm + '-28', yday_date: cm + '-27', cur_rev_total: 1 } }));
    const a = dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', till: '2026-11-28' }), b = dash([B1, B3], { gen: '2026-11-30T09:30:00+00:00', till: '2026-11-27' });
    a.active.settled_till_max = '2026-11-25'; b.active.settled_till_max = '2026-11-26';
    Object.assign(a, { roas: ADS([A1, A2], { ft: '2026-11-27' }) }); Object.assign(b, { roas: ADS([B1, B3], { ft: '2026-11-20' }) });
    world({ a, b }); FILES['/baseline.json'] = mon('2026-11'); FILES['/t/beta/baseline.json'] = mon('2026-12');
    const D = await open('/t/all/');
    r.max = { till: D.active.data_till_max, settled: D.active.settled_till_max, apps: D.active.counts.apps, want_apps: a.active.counts.apps + b.active.counts.apps };
    ctx.__win = new Set(DAYS);
    r.d0 = ['Weather', 'Calc'].map(n => { ctx.__n = n; return JSON.parse(JSON.stringify(run('(()=>{ const s=d0State(__n,__win); return {ft:s.D.fixed_till,pend:s.pend}; })()'))); });
    // Keep old stamps the unit's own company's month, and the banner reads it back the same way
    ctx.__b = await run("dfetch('baseline.json?t=1').then(r=>r.json())"); run('BASELINE=__b; bRerender=()=>{}; APPROK=true; ghCommit=()=>Promise.resolve(true);');   // (main: a save answers ok / failed)
    const un = id => ({ id, name: 'x', app: 'Calc', rev_total: 1, appr_by_metric: { ctr: 'update' }, appr_dir: { ctr: 'up' }, approved: { ctr: [0, 1] }, range: { ctr: [0, 2] } });
    run(`APPR={placements:{${JSON.stringify(uidOf(B3))}:{metrics:{ctr:{range:[0,1],approved_at:'2026-10'}}},${JSON.stringify(uidOf(A1))}:{metrics:{ctr:{range:[0,1],approved_at:'2026-10'}}}}}`);
    const banner = id => { ctx.__u = [un(id)]; return run('bUpdateBanner(__u)'); };
    r.banner_before = [uidOf(B3), uidOf(A1)].map(id => banner(id).length > 0);
    run(`bKeepMetric(${JSON.stringify(uidOf(B3))},'ctr')`); run(`bKeepMetric(${JSON.stringify(uidOf(A1))},'ctr')`);
    r.kept = JSON.parse(run('JSON.stringify([APPR.placements[' + JSON.stringify(uidOf(B3)) + '].metrics.ctr.kept_at,APPR.placements[' + JSON.stringify(uidOf(A1)) + '].metrics.ctr.kept_at])'));
    r.banner_after = [uidOf(B3), uidOf(A1)].map(id => banner(id).length > 0);
    return r;
  });

  // ── C-A15/13: a company added or removed (positions shift): the page starts again, CO stays, no write goes to another store ──
  await step('fix1_reload', async () => {
    const r = {};
    world(); await open('/t/all/');
    let n = 0; ctx.location.reload = () => { n++; };
    const ids0 = run('CO.map(c=>c.id).join()');
    const AA = { id: 'aa', name: 'Aa Demo', base: '/t/aa' };
    const same = await run('loadDashboardData()').then(() => 'ok', e => e.message); r.same = { res: same, reloads: n };
    API['/api/me'][1].bases = [ALL, ALPHA, AA, BETA];
    const moved = await run('loadDashboardData()').then(() => 'resolved', e => e.message);
    r.moved = { res: moved, reloads: n, co: run('CO.map(c=>c.id).join()'), co0: ids0 };
    ctx.location.reload = () => {};
    return r;
  });

  // ── C-A19: every company's mediation_daily.json fails: a line each (500), a network failure sets MEDERR as on a company page ──
  await step('fix1_med', async () => {
    const r = {};
    const reset = 'MED=null; MEDB=null; MEDERR=false; MEDLOADING=false;';
    world(); STATUS['/mediation_daily.json'] = 500; STATUS['/t/beta/mediation_daily.json'] = 500; await open('/t/all/'); run(reset);
    run('loadMED(()=>{})'); await settle();
    r.s500 = { lines: lines().map(l => l.t).filter(t => /mediation_daily/.test(t)), err: run('MEDERR'), empty: run('!!MED&&MED.dates.length===0') };
    world(); STATUS['/mediation_daily.json'] = 'net'; STATUS['/t/beta/mediation_daily.json'] = 'net'; await open('/t/all/'); run(reset);
    run('loadMED(()=>{})'); await settle();
    r.net = { lines: lines().map(l => l.t).filter(t => /mediation_daily/.test(t)), err: run('MEDERR') };
    world(); delete FILES['/mediation_daily.json']; delete FILES['/t/beta/mediation_daily.json']; await open('/t/all/'); run(reset);
    run('loadMED(()=>{})'); await settle();
    r.s404 = { lines: lines().map(l => l.t).filter(t => /mediation_daily/.test(t)), err: run('MEDERR') };
    return r;
  });

  // ── C-U4 (D21): a line only for a real difference — ₹ months, country tiers, source groups, a file a company has no data
  // for yet, Review dates (each company's own, in the header and on its cards) ─────────────────────────────────────────────
  await step('cu4', async () => {
    const r = {}, L = () => lines().map(l => l.t);
    const two = (fa, fb, ta, tb) => world({ a: dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', extra: { fx_month: FXM(fa), country_tier: ta } }),
      b: dash([B1, B2, B3], { gen: '2026-11-30T09:30:00+00:00', extra: { fx_month: FXM(fb), country_tier: tb } }) });
    // (1)(2) the first company's extra months / countries, a rate under ₹0.01 apart: no line
    two({ '2024-01': 80, '2026-10': 88, '2026-11': 89.0004 }, { '2026-10': 88, '2026-11': 89 }, { US: 1, BR: 2 }, { US: 1, AF: 3 });
    let D = await open('/t/all/');
    r.quiet = { lines: L().filter(t => /₹|country_tier/.test(t)), tier: D.country_tier };
    // … a month ₹0.01+ apart, a month the first company has no rate for, one country in two tiers: a line each
    two({ '2026-10': 88, '2026-11': 89 }, { '2026-10': 88.02, '2026-11': 89, '2026-12': 90 }, { US: 1 }, { US: 2, AF: 3 });
    D = await open('/t/all/');
    r.loud = { lines: L().filter(t => /₹|country_tier/.test(t)), tier: D.country_tier };
    // (3) a file the build writes only with data: another company's 404 = no data yet (no line); a 500 still is one
    const dd = { dates: ['2026-11-28'], units: { u1: { app_name: 'x' } }, data: { u1: [[0, 5, 4]] } };
    world(); FILES['/deductions_daily.json'] = Buffer.from(JSON.stringify(dd)); delete FILES['/t/beta/cpi.json.gz'];
    await open('/t/all/');
    await run(`dfetch('deductions_daily.json?t=1').then(r=>r.json())`); await run(`fetchGzJson('cpi.json.gz?v=1')`);
    r.opt404 = L().filter(t => /deductions_daily|cpi\.json/.test(t));
    // the Overview's file of one country: both companies' apps together; one company without users there (404): the other's, no line; a failure is one
    const ccf = (id, v) => gz({ v: 1, cc: 'XA', apps: [{ app_id: id, start: '2026-11-01', data_till: '2026-11-27', a1: [v], new: [1] }] }), ask = c => run(`fetchGzJson('active_cc_${c}.json.gz').then(j=>({cc:j.cc,a1:j.apps.map(x=>x.a1[0])}))`);
    world(); FILES['/active_cc_XA.json.gz'] = ccf(A1.id, 5); FILES['/t/beta/active_cc_XA.json.gz'] = ccf(B1.id, 7); FILES['/t/beta/active_cc_XB.json.gz'] = ccf(B1.id, 9);
    await open('/t/all/'); r.cc = { both: await ask('XA'), one: await ask('XB'), lines: lines().map(l => l.t).filter(t => /active_cc/.test(t)) };
    const pt = (xs, v, n) => dash(xs, { extra: { roi: { dn: { v, n } } } }); world({ a: pt([A1, A2], 'a', [0, 1]), b: pt([B1, B2, B3], 'b', [0, 1, 7]) });
    const ptr = (await open('/t/all/')).roi.dn, jod = lines().map(l => l.t).filter(t => /jod tay nahi/.test(t));
    const dn = (id, v) => gz({ v: 1, apps: [{ app_id: id, app: 'x', start: '2026-11-01', r0: [v] }] }), askR = f => run(`fetchGzJson('${f}').then(j=>j.apps.map(x=>x.r0[0]),e=>String(e.message))`);
    FILES['/roi_dn.json.gz'] = dn(A1.id, 3); FILES['/t/beta/roi_dn.json.gz'] = dn(B1.id, 4); FILES['/t/beta/roi_dn_XA.json.gz'] = dn(B1.id, 2);
    r.dn = { ptr, jod, all: await askR('roi_dn.json.gz'), xa: await askR('roi_dn_XA.json.gz'), none: await askR('roi_dn_XB.json.gz'), lines: lines().map(l => l.t).filter(t => /roi_dn/.test(t)) };
    const cty = (app, to) => gz({ v: 1, to, apps: [{ app, rows: [['2026-11-01', 5]] }] }); world(); FILES['/cty_XA.json.gz'] = cty('P', '2026-11-27'); FILES['/t/beta/cty_XA.json.gz'] = cty('Q', '2026-11-26'); await open('/t/all/');
    r.cty = await run('fetchGzJson(\'cty_XA.json.gz\')');
    // … what is known of each app's money there: an app of a company whose build made no files (its older ones are still served), or whose file fails, is not known
    const know = async (till, code) => { world({ a: dash([A1, A2], { extra: { cty_to: '2026-11-27' } }), b: dash([B1, B2, B3], { extra: till ? { cty_to: till } : {} }) });
      FILES['/cty_XA.json.gz'] = cty('Calc', '2026-11-27'); FILES['/t/beta/cty_XA.json.gz'] = gz({ v: 1, to: '2026-11-26', apps: [{ app: 'Calc', rows: [['2026-11-01', 7]] }] }); if (code) STATUS['/t/beta/cty_XA.json.gz'] = code;
      await open('/t/all/'); run("TRIOX={}; TRIOCC='XA'; trioMf(); 1"); await settle();
      return JSON.parse(run(`JSON.stringify((()=>{ const q=trioCty('XA'); return DATA.placements.map(p=>[p.app,q.to(p.app),((q.rows(p.app)||[])[0]||[])[1]||0]); })())`)); };
    r.cty2 = { both: await know('2026-11-26'), old: await know(''), fail: await know('2026-11-26', 500), none: await know('2026-11-26', 404) }; run("TRIOX={}; TRIOCC=''; 1");
    world(); FILES['/active_cc_XA.json.gz'] = ccf(A1.id, 5); STATUS['/t/beta/active_cc_XA.json.gz'] = 500; await open('/t/all/'); await ask('XA'); r.cc.bad = lines().map(l => l.t).filter(t => /active_cc/.test(t));
    world(); FILES['/deductions_daily.json'] = Buffer.from(JSON.stringify(dd)); STATUS['/t/beta/deductions_daily.json'] = 500;
    await open('/t/all/');
    await run(`dfetch('deductions_daily.json?t=1').then(r=>r.json())`);
    r.opt500 = L().filter(t => /deductions_daily/.test(t));
    // (4) source groups: every company's channels in their group; a channel in two groups is a line
    const grp = (paid, org) => [['paid', 'Paid', paid], ['notif', 'Notification', []], ['org', 'Organic', org], ['oth', 'Other', ['Unassigned']]];
    const src = async (b) => { world();
      FILES['/source.json.gz'] = gz({ v: 1, at: '2026-11-30', apps: [], groups: grp(['Cross-network', 'Display', 'Paid Search'], ['Direct', 'Organic Search', 'Email']) });
      FILES['/t/beta/source.json.gz'] = gz({ v: 1, at: '2026-11-30', apps: [], groups: b });
      await open('/t/all/'); const S = await run(`fetchGzJson('source.json.gz?t=1')`);
      return { lines: L().filter(t => /source/.test(t)), groups: S.groups }; };
    r.src = await src(grp(['Cross-network', 'Paid Search'], ['Direct', 'SMS']));
    r.src_bad = await src(grp(['Cross-network'], ['Display', 'Direct']));
    // (5) Review: two companies' cards of one day built at different times (GA4 a day apart)
    const rcard = a => ({ key: kOf(a), app_id: a.id, name: a.name, dname: a.name, acct: '', pkg: '', size: 'badi', small: false, k7: 5, kp7: 5, y: 1, us: 1, spend: 0, paisa: 0,
      tier: 'normal', nb: [], head: { text: 'x', chip: null, age: null }, f: {} });
    const rdoc = (cards, at, data, fx) => ({ v: 1, day: D30, weekday: 'Mon', built_at: at, ready_ist: '09:00', built_from: { generated_at: 'g' }, data, fx, feats: [['rev', 'Revenue']], consts: {},
      counts: { apps: cards.length, attn: 0, ok: cards.length, small: 0, nb: 0, red: 0, amber: 0, failed: 0 }, order: { top: [], ok: cards.map(c => c.key), small: [] },
      how: ['Sab ' + cards.length + ' apps review hote hi Summary khulta hai.'], apps: cards });
    const rst = (cards, at, meta) => ({ v: 1, day: D30, card_built_at: at, built_at: at, meta, feats: [['rev', 'Revenue']],
      apps: cards.map((c, i) => ({ key: c.key, id: c.app_id, name: c.name, grp: 'ok', gi: i, rank: i + 1, k7: c.k7, nb: [], small: false, f: {} })) });
    const ridx = (at, v) => ({ v: 1, go_live: D30, open_day: D30, today_ist: D30, ready_ist: '09:00', pending_today: false, retry: false, next_snapshot: '2026-12-01T09:00:00+05:30',
      days: [{ d: D30, apps: 1, top: 0, small: 0, file: 'review/days/' + D30 + '.json.gz' }], open_apps: {}, studio: { [D30]: { file: 'review/studio/' + D30 + '.json.gz', v, card: at } } });
    const GA = { admob_till: D29, ded: null, ga4_lag: 3, ga4_till: '2026-11-27', settled_till: '2026-11-22', usual: { from: '2026-11-22', to: '2026-11-28' }, w7: { from: '2026-11-23', to: D29 }, p7: { from: '2026-11-16', to: '2026-11-22' } };
    const GB = { ...GA, ga4_lag: 2, ga4_till: '2026-11-28', settled_till: '2026-11-23' };
    const rv = async (fa, fb, gb) => {
      world(); const AT = '2026-11-30T03:31:00Z', BT = '2026-11-30T14:23:00Z';
      FILES['/review/index.json'] = Buffer.from(JSON.stringify(ridx(AT, 'va'))); FILES['/t/beta/review/index.json'] = Buffer.from(JSON.stringify(ridx(BT, 'vb')));
      FILES['/review/days/' + D30 + '.json.gz'] = gz(rdoc([rcard(A1)], AT, GA, fa)); FILES['/t/beta/review/days/' + D30 + '.json.gz'] = gz(rdoc([rcard(B3)], BT, gb, fb));
      FILES['/review/studio/' + D30 + '.json.gz'] = gz(rst([rcard(A1)], AT, { ...GA, built_ist: '09:01', d14: [], counts: { apps: 1 }, how: ['x'], gen: 'ga', fx: fa }));
      FILES['/t/beta/review/studio/' + D30 + '.json.gz'] = gz(rst([rcard(B3)], BT, { ...gb, built_ist: '19:53', d14: [], counts: { apps: 1 }, how: ['x'], gen: 'gb', fx: fb }));
      await open('/t/all/'); run('RV.hdocs={}');
      const ir = await run('rvFetchIndex()'); ctx.__idx = ir.idx; run('RV.idx=__idx');
      const doc = await run(`rvLoadDoc('${D30}')`); ctx.__doc = doc;
      const P = ir.idx.studio[D30], S = await run(`fetchGzJson(${JSON.stringify(P.file + '?v=' + encodeURIComponent(P.v))})`);
      const z = c => [c.n, c.m.ga4_till, c.m.ga4_lag, c.m.settled_till, c.m.built_ist];
      return { co: (doc._co || []).map(z), m: doc.apps.map(a => [a.name, a._m.ga4_till, a._m.built_ist]),
        strip: run('rvStripHtml(__doc)').replace(/<[^>]*>/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim(),
        sco: ((S.meta || {})._co || []).map(z), sm: S.apps.map(a => [a.name, a._m.ga4_till, a._m.built_ist]), lines: L().filter(t => /Review|₹/.test(t)) };
    };
    r.rv = await rv(88, 88.004, GB);            // dates apart, ₹ the same (under ₹0.01): no line, each company's dates
    r.rv_fx = await rv(88, 88.5, GB);           // ₹ apart: the one line (dates still each company's own)
    r.rv_same = await rv(88, 88, { ...GA });    // the same dates: one header value, no _co
    // (6) known_accounts: a company with no list (null, or no key at all) = all its accounts shown on its own page → also in All;
    // a company's own new account that is not on its list stays hidden until its apps are picked (opt-in)
    const kn = async (bk) => { const b = dash([B1, B2, B3], { gen: '2026-11-30T09:30:00+00:00' }); if (bk === undefined) delete b.known_accounts; else b.known_accounts = bk;
      const a = dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', extra: { known_accounts: [] } });   // Alpha's one account: not on its own list (new)
      world({ a, b }); const D = await open('/t/all/');
      return { known: D.known_accounts, vis: [A1, B1, B3].map(x => run(`appSelVisible(${JSON.stringify(acctOf(x.id))}, ${JSON.stringify(x.id)})`)) }; };
    // one company's list of picked apps does not load: its apps go by its own build's answer, the other company's by its list
    { const b = dash([B1, B2, B3], { gen: '2026-11-30T09:30:00+00:00', extra: { known_accounts: [acctOf(B1.id)] } }); b.apps_catalog.find(x => x.app_id === B2.id).selected = false;
      world({ a: dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00' }), b }); FILES['/selected_apps.json'] = Buffer.from(JSON.stringify({ accounts: { [acctOf(A1.id)]: { decided: true, selected: [A2.id] } } }));
      STATUS['/t/beta/selected_apps.json'] = 500; await open('/t/all/'); run('loadAppSel()'); await settle(60);
      r.list_failed = { here: run('APPSELOK'), vis: [A1, A2, B1, B2].map(x => run(`uniVis(${JSON.stringify(x.id)})`)), save_off: [A1, B1].map(x => run(`appSelUnloaded(${JSON.stringify(acctOf(x.id))})`)) }; }
    r.known_null = await kn(null); r.known_absent = await kn(undefined); r.known_list = await kn([acctOf(B1.id)]);
    // (7) ₹0.01 apart at the float edge (88.02 − 88.01 = 0.00999…): still a line (a closed month: the running one never is, 7b)
    two({ '2026-10': 88.01 }, { '2026-10': 88.02 }, { US: 1 }, { US: 1 });
    await open('/t/all/'); r.edge = L().filter(t => /₹/.test(t));
    // (7b) a company's running month (fx_month.prov: the mean of the days so far, so two builds an hour apart differ by paise) is
    // never a line — the same running month, or the month that has already turned in one company; a closed month still is
    const twoP = (fa, pa, fb, pb) => world({ a: dash([A1, A2], { gen: '2026-11-30T10:00:00+00:00', extra: { fx_month: FXM(fa, pa), country_tier: { US: 1 } } }),
      b: dash([B1, B2, B3], { gen: '2026-11-30T09:30:00+00:00', extra: { fx_month: FXM(fb, pb), country_tier: { US: 1 } } }) });
    twoP({ '2026-10': 88, '2026-11': 89.5 }, '2026-11', { '2026-10': 88, '2026-11': 89.46 }, '2026-11');
    await open('/t/all/'); r.prov_same = L().filter(t => /₹/.test(t));
    twoP({ '2026-10': 88, '2026-11': 89.5 }, '2026-11', { '2026-10': 88, '2026-11': 89.46, '2026-12': 90 }, '2026-12');
    await open('/t/all/'); r.prov_turn = L().filter(t => /₹/.test(t));
    twoP({ '2026-10': 88, '2026-11': 89.5 }, '2026-11', { '2026-10': 88.05, '2026-11': 89.46 }, '2026-11');
    await open('/t/all/'); r.prov_closed = L().filter(t => /₹/.test(t));
    // (8) the older-days Studio file when only one company has older days: joined on the joined Studio's span + gen (the module's
    // ensureHist checks S === meta.H0 and gen === meta.gen) — one company's file alone was refused ("purana data load nahi hua")
    { const enc = v => run(`allEnc(${JSON.stringify(v)})`);
      const st = (S, n, ids, seed, hist) => ({ v: 1, meta: Object.assign({ S, E: '2026-11-27', n, gen: 'g' + seed, bandDays: 3, today: '2026-11-30', lag: 2 }, hist ? { H0: '2026-11-01', hist: 'active_studio_old.json.gz' } : {}),
        apps: ids.map(id => ({ id, nw: enc(Array.from({ length: n }, (_, i) => i)), a1: enc(Array.from({ length: n }, (_, i) => i)), bnd: { lo: enc([1]), hi: enc([2]), med: enc([1]) } })), alerts: [], noga: [] });
      world();
      FILES['/active_studio.json.gz'] = gz(st('2026-11-20', 8, ['ia1'], 1, true));
      FILES['/t/beta/active_studio.json.gz'] = gz(st('2026-11-22', 6, ['ib1'], 2, false));
      FILES['/active_studio_old.json.gz'] = gz({ v: 1, S: '2026-11-01', n: 19, gen: 'g1', apps: { ia1: { nw: enc(Array.from({ length: 19 }, (_, i) => 100 + i)), a1: enc([]) } } });
      await open('/t/all/');
      const J = await run(`fetchGzJson('active_studio.json.gz?t=1')`), H = await run(`fetchGzJson('active_studio_old.json.gz?t=1')`);
      r.one_old = { meta: [J.meta.S, J.meta.H0, J.meta.gen, J.meta.hist], hist: [H.S, H.n, H.gen, run(`allDec(${JSON.stringify(H.apps.ia1.nw)}).length`)],
        accepted: H.S === J.meta.H0 && H.gen === J.meta.gen, lines: L().filter(t => /studio/.test(t)) }; }
    // (9) three companies' source groups: the line names the company whose group the channel clashes with
    r.grp3 = run(`(()=>{ const o=CO, l=ALL_LINES; CO=[{name:'Alpha'},{name:'Beta'},{name:'Gamma'}]; ALL_LINES=[];
      try{ const g=ALL_CLS.grp([{i:0,v:[['paid','Paid',['A']]]},{i:1,v:[['paid','Paid',['X']]]},{i:2,v:[['org','Organic',['X']]]}],'source.json.gz: groups');
        return {g, lines:ALL_LINES.map(x=>x.t)}; }finally{ CO=o; ALL_LINES=l; } })()`);
    return r;
  });

  // ── C-U13 (D21b): a company whose build has no data yet (the engine's own empty dashboard) stays out of the join: one line, none of
  // its files' / ₹ / Review / range lines, the rest as without it; its old build is still a red line, a data company's failure still a
  // line; every company empty: the page's own empty state; its first data joins on the next refresh ─────────────────────────────
  await step('cu13', async () => {
    if (!emptyPath) throw new Error('no empty dashboard (the third argument)');
    const r = {}, L = () => lines().map(l => l.t), GAMMA = { id: 'gamma', name: 'Gamma Demo', base: '/t/gamma' };
    const G1 = { id: 'ca-app-' + pubN(4) + '~401', name: 'Gamma App' }, ago = m => new Date(Date.now() - m * 60000).toISOString(), GEN = ago(5);
    const fxm = (rt, prov) => ({ v: 1, r: rt, src: Object.fromEntries(Object.keys(rt).map(m => [m, 'auto'])), prov, fin_at: null, cfg: { sheet: {}, manual: {} } });
    // an empty build as the engine writes it (empty_dashboard + the keys every build adds); its ₹ table: the finance rates with the last
    // one carried on (no daily rates of its own), so its months differ from a data company's real month means
    const E = JSON.parse(fs.readFileSync(emptyPath, 'utf8'));
    const empty = gen => ({ ...E, report_tz: 'Asia/Calcutta', report_tz_label: 'Asia/Calcutta (IST)', notify: { dry_run: true, telegram: false, email: false },
      generated_at: gen, app_store_ids: {}, app_icons: {}, usd_inr: 87.75, fx_month: fxm({ '2024-09': 80.5, '2026-10': 90.25, '2026-11': 90.25, '2026-12': 90.25 }, '2026-12') });
    const FXD = fxm({ '2024-09': 81.0, '2026-10': 90.25, '2026-11': 88.5, '2026-12': 87.75 }, '2026-12');   // (made-up rates)
    const grp = (paid, org) => [['paid', 'Paid', paid], ['notif', 'Notification', []], ['org', 'Organic', org], ['oth', 'Other', ['Unassigned']]];
    const base = (o = {}) => {
      world({ a: o.a || dash([A1, A2], { gen: GEN, extra: { fx_month: FXD } }), b: o.b || dash([B3], { gen: GEN, extra: { fx_month: FXD } }) });   // (no shared app name: a quiet world)
      FILES['/source.json.gz'] = gz({ v: 1, at: '2026-11-30', apps: [], groups: grp(['Paid Search'], ['Direct']) });
      FILES['/t/beta/source.json.gz'] = gz({ v: 1, at: '2026-11-30', apps: [], groups: grp(['Paid Search'], ['Direct']) });
      // mediation_daily.json as the build writes it (by_app → ad source → rows): two companies' copies are joined (allIdx, depth 2)
      FILES['/mediation_daily.json'] = Buffer.from(JSON.stringify({ dates: DAYS, names: {}, by_app: { Calc: { 'AdMob Network': [[0, 5, 100]] } } }));
      FILES['/t/beta/mediation_daily.json'] = Buffer.from(JSON.stringify({ dates: DAYS, names: {}, by_app: { Weather: { 'AdMob Network': [[1, 7, 120]] } } }));
      API['/api/admin/users'] = [200, { users: [] }];
      if (!o.g) return;
      API['/api/me'][1].bases = o.one ? [ALL, ALPHA, GAMMA] : [ALL, ALPHA, BETA, GAMMA];   // one: the root alone has data (the usual first partner)
      FILES['/t/gamma/dashboard.json.gz'] = gz(o.g);   // the rest of an empty build's tree (as live): no mediation / source / roi / Review file
      FILES['/t/gamma/selected_apps.json'] = Buffer.from('{"accounts":{}}'); FILES['/t/gamma/app_names.json'] = Buffer.from('{}');
      API['/api/admin/tenants'] = [200, { tenants: [{ id: 'alpha', name: 'Alpha Demo', accounts: [PA], locked: false }, { id: 'beta', name: 'Beta Demo', accounts: [PB], locked: false },
        { id: 'gamma', name: 'Gamma Demo', accounts: [], ...(o.lock || { locked: false }) }], sections: [] }]; };
    const look = async () => {
      run('PU.t=null; PU.u=null;');
      const D = JSON.parse(canon(await open('/t/all/'))); await settle(); const key = D.all_key; delete D.all_key;
      const lazy = {};
      for (const f of ['mediation_daily.json', 'selected_apps.json', 'review/index.json']) lazy[f] = canon(await run(`dfetch(${JSON.stringify(f + '?t=1')}).then(r=>r.json())`));
      lazy['source.json.gz'] = canon(await run(`fetchGzJson('source.json.gz?t=1')`));
      return { D: canon(D), key, lazy, lbl: [run('curWinLabel()'), run('curWinDates()')], lines: L(), html: run('allLinesHtml()'), st: run('CO.map(c=>c.st)'),
        gamma_gets: FETCHED.filter(u => u.includes('/t/gamma/')).map(u => u.split('?')[0]), admin: FETCHED.filter(u => /\/api\/admin\/(tenants|users)\b/.test(u)).length };
    };
    base(); const two = await look();
    base({ g: empty(GEN) }); const three = await look();
    r.three = { same_data: three.D === two.D, diff_lazy: Object.keys(two.lazy).filter(f => two.lazy[f] !== three.lazy[f]), same_lbl: canon(three.lbl) === canon(two.lbl),
      same_key: three.key === two.key, lbl: three.lbl, lines: three.lines, html: three.html, gamma_gets: three.gamma_gets, two_lines: two.lines, st: three.st,
      admin: three.admin, two_admin: two.admin };
    // no D27 next step on its line: the line says it (D27c: its step would be "AdMob me data nahi")
    base({ g: empty(GEN), lock: { locked: true, why: 'no_build', run: { lines: ['x'], k: 'done' } } }); const sp = await look();
    run(`PU.t=${JSON.stringify(API['/api/admin/tenants'][1])}; PU.u={users:[]};`);   // the lists already here (the Partners tab was opened)
    r.step = { html: sp.html, html_lists: run('allLinesHtml()'), admin: sp.admin, two_admin: two.admin };
    // its build problems stay on the red banner, named (as when it was joined), next to a data company's own
    const BF = { kind: 'step', steps: [{ name: 'admob account', error: 'RefreshError' }] };
    base({ a: dash([A1, A2], { gen: GEN, extra: { fx_month: FXD, build_faults: [{ kind: 'step', steps: [{ name: 'roi', error: 'KeyError' }] }] } }),
      g: { ...empty(GEN), build_faults: [{ kind: 'tz', names: ['Asia/Calcutta'], of: 2 }, BF] } });
    const Df = await open('/t/all/'); await settle();
    r.faults = { bf: Df.build_faults, banner: run('faultBannerText()'), lines: L() };
    base({ g: { ...empty(GEN), build_faults: [BF] } }); const Dg = await open('/t/all/'); await settle();   // the only fault: still named
    r.faults_one = { bf: Dg.build_faults, banner: run('faultBannerText()') };
    // the root alone has data (the usual first partner): the same one line, out of the join, every build problem named
    const AF = dash([A1, A2], { gen: GEN, extra: { fx_month: FXD, build_faults: [{ kind: 'step', steps: [{ name: 'roi', error: 'KeyError' }] }] } });
    base({ one: true, a: AF, g: { ...empty(GEN), build_faults: [BF] } }); const o1 = await look();
    r.one = { lines: o1.lines, st: o1.st, alln: run('ALLN'), bf: run('DATA.build_faults'), gamma_gets: o1.gamma_gets };
    base({ one: true, a: AF, g: empty(GEN) }); await open('/t/all/'); await settle();
    r.one_quiet = { bf: run('DATA.build_faults'), lines: L() };   // its build without a problem: the root's still named (as when it was joined)
    // the page open, its next hourly empty build: no problem → the same build key (nothing refreshes); a new problem → a new key (the page
    // draws the red banner again); the problem gone → a new key again
    base({ g: empty(GEN) }); const q0 = (await open('/t/all/')).all_key;
    FILES['/t/gamma/dashboard.json.gz'] = gz(empty(ago(1))); const q1 = (await run('loadDashboardData()')).all_key;
    FILES['/t/gamma/dashboard.json.gz'] = gz({ ...empty(ago(0)), build_faults: [BF] }); const q2 = await run('loadDashboardData()');
    FILES['/t/gamma/dashboard.json.gz'] = gz({ ...empty(ago(0)), build_faults: [{ kind: 'step', steps: [{ name: 'ga4', error: 'HttpError' }] }] });
    const q2b = (await run('loadDashboardData()')).all_key;   // one problem swapped for another: a new key too
    FILES['/t/gamma/dashboard.json.gz'] = gz(empty(ago(0))); const q3 = (await run('loadDashboardData()')).all_key;
    r.refresh = { quiet_same: q1 === q0, fault_new: q2.all_key !== q1, fault_bf: q2.build_faults, other_new: q2b !== q2.all_key, gone_back: q3 === q0 };
    // its build not renewed: the stale line still names it
    base({ g: empty(ago(200)) }); r.stale = { html: (await look()).html };
    // a data company's real failure: still its line (the empty one still only its own)
    base({ g: empty(GEN) }); STATUS['/t/beta/mediation_daily.json'] = 500; await open('/t/all/'); await settle();
    try { await run(`dfetch('mediation_daily.json?t=1').then(r=>r.json())`); } catch (e) { /* the line is the check */ }
    r.real_fail = L();
    // every company empty: the page's own empty state, no line, no load error
    base({ a: empty(GEN), b: empty(GEN), g: empty(GEN) });
    try { const D = await open('/t/all/'); r.all_empty = { empty: D.empty, lines: L() }; } catch (e) { r.all_empty = { threw: e.message }; }
    // its first data: joined on the next refresh of the same page (a new build key, no line)
    base({ g: empty(GEN) }); const k1 = (await open('/t/all/')).all_key;
    FILES['/t/gamma/dashboard.json.gz'] = gz(dash([G1], { gen: GEN, extra: { fx_month: FXD } }));
    const D2 = await run('loadDashboardData()');
    r.first_data = { apps: D2.apps.map(a => a.name), new_key: D2.all_key !== k1, key: D2.all_key.split('|').map(x => x.split('@')[0]), lines: L(), st: run('CO.map(c=>c.st)') };
    return r;
  });

  out.errors = errors;
  process.stdout.write(JSON.stringify(out));
})();
