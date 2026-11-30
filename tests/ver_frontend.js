// 🔢 App version filter (frontend/index.html) — the page side, run for real: the dashboard script in a node vm with stub
// browser globals, on the SYNTHETIC dashboard + version files tests/ver_support.py writes (made-up app, units, sources,
// versions and counts — no real data). It reports raw HTML / values; tests/test_ver_p{1,2,3}_*.py parse and assert them
// (expected numbers worked out by hand there, not through the code under test).
//   usage: node ver_frontend.js <script.js> <fixture.json>      (run with LC_ALL=en_US.UTF-8: the page formats with toLocaleString)
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, fxPath] = process.argv.slice(2);
const errors = [];
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
function mk(tag) {
  const el = { tagName: String(tag || 'div').toUpperCase(), dataset: {}, style: {}, className: '', _h: '', children: [], _rw: null,
    classList: { add() {}, remove() {}, contains: () => false, toggle() {} }, setAttribute() {}, getAttribute: () => null,
    appendChild(c) { el.children.push(c); return c; }, append(...cs) { cs.forEach(c => el.children.push(c)); },
    addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], insertBefore() {},
    replaceWith(n) { el._rw = n; }, focus() {}, blur() {}, scrollIntoView() {}, closest: () => null, contains: () => false };
  Object.defineProperty(el, 'innerHTML', { get: () => el._h, set: v => { el._h = String(v); } });
  return el;
}
const SCREEN = { id: 'bidreq' };
const LIST = mk('section'), AD = mk('section'), MEDEL = mk('section');
LIST.dataset.screen = 'bidreq'; AD.dataset.screen = 'appdetail'; MEDEL.dataset.screen = 'mediation';
const document = new Proxy({
  createElement: mk, body: mk('body'), head: mk('head'), documentElement: mk('html'),
  querySelector: sel => (sel === '.screen.on' ? { dataset: { screen: SCREEN.id } } : sel === '.screen[data-screen=bidreq]' ? LIST
    : sel === '.screen[data-screen=appdetail]' ? AD : sel === '.screen[data-screen=mediation]' ? MEDEL : null),
  querySelectorAll: () => [], getElementById: () => mk('div'), addEventListener() {}, removeEventListener() {},
}, { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const b = {}; return { getItem: k => (k in b ? b[k] : null), setItem: (k, v) => { b[k] = String(v); }, removeItem: k => { delete b[k]; } }; };
// the page's fetch: ver_* files answer from the fixture (by file name) — mode 'ok' | 'fail' | 'hold' (answers wait for release());
// everything else never settles
const FETCH = { urls: [], mode: 'ok', held: [], files: {} };
function fetchStub(url) {
  url = String(url); const name = url.split('?')[0];
  if (name.indexOf('ver_') !== 0) return new Promise(() => {});
  FETCH.urls.push(url);
  const answer = () => (name in FETCH.files
    ? Promise.resolve({ ok: true, arrayBuffer: () => Promise.resolve(new TextEncoder().encode(JSON.stringify(FETCH.files[name])).buffer) })
    : Promise.reject(new TypeError('synthetic network error')));
  if (FETCH.mode === 'fail') return Promise.reject(new TypeError('synthetic network error'));
  if (FETCH.mode === 'hold') return new Promise((res, rej) => FETCH.held.push(() => answer().then(res, rej)));
  return answer();
}
const history = { length: 1, state: null, pushState() {}, replaceState() {}, go() {}, back() {} };
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  document, localStorage: store(), sessionStorage: store(), navigator: any, history,
  location: { href: 'http://localhost/', search: '', hash: '', pathname: '/', origin: 'http://localhost', reload() {} },
  fetch: fetchStub, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {}, matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: any, Response: any, Blob: any, AbortController: any,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean, RegExp,
  Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat, unescape, escape,
  encodeURIComponent, decodeURIComponent, performance: { now: () => 0 }, getComputedStyle: () => any, innerWidth: 1280,
  innerHeight: 900, scrollY: 0, scrollTo() {}, alert() {}, confirm: () => false, prompt: () => null,
  IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
};
ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx);
const FX = JSON.parse(fs.readFileSync(fxPath, 'utf8'));
ctx.__FX = FX;
const tick = async () => { for (let i = 0; i < 12; i++) await new Promise(r => setImmediate(r)); };
const rep = {};
const step = async (name, f) => { try { rep[name] = await f(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
const J = v => { const s = run(`JSON.stringify(${v})`); return s === undefined ? null : JSON.parse(s); };
// the page on a fresh copy of a dashboard (key of the fixture), an app, a Period; the mediation / ad units files in hand
const reset = (dash, app, range) => {
  run(`DATA=JSON.parse(JSON.stringify(__FX[${JSON.stringify(dash)}])); window.__ax=null; RANGE=${JSON.stringify(range)}; RCUSTOM={from:'',to:''};
    APP=${JSON.stringify(app)}; ADAPP=${JSON.stringify(app)}; ADVIEW='units'; CURVIEW=null; window.__DEV_VIEW__=false; VERX={}; for(const k in VERSEL) delete VERSEL[k];
    MED=JSON.parse(JSON.stringify(__FX.med)); MEDB=medBuild(); MEDERR=false; MEDLOADING=false; MEDCB=[];
    BQU={[${JSON.stringify(app)}]:{st:'ok', b:medBuild(), d:JSON.parse(JSON.stringify(__FX.bqu))}}; 1`);
  FETCH.urls.length = 0; FETCH.mode = 'ok'; FETCH.held.length = 0; FETCH.files = FX.files;
};
// the version files of the app in hand (what verEnsure + its answers leave)
const loaded = async (app) => { run(`verEnsure(${JSON.stringify(app)},()=>{}); 1`); await tick(); };
const pick = (app, v) => run(`VERSEL[${JSON.stringify(app)}]=${JSON.stringify(v)}; 1`);
const APPN = FX.app;
const custom = (from, to) => run(`RANGE='custom'; RCUSTOM={from:${JSON.stringify(from)},to:${JSON.stringify(to)}}; window.__ax=null; 1`);   // a Period of the page's own days

(async () => {
  // ── the dropdown: its options, coverage line, states (the three views share it) ──
  await step('pick', async () => {
    const o = {};
    reset('dash', APPN, 'all'); o.before = run(`verPick(${JSON.stringify(APPN)})`);                          // nothing loaded yet
    FETCH.mode = 'fail'; await loaded(APPN); o.failed = run(`verPick(${JSON.stringify(APPN)})`);
    o.failedAgain = (run(`verEnsure(${JSON.stringify(APPN)},()=>{}); 1`), await tick(), FETCH.urls.length);  // sticks: no retry loop
    for (const r of ['all', 'yesterday', '7d']) { reset('dash', APPN, r); await loaded(APPN); o[r] = { html: run(`verPick(${JSON.stringify(APPN)})`), win: J('curWinArr()'), urls: FETCH.urls.slice() }; }
    reset('dash', APPN, 'yesterday'); await loaded(APPN); pick(APPN, ''); o.zero = run(`verPick(${JSON.stringify(APPN)})`);   // "Version not set" picked, 0 requests that day
    pick(APPN, '9.9'); o.gone = { sel: J(`verSel(${JSON.stringify(APPN)})`), kept: J(`VERSEL[${JSON.stringify(APPN)}]`) };
    reset('dash', 'Plain App', 'all'); o.plain = run(`verPick('Plain App')`);
    reset('dashOff', APPN, 'all'); o.off = run(`verPick(${JSON.stringify(APPN)})`);
    // a Period over 93 days: no months until a version is picked; the options show the versions overlapping it, without numbers
    reset('dash', APPN, 'all'); run(`window.__cw=curWinArr; curWinArr=()=>{ const a=[]; for(let i=0;i<100;i++){ const d=new Date(Date.UTC(2025,5,1+i)).toISOString().slice(0,10); a.push(d); } a.push(...${JSON.stringify(FX.days)}); return a; }; 1`);
    await loaded(APPN); o.long = { html: run(`verPick(${JSON.stringify(APPN)})`), urls: FETCH.urls.slice() };
    pick(APPN, '1.9'); run(`verEnsure(${JSON.stringify(APPN)},()=>{}); 1`); await tick();
    o.longPicked = { html: run(`verPick(${JSON.stringify(APPN)})`), urls: FETCH.urls.slice() };
    run('curWinArr=__cw; 1');
    // the Period ends after the index's last day (cut back to 2 Jan here)
    reset('dash', APPN, 'all'); await loaded(APPN); run(`VERX[${JSON.stringify(APPN)}].d.to='2026-01-02'; 1`); o.after = run(`verPick(${JSON.stringify(APPN)})`);
    return o;
  });
  // the loader: one fetch per file, a new build, a late answer dropped, a failure kept (no retry loop)
  await step('loader', async () => {
    const o = {};
    reset('dash', APPN, 'all'); FETCH.mode = 'hold'; run(`window.__cb=0; verEnsure(${JSON.stringify(APPN)},()=>{ __cb++; }); verEnsure(${JSON.stringify(APPN)},()=>{ __cb++; }); 1`);
    o.inflight = FETCH.urls.slice(); FETCH.held.splice(0).forEach(f => f()); await tick();
    FETCH.held.splice(0).forEach(f => f()); await tick();
    o.landed = { urls: FETCH.urls.slice(), cb: run('__cb'), st: run(`verSt(${JSON.stringify(APPN)})`) };
    FETCH.urls.length = 0; run(`verEnsure(${JSON.stringify(APPN)},()=>{ __cb++; }); 1`); await tick(); o.cached = { urls: FETCH.urls.slice(), cb: run('__cb') };
    // a new build asks again; the old build's answer, landing last, is dropped
    reset('dash', APPN, 'all'); FETCH.mode = 'hold'; run(`DATA.generated_at='B1'; window.__cb=0; verEnsure(${JSON.stringify(APPN)},()=>{ __cb+=1; }); 1`);
    run(`DATA.generated_at='B2'; verEnsure(${JSON.stringify(APPN)},()=>{ __cb+=10; }); 1`);
    const held = FETCH.held.splice(0); held.reverse().forEach(f => f()); await tick();      // the newer build's index answers first
    FETCH.held.splice(0).forEach(f => f()); await tick(); FETCH.held.splice(0).forEach(f => f()); await tick();
    o.race = { cb: run('__cb'), b: run(`VERX[${JSON.stringify(APPN)}].b`), st: run(`verSt(${JSON.stringify(APPN)})`) };
    const A = JSON.stringify(APPN);
    // one pick while the files load: the redraws it causes ask again, yet one rebuild when the files are in
    reset('dash', APPN, 'all'); FETCH.mode = 'hold'; SCREEN.id = 'appdetail'; AD._h = '';
    run(`window.__n=0; window.__o2=openAppDetail; openAppDetail=(n)=>{ __n++; __o2(n); }; verSet(${A},'v:2.0'); 1`);
    o.pickBefore = run('__n'); await tick(); FETCH.held.splice(0).forEach(f => f()); await tick(); FETCH.held.splice(0).forEach(f => f()); await tick();
    o.pickAfter = run('__n'); o.pickSt = run(`verSt(${A})`); run('openAppDetail=__o2; 1'); SCREEN.id = 'bidreq';
    // a Period change while the files load: the later call (new months) still gets its repaint, once
    reset('dash', APPN, 'yesterday'); FETCH.mode = 'hold'; run(`window.__c=[0,0]; verEnsure(${A},()=>{ __c[0]++; }); RANGE='all'; window.__ax=null; verEnsure(${A},()=>{ __c[1]++; }); 1`);
    await tick(); FETCH.held.splice(0).forEach(f => f()); await tick(); FETCH.held.splice(0).forEach(f => f()); await tick();
    o.period = { c: J('__c'), st: run(`verSt(${A})`) };
    // another app's files start loading: the first app's are dropped (VERSEL stays)
    reset('dash', APPN, 'all'); await loaded(APPN); run(`VERSEL[${A}]='2.0'; DATA.ver.apps['Plain App']={idx:${JSON.stringify(FX.idx)},months:[]}; 1`);
    o.heldBefore = J('Object.keys(VERX)'); run(`verEnsure('Plain App',()=>{}); 1`); await tick();
    o.heldAfter = J('Object.keys(VERX)'); o.kept = run(`VERSEL[${A}]`);
    // verEach skips a held month that is not one of the Period's: its rows are never read
    reset('dash', APPN, 'all'); await loaded(APPN);
    run(`window.__rd={}; Object.keys(VERX[${A}].mo).forEach(m=>{ const d=VERX[${A}].mo[m].d, b=d.b; Object.defineProperty(d,'b',{get(){ __rd[m]=(__rd[m]||0)+1; return b; }}); }); 1`);
    o.each = J(`(()=>{ let k=0; verEach(${A},['2026-01-05'],'b',undefined,()=>{ k++; }); const jan=__rd; window.__rd={}; let k2=0;
      verEach(${A},['2025-12-31','2026-01-05'],'b',undefined,()=>{ k2++; }); return {rows:k, read:jan, rows2:k2, read2:__rd}; })()`);
    return o;
  });
  // ── Part 1: the ad units · mediation card ──
  await step('p1', async () => {
    const o = {}, A = JSON.stringify(APPN);
    const card = async (range, v) => { reset('dash', APPN, range); if (v !== undefined) pick(APPN, v); await loaded(APPN); return run('bqHtml()'); };
    o.all = await card('yesterday');
    o.v20 = await card('yesterday', '2.0');
    o.v19 = await card('yesterday', '1.9');
    o.beforeCov = await card('all', '2.0');
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); await loaded(APPN); run(`CURVIEW='INR'; DATA.fx_month={v:1,r:{'2025-12':97,'2026-01':99},src:{'2025-12':'finance','2026-01':'finance'},prov:'2026-01'}; 1`);
    o.inr19 = (pick(APPN, '1.9'), run('bqHtml()')); o.csym = run('csym()'); run(`CURVIEW=null; delete DATA.fx_month`);
    reset('dash', APPN, 'yesterday'); pick(APPN, '2.0'); await loaded(APPN); run('window.__DEV_VIEW__=true'); o.dev = run('bqHtml()'); run('window.__DEV_VIEW__=false');
    reset('dash', APPN, 'yesterday'); pick(APPN, '2.0'); o.loading = run('bqHtml()');                // files not in: All versions + a disabled select
    reset('dash', APPN, 'yesterday'); pick(APPN, '2.0'); FETCH.mode = 'fail'; await loaded(APPN); o.failed = run('bqHtml()');
    reset('dash', APPN, 'yesterday'); pick(APPN, '2.0'); await loaded(APPN); pick(APPN, '7.7'); o.dropped = run('bqHtml()');   // a version the index does not list
    reset('dash', APPN, 'yesterday'); pick(APPN, '2.0'); await loaded(APPN); run(`DATA.bqu_sum=undefined; BQU[${A}].d.units={}; 1`); o.noAllUnits = run('bqHtml()');
    reset('dashOff', APPN, 'yesterday'); o.off = run('bqHtml()');                                       // no DATA.ver: the card as it was
    reset('dash', '', 'yesterday'); o.allApps = run('bqHtml()');                                          // All apps: no dropdown
    // a pick: the select's own handler → the view drawn again, scroll kept, the same pick in the other tabs
    reset('dash', APPN, 'yesterday'); await loaded(APPN); SCREEN.id = 'bidreq'; LIST._h = '';
    run(`window.__keep=[]; const _p=bqListPaint; bqListPaint=()=>{ __keep.push(SP.keep); _p(); }; verSet(${A},'v:2.0'); bqListPaint=_p; 1`);
    o.set = { keep: J('__keep'), picked: run(`VERSEL[${A}]`), html: LIST._h };
    run(`verSet(${A},'')`); o.reset = { picked: J(`VERSEL[${A}]`), html: LIST._h }; SCREEN.id = 'bidreq';
    return o;
  });
  // ── 📈 the card's graph with a version picked: its 28 days reach a month the Period's view never loaded ──
  await step('chart', async () => {
    const o = {};
    const go = async (v, mode) => { reset('dash', APPN, 'yesterday'); pick(APPN, v); await loaded(APPN); SCREEN.id = 'bidreq'; LIST._h = '';
      if (mode) FETCH.mode = mode; const urls0 = FETCH.urls.map(u => u.split('?')[0]);
      const first = run('bqHtml()'); run('bqHtml()');                       // drawn twice while December is on its way: one fetch
      await tick(); FETCH.mode = 'ok';
      return { urls0, first, urls1: FETCH.urls.map(u => u.split('?')[0]), after: LIST._h, ser: J('BQCH&&[BQCH.days, BQCH.a, BQCH.m]') }; };
    o.v20 = await go('2.0'); o.v19 = await go('1.9'); o.failed = await go('2.0', 'fail');
    // another screen in front (a render of the hidden card): no month fetched for the graph; the card shown: fetched
    reset('dash', APPN, 'yesterday'); pick(APPN, '2.0'); await loaded(APPN); SCREEN.id = 'mediation';
    const u0 = FETCH.urls.length; run('bqHtml()'); await tick(); o.hidden = { urls: FETCH.urls.slice(u0).map(u => u.split('?')[0]) };
    SCREEN.id = 'bidreq'; run('bqHtml()'); await tick(); o.hidden.shown = FETCH.urls.slice(u0).map(u => u.split('?')[0]);
    return o;
  });
  // ── Part 2: the App Report ──
  await step('p2', async () => {
    const o = {}, A = JSON.stringify(APPN);
    const page = async (range, v, view) => { reset('dash', APPN, range); if (v !== undefined) pick(APPN, v); if (view) run(`ADVIEW=${JSON.stringify(view)}`); await loaded(APPN); run(`openAppDetail(${A})`); return AD._h; };
    o.all = await page('all'); o.allY = await page('yesterday');
    o.v20 = await page('all', '2.0'); o.v19 = await page('all', '1.9'); o.vNone = await page('all', ''); o.v20y = await page('yesterday', '2.0');
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); custom('2025-12-29', '2025-12-30'); await loaded(APPN); run(`openAppDetail(${A})`); o.outside = AD._h;   // no Period day in the version data
    run(`ADVIEW='countries'; openAppDetail(${A})`); o.outsideC = AD._h;
    o.countries = await page('all', '2.0', 'countries'); o.countriesAll = await page('all', undefined, 'countries');
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); await loaded(APPN); run(`CURVIEW='INR'; DATA.fx_month={v:1,r:{'2025-12':97,'2026-01':99},src:{'2025-12':'finance','2026-01':'finance'},prov:'2026-01'}; openAppDetail(${A})`);
    o.inr = AD._h; run(`CURVIEW=null; delete DATA.fx_month`);
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); run(`openAppDetail(${A})`); o.loading = AD._h;           // files not in: the All versions view + the disabled select
    // Σ over the versions == the All versions numbers on the covered days (exact counts, earnings to the cent), per ad unit
    reset('dash', APPN, 'all'); await loaded(APPN); pick(APPN, '2.0');
    o.sum = J(`(()=>{ const cov=verCov(${A},curWinArr()), set=new Set(cov), out={all:{},vers:{}};
      DATA.placements.filter(p=>p.app===${A}).forEach(p=>{ const m=sumDaily(p.daily,set); out.all[p.id]=[m.earn,m.impr,m.req,m.matched,m.clicks]; });
      verIx(${A}).versions.forEach(r=>{ const d=verUnitDaily(${A},r[0],cov); Object.keys(d).forEach(u=>{ const m=sumDaily(d[u],set), t=out.vers[u]||(out.vers[u]=[0,0,0,0,0]); [m.earn,m.impr,m.req,m.matched,m.clicks].forEach((x,i)=>{ t[i]+=x; }); }); });
      return Object.assign(out,{cov}); })()`);
    // the pick re-draws the report with its scroll kept (adRedraw: SP.keep)
    reset('dash', APPN, 'all'); await loaded(APPN); SCREEN.id = 'appdetail'; AD._h = '';
    run(`window.__keep=[]; const _o=openAppDetail; openAppDetail=(n)=>{ __keep.push(SP.keep); _o(n); }; verSet(${A},'v:1.9'); openAppDetail=_o; 1`);
    o.set = { keep: J('__keep'), html: AD._h }; SCREEN.id = 'bidreq';
    reset('dashOff', APPN, 'all'); run(`openAppDetail(${A})`); o.off = AD._h;
    return o;
  });
  // ── Part 3: the Mediation tab ──
  await step('p3', async () => {
    const o = {}, A = JSON.stringify(APPN);
    const tab = async (range, v, app) => { reset('dash', app === undefined ? APPN : app, range); if (v !== undefined) pick(APPN, v); await loaded(APPN); return run('renderMediation().innerHTML'); };
    o.all = await tab('all'); o.allY = await tab('yesterday');
    o.v20 = await tab('all', '2.0'); o.v19 = await tab('all', '1.9'); o.v20y = await tab('yesterday', '2.0'); o.vNone = await tab('all', '');
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); custom('2025-12-29', '2025-12-30'); await loaded(APPN); o.outside = run('renderMediation().innerHTML');   // no Period day in the version data
    o.allApps = await tab('all', '2.0', '');                                                              // All apps: no dropdown, as before
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); await loaded(APPN); run(`CURVIEW='INR'; DATA.fx_month={v:1,r:{'2025-12':97,'2026-01':99},src:{'2025-12':'finance','2026-01':'finance'},prov:'2026-01'}; 1`);
    o.inr = run('renderMediation().innerHTML'); run(`CURVIEW=null; delete DATA.fx_month`);
    reset('dash', APPN, 'all'); pick(APPN, '2.0'); o.loading = run('renderMediation().innerHTML');
    reset('dashOff', APPN, 'all'); o.off = run('renderMediation().innerHTML');
    // the rows of every version, windowed by the page's own medWindow == the All versions rows on the same days
    reset('dash', APPN, 'all'); await loaded(APPN);
    o.sum = J(`(()=>{ const cov=verCov(${A},curWinArr()), vs=verIx(${A}).versions.map(r=>r[0]), tot={}, rows=w=>{ const r=w.byApp[${A}]; return r?r.rows:[]; };
      vs.forEach(v=>rows(medWindow(verMed(${A},v,cov),cov)).forEach(r=>{ const t=tot[r.ad_source]||(tot[r.ad_source]=0); tot[r.ad_source]=t+Math.round(r.revenue*1e6); }));
      const all={}; rows(medWindow(MED,cov)).forEach(r=>{ all[r.ad_source]=Math.round(r.revenue*1e6); }); return {tot,all,cov}; })()`);
    reset('dash', APPN, 'all'); await loaded(APPN); SCREEN.id = 'mediation'; MEDEL._rw = null;
    run(`window.__keep=[]; const _m=medRerender; medRerender=()=>{ __keep.push(SP.keep); _m(); }; verSet(${A},'v:2.0'); medRerender=_m; 1`);
    o.set = { keep: J('__keep'), html: MEDEL._rw ? MEDEL._rw.innerHTML : null }; SCREEN.id = 'bidreq';
    return o;
  });
  process.stdout.write(JSON.stringify({ errors, rep }));
})().catch(e => { errors.push('MAIN ' + (e.stack || e.message)); process.stdout.write(JSON.stringify({ errors, rep })); });
