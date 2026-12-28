// 💱 One $ → ₹ rate per month (DATA.fx_month) — the page side, run for real: the dashboard script (frontend/index.html's
// largest <script>) in a node vm with stub browser globals, on SYNTHETIC data made up here (made-up names, ids, money and
// rates — never a real one). Reports, for tests/test_fx_month_frontend.py:
//   * the helpers fxM / kR / kS (nearest earlier month, before the table its first, bad entries ignored, no table → today's);
//   * Overview in $ and ₹ on a 2-month table (rule A: revenue at each day's month rate, spend = the bill / month-dated $,
//     conversion value at its month in $), and the same data without the table (as before);
//   * 💰 Lifetime P/L by install month (rule B), the eCPM table row + tiles (rule C: one rate, % on USD);
//   * the texts (Overview note, Marketing ROAS head + 💱 line + the account split, the ₹/$ chip);
//   * Settings → 💱 $ rate · month wise: the table (admin / read-only / developer copy / no table), Edit, Save's payload
//     through the config save (POST /api/config/save: ONE change, never the file), the rate applied at once and kept
//     through a 5-minute DATA reload (FXOPS), two saves in a row, a bad number, Reset to source, no browser-token path;
//   * the report card's 30 / 60 / 90 days · lifetime · best, the forecast's budget planner, the ad units list's order.
// Prints ONE JSON report.   usage: node fx_month_frontend.js <script.js>
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath] = process.argv.slice(2);
const errors = [];
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
function mk(tag) {
  const el = { tagName: String(tag || 'div').toUpperCase(), dataset: {}, style: {}, className: '', _h: '', children: [],
    classList: { add() {}, remove() {}, contains: () => false, toggle() {} }, setAttribute() {}, getAttribute: () => null,
    appendChild(c) { el.children.push(c); return c; }, addEventListener() {}, removeEventListener() {},
    querySelector: () => null, querySelectorAll: () => [] };
  Object.defineProperty(el, 'innerHTML', { get: () => el._h, set: v => { el._h = String(v); } });
  return el;
}
const ELS = {};                                   // getElementById: the few elements a test hands the page
const document = new Proxy({ createElement: mk, body: mk('body'), head: mk('head'), documentElement: mk('html'),
  getElementById: id => ELS[id] || null, querySelector: () => null, querySelectorAll: () => [] },
  { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const b = {}; return { getItem: k => (k in b ? b[k] : null), setItem: (k, v) => { b[k] = String(v); }, removeItem: k => { delete b[k]; } }; };
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  document, localStorage: store(), sessionStorage: store(), navigator: any, history: any,
  location: { href: 'http://localhost/', search: '', hash: '', pathname: '/', origin: 'http://localhost', reload() {} },
  fetch: () => new Promise(() => {}), setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {}, matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: any, Response: any, Blob: any, AbortController: any,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean, RegExp,
  Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat, unescape, escape,
  encodeURIComponent, decodeURIComponent, btoa, atob, performance: { now: () => 0 }, getComputedStyle: () => any, innerWidth: 375,
  innerHeight: 812, scrollY: 0, scrollTo() {}, alert() {}, confirm: () => false, prompt: () => null,
  IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
};
ctx.window = ctx; ctx.self = ctx;
vm.createContext(ctx);
ctx.__ELS = ELS;
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx);
const J = JSON.stringify;

// ── the synthetic dashboard: 30 Jan – 2 Feb 2026 complete, 3 Feb = today (partial); today's rate $1 = ₹90; the month table
// Dec ₹70 (sheet) · Jan ₹60 (manual) · Feb ₹150 (finance, this month: provisional); a bad month and a bad rate the page skips.
// One app: $12 a day AdMob revenue, 10,000 impressions; ₹900 a day Google Ads (one rate: $10 = ₹900 ÷ 90; month dated:
// $15 in Jan = ₹900 ÷ 60, $6 in Feb = ₹900 ÷ 150); conversion value ₹270 a day ($3), its D0 ₹180 a day ($2).
const D = ['2026-01-30', '2026-01-31', '2026-02-01', '2026-02-02', '2026-02-03'];
const APP = 'Demo Gallery', AID = 'ca-app-pub-0000000000000001~1000000001';
const dated = d => (d < '2026-02' ? 15e6 : 6e6), obj = f => Object.fromEntries(D.map(d => [d, f(d)]));
const FXM = { v: 1, r: { '2025-12': 70, '2026-01': 60, '2026-02': 150, '2026-13': 80, '2025-11': 999 },
  src: { '2025-12': 'sheet', '2026-01': 'manual', '2026-02': 'finance' }, prov: '2026-02', fin_at: '2026-02-03T04:00:00Z',
  cfg: { sheet: { '2025-12': 70 }, manual: { '2026-01': 60 } } };
function dash(withTable) {
  return { currency: 'USD', usd_inr: 90, today_date: D[4], latest_complete: D[3], generated_at: D[4] + 'T06:00:00Z',
    apps_catalog: [{ app_id: AID, app_name: APP, rev: 48, account_id: 'pub-0000000000000001' }], app_icons: {}, app_store_ids: {},
    accounts: [{ account_id: 'pub-0000000000000001', label: 'Demo account', token: 'ok', apps: [1], last_sync: 'today' }],
    known_accounts: ['pub-0000000000000001'],
    apps: [{ name: APP, account: 'pub-0000000000000001', placements: 1, revenue: 1, avg_health: 70, platform: 'Android', ecpm: 1,
      change_pct: 0, at_risk: 0, declining: 0, health_dist: [1, 0, 0] }],
    alerts: { counts: { critical: 0, warning: 0, improving: 0 }, items: [] }, movers: { increasing: [], decreasing: [] },
    kpis: { apps: 1, accounts: 1, revenue: 0, ecpm: 0 },
    placements: [{ id: 'ca-app-pub-0000000000000001/1111111111', name: 'splash_open', app: APP, format: 'Banner',
      daily: D.map(d => [d, 12e6, 10000, 12000, 11000, 50]) }],
    roas: { configured: true, currency_src: 'INR', spend_fx: withTable ? 'month' : 'dated', unmatched_apps: [], unmatched_spend_usd: 0,
      by_app: { [APP]: { daily: obj(() => 10e6), daily_dated: obj(dated), installs_daily: obj(() => 10), convval_daily: obj(() => 3),
        convval_day1_daily: obj(() => 2), store_id: 'com.example.demo',
        campaigns: [{ id: 'c1', name: 'Demo one', status: 'ENABLED', cost_micros: 3600e6, account: '1110000001', account_name: 'Demo Ads' }] } } },
    ...(withTable ? { fx_month: JSON.parse(J(FXM)) } : {}) };
}
ctx.__DASH = { table: dash(true), none: dash(false) };
const set = (k, view) => `DATA=JSON.parse(JSON.stringify(__DASH[${J(k)}])); window.__ax=null; window.__DEV_VIEW__=false; RANGE='all';
  RCUSTOM={from:'',to:''}; APP=''; CURVIEW=${J(view)}; FXED=''; CFGST={reach:true,server_save:true,admin:true};
  for(const k in FXOPS) delete FXOPS[k]; FXOPV++;`;
const out = { errors, helpers: {}, ov: {}, roas: {}, pl: {}, ec: {}, chip: {}, settings: {}, save: {}, rc: {}, nd: {}, fc: {}, bq: {} };
const tryRun = (name, code, sink, key) => { try { sink[key || name] = run(code); } catch (e) { errors.push(name + ': ' + (e.stack || e.message).split('\n').slice(0, 3).join(' | ')); } };

// ── the helpers ──
tryRun('helpers', set('table', 'INR') + `JSON.stringify({on:fxOn(), m:['2026-01-15','2026-02-02','2025-12-31','2025-10-01','2026-03-05','2026-05-01','2026-01'].map(fxM),
  kInr:[kR('2026-01-10'),kR('2026-02-10'),kR('2025-12-01')], kSInr:kS('2026-01-10'),
  usd:(()=>{ CURVIEW='USD'; return {kR:kR('2026-01-10'), kS:[kS('2026-01-10'),kS('2026-02-10')], kNow:kNow()}; })(),
  none:(()=>{ DATA=JSON.parse(JSON.stringify(__DASH.none)); CURVIEW='INR'; return {on:fxOn(), m:fxM('2026-01-15'), kR:kR('2026-01-15'), kS:(CURVIEW='USD',kS('2026-01-15'))}; })()})`, out, 'helpers');
// no date / an unknown one → the newest month (kNow's "now"); a build without usd_inr: kR over cfx()'s own 83
tryRun('helpers2', set('table', 'INR') + `JSON.stringify({m:['',null,undefined,'soon','2026-1-5'].map(fxM),
  kNow:(()=>{ delete DATA.latest_complete; delete DATA.today_date; return kNow(); })(),
  no:(()=>{ delete DATA.usd_inr; return {cfx:cfx(), kR:kR('2026-01-10'), money:money(12*kR('2026-01-10'))}; })()})`, out, 'helpers2');

// ── Overview + Marketing ROAS in both views, with and without the table ──
for (const k of ['table', 'none']) for (const view of ['USD', 'INR']) {
  tryRun('ov ' + k + view, set(k, view) + 'renderOverview().innerHTML', out.ov, k + '|' + view);
  tryRun('roas ' + k + view, set(k, view) + 'renderRoas().innerHTML', out.roas, k + '|' + view);
}

// ── 💰 Lifetime P/L by install month (rule B): one install day in Jan, one in Feb; $ spend = the month-dated $ ──
const CO = J({ T: [0, 1, 3, 7, 14, 30, 60, 90, 180, 365], rows: [['2026-01-31', 100, 15, 900, 30], ['2026-02-01', 50, 6, 900, 12]], months: [] });
for (const k of ['table', 'none']) for (const view of ['USD', 'INR'])
  tryRun('pl ' + k + view, set(k, view) + `ROI._.set('CCY','INR'); ROI._.cohortPL(${CO})`, out.pl, k + '|' + view);
// an app's lifetime totals (G9: the build adds its revenue in ₹ at each day's month rate as a 4th element, with a table):
// $30 revenue, $15 spend = ₹900 billed, ₹1,800 at the month rates — All apps' "biggest loss" card prints revenue − spend
const ALLF = J({ v: 1, ccy: 'INR', T: [0, 1, 3, 7, 14, 30, 60, 90, 180, 365], life: [], life_till: null,
  apps: [{ app_id: AID, app: APP, ads: true, st: 'Normal', life: [30, 15, 900, 1800], r7: null, u7: null, r30: null }] });
for (const k of ['table', 'none']) for (const view of ['USD', 'INR'])
  tryRun('life ' + k + view, set(k, view) + `ROI._.setAll(${ALLF}); ROI._.hero('')`, out.pl, 'life|' + k + '|' + view);

// ── the eCPM table row + tiles (rule C): 27–31 Jan $10 a day, 1–2 Feb $12 a day, 10,000 impressions each; 3 Feb today ──
ctx.__EC = (() => { const d = dash(true); const days = ['2026-01-27', '2026-01-28', '2026-01-29', '2026-01-30', '2026-01-31', '2026-02-01', '2026-02-02', '2026-02-03'];
  d.placements[0].daily = days.map((x, i) => [x, i === 7 ? 1e6 : (x < '2026-02' ? 10e6 : 12e6), i === 7 ? 1000 : 10000, 12000, 11000, 50]); return d; })();
for (const view of ['USD', 'INR'])
  tryRun('ec ' + view, `DATA=JSON.parse(JSON.stringify(__EC)); window.__ax=null; EC.cache=null; RANGE='all'; APP=''; CURVIEW=${J(view)};
    (()=>{ const A=ecAgg(), W=ecWin(), r=ecRow(A.apps[${J(APP)}],W); return JSON.stringify({y:r.y,w7:r.w7,chg:r.chg,pct:r.pct,imp:r.imp,st:r.st,cfx:cfx(),kpis:ecKpis(A.pf,W,null)}); })()`, out.ec, view);

// ── the ₹ / $ chip ──
for (const k of ['table', 'none'])
  tryRun('chip ' + k, set(k, 'INR') + `(()=>{ const e={'cur-lbl':{textContent:''},'fx-rate':{textContent:''},curtoggle:{title:'',classList:{toggle(){}}}};
    Object.assign(__ELS,e); curSyncUI(); const o={rate:e['fx-rate'].textContent,title:e.curtoggle.title}; for(const x in e) delete __ELS[x]; return JSON.stringify(o); })()`, out.chip, k);

// ── Settings → 💱 $ rate · month wise ──
const ST = { admin: '{reach:true,server_save:true,admin:true}', team: '{reach:true,server_save:true,admin:false}', none: 'null' };
for (const [s, st] of Object.entries(ST)) tryRun('settings ' + s, set('table', 'USD') + `CFGST=${st}; renderSettings().innerHTML`, out.settings, s);
tryRun('settings dev', set('table', 'USD') + `window.__DEV_VIEW__=true; try{ renderSettings().innerHTML }finally{ window.__DEV_VIEW__=false; }`, out.settings, 'dev');
tryRun('settings old', set('none', 'USD') + `renderSettings().innerHTML`, out.settings, 'old');
tryRun('settings edit', set('table', 'USD') + `(()=>{ const b={innerHTML:''}; __ELS['fxm-body']=b; fxmEdit('2026-01'); const a=b.innerHTML;
  fxmEdit(''); const c=b.innerHTML; delete __ELS['fxm-body']; FXED=''; return JSON.stringify({edit:a, back:c}); })()`, out.settings, 'edit');

// ── the report card (G5): 30 / 60 / 90 days, lifetime and best from the dated complete days at their month's rate ──
for (const view of ['USD', 'INR'])
  tryRun('rc ' + view, set('table', view) + `(()=>{ Object.assign(DATA.placements[0],{hist:[12,12,12,12],verdict:'stable',health:70,deduction_pct:0,change_pct:0.1,by_country:[]});
    const s={innerHTML:''}, q=document.querySelector; document.querySelector=sel=>sel==='.screen[data-screen=reportcard]'?s:q(sel);
    const sh=show; show=()=>{}; try{ goPlacement(DATA.placements[0].id); }finally{ document.querySelector=q; show=sh; } return s.innerHTML; })()`, out.rc, view);

// ── a Period before the first day of data (Last year of a company that began this year): "—", never "$0"; an ad unit that
// came after the Period is not told it stopped ──
const page = (sc, code) => `(()=>{ const s=document.createElement('div'), q=document.querySelector, sh=show; document.querySelector=x=>x==='.screen[data-screen=${sc}]'?s:q(x); show=()=>{};
  try{ ${code} }finally{ document.querySelector=q; show=sh; } return s.innerHTML; })()`;
const LY = set('table', 'USD') + `Object.assign(DATA.placements[0],{hist:[12],trend:[12],verdict:'stable',health:70,band:'good',deduction_pct:0,change_pct:0.1,by_country:[]}); RANGE='lastyear'; `;
tryRun('nd ov', LY + 'renderOverview().innerHTML', out.nd, 'ov');
tryRun('nd day', LY + `RANGE='yesterday'; renderOverview().innerHTML`, out.nd, 'day');
tryRun('nd roas', LY + 'renderRoas().innerHTML', out.nd, 'roas');
// 🔗 Mediation: no all-time table under it · Deductions: before the first recorded day (31 Jan) nothing is known, never "$0"
const MD = `MED=null; MEDLOADING=false; DATA.mediation={rows:[{ad_source:'AdMob Network',fill:.9,ecpm:2,revenue:5000,rev_share:1,status:'ok'}],summary:{networks:1,blended_fill:.9,best_ecpm:null},suggestions:[]}; renderMediation().innerHTML`;
tryRun('nd med', LY + MD, out.nd, 'med'); tryRun('nd med all', LY + "RANGE='all'; " + MD, out.nd, 'med_all');
for (const [k, r] of [['ded', 'lastyear'], ['ded_today', 'today'], ['ded_old', 'custom']]) tryRun('nd ' + k, LY + `RANGE='${r}'; RCUSTOM={from:'2026-01-30',to:'2026-01-30'}; DED={dates:['2026-01-31','2026-02-01'],data:{},units:{}}; renderDeductions().innerHTML`, out.nd, k);
tryRun('nd app', LY + page('appdetail', `openAppDetail(${J(APP)});`), out.nd, 'app');
tryRun('nd units', LY + page('placements', `s.classList={add(){}}; const d=__ELS['pl-detail']=document.createElement('div'); __ELS['pl-apps']=document.createElement('div'); try{ openApp(${J(APP)}); }finally{ delete __ELS['pl-detail']; delete __ELS['pl-apps']; } s.innerHTML=d.innerHTML;`), out.nd, 'units');
// an app that began on 30 Jan 2026 beside an older one (the company has days in Last year): "—" and its first day, never "$0" — unless Google Ads money was spent on it then
const OLD = LY + `DATA.placements.push(Object.assign({},DATA.placements[0],{id:'ca-app-pub-0000000000000001/3333333333',app:'Old App',daily:[['2025-12-30',5e6,1000,1200,1100,10],['2025-12-31',6e6,1000,1200,1100,10]]}),
    Object.assign({},DATA.placements[0],{id:'ca-app-pub-0000000000000001/4444444444',daily:DATA.placements[0].daily.slice(1)}));   // (its second unit began a day later)
  DATA.apps.push(Object.assign({},DATA.apps[0],{name:'Old App'})); APP=${J(APP)}; `, SPENT = `DATA.roas.by_app[${J(APP)}].daily['2025-12-31']=2e6; if(DATA.roas.by_app[${J(APP)}].daily_dated) DATA.roas.by_app[${J(APP)}].daily_dated['2025-12-31']=2e6; `;
for (const [k, c] of [['', ''], ['_sp', SPENT]]) {
  tryRun('late ov' + k, OLD + c + 'renderOverview().innerHTML', out.nd, 'late_ov' + k);
  tryRun('late all' + k, OLD + c + `APP=''; renderOverview().innerHTML`, out.nd, 'late_all' + k);
  tryRun('late roas' + k, OLD + c + 'renderRoas().innerHTML', out.nd, 'late_roas' + k);
  tryRun('late app' + k, OLD + c + page('appdetail', `openAppDetail(${J(APP)});`), out.nd, 'late_app' + k);
}
tryRun('late units', OLD + page('placements', `s.classList={add(){}}; const d=__ELS['pl-detail']=document.createElement('div'); __ELS['pl-apps']=document.createElement('div'); try{ openApp(${J(APP)}); }finally{ delete __ELS['pl-detail']; delete __ELS['pl-apps']; } s.innerHTML=d.innerHTML;`), out.nd, 'late_units');
const rcd = c => LY + c + page('reportcard', `goPlacement(DATA.placements[0].id);`), only = f => `DATA.placements[0].daily=DATA.placements[0].daily.filter(r=>r[0]${f}); `;
tryRun('nd unit', rcd(''), out.nd, 'unit');
tryRun('nd cards', LY + `APP=''; renderPlacements().innerHTML`, out.nd, 'cards'); tryRun('late cards', OLD + `APP=''; renderPlacements().innerHTML`, out.nd, 'late_cards');   // the app cards of Revenue & Ad units
tryRun('nd ended', rcd(only(`<'2026-02-01'`)), out.nd, 'ended');                                                        // no day of the Period, the unit itself stopped
const two = `DATA.placements.push(Object.assign({},DATA.placements[0],{id:'ca-app-pub-0000000000000001/2222222222'})); `;   // (a second unit keeps the company's days)
tryRun('nd before', rcd(two + only(`<'2026-02-01'`) + `RANGE='custom'; RCUSTOM={from:'2026-02-01',to:'2026-02-02'}; `), out.nd, 'before');
tryRun('nd gap', rcd(two + only(`!=='2026-02-01'`) + `RANGE='custom'; RCUSTOM={from:'2026-02-01',to:'2026-02-01'}; `), out.nd, 'gap');   // days before and after it
tryRun('nd after', rcd(two + only(`>'2026-01-31'`) + `RANGE='custom'; RCUSTOM={from:'2026-01-30',to:'2026-01-31'}; `), out.nd, 'after');

// the ad unit's daily graph: a year that reaches before the first-load days asks for the older file, as All time does
tryRun('nd old', set('table', 'USD') + `(()=>{ const k=[BDAILY,BDOLDPTR,BDRANGE,loadBaselineDailyOld], r={}; let n=0; loadBaselineDailyOld=()=>{ n++; }; BDOLDPTR={file:'x'};
  try{ for(const d0 of ['2026-01-30','2026-01-01']){ const d=[]; for(let t=Date.parse(d0);t<=Date.parse('2026-02-02');t+=864e5) d.push(new Date(t).toISOString().slice(0,10));
      const v=d.map(()=>1); BDAILY={u1:{d,h0:'2025-12-20',rev:v,ecpm:v,req:v,ctr:v,match:v,show:v}};
      r[d0]=['30d','year','lastyear','all'].map(w=>{ BDRANGE=w; n=0; const h=bDailyPanel({id:'u1',name:'splash_open',status:{},approved:{}}); return n&&/Purane din load/.test(h)?1:0; }); } }
  finally{ [BDAILY,BDOLDPTR,BDRANGE,loadBaselineDailyOld]=k; } return JSON.stringify(r); })()`, out.nd, 'old');

// ── 🔮 the forecast (fcOut) and its budget planner (fcPlan): ONE rate, the forecast's first day's month (Feb ₹150) ──
// 30 days of $10 old users' revenue + the paid part $0.20 a day = $306 (the planner: old 300 + AA's 2 × 3 at today's plan)
ctx.__FCD = { app_id: AID, ccy: 'INR', life: [], fc: { T: 't1', ready: { '30': 1 }, cal: {}, hist: { rev: [] },
  f: { d0: '2026-02-04', old: Array(30).fill(10), org: Array(30).fill(0), paid: Array(30).fill(0.2), sp: Array(30).fill(2), spi: 300, spd: 30 },
  plan: { v: 2, weeks: ['2026-01-19', '2026-01-26'], e: 0.1, en: 10, s: 2, org: 0, n0: 0, fc_cs: 0, h: [30, 90, 180],
    old: [300, 900, 1800], orgr: [0, 0, 0], paid: [6, 18, 30], rows: [{ cc: 'AA', s0: 2, sb: 2, ppu: 0.5, lo: 1, hi: 3, r: [3, 9, 15] }] } } };
for (const k of ['table', 'none']) for (const view of ['USD', 'INR'])
  tryRun('fc ' + k + view, set(k, view) + `(()=>{ ROI._.set('CCY','INR'); ROI._.set('FCH','30'); ROI._.set('PLAN',null); const d=JSON.parse(JSON.stringify(__FCD));
    return JSON.stringify({out:ROI._.fcOut(d), plan:ROI._.fcPlan(d)}); })()`, out.fc, k + '|' + view);

// ── the ad units list: sorted by the amount it prints — $10 on 31 Jan (₹600) vs $8 on 1 Feb (₹1,200) ──
ctx.__MEDX = { dates: D, names: { s1: 'AdMob Network' }, by_app: { 'App A': { s1: [[1, 10e6, 0, 100, 100]] }, 'App B': { s1: [[2, 8e6, 0, 100, 100]] } } };
for (const view of ['USD', 'INR'])
  tryRun('bq ' + view, set('table', view) + `MED=JSON.parse(JSON.stringify(__MEDX)); MEDB=medBuild(); MEDERR=false; MEDLOADING=false; bqHtml()`, out.bq, view);

// the save: a scripted fetch (the Worker's /api/config/status + /api/config/save), the page's own config-save helper
function resp(status, json) { return { status, ok: status >= 200 && status < 300, type: 'basic', json: async () => JSON.parse(J(json)) }; }
const fxNow = `JSON.stringify((()=>{ const T=fxT(); return {r:T.r, src:T.src, man:T.man, k:kR('2026-01-20'), ops:FXOPS,
  rows:fxmMonths().map(m=>fxmRow(m,false))}; })())`;
// o: {setup, answer: the save's [status, body], status: the status call's, token: a browser GitHub token, after: code run
// once the save is done (its result kept)}
async function save(name, calls0, o = {}) {
  try {
    const calls = []; ctx.__toasts = []; ctx.__rr = 0;
    ctx.fetch = async (url, opt = {}) => { calls.push({ url: String(url), method: opt.method || 'GET', body: opt.body ? JSON.parse(opt.body) : null });
      if (url === '/api/config/status') return resp(...(o.status || [200, { server_save: true, admin: true }]));
      if (url === '/api/config/save') return resp(...(o.answer || [200, { ok: true, file: 'fx_month' }]));
      throw new Error('unexpected fetch ' + url); };
    const el = { value: '' }, msg = { textContent: '' }; ELS['fxm-in'] = el; ELS['fxm-msg'] = msg;
    run(set('table', 'INR') + `CFGST=null; CFGST_P=null; bToast=m=>__toasts.push(String(m)); rerender=()=>{ __rr++; };`
      + `localStorage.removeItem('gh_tok');` + (o.token ? `localStorage.setItem('gh_tok',${J(o.token)});` : '') + (o.setup || ''));
    const res = {};
    for (const [i, call] of calls0.entries()) {
      el.value = (call.v == null ? '' : String(call.v));
      await run(`fxmSave(${J(call.m)}${call.reset ? ',1' : ''})`);
      res[i] = JSON.parse(run(fxNow));
      if (call.reload) run(`DATA=JSON.parse(JSON.stringify(__DASH.table)); window.__ax=null;`);   // refreshData: the build's copy again
    }
    out.save[name] = { calls, toasts: ctx.__toasts.slice(), rr: ctx.__rr, msg: msg.textContent, fx: JSON.parse(run(fxNow)), each: res,
      after: o.after ? run(o.after) : null };
  } catch (e) { errors.push('save ' + name + ': ' + (e.stack || e.message).split('\n').slice(0, 3).join(' | ')); }
}
(async () => {
  await save('set', [{ m: '2026-01', v: '61.257' }]);
  await save('bad', [{ m: '2026-01', v: '250' }]);
  await save('reset', [{ m: '2026-01', reset: true }]);
  await save('fail', [{ m: '2026-02', v: '140' }], { answer: [403, { error: 'admin_only', msg: 'Sirf admin settings badal sakta hai' }] });
  // two saves, the 5-minute DATA reload after each (the build's copy, without either): both stay on the page
  await save('two', [{ m: '2026-01', v: '61.5', reload: true }, { m: '2026-02', v: '140', reload: true }],
    { after: `(()=>{ const b={innerHTML:''}; __ELS['fxm-body']=b; fxmEdit('2026-02'); const e=b.innerHTML; fxmEdit(''); delete __ELS['fxm-body'];
      return JSON.stringify({m:[fxM('2026-01-20'),fxM('2026-02-02'),fxM('2025-12-10')], card:renderSettings().innerHTML, edit:e}); })()` });
  // the same month saved, then reset (the build's copy has no manual rate there): the build's rate again, no Reset button
  await save('setReset', [{ m: '2026-02', v: '140', reload: true }, { m: '2026-02', reset: true, reload: true }]);
  // the API not reachable (404) and a browser GitHub token in the page: the change never goes to GitHub as the file
  await save('noApi', [{ m: '2026-01', v: '61.5' }], { status: [404, null], token: 'tok-SYNTH-browser' });
  process.stdout.write(J(out));
})();
