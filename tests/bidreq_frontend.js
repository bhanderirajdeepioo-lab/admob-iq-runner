// 📡 Meta revenue / AdMob revenue tiles + the Ad units · mediation page behind them (frontend/index.html) — the page side, run
// for real: the dashboard script (the page's largest <script>) in a node vm with stub browser globals, on the SYNTHETIC
// dashboard + mediation file + ad units file tests/test_bidreq_frontend.py writes (made-up apps, units, source ids and
// counts — no real data). It reports raw HTML / values; the test parses and asserts them (expected numbers by hand):
//   * bqWin: the Period guard (and its request sums) for many windows, its states (the file on its way / failed / nothing
//     for the Period / a Period day the file lacks / no "AdMob Network" source / a stale file) and its cache;
//   * the two Overview revenue tiles (Meta · AdMob Estimated earnings; All apps or an app): texts, titles, the tap into the
//     page (All apps: "Apps →"; an app with its ad units file: "Units →"; the keyboard), the developer copy's read-only
//     tiles, INR view and in-place repaint (bqOvPaint) once the file lands; the Overview's tile row;
//   * the page's app list (per Period, an app picked, INR, a build without DATA.bqu_sum, the developer copy, the states);
//   * an app's ad units card (per Period, INR, a v 1 file, the developer copy, its states, the tap into an app);
//   * loadMED / bquLoad (one fetch for several callers, a new build, a failure, a late answer), show('overview') /
//     show('bidreq'), the screen's wiring (title, hub drill, Back step), the hub keeping the screen on an app pick.
// Prints ONE JSON report; tests/test_bidreq_frontend.py asserts on it.
//   usage: node bidreq_frontend.js <script.js> <fixture.json>      (the test runs it with LC_ALL=en_US.UTF-8)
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
const SCREEN = { id: 'overview' };
const LIST = mk('section'); LIST.dataset.screen = 'bidreq';
const QSA = {};                                   // selector → the elements a step puts "on the page"
const document = new Proxy({
  createElement: mk, body: mk('body'), head: mk('head'), documentElement: mk('html'),
  querySelector: sel => (sel === '.screen.on' ? { dataset: { screen: SCREEN.id } } : sel === '.screen[data-screen=bidreq]' ? LIST : null),
  querySelectorAll: sel => QSA[sel] || [], getElementById: () => mk('div'), addEventListener() {}, removeEventListener() {},
}, { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const b = {}; return { getItem: k => (k in b ? b[k] : null), setItem: (k, v) => { b[k] = String(v); }, removeItem: k => { delete b[k]; } }; };
// the page's fetch: mediation_daily.json answers from the fixture (or fails / waits, as a step asks); everything else never settles
const NET = { calls: 0, mode: 'ok', body: null, held: [] };
const BQN = [];                 // 📡 every ad units file request waits here until the test answers it (in any order)
function fetchStub(url) {
  if (String(url).indexOf('bqu_') === 0) return new Promise((res, rej) => BQN.push({ url: String(url),
    ok: body => res({ ok: true, arrayBuffer: () => Promise.resolve(new TextEncoder().encode(JSON.stringify(body)).buffer) }),
    fail: () => rej(new TypeError('synthetic network error')) }));
  if (String(url).indexOf('mediation_daily.json') !== 0) return new Promise(() => {});
  NET.calls++;
  const answer = () => (NET.mode === 'fail' ? Promise.reject(new TypeError('synthetic network error'))
    : Promise.resolve({ ok: NET.mode !== '404', json: () => Promise.resolve(JSON.parse(JSON.stringify(NET.body))) }));
  if (NET.mode === 'hold') return new Promise((res, rej) => NET.held.push(() => { NET.mode = 'ok'; answer().then(res, rej); }));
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
ctx.__FX = FX; NET.body = FX.med;
const tick = async () => { for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r)); };
const rep = {};
const step = async (name, f) => { try { rep[name] = await f(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
const reset = (dash, app, range) => run(`DATA=JSON.parse(JSON.stringify(__FX[${JSON.stringify(dash)}])); window.__ax=null; RANGE=${JSON.stringify(range)};
  RCUSTOM={from:'',to:''}; APP=${JSON.stringify(app)}; CURVIEW=null; window.__DEV_VIEW__=false; 1`);
const loadFile = () => run(`MED=JSON.parse(JSON.stringify(__FX.med)); MEDB=medBuild(); MEDERR=false; MEDLOADING=false; MEDCB=[]; 1`);
const noFile = (extra) => run(`MED=null; MEDB=null; MEDERR=false; MEDLOADING=false; MEDCB=[]; ${extra || ''} 1`);
const J = v => JSON.parse(run(`JSON.stringify(${v})`));
const tiles = () => J(`['meta','admob'].map(k=>revTile(k))`);
// Demo Gallery's ad units file in hand (fx: the fixture's key — 'bqu' v 2, 'bqu1' the same as v 1)
const units = (fx) => run(`DATA.bqu={'Demo Gallery':'bqu_x.json.gz'}; BQU={'Demo Gallery':{st:'ok', b:medBuild(), d:JSON.parse(JSON.stringify(__FX[${JSON.stringify(fx || 'bqu')}]))}}; 1`);

(async () => {
  await step('wiring', () => J(`{title:TITLES.bidreq, drill:HUB_DRILL.bidreq, render:String(render).indexOf('root.append(renderBidReq())')>=0}`));
  // ── the guard (and its sums), for every window the tests name ──
  await step('win', () => {
    reset('dash', '', 'all'); loadFile();
    const o = {};
    for (const [k, w] of Object.entries(FX.windows)) o[k] = J(`bqWin(${JSON.stringify(w)})`);
    return o;
  });
  await step('states', () => {
    reset('dash', '', 'yesterday');
    const o = {};
    noFile(); o.notYet = J('bqWin(curWinArr())');
    run('MEDLOADING=true;'); o.loading = J('bqWin(curWinArr())');
    run('MEDLOADING=false; MEDERR=true;'); o.failed = J('bqWin(curWinArr())');
    run('MEDERR=false; MED={dates:[],names:{},by_app:{}}; MEDB=medBuild();'); o.empty = J('bqWin(curWinArr())');
    loadFile(); o.noWin = J('bqWin([])');
    o.before = J(`bqWin(['2025-12-31','2026-01-01'])`);        // starts before the file: "—", not the part inside it
    o.after = J(`bqWin(['2026-01-11'])`);                      // after it, same build: nothing for it
    o.gapIn = J(`bqWin(${JSON.stringify(FX.gapIn)})`);         // a day inside its range that it lacks: "—", never a part-sum
    run(`MEDB='an older build';`); o.afterStale = J(`bqWin(['2026-01-11'])`);   // after it, an older build's file: on its way
    run(`MEDERR=true;`); o.afterStaleFailed = J(`bqWin(['2026-01-11'])`);
    o.staleCovered = J(`bqWin(curWinArr())`);                  // an older build's file that has every day: its numbers
    loadFile(); run(`MEDB='an older build';`);                 // its last day was that build's partial day: never a whole one
    o.staleLastDay = J(`bqWin([MED.dates[MED.dates.length-1]])`); o.staleWeek = J(`bqWin(${JSON.stringify(FX.windows.w7)})`);
    run(`MEDERR=true;`); o.staleLastDayFailed = J(`bqWin([MED.dates[MED.dates.length-1]])`);
    loadFile(); run(`MED.names={};`); o.noSource = J('bqWin(curWinArr())');
    loadFile(); run(`Object.keys(MED.names).forEach(k=>{ if(/meta/i.test(MED.names[k])) delete MED.names[k]; });`);
    o.noMeta = J('bqWin(curWinArr())');
    loadFile(); run(`Object.keys(MED.names).forEach(k=>{ MED.names[k]=' '+MED.names[k].toUpperCase()+' '; });`);
    o.namesCase = J('bqWin(curWinArr())');
    loadFile();
    return o;
  });
  await step('cache', () => {                                   // no hand reset: a new file / another Period is never read from the cache
    reset('dash', '', 'yesterday'); loadFile();
    const o = { first: J(`bqWin(['2026-01-09']).t`), other: J(`bqWin(['2026-01-06']).t`), again: J(`bqWin(['2026-01-09']).t`) };
    run(`(()=>{ const m=JSON.parse(JSON.stringify(MED)); Object.values(m.by_app).forEach(s=>Object.values(s).forEach(rs=>rs.forEach(r=>{ r[3]*=2; r[4]*=2; }))); MED=m; })()`);
    o.newFile = J(`bqWin(['2026-01-09']).t`);
    return o;
  });
  // ── the tiles ──
  await step('tiles', () => {
    const o = {};
    for (const r of ['today', 'yesterday', '7d', 'all']) { reset('dash', '', r); loadFile(); o['all|' + r] = { t: tiles(), label: run('curWinLabel()'), win: J('curWinArr()') }; }
    for (const a of FX.apps) { reset('dash', a, '7d'); loadFile(); o['app|' + a] = { t: tiles(), label: run('curWinLabel()') }; }
    reset('dash', '', '7d'); noFile('MEDLOADING=true;'); o.loading = { t: tiles(), label: run('curWinLabel()') };
    run('MEDLOADING=false; MEDERR=true;'); o.failed = { t: tiles(), label: run('curWinLabel()') };
    run('MEDERR=false; MED={dates:[],names:{},by_app:{}}; MEDB=medBuild();'); o.empty = { t: tiles(), label: run('curWinLabel()') };
    loadFile(); run(`MED.names={};`); o.noSource = { t: tiles(), label: run('curWinLabel()') };
    // the developer copy: its tiles as they were (read-only), All apps and an app with its ad units file
    for (const a of ['', 'Demo Gallery']) { reset('dash', a, '7d'); loadFile(); run('window.__DEV_VIEW__=true'); o['dev|' + a] = { t: tiles(), label: run('curWinLabel()') }; run('window.__DEV_VIEW__=false'); }
    loadFile();
    return o;
  });
  // the tile's own keyboard handler (its onkeydown text), run: Enter and Space open the page, another key does nothing
  await step('keys', () => {
    reset('dash', '', '7d'); loadFile();
    const code = (/onkeydown="([^"]*)"/.exec(run(`revTile('admob')`)) || [])[1] || '';
    return J(`(()=>{ const keep=bqOpen, o={open:0, prevented:0}; bqOpen=()=>{ o.open++; };
      try{ const f=new Function('event', ${JSON.stringify(code)}); for(const key of ['Enter',' ','a','Tab']) f({key, preventDefault(){ o.prevented++; }}); }
      finally{ bqOpen=keep; } return o; })()`);
  });
  await step('inr', () => { reset('dash', '', '7d'); loadFile(); run(`CURVIEW='INR'`); const t = tiles(), sym = run('csym()'); run(`CURVIEW=null`); return { t, sym }; });
  await step('repaint', () => {                                 // the file landed: each tile on the page is redrawn in place
    reset('dash', '', 'yesterday'); loadFile();
    const el = k => { const e = mk('div'); e.dataset.mk = k; e._o = null; Object.defineProperty(e, 'outerHTML', { get: () => e._o || '', set: v => { e._o = String(v); } }); return e; };
    const a = el('meta'), b = el('admob'); QSA['.mk-kpi[data-mk]'] = [a, b];
    run('bqOvPaint()'); delete QSA['.mk-kpi[data-mk]'];
    return { meta: a._o, admob: b._o, want: tiles() };
  });
  await step('overview', () => {
    const o = {};
    for (const dash of ['dash', 'dashAds']) {
      reset(dash, '', '7d'); loadFile();
      const h = run('renderOverview().innerHTML');
      const row = /<div class="ov-kpi row ([^"]*)">([\s\S]*?)<\/div>\s*<div class="ov-note/.exec(h);
      o[dash] = { cls: row ? row[1] : null, labels: [...(row ? row[2] : '').matchAll(/<div class="l">([^<]*)<\/div>/g)].map(m => m[1]),
        mk: (h.match(/data-mk="/g) || []).length };
    }
    return o;
  });
  // ── the page: the app list ──
  await step('list', () => {
    const o = {};
    for (const r of ['yesterday', '7d', 'all']) { reset('dash', '', r); loadFile(); o[r] = run('bqHtml()'); }
    for (const a of ['Tiny Notes', 'Quiet App', 'Demo Gallery']) { reset('dash', a, '7d'); loadFile(); o['app|' + a] = run('bqHtml()'); }
    reset('dash', '', '7d'); loadFile(); run(`CURVIEW='INR'`); o.inr = run('bqHtml()'); run(`CURVIEW=null`);
    // 💱 a month table (1–10 Jan at ₹99, the dashboard's today rate 90): the list's revenue at the month rate
    reset('dash', '', '7d'); loadFile(); run(`DATA.fx_month={v:1,r:{'2026-01':99},src:{'2026-01':'finance'},prov:'2026-01'}; CURVIEW='INR'`);
    o.inrFx = run('bqHtml()'); run(`CURVIEW=null; delete DATA.fx_month`);
    reset('dashOld', '', '7d'); loadFile(); o.old = run('bqHtml()');            // a build before DATA.bqu_sum: N/M "—"
    reset('dash', '', '7d'); loadFile(); run('window.__DEV_VIEW__=true'); o.dev = run('bqHtml()'); run('window.__DEV_VIEW__=false');
    reset('dash', '', '7d'); noFile('MEDLOADING=true;'); o.loading = run('bqHtml()');
    run('MEDLOADING=false; MEDERR=true;'); o.failed = run('bqHtml()');
    run('MEDERR=false; MED={dates:[],names:{},by_app:{}}; MEDB=medBuild();'); o.empty = run('bqHtml()');
    loadFile(); run(`MED.names={};`); o.noSource = run('bqHtml()');
    // a file day on which only other sources have rows: the Period has data, but no AdMob / Meta row
    loadFile(); run(`MED.by_app={'Demo Gallery':{[${JSON.stringify(FX.other)}]:[[0,1000000,50,100,1111]]}};`);
    o.noRows = run(`(()=>{ const keep=curWinArr; curWinArr=()=>[MED.dates[0]]; try{ return bqHtml(); } finally { curWinArr=keep; } })()`);
    loadFile();
    return o;
  });
  // N/M straight from DATA.bqu_sum for named windows (Tiny Notes: a run on a day the Period skips; Period order)
  await step('nm', () => {
    reset('dash', '', '7d');
    const o = {};
    for (const [k, w] of Object.entries(FX.nmWindows)) o[k] = J(`['Demo Gallery','Puzzle Quest','Alpha Tools','Tiny Notes','Echo Radio'].map(a=>bqNM(a,${JSON.stringify(w)}))`);
    reset('dashOld', '', '7d'); o.old = J(`bqNM('Demo Gallery',curWinArr())`);
    return o;
  });
  // ── the page: an app's ad units card ──
  await step('units', () => {
    const o = {};
    for (const r of ['yesterday', '7d', 'all']) { reset('dash', 'Demo Gallery', r); loadFile(); units(); o[r] = run('bqHtml()'); }
    reset('dash', 'Demo Gallery', '7d'); loadFile(); units(); run(`CURVIEW='INR'`); o.inr = run('bqHtml()'); run(`CURVIEW=null`);
    reset('dash', 'Demo Gallery', '7d'); loadFile(); units(); run(`DATA.fx_month={v:1,r:{'2026-01':99},src:{'2026-01':'finance'},prov:'2026-01'}; CURVIEW='INR'`);
    o.inrFx = run('bqHtml()'); run(`CURVIEW=null; delete DATA.fx_month`);
    reset('dash', 'Demo Gallery', 'yesterday'); loadFile(); units('bqu1'); o.v1 = run('bqHtml()');
    reset('dash', 'Demo Gallery', 'yesterday'); loadFile(); units(); run('window.__DEV_VIEW__=true'); o.dev = run('bqHtml()'); run('window.__DEV_VIEW__=false');
    reset('dash', 'Demo Gallery', 'yesterday'); loadFile(); units();
    run(`BQU={'Demo Gallery':{st:'load', b:medBuild()}}; 1`); o.loading = run('bqHtml()');
    run(`BQU={'Demo Gallery':{st:'err', b:medBuild()}}; 1`); o.failed = run('bqHtml()');
    units(); run(`delete DATA.bqu; 1`); o.noPointer = run('bqHtml()');
    units(); noFile(); o.gapPeriod = run('bqHtml()');           // a Period the list cannot answer (here: its file not in): no card
    loadFile(); units(); run(`BQU['Demo Gallery'].d.units={}; 1`); o.nothing = run('bqHtml()');
    reset('dash', '', 'yesterday'); loadFile(); units(); o.allApps = run('bqHtml()');   // All apps: no card, rows open their app
    return o;
  });
  // ── the loader ──
  await step('loader', async () => {
    reset('dash', '', '7d'); noFile('__n={a:0,b:0};');
    const o = {};
    NET.calls = 0; NET.mode = 'hold';
    run(`loadMED(()=>__n.a++); loadMED(()=>__n.b++); 1`);                                   // two callers, one fetch in flight
    o.inFlight = { calls: NET.calls, waiting: run('MEDCB.length'), loading: run('MEDLOADING') };
    NET.held.splice(0).forEach(f => f()); await tick();
    o.landed = { calls: NET.calls, n: J('__n'), medb: run('MEDB'), build: run('medBuild()'), err: run('MEDERR'), waiting: run('MEDCB.length') };
    run(`loadMED(()=>__n.a++); 1`); await tick();                                          // same build: no fetch, called back at once
    o.cached = { calls: NET.calls, n: J('__n') };
    run(`DATA.generated_at='2026-01-10T07:00:00Z'; loadMED(()=>__n.b++); 1`);              // a new build: fetched again
    o.newBuildCalls = NET.calls; await tick();
    o.newBuild = { calls: NET.calls, n: J('__n'), medb: run('MEDB') };
    NET.mode = 'fail'; run(`DATA.generated_at='2026-01-10T08:00:00Z'; loadMED(()=>__n.a++); 1`); await tick();   // a failure: called back, old file kept
    o.failed = { calls: NET.calls, n: J('__n'), err: run('MEDERR'), kept: run('!!MED&&MED.dates.length'), medb: run('MEDB'), loading: run('MEDLOADING') };
    NET.mode = 'ok'; run(`loadMED(()=>__n.b++); 1`); await tick();                        // the next ask tries again
    o.retry = { calls: NET.calls, n: J('__n'), err: run('MEDERR'), medb: run('MEDB') };
    // a newer build lands while the file is on its way: the waiting caller is answered with the newer build's file
    NET.mode = 'hold'; run(`DATA.generated_at='2026-01-10T09:00:00Z'; loadMED(()=>__n.a++); DATA.generated_at='2026-01-10T10:00:00Z'; 1`);
    const c0 = NET.calls; NET.held.splice(0).forEach(f => f()); await tick();
    o.race = { fetches: NET.calls - c0 + 1, n: J('__n'), medb: run('MEDB'), loading: run('MEDLOADING'), waiting: run('MEDCB.length') };
    NET.mode = '404'; run(`DATA.generated_at='2026-01-10T11:00:00Z'; loadMED(()=>__n.a++); 1`); await tick();     // no file: an empty one, as before
    o.missing = { calls: NET.calls, dates: run('MED.dates.length'), err: run('MEDERR') };
    NET.mode = 'ok';
    return o;
  });
  // ── the page's own show('overview'): the file once the Overview really is on screen ──
  await step('ovFetch', async () => {
    reset('dash', '', '7d'); noFile(); run('HUB.on=false;'); NET.mode = 'ok';
    const o = {};
    SCREEN.id = 'overview'; NET.calls = 0; run(`show('overview')`); await tick();
    o.onOverview = { calls: NET.calls, med: run('!!MED') };
    noFile(); NET.calls = 0; run(`show('overview')`); SCREEN.id = 'review'; await tick();   // render() passing through it: the real screen is another
    o.passThrough = { calls: NET.calls, med: run('!!MED') };
    loadFile(); SCREEN.id = 'bidreq'; LIST._h = ''; NET.calls = 0; run(`show('bidreq')`); await tick();   // the list shown: painted
    o.showList = { rows: ((LIST._h.split('<tbody>')[1] || '').match(/<tr(?:>| class="clk")/g) || []).length, total: LIST._h.indexOf('<tr class="dw-tot">') >= 0, calls: NET.calls };
    SCREEN.id = 'overview';
    return o;
  });
  // ── the list's screen: shown, Back step, left (who asked show() for what) ──
  await step('screen', async () => {
    reset('dash', '', '7d'); loadFile(); run('HUB.on=false; HB.st=[]; HB.mute=0;');
    const o = {};
    SCREEN.id = 'overview';
    run(`show=(id)=>{ __shown=id; }; 1`);
    run('bqOpen()'); o.open = { shown: run('__shown'), steps: run(`HB.st.map(x=>x.tag).join(',')`) };
    SCREEN.id = 'bidreq';
    run('bqUndo()'); o.undo = run('__shown');
    run('bqClose()'); o.close = { shown: run('__shown'), steps: run(`HB.st.map(x=>x.tag).join(',')`) };
    run('bqOpen()'); SCREEN.id = 'alerts'; run('bqLeft()'); await tick(); o.left = run(`HB.st.map(x=>x.tag).join(',')`);
    run('HUB.on=true; HB.st=[]; bqOpen()'); o.hubSteps = run(`HB.st.map(x=>x.tag).join(',')`); run('HUB.on=false;');
    SCREEN.id = 'bidreq'; LIST._h = ''; noFile(); NET.mode = 'ok';
    run('bqPaint()'); o.paintFirst = LIST._h.indexOf('load ho raha hai') >= 0; await tick();
    o.paintAfter = LIST._h.indexOf('<tr class="dw-tot">') >= 0;
    return o;
  });
  // ── 📡 the ad units file's load: a newer build's request wins whatever the order its answers land in; a failure ──
  await step('bquLoad', async () => {
    reset('dash', 'Demo Gallery', 'yesterday'); loadFile(); BQN.length = 0;
    run(`DATA.bqu={'Demo Gallery':'bqu_x.json.gz'}; DATA.generated_at='B1'; BQU={}; window.__cb=0; bquLoad('Demo Gallery',()=>{ __cb++; }); 1`);
    run(`DATA.generated_at='B2'; bquLoad('Demo Gallery',()=>{ __cb++; }); 1`);
    const urls = BQN.map(x => x.url);
    BQN[1].ok({ v: 2, tag: 'new' }); await tick();
    BQN[0].ok({ v: 2, tag: 'old' }); await tick();                 // the older build's answer lands last
    const o = { urls, kept: J(`{b:BQU['Demo Gallery'].b, st:BQU['Demo Gallery'].st, tag:BQU['Demo Gallery'].d.tag}`), cb: run('__cb') };
    BQN.length = 0; run(`DATA.generated_at='B3'; bquLoad('Demo Gallery',()=>{}); 1`); BQN[0].fail(); await tick();
    o.failed = J(`{b:BQU['Demo Gallery'].b, st:BQU['Demo Gallery'].st}`);
    run(`BQU={}; 1`);
    return o;
  });
  // ── ✨ the hub: an app picked on the Ad units screen keeps it (its ad units follow the app); elsewhere and a hub step as before ──
  await step('hubApp', () => {
    reset('dash', '', 'yesterday'); loadFile();
    run(`HUB.on=true; HUB.inHub=true; HUB.tab='overview'; window.__shown=[]; window.__show0=show; window.__render0=render; show=x=>{ __shown.push(x); }; render=()=>{}; 1`);
    const prev = SCREEN.id;
    SCREEN.id = 'bidreq'; run(`setApp('Demo Gallery')`); const onBid = J('__shown');
    SCREEN.id = 'overview'; run(`__shown=[]; setApp('')`); const elsewhere = J('__shown');
    // a hub step that sets its own tab (hubGo: a tab, the ←, Back / Forward) lands on that tab's page, never the list
    SCREEN.id = 'bidreq'; run(`__shown=[]; APP=''; HUB.tab='overview'; hubGo('Demo Gallery','revenue')`);
    const goRev = { shown: J('__shown'), want: J(`hubHost('revenue','Demo Gallery')`), tab: J('HUB.tab') };
    SCREEN.id = 'bidreq'; run(`__shown=[]; APP='Demo Gallery'; HUB.tab='overview'; hubGo('','overview')`);
    const goOv = { shown: J('__shown'), want: J(`hubHost('overview','')`) };
    SCREEN.id = prev; run(`show=__show0; render=__render0; HUB.on=false; HUB.inHub=false; APP=''; 1`);
    return { onBid, elsewhere, goRev, goOv };
  });
  // ── 📈 the card's daily graph: its days, its series (All ad units / a unit), the card with it, a pick ──
  await step('chart', () => {
    const o = {}, D = JSON.stringify(['2026-01-03', '2026-01-04', '2026-01-05']);   // 4 Jan: a day the file lacks
    reset('dash', 'Demo Gallery', 'yesterday'); loadFile(); units(); run(`for(const k in BQSEL) delete BQSEL[k]; 1`);
    o.days = J('bqcDays(curWinArr())');
    o.days7 = J(`bqcDays(${JSON.stringify(FX.windows.w7)})`);
    o.days30 = J(`bqcDays(Array.from({length:30},(_,i)=>'d'+i))`);
    o.ticks = J(`[0, 0.25, 12.5, 125, 1250, 12500, 2500000, 25000000].map(bqcK)`);   // a half-way tick is never rounded off
    const ser = (u, days) => J(`bqcSeries(BQU['Demo Gallery'].d, ${days || 'bqcDays(curWinArr())'}, ${JSON.stringify(u)})`);
    o.ser = {};
    for (const u of ['', 'u02', 'u03', 'u05', 'u09', 'u10', 'u12', 'u13', 'u14']) o.ser[u || 'all'] = ser(u);
    o.gap = ser('', D);
    o.html = run('bqHtml()');                                          // Yesterday, All ad units
    for (const [k, u] of [['u02', 'u02'], ['noMeta', 'u03'], ['nothing', 'u10']]) { run(`BQSEL['Demo Gallery']=${JSON.stringify(u)}`); o[k] = run('bqHtml()'); }
    run(`BQSEL['Demo Gallery']='u05'`); o.gone = { html: run('bqHtml()'), sel: J(`BQSEL['Demo Gallery']`) };   // no request Yesterday: All again
    run(`RANGE='all'; window.__ax=null; 1`); o.back = run('bqHtml()');   // a Period with its requests again: its graph again
    run(`RANGE='yesterday'; window.__ax=null; BQSEL['Demo Gallery']=''; 1`);
    // the units file lists only the days its app had a row: 8 and 9 Jan cut from it (the app earned nothing), the mediation
    // file (the same build) has them → $0 those days, never a gap; a units file of another build: a gap
    run(`BQU['Demo Gallery'].d=(d=>{ d.dates=d.dates.slice(0,6); Object.values(d.units).forEach(x=>Object.keys(x.s).forEach(k=>{ x.s[k]=x.s[k].filter(c=>c[0]<6); })); return d; })(JSON.parse(JSON.stringify(__FX.bqu))); RANGE='7d'; window.__ax=null; 1`);
    o.more = { html: run('bqHtml()'), ser: J('[BQCH.days, BQCH.a, BQCH.m]') };
    run(`BQU['Demo Gallery'].b='an older build'; 1`); o.moreStale = J('(bqHtml(), [BQCH.days, BQCH.a, BQCH.m])');
    units(); run(`RANGE='yesterday'; window.__ax=null; 1`);
    // a longer axis: the last 28 of its days up to the Period's end
    o.days40 = J(`(()=>{ window.__ax=Array.from({length:40},(_,i)=>new Date(Date.UTC(2025,10,1)+i*864e5).toISOString().slice(0,10)); const ax=__ax, r=[ax, bqcDays([ax[39]]), bqcDays([ax[20]]), bqcDays(ax.slice(5,9))]; window.__ax=null; return r; })()`);
    // labels never overlap: dates with their year on a phone; the biggest day's value next to the last day's
    const C1 = '{W:380,H:140,ml:46,mr:10,mt:20,mb:22}', d28 = JSON.stringify(Array.from({ length: 28 }, (_, i) => '2026-01-' + String(i + 1).padStart(2, '0')));
    o.xPhone = run(`bqcSvg(${JSON.stringify(Array.from({ length: 8 }, (_, i) => '2025-01-0' + (i + 1)))}, [1,2,3,4,5,6,7,8], 'a', ${C1})`);
    o.vNear = run(`bqcSvg(${d28}, Array(25).fill(10).concat([100,98,98.5]), 'a', ${C1})`);   // rising into the last day: both labels above
    o.vNearFall = run(`bqcSvg(${d28}, Array(25).fill(10).concat([100,99,98.5]), 'a', ${C1})`);   // falling into it: the last one under its dot
    o.vFar = run(`bqcSvg(${d28}, [100].concat(Array(26).fill(10), [98.5]), 'a', ${C1})`);
    run(`DATA.fx_month={v:1,r:{'2026-01':99},src:{'2026-01':'finance'},prov:'2026-01'}; CURVIEW='INR'`);
    o.inr = { ser: ser('u03', `['2026-01-09']`), html: run('bqHtml()') };
    run(`CURVIEW=null; delete DATA.fx_month`);
    // the readout: the first day and the last (its default)
    run('bqHtml()'); o.read = J(`[bqcRead(0), bqcRead(BQCH.days.length-1)]`);
    // 👆 the pointer's day: its dot and value next to it on each graph (AdMob scale 0 … $40, Meta 0 … $10 here)
    o.wire = (() => {
      const rec = () => ({ at: {}, setAttribute(a, v) { this.at[a] = String(v); }, getAttribute(a) { return a in this.at ? this.at[a] : null; }, textContent: '' });
      const fake = (k, lo, top) => { const line = rec(), g = rec(), c = rec(), t = rec(); g.querySelector = s => (s === 'circle' ? c : s === 'text' ? t : null);
        return { line, g, c, t, svg: { classList: { contains: x => x === k }, getAttribute: a => (a === 'data-lo' ? String(lo) : a === 'data-top' ? String(top) : null),
          querySelector: s => (s === 'line.x' ? line : s === 'g.hv' ? g : null), getBoundingClientRect: () => ({ left: 0, width: 720 }) } }; };
      const A = fake('a', 0, 40), M = fake('m', 0, 10), BOX = { cls: new Set(), classList: { toggle(c, on) { if (on) BOX.cls.add(c); else BOX.cls.delete(c); } } }, RO = { innerHTML: '' };
      const gid0 = document.getElementById; document.getElementById = id => (id === 'bqc' ? BOX : id === 'bqc-ro' ? RO : gid0(id)); QSA['#bqc svg'] = [A.svg, M.svg];
      const snap = () => ({ box: [...BOX.cls], ro: RO.innerHTML, a: { line: { ...A.line.at }, g: A.g.at.visibility, c: { ...A.c.at }, t: A.t.textContent, ta: { ...A.t.at } },
        m: { line: { ...M.line.at }, g: M.g.at.visibility, c: { ...M.c.at }, t: M.t.textContent } });
      const ev = j => ({ currentTarget: { ownerSVGElement: A.svg }, clientX: 54 + 656 * j / 7 });
      const out = {};
      try {
        run('bqHtml()'); ctx.__ev = ev(7); run('bqcHov(__ev)'); out.last = snap();
        ctx.__ev = { currentTarget: { ownerSVGElement: A.svg }, clientX: 2 }; run('bqcHov(__ev)'); out.yaxis = snap();   // over the y axis: the first day
        run('BQCH.a[3]=null; BQCH.m[3]=null'); ctx.__ev = ev(3); run('bqcHov(__ev)'); out.gap = snap();   // a day without data
        run('bqcHov()'); out.leave = snap();
      } finally { document.getElementById = gid0; delete QSA['#bqc svg']; delete ctx.__ev; }
      return out; })();
    o.hv = J(`(()=>{ const C=BQCH; return { a0: bqcHvAt(C,C.a,0,0,40), a7: bqcHvAt(C,C.a,7,0,40), m7: bqcHvAt(C,C.m,7,0,10),
      atTop: bqcHvAt(C,C.a.map(()=>40),3,0,40), gap: bqcHvAt(C,[1,null,1,1,1,1,1,1],1,0,40), days: [bqcDay('2026-01-10'), bqcDay('2026-01-09')],
      fall: bqcHvAt(C,C.a,1,0,40) }; })()`);
    o.fall = run(`bqcSvg(${JSON.stringify(Array.from({ length: 28 }, (_, i) => '2026-01-' + String(i + 1).padStart(2, '0')))}, Array(26).fill(50).concat([100,40]), 'a', {W:720,H:150,ml:54,mr:10,mt:20,mb:22})`);
    o.wbr = (run(`BQU['Demo Gallery'].d.units.u02.n='inter_exit_2'; 1`), run('bqHtml()'));
    units();
    // a pick: the card drawn again on the screen, the page kept where it was
    SCREEN.id = 'bidreq'; LIST._h = '';
    run(`window.__keep=[]; const _p=bqListPaint; bqListPaint=()=>{ __keep.push(SP.keep); _p(); }; bqcPick('u01'); bqListPaint=_p; 1`);
    o.pick = { sel: J(`BQSEL['Demo Gallery']`), html: LIST._h, keep: J('__keep') };
    run(`bqcPick('')`); o.unpick = { sel: J(`BQSEL['Demo Gallery']`), html: LIST._h };
    SCREEN.id = 'overview';
    run('window.__DEV_VIEW__=true'); o.dev = run('bqHtml()'); run('window.__DEV_VIEW__=false');
    units('bqu1'); o.v1 = run('bqHtml()');
    run(`for(const k in BQSEL) delete BQSEL[k]; 1`);
    return o;
  });
  await step('bquNames', () => J(`['Meta Audience Network (bidding)','Meta Audience Network','AdMob Network Waterfall','AdMob Network','AppLovin (bidding)','AppLovin'].map(bquName)`));
  process.stdout.write(JSON.stringify({ errors, rep }));
})().catch(e => { errors.push('MAIN ' + (e.stack || e.message)); process.stdout.write(JSON.stringify({ errors, rep })); });
