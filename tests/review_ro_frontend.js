// LP20 (B) — the Daily Review page on a PARTNER host (a read-only viewer, /api/me ro:true + a tenant) whose review API
// answers 404 (owner-only there): the cards only — no failure banner, no review-state widgets, one neutral line — while
// every other answer keeps today's behaviour. Runs the REAL dashboard script (frontend/index.html's largest <script>) in
// a node vm with a tiny DOM that keeps the id'd elements of every innerHTML as a tree (hidden ones drop out of the
// rendered text), a mock fetch (review/index.json, /api/review/*, /api/marks) and the synthetic card + Studio files of
// tests/test_review_ro_frontend.py. Prints ONE JSON report; the Python test asserts on it.
//   usage: node review_ro_frontend.js <script.js> <fixture.json>
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, fixturePath] = process.argv.slice(2);
const SRC = fs.readFileSync(scriptPath, 'utf8');
const FX = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
const VOID = new Set(['input', 'br', 'img', 'hr', 'meta', 'link', 'source', 'wbr', 'col', 'area']);

function world() {
  const errors = [], REG = new Map(), FOC = [], DL = {};
  const cls = () => { const s = new Set(); return { add: (...a) => a.forEach(x => s.add(x)), remove: (...a) => a.forEach(x => s.delete(x)),
    toggle: (x, f) => { const on = f === undefined ? !s.has(x) : !!f; on ? s.add(x) : s.delete(x); return on; }, contains: x => s.has(x) }; };
  let BODY = null;
  class El {
    constructor(tag) { this.tagName = String(tag || 'div').toUpperCase(); this._id = ''; this.children = []; this.parentNode = null; this._html = '';
      this.rng = new Map(); this.attrs = {}; this.classList = cls(); this.style = { setProperty() {}, getPropertyValue: () => '' }; this.dataset = {};
      this.hidden = false; this.open = false; this.value = ''; this.disabled = false; this.tabIndex = 0; this.className = ''; this.scrollTop = 0; }
    get id() { return this._id; } set id(v) { this._id = String(v); if (v) REG.set(this._id, this); }
    get innerHTML() { return this._html; }
    set innerHTML(v) { this._html = String(v); this.children.forEach(c => { c.parentNode = null; }); this.children = []; this.rng = new Map(); this._parse(); }
    get textContent() { return this._html.replace(/<[^>]*>/g, ''); } set textContent(v) { this.innerHTML = String(v).replace(/</g, '&lt;'); }
    _parse() { // the id'd elements of the markup become a tree; each keeps where its inner markup sits in its holder's string
      const st = [], abs = new Map(), re = /<(\/?)([a-zA-Z][\w-]*)([^>]*?)(\/?)>/g; let m;
      while ((m = re.exec(this._html))) {
        const tag = m[2].toLowerCase();
        if (m[1]) { for (let i = st.length - 1; i >= 0; i--) if (st[i].tag === tag) { const x = st.splice(i)[0]; if (x.el) abs.set(x.el, [x.start, m.index]); break; } continue; }
        const idm = /\sid="([^"]*)"/.exec(m[3]); let el = null;
        if (idm) { el = new El(tag); el.id = idm[1]; el.hidden = /\shidden(\s|=|$)/.test(m[3]); const h = (st.slice().reverse().find(x => x.el) || {}).el || this; h.children.push(el); el.parentNode = h; }
        if (VOID.has(tag) || m[4]) continue;
        st.push({ tag, el, start: re.lastIndex });
      }
      // each element's inner markup, and where it sits inside its holder's inner markup
      for (const [el, [a, b]] of abs) { el._html = this._html.slice(a, b); const h = el.parentNode, o = h === this ? 0 : (abs.get(h) || [0])[0]; h.rng.set(el, [a - o, b - o]); } }
    appendChild(c) { if (c.parentNode) c.parentNode.removeChild(c); this.children.push(c); c.parentNode = this; return c; }
    insertBefore(c, ref) { if (c.parentNode) c.parentNode.removeChild(c); const i = ref ? this.children.indexOf(ref) : -1; if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); c.parentNode = this; return c; }
    removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); if (this.rng.has(c)) this.rng.set(c, [...this.rng.get(c), 'gone']); c.parentNode = null; return c; }
    remove() { if (this.parentNode) this.parentNode.removeChild(this); }
    replaceWith(n) { const p = this.parentNode; if (!p) return; p.insertBefore(n, this); p.removeChild(this); }
    get firstChild() { return this.children[0] || null; } get firstElementChild() { return this.children[0] || null; } get lastChild() { return this.children[this.children.length - 1] || null; }
    get isConnected() { let p = this; while (p) { if (p === BODY) return true; p = p.parentNode; } return false; }
    contains(x) { while (x) { if (x === this) return true; x = x.parentNode; } return false; }
    querySelector(sel) { if (!/^#[\w-]+$/.test(sel)) return null; const e = REG.get(sel.slice(1)); return e && e !== this && this.contains(e) ? e : null; }
    querySelectorAll() { return []; }
    setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'id') this.id = v; } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
    removeAttribute(k) { delete this.attrs[k]; } hasAttribute(k) { return k in this.attrs; }
    addEventListener(k, f) { ((this._ls = this._ls || {})[k] = this._ls[k] || []).push(f); } removeEventListener() {} focus() { FOC.push(this._id); } blur() {} scrollIntoView() {} closest() { return null; }
    getBoundingClientRect() { return { left: 0, top: 0, width: 100, height: 20, right: 100, bottom: 20 }; } get offsetParent() { return {}; } get offsetHeight() { return 0; }
  }
  // what a reader sees: the element's markup with every id'd child put back as it is NOW (a hidden one → nothing)
  function show(el) {
    if (el.hidden) return '';
    let h = el._html; const placed = new Set();
    const R = [...el.rng.entries()].sort((a, b) => b[1][0] - a[1][0]);
    for (const [c, r] of R) { placed.add(c); const live = r[2] !== 'gone' && c.parentNode === el; h = h.slice(0, r[0]) + (live ? show(c) : '') + h.slice(r[1]); }
    for (const c of el.children) if (!placed.has(c)) h += show(c);
    return h;
  }
  BODY = new El('body');
  const document = new Proxy({
    body: BODY, head: new El('head'), documentElement: new El('html'), activeElement: null, visibilityState: 'visible',
    getElementById: id => { const e = REG.get(String(id)); return e || (/^r[sv]-/.test(String(id)) ? null : any); },   // (the rest of the dashboard: a stand-in)
    createElement: t => new El(t), querySelector: () => null, querySelectorAll: () => [], removeEventListener() {},
    addEventListener: (k, f) => { (DL[k] = DL[k] || []).push(f); },   // kept: the Studio's keys are pressed below
  }, { get: (t, k) => (k in t ? t[k] : any) });
  const store = () => { const m = {}; return { getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; } }; };
  const ctx = {
    console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
    window: any, document, localStorage: store(), sessionStorage: store(), navigator: any,
    location: { href: 'https://alpha.example.test/', search: '', hash: '', pathname: '/', origin: 'https://alpha.example.test', reload() {} },
    history: { replaceState() {}, pushState() {}, go() {}, back() {}, state: null },
    setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0, cancelAnimationFrame() {},
    matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }), addEventListener() {}, removeEventListener() {},
    DecompressionStream: any, Response: any, Blob: any, AbortController: undefined, URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math,
    JSON, Promise, Array, Object, Number, String, Boolean, RegExp, Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite,
    parseInt, parseFloat, encodeURIComponent, decodeURIComponent, performance: { now: () => 0 }, getComputedStyle: () => any, innerWidth: 1280,
    innerHeight: 900, scrollY: 0, scrollTo() {}, alert() {}, confirm: () => false, prompt: () => null, IntersectionObserver: any, ResizeObserver: any,
    MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
  };
  ctx.globalThis = ctx; ctx.self = ctx;
  return { ctx, errors, show, REG, BODY, FOC, DL };
}

// one page load: `me` is the dashboard's /api/me, `api` how /api/review/* and /api/marks answer
//   '404' (owner-only), '503', 'net' (no answer), '401', '200' (the Worker's answer for a teammate)
// opt.gate: a promise every /api/review/* answer waits for (a request still in flight); M.api may change later
function page(me, api, studio, hold, opt) {
  const W = world(), { ctx } = W, REQ = [], M = { api }, gate = (opt && opt.gate) || null;
  const ans = (status, j) => ({ type: 'basic', status, ok: status >= 200 && status < 300, json: async () => j });
  ctx.fetch = async (url) => {
    const u = String(url);
    if (u.startsWith('review/index.json')) return ans(200, M.index ? M.index : studio ? FX.index : Object.assign({}, FX.index, { studio: undefined }));   // (with the past day: its own day doc, no Studio file)
    if (!u.startsWith('/api/review/') && !u.startsWith('/api/marks')) return new Promise(() => {});
    REQ.push(u.split('?')[0]);
    if (gate) await gate;
    const api = M.api;
    if (api === 'net') throw new TypeError('Failed to fetch');
    if (api === '404') return ans(404, { error: 'not_found', msg: 'Nahi mila' });
    if (api === '503') return ans(503, { error: 'temporarily_unavailable', msg: 'Server me dikkat' });
    if (api === '401') return ans(401, { error: 'unauthorized', msg: 'Login zaroori', login: true });
    const p = u.slice('/api/review/'.length).split('?')[0];
    if (u.startsWith('/api/marks')) return ans(200, { marks: [], compares: [], me: 'team@example.test', admin: false });
    if (p === 'me') return ans(200, FX.me);
    if (p === 'day') return ans(200, Object.assign({}, FX.state, { writable: false }));
    if (p === 'calendar') return ans(200, { days: {} });
    return ans(404, { error: 'not_found', msg: 'Nahi mila' });
  };
  vm.createContext(ctx);
  try { vm.runInContext(SRC, ctx, { filename: 'index.js' }); } catch (e) { W.errors.push('TOPLEVEL ' + e.message); }
  const run = code => vm.runInContext(code, ctx);
  ctx.__FX = FX; ctx.__ME = me; ctx.__HOLD = !!hold;
  run(`ME=__ME; DATA={currency:'USD',usd_inr:__FX.day.fx||88,app_icons:{},apps:[],apps_catalog:__FX.day.apps.map(a=>({app_id:a.app_id,app_name:a.dname,selected:true}))}; CURVIEW='USD';
    fetchGzJson=async u=>{ u=String(u); if(u.indexOf('review/days/'+__FX.pday.day+'.')===0) return JSON.parse(JSON.stringify(__FX.pday)); if(u.indexOf('review/days/')===0) return JSON.parse(JSON.stringify(__FX.day)); if(u.indexOf('review/studio/')===0) return __HOLD?new Promise(()=>{}):JSON.parse(JSON.stringify(__FX.studio)); throw new Error('not found'); };
    document.body.appendChild(renderReview());`);
  return { W, run, REQ, M };
}
const tick = async (n) => { for (let i = 0; i < (n || 30); i++) await new Promise(r => setImmediate(r)); };
// a tab-bar key on `el`'s keydown listeners (the page's own handlers), from a tab whose attributes are `a`: [view after, last focused id]
const key = (W, el, k, a, view) => { a = Object.assign({ role: 'tab' }, a); const t = { getAttribute: x => (x in a ? a[x] : null), hasAttribute: x => x in a, closest: () => null };
  ((el && el._ls && el._ls.keydown) || []).forEach(f => f({ key: k, target: t, preventDefault() {}, stopPropagation() {} })); return [view(), W.FOC[W.FOC.length - 1] || null]; };
// a click on the page's own listeners (`ls`): ev.target.closest(sel) finds `hit[sel]` (a stand-in with those attributes);
// '#rs-root,#rs-layer' → the Studio root, 'button' → hit.button
const click = (W, ls, hit) => { const el = a => a && Object.assign({ getAttribute: x => (x in a.at ? a.at[x] : null), hasAttribute: x => x in a.at, classList: { contains: () => false }, parentNode: a.parent || null }, a);
  const t = { closest: q => (q === '#rs-root,#rs-layer' ? W.REG.get('rs-root') : el(hit[q]) || null), getAttribute: () => null, hasAttribute: () => false };
  (ls || []).forEach(f => { try { f({ target: t, preventDefault() {}, stopPropagation() {} }); } catch (e) { W.errors.push('click: ' + e.message); } }); };
const strip = h => String(h).replace(/<style[\s\S]*?<\/style>/g, '').replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ');

async function oldViews(me, api) {
  const { W, run, REQ } = page(me, api, false), $ = id => W.REG.get(id);
  run('rvEnsure()');   // (the tab's own entry: one load at a time)
  await tick();
  const vis = () => W.show(run('RV.root'));
  const o = { meErr: run('RV.meErr'), off: run('rvOff()') };
  o.today = vis(); o.bans = $('rv-bans').innerHTML;
  o.prog = { hidden: $('rv-prog').hidden, txt: $('rv-pt').textContent };
  o.tabs = { today: $('rv-tc-today').textContent, sum: $('rv-tc-sum').textContent, sumHidden: $('rv-tb-sum').hidden, view: run('RV.view') };
  o.bulk = ['ok', 'small'].map(g => { const b = $('rv-all-' + g); return b ? { hidden: b.hidden, txt: b.textContent } : null; });
  o.sum = $('rv-v-sum').innerHTML;
  // the Summary sub-tab asked for (its link / #review/summary): off → stays on today
  run('rvSwitch("sum",false)'); o.sumSwitch = { view: run('RV.view'), panelHidden: $('rv-v-sum').hidden, hash: run('rvHashFor()') };
  // the History sub-tab: the calendar + the open day's cards
  run('rvSwitch("hist",false)'); await tick();
  o.hist = W.show($('rv-v-hist')); o.histVis = vis();
  // no loop: later opens of the tab (past the 60 s wait), the poll, the badge, every queued timer — nothing asks again
  const n0 = REQ.length;
  run('RV.idxAt=Date.now()-120000'); run('rvEnsure()'); await tick(); run('RV.idxAt=Date.now()-120000'); run('rvEnsure()'); await tick();
  run('rvPoll()'); run('rvBadge()'); await tick();
  o.req = { first: REQ.slice(0, n0), later: REQ.slice(n0) };
  // the tab keys step through the tabs that are drawn (off: Today ↔ History)
  const rk = (from, k) => { run(`rvSwitch(${JSON.stringify(from)},false)`); return key(W, run('RV.root'), k, { 'data-rvtab': from }, () => run('RV.view')); };
  o.keys = { right: rk('today', 'ArrowRight'), left: rk('hist', 'ArrowLeft'), end: rk('today', 'End'), home: rk('hist', 'Home') };
  o.errors = W.errors; return o;
}

async function studioViews(me, api) {
  const { W, run, REQ } = page(me, api, true), $ = id => W.REG.get(id);
  run('rvEnsure()'); await tick(40);
  const o = { on: run('RVS.on()'), ready: run('RVS.ready()'), meErr: run('RV.meErr') };
  const shot = () => strip(W.show($('rv-bans'))) + ' ‖ ' + W.show($('rs-root'));
  o.today = shot();
  o.tip = run('RVS._.TIPS.app(RVS._.A[0].key)');   // an app's tooltip (the map's App column, the Biggest-change rows)
  run(`RVS._.ST.mode='table'; RVS._.render()`); o.table = W.show($('rs-root')); run(`RVS._.ST.mode='cards'; RVS._.render()`);
  run(`RVS._.openDrawer(RVS._.A[0].key)`); o.drawer = W.show($('rs-drawer'));
  // the review keys on the open full card (r ✅ · i 🚩 · n 📝): the page's own document keydown listeners; what a key did
  // shows as a toast (read-only: the reason) — off: nothing at all
  run(`document.body.setAttribute('data-screen','review')`);
  const press = k => { const t = $('rv-toast'); if (t) t.textContent = ''; run('RV.toastHold=0');
    const ev = { key: k, target: W.BODY, preventDefault() {}, stopPropagation() {} };
    (W.DL.keydown || []).forEach(f => { try { f(ev); } catch (e) { W.errors.push('key ' + k + ': ' + e.message); } });
    return { toast: t ? t.textContent : null, drawer: run('RVS._.ST.drawer'), panel: !!run('RVS._.PNL') }; };
  o.rin = ['r', 'i', 'n'].map(press);
  $('rs-help-b').innerHTML = '';   // (the layer may be built before the 404 is known: the rows are drawn on every open)
  o.help = (press('?'), $('rs-help-b').innerHTML); o.helpOpen = run('RVS._.ST.help'); press('?');
  run('RVS._.closeDrawer(true)');
  o.root = W.show(run('RV.root'));   // the whole Review tab: the bans, the Studio and the "🗂 Old views" fold (caption + the older views)
  run(`RVS._.setView('sum')`); o.sum = { view: run('RVS.view()'), html: W.show($('rs-root')) };
  run(`RVS._.setView('hist')`); await tick(); o.hist = W.show($('rs-root'));
  // a PAST review day (its own day doc): History, tap that day, tap an app → its frozen full card
  const pd = FX.pday.day, k0 = run('RVS._.A[0].key');
  click(W, W.DL.click, { '[data-rsday]': { at: { 'data-rsday': pd } } }); await tick(40);
  o.pastDay = W.show($('rs-root'));
  click(W, W.DL.click, { '[data-rshapp]': { at: { 'data-rshapp': k0 } } }); await tick(20);
  o.pastCard = { drawer: W.show($('rs-drawer')), dday: run('RVS._.ST.dday'), key: run('RVS._.ST.drawer') === k0 };
  run('RVS._.closeDrawer(true)'); run(`RV.histDay=null`);
  const sk = (from, k) => { run(`RVS._.setView(${JSON.stringify(from)})`); return key(W, $('rs-root'), k, { 'data-rsv': from }, () => run('RVS.view()')); };
  o.keys = { right: sk('today', 'ArrowRight'), left: sk('hist', 'ArrowLeft'), end: sk('today', 'End'), home: sk('hist', 'Home') };
  o.req = REQ.slice(); o.errors = W.errors; return o;
}

// the Review tab while the Studio file is still loading (it never arrives): the "🗂 Old views" fold is already built
async function studioLoading(me, api) {
  const { W, run } = page(me, api, true, true);
  run('rvEnsure()'); await tick(40);
  return { on: run('RVS.on()'), ready: run('RVS.ready()'), root: W.show(run('RV.root')), errors: W.errors };
}

// LP24: the Studio page whose review API first fails (`first`: 'net' / '503'), then answers 404 on the page's own
// "Try again" (its button's click handler on the Review root): the Old views caption is refreshed by the next render
async function retryTo404(me, first) {
  const { W, run, M } = page(me, first, true), $ = id => W.REG.get(id);
  run('rvEnsure()'); await tick(40);
  const o = { before: { meErr: run('RV.meErr'), oh: $('rs-oh').textContent, retry: (W.show($('rv-bans')).match(/data-rvcmd="retry"/g) || []).length } };
  M.api = '404';
  const root = run('RV.root');
  click(W, root._ls.click, { button: { at: { 'data-rvcmd': 'retry' }, parent: root } }); await tick(40);
  o.after = { meErr: run('RV.meErr'), off: run('rvOff()'), oh: $('rs-oh').textContent, bans: W.show($('rv-bans')), root: W.show(root) };   // (the bans: their own element, as studioViews)
  o.errors = W.errors; return o;
}

// LP24: the app page's Review history opened BEFORE the Review tab loaded, /api/review/me still in flight: the real
// hubRvShow() paints the screen (in flight), then repaints when rvEnsure() resolves (after the answer)
async function hubInFlight(me, api) {
  let open; const gate = new Promise(r => { open = r; });
  const { W, run } = page(me, api, false, false, { gate });
  const scr = W.ctx.document.createElement('section'); W.ctx.document.querySelector = q => (q === '.screen[data-screen=hubrv]' ? scr : null);
  run(`(()=>{ const d=__FX.day.day; HUB.rv.idx=__FX.index; HUB.rv.idxAt=Date.now(); HUB.rv.files[d]=__FX.studio; HUB.rv.want=5; APP=__FX.day.apps[0].dname; })()`);
  run('hubRvShow()'); await tick();
  const o = { flight: scr.innerHTML, loading: !!run('RV.loading') };
  open(); await tick(40);
  o.after = scr.innerHTML; o.answered = run('!!RV.me||!!RV.meErr'); o.errors = W.errors; return o;
}

// the clock the page reads (new Date() / Date.now()) pinned to `iso` until the returned undo is called
const pin = (W, iso) => { const R = Date, t = R.parse(iso); W.ctx.Date = class extends R { constructor(...a) { a.length ? super(...a) : super(t); } static now() { return t; } }; return () => { W.ctx.Date = R; }; };
const dayAdd = (d, n) => new Date(Date.parse(d + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10);

// the Review tab's index banners on a pinned clock: the open day's morning, the day's cards still to come
// (pending_today), a failed build (retry), two days with no new cards, and a newer open day seen by the page's own poll
async function banners(me, api) {
  const { W, run, M } = page(me, api, false), $ = id => W.REG.get(id), d = FX.index.open_day;
  run('rvEnsure()'); await tick();
  const at = (idx, iso) => { const undo = pin(W, iso); try { run('RV.idx=' + JSON.stringify(idx)); run('rvBanners()'); return W.show($('rv-bans')); } finally { undo(); } };
  const noon = dayAdd(d, 1) + 'T05:30:00.000Z', base = Object.assign({}, FX.index, { retry: false, pending_today: false });
  const o = { meErr: run('RV.meErr'), plain: at(base, noon),
    pending: at(Object.assign({}, base, { pending_today: true, today_ist: dayAdd(d, 1), ready_ist: '09:00' }), noon),
    retry: at(Object.assign({}, base, { retry: true }), noon), late: at(base, dayAdd(d, 2) + 'T05:30:00.000Z') };
  run('RV.idx=' + JSON.stringify(base));
  M.index = Object.assign({}, base, { open_day: dayAdd(d, 1) });
  const undo = pin(W, noon); try { run('rvPollIndex()'); await tick(); o.newday = W.show($('rv-bans')); } finally { undo(); }
  o.errors = W.errors; return o;
}

// the old Review shell while the first /api/review/me answer is in flight, then after it: the Summary sub-tab and the
// tab keys (Today → the next tab drawn)
async function shellInFlight(me, api) {
  let open; const gate = new Promise(r => { open = r; });
  const { W, run } = page(me, api, false, false, { gate }), $ = id => W.REG.get(id);
  run('rvEnsure()'); await tick();
  const snap = () => ({ sumHidden: $('rv-tb-sum').hidden, view: run('RV.view'), root: W.show(run('RV.root')),
    right: (run('rvSwitch("today",false)'), key(W, run('RV.root'), 'ArrowRight', { 'data-rvtab': 'today' }, () => run('RV.view'))[0]) });
  const o = { flight: snap(), answered0: run('!!RV.me||!!RV.meErr') };
  run('rvSwitch("today",false)'); open(); await tick(40);
  o.after = snap(); o.answered = run('!!RV.me||!!RV.meErr'); o.errors = W.errors; return o;
}

// the app page's review history card (the hub) and the 📌 saved dates / 📅 saved compares row
async function extras(me, api) {
  const { W, run, REQ } = page(me, api, false);
  run('rvEnsure()'); await tick();
  const o = {};
  o.hub = run(`(()=>{ const d=__FX.day.day; HUB.rv.idx=__FX.index; HUB.rv.files[d]=__FX.studio; HUB.rv.want=5; APP=__FX.day.apps[0].dname; return hubRvHtml(); })()`);
  run('anyMarksP()'); await tick();
  run('anyKick(null)'); run('anyKick(null)'); await tick();
  o.marks = { html: run(`anyMarksHtml({app_id:${JSON.stringify(FX.day.apps[0].app_id)}})`), err: run('UANY.marksErr'), req: REQ.filter(u => u.startsWith('/api/marks')).length };
  o.errors = W.errors; return o;
}

process.on('unhandledRejection', () => {});   // (the dashboard's own boot load() runs against the stand-ins; not this test's)
(async () => {
  const PARTNER = { ro: true, tenant: { id: 'alpha', name: 'Alpha' }, sections: [], sec: [] };
  const OWNER = { ro: false, tenant: null, sections: [], bases: [] };
  const out = { old: {}, studio: {}, extras: {} };
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p503', PARTNER, '503'], ['pnet', PARTNER, 'net'], ['p401', PARTNER, '401'],
    ['p200', PARTNER, '200'], ['o404', OWNER, '404']]) out.old[k] = await oldViews(me, api);
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p503', PARTNER, '503'], ['p200', PARTNER, '200'], ['o404', OWNER, '404']]) out.studio[k] = await studioViews(me, api);
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p503', PARTNER, '503'], ['o404', OWNER, '404']]) out.extras[k] = await extras(me, api);
  out.retry = {};
  for (const [k, first] of [['net', 'net'], ['503', '503']]) out.retry[k] = await retryTo404(PARTNER, first);
  out.inflight = {};
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p200', PARTNER, '200'], ['p503', PARTNER, '503'], ['o404', OWNER, '404'], ['o200', OWNER, '200']]) out.inflight[k] = await hubInFlight(me, api);
  out.banners = {};
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p503', PARTNER, '503'], ['p200', PARTNER, '200'], ['o404', OWNER, '404']]) out.banners[k] = await banners(me, api);
  out.shell = {};
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p200', PARTNER, '200'], ['p503', PARTNER, '503'], ['o404', OWNER, '404'], ['o200', OWNER, '200']]) out.shell[k] = await shellInFlight(me, api);
  out.loading = {};
  for (const [k, me, api] of [['p404', PARTNER, '404'], ['p503', PARTNER, '503'], ['p200', PARTNER, '200'], ['o404', OWNER, '404'], ['o200', OWNER, '200']]) out.loading[k] = await studioLoading(me, api);
  process.stdout.write(JSON.stringify(out));
})();
