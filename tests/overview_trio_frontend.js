// 📊 The Overview's Users & revenue row (Daily active users · Day 1 and Day N retention · Revenue, Firebase-style: the Period
// solid, the same number of days before it dashed; every country or one), the Revenue & ad spend chart's days and the Revenue by app table's eCPM (±%) —
// the page side, run for real: the dashboard script (the page's largest <script>) in a node vm with stub browser globals, on
// the SYNTHETIC dashboard + 📅 Daily file (active_portfolio.json.gz) tests/test_overview_trio.py writes (made-up apps, ids
// and counts — no real data). It reports raw HTML / values; the test parses and asserts them (expected numbers by hand).
// Prints ONE JSON report.   usage: node overview_trio_frontend.js <script.js> <fixture.json>   (run with LC_ALL=en_US.UTF-8)
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, fxPath] = process.argv.slice(2);
const errors = [];
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
function mk(tag) {
  const el = { tagName: String(tag || 'div').toUpperCase(), dataset: {}, style: {}, className: '', _h: '', children: [],
    classList: { add() {}, remove() {}, contains: () => false, toggle() {} }, setAttribute() {}, getAttribute: () => null,
    appendChild(c) { el.children.push(c); return c; }, append(...cs) { cs.forEach(c => el.children.push(c)); },
    addEventListener() {}, removeEventListener() {}, querySelector: () => null, querySelectorAll: () => [], insertBefore() {},
    replaceWith() {}, focus() {}, blur() {}, scrollIntoView() {}, closest: () => null, contains: () => false,
    getBoundingClientRect: () => ({ top: 0, bottom: 0, width: 0, height: 0 }) };
  Object.defineProperty(el, 'innerHTML', { get: () => el._h, set: v => { el._h = String(v); } });
  return el;
}
let SCR = 'overview';   // the screen on show (bqScr): the 📅 Daily file loads only while the Overview is on screen
const document = new Proxy({
  createElement: mk, body: mk('body'), head: mk('head'), documentElement: mk('html'),
  querySelector: sel => (sel === '.screen.on' ? { dataset: { screen: SCR } } : null),
  querySelectorAll: () => [], getElementById: () => mk('div'), addEventListener() {}, removeEventListener() {},
}, { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const b = {}; return { getItem: k => (k in b ? b[k] : null), setItem: (k, v) => { b[k] = String(v); }, removeItem: k => { delete b[k]; } }; };
// the page's fetch never settles: the 📅 Daily file stays "on its way" unless a step puts it in place
const NET = { calls: [] };
function fetchStub(url, o) { NET.calls.push(String(url) + (o && o.cache === 'only-if-cached' ? ' only-if-cached' : '')); return new Promise(() => {}); }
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
ctx.__FX = JSON.parse(fs.readFileSync(fxPath, 'utf8'));
const rep = {};
const step = async (name, f) => { try { rep[name] = await f(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
const J = v => JSON.parse(run(`JSON.stringify(${v})`));
// a fresh page state: the dashboard, the Period, the app, ₹ / $, the developer copy, the 📅 Daily file (pf: 'file' in hand,
// 'none' not fetched yet, 'err' failed)
const set = o => run(`DATA=JSON.parse(JSON.stringify(__FX.${o.dashk || 'dash'})); window.__ax=null; RANGE=${JSON.stringify(o.range || 'yesterday')};
  RCUSTOM=${JSON.stringify(o.rc || { from: '', to: '' })}; APP=${JSON.stringify(o.app || '')}; CURVIEW=${o.inr ? "'INR'" : 'null'}; window.__DEV_VIEW__=${o.dev ? 'true' : 'false'};
  ACTPF=${(o.pf || 'file') === 'file' ? `JSON.parse(JSON.stringify(__FX.${o.pfk || 'pf'}))` : 'null'}; ACTPFL=false; ACTPFERR=${o.pf === 'err'}; ACTPFC=null;
  ACTPFQ=[]; TABS_OFF=new Set(${JSON.stringify(o.off || [])}); ${o.noPtr ? 'delete DATA.active.portfolio;' : ''} 1`);
const tick = () => new Promise(r => setImmediate(r));
// the page's fetchGzJson swapped for one the step settles itself (calls counted); restored after. __kept = this device's older copy of the file
const ctl = () => run(`__fg=fetchGzJson; __n=0; __calls=[]; __asked=[]; __kept=null; __own=0; fetchGzJson=(u,m)=>{ if(m==='only-if-cached'&&++__own) return Promise.resolve(__kept).then(j=>{ if(!j) throw new Error('http 504'); return JSON.parse(JSON.stringify(j)); }); __n++; __asked.push(u); return new Promise((a,b)=>{ __done=[a,b]; }); }; 1`);
const unctl = () => run('fetchGzJson=__fg; 1');
const CASES = {
  app_y: { app: 'Demo Gallery' }, app_7d: { app: 'Demo Gallery', range: '7d' }, app_lm: { app: 'Demo Gallery', range: 'lastmonth' },
  app_today: { app: 'Demo Gallery', range: 'today' }, app_inr: { app: 'Demo Gallery', inr: true }, app_dev: { app: 'Demo Gallery', dev: true },
  puzzle: { app: 'Puzzle Quest' }, short: { app: 'Short App' }, quiet: { app: 'Quiet App' }, all_y: {}, all_7d: { range: '7d' },
  err: { app: 'Demo Gallery', pf: 'err' }, all_err: { pf: 'err' },
  // Last month with one day no app has an AdMob row on (14 Feb): still all of February (28 calendar days)
  gap_lm: { app: 'Demo Gallery', range: 'lastmonth', dashk: 'dash_gap' },
  // Custom 1 Feb … today (10 Mar): today's part-day is no day of the cards — 1 Feb … 9 Mar, never from 31 Jan
  cus_today: { app: 'Demo Gallery', range: 'custom', rc: { from: '2026-02-01', to: '2026-03-10' } },
  // a newer app (AdMob from 20 Jan) in a Period that starts before it · one that ends before it
  young: { app: 'Short App', range: 'custom', rc: { from: '2026-01-11', to: '2026-02-09' } }, early: { app: 'Short App', range: 'custom', rc: { from: '2026-01-02', to: '2026-01-12' } },
  launch: { app: 'Short App', range: 'custom', rc: { from: '2026-02-12', to: '2026-03-09' } },   // … launched inside the window before (17 Jan – 11 Feb)
  // a partner's 👥 tab off / no 📅 Daily file: Revenue alone (full width) · the developer copy without GA4: no row at all
  off: { app: 'Demo Gallery', off: ['active'] }, noptr: { noPtr: true }, dev_off: { app: 'Demo Gallery', dev: true, off: ['active'] },
  // All apps, a big app one day behind (its GA4 ends 7 Mar): 8 Mar holds the small apps alone, 7 Mar their Day 1 only
  lag: { pfk: 'pf_lag' }, bad_till: { app: 'Demo Gallery', pfk: 'pf_bad' },
  // All time: each card from its metric's own first day (Short App: GA4 from 1 Feb, AdMob from 20 Jan), nothing "before"
  // a Period without a day of data (Last year; the data starts on 1 Jan 2026)
  nd: { range: 'lastyear' }, nd_app: { app: 'Demo Gallery', range: 'lastyear' },
  app_all: { app: 'Demo Gallery', range: 'all' }, short_all: { app: 'Short App', range: 'all' }, all_all: { range: 'all' },
};
(async () => {
  await step('n', () => Object.fromEntries(['today', 'yesterday', '7d', '30d', 'lastmonth', 'all'].map(r => { set({ range: r }); return [r, J('trioN()')]; })));
  await step('k', () => J('[1442792, 2500000, 456586, 16012, 950].map(trioK)'));
  await step('wins', () => { set({}); const y = J(`trioWins(30,'2026-03-08')`); set({ range: 'lastmonth' }); return { y, lm: J(`trioWins(28,'2026-03-08')`) }; });
  await step('html', () => Object.fromEntries(Object.entries(CASES).map(([k, o]) => { set(o); return [k, run('trioHtml()')]; })));
  // the file not in hand yet: "loading" cards; one fetch once the Overview is on screen (a second draw starts no second
  // fetch); none while another screen is on show
  await step('loading', async () => { set({ app: 'Demo Gallery', pf: 'none' }); NET.calls.length = 0;
    SCR = 'active'; run('trioHtml()'); await tick(); const off = NET.calls.slice(); SCR = 'overview';
    const h = run('trioHtml()'), h2 = run('trioHtml()'); await tick(); const calls = NET.calls.slice(), on = J('ACTPFL'); NET.calls.length = 0;
    run('MED=null; MEDLOADING=false; loadMED(); 1'); const med = NET.calls.slice();   // (the Meta · AdMob tiles' file)
    // All companies (each company's file by its own path): the plain names, as ever
    ctx.location.pathname = '/t/all/';
    const all = J(`(()=>{ const a=[], k=[dfetch,fetchGzJson], no=u=>{ a.push(u); return new Promise(()=>{}); }; dfetch=no; fetchGzJson=no; ACTPFL=MEDLOADING=false;
      try{ loadACTPf(); loadMED(); } finally{ [dfetch,fetchGzJson]=k; ACTPFL=MEDLOADING=false; } return isAll()&&a; })()`);
    ctx.location.pathname = '/';
    return { h, h2, off, calls, ACTPFL: on, med, all }; });
  // new data while the cards show GA4 numbers: they keep them until the new file is here, never "loading" again (owner, 13 Dec 2026:
  // "Ye data kyu nahi aa raha he"); a file that fails leaves them too, and the same build's next look asks for it again. The 👥 tab, whose
  // rows are the new data's, waits for its file. A build without the file: no old numbers either
  for (const app of ['Demo Gallery', '']) await step('newer' + (app ? '' : '_all'), async () => { set({ app }); ctl(); const seen = [], see = async () => { await tick(); await tick(); seen.push({ h: run('trioHtml()'), asked: J('__asked'), err: J('ACTPFERR'), tab: J('actPfSeries(actRows())!==null') }); };
    run(`ACTPFSIG='p1'; ACTPF0=null; LAST_BUILD=buildOf(DATA); __k=[loadDashboardData,render,show,trioPaint]; render=()=>{ trioHtml(); }; show=()=>{}; trioPaint=()=>{};
      __new=JSON.parse(JSON.stringify(__FX.dash)); __new.generated_at='2026-03-10T07:00:00Z'; __new.active.portfolio.sig='p2'; loadDashboardData=()=>Promise.resolve(JSON.parse(JSON.stringify(__new))); 1`);
    await see(); await run('refreshData()'); await see(); run("__done[1](new Error('net'))"); await see(); await run('refreshData()'); await see();
    run('__z=JSON.parse(JSON.stringify(__FX.pf)); __z.apps.forEach(a=>{ a.a1[a.a1.length-1]+=7; }); __done[0](__z)'); await see(); const old = J('[ACTPF0,__own]');
    run("__new.generated_at='2026-03-10T08:00:00Z'; delete __new.active.portfolio; 1"); await run('refreshData()'); const gone = J('[ACTPF,ACTPF0]');
    run('[loadDashboardData,render,show,trioPaint]=__k; 1'); unctl(); return { seen, old, gone }; });
  // the other order: new data comes while the first file is still on its way (this device's copy of it is read slower than the line answers).
  // That file is the old one: the cards show it, the new one is asked, the 👥 tab waits for the new one
  await step('late', async () => { set({ app: 'Demo Gallery', pf: 'none' }); ctl(); const at = () => J('({asked:__asked, calls:__calls, has:!!ACTPF, old:!!ACTPF0, L:ACTPFL, sig:ACTPFSIG})'), out = [];
    run(`ACTPF0=null; __k=[actRerender,trioPaint]; __pt=trioPaint; actRerender=()=>{ __calls.push('act'); }; trioPaint=()=>{ __calls.push('trio'); }; loadACTPf(actRerender); 1`); await tick();
    const first = run('__done'); run("DATA=JSON.parse(JSON.stringify(DATA)); DATA.active.portfolio.sig='p2'; 1"); ctx.__first = first; run('__first[0](JSON.parse(JSON.stringify(__FX.pf)))'); await tick(); await tick();
    out.push({ ...at(), h: run('trioHtml()') }); run('__z=JSON.parse(JSON.stringify(__FX.pf)); __z.apps.forEach(a=>{ a.a1[a.a1.length-1]+=7; }); __done[0](__z)'); await tick(); await tick(); out.push({ ...at(), h: run('trioHtml()') });
    run('[actRerender,trioPaint]=__k; 1'); unctl(); return out; });
  // only an older copy of the file on this device (owner, 13 Dec 2026: the app was put away before the new one was in): the cards show its
  // numbers until the new one is here; an app it does not have is still on its way; the new one first: the older copy is not looked at
  await step('kept', async () => { const out = {}, see = async () => { await tick(); await tick(); return { h: run('trioHtml()'), asked: J('__asked'), has: J('[!!ACTPF,!!ACTPF0,ACTPFL,ACTPFERR]'), tab: J('actPfSeries(actRows())!==null') }; };
    const go = async (app, kept, end) => { set({ app, pf: 'none' }); ctl(); run(`ACTPF0=null; __kept=JSON.parse(JSON.stringify(__FX.pf)); __kept.apps.forEach(a=>{ a.a1[a.a1.length-1]-=7; }); ${kept} __tp=trioPaint; trioPaint=()=>{ __calls.push('trio'); }; trioHtml(); 1`);
      const a = await see(), drawn = J('__calls'); run(end); const b = await see(); run('trioPaint=__tp; 1'); unctl(); return { a, b, drawn }; };
    const lands = '__done[0](JSON.parse(JSON.stringify(__FX.pf)))', fails = "__done[1](new Error('net'))";
    out.app = await go('Demo Gallery', '', lands); out.all = await go('', '', lands); out.fails = await go('Demo Gallery', '', fails); out.none = await go('Demo Gallery', '__kept=null;', lands);
    out.newapp = await go('Puzzle Quest', "__kept.apps=__kept.apps.filter(a=>a.app!=='Puzzle Quest');", lands);
    for (const [k, moved] of [['late', ''], ['late_moved', "DATA=JSON.parse(JSON.stringify(DATA)); DATA.active.portfolio.sig='p2';"]]) {   // (moved: newer data came meanwhile, the file that lands is itself an older one by now)
      set({ app: 'Demo Gallery', pf: 'none' }); ctl(); run(`ACTPF0=null; __f2=fetchGzJson; fetchGzJson=(u,m)=>m?new Promise(a=>{ __late=a; }):__f2(u); __tp=trioPaint; trioPaint=()=>{}; trioHtml(); 1`); await tick();
      run(moved + lands); await tick(); await tick(); run('__k0=JSON.parse(JSON.stringify(__FX.pf)); __k0.apps.forEach(a=>{ a.a1[a.a1.length-1]-=7; }); __late(__k0)'); out[k] = await see(); run('trioPaint=__tp; 1'); unctl(); }
    run('ACTPF0=null; 1'); return out; });
  // the list of picked apps is not here yet: the totals go by the build's own answer (an account new to the dashboard: its picked app
  // counts, an app not picked does not), the same as with the list; a build without it: by the known accounts, as ever
  await step('list', () => { const out = {}, dau = () => run('trioHtml()');
    const cat = sel => `DATA.known_accounts=['pub-1']; DATA.apps_catalog=__FX.pf.apps.map((a,i)=>({app_id:a.app_id,app_name:a.app,account_id:i?'pub-1':'pub-new'${sel ? ',selected:i!==1' : ''}})); ACTPFC=null;`;
    const list = `{'pub-new':{decided:true,selected:[__FX.pf.apps[0].app_id]},'pub-1':{decided:true,selected:__FX.pf.apps.slice(2).map(a=>a.app_id)}}`;
    for (const [k, sel, ok] of [['wait', 1, 0], ['here', 1, list], ['nothing_picked', 1, '{}'], ['old_build', 0, 0]]) { set({}); run(`${cat(sel)} APPSELOK=${!!ok}; APPSEL={accounts:${ok || '{}'}}; 1`); out[k] = { h: dau(), ids: J('__FX.pf.apps.filter(a=>uniVis(a.app_id)).map(a=>a.app)') }; }
    out.names = J('__FX.pf.apps.map(a=>a.app)'); run('APPSELOK=false; APPSEL={accounts:{}}; 1'); return out; });
  // the loader keeps every waiting view: the row started the load, then the 👥 tab opened (actEnsure) — both called back,
  // each once; a view that throws never starves the other; a failed fetch calls them all too. tab_*: the 👥 tab started
  // it with the Overview off screen (its row drawn "loading", its own load skipped) — the row is repainted all the same
  await step('queue', async () => { const out = {};
    for (const mode of ['ok', 'err', 'tab_ok', 'tab_err']) { const tab = mode.startsWith('tab'); set({ pf: 'none' }); ctl();
      run(`__tp=trioPaint; __ar=actRerender; trioPaint=function(){ __calls.push('trio'); }; actRerender=function(){ __calls.push('act'); };
        __boom=function(){ __calls.push('boom'); throw new Error('boom'); }; 1`);
      if (tab) SCR = 'active';
      run('trioHtml()'); await tick(); run(tab ? 'actEnsure(); 1' : 'loadACTPf(__boom); actEnsure(); actEnsure(); 1'); SCR = 'overview';
      const before = J('({n:__n, L:ACTPFL, q:ACTPFQ.length})');
      run(mode.endsWith('ok') ? '__done[0](JSON.parse(JSON.stringify(__FX.pf)))' : "__done[1](new Error('net'))"); await tick();
      out[mode] = { before, after: J('({calls:__calls, L:ACTPFL, err:ACTPFERR, has:!!ACTPF, q:ACTPFQ.length})') };
      run('trioPaint=__tp; actRerender=__ar; 1'); unctl(); }
    const k = errors.length; for (let i = errors.length - 1; i >= 0; i--) if (/boom/.test(errors[i])) errors.splice(i, 1);
    out.boomLogged = k - errors.length; return out; });
  // a throw inside the row: a note in its place (logged), never a blank Overview
  await step('throw', () => { set({ app: 'Demo Gallery' }); run('__tr=trioRev; trioRev=()=>{ throw new Error("trio-x"); }; 1');
    const h = run('trioHtml()'); run('trioRev=__tr; 1');
    const k = errors.length; for (let i = errors.length - 1; i >= 0; i--) if (/trio-x/.test(errors[i])) errors.splice(i, 1);
    return { h, logged: k - errors.length }; });
  await step('gap', () => { set({ pfk: 'pf_gap' }); return J(`(()=>{ const g=trioGa4(ACTPF); return [g.ret(1,'2026-03-01'), g.ret(1,'2026-03-02')]; })()`); });
  await step('gap_row', () => { set({ pfk: 'pf_gap' }); return run('trioHtml()'); });
  // … and that day's users of Day 7: not on the day itself, nor from its installs a week later; then 28 Feb's Day 7 not known / nobody installed
  await step('gap_dau', () => { set({ pfk: 'pf_gap' }); const f = (nw, one) => J(`(()=>{ const F=JSON.parse(JSON.stringify(ACTPF)), a=F.apps[0]; a.d7[58]=null; a.new[58]=${nw}; APP='${one}'; const v=trioGa4(F).back(7,'2026-03-07'); APP=''; return v; })()`);
    return { all: J(`(()=>{ const g=trioGa4(ACTPF); return ['2026-03-01','2026-03-07','2026-03-08'].map(d=>g.back(7,d)); })()`), new: J(`(()=>{ const g=trioGa4(ACTPF); return ['2026-03-01','2026-03-07'].map(d=>g.back(0,d)); })()`), late: [f(200, ''), f(200, 'Demo Gallery')], none: [f(0, ''), f(0, 'Demo Gallery')] }; });
  // Day N: the pick (kept on this device), and an app too young for it
  await step('dayn', () => { const out = {}, go = (k, o) => { set({ app: 'Demo Gallery', pfk: 'pf_cc', ...o }); out[k] = run('trioHtml()'); };
    go('d7', {}); run('trioDn(30); 1'); out.kept = ctx.localStorage.getItem('iq_trio_n'); go('d30', {}); go('d30_all', { app: '' }); go('d30_short', { app: 'Short App' });
    run('trioDn(60); 1'); go('d60', {}); go('d60_short', { app: 'Short App' }); go('d60_all_time', { range: 'all' }); go('d60_old', { pfk: 'pf' }); run('trioDn(7); 1'); return out; });
  // one country for the whole row: its file asked once (by the 📅 Daily file's own version), "loading" until it is here; revenue is already on the page
  await step('cc', async () => { const out = {}, cc = c => run(`trioCc('${c}')`), h = () => run('trioHtml()'), land = async f => { run(`__done[0](JSON.parse(JSON.stringify(__FX.${f})))`); await tick(); await tick(); };
    set({ app: 'Demo Gallery', pfk: 'pf_cc' }); ctl(); run("__tp=trioPaint; trioPaint=()=>{ __calls.push('trio'); }; 1");
    cc('XA'); out.loading = h(); h(); out.asked = J('__asked'); await land('cc_xa'); out.painted = J('__calls.length'); out.app = h();
    run("APP=''; 1"); out.all = h(); run("APP='Puzzle Quest'; 1"); out.few = h(); run("APP='Short App'; 1"); out.nobody = h(); run("APP=''; window.__DEV_VIEW__=true; 1"); out.dev = h(); run('window.__DEV_VIEW__=false; 1');
    out.revGap = J("[trioRevCc('XA','2026-03-09').v('2026-01-31'), trioRevCc('XA','2026-03-09').v('2026-02-01'), trioRevCc('XB','2026-03-09').v('2026-02-20')]");
    run("DATA.active.portfolio.sig='p2'; 1"); out.newer = h(); out.asked2 = J('__asked'); run("__done[1](new Error('net'))"); await tick(); await tick(); out.failed = h(); h(); out.asked3 = J('__asked.length');
    run('trioCcAgain(); 1'); out.again = h(); out.asked4 = J('__asked.length'); cc('XC'); h(); run("__done[1](new Error('http 404'))"); await tick(); await tick(); out.none = h(); cc(''); out.back = h();
    run('trioPaint=__tp; TRIOF=null; 1'); unctl(); return out; });
  // Demo Gallery's older days are still being read (its countries from 10 Feb on): missing days there, never a smaller total; a line says from when
  await step('half', () => { const out = {}, h = o => { set({ pfk: 'pf_cc', ...o }); run(`ACTPF=JSON.parse(JSON.stringify(ACTPF)); ACTPF.apps[0].cc_from='2026-02-10'; TRIOCC='${o.cc === '' ? '' : 'XA'}';
      TRIOF={k:'XA|'+actPfPtr().sig,cc:'XA',err:false,j:JSON.parse(JSON.stringify(__FX.cc_xa))}; ['a1','new','d1','d7','d14','d30','d45','d60'].forEach(k=>{ const a=TRIOF.j.apps[0][k]; for(let i=0;i<40&&i<a.length;i++) if(k==='a1'||k==='new'||i+(+k.slice(1))<40) a[i]=null; }); 1`); return run('trioHtml()'); };
    out.all = h({}); out.nd = h({ range: 'lastyear' }); out.d7 = h({ range: '7d' }); out.app_all_time = h({ app: 'Demo Gallery', range: 'all' }); run('trioDn(30); 1'); out.d30 = h({}); run('trioDn(60); 1'); out.d60 = h({ cc: '' }); run('trioDn(7); trioCc(""); TRIOF=null; 1'); return out; });
  // few installs in a country, visitors from others: a day over 100% is no point (a note says why), a window over 100% no number
  await step('over', () => { set({ app: 'Demo Gallery', pfk: 'pf_cc' }); run(`TRIOCC='XA'; TRIOF={k:'XA|'+actPfPtr().sig,cc:'XA',err:false,j:JSON.parse(JSON.stringify(__FX.cc_xa))};
    (a=>{ a.new=a.new.map(()=>4); a.d1=a.d1.map((x,i)=>i===60?6:2); a.d7=a.d7.map(()=>5); a.d30=a.d30.map(()=>4); })(TRIOF.j.apps[0]); 1`);
    const h = run('trioHtml()'); run('trioDn(30); 1'); const all = run('trioHtml()'); run('trioDn(7); trioCc(""); TRIOF=null; ACTPF=JSON.parse(JSON.stringify(ACTPF)); ACTPF.apps[0].d1=ACTPF.apps[0].d1.map(()=>0); 1'); const none1 = run('trioHtml()');
    const days = (n, v) => { run(`TRIOCC='XA'; TRIOF={k:'XA|'+actPfPtr().sig,cc:'XA',err:false,j:JSON.parse(JSON.stringify(__FX.cc_xa))}; (a=>{ a.new=a.new.map(()=>4); a.d1=a.d1.map((x,i)=>i>=40&&i<40+${n}?${v}:2); })(TRIOF.j.apps[0]); 1`);
      const x = run('trioHtml()'); run('TRIOCC=""; TRIOF=null; 1'); return x; };
    return { h, all, none1, six: days(6, 6), seven: days(7, 6), one: days(1, 100) }; });
  // a pick, a landed file: the row alone is drawn again — the pressed control keeps the focus, the country strip its place, the reader theirs
  await step('paint', () => { set({ app: 'Demo Gallery', pfk: 'pf_cc' }); const f = [], strip = { scrollLeft: 40 }, strip2 = { scrollLeft: 0 }, sel = { id: 'trio-dn' };
    const D = ctx.document, g = D.getElementById, q = D.querySelector, W = ctx.window, sb = W.scrollBy, by = [], held = []; let bt = 500; W.scrollBy = (x, y) => by.push(y);
    const row = { contains: e => e === sel, querySelector: () => strip, getBoundingClientRect: () => ({ bottom: bt }), set outerHTML(v) { held.push(D.body.style.overflowAnchor); bt += 120; f.push(v.length > 500); } };
    D.getElementById = i => i === 'ov-trio' ? row : { focus: o => f.push([i, o]) }; D.querySelector = () => strip2; D.activeElement = sel;
    run('trioPaint(); 1'); const f1 = f.slice(), gone = []; row.contains = () => true; D.activeElement = { id: '' }; D.getElementById = i => i === 'ov-trio' ? row : i ? { focus: () => gone.push(i) } : null;
    run('trioPaint(); 1'); const inside = by.slice(); bt = -10; run('trioPaint(); 1'); held.push(D.body.style.overflowAnchor);
    D.getElementById = g; D.querySelector = q; D.activeElement = null; W.scrollBy = sb; return { f: f1, left: strip2.scrollLeft, gone: gone.slice(0, 1), inside, below: by, held }; });
  // the five-minute check, same build: a country file that failed is asked again — only while a country is picked
  await step('same', async () => { set({ app: 'Demo Gallery', pfk: 'pf_cc' }); const n = [];
    run("__sv=[loadDashboardData,updateFreshness,trioCcAgain,buildOf]; loadDashboardData=async()=>DATA; updateFreshness=()=>{}; buildOf=()=>'b1'; LAST_BUILD='b1'; trioCcAgain=()=>{ __again++; }; 1");
    for (const cc of ['XA', '']) { run(`__again=0; TRIOCC='${cc}'; TRIOF={k:'',cc:'XA',err:true,j:null}; 1`); await run('refreshData()'); n.push(J('__again')); }
    run("[loadDashboardData,updateFreshness,trioCcAgain,buildOf]=__sv; TRIOCC=''; TRIOF=null; 1"); return n; });
  // days nobody installed on, a period before the country's history, holes, tiny numbers
  await step('edges', () => { const out = {}, XA = f => `TRIOCC='XA'; TRIOF={k:'XA|'+actPfPtr().sig,cc:'XA',err:false,j:JSON.parse(JSON.stringify(__FX.cc_xa))}; (a=>{ ${f} })(TRIOF.j.apps[0]);`;
    const go = (k, o, code) => { set({ app: 'Demo Gallery', pfk: 'pf_cc', ...o }); run(`ACTPF=JSON.parse(JSON.stringify(ACTPF)); ${code}; 1`); out[k] = run('trioHtml()'); run('trioDn(7); TRIOCC=""; TRIOF=null; 1'); };
    go('first', {}, 'ACTPF.apps[0].new[30]=0');
    const q = 'ACTPF.apps[0].new=ACTPF.apps[0].new.map((x,i)=>i>=48?0:x)'; go('quiet', {}, q); go('quiet7', { range: '7d' }, q);
    go('older', { range: 'custom', rc: { from: '2026-01-10', to: '2026-01-16' } }, XA("for(let i=0;i<40;i++) ['a1','new','d1','d7'].forEach(k=>{ a[k][i]=null; })") + "ACTPF.apps[0].cc_from='2026-02-10'");
    go('older_all', { app: '', range: 'custom', rc: { from: '2026-01-10', to: '2026-01-16' } }, XA(''));
    go('wait', {}, "['cc','d45','d60'].forEach(k=>delete ACTPF.apps[0][k]); trioDn(45)");
    go('prev', {}, XA('for(let i=0;i<36;i++){ a.new[i]=i%6?10:1; a.d1[i]=i%6?5:60; }'));
    go('tiny', {}, XA('a.a1=a.a1.map((x,i)=>i%2); a.d1=a.d1.map(()=>0)')); go('tiny8', {}, XA('a.a1=a.a1.map((x,i)=>i%2*8)'));
    go('ended', { app: '' }, XA('') + "delete ACTPF.apps[2].cc; ACTPF.apps[2].data_till='2025-11-01'"); go('none45', { pf: 'none' }, 'trioDn(45)');
    set({ pfk: 'pf_cc' }); const v = "trioRevCc('XA','2026-03-09').v('2026-02-20')", h0 = J(v);
    run("Object.values(DATA.countries_daily).forEach(C=>Object.keys(C).forEach(c=>{ C[c]=C[c].filter(r=>r[0]!=='2026-02-20'); })); 1"); out.hole = [h0, J(v)]; return out; });
  // days since install on Daily active users and Revenue: All and New users (Day 0) always, a picked Day under them on its install days
  await step('days', async () => { const out = {}, h = () => run('trioHtml()'), pick = (w, v) => run(`trioDay('${w}','${v}')`), both = v => { pick('dau', v); pick('rev', v); }, app = a => run(`APP='${a}'; 1`), per = (r, c) => run(`RANGE='${r}'; RCUSTOM=${JSON.stringify(c || { from: '', to: '' })}; 1`);
    const settle = async (u, how, f) => { ctx.__f = f || null; run(`__p['${u}'][${how}](${how ? "new Error('" + f + "')" : 'JSON.parse(JSON.stringify(__f))'})`); await tick(); await tick(); }, FX = ctx.__FX;
    set({ app: 'Demo Gallery', pfk: 'pf_cc', dashk: 'dash_dn' });
    run(`__fg=fetchGzJson; __tp=trioPaint; trioPaint=()=>{ __drawn++; }; __drawn=0; __asked=[]; __p={}; fetchGzJson=u=>{ __asked.push(u); return new Promise((a,b)=>{ __p[u.split('?')[0]]=[a,b]; }); }; 1`);
    // its money file: asked once, with the Overview on screen
    SCR = 'active'; h(); await tick(); out.off_screen = J('__asked'); SCR = 'overview'; out.loading = h(); await tick(); h(); await tick(); out.asked = J('__asked');
    both(7); out.loading7 = h(); await settle('roi_dn.json.gz', 0, FX.roi_dn); out.drawn = J('__drawn');
    out.d7 = h(); both(''); out.first = h(); run('__a=ACTPF; ACTPF=JSON.parse(JSON.stringify(__FX.pf)); TRIOD=TRIOR=45; 1'); out.no45 = h(); run('ACTPF=__a; 1'); pick('dau', 60); pick('rev', 30); out.d60 = h(); both(7); app(''); out.all = h(); pick('dau', 30); pick('rev', 30); per('custom', { from: '2026-01-01', to: '2026-01-05' }); out.jan30 = h(); per('yesterday'); both(7); app('Short App'); out.short = h(); pick('dau', 60); pick('rev', 30); out.short30 = h(); both(7); per('custom', { from: '2026-01-20', to: '2026-01-31' }); out.before = h(); both(''); out.before0 = h(); both(7); per('yesterday'); app('Quiet App'); out.quiet = h();
    app('Demo Gallery'); per('lastmonth'); out.feb = h(); per('all'); out.life = h(); per('lastyear'); out.nd = h(); per('yesterday'); run('CURVIEW="INR"; 1'); out.inr = h(); run('DATA.fx_month={r:{"2026-02":80,"2026-03":100}}; 1'); out.inr_m = h();
    run('delete DATA.fx_month; CURVIEW=null; window.__DEV_VIEW__=true; 1'); out.dev = h(); run("window.__DEV_VIEW__=false; TABS_OFF=new Set(['value']); 1"); out.off = h(); run("TABS_OFF=new Set(['active']); 1"); out.alone = h(); run('TABS_OFF=new Set(); 1');
    run('TRIOX.a.j.apps[0].r7[45]=null; 1'); out.hole = h(); app(''); out.hole_all = h(); app('Demo Gallery'); run('TRIOX.a.j.apps[0].r7[45]=.3; __r=TRIOX.a.j.apps[0].r0; TRIOX.a.j.apps[0].r0=__r.map(()=>13); 1'); out.over = h(); run('TRIOX.a.j.apps[0].r0=__r; 1'); app('');
    run("__q=DATA.placements.find(p=>p.app==='Quiet App'); __d=__q.daily; __q.daily=__d.map(r=>[r[0],1e5].concat(r.slice(2))); 1"); out.tiny = h(); run('__q.daily=__d; 1');
    // one country: its own two files; a country nobody brought money from has no file
    run("__asked=[]; trioCc('XA'); 1"); out.cc_loading = h(); await tick(); out.cc_asked = J('__asked'); await settle('active_cc_XA.json.gz', 0, FX.cc_xa); await settle('roi_dn_XA.json.gz', 0, FX.roi_dn_xa); out.cc = h();
    run('__r=TRIOX.a.j.apps[0].r0; TRIOX.a.j.apps[0].r0=__r.map((x,i)=>i===45?null:x); 1'); out.cc_dead = h(); run('TRIOX.a.j.apps[0].r0=__r; 1');
    for (const k of ['half', 'few']) { ctx.__x = FX['roi_dn_xa_' + k]; run('TRIOX.c.j=__x; 1'); out['cc_' + k] = h(); } ctx.__x = FX.roi_dn_xa; run('TRIOX.c.j=__x; 1');
    app('Demo Gallery'); out.cc_app = h(); app('Puzzle Quest'); out.cc_puzzle = h(); app('Short App'); out.cc_short = h(); app(''); run("trioCc('XC'); 1"); h(); await tick(); await settle('active_cc_XC.json.gz', 0, { apps: [] }); await settle('roi_dn_XC.json.gz', 1, 'http 404'); out.cc_nobody = h(); run("trioCc(''); 1");
    // AdMob has no row for a day without traffic: the app stops on 28 Feb (every country, one country, its Day 7) · on 6 Mar, seen over 7 days · earns on 3 days
    app('Demo Gallery'); const cut = q => run(`__q=DATA.placements.find(p=>p.app==='Demo Gallery'); __d=__q.daily; __c=DATA.countries_daily; DATA.countries_daily=JSON.parse(JSON.stringify(__c)); __q.daily=__d.filter(r=>${q}); (C=>Object.keys(C).forEach(k=>{ C[k]=C[k].filter(r=>${q}); }))(DATA.countries_daily['Demo Gallery']); 1`);
    const back = () => run('__q.daily=__d; DATA.countries_daily=__c; 1'), stop = out.stop = {}, cc = c => run(`TRIOCC='${c}'; if(TRIOX.c&&'${c}') TRIOX.c=Object.assign({},TRIOX.c,{cc:'${c}',k:'${c}|r1',j:__FX.roi_dn_xa}); 1`);
    cut("r[0]<'2026-02-28'"); stop.d7 = h(); both(''); stop.all = h(); back(); cut("r[0]<'2026-02-08'||r[0]>'2026-02-09'&&r[0]<'2026-02-13'"); stop.few = h(); back(); cut("r[0]<'2026-01-12'||r[0]>='2026-02-08'"); stop.before = h(); back();
    per('7d'); cut("r[0]<'2026-03-06'"); stop.week = h(); both(7); stop.d7_week = h(); back(); both(''); run("__r=TRIOX.a.j.apps[0].r0; TRIOX.a.j.apps[0].r0=__r.map((x,i)=>i>=62&&i<65?null:x); 1"); stop.week0 = h(); run('TRIOX.a.j.apps[0].r0=__r; 1');
    run("__r=TRIOX.a.j.apps[0].r7; TRIOX.a.j.apps[0].r7=__r.map((x,i)=>i>=55&&i<58?null:x); 1"); pick('rev', 7); stop.week7 = h(); pick('rev', ''); run('TRIOX.a.j.apps[0].r7=__r; 1');
    // … only the apps a line is made of say what $0 is (Quiet App, not in it, has rows every day) · an app from 1 Feb seen on both sides of its first days
    run("__p0=DATA.placements; DATA.placements=__p0.filter(p=>/^(Demo|Quiet)/.test(p.app)); 1"); per('yesterday'); app(''); pick('rev', 7); cut("r[0]<'2026-02-20'"); stop.d7_two = h(); back(); run('DATA.placements=__p0; 1');
    app('Short App'); per('custom', { from: '2026-02-22', to: '2026-03-09' }); stop.d7_launch = h(); per('custom', { from: '2026-02-18', to: '2026-03-08' }); pick('rev', 1); stop.d1_late = h(); pick('rev', ''); app('Demo Gallery'); per('7d');
    // … in one country: stopped on 6 Mar / 28 Feb · money on 5 Mar, no row of any country
    cc('XA'); run("TRIOF={k:'XA|p1',cc:'XA',err:false,j:JSON.parse(JSON.stringify(__FX.cc_xa))}; 1"); cut("r[0]<'2026-03-06'"); stop.cc_week = h(); back(); per('yesterday'); cut("r[0]<'2026-02-28'"); stop.cc = h(); back(); per('7d'); cut('1'); run("(C=>Object.keys(C).forEach(k=>{ C[k]=C[k].filter(r=>r[0]!=='2026-03-05'); }))(DATA.countries_daily['Demo Gallery']); 1"); stop.cc_hole = h(); back(); cc(''); per('yesterday');
    // new data: the older money stays until its file is here, and when that fails; the five-minute check asks again; the very first file failing says so
    app(''); both(7); await tick(); run("DATA.roi.dn.v='r2'; __asked=[]; 1"); out.newer = h(); await tick(); out.newer2 = h(); await settle('roi_dn.json.gz', 1, 'net'); out.failed = h(); out.asked2 = J('__asked'); out.bad = J('trioBad()'); run('trioCcAgain(); 1'); h(); await tick(); out.asked3 = J('__asked.length'); out.bad2 = J('trioBad()');
    run('TRIOX={}; 1'); h(); await tick(); await settle('roi_dn.json.gz', 1, 'net'); out.never = h(); run('trioCcAgain(); 1'); out.again = h(); await tick();
    run('__D=DATA; DATA=null; __asked=[]; 1'); out.no_data = J('trioRnAsk()===undefined&&trioRnPtr()'); await tick(); out.no_data_asked = J('__asked'); run('DATA=__D; 1');
    app('Demo Gallery'); both(''); run('TRIOX={}; 1'); h(); await tick(); await settle('roi_dn.json.gz', 0, FX.roi_dn); out.back = h(); run('trioPaint=__tp; fetchGzJson=__fg; TRIOX={}; TRIOF=null; TRIOCC=""; 1'); return out; });
  // a country's own money file (cty_<CC>): the apps' rows past their top 50 countries, from a build that writes it (DATA.cty_to)
  await step('cty', async () => { const out = {}, h = () => run('trioHtml()'), pick = v => run(`trioDay('rev','${v}')`), FX = ctx.__FX, app = a => { run(`APP='${a}'; 1`); const s = h(); run("APP=''; 1"); return s; };
    const land = async (u, f, bad) => { ctx.__f = f; run(`__p['${u}'][${bad ? 1 : 0}](${bad ? "new Error('" + bad + "')" : 'JSON.parse(JSON.stringify(__f))'})`); await tick(); await tick(); };
    set({ app: '', pfk: 'pf_cc', dashk: 'dash_dn' });
    run(`__fg=fetchGzJson; __tp=trioPaint; __drawn=0; trioPaint=()=>{ __drawn++; }; __asked=[]; __p={}; fetchGzJson=u=>{ __asked.push(u); return new Promise((a,b)=>{ __p[u.split('?')[0]]=[a,b]; }); };
      DATA.cty_to='2026-03-09'; DATA.generated_at='2026-03-10T09:15:00+00:00'; DATA.full_at='2026-03-10T08:00:00+00:00'; trioCc('XA'); 1`);
    h(); await land('active_cc_XA.json.gz', FX.cc_xa); out.wait = h(); out.demo = app('Demo Gallery'); out.asked = J('__asked'); await land('cty_XA.json.gz', null, 'net'); out.fail = h(); out.fail_puzzle = app('Puzzle Quest'); out.bad = J('trioBad()');
    run('trioCcAgain(); __drawn=0; 1'); out.retry = h(); out.again = J('__asked.length'); await land('cty_XA.json.gz', FX.cty_xa); out.drawn = J('__drawn'); out.all = h(); out.puzzle = app('Puzzle Quest');
    pick(7); h(); await land('roi_dn.json.gz', FX.roi_dn); await land('roi_dn_XA.json.gz', FX.roi_dn_xa_half); out.d7 = h(); run('__j=TRIOX.m.j; TRIOX.m.j=null; TRIOX.m.old=false; 1'); out.d7_wait = h(); run('TRIOX.m.old=true; 1'); out.d7_retry = h(); run('TRIOX.m.err=true; 1'); out.d7_fail = h();
    ctx.__x = FX.cty_xa_old; run('TRIOX.m.err=false; TRIOX.m.j=__x; 1'); out.d7_old = h(); pick(''); out.old = h(); run('TRIOX.m.err=true; 1'); out.late = h();
    // … no app from there, no file on the server, and (All companies) a file without the other company, whose build has none yet
    run('TRIOX.m.err=false; TRIOX.m.j={v:1,to:DATA.cty_to,apps:[]}; 1'); out.free = h(); run("__ad=allD; allD=x=>x==='Puzzle Quest'?Object.assign({},DATA,{cty_to:undefined}):DATA; 1"); out.other = h(); pick(7); out.other7 = h(); pick(''); run('allD=__ad; TRIOX.m.j={apps:[]}; 1'); out.lost = h();
    run("__asked=[]; DATA.cty_to='2026-03-10'; 1"); h(); out.moved = J('__asked'); run("DATA.cty_to='2026-03-09'; 1");
    run("trioCc('XC'); 1"); h(); await land('active_cc_XC.json.gz', { apps: [] }); await land('cty_XC.json.gz', null, 'http 404'); out.no_file = h(); run('TRIOX.m.j={v:1,to:DATA.cty_to,apps:[]}; 1'); out.none = h();
    run("TRIOX={}; TRIOF=null; __asked=[]; window.__DEV_VIEW__=true; trioCc('XA'); 1"); h(); out.dev = J('__asked');
    run('window.__DEV_VIEW__=false; trioPaint=__tp; fetchGzJson=__fg; TRIOX={}; TRIOF=null; TRIOCC=""; 1'); return out; });
  // … the DAU card on a young history: Day 45 while its older days are still being read
  await step('days_wait', () => { const go = (d, cc) => { set({ pfk: 'pf_cc' }); run(`ACTPF=JSON.parse(JSON.stringify(ACTPF)); ACTPF.apps.forEach(a=>{ a.cc_from='2026-03-08'; ['d45','d60'].forEach(k=>{ a[k]=a[k].map((x,i,q)=>i<q.length-1?null:x); }); }); TRIOD=${d}; 1`);
      const h = run('trioHtml()'); run('TRIOD=null; 1'); return h; }; return { d45: go(45), d7: go(7) }; });
  // All companies: the window ends on the EARLIEST visible company's last full day; the chart's live part from its today
  await step('allco', () => { set({}); const norm = { rev: J('trioRev().last'), ov: run('renderOverview().innerHTML') };
    run(`__ad=allD; allD=x=>x==='Puzzle Quest'?{latest_complete:'2026-03-08',today_date:'2026-03-09'}:DATA; 1`);
    const lag = { rev: J('trioRev().last'), html: run('trioHtml()'), ov: run('renderOverview().innerHTML') };
    set({ app: 'Demo Gallery' }); lag.app = J('trioRev().last'); run('allD=__ad; 1'); return { norm, lag }; });
  // a company with GA4 only (no AdMob day at all): no Period has a day, its cards keep the newest days
  await step('ga4only', () => { set({ range: 'lastyear' }); run('DATA.placements=[]; window.__ax=null; 1'); return run('trioHtml()'); });
  await step('ov', () => Object.fromEntries([['all_y', {}], ['nd', { range: 'lastyear' }], ['all_7d', { range: '7d' }], ['app_y', { app: 'Demo Gallery' }], ['all_today', { range: 'today' }]]
    .map(([k, o]) => { set(o); return [k, run('renderOverview().innerHTML')]; })));
  // the chart's first drawing is at its card's width (innerWidth 1280 here); btcFit never redraws a chart already at its
  // width — under 240px it is drawn at 240, so 199px is "at its width" too (it was a redraw every frame)
  await step('fit', () => { set({ app: 'Demo Gallery' }); const h = run('trioHtml()'), id = /<svg[^>]*\bid="([^"]*btc[^"]*)"/.exec(h)[1];
    const at = (w, dw) => { ctx.__sv = { id, isConnected: true, n: 0, getBoundingClientRect: () => ({ width: w }),
      getAttribute: k => (k === 'data-w' ? String(dw) : null), set outerHTML(v) { this.n++; } }; run('btcFit(__sv)'); return ctx.__sv.n; };
    const dws = o => { set(o); return [...run('trioHtml()').matchAll(/data-w="(\d+)"/g)].map(m => +m[1]); };
    const r = { dw: [...h.matchAll(/data-w="(\d+)"/g)].map(m => +m[1]), at199: at(199, 240), at150: at(150, 240), at300: at(300, 240), at293: at(293, 293), at330: at(330, 293),
      dev: dws({ app: 'Demo Gallery', dev: true }) };
    ctx.innerWidth = 1000; r.w1000 = dws({ app: 'Demo Gallery' }); ctx.innerWidth = 430; r.w430 = dws({ app: 'Demo Gallery' }); ctx.innerWidth = 1600; r.w1600 = dws({ app: 'Demo Gallery' }); ctx.innerWidth = 1280;
    return r; });
  // the per-day dots (the line's and the ad spend's) on a phone-width chart (390px): kept while days sit 6+ units apart
  // (30 days), none past that (60 days) but a faded day's (its first 3 here: the 👥 tab's test installs before launch); the
  // end dot stays either way
  await step('dots', () => Object.fromEntries([1, 30, 60].map(n => [n, J(`(()=>{ const m=[]; for(let i=0;i<${n};i++) m.push(uniAdd('2026-01-01',i));
    const s=bTrendChart(m,m.map((x,i)=>i%7+1),{cw:390,xlab:d=>d,spend:m.map(()=>1),dim:m.map((x,i)=>i<3)});
    return [s.split('</circle>').length-1,(s.match(/<circle [^>]*r="4.5"/g)||[]).length,(s.match(/<circle [^>]*r="(1.8|2.4)"/g)||[]).length,
      (s.match(/fill-opacity=".35"><title>/g)||[]).length]; })()`)])));
  // a line's share: of(day) = [what of the value has a known whole, that whole]; none when over 2% of the value has no whole, past its whole, or without one
  await step('share', () => { const c = (v, w) => run(`trioCard('x','X','','#111',{cur:['2026-01-01','2026-01-02'],prev:null},()=>9,trioSum,x=>String(x),x=>String(x),0,1,{},'',[{name:['Line','L'],color:'#222',v:d=>(${v})[+d.slice(-1)-1],of:d=>(${w})[+d.slice(-1)-1],w:'it'}])`);
    return Object.fromEntries([['half', '[1,1]', '[[1,4],[1,4]]'], ['hole', '[1,null]', '[[1,4],[1,4]]'], ['part', '[50,50]', '[[49,196],[49,196]]'], ['less', '[50,50]', '[[49,196],[48,192]]'], ['tiny', '[1,1]', '[[1,5000],[1,5000]]'],
      ['zero', '[0,0]', '[[0,5],[0,5]]'], ['past', '[3,3]', '[[3,2],[3,2]]'], ['none', '[1,1]', '[[0,0],[0,0]]']].map(([k, v, w]) => { const h = c(v, w);
      return [k, [(/>([^<]* of it)</.exec(h) || [])[1] || (/(L: % nahi[^<]*)/.exec(h) || [])[1] || null, JSON.parse(/data-pts='([^']*)'/.exec(h)[1].replace(/&amp;/g, '&')).map(p => p.s)]]; })); });
  await step('hatch', () => Object.fromEntries([['room', '[5,5,5,5,5,5,5,5]', 4], ['full', '[0,9,0,9,0,9,0,9]', 7], ['none', '[5,5,5,5,5,5,5,5]', -1]].map(([k, v, from]) => { const h = run(`trioCard('x','X','','#111',{cur:[...Array(8)].map((x,i)=>uniAdd('2026-01-01',i)),prev:null},()=>9,trioSum,x=>String(x),x=>String(x),0,4,{},'',[1,2].map(j=>({name:['Line','L'],color:'#222',v:d=>(${v})[+d.slice(-1)-1],shade:{from:${from},label:'not final'}})))`);
    return [k, [/not final<\/text>/.test(h), /▨ not final<\/span>/.test(h)]]; })));
  // the end value stays by its dot, on no line and no other text, and the scale uses the height: 400 made-up charts, by turns alone, with a dashed
  // line, with ad spend and a shaded end, with a number at every point
  await step('ends', () => { let z = 7; const rnd = () => (z = z * 48271 % 2147483647) / 2147483647, em = t => [...t].reduce((a, c) => a + ('.,'.includes(c) ? .3 : c === '%' ? 1 : .62), 0);
    const look = (v, o, cw) => { ctx.__v = v; ctx.__o = Object.assign({ cw, color: '#111', gaps: true }, o); const s = run(`bTrendChart(__v.map((x,i)=>uniAdd('2026-01-01',i)),__v,Object.assign({xlab:d=>d.slice(5),fmt:x=>x.toFixed(1)},__o))`);
      const T = [...s.matchAll(/<text x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)" font-size="([\d.]+)" font-weight="[67]00" fill="([^"]*)"[^>]*>([^<]*)</g)].map(m => { const w = em(m[6]) * m[4], x = m[1] - (m[3] === 'end' ? w : w / 2); return { x, r: x + w, y: m[2] - m[4] * .72, b: +m[2], c: m[5] }; });
      const e = T.find(t => t.c === '#eaf6ff'), [, dx, dy] = /<circle cx="([\d.]+)" cy="([\d.]+)" r="4.5"/.exec(s);
      const hit = d => (d.match(/M[^M]*/g) || []).some(m => { const p = m.slice(1).split('L').map(a => a.trim().split(' ').map(Number)); return p.some((b, i) => i && [...Array(41).keys()].some(k => { const X = p[i - 1][0] + (b[0] - p[i - 1][0]) * k / 40, Y = p[i - 1][1] + (b[1] - p[i - 1][1]) * k / 40; return X > e.x && X < e.r && Y > e.y && Y < e.b; })); });
      const L = [...s.matchAll(/<path d="([^"]*)" fill="none" stroke="([^"]*)"/g)], ys = [...s.matchAll(/<line x1="[\d.]+" y1="([\d.]+)"[^>]*stroke="#22314f"/g)].map(m => +m[1]), P = L.map(m => m[1]).join(' ').match(/[\d.]+ [\d.]+/g).map(a => +a.split(' ')[1]);
      return { own: hit(L[0][1]), dash: L.slice(1).some(m => hit(m[1])), cut: e.x < +/<line x1="([\d.]+)"/.exec(s)[1], text: T.some(t => t !== e && t.x < e.r && t.r > e.x && t.y < e.b && t.b > e.y), far: Math.max(Math.abs((e.y + e.b) / 2 - dy), dx - 7 - e.r), fill: (Math.max(...P) - Math.min(...P)) / (Math.max(...ys) - Math.min(...ys)), steps: ys.length - 1, side: e.b < +dy ? 'over' : e.y > +dy ? 'under' : 'beside' }; };
    const out = { own: 0, dash: 0, text: 0, far: 0, fill: 1, steps: [] };
    for (let n = 0; n < 400; n++) { const walk = a => { let v = a; return Array.from({ length: 30 }, () => { v = Math.max(5, v + (rnd() - .5) * 30); return v; }); }, k = n % 4, v = walk(100).slice(0, k === 3 ? 9 : 30);
      const r = look(v, [{ auto: true }, { auto: true, lines: [{ v: walk(100) }] }, { spend: walk(60), shade: { from: 29, label: 'live' } }, { ptLabels: true }][k], [270, 340, 464, 900][(n >> 2) % 4]);
      out.own += r.own; out.dash += r.dash; out.text += r.text; out.far = Math.max(out.far, r.far); if (k < 2) { out.fill = Math.min(out.fill, r.fill); out.steps = [...new Set([...out.steps, r.steps])].sort(); } }
    const up = Array.from({ length: 30 }, (_, i) => 90 + i), top = up.concat(114, 110), au = { auto: true }, W = k => [...up].fill(k), at = (v, o) => { const r = look(v, o || au, 464); return [r.side, Math.round(r.far), r.own || r.dash || r.text]; };
    out.where = { up: at(up), down: at(top), floor: at(up.slice().reverse()), dashed: at(top, { auto: true, lines: [{ v: up.map(x => x - 8).concat(98, 97) }] }), drop: at(W(100).concat(115, 12), { spend: W(50).concat(50, 8), shade: { from: 31, label: 'live' } }), steep: at([90, 100, 95, 100, 5], au) };
    // only the first day has a value: not over the axis; lines everywhere: off its own at least
    out.first = look([18.2, null, null, null, null, null], au, 270).cut; out.full = look(W(100).concat(150, 110), { auto: true, lines: Array.from({ length: 40 }, (_, k) => ({ v: Array(32).fill(5 + 5 * k) })) }, 464);
    out.same = ['2050,2270', '950,1010', '99400,100900', '0.1,0.4'].map(q => { const [a, b] = q.split(',').map(Number); ctx.__v = [a, b, a, b]; const s = run(`bTrendChart(['2026-01-01','2026-01-02','2026-01-03','2026-01-04'],__v,{cw:400,gaps:true,auto:true,color:'#111',xlab:d=>d,fmt:trioK})`);
      return [...s.matchAll(/text-anchor="end" font-size="11" fill="#8496b5">([^<-]*)</g)].map(m => m[1]); });
    return out; });
  // lines of very different sizes in one chart (btcPanes): made-up charts of 2 and 3 lines, by turns with days that are not final — every line fills its own
  // band, over no text and no other line; one date axis; the hover's dots lie on the lines
  await step('panes', () => { let z = 5; const rnd = () => (z = z * 48271 % 2147483647) / 2147483647, days = n => Array.from({ length: n }, (_, i) => run(`uniAdd('2026-01-01',${i})`)), out = { fill: 1, out: 0, off: 0, label: 0, said: [], last: 0, grid: 0 };
    const draw = (Q, o) => { ctx.__m = days(Q[0].length); ctx.__q = Q; ctx.__o = o; return run(`bTrendChart(__m,__q[0],Object.assign({gaps:true,auto:true,color:'#111',fmt:trioK,xlab:d=>d.slice(5),tips:i=>__q.map((v,k)=>'L'+k+' '+v[i]),shade:__o.nf?{from:__m.length-3,label:'not final'}:null,
        panes:__q.slice(1).map((v,k)=>({v,color:'#'+(222+k*111),shade:__o.nf?{from:__m.length-3,label:'not final'}:null,none:'why',hd:[[['Long name here','Short'],'fill="#abc"'],['12,345','font-weight="700"'],['+1.2%',''],['9.9% of All','']]}))},__o))`); };
    const parts = s => s.split(/<g transform="translate\(0 ([\d.]+)\)">/).slice(1).reduce((a, x, i, q) => (i % 2 ? a : a.concat([[+x, q[i + 1]]])), []), path = g => (/<path d="([^"]*)" fill="none"/.exec(g) || [])[1], xy = d => d.match(/[\d.]+ [\d.]+/g).map(a => a.split(' ').map(Number));
    for (let n = 0; n < 240; n++) { const k = 2 + n % 2, len = [7, 30, 90][n % 3], cw = [288, 324, 464, 930][(n >> 2) % 4], Q = [5e5, 9000, 200].slice(0, k).map(a => { let v = a; return Array.from({ length: len }, () => Math.round(v = Math.max(a * .6, v * (1 + (rnd() - .5) * .2)))); });
      const s = draw(Q, { cw, h: cw < 700 ? 252 : undefined, nf: n % 4 < 2 }), P = parts(s), H = +/viewBox="0 0 \d+ ([\d.]+)"/.exec(s)[1], pts = JSON.parse(/data-pts='([^']*)'/.exec(s)[1]), L = P.slice(0, k).map(([y, g]) => xy(path(g)).map(([a, b]) => [a, b + y]));
      const top = i => P[i][0] + (i ? 6 : 0), low = i => (i < k - 1 ? P[i + 1][0] - 16 : H - (cw < 700 ? 24 : 30));   // (a line's text stands 4 over its band)
      P.slice(0, k).forEach(([, g]) => { out.grid = Math.max(out.grid, (g.match(/stroke="#22314f"/g) || []).length); });
      L.forEach((l, i) => { const ys = l.map(p => p[1]), a = Math.min(...ys), b = Math.max(...ys); out.fill = Math.min(out.fill, (b - a) / (low(i) - top(i))); out.out += a < top(i) || b > low(i) + 1; });
      pts.forEach((p, i) => [p.y, p.sy, p.uy].slice(0, k).forEach((y, j) => { out.off = Math.max(out.off, Math.abs(p.x - L[j][i][0]), Math.abs(y - L[j][i][1])); }));
      const T = P.slice(0, k).flatMap(([y, g], i) => [...g.matchAll(/<text x="([\d.]+)" y="([\d.]+)"[^>]*>not final</g)].map(m => [i, +m[1], +m[2] + y])); if (n % 4 < 2) out.said.push(T.length); else out.last += T.length;
      T.forEach(([i, r, y]) => { out.label += L[i].some((b, j) => j && [...Array(41).keys()].some(q => { const a = L[i][j - 1], X = a[0] + (b[0] - a[0]) * q / 40, Y = a[1] + (b[1] - a[1]) * q / 40; return X > r - 40 && X < r && Y > y - 9 && Y < y; })); }); }
    out.said = [...new Set(out.said)].sort(); const names = (cw, h) => (/>(Long name here|Short)</.exec(draw([[5, 6], [1, 2]], { cw, h })) || [])[1]; out.names = [names(240, 252), names(464, 252)];
    const e = draw([[5, 6, 7], [null, null, null], [1, 2, 3]], { cw: 464, h: 252 }), q = parts(e); out.empty = [/text-anchor="middle"[^>]*>why</.test(q[1][1]), !path(q[1][1]), !!path(q[2][1]), JSON.parse(/data-pts='([^']*)'/.exec(e)[1])[1]]; out.none = draw([[null], [null]], { cw: 464, h: 252 });
    // the hover: every line's own dot and words; a line without that day keeps its words, not its dot
    const el = {}, at = c => (el[c] = el[c] || { a: {}, style: {}, setAttribute(k, v) { this.a[k] = v; }, getAttribute(k) { return this.a[k]; }, querySelector: at }), hov = s => { for (const c in el) delete el[c]; const svg = { viewBox: { baseVal: { width: 464 } }, getAttribute: k => (k === 'data-pts' ? /data-pts='([^']*)'/.exec(s)[1] : null), querySelector: at };
      ctx.__ov = { ownerSVGElement: svg, getBoundingClientRect: () => ({ left: 0, width: 100 }), getAttribute: k => ({ x: 40, width: 400 })[k] }; run('bChartHover({clientX:100},__ov)'); return ['.bch', '.bch2', '.bch3'].map(c => (el[c].style.visibility === 'visible' ? el[c].a.cy : null)).concat(['.bctd', '.bctr', '.bcts', '.bctu'].map(c => el[c].textContent), el['.bctbg'].a.height); };
    const three = draw([[5, 6], [3, 4], [1, 2]], { cw: 464, h: 252 }), p = JSON.parse(/data-pts='([^']*)'/.exec(three)[1])[1]; out.hover = [hov(three), [p.y, p.sy, p.uy]]; out.hover2 = hov(draw([[5, 6], [3, 4], [1, null]], { cw: 464, h: 252 })); run('bChartLeave(__ov)'); out.left = ['.bch', '.bch2', '.bch3', '.bct'].map(c => el[c].style.visibility);
    return out; });
  // each card's own number formats on made-up values of every size: the axis' steps read as they are drawn (even), users are whole
  await step('axis', () => { set({}); run('__bt=bTrendChart; __o={}; bTrendChart=(m,v,o)=>{ __o[o.idp]=o; return __bt(m,v,o); }; trioHtml(); bTrendChart=__bt; 1');
    let z = 11; const rnd = () => (z = z * 48271 % 2147483647) / 2147483647, out = {}, num = l => parseFloat(l.replace(/[^\d.]/g, '')) * (/M/.test(l) ? 1e6 : /k/.test(l) ? 1e3 : 1);
    const look = (id, a, b, pn) => { ctx.__v = [a, b, a, b]; const s = run(`(x=>x.g||x)(bTrendChart(['2026-01-01','2026-01-02','2026-01-03','2026-01-04'],__v,Object.assign({},__o['trio${id}'],{lines:[],shade:null,tl:null,cw:400,panes:null,pane:${pn ? '{h:90,mL:0}' : 'null'}})))`);
      return [[...s.matchAll(/text-anchor="end" font-size="11" fill="#8496b5">([^<-]*)</g)].map(m => m[1]).filter(l => !/ Jan/.test(l)), (/fill="#eaf6ff"[^>]*>([^<]*)</.exec(s) || [])[1]]; };
    for (const [id, top, pn] of [['dau', 6], ['d1', 1.9], ['rev', 5], ['dau', 6, 1], ['rev', 5, 1]]) { const bad = []; let part = 0;   // (pn: one line of a card of several)
      for (let n = 0; n < 300; n++) { const a = Math.pow(10, rnd() * (top + 1) - 1), b = a * (1 + rnd() * rnd()), [t, e] = look(id, a, b, pn), v = t.map(num), d = v.slice(1).map((x, i) => x - v[i]);
        if (d.some(x => Math.abs(x - d[0]) > 1e-6 * v[v.length - 1])) bad.push(t.join(' ')); part += /\.\d+$/.test(e); }
      out[id + (pn ? '_pane' : '')] = [bad.length, bad.slice(0, 3), part]; }
    out.see = [look('dau', 1050.4, 1899.6), look('dau', 2050, 2270), look('rev', 12020, 12960), look('d1', 17.3, 18.6), look('dau', 60.3, 79.9)]; return out; });
  process.stdout.write(JSON.stringify({ errors, rep }));
})().catch(e => { errors.push('MAIN ' + (e.stack || e.message)); process.stdout.write(JSON.stringify({ errors, rep })); });
