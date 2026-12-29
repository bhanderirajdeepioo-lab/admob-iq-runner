// 🔎 Check now — the page side (module CK in frontend/index.html), run for real: the dashboard script in a node vm with stub browser
// globals, on the made-up index and app files tests/test_check_frontend.py writes. It reports raw HTML / values; the test reads them.
// Prints ONE JSON report.   usage: node check_frontend.js <script.js> <fixture.json>   (run with LC_ALL=en_US.UTF-8)
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, fxPath] = process.argv.slice(2), errors = [], CLICK = [], TOGGLE = [], NODES = {};
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
function mk(tag) {
  const el = { tagName: String(tag || 'div').toUpperCase(), dataset: {}, style: {}, className: '', _h: '', children: [], attrs: {}, nextElementSibling: null,
    classList: { add() {}, remove() {}, contains: () => false, toggle() {} }, setAttribute(k, v) { el.attrs[k] = String(v); }, getAttribute: k => (k in el.attrs ? el.attrs[k] : null),
    appendChild(c) { el.children.push(c); return c; }, append(...cs) { cs.forEach(c => el.children.push(c)); }, addEventListener() {}, removeEventListener() {}, querySelector: () => null,
    querySelectorAll: () => [], insertBefore() {}, replaceWith() {}, remove() {}, focus() {}, blur() {}, scrollIntoView() {}, closest: () => null, contains: () => false,
    getBoundingClientRect: () => ({ top: 0, bottom: 0, width: 0, height: 0 }) };
  Object.defineProperty(el, 'innerHTML', { get: () => el._h, set: v => { el._h = String(v); } });
  return el;
}
const document = new Proxy({ createElement: mk, body: mk('body'), head: mk('head'), documentElement: mk('html'), cookie: '', querySelector: () => null, querySelectorAll: () => [],
  getElementById: id => (/^ck-/.test(id) ? NODES[id] || null : mk('div')),
  addEventListener(t, f) { if (t === 'click') CLICK.push(f); if (t === 'toggle') TOGGLE.push(f); }, removeEventListener() {} }, { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const b = {}; return { getItem: k => (k in b ? b[k] : null), setItem: (k, v) => { b[k] = String(v); }, removeItem: k => { delete b[k]; } }; };
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  document, localStorage: store(), sessionStorage: store(), navigator: any, history: { length: 1, state: null, pushState() {}, replaceState() {}, go() {}, back() {} },
  location: { href: 'http://localhost/', search: '', hash: '', pathname: '/', origin: 'http://localhost', reload() {} },
  fetch: () => new Promise(() => {}), setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {}, matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: any, Response: any, Blob: any, AbortController: any,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean, RegExp,
  Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat, unescape, escape,
  encodeURIComponent, decodeURIComponent, performance: { now: () => 0 }, getComputedStyle: () => any, innerWidth: 1280,
  innerHeight: 900, scrollY: 0, scrollTo() {}, scrollBy() {}, alert() {}, confirm: () => false, prompt: () => null,
  IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
};
ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx), J = v => JSON.parse(run(`JSON.stringify(${v})`)), tick = async () => { for (let i = 0; i < 6; i++) await new Promise(r => setImmediate(r)); };
const FX = ctx.__FX = JSON.parse(fs.readFileSync(fxPath, 'utf8')), rep = {}, K = FX.keys;
const step = async (name, f) => { try { rep[name] = await f(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
// a page: the dashboard, who looks, ₹ / $; files and the server answer from here (NET = what was asked)
let FILES, POST; const NET = [];
ctx.__file = u => { NET.push(u); const f = FILES[u]; return f ? Promise.resolve(JSON.parse(JSON.stringify(f))) : Promise.reject(new Error('http 404')); };
ctx.__puApi = null;   // (the page's own, kept before the fake one takes its name)
ctx.__api = (m, p, b, base, ms) => { NET.push(m + ' ' + base + p + (b ? ' ' + JSON.stringify(b) : '')); if (b) ctx.__ms = ms; return Promise.resolve(m === 'GET' ? { status: 200, data: { marks: FX.marks } } : POST(b)); };
function page(o = {}) { FILES = Object.assign({}, FX.files, o.files || {}); POST = o.post || (b => ({ status: 200, data: { ok: true, marks: FX.marks.concat(b.ans === 'none' ? [] : [b]) } }));
  NET.length = 0; NODES['ck-rv'] = mk('div'); K.forEach(k => { NODES['ck-h-' + k] = mk('div'); NODES['ck-r-' + k] = mk('div'); });
  ctx.__toast = []; ctx.__rv = { querySelector: s => (s === '#ck-rv' ? NODES['ck-rv'] : null) };
  run(`DATA=JSON.parse(JSON.stringify(__FX.dash)); ME=${JSON.stringify(o.me === undefined ? { admin: true, admin_api: true, sections: [] } : o.me)}; window.__iqT=${JSON.stringify(o.base === undefined ? null : o.base)};
    window.__DEV_VIEW__=${!!o.dev}; CURVIEW=${o.inr ? "'INR'" : 'null'}; fetchGzJson=__file; __puApi=__puApi||puApi; puApi=__api; bToast=m=>{ __toast.push(m); }; RV.root=__rv; 1`); }
const click = async a => { const t = { getAttribute: k => (k in a ? a[k] : null) }; CLICK.filter(f => /data-ckopen/.test(f)).forEach(f => f({ target: { closest: () => t } })); await tick(); };
const rv = () => NODES['ck-rv']._h;
(async () => {
  const [A, B, C, D, F] = K;
  await step('who', async () => { const out = {};
    for (const [k, o] of Object.entries({ owner: {}, staff: { me: { admin: false, admin_api: false, sections: [] } }, company: { base: 'demo' }, all: { base: 'all' }, dev: { dev: true }, nobody: { me: null } })) {
      page(o); run('CK.review()'); await tick(); out[k] = { on: J('CK.on()'), btn: run(`CK.hub(__FX.dash.apps_catalog[0].app_name)`).length > 0, rv: rv().length > 0, net: NET.length }; }
    return out; });
  await step('wait', async () => { run('CK._.set(null,null)'); page(); run('CK.review()'); return rv(); });
  await step('list', async () => { page(); run('CK.review()'); await tick(); return { h: rv(), net: NET.slice() }; });
  await step('inr', async () => { page({ inr: true }); run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + A }); return NODES['ck-r-' + A]._h; });
  await step('open', async () => { page(); run('CK.review()'); await tick(); const out = {};
    await click({ 'data-ckopen': 'r:' + A });   // (still open from the step before: closed)
    out.shut = NODES['ck-r-' + A]._h;
    for (const k of K) { await click({ 'data-ckopen': 'r:' + k }); out[k] = NODES['ck-r-' + k]._h; await click({ 'data-ckopen': 'r:' + k }); }
    return out; });
  await step('hub', async () => { const nm = 'hubNameOf(' + JSON.stringify(A) + ')'; run('hubNameOf=k=>__FX.dash.apps_catalog[0].app_name; hubKeyOf=n=>__FX.keys[__FX.dash.apps_catalog.findIndex(a=>a.app_name===n)]||"none"; 1');
    page(); const shut = run(`CK.hub(${nm})`); await click({ 'data-ckopen': 'h:' + A }); const open = NODES['ck-h-' + A]._h, again = run(`CK.hub(${nm})`); await click({ 'data-ckopen': 'h:' + A });
    return { shut, open, again, other: run('CK.hub("Unknown app")') }; });
  await step('missing', async () => { run(`CK._.set(null,null,{'${D}':{}})`); page({ files: { ['check_' + D + '.json.gz']: null } }); run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + D }); const a = NODES['ck-r-' + D]._h;
    FILES['check_' + D + '.json.gz'] = FX.files['check_' + D + '.json.gz']; await click({ 'data-cktry': D }); const b = NODES['ck-r-' + D]._h; await click({ 'data-ckopen': 'r:' + D }); return { a, b }; });
  await step('noindex', async () => { run('CK._.set(null,null)'); page({ files: { 'check_index.json.gz': null } }); run('CK.review()'); await tick(); return rv(); });
  // the owner's answers: at once on the page, sent as they are, the same one again takes it back, a refusal puts all back
  await step('save', async () => { page(); run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + A }); const out = {}, see = () => ({ line: rv(), panel: NODES['ck-r-' + A]._h, post: NET.filter(x => /^POST/.test(x)) });
    await click({ 'data-ckans': `${A}|${FX.eid}|ours` }); out.ours = see(); await click({ 'data-ckans': `${A}|${FX.eid}|ours` }); out.undo = see();
    POST = () => ({ status: 500, data: null }); await click({ 'data-ckans': `${A}|stop:DE.JP|wrong` }); out.fail = Object.assign(see(), { toast: ctx.__toast.slice() });
    POST = b => ({ status: 200, data: { ok: true, marks: FX.marks.concat([b]) } }); await click({ 'data-ckans': `${A}|stop:DE.JP|wrong` }); out.wrong = see();
    await click({ 'data-ckopen': 'r:' + A }); return out; });
  await step('mixed', async () => { run(`CK._.set(null,null,{'${A}':{}})`); page(); const f = FILES['check_' + A + '.json.gz'] = JSON.parse(JSON.stringify(FX.files['check_' + A + '.json.gz'])); f.money.rows.forEach(r => { if (r.c === 'JP') r.hide = true; });
    const was = FX.marks; FX.marks = [{ app: A, line: 'stop:JP', ans: 'wrong', at: '2026-12-20T00:00:00Z' }]; run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + A }); const h = NODES['ck-r-' + A]._h;
    await click({ 'data-ckopen': 'r:' + A }); FX.marks = was; run(`CK._.set(null,null,{'${A}':{}})`); return h; });
  // two answers tapped one right after the other: both show at once, the second is sent when the first is saved; a refused one goes back alone
  await step('two', async () => { run('CK._.set(null,null)'); page(); run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + A }); const out = {}, hold = []; let srv = [];
    const see = () => ({ line: rv(), post: NET.filter(x => /^POST/.test(x)).length, toast: ctx.__toast.length, saving: NODES['ck-r-' + A]._h.split('Saving…').length - 1, saved: NODES['ck-r-' + A]._h.split('Saved: ').length - 1 });
    POST = b => new Promise(ok => hold.push(bad => { if (!bad) srv = srv.filter(m => m.line !== b.line).concat(b.ans === 'none' ? [] : [b]); ok(bad ? { status: 503, data: null } : { status: 200, data: { ok: true, marks: srv } }); }));
    click({ 'data-ckans': `${A}|${FX.eid}|ours` }); await click({ 'data-ckans': `${A}|stop:DE.JP|wrong` }); out.sent = see();
    hold.shift()(); await tick(); out.next = see(); hold.shift()(); await tick(); out.both = Object.assign(see(), { srv });
    click({ 'data-ckans': `${A}|${FX.eid}|ours` }); await click({ 'data-ckans': `${A}|stop:DE.JP|wrong` }); hold.shift()(true); await tick(); hold.shift()(); await tick(); out.refused = Object.assign(see(), { srv });
    await click({ 'data-ckopen': 'r:' + A }); run('CK._.set(null,null)'); return out; });
  // the page's own request: given up after its limit and cancelled (it can never arrive after a later answer), without a limit it waits
  await step('limit', async () => { const see = {}, was = ctx.fetch; let late; const hung = new Promise(r => { late = setTimeout(r, 3000, 'hung'); }); ctx.AbortSignal = AbortSignal;
    ctx.fetch = (u, o) => new Promise((ok, no) => { see.sig = !!o.signal; if (o.signal) o.signal.addEventListener('abort', () => { see.cancelled = true; no(o.signal.reason); }); });
    see.r = await Promise.race([run(`__puApi('POST','checks/mark',{a:1},'/api/',20)`), hung]); see.with = see.sig; run(`__puApi('GET','x')`); see.without = see.sig; ctx.fetch = was; clearTimeout(late); see.ms = ctx.__ms; return see; });
  await step('allof', async () => { run(`CK._.set(null,null,{'${A}':{}})`); page(); const f = FILES['check_' + A + '.json.gz'] = JSON.parse(JSON.stringify(FX.files['check_' + A + '.json.gz'])); f.money.rows.forEach(r => { r.a = 'stop'; r.hide = true; });
    const was = FX.marks; FX.marks = [{ app: A, line: 'half:*', ans: 'ours', at: '2026-12-20T00:00:00Z' }, { app: A, line: 'stop:*', ans: 'ours', at: '2026-12-20T00:00:00Z' }]; run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + A });
    const h = NODES['ck-r-' + A]._h; await click({ 'data-ckopen': 'r:' + A }); FX.marks = was; run(`CK._.set(null,null,{'${A}':{}})`); return h; });
  await step('trial', async () => { page(); run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + C }); const out = {}, see = () => ({ line: rv(), panel: NODES['ck-r-' + C]._h });
    await click({ 'data-ckans': `${C}|trial:45|t30` }); out.more = see(); POST = b => ({ status: 200, data: { ok: true, marks: FX.marks.concat([{ app: C, line: 'trial:45', ans: 't30' }, b]) } });
    await click({ 'data-ckans': `${C}|trial:75|tend` }); out.end = see(); await click({ 'data-ckopen': 'r:' + C }); out.shut = rv(); return out; });
  await step('words', async () => { page(); const out = {};
    for (const [n, b] of Object.entries(FX.extra)) { ctx.__b = { [A]: { raw: b } }; ctx.__m = FX.marked[n] || []; run('CK._.set(__FX.files["check_index.json.gz"],__m,__b)'); out[n] = { line: run(`CK._.line({p:__b['${A}'].raw.p,st:__b['${A}'].raw.st,mon:__b['${A}'].raw.money.st,n:16,nd:0},'${A}').h`), panel: run(`CK._.panel('${A}')`) }; }
    run(`CK._.set(null,null,{'${A}':{}})`); return out; });
  // new data: the lines and an open answer are read again, once
  await step('fresh', async () => { page(); run('CK.review()'); await tick(); await click({ 'data-ckopen': 'r:' + B }); NET.length = 0; run('CK.review(); CK.review()'); await tick(); const same = NET.slice();
    run('DATA=JSON.parse(JSON.stringify(DATA)); 1'); run('CK.review(); CK.review()'); await tick(); return { same, net: NET.slice() }; });
  // every full build checks anew: the page says when that was (the numbers come more often than that)
  await step('when', async () => { run(`CK._.set(null,null,{'${B}':{}})`); page(); run(`DATA.full_at='2026-12-28T04:42:00Z'; DATA.generated_at='2026-12-28T06:00:00Z'; CK.review()`); await tick();   // (B is still open from the step before)
    return { list: rv(), app: NODES['ck-r-' + B]._h }; });
  console.log(JSON.stringify({ rep, errors }));
})();
