// Section-split dashboard + partner view (frontend/index.html): runs the REAL page script in a node vm with a small
// fake DOM and a scripted fetch. The data comes from Python (tests/test_sections_frontend.py): a synthetic dashboard
// with one marker value per registry key, split into the core file and one sec/<id>.json.gz per section, gzipped.
//   usage: node sections_frontend.js <script.js> <world.json>      (prints ONE JSON report)
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, worldPath] = process.argv.slice(2);
const W = JSON.parse(fs.readFileSync(worldPath, 'utf8'));
W.cn.empty = t => ({ ok: true, tenant: t, products: W.cn.products, connections: [], match: { apps: [], hints: [], partial: false }, reasons: W.cn.reasons });
const b64 = s => Buffer.from(s, 'base64');
const errors = [];
const SS = new Map();     // sessionStorage (the owner's last Connect click, per tab)
const LS = new Map();     // localStorage: keeps values (per-dashboard keys are read back across /t/<id>/ pages), cleared by fresh()
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});

// ── a small DOM ─────────────────────────────────────────────────────────────────────────────────────────────────────
const ELS = {};
function mk(tag) {
  const cls = new Set(), attrs = {};
  const el = {
    tagName: String(tag || 'div').toUpperCase(), id: '', innerHTML: '', textContent: '', dataset: {}, children: [], hidden: false,
    style: { cssText: '', setProperty() {} },
    classList: { add: (...a) => a.forEach(x => cls.add(x)), remove: (...a) => a.forEach(x => cls.delete(x)), contains: x => cls.has(x),
      toggle: (x, f) => { const on = f === undefined ? !cls.has(x) : !!f; on ? cls.add(x) : cls.delete(x); return on; } },
    setAttribute(k, v) { attrs[k] = String(v); if (k === 'id') { el.id = String(v); ELS[el.id] = el; } }, getAttribute: k => (k in attrs ? attrs[k] : null),
    removeAttribute(k) { delete attrs[k]; }, hasAttribute: k => k in attrs,
    appendChild(c) { el.children.push(c); if (c.id) ELS[c.id] = c; return c; }, append(...cs) { cs.forEach(c => el.appendChild(c)); },
    addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], closest: () => null,
    contains: () => false, focus() {}, blur() {}, scrollIntoView() {}, replaceWith() {},
    getBoundingClientRect: () => ({ left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }),
  };
  return el;
}
const BODY = mk('body'), DOC_ROOT = mk('html');
// the nav: a <li> around each button (the hub's own buttons have no <li>)
const BTNS = [], SCREENS = [];
for (const id of ['overview', 'value', 'review', 'mediation', 'settings']) {
  const li = mk('li'), b = mk('button'); b.dataset.screen = id; b.closest = sel => (sel === 'li' ? li : null); b.li = li; BTNS.push(b);
  const sc = mk('section'); sc.dataset.screen = id; SCREENS.push(sc);
}
const HBTN = mk('button'); HBTN.dataset.hnav = 'review'; HBTN.closest = () => null; BTNS.push(HBTN);
const QSA = {
  'button[data-screen],button[data-hnav]': BTNS, '.screen': SCREENS,
};
const document = new Proxy({
  getElementById: id => ELS[id] || null, createElement: mk, body: BODY, cookie: '', head: mk('head'), documentElement: DOC_ROOT,
  querySelector: () => null, querySelectorAll: sel => QSA[sel] || [], addEventListener() {}, removeEventListener() {},
}, { get: (t, k) => (k in t ? t[k] : any) });
['tb-title', 'tb-sub', 'nav-alert', 'fresh-txt', 'tab-alert', 'screens', 'content', 'banner', 'pu-root', 'cn-root', 'tpick', 'lock-run'].forEach(id => { const e = mk('div'); e.setAttribute('id', id); });
// #pu-root: `sets` counts its full rebuilds (each one replaces every input of the panel: value, focus and caret gone);
// '#pu-root [data-cn-t]' are the connect wrappers in its HTML, and one's innerHTML replaces only that wrapper's inside
const PUR = ELS['pu-root']; let puHtml = ''; PUR.sets = 0;
Object.defineProperty(PUR, 'innerHTML', { get: () => puHtml, set: v => { puHtml = String(v); PUR.sets++; } });
function cnSpan(tid) {     // [start, end) of the inside of <div data-cn-t="tid" …> (its divs balanced)
  const o = puHtml.indexOf('<div data-cn-t="' + tid + '"'); if (o < 0) return null;
  const s = puHtml.indexOf('>', o) + 1, re = /<(\/?)div\b/g; re.lastIndex = s; let d = 1, m;
  while ((m = re.exec(puHtml))) { d += m[1] ? -1 : 1; if (!d) return [s, m.index]; }
  return null;
}
const cnTids = () => [...puHtml.matchAll(/<div data-cn-t="([^"]*)"/g)].map(m => m[1]);
const puOutside = () => cnTids().map(cnSpan).reverse().reduce((h, [s, e]) => h.slice(0, s) + h.slice(e), puHtml);   // the panel minus the connect blocks' insides
Object.defineProperty(QSA, '#pu-root [data-cn-t]', { get: () => cnTids().map(tid => ({ getAttribute: a => (a === 'data-cn-t' ? tid : null),
  set innerHTML(v) { const [s, e] = cnSpan(tid); puHtml = puHtml.slice(0, s) + v + puHtml.slice(e); } })) });

// ── fetch: /api/me per scenario; the dashboard files from Python; everything is recorded ───────────────────────────────
let SC = { me: { status: 404, json: null }, files: 'owner' };   // the scenario (the page's own boot runs on this): { me: {status, json} | {net:true} | {redirect:true}, files: 'owner' (one full file) | 'partner' (sec/_core + sec/<id>), secFail: {id, n (failing tries), status | net | bytes}, coreFail: true, cn: {lists: {tenant: payload}, rows: {id: payload}, scan, del} (world.cn) }
const FETCHED = [];     // "METHOD url" of every fetch
const BODIES = [];      // the JSON body of every write
const ADMIN = { tenants: { tenants: [{ id: 'alpha', name: 'Alpha Demo', host: 'alpha.example.test', off: [], eff_off: [], accounts: ['pub-1111111111'], locked: false },
    { id: 'beta', name: 'Beta Demo', host: 'beta.example.test', off: [], eff_off: [], accounts: [], locked: true }],
  sections: W.reg.sections.map(s => ({ id: s.id, label: s.label, needs: s.needs })) },
  users: { users: [{ email: 'a@example.test', role: 'partner_viewer', disabled: true, tenants: ['alpha'] }] } };
function resp(status, body, type) {
  const buf = body == null ? Buffer.alloc(0) : (Buffer.isBuffer(body) ? body : Buffer.from(JSON.stringify(body)));
  return { ok: status >= 200 && status < 300, status, type: type || 'basic', arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length),
    json: async () => JSON.parse(buf.toString('utf8')), text: async () => buf.toString('utf8') };
}
async function fetchStub(url, opt) {
  url = String(url); const method = (opt && opt.method) || 'GET'; FETCHED.push(method + ' ' + url);
  if (opt && opt.body) BODIES.push(JSON.parse(opt.body));
  if (SC.out) return resp(0, null, 'opaqueredirect');   // the sign-in is over: every address
  const p = url.split('?')[0];
  if (p === '/api/me') {
    const m = SC.me; if (m.net) throw new TypeError('network');
    if (m.redirect) return resp(0, null, 'opaqueredirect');
    return resp(m.status, m.json === undefined ? null : m.json);
  }
  // a partner's host answers 404 for the full file; the owner / legacy host has no sec files
  if (p === 'dashboard.json.gz') return SC.files === 'owner' ? resp(200, b64(W.full_gz)) : resp(404, null);
  if (p === 'sec/_core.json.gz') return SC.files === 'partner' && !SC.coreFail ? resp(200, b64(W.core_gz)) : resp(404, null);
  if (p.startsWith('sec/')) { const id = p.slice(4).replace('.json.gz', '');
    const f = SC.secFail; if (f && f.id === id && f.n > 0) { f.n--; if (f.net) throw new TypeError('network'); return f.bytes ? resp(200, Buffer.from('not gzip')) : resp(f.status, null); }
    return SC.files === 'partner' && W.sec_gz[id] ? resp(200, b64(W.sec_gz[id])) : resp(404, null); }
  if (p === 'selected_apps.json') return SC.appsel ? resp(200, SC.appsel) : resp(404, null);     // the served file of the page's own base
  if (p === '/api/config/status') return SC.cfgOk ? resp(200, { server_save: true, admin: true }) : resp(404, null);
  if (p === '/api/config/save') return resp(200, { ok: true });
  if (p === '/api/admin/tenants') return resp(200, ADMIN.tenants);
  if (p === '/api/admin/users') return resp(200, ADMIN.users);
  if (p.startsWith('/api/connect/')) {     // the Connect stubs: a list per tenant (no tenant = the partner's own) or per row; scan / delete answer the scenario's payload
    const q = new URLSearchParams(url.split('?')[1] || ''), cn = SC.cn || {}, n = p.slice('/api/connect/'.length);
    if (n === 'list' && q.get('row')) return (cn.rows || {})[q.get('row')] ? resp(200, cn.rows[q.get('row')]) : resp(404, { ok: false, error: 'not_found' });
    if (n === 'list') { const t = q.get('tenant') || 'alpha', L = ((SC.scanned && cn.after) || cn.lists) || {};   // (own keys: a tenant may be "constructor")
      return resp(200, Object.prototype.hasOwnProperty.call(L, t) ? L[t] : W.cn.empty(t)); }
    if (n === 'scan' && cn.scan && SC.slow) {   // slow: a scan takes a few ticks; flying / maxFlying count the scans in flight at once
      SC.flying = (SC.flying || 0) + 1; SC.maxFlying = Math.max(SC.maxFlying || 0, SC.flying);
      for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r));
      SC.flying--; }
    if (n === 'scan' && cn.scan) { SC.scanned = true; if (SC.onScan) SC.onScan(); return resp(cn.scanStatus || 200, (cn.scanBy || {})[JSON.parse(opt.body).product] || cn.scan); }   // after: the lists once a scan was sent; onScan: what the viewer does meanwhile; scanBy: a reply per product
    if (n === 'delete' && cn.del) return resp(200, cn.del);
    if (n === 'tick') return resp(cn.tickStatus || 200, cn.tick || { ok: true, ticked: 1 });   // D17b: a 🆕 app's tick
  }
  return resp(404, null);
}
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  document, localStorage: { getItem: k => (LS.has(k) ? LS.get(k) : null), setItem: (k, v) => LS.set(k, String(v)), removeItem: k => LS.delete(k) }, sessionStorage: { getItem: k => (SS.has(k) ? SS.get(k) : null), setItem: (k, v) => SS.set(k, String(v)), removeItem: k => SS.delete(k) },
  navigator: any, location: { href: '', search: '', hash: '', pathname: '/', reload() {}, replace(u) { this.replaced = u; } },
  history: { state: null, pushState() {}, replaceState() {}, go() {}, back() {}, forward() {}, length: 1 },
  fetch: fetchStub, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream, Response, Blob, AbortController,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean,
  RegExp, Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat,
  encodeURIComponent, decodeURIComponent, unescape, escape, btoa, atob, performance: { now: () => 0 }, getComputedStyle: () => any,
  innerWidth: 1280, innerHeight: 900, scrollY: 0, scrollTo() {}, alert() {}, confirm: () => false, prompt: () => null,
  IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
};
ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx);
// (D28) the page's own "Pakka?" box (pkAsk) needs a real DOM: here a box that replaced a browser confirm() is answered by the step's
// ctx.confirm (its title + who line as the message), and a box D28 added before a change that never asked says "Haan" (the box
// itself is checked in a real browser: tests/test_accounts_ui.py, C-U11)
const PK_WAS = ['Disconnect karein?', 'Company se hatayein?', 'User delete karein?'];
ctx.PK = o => { const who = String(o.body || '').match(/<div class="pk-who">(.*?)<\/div>/), m = o.title + (who ? ' ' + who[1].replace(/<[^>]+>/g, '') : '');
  return PK_WAS.includes(o.title) ? (ctx.confirm(m) ? '1' : '0') : '1'; };
run('pkAsk=async(o)=>PK(o);');
const out = {};
const step = async (name, fn) => { try { out[name] = await fn(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
const canon = v => JSON.stringify(v, (k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.keys(x).sort().map(q => [q, x[q]])) : x));
const me = (json, status) => ({ status: status || 200, json });
function fresh(sc) { SC = sc; SS.clear(); LS.clear(); ELS.tpick.style.display = 'none'; ELS.tpick.innerHTML = ''; document.cookie = sc.cookie || ''; FETCHED.length = 0; BODIES.length = 0; run('PU.t=null; PU.u=null; PU.tf={}; PU.uf={}; PU.ed={}; PU.lock=false; ME=null; TABS_OFF=new Set(); DATA=null; SIGNOUT=false; SEC_FAILED=[]; CNS.by={}; CNS.busy={}; CNS.flash=null; CNS.scanned=new Set(); CNS.off={}; CNS.rows={}; CNS.open=new Set();'); ELS.content.innerHTML = ''; ELS.banner.innerHTML = '';
  DOC_ROOT.classList.remove('ro'); BTNS.forEach(b => { (b.li || b).hidden = false; }); }
const loaded = async () => canon(await run('loadDashboardData()'));
const noOwnerFiles = () => FETCHED.filter(u => /dashboard(_\w+)?\.json|\/dashboard($|\?)/.test(u));   // what a partner's page must never ask for
const rejects = async code => { try { await run(code); return false; } catch (e) { return e; } };
const RENDER_STUBS = `['renderOverview','renderPlacements','renderReport','renderAppDetail','renderMovers','renderAlerts','renderDeductions','renderCountries',
  'renderBaseline','renderMediation','renderRoas','renderActive','renderUninstall','renderDateWise','renderReco','renderHealth',
  'renderValue','renderEcpm','renderBidReq','renderAudience','renderFirstOpen','renderScreens','renderCpx','renderReview'].forEach(n=>{ globalThis[n]=function(){ return document.createElement('div'); }; });
  DATA=${JSON.stringify({ accounts: [], apps_catalog: [], apps: [], alerts: [], kpis: {} })}; HUB.on=false;`;

(async () => {
  for (let i = 0; i < 40; i++) await new Promise(r => setImmediate(r));   // the page's own boot (load()) settles first
  // a Settings rebuild (render / rerender / rerenderSettings) replaces #pu-root and its inputs in a browser too: __rsN counts them
  run('var __rsN=0; (function(){ const f=renderSettings; renderSettings=function(){ __rsN++; return f.apply(this,arguments); }; })();');
  // ── C-G1: owner path = the one full file, no merge, no sec file; partner path = core + sections = the full dashboard ─────
  await step('owner_full', async () => { fresh({ me: me(W.me.owner), files: 'owner' }); return { same: (await loaded()) === W.full_canon, fetched: FETCHED.slice() }; });
  await step('legacy_full', async () => { fresh({ me: me({ error: 'not_found' }, 404), files: 'owner' }); return { same: (await loaded()) === W.full_canon, fetched: FETCHED.slice() }; });
  await step('me_other_failures', async () => {      // the owner's page never depends on the Worker's health: no answer, 404, 5xx, a login-less 401 → the full file
    const r = {};
    for (const [n, m] of [['net', { net: true }], ['redirect', { redirect: true }], ['html200', me(null, 200)],
        ['s500', me({ msg: 'x' }, 500)], ['s503', me({ msg: 'x' }, 503)], ['s401', me({ error: 'unauthorized' }, 401)]]) {
      fresh({ me: m, files: 'owner' }); r[n] = (await loaded()) === W.full_canon && !FETCHED.some(u => u.indexOf('sec/') >= 0); }
    return r; });
  await step('partner_host_me_fails', async () => {      // AM4: the Worker's pm=1 cookie marks a partner host; /api/me failing there never reaches an owner file
    const r = {};
    for (const [n, m] of [['net', { net: true }], ['s503', me({ msg: 'x' }, 503)], ['s500', me({ msg: 'x' }, 500)], ['s404', me({ error: 'not_found' }, 404)], ['html200', me(null, 200)]]) {
      fresh({ me: m, files: 'partner', cookie: 'a=b; pm=1' });
      const e = await rejects('loadDashboardData()'); const a = FETCHED.length;
      await run('load()'); await run('DATA=null; refreshData()');
      r[n] = { rejected: !!e, owner_files: noOwnerFiles(), fetched: FETCHED.length - a > 0 }; }
    r.note = ELS.content.innerHTML;
    fresh({ me: { net: true }, files: 'owner', cookie: 'xpm=1; pm=2' }); r.lookalike_is_owner = (await loaded()) === W.full_canon;
    return r; });
  await step('me_401_goes_to_login', async () => {      // D19: a partner's 401 {login} reloads the page (Cloudflare Access asks for a new OTP)
    const rl = ctx.location.reload, r = { reloads: 0 };
    ctx.location.reload = () => { r.reloads++; };
    try {
      ctx.location.href = ''; ctx.location.pathname = '/x'; ctx.location.hash = '#h';
      fresh({ me: me({ error: 'unauthorized', login: true }, 401), files: 'partner' }); r.got = await run('loadMe()'); r.href = ctx.location.href;
      fresh({ me: me({ error: 'unauthorized' }, 401), files: 'owner' }); await run('loadMe()'); r.after_plain_401 = r.reloads;
    } finally { ctx.location.reload = rl; }
    return r; });
  await step('phone_page_signed_out', async () => {      // the installed app started from the page on the phone and the sign-in is over: the server's own address asks for it (a page of the server's: as ever)
    const rp = ctx.location.replace, to = [], r = {};
    ctx.location.replace = u => { to.push(u); };
    try {
      run('window.__iqPage="t"'); fresh({ me: { redirect: true }, files: 'owner' });
      const e = await rejects('loadDashboardData()'); r.start = [e && e.message, to.splice(0), FETCHED.filter(u => /dashboard/.test(u)).length];
      fresh({ me: { redirect: true }, files: 'owner' }); run('DATA={}'); const o = await rejects('loadMe()'); r.shown = [o && o.message, to.splice(0)]; run('DATA=null');
      ctx.location.pathname = '/t/beta/'; fresh({ out: true }); const c = await rejects('loadDashboardData()'); r.company = [!!c, to.splice(0)]; ctx.location.pathname = '/';
      run('delete window.__iqPage'); fresh({ me: { redirect: true }, files: 'owner' }); await run('loadMe()'); r.server = to.splice(0);
    } finally { ctx.location.pathname = '/'; ctx.location.replace = rp; run('delete window.__iqPage'); }
    return r; });
  await step('open_page_signed_out', async () => {      // (13 Dec) the sign-in ends under an open page: the age says "Sign in again", only /api/me is asked, the numbers stay; signed in again in another tab = the next poll is as ever
    const r = {}; for (const id of ['freshness', 'fresh-in']) mk('span').setAttribute('id', id); ELS['fresh-in'].hidden = true;
    const look = () => [!ELS['fresh-in'].hidden, ELS.freshness.classList.contains('out'), ELS['fresh-txt'].textContent];
    const poll = async m => { SC.me = m; FETCHED.length = 0; await run('refreshData()'); return [...look(), FETCHED.map(u => u.split('?')[0]), run('DATA===__d')]; };
    try {
      fresh({ me: me(W.me.owner), files: 'owner' }); ctx.__d = await run('loadDashboardData()'); run('DATA=__d; LAST_BUILD=buildOf(DATA); updateFreshness()'); r.open = look();
      r.over = await poll({ redirect: true });
      for (const [n, m] of [['line_down', { net: true }], ['server_error', me(null, 502)], ['back', me(W.me.owner)]]) r[n] = (await poll(m)).slice(0, 2);
      for (const [n, sc] of [['no_data', { out: true }], ['no_line', { me: { net: true }, files: 'none' }]]) {      // nothing on screen yet (another company picked after the end) · only the line is down
        fresh(sc); await run('load()'); r[n] = [ELS.content.innerHTML.includes('Sign in again'), ...look()]; }
    } finally { delete ELS.freshness; delete ELS['fresh-in']; delete ctx.__d; run('DATA=null; LAST_BUILD=null; SIGNOUT=false'); }
    return r; });
  await step('phone_copy', async () => {      // (12 Dec) what this phone showed last comes first, marked "⟳" until the new data is there or the line failed; a partner's page or host never asks for the root's parts
    const r = {}, F = ctx.fetch, T = ctx.setTimeout, own = me({ ...W.me.owner, email: 'o@example.test' }), at = new Date().toISOString();
    ctx.setTimeout = (f, ms) => { if (ms === 2000) setImmediate(f); return 0; };   // (the wait before a part is asked again)
    const part = Buffer.from(JSON.stringify({ placements: [], countries_daily: {}, report_tz: 'Asia/Kolkata', today_date: new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kolkata' }).format(new Date()), generated_at: at, __old__: { whole: [], n: 0, v: [] } }));
    const mark = () => ELS['fresh-txt'].textContent.startsWith('⟳ '); let down = false;
    ctx.fetch = async (u, o) => { if (String(u) !== '/dashboard_new.json.gz') return F(u, o); FETCHED.push('GET ' + u); if (o.cache !== 'only-if-cached' && down) throw Object.assign(new TypeError('network'), { net: 1 }); return resp(200, part); };
    const start = async () => { run('DATA=null; LAST_BUILD=null'); ctx.__d = await run('loadDashboardData()'); run('DATA=__d; LAST_BUILD=DATA.generated_at; updateFreshness()'); const a = mark(); await run('refreshData()'); return [a, mark(), run('DATA.generated_at') === at]; };
    try {
      fresh({ me: own, files: 'owner' }); LS.set('iq2', 'o@example.test'); r.then = await start();
      fresh({ me: own, files: 'none' }); LS.set('iq2', 'o@example.test'); down = true; r.fails = await start(); down = false;
      fresh({ me: me(W.me.partner_all), files: 'partner', cookie: 'pm=1' }); LS.set('iq2', 'p@example.test'); await run('loadDashboardData()'); r.partner = noOwnerFiles();
      fresh({ me: me(W.me.owner), files: 'none' }); LS.set('iq2', 'p@example.test'); ctx.location.pathname = '/t/beta/'; await rejects('loadDashboardData()'); r.company = FETCHED.filter(u => /dashboard_/.test(u));
    } finally { ctx.fetch = F; ctx.setTimeout = T; ctx.location.pathname = '/'; delete ctx.__d; run('DATA=null; LATE=false; LAST_BUILD=null'); }
    return r; });
  await step('me_stands_still', async () => {      // (12 Dec) an /api/me without an answer is asked again after 12, then 24 s; the line down = no second try
    const r = {}, F = ctx.fetch, S = ctx.AbortSignal; ctx.AbortSignal = { timeout: ms => ({ ms }) };
    const go = async (bad, name) => { const ms = []; let n = 0; ctx.fetch = async (u, o) => { ms.push(o.signal.ms); if (n++ < bad) { const e = new Error('x'); e.name = name; throw e; } return F(u, o); };
      fresh({ me: me(W.me.owner), files: 'owner' }); run('ME=null'); const m = await run('loadMe()'); return [ms, !!m]; };
    try { r.twice = await go(2, 'TimeoutError'); r.safari = await go(1, 'AbortError'); r.never = await go(9, 'TimeoutError'); r.down = await go(9, 'TypeError'); }
    finally { ctx.fetch = F; ctx.AbortSignal = S; }
    return r; });
  await step('partner_all', async () => {
    fresh({ me: me(W.me.partner_all), files: 'partner' });
    const same = (await loaded()) === W.full_canon;
    return { same, fetched: FETCHED.slice(), failed: run('SEC_FAILED.length'), owner_files: noOwnerFiles() }; });
  await step('staff_on_partner_host', async () => {      // AM5: staff assigned to the partner see every tab, read-only
    fresh({ me: me(W.me.staff_partner_host), files: 'partner' });
    const same = (await loaded()) === W.full_canon;
    run(RENDER_STUBS); run('render()');
    return { same, hidden: BTNS.filter(b => (b.li || b).hidden).length, ro: DOC_ROOT.classList.contains('ro'), tabsOff: run('TABS_OFF.size'),
      cfg: await run(`cfgSave('config/selected_apps.json',{})`) }; });
  await step('me_blip_keeps_what_was_known', async () => {      // a partner's refresh with a failing /api/me keeps its own section list
    fresh({ me: me(W.me.partner_no_value), files: 'partner' }); await run('loadMe()');
    SC = { me: { net: true }, files: 'partner' }; FETCHED.length = 0;
    const d = JSON.parse(await loaded());
    return { keys: Object.keys(d), ro: DOC_ROOT.classList.contains('ro'), owner_files: noOwnerFiles() }; });

  // ── AM3: the stripped fields come back with the section; absent ones never throw ─────────────────────────────────────────
  await step('strip', async () => {
    const core = require('zlib').gunzipSync(Buffer.from(W.core_gz, 'base64')).toString();
    fresh({ me: me(W.me.partner_no_deductions), files: 'partner' });
    const off = await loaded(), offO = JSON.parse(off);
    fresh({ me: me(W.me.partner_all), files: 'partner' });
    const on = JSON.parse(await loaded());
    const r = { core_has: W.strip_markers.some(m => core.indexOf(m) >= 0), off_has: W.strip_markers.some(m => off.indexOf(m) >= 0),
      off_rows: offO.placements.length, off_row_keys: Object.keys(offO.placements[0]).sort(), on_row: on.placements[0], on_strip_key_left: '__strip__' in on };
    // absent / odd payloads: no throw, nothing changed
    const base = { placements: [{ id: 'p1' }, null, { id: 'p9' }] };
    for (const bad of [undefined, null, 5, 'x', [], {}, { placements: null }, { placements: 'x' }, { placements: { p1: null } }, { other: { p1: { a: 1 } } }]) run('putStripBack')(base, bad);
    run('putStripBack')({}, { placements: { p1: { a: 1 } } }); run('putStripBack')({ placements: 'x' }, { placements: { p1: { a: 1 } } });
    r.odd_ok = canon(base) === canon({ placements: [{ id: 'p1' }, null, { id: 'p9' }] });
    // generic: a nested list path and another id field
    run("STRIP_AT.push({key:'zz',list:'a.b',id:'k'})");
    const z = { zz: { a: { b: [{ k: 7 }, { k: 8 }] } } }; run('putStripBack')(z, { zz: { 7: { f: 1 } } });
    run('STRIP_AT.pop()');
    r.generic = canon(z) === canon({ zz: { a: { b: [{ k: 7, f: 1 }, { k: 8 }] } } });
    return r; });

  // ── AM4: each section file twice; a section that still fails is left out with a banner; never an owner fallback ───────────
  await step('retry_once', async () => {
    fresh({ me: me(W.me.partner_all), files: 'partner', secFail: { id: 'value', n: 1, status: 500 } });
    const d = JSON.parse(await loaded());
    return { has_value: 'value' in d, tries: FETCHED.filter(u => u.indexOf('sec/value') >= 0).length, failed: run('SEC_FAILED.length') }; });
  await step('section_fails_twice', async () => {
    const r = {};
    for (const [n, f] of [['s500', { id: 'value', n: 9, status: 500 }], ['net', { id: 'value', n: 9, net: true }], ['bad_gzip', { id: 'value', n: 9, bytes: true }]]) {
      fresh({ me: me(W.me.partner_all), files: 'partner', secFail: f });
      const d = JSON.parse(await loaded()); r[n] = { has_value: 'value' in d, has_other: 'mediation' in d, tries: FETCHED.filter(u => u.indexOf('sec/value') >= 0).length,
        failed: run('SEC_FAILED.slice()'), owner_files: noOwnerFiles() }; }
    run(RENDER_STUBS); run('render()'); r.banner = ELS.banner.innerHTML;
    fresh({ me: me(W.me.partner_all), files: 'partner' }); await loaded(); run(RENDER_STUBS); run('render()'); r.clean_banner = ELS.banner.innerHTML;
    return r; });
  await step('refresh_keeps_last_good', async () => {
    fresh({ me: me(W.me.partner_all), files: 'partner', secFail: { id: 'value', n: 9, status: 500 } });
    run('DATA={sentinel:1}; LAST_BUILD=null;'); await run('refreshData()');
    return { kept: run('DATA.sentinel') === 1, owner_files: noOwnerFiles() }; });
  await step('core_fails', async () => {
    fresh({ me: me(W.me.partner_all), files: 'partner', coreFail: true });
    await run('load()');
    return { owner_files: noOwnerFiles(), note: ELS.content.innerHTML, core_tries: FETCHED.filter(u => u.indexOf('sec/_core') >= 0).length }; });

  // ── AM2: a locked partner ───────────────────────────────────────────────────────────────────────────────────────────────
  await step('locked', async () => {
    fresh({ me: me(W.me.partner_locked), files: 'partner' });
    const e = await rejects('loadDashboardData()');
    const fetched = FETCHED.filter(u => u.indexOf('/api/me') < 0);
    await run('load()');
    return { rejected: !!e && e.locked === true, fetched, owner_files: noOwnerFiles(), note: ELS.content.innerHTML }; });

  // ── C-P8 (D17): a locked page asks /api/me every 5 minutes; locked false → one reload; never while a Connect scan runs ───
  await step('lock_poll', async () => {
    const IV = [], si = ctx.setInterval, rl = ctx.location.reload, r = {}; let reloads = 0;
    const wait = async () => { for (let i = 0; i < 20; i++) await new Promise(q => setImmediate(q)); };
    const tick = async () => { for (const i of IV) if (i.ms === 60000) await i.fn(); await wait(); return reloads; };
    ctx.setInterval = (fn, ms) => IV.push({ fn, ms }); ctx.location.reload = () => { reloads++; };
    try {
      for (const [n, m] of [['admin', Object.assign({}, W.me.partner_admin, { locked: true, sections: [], sec: [], run: W.me.partner_locked.run })], ['viewer', W.me.partner_locked]]) {
        IV.length = 0; reloads = 0; fresh({ me: me(m), files: 'partner' }); await run('load()'); await wait();
        const o = r[n] = { note: ELS.content.innerHTML, polls: IV.filter(i => i.ms === 60000).length };
        SC.me = me(Object.assign({}, m, { run: { lines: ['Run chal raha hai — 15:01 IST se (16 min)', 'Step 15/30: Reading GA4', '<b>x'] } }));
        o.locked = await tick(); o.run = ELS['lock-run'].innerHTML;        // /api/me still says locked → stays, the status redrawn
        SC.me = { net: true }; o.net = await tick();                       // no answer → stays
        SC.out = true; run("CNS.busy={'r1|admob':1}"); o.out = [await tick()]; run('CNS.busy={}'); o.out.push(await tick()); SC.out = false; reloads = 0;   // the sign-in is over → it cannot open by itself: the reload asks for it
        SC.me = me(Object.assign({}, W.me.partner_all, { locked: false }));
        run("CNS.busy={'r1|admob':1}"); o.busy = await tick();             // a Connect scan running → no reload yet
        run('CNS.busy={}'); o.open = await tick(); }                       // the data is in → exactly one reload
      IV.length = 0; reloads = 0; ctx.location.pathname = '/t/beta/'; fresh({ me: me(W.me.owner), files: 'none' }); await run('load()'); await wait();   // the owner on a company with no data yet
      r.owner = [IV.filter(i => i.ms === 60000).length, await tick()]; SC.out = true; r.owner.push(await tick());
    } finally { ctx.setInterval = si; ctx.location.reload = rl; ctx.location.pathname = '/'; run('SIGNOUT=false'); }
    return r; });

  // ── C-D2a / C-D2b: a partner without value ──────────────────────────────────────────────────────────────────────────
  await step('partner_no_value', async () => {
    fresh({ me: me(W.me.partner_no_value), files: 'partner' });
    const d = JSON.parse(await loaded());
    run(RENDER_STUBS); run('render()');
    const hidden = BTNS.filter(b => b.dataset.screen && b.li.hidden).map(b => b.dataset.screen), hnavHidden = HBTN.hidden;
    const tabs = { all: run('hubTabs(false)'), app: run('hubTabs(true)') };
    run('show("value")');
    const on = SCREENS.filter(s => s.classList.contains('on')).map(s => s.dataset.screen);
    return { keys: Object.keys(d), fetched: FETCHED.filter(u => u.indexOf('sec/') >= 0), hidden, hnavHidden, tabs, on, ro: DOC_ROOT.classList.contains('ro'), owner_files: noOwnerFiles() }; });
  await step('partner_all_sections', async () => {
    fresh({ me: me(W.me.partner_all), files: 'partner' });
    const d = JSON.parse(await loaded());
    run(RENDER_STUBS); run('render()');
    return { keys: Object.keys(d), hidden: BTNS.filter(b => (b.li || b).hidden).length, tabs: run('hubTabs(false)'), allTabs: run('HUB_ALL.slice()') }; });

  // ── C-D8: read-only ─────────────────────────────────────────────────────────────────────────────────────────────────
  await step('read_only', async () => {
    fresh({ me: me(W.me.partner_all), files: 'partner' }); await run('loadMe()');
    FETCHED.length = 0;
    const cfg = await run(`cfgSave('config/selected_apps.json',{})`);
    const gh = run('typeof ghCommitDirect');   // the browser GitHub-token path is gone (audit fix 2): nothing to call
    const rv = await run(`rvPost(null,'/x',{a:1})`);
    const any_ = await run(`anyApi('POST','',{a:1})`);
    const anyGet = (await run(`anyApi('GET','',null)`)).status;
    return { cfg, gh, rv, anyStatus: any_.status, anyGet, ro: DOC_ROOT.classList.contains('ro'),
      posts: FETCHED.filter(u => u.startsWith('POST') || u.indexOf('/api/config/save') >= 0 || u.indexOf('api.github.com') >= 0) }; });
  await step('owner_not_read_only', async () => {
    fresh({ me: me(W.me.owner), files: 'owner' }); await run('loadMe()'); return { ro: DOC_ROOT.classList.contains('ro') }; });

  // ── the Partners & Users panel ──────────────────────────────────────────────────────────────────────────────────────
  await step('pu_panel', async () => {
    const D0 = () => run('DATA={accounts:[],apps_catalog:[]};');
    const r = {};
    fresh({ me: me(W.me.owner), files: 'owner' }); await run('loadMe()'); D0();
    r.owner = run('renderSettings()').innerHTML.indexOf('id="pu-root"') >= 0;
    r.ownerLogout = run('renderSettings()').innerHTML.indexOf('/cdn-cgi/access/logout') >= 0;
    fresh({ me: me(W.me.partner_all), files: 'partner' }); await run('loadMe()'); D0();
    const h = run('renderSettings()').innerHTML;
    r.partner = h.indexOf('id="pu-root"') >= 0; r.partnerLogout = h.indexOf('/cdn-cgi/access/logout') >= 0;
    FETCHED.length = 0; await run('puEnsure()'); r.partnerFetched = FETCHED.slice();
    fresh({ me: me(W.me.owner), files: 'owner' }); await run('loadMe()'); D0();
    FETCHED.length = 0; await run('puEnsure()'); r.ownerFetched = FETCHED.slice();
    r.painted = run('puInner()');
    // saving a user (D27: from its partner's own form) sends no "disabled"
    run("PU.uf={alpha:{email:'n@example.test',role:'partner_viewer'}}; PU.ed={};");
    const btn = { hasAttribute: a => a === 'data-pu-save', getAttribute: a => (a === 'data-pu-save' ? 'alpha' : null) };
    BODIES.length = 0; await run('puClick')({ target: { closest: () => btn } });
    r.saveBody = BODIES[0] || null;
    return r; });

  // ── Connect (D9–D12): the owner's per-partner block, the partner_admin card, status, Kya mila, due re-scan ─────────────
  const C = W.cn, settle = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };
  const cnFetched = () => FETCHED.filter(u => u.indexOf('/api/connect/') >= 0);
  const boot = async (persona, cn, files) => { await settle(); fresh({ me: me(W.me[persona]), files: files || 'partner', cn }); await run('loadMe()'); run('DATA={accounts:[],apps_catalog:[]}; HUB.on=false;'); };
  const delBtn = id => ({ target: { closest: sel => (sel === 'button[data-cn-del]' ? { getAttribute: a => (a === 'data-cn-del' ? id : null) } : null) } });
  const clickDel = async id => { ctx.confirm = () => true; FETCHED.length = 0; BODIES.length = 0;
    try { await run('cnClick')(delBtn(id)); } finally { ctx.confirm = () => false; } return { fetched: cnFetched(), bodies: BODIES.slice() }; };
  const block = (tid, L) => { run('CNS.by[' + JSON.stringify(tid) + ']=' + JSON.stringify(L)); return run('cnBlock(' + JSON.stringify(tid) + ')'); };
  const rowsOf = (tid, L) => { const o = {}; for (const c of L.connections) o[c.id] = block(tid, Object.assign({}, L, { connections: [c], match: { apps: [], hints: [], partial: false } }));
    block(tid, L); return o; };
  const onScreens = () => SCREENS.filter(s => s.classList.contains('on')).map(s => s.dataset.screen);
  await step('cn_read_only', async () => {
    const r = {};
    await boot('partner_admin', C.ro);
    r.ro = DOC_ROOT.classList.contains('ro');
    run('show("settings")'); await settle();
    r.fetched = cnFetched(); r.bodies = BODIES.slice(); r.card = run('cnCard()'); r.settings = run('renderSettings()').innerHTML;
    r.del = await clickDel(C.ro_del); r.del.painted = ELS['cn-root'].innerHTML;
    await boot('partner_all', C.ro);
    run('show("settings")'); await settle();
    r.viewer = { fetched: cnFetched(), settings: run('renderSettings()').innerHTML, card: run('cnCard()') };
    return r; });
  await step('cn_button', async () => {
    const r = {};
    await boot('owner', C.btn, 'owner'); await run('puEnsure()');
    r.owner = ELS['pu-root'].innerHTML;
    run("cnTick({target:{checked:false,value:'ads'}},'alpha')"); await run("cnScan('cn_btnxxxxxxxxxxxxx','admob','alpha')");
    r.ownerAfter = ELS['pu-root'].innerHTML;
    await boot('partner_admin', C.btn); await run('cnEnsure()');
    r.partner = run('cnCard()');
    run("cnTick({target:{checked:false,value:'ads'}},'alpha')"); await run("cnScan('cn_btnxxxxxxxxxxxxx','admob','alpha')");
    r.partnerAfter = ELS['cn-root'].innerHTML;
    r.none = {};
    for (const p of ['partner_all', 'staff_partner_host', 'owner_staff']) {
      await boot(p, C.btn, p === 'owner_staff' ? 'owner' : 'partner'); run('show("settings")'); await settle(); await run('cnEnsure()');
      r.none[p] = { settings: run('renderSettings()').innerHTML, fetched: cnFetched() }; }
    return r; });
  await step('cn_render', async () => {
    const r = {};
    await boot('partner_admin', C.pr);
    r.beforeRows = rowsOf('alpha', C.pr.lists.alpha);
    FETCHED.length = 0; await run('cnEnsure()');
    r.fetched = cnFetched(); r.partner = run("cnBlock('alpha')"); r.partnerRows = rowsOf('alpha', C.pr.lists.alpha);
    await boot('owner', C.ow, 'owner'); await run('puEnsure()');
    r.ownerPanel = ELS['pu-root'].innerHTML; r.ownerRows = rowsOf('alpha', C.ow.lists.alpha);
    r.ownerDel = await clickDel(C.ow_del); r.ownerDel.painted = ELS['pu-root'].innerHTML;
    await boot('partner_admin', C.partial); await run('cnEnsure()'); r.partial = run("cnBlock('alpha')");
    await boot('partner_admin', C.unnamed); await run('cnEnsure()'); r.unnamed = run("cnBlock('alpha')");
    const REPL = []; ctx.history.replaceState = (s, t, u) => { REPL.push(u); };
    try {
      Object.assign(ctx.location, { search: '?cn=ok', pathname: '/', hash: '' });
      await boot('partner_admin', C.boot); run('show("overview")'); FETCHED.length = 0; run('cnBoot()'); await settle();
      r.bootOk = { on: onScreens(), fetched: cnFetched(), bodies: BODIES.slice(), repl: REPL.slice(), flash: run('CNS.flash'), html: ELS['cn-root'].innerHTML };
      ctx.location.search = '?cn_err=denied'; REPL.length = 0;
      await boot('partner_admin', C.boot); run('show("overview")'); run('cnBoot()'); await settle();
      r.bootErr = { on: onScreens(), repl: REPL.slice(), html: run("cnBlock('alpha')") };
      ctx.location.search = '?cn_err=Bad%3Cx'; REPL.length = 0;
      await boot('partner_admin', C.boot); run('show("overview")'); run('cnBoot()'); await settle();
      r.bootBad = { on: onScreens(), repl: REPL.slice(), flash: run('CNS.flash') };
    } finally { ctx.location.search = ''; ctx.history.replaceState = () => {}; }
    return r; });
  await step('cn_due', async () => {
    await boot('partner_admin', C.due);
    run('show("settings")'); await settle();
    const r = { fetched: cnFetched(), bodies: BODIES.slice(), html: ELS['cn-root'].innerHTML };
    FETCHED.length = 0; BODIES.length = 0; run('show("settings")'); await settle();
    r.again = { fetched: cnFetched(), bodies: BODIES.slice() };
    // another tab scanned it first: 409 not_due → the list again and the server's result drawn, no toast
    await boot('partner_admin', C.due409); if (ELS.btoast) ELS.btoast.textContent = '';
    run('show("settings")'); await settle();
    r.notDue = { fetched: cnFetched(), toast: ELS.btoast ? ELS.btoast.textContent : '', html: ELS['cn-root'].innerHTML };
    return r; });

  // ── the owner host: a scan repaint draws only the connect blocks (the panel's inputs stay as they are), a full repaint
  //    keeps what the owner typed in "Add partner"; a cn_err flash only in the clicked partner's block ──
  await step('cn_owner_typing', async () => {
    const typed = { 'pu-tid': 'gamma', 'pu-tname': 'Gamma "Demo"', 'pu-thost': 'gamma.example.test' };
    const ids = Object.keys(typed), r = {};
    await boot('owner', C.own_due, 'owner');
    // Settings opens; the owner types while the automatic scan of the due item is on its way (oninput → puRead)
    SC.onScan = () => { for (const id of ids) { const e = mk('input'); e.setAttribute('id', id); e.value = typed[id]; } run('puRead()');
      r.atScan = { sets: PUR.sets, rs: run('__rsN'), outside: puOutside(), alpha: puHtml.slice(...cnSpan('alpha')) }; SC.onScan = null; };
    try {
      const s0 = PUR.sets; run('show("settings")'); await settle();
      r.fetched = cnFetched(); r.painted = puHtml; r.blocks = { alpha: puHtml.slice(...cnSpan('alpha')), beta: puHtml.slice(...cnSpan('beta')) }; r.rebuilds = PUR.sets - s0; r.sets = PUR.sets; r.rs = run('__rsN'); r.outside = puOutside();
      // a full repaint (puEnsure after a section toggle / user save / the hourly refresh) draws the typed values back, and the focus + caret
      const f = ELS['pu-tid'], got = []; f.selectionStart = 2; f.selectionEnd = 4; f.focus = () => got.push('focus'); f.setSelectionRange = (a, b) => got.push(a + ',' + b);
      document.activeElement = f;
      try { run('puPaint()'); } finally { delete document.activeElement; }
      r.repainted = puHtml; r.refocus = got;
      // Add partner (a 200): the typed values are sent, then the inputs are empty again
      const btn = { hasAttribute: a => a === 'data-pu-tadd', getAttribute: () => null };
      BODIES.length = 0; await run('puClick')({ target: { closest: () => btn } }); await settle();
      r.added = { bodies: BODIES.slice(), painted: ELS['pu-root'].innerHTML };
    } finally { ids.forEach(id => { delete ELS[id]; }); }
    return r; });
  // (D25, check C-U8) ＋ Add partner with the Worker's zone (GET tenants .zone): the box carries ".<zone>" after it; a name alone is
  // sent as <name>.<zone>, an address typed in full once (any case, a stray end dot); no zone: the old full-address box, sent as typed
  await step('tadd_zone', async () => {
    const r = {}, ids = ['pu-tid', 'pu-tname', 'pu-thost'];
    const add = async host => { const v = { 'pu-tid': 'gamma', 'pu-tname': 'Gamma', 'pu-thost': host };
      for (const id of ids) { const e = mk('input'); e.setAttribute('id', id); e.value = v[id]; }
      const btn = { hasAttribute: a => a === 'data-pu-tadd', getAttribute: () => null };
      BODIES.length = 0; await run('puClick')({ target: { closest: () => btn } }); await settle();
      return BODIES.filter(b => 'host' in b).map(b => b.host); };
    try {
      for (const [k, zone] of [['zone', 'example.test'], ['none', null]]) {
        if (zone) ADMIN.tenants.zone = zone; else delete ADMIN.tenants.zone;
        await boot('owner', C.own_due, 'owner'); run('show("settings")'); await settle();
        r[k] = { html: puHtml, sent: [] };
        for (const h of ['gamma', ' Gamma. ', 'gamma.example.test', 'x.gamma', 'GAMMA.Example.Test']) r[k].sent.push([h, await add(h)]);
      }
    } finally { delete ADMIN.tenants.zone; ids.forEach(id => { delete ELS[id]; }); }
    return r; });
  await step('cn_open', async () => {      // an opened login / Match stays open across a repaint; closed again, it stays closed
    await boot('partner_admin', C.pr); await run('cnEnsure()');
    const tog = (key, open) => run('cnOpen')({ open, getAttribute: a => (a === 'data-cn-k' ? key : null) });
    const keys = [C.pr.lists.alpha.connections[0].id, 'alpha|m'];   // (D23) a login row, the Match
    keys.forEach(x => tog(x, true)); run('cnPaint()'); const opened = ELS['cn-root'].innerHTML;
    keys.forEach(x => tog(x, false)); run('cnPaint()');
    return { keys, opened, closed: ELS['cn-root'].innerHTML }; });
  await step('cn_proto_key', async () => {      // a tenant id that is an Object.prototype name ("constructor" passes TENANT_ID_RE)
    await boot('partner_admin', C.btn);
    const L = Object.assign({}, C.btn.lists.alpha, { tenant: 'constructor' }), a = block('constructor', L);
    run("cnTick({target:{checked:false,value:'ads'}},'constructor')");
    return { before: a, after: run("cnBlock('constructor')") }; });
  await step('cn_plural', async () => C.plural.map(it => run('cnFound')(it, {})));
  // D23: a login's apps, one line each across its products (cnFound collects, cnApps draws)
  await step('cn_apps', async () => C.apps.map(items => { const AP = { r: [], done: {} };
    const heads = items.map(it => run('cnFound')(it, {}, null, null, null, AP));
    return { heads, apps: run('cnApps')(AP, p => ({ id: null, name: String(p) }), x => ({ admob: 'AdMob', ga4: 'Firebase + GA4', ads: 'Google Ads' })[x] || x) }; }));
  // D23: the Match's grey ✗ (cnBlock): one list per variant, drawn on the partner admin's host
  await step('cn_match_whole', async () => { await boot('partner_admin', C.pr); const o = {};
    for (const k of Object.keys(C.mw)) o[k] = block('alpha', C.mw[k]);
    return o; });
  await step('cn_owner_serial', async () => {
    // Settings opened again (the partners already loaded): show() and puEnsure both start a Connect run; one row has two due items
    await boot('owner', C.btn, 'owner'); await run('puEnsure()');
    SC.cn = C.own_two_due; SC.slow = true; FETCHED.length = 0; BODIES.length = 0;
    run('show("settings")'); for (let i = 0; i < 10; i++) await settle();
    return { maxFlying: SC.maxFlying || 0, fetched: cnFetched(), bodies: BODIES.slice(), painted: ELS['pu-root'].innerHTML }; });
  await step('cn_owner_flash', async () => {
    const r = {}, REPL = [];
    const clickIn = tid => run('cnClick')({ target: { closest: sel => (sel === '[data-cn-t]' ? { getAttribute: a => (a === 'data-cn-t' ? tid : null) } : null) } });
    ctx.history.replaceState = (s, t, u) => { REPL.push(u); };
    try {
      await boot('owner', C.btn, 'owner'); run('show("settings")'); await settle();
      await clickIn('beta');                                        // the owner's Connect click in beta's block, then Google says no
      r.stored = SS.get('cn_t') || null;
      ctx.location.search = '?cn_err=denied'; run('cnBoot()'); await settle();
      r.clicked = { flash: run('CNS.flash'), left: SS.has('cn_t'), alpha: run("cnBlock('alpha')"), beta: run("cnBlock('beta')"), panel: ELS['pu-root'].innerHTML };
      await boot('owner', C.btn, 'owner'); run('show("settings")'); await settle();   // no stored click (storage blocked, an old link)
      ctx.location.search = '?cn_err=denied'; run('cnBoot()'); await settle();
      r.unknown = { flash: run('CNS.flash'), alpha: run("cnBlock('alpha')"), beta: run("cnBlock('beta')") };
    } finally { ctx.location.search = ''; ctx.history.replaceState = () => {}; }
    return r; });

  // ── Phase 3: the owner's partner dropdown, /t/<id>/ pages (no owner fallback, ?t= saves, their own review/marks/levels store,
  //    per-dashboard localStorage keys) ──
  const at = p => { ctx.location.pathname = p; ctx.location.replaced = undefined; };
  const tp = () => ({ display: ELS.tpick.style.display, html: ELS.tpick.innerHTML });
  // ── C-P6 (D17a): the owner's wording never on a partner host's Accounts & Apps page; the owner host as before ─────────
  await step('settings_texts', async () => {
    const acc = W.appsel.alpha_acc, r = {};
    const D = { accounts: [{ account_id: acc, label: 'Main', token: 'ok', apps: [{}, {}], last_sync: '2026-12-04' }],
      apps_catalog: [{ account_id: acc, app_id: 'a1', app_name: 'Demo One', rev: 5 }, { account_id: acc, app_id: 'a2', app_name: 'Demo Two', rev: 1 }] };
    // partner_all = a viewer, and also what the owner signed in on a partner host gets (D13)
    for (const [p, files] of [['owner', 'owner'], ['partner_admin', 'partner'], ['partner_all', 'partner'], ['staff_partner_host', 'partner']]) {
      await settle(); fresh({ me: me(W.me[p]), files }); await run('loadMe()');
      run('DATA=' + JSON.stringify(D) + '; HUB.on=false; APPSEL={accounts:{' + JSON.stringify(acc) + ':{decided:true,selected:["a1"]}}};');
      r[p] = run('renderSettings()').innerHTML; }
    run('APPSEL={accounts:{}}');
    return r; });
  // ── C-P7 (D17b): a 🆕 app in the ⚙️ list: its own group, unticked; a box only for the company's partner admin (its host)
  // and the owner with that company open; the tick → POST /api/connect/tick (the owner: ?tenant=); a refused one: box back ──
  await step('new_apps', async () => {
    const acc = W.appsel.alpha_acc, r = {};
    const D = { accounts: [{ account_id: acc, label: 'Main', token: 'ok', apps: [{}, {}], last_sync: '2026-12-04' }],
      apps_catalog: [{ account_id: acc, app_id: 'a1', app_name: 'Demo One', rev: 5 }, { account_id: acc, app_id: 'a3', app_name: 'Demo Three', rev: 0, selected: false, new: true }] };
    const open = async (persona, files, path, cn) => { at(path); await settle(); fresh({ me: me(W.me[persona]), files, cn }); await run('loadMe()');
      run('DATA=' + JSON.stringify(D) + '; HUB.on=false; APPSEL={accounts:{' + JSON.stringify(acc) + ':{decided:true,selected:["a1"]}}};'); };
    const tick = async () => { run('__box={checked:true,disabled:false}'); await run(`appNewTick({target:__box},${JSON.stringify(acc)},'a3')`); await settle();
      return { box: run('JSON.stringify(__box)'), sent: FETCHED.filter(u => u.indexOf('/api/connect/tick') >= 0), body: BODIES.slice(-1)[0] || null,
        selected: run(`JSON.stringify(APPSEL.accounts[${JSON.stringify(acc)}].selected)`), toast: (document.getElementById('btoast') || {}).textContent || '',
        html: run('renderSettings()').innerHTML }; };
    try {
      for (const [n, persona, files, path] of [['owner', 'owner', 'owner', '/t/alpha/'], ['owner_all', 'owner', 'owner', '/t/all/'], ['owner_root', 'owner', 'owner', '/'],
        ['partner_admin', 'partner_admin', 'partner', '/'], ['partner_all', 'partner_all', 'partner', '/'], ['staff_partner_host', 'staff_partner_host', 'partner', '/']]) {
        await open(persona, files, path); r[n] = run('renderSettings()').innerHTML; }
      await open('partner_admin', 'partner', '/'); r.tick_partner = await tick();
      await open('owner', 'owner', '/t/alpha/'); r.tick_owner = await tick();
      await open('partner_admin', 'partner', '/', { tickStatus: 403, tick: { ok: false, error: 'forbidden', msg: 'MK_REFUSED' } }); r.tick_refused = await tick();
      // the owner's Selection save names the rows it leaves unticked (off), never a 🆕 app: the Worker keeps a ticked one selected
      at('/t/alpha/'); await settle(); fresh({ me: me(W.me.owner), files: 'owner', cfgOk: true }); await run('loadMe()');
      run('DATA=' + JSON.stringify(D) + '; HUB.on=false; APPSEL={accounts:{' + JSON.stringify(acc) + ':{decided:true,selected:["a1"]}}}; APPSELOK=true; APPSELDIRTY={}; APPSELMINE={}; CFGST=null; CFGST_P=null;');
      run(`appPickToggle(${JSON.stringify(acc)},'a1')`);
      BODIES.length = 0; FETCHED.length = 0; await run('appPickSave()'); await settle();
      r.save_off = { bodies: BODIES.slice(), fetched: FETCHED.filter(u => u.indexOf('/api/config/save') >= 0) };
    } finally { at('/'); }
    return r; });
  // ── C-P9 (D17e): each Connect line names its Gmail (the Worker sends it: the owner host every line, a partner host its own) ──
  await step('cn_gmail', async () => {
    const L = cs => ({ ok: true, tenant: 'alpha', products: C.products, connections: cs, match: { apps: [], hints: [], partial: false }, reasons: C.reasons });
    const line = (id, o) => Object.assign({ id, owner_made: false, disconnected: false, needs_update: [],
      items: [{ product: 'admob', state: 'ok', error: null, text: 'Jud gaya ✅', due: false }] }, o);
    const at = '2026-12-04T00:00:00.000Z', r = {};
    await boot('partner_admin', {});
    r.partner = block('alpha', L([line('cn_p1', { gmail: 'gmail.1@example.test' }), line('cn_o1', { owner_made: true })]));
    r.none = block('alpha', L([line('cn_p2', { gmail: null })]));
    r.none_off = block('alpha', L([line('cn_p4', { gmail: null, disconnected: true })]));
    r.escaped = block('alpha', L([line('cn_p3', { gmail: '<i>x@example.test' })]));
    await boot('owner', {}, 'owner');
    r.owner = block('alpha', L([line('cn_p1', { gmail: 'gmail.1@example.test', consent_by: 'admin-a@example.test', consent_at: at }),
      line('cn_o1', { owner_made: true, gmail: 'gmail.2@example.test', consent_by: 'owner@example.test', consent_at: at })]));
    r.owner_none = block('alpha', L([line('cn_p2', { gmail: null, consent_by: 'admin-a@example.test', consent_at: at }),
      line('cn_o2', { owner_made: true, gmail: null, consent_by: 'owner@example.test', consent_at: at })]));
    return r; });
  await step('tpick_owner', async () => {
    const r = {};
    try {
      for (const [n, path] of [['root', '/'], ['beta', '/t/beta/']]) {
        at(path); fresh({ me: me(W.me.owner_bases), files: 'owner' }); r[n + '_same'] = (await loaded()) === W.full_canon; r[n] = tp(); r[n + '_replaced'] = ctx.location.replaced || null; }
      for (const [n, m] of [['partner', me(W.me.partner_all)], ['partner_bases', me(W.me.partner_bases)], ['legacy', me({ error: 'not_found' }, 404)], ['one_base', me(W.me.owner_one_base)]]) {
        at('/'); fresh({ me: m, files: n.startsWith('partner') ? 'partner' : 'owner' }); await loaded(); r[n] = tp(); }
    } finally { at('/'); }
    return r; });
  await step('tpick_staff', async () => {
    const r = {};
    try {
      for (const [n, persona, path] of [['staff_beta', 'staff_beta', '/'], ['staff_beta_on_t', 'staff_beta', '/t/beta/'], ['admin_beta_only', 'admin_beta_only', '/'],
          ['owner', 'owner_bases', '/'], ['staff_no_bases', 'owner_staff', '/'], ['staff_root', 'staff_root', '/']]) {
        at(path); fresh({ me: me(W.me[persona]), files: 'owner' });
        const e = await rejects('loadDashboardData()');
        r[n] = { replaced: ctx.location.replaced || null, rejected: e ? e.message : null, data: FETCHED.filter(u => u.indexOf('/api/me') < 0) };
        if (n === 'staff_beta') { FETCHED.length = 0; run('DATA=null'); await run('load()'); r[n].load = FETCHED.filter(u => u.indexOf('/api/me') < 0);
          FETCHED.length = 0; run('DATA={sentinel:1}'); await run('refreshData()'); r[n].refresh = FETCHED.filter(u => u.indexOf('/api/me') < 0); }
      }
    } finally { at('/'); }
    return r; });
  await step('t_page', async () => {      // a failing load: /t/beta/ never asks for the owner's /dashboard; on / it does (control)
    const r = {}, dash = () => FETCHED.filter(u => /\/dashboard($|\?)/.test(u));
    try {
      for (const [n, path] of [['beta', '/t/beta/'], ['root', '/']]) {
        at(path); fresh({ me: me(W.me.owner_bases), files: 'partner' });
        run('DATA=null'); await run('load()'); const boot = { dash: dash(), fetched: FETCHED.slice() };
        FETCHED.length = 0; run('DATA={sentinel:1}; LAST_BUILD=null;'); await run('refreshData()');
        r[n] = { boot, refresh: { dash: dash(), fetched: FETCHED.slice() } }; }
    } finally { at('/'); }
    return r; });
  await step('t_cfg', async () => {
    const r = {}, gh = () => FETCHED.filter(u => u.indexOf('api.github.com') >= 0), toast = () => (ELS.btoast ? ELS.btoast.textContent : '');
    const save = async (path, cfgOk) => { at(path); fresh({ me: me(W.me.owner_bases), files: 'owner', cfgOk }); await run('loadMe()');
      LS.set('gh_tok', 'fake-browser-token'); run('CFGST=null; CFGST_P=null;'); if (ELS.btoast) ELS.btoast.textContent = '';
      const ret = await run(`cfgSave('config/selected_apps.json',{v:1,ops:[{path:['accounts','pub-1111111111'],value:null}]})`);
      return { ret, fetched: FETCHED.filter(u => u.indexOf('/api/me') < 0), gh: gh(), toast: toast(), bodies: BODIES.slice() }; };
    try {
      r.beta_down = await save('/t/beta/', false); r.beta_up = await save('/t/beta/', true);
      r.root_up = await save('/', true); r.root_down = await save('/', false);
      r.direct = run('typeof ghCommitDirect');
      r.net = run('CFG_TXT.net');
      at('/t/beta/'); fresh({ me: me(W.me.owner_bases), files: 'owner', cfgOk: true }); await run('loadMe()'); run(RENDER_STUBS);
      run(`DATA.fx_month=${JSON.stringify({ v: 1, r: { '2026-10': 84.5 }, src: { '2026-10': 'manual' }, cfg: { sheet: {}, manual: { '2026-10': 90 } } })}`);
      run('CFGST=null'); await run("fxmSave('2026-10',1)");
      r.fx = { fetched: FETCHED.filter(u => u.indexOf('/api/me') < 0), gh: gh(), bodies: BODIES.slice() };
      run("delete FXOPS['2026-10']; FXOPV++;");
    } finally { at('/'); }
    return r; });
  // lvSend lives inside the CPX module (not exported): its real text is compiled here alone, so past its read-only guard it
  // would throw on the module's own LVBUSY / lvLock (a ReferenceError → a step error), never return false quietly
  const SRC = fs.readFileSync(scriptPath, 'utf8'), lvI = SRC.indexOf('async function lvSend('), lvJ = SRC.indexOf('\n', SRC.indexOf('return r.status===200; }', lvI));
  const lvSendReal = lvI >= 0 && lvJ > lvI ? run('(' + SRC.slice(lvI, lvJ) + ')') : null;
  // lvFetch too (CPX module, not exported): its real text alone, so the store URL it builds is the page's own
  const lfI = SRC.indexOf('async function lvFetch('), lfJ = SRC.indexOf('\n', SRC.indexOf('catch(e){ return {status:0,data:null}; } }', lfI));
  const lvFetchReal = lfI >= 0 && lfJ > lfI ? run('(' + SRC.slice(lfI, lfJ) + ')') : null;
  await step('t_store', async () => {     // a /t/<id>/ page writes its partner's own store (?t=<id>); / as before; read-only kept (D8, deploy skew)
    const r = {}, calls = async () => { FETCHED.length = 0; const o = {};
      o.rvGet = (await run(`rvApi('GET','day?d=2026-10-02',null)`)).status; o.rv = await run(`rvPost(null,'action',{a:1})`);
      o.any = (await run(`anyApi('POST','',{a:1})`)).status; o.anyDel = (await run(`anyApi('POST','/delete',{id:1})`)).status;
      o.lvGet = (await lvFetchReal('GET', '', null)).status; o.lvPost = (await lvFetchReal('POST', '/act', { a: 1 })).status;
      o.fetched = FETCHED.slice(); return o; };
    const ro = async () => { FETCHED.length = 0; const o = {};
      o.rv = await run(`rvPost(null,'action',{a:1})`); o.any = (await run(`anyApi('POST','',{a:1})`)).status; o.lv = await lvSendReal({ a: 1 });
      o.fetched = FETCHED.slice(); return o; };
    try {
      at('/t/beta/'); fresh({ me: me(W.me.owner_bases), files: 'owner' }); await run('loadMe()'); r.beta = await calls();
      at('/'); r.root = await calls();
      fresh({ me: me(W.me.partner_all), files: 'partner' }); await run('loadMe()'); r.partner = await ro();
      const skew = Object.assign({}, W.me.owner_bases); delete skew.stores;
      at('/t/beta/'); fresh({ me: me(skew), files: 'owner' }); await run('loadMe()'); r.skew = await ro(); r.skew_me = run('!!(ME&&ME.admin&&!ME.ro&&!("stores" in ME))');
    } finally { at('/'); }
    return r; });
  await step('t_appsel', async () => {
    const A = W.appsel.alpha_acc, B = W.appsel.beta_acc, r = {}, keys = pre => [...LS.keys()].filter(k => k.startsWith(pre)).sort(), accs = () => Object.keys(run('APPSEL').accounts || {}).sort();
    // a new page: its own globals (main's send-only-the-change marks too), the browser's storage kept
    const page = async (path, served) => { at(path); SC.appsel = served; run('APPSELDIRTY={}; APPSELMINE={}; loadAppSel()'); await settle(); };
    try {
      at('/'); fresh({ me: me(W.me.owner_bases), files: 'owner', cfgOk: true }); await run('loadMe()'); run(RENDER_STUBS);
      run(`DATA.apps_catalog=${JSON.stringify(W.appsel.catalog)}; CFGST=null; CFGST_P=null;`);
      await page('/', W.appsel.alpha);
      run(`appPickToggle(${JSON.stringify(A)},'a2')`); r.root_tick = keys('app_sel');
      await page('/t/beta/', W.appsel.beta); r.beta_accs = accs();
      run(`appPickToggle(${JSON.stringify(B)},'b2')`); r.beta_tick = keys('app_sel');
      BODIES.length = 0; FETCHED.length = 0; run('appPickSave()'); await settle();
      r.beta_save = { bodies: BODIES.slice(), fetched: FETCHED.filter(u => u.indexOf('/api/config/') >= 0) };
      await page('/', W.appsel.alpha); r.root_accs = accs(); r.root_pending = JSON.parse(LS.get('app_sel') || 'null');
      // navstate: the last view of one dashboard never opens on another (and its own still comes back)
      run('var __apps0=DATA.apps; DATA.apps=(DATA.apps||[]).concat([{name:"Alpha App"},{name:"Beta App"}])');   // both dashboards have their app (D22: a missing one restores as All apps)
      run('APP=""'); at('/t/beta/'); LS.clear(); run(`APP='Beta App'; _navSave(); APP='';`); r.nav_beta_keys = keys('nav');
      at('/'); run('_navRestore0()'); r.nav_root_app = run('APP');
      at('/t/beta/'); run('_navRestore0()'); r.nav_beta_app = run('APP');
      run('APP=""'); at('/'); LS.clear(); run(`APP='Alpha App'; _navSave(); APP='';`); r.nav_root_keys = keys('nav');
      at('/t/beta/'); run('_navRestore0()'); r.nav_beta_app2 = run('APP');
      at('/'); run('_navRestore0()'); r.nav_root_app2 = run('APP');
      at('/t/beta/'); LS.clear(); run(`APP='Gone App'; _navSave(); APP='';`); run('_navRestore0()'); r.nav_gone_app = run('APP');
      LS.clear(); run(`APP='Beta App'; _navSave(); APP='';`); run('_navRestore0()'); r.nav_kept_app = run('APP');
    } finally { at('/'); run('APP=""; if(typeof __apps0!=="undefined") DATA.apps=__apps0'); }
    return r; });
  // ── C-P7 (D17b): a saved account's copy on this device gives way once the served file holds the save — also when the
  //    Worker kept a 🆕 app ticked elsewhere (served = sent + what the file selects that the copy does not untick) ──
  await step('sel_merge', async () => {
    const A = W.appsel.alpha_acc, r = {}, sel = () => JSON.parse(run(`JSON.stringify((APPSEL.accounts[${JSON.stringify(A)}]||{}).selected||null)`));
    const cat = ids => ids.map(id => ({ account_id: A, app_id: id }));
    const page = async (selected, ids) => { SC.appsel = { accounts: { [A]: { decided: true, selected } } };
      run(`APPSELDIRTY={}; APPSELMINE={}; APPSELOFF={}; DATA.apps_catalog=${JSON.stringify(cat(ids))}; loadAppSel()`); await settle(); };
    try {
      at('/t/alpha/'); fresh({ me: me(W.me.owner), files: 'owner', cfgOk: true }); await run('loadMe()'); run(RENDER_STUBS); run('CFGST=null; CFGST_P=null;');
      await page(['a1', 'a2'], ['a1', 'a2']);
      run(`appPickToggle(${JSON.stringify(A)},'a2')`); BODIES.length = 0; await run('appPickSave()'); await settle();
      r.sent = BODIES.map(b => b.content.ops); r.stored = JSON.parse(LS.get('app_sel:alpha') || 'null');
      await page(['a1', 'a2'], ['a1', 'a2']); r.before_build = sel();                      // the build before the save: the copy stays
      await page(['aN', 'a1'], ['a1', 'a2', 'aN']); r.after_build = sel(); r.after_store = LS.get('app_sel:alpha') || null;   // + aN ticked elsewhere (any order)
      run(`appPickToggle(${JSON.stringify(A)},'a1')`);                                       // an unsaved edit, then a build with aM ticked
      await page(['a1', 'aN', 'aM'], ['a1', 'a2', 'aN', 'aM']); r.dirty = sel(); r.dirty_keys = run('Object.keys(APPSELDIRTY)');
      run(`appPickAll(${JSON.stringify(A)},false)`); r.all_off = JSON.parse(LS.get('app_sel:alpha') || 'null').off;
    } finally { at('/'); }
    return r; });

  // ── D20b design fixes: the owner list's root pill, the lock card's sentence, the Connect line label, a relative time, the badge,
  // the Settings texts of the owner / a partner company / a partner host, and the order + name of its save bar ──────────────
  await step('d20bfix', async () => {
    const r = {}, acc = W.appsel.alpha_acc, CNL = cs => ({ ok: true, tenant: 'alpha', products: C.products, connections: cs, match: { apps: [], hints: [], partial: false }, reasons: C.reasons });
    const ln = o => Object.assign({ id: 'cn_p1', owner_made: false, disconnected: false, needs_update: [], gmail: 'gmail.1@example.test',
      items: [{ product: 'admob', state: 'ok', error: null, text: 'Jud gaya ✅', due: false }] }, o);
    // 1: the root company has no Connect lines by design — no pill; a partner company keeps its "Not connected"
    await boot('owner_bases', {}, 'owner');
    run('CNS.by={alpha:' + JSON.stringify(CNL([])) + ',beta:' + JSON.stringify(CNL([])) + '}');
    r.root_pill = { root: run("cnSum('alpha')"), beta: run("cnSum('beta')") };
    run('CNS.by.beta=' + JSON.stringify(CNL([ln({})]))); r.beta_connected = run("cnSum('beta')");
    // 3: "by <who tapped Connect> · 4 Dec" (the Google account before it)
    run('DATA.today_date="2026-12-04"');
    r.consent = block('beta', CNL([ln({ consent_by: 'admin-a@example.test', consent_at: '2026-12-04T00:00:00.000Z' })]));
    // 7: hours and minutes under a day
    const rel = m => run('relTime(new Date(Date.now()-' + (m * 60000 + 5000) + ').toISOString())');
    r.rel = [30, 59, 60, 100, 120, 125, 23 * 60 + 59, 25 * 60, 49 * 60].map(rel);
    // 6: the sidebar badge hides at 0
    const bd = mk('span');
    run('DATA={alerts:{counts:{critical:0,warning:0}},range_alerts:[]}'); run('alBadge')(bd); r.badge0 = { hidden: bd.hidden, text: bd.textContent };
    run('DATA={alerts:{counts:{critical:2,warning:1}},range_alerts:[]}'); run('alBadge')(bd); r.badge3 = { hidden: bd.hidden, text: bd.textContent };
    // 2 + 4: the lock card's one sentence — a partner admin: only once its Connect list is in and has no line; a viewer: only when idle
    await boot('partner_admin', {});
    run('ME.locked=true; CNS.by={}'); const note = mk('span'); note.setAttribute('id', 'lock-note');
    r.admin_unknown = run('lockNoteTxt()');                                           // the list is not in yet
    run('CNS.by={alpha:' + JSON.stringify(CNL([ln({})])) + '}'); r.admin_has_line = run('lockNoteTxt()');   // a line, the run going on
    // D27c (C-U16): its run is over and AdMob gave no rows — an admin with a Connect line is not sent to the owner (it can check its Gmail below)
    run('ME.run=' + JSON.stringify({ lines: ['Run poora hua, par AdMob se koi data nahi mila.'], k: 'nodata' })); r.admin_nodata = run('lockNoteTxt()'); run('ME.run=undefined');
    run('CNS.by={alpha:' + JSON.stringify(CNL([])) + '}'); r.admin_no_line = run('lockNoteTxt()'); run('cnPaint()'); r.admin_el = note.textContent;
    await boot('partner_all', {});
    const runLines = l => { run('ME.run=' + JSON.stringify(l ? { lines: l } : {})); return run('lockNoteTxt()'); };
    r.viewer = { never: runLines(['Abhi tak koi run nahi chala.', 'Agla run: 15:30 IST (har ghante :30 IST pe)']), failed: runLines(['Pichhla run poora nahi hua.', 'x']),
      running: runLines(['Run chal raha hai — 15:01 IST se (16 min)', 'Step 2/30: Reading AdMob']), done: runLines(['Build ho gaya — dashboard publish ho raha hai.', 'x']), none: runLines(null) };
    runLines(['Run chal raha hai — 15:01 IST se (1 min)']); run('lockNote()'); r.viewer_el_running = note.textContent;   // the element follows the run
    runLines(['Abhi tak koi run nahi chala.']); run('lockNote()'); r.viewer_el_never = note.textContent;
    // D27 (C-U9): the run gate "connect" (no AdMob login yet): the viewer is sent to the owner; once a run goes on, nothing
    const gate = (k, l) => { run('ME.run=' + JSON.stringify({ lines: l, k })); return run('lockNoteTxt()'); };
    r.viewer_gate = { connect: gate('connect', ['AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega.']),
      running: gate('running', ['Run chal raha hai — 15:01 IST se (1 min)']) };
    // D27c (C-U16): its run is over and AdMob gave no rows (run.k "nodata"): the viewer is sent to the owner too
    r.viewer_nodata = gate('nodata', ['Run poora hua, par AdMob se koi data nahi mila.', 'Sahi Google account (AdMob wala) juda hai ye dekh lein.']);
    run('lockNote()'); r.viewer_el_nodata = note.textContent;
    // 5 + 8 + 9: Settings — undecided account, no (finance), the root-only line, the save bar under the accounts
    const D = { accounts: [{ account_id: acc, label: 'Main', token: 'ok', apps: [{}, {}], last_sync: '2026-12-04' }], apps_catalog: [{ account_id: acc, app_id: 'a1', app_name: 'Demo One', rev: 5 }],
      fx_month: { r: { '2026-07': 85.9 }, src: { '2026-07': 'auto' }, prov: '2026-07', fin_at: '2026-07-22T10:00:00Z', cfg: { manual: {} } } };
    const sett = async (persona, files, path) => { at(path); await settle(); fresh({ me: me(W.me[persona]), files }); await run('loadMe()');
      run('DATA=' + JSON.stringify(D) + '; HUB.on=false; APPSEL={accounts:{}};'); return run('renderSettings()').innerHTML; };
    try {
      r.s_owner_root = await sett('owner_bases', 'owner', '/'); r.s_owner_beta = await sett('owner_bases', 'owner', '/t/beta/');
      r.s_owner_all = await sett('owner_bases', 'owner', '/t/all/'); r.s_partner = await sett('partner_admin', 'partner', '/');
    } finally { at('/'); }
    return r; });

  // ── D27 (check C-U9): 🤝 Partners — each partner's users inside its row, its next-step pill in every state, the order inside it,
  // the OTP line only on trouble, Delete / Add / Edit per partner (a user's other companies kept), All companies' next step ──────────
  await step('pu_flow', async () => {
    const r = {}, T0 = ADMIN.tenants.tenants, U0 = ADMIN.users.users, AT = '2026-12-04T09:00:00.000Z', PUB = 'pub-' + '5'.repeat(10);
    const GC = 'AdMob abhi Connect nahi hua — Connect ke baad agle run (har ghante :30 IST pe) me pehla data banega.';
    const P = (id, o = {}) => Object.assign({ id, name: 'P ' + id, host: id + '.example.test', off: [], eff_off: [], accounts: [PUB], locked: true, why: 'no_build',
      access: { state: 'ok', at: AT } }, o);
    const G = (k, l) => ({ run: { lines: l || ['x'], k } });
    const open = { locked: false, why: undefined };
    ADMIN.tenants.tenants = [P('op', open), P('lk', { why: 'other_accounts', ...G('connect', [GC]) }), P('nu', G('connect', [GC])), P('nl', G('connect', [GC])), P('nc', G('connect', [GC])),
      P('na', G('account')), P('nr', G('root')), P('nw', G('wait')), P('ng', G('running')), P('nd', G('done')), P('nn', G('nodata', ['Run poora hua, par AdMob se koi data nahi mila.', 'y'])), P('nf', G('failed')),
      P('ox', { ...open, access: { state: 'error', made: true, msg: 'x' } }), P('oy', { ...open, access: { state: 'none' } }),
      P('constructor', G('connect', [GC]))];   // (a valid partner id that is also an Object.prototype key)
    ADMIN.users.users = [
      { email: 'two@example.test', role: 'staff', disabled: false, tenants: ['op', 'nc'], logins: { nc: AT } },   // a staff of two companies: in both rows
      { email: 'v-nl@example.test', role: 'partner_viewer', disabled: false, tenants: ['nl'], logins: {} },
      { email: 's-nl@example.test', role: 'staff', disabled: false, tenants: ['nl', 'op'], logins: { op: AT } },   // its login on another company: not nl's
      { email: 'lone@example.test', role: 'staff', disabled: false, tenants: [], logins: {} },
      { email: 'c@example.test', role: 'partner_viewer', disabled: false, tenants: ['constructor'], logins: {} }];
    const CL = (t, cs) => ({ ok: true, tenant: t, products: C.products, connections: cs, match: { apps: [], hints: [], partial: false }, reasons: C.reasons });
    const ln = { id: 'cn_p1', owner_made: false, disconnected: false, needs_update: [], gmail: 'gmail.1@example.test', items: [{ product: 'admob', state: 'ok', error: null, text: 'Jud gaya ✅', due: false }] };
    const lists = {}; for (const t of ['op', 'ox', 'oy', 'na', 'nr', 'nw', 'ng', 'nd', 'nn', 'nf']) lists[t] = CL(t, [ln]);
    const btn = attrs => ({ target: { closest: () => ({ hasAttribute: a => a in attrs, getAttribute: a => (a in attrs ? attrs[a] : null), disabled: false }) } });
    const block = (h, id) => { const o = h.indexOf('<details class="ac-row" data-ac-k="t:' + id + '"'); if (o < 0) return null;
      const n = h.indexOf('<details class="ac-row" data-ac-k="t:', o + 10), e = h.indexOf('<details class="ac-row ac-add" data-ac-k="tadd"', o); return h.slice(o, [n, e, h.length].filter(x => x > o).sort((a, b) => a - b)[0]); };
    const rowOf = (h, id) => { const b = block(h, id); if (b == null) return null; const sum = b.slice(0, b.indexOf('</summary>')), inner = b.slice(b.indexOf('</summary>'));
      const at = k => inner.indexOf(k);
      return { pills: [...sum.matchAll(/<span class="pill p-(\w)">([^<]*)<\/span>/g)].map(m => [m[1], m[2]]),
        users: [...inner.matchAll(/<div class="ac-urow"><span class="ac-nm">([^<]*)<\/span><span class="ac-sub">([^<]*)<\/span>/g)].map(m => [m[1], m[2]]),
        btns: [...inner.matchAll(/data-pu-(edit|del)="([^"]*)" data-t="([^"]*)"/g)].map(m => m[1] + ':' + m[2] + '@' + m[3]),
        empty: inner.includes('<div class="ac-urow faint">No users yet</div>'), form: inner.includes('data-ac-k="uf:' + id + '"') && inner.includes('data-pu-save="' + id + '"'),
        data: (inner.match(/class="ac-lbl">Data<\/div><div class="ac-line">(.*?)<\/div>/) || [])[1] || null,
        emailId: (inner.match(/<input type="email" id="([^"]*)" data-pu-uf="email" data-t="([^"]*)"/) || []).slice(1).join('|') || null,
        order: [at('class="ac-lbl">Users · '), at('<div data-cn-t="' + id + '"'), at('class="ac-lbl">Data</div>'), at('class="ac-lbl">AdMob accounts · '), at('class="ac-lbl">Sections · ')],
        otpLine: at('data-pu-acc="' + id + '"') >= 0 ? inner.slice(inner.lastIndexOf('<div class="ac-line', at('data-pu-acc="' + id + '"')), inner.indexOf('</div>', at('data-pu-acc="' + id + '"'))) : null,
        otpAfter: at('data-pu-acc=') < 0 || at('data-pu-acc=') > at('class="ac-lbl">Sections · ') }; };
    try {
      await boot('owner', { lists }, 'owner'); run('show("settings")'); for (let i = 0; i < 6; i++) await settle();   // (14 Connect lists, one after another)
      // the partner list came three hours ago (:10 past): its "wait" is the job's next run after that, not after the clock's now
      r.at = (Math.floor(Date.now() / 36e5) - 3) * 36e5 + 6e5; run('PU.at=' + r.at);
      const h = run('puInner()'); r.rows = {}; for (const t of ADMIN.tenants.tenants) r.rows[t.id] = rowOf(h, t.id);
      // the company the picker shows starts open — an id that is an Object.prototype key too
      at('/t/constructor/'); run('PU.seen={}; ACO.delete("t:constructor"); puInner()'); r.seenC = run('ACO.has("t:constructor")'); at('/');
      r.loginTxt = run('smpIst(' + JSON.stringify(AT) + ')');
      r.lone = h.includes('lone@example.test');
      const S = run('renderSettings()').innerHTML; r.tabs = [...S.matchAll(/id="aa-t-([a-z]+)"/g)].map(m => m[1]); r.usersCard = S.includes('👥 Users');
      // Edit (the partner's own form, the email fixed), Cancel, Save: the user's other companies kept
      ctx.confirm = m => { (r.confirms = r.confirms || []).push(m); return true; };
      await run('puClick')(btn({ 'data-pu-edit': 'two@example.test', 'data-t': 'op' }));
      const ed = block(puHtml, 'op'); r.edit = { sum: (ed.match(/data-ac-k="uf:op" open[^>]*><summary><span class="ac-sm">(.*?)<\/span><span class="ac-chev"/) || [])[1] || null,
        emailInput: /data-pu-uf="email" data-t="op"/.test(ed), role: (ed.match(/<option value="([a-z_]+)" selected>/) || [])[1] || null, cancel: ed.includes('data-pu-cancel="op"') };
      await run('puClick')(btn({ 'data-pu-cancel': 'op' })); r.cancelled = /data-ac-k="uf:op"[^>]*><summary><span class="ac-sm"><span class="ac-nm">＋ Add user<\/span>/.test(block(puHtml, 'op'));
      await run('puClick')(btn({ 'data-pu-edit': 'two@example.test', 'data-t': 'op' }));
      BODIES.length = 0; await run('puClick')(btn({ 'data-pu-save': 'op' })); await settle(); r.editSave = BODIES.slice();
      // the same in a partner whose id is an Object.prototype key
      await run('puClick')(btn({ 'data-pu-edit': 'c@example.test', 'data-t': 'constructor' }));
      r.editC = (block(puHtml, 'constructor').match(/data-ac-k="uf:constructor" open[^>]*><summary><span class="ac-sm">(.*?)<\/span><span class="ac-chev"/) || [])[1] || null;
      BODIES.length = 0; await run('puClick')(btn({ 'data-pu-save': 'constructor' })); await settle(); r.saveC = BODIES.slice();
      // typed into its form (puRead): the constructor partner's own form state — nothing lands on the global Object
      const inp = (f, v) => ({ value: v, getAttribute: a => (a === 'data-t' ? 'constructor' : a === 'data-pu-uf' ? f : null) });
      QSA['#pu-root [data-pu-uf]'] = [inp('email', 'typed@example.test'), inp('role', 'partner_admin')];
      BODIES.length = 0; await run('puClick')(btn({ 'data-pu-save': 'constructor' })); await settle(); delete QSA['#pu-root [data-pu-uf]'];
      r.typedC = { bodies: BODIES.slice(), leak: run('["email","role"].filter(k=>Object.prototype.hasOwnProperty.call(({}).constructor,k))') };   // the page's own Object (its literals'), not a global passed in
      // Add: a new email → this partner; an email that exists (typed in any case) → this partner added to its others
      run("PU.uf.nu={email:'new@example.test',role:'partner_viewer'}"); BODIES.length = 0; await run('puClick')(btn({ 'data-pu-save': 'nu' })); await settle(); r.addNew = BODIES.slice();
      run("PU.uf.nw={email:' Two@Example.TEST ',role:'staff'}"); BODIES.length = 0; await run('puClick')(btn({ 'data-pu-save': 'nw' })); await settle(); r.addOld = BODIES.slice();
      // a partner-role user of another company: the page says why (its companies named) and sends nothing (the Worker would 400)
      run("PU.uf.nu={email:'v-nl@example.test',role:'partner_viewer'}"); if (ELS.btoast) ELS.btoast.textContent = ''; BODIES.length = 0; FETCHED.length = 0;
      await run('puClick')(btn({ 'data-pu-save': 'nu' })); await settle();
      r.addPartnerRole = { posts: FETCHED.filter(u => u.startsWith('POST')), toast: ELS.btoast ? ELS.btoast.textContent : '' };
      // Delete in one partner: a user with other companies loses only this one; a user of this one company is deleted
      const del = async (em, t) => { FETCHED.length = 0; BODIES.length = 0; await run('puClick')(btn({ 'data-pu-del': em, 'data-t': t })); await settle();
        return { posts: FETCHED.filter(u => u.startsWith('POST')), bodies: BODIES.slice() }; };
      r.delRest = await del('two@example.test', 'nc'); r.delOnly = await del('v-nl@example.test', 'nl');
      ctx.confirm = m => { r.confirms.push(m); return false; }; r.delNo = await del('two@example.test', 'op');   // the confirm answered No: nothing sent
      // All companies: a company with no data yet names its next step (once both lists are in); open or unknown: nothing more
      r.step = { nu: run("puStepLine('nu')"), nc: run("puStepLine('nc')"), nf: run("puStepLine('nf')"), op: run("puStepLine('op')"), zz: run("puStepLine('zz')") };
      at('/t/all/'); run("ALL_LINES=[{red:false,t:'P nu: abhi data nahi bana',id:'nu'},{red:true,t:'other line'}]"); r.allHtml = run('allLinesHtml()');
      run('PU.u=null'); r.allNoUsers = run('allLinesHtml()');
    } finally { at('/'); ctx.confirm = () => false; ADMIN.tenants.tenants = T0; ADMIN.users.users = U0; }
    return r; });

  // ── D26b (C-U12): the owner's own Google Ads (MCC) card — above the tabs in every company view, never in a company's row; its Connect
  //    Google Ads only, on the root company; the root company's row without Google Ads and without the card's lines (nor their apps in
  //    its Match); a pill per state; no card on a partner host, nor without exactly one root company; a refused Connect's flash where
  //    it was clicked ──
  await step('cn_owner_card', async () => {
    const r = {}, wrap = (tid, o) => ({ target: { closest: sel => (sel === '[data-cn-t]'
      ? { getAttribute: a => (a === 'data-cn-t' ? tid : null), hasAttribute: a => !!o && a === 'data-cn-o' } : null) } });
    const view = async (persona, path, cn, lock) => { at(path); await settle(); fresh({ me: me(W.me[persona]), files: 'owner', cn }); run('ACO.delete("cn-own")');
      await run('loadMe()'); run('DATA={accounts:[],apps_catalog:[]}; HUB.on=false;'); if (lock) run('PU.lock=true');   // the owner's lock view (a company with no data yet)
      await run('puEnsure()'); await settle();
      if (lock) return { fetched: cnFetched() };
      return { fetched: cnFetched(), settings: run('renderSettings()').innerHTML, card: run('cnOwnCard()'), root: run("cnBlock('alpha')"),
        beta: run("cnBlock('beta')"), sum: run("cnOwnSum('alpha')"), pu: ELS['pu-root'].innerHTML }; };
    try {
      r.root = await view('owner_bases', '/', C.oc);
      r.beta = await view('owner_bases', '/t/beta/', C.oc);
      r.all = await view('owner_bases', '/t/all/', C.oc);
      r.none = await view('owner_bases', '/', C.oc_none);
      r.wait = await view('owner_bases', '/', C.oc_wait);
      r.noBases = await view('owner', '/', C.oc);
      r.twoRoots = await view('owner_two_roots', '/', C.oc);
      r.lock = await view('owner_bases', '/t/beta/', C.oc, true);
      at('/'); await boot('partner_admin', C.oc); await run('cnEnsure()'); run('show("settings")'); await settle();
      r.partner = { settings: run('renderSettings()').innerHTML, card: run('cnOwnCard()') };
      for (const [n, o] of [['fromCard', true], ['fromRow', false]]) {   // the click, the trip to Google, a refusal back
        await view('owner_bases', '/', C.oc);
        await run('cnClick')(wrap('alpha', o)); const kept = { t: SS.get('cn_t') || null, o: SS.get('cn_o') || null };
        ctx.location.search = '?cn_err=denied'; run('cnBoot()'); await settle(); ctx.location.search = '';
        r[n] = { kept, flash: run('CNS.flash'), left: [SS.has('cn_t'), SS.has('cn_o')], card: run("cnBlock('alpha',1)"), row: run("cnBlock('alpha')"), open: run("ACO.has('cn-own')") };
      }
    } finally { at('/'); ctx.location.search = ''; run('ACO.delete("cn-own")'); run('PU.lock=false'); }
    return r; });

  process.stdout.write(JSON.stringify({ errors, out }));
})().catch(e => { errors.push('MAIN ' + (e.stack || e.message)); process.stdout.write(JSON.stringify({ errors, out })); });
