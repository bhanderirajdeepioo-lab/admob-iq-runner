// 💱 The month-rate gaps (G1 G3 G4 G6 G7 G10 G11) — the page side, run for real: the dashboard script (frontend/index.html's
// largest <script>) in a node vm with stub browser globals (the same stubs as fx_month_frontend.js), on SYNTHETIC data made
// up here (made-up names, ids, money and rates — never a real one). Table: Jan 2026 ₹60, Feb 2026 ₹150 per $; today's
// rate (usd_inr) ₹90. Prints ONE JSON report for tests/test_fx_gaps_frontend.py.   usage: node fx_gaps_frontend.js <script.js>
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

const D = ['2026-01-30', '2026-01-31', '2026-02-01', '2026-02-02', '2026-02-03'];
const APP = 'Demo Gallery', AID = 'ca-app-pub-0000000000000001~1000000001';
const obj = f => Object.fromEntries(D.map(d => [d, f(d)]));
const FXM = { v: 1, r: { '2026-01': 60, '2026-02': 150 }, src: { '2026-01': 'manual', '2026-02': 'finance' }, prov: '2026-02',
  fin_at: null, cfg: { sheet: {}, manual: { '2026-01': 60 } } };
// one app, two ad units: splash_open earns $12 a day (complete up to 2 Feb); old_banner $6 a day, its last day 31 Jan
const dash = () => ({ currency: 'USD', usd_inr: 90, today_date: D[4], latest_complete: D[3], generated_at: D[4] + 'T06:00:00Z',
  apps_catalog: [{ app_id: AID, app_name: APP, rev: 48, account_id: 'pub-0000000000000001' }], app_icons: {}, app_store_ids: {},
  accounts: [{ account_id: 'pub-0000000000000001', label: 'Demo account', token: 'ok', apps: [1], last_sync: 'today' }],
  known_accounts: ['pub-0000000000000001'],
  apps: [{ name: APP, account: 'pub-0000000000000001', placements: 2, revenue: 18, avg_health: 70, platform: 'Android', ecpm: 1.2,
    change_pct: 0, at_risk: 0, declining: 0, health_dist: [2, 0, 0] }],
  alerts: { counts: { critical: 0, warning: 0, improving: 0 }, items: [] }, movers: { increasing: [], decreasing: [] },
  kpis: { apps: 1, accounts: 1, revenue: 0, ecpm: 0 },
  placements: [
    { id: 'ca-app-pub-0000000000000001/1111111111', name: 'splash_open', app: APP, format: 'Banner', revenue: 12, ecpm: 1.2,
      by_country: [{ country: 'AA', revenue: 12, ecpm: 1.2, match: 0.9, share: 0.667, rm: { '2026-01': 8, '2026-02': 4 } },
        { country: 'BB', revenue: 6, ecpm: 0.6, match: 0.9, share: 0.333 }],
      daily: D.map(d => [d, 12e6, 10000, 12000, 11000, 50]) },
    { id: 'ca-app-pub-0000000000000001/2222222222', name: 'old_banner', app: APP, format: 'Banner', revenue: 6, ecpm: 0.6,
      by_country: [], daily: D.slice(0, 2).map(d => [d, 6e6, 10000, 12000, 11000, 50]) }],
  mediation: { rows: [{ ad_source: 'AdMob Network', type: 'mediation', fill: 0.9, ecpm: 9, revenue: 36, rev_share: 1, status: 'ok',
      rm: { '2026-01': 20, '2026-02': 16 } }],
    summary: { networks: 1, blended_fill: 0.9, best_ecpm: { ad_source: 'AdMob Network', ecpm: 9 } }, suggestions: [],
    by_app: { [APP]: { rows: [{ ad_source: 'AdMob Network', type: 'mediation', fill: 0.9, ecpm: 9, revenue: 36, rev_share: 1, status: 'ok',
      rm: { '2026-01': 20, '2026-02': 16 } }], summary: { networks: 1, blended_fill: 0.9, best_ecpm: null }, suggestions: [] } } },
  countries: [{ country: 'AA', tier: 1, ecpm: 9, match: 0.9, impressions: 4000, revenue: 36, share: 1, rm: { '2026-01': 20, '2026-02': 16 } }],
  countries_by_app: {}, countries_daily: {}, country_window: { from: D[0], to: D[3], days: 4 },
  roas: { configured: true, currency_src: 'INR', spend_fx: 'month', unmatched_apps: [], unmatched_count: 1,
    unmatched_spend_usd: 20e6, unmatched_spend_dated: 21e6,      // ₹1,800 billed: $20 at ₹90; at the month rates $21 (₹900 ÷ 60 + ₹900 ÷ 150 … see the test)
    by_app: { [APP]: { daily: obj(() => 10e6), daily_dated: obj(d => (d < '2026-02' ? 15e6 : 6e6)), installs_daily: obj(() => 10),
      convval_daily: obj(() => 0), convval_day1_daily: obj(() => 0), store_id: 'com.example.demo', campaigns: [] } } },
  fx_month: JSON.parse(J(FXM)) });
ctx.__DASH = dash();
const set = (view, nofx) => `DATA=JSON.parse(JSON.stringify(__DASH)); ${nofx ? 'delete DATA.fx_month;' : ''} window.__ax=null; window.__DEV_VIEW__=false;
  RANGE='all'; RCUSTOM={from:'',to:''}; APP=''; CURVIEW=${J(view)}; for(const k in FXOPS) delete FXOPS[k]; FXOPV++;`;
const out = { errors, g1: {}, g3: {}, g4: {}, g6: {}, g7: {}, g10: {}, g11: {} };
const tryRun = (name, sink, key, code) => { try { sink[key] = run(code); } catch (e) { errors.push(name + ': ' + (e.stack || e.message).split('\n').slice(0, 3).join(' | ')); } };
const V = ['USD', 'INR'];

for (const v of V) {
  // G1 · the Overview note's unmatched spend total
  tryRun('g1 ' + v, out.g1, v, set(v) + 'renderOverview().innerHTML');
  // G3 · Mediation, lifetime view (no daily file: MED null)
  tryRun('g3 ' + v, out.g3, v, set(v) + 'MED=null; MEDLOADING=false; renderMediation().innerHTML');
  // G4 · the Placements app card
  tryRun('g4 ' + v, out.g4, v, set(v) + 'renderPlacements().innerHTML');
  if (v === 'USD') tryRun('g4 day', out.g4, 'day', set(v) + "RANGE='yesterday'; renderPlacements().innerHTML");
  // G6 · the Countries fallback (no countries_daily) and a placement's lifetime geo mix (no acd)
  tryRun('g6 ' + v, out.g6, v, set(v) + `JSON.stringify({cty:renderCountries().innerHTML, geo:(()=>{ ACD=null; const g=placementGeo(DATA.placements[0]);
    return {rows:g.rows.map(x=>[x.country, x.revenue*cfx(), x.ecpm*cfx()]), kc:!!g.kc}; })()})`);
  // G7 · the baseline: a unit (Jan $20 + Feb $16, the build's ₹ 3,600), all time / one month / a window; a geo row; apps_meta
  tryRun('g7 ' + v, out.g7, v, set(v) + `JSON.stringify((()=>{ const S={mo:['2026-01','2026-02'],rev:[20,16],ctr:[0.01,0.01],match:[0.9,0.9],show:[0.9,0.9],ecpm:[1,1],impr:[1000,1000]};
    const mk=()=>({id:'u1',rev_total:36,rev_inr:3600,range:{},latest:{},status:{},months_n:2,series:JSON.parse(JSON.stringify(S))});
    const at=(per,mon)=>{ BPERIOD=per; BMONTH=mon; const u=mk(); bReframe([u]); return u.rev_total*cfx(); };
    const all=at('all',null), feb=at('all','2026-02'), win=at(Object.keys(BWIN).find(k=>BWIN[k]>=2)||'all',null);
    BPERIOD='all'; BMONTH=null;
    const g=geoDecode(['AA',2,36,0].concat(Array(16).fill(null),[null,null,3600])); bReframe([g]);
    const b={apps_meta:{[${J(APP)}]:{rev:36,rev_inr:3600,cur:5}},data_range:{current_month:'2026-02'}}, A=bAm(b,${J(APP)});
    return {all, feb, win, geo:g.rev_total*cfx(), am:A.rev*cfx(), cur:A.cur*cfx()}; })())`);
  // G10 · All apps' ✂️ countries to cut: $50 spend (₹4,500 billed) − its installs' 90-day earning ($30; ₹3,420 at their weeks' rates) over 2 weeks
  tryRun('g10 ' + v, out.g10, v, set(v) + `ROI._.set('CCY','INR'); ROI._.setAll({v:1,ccy:'INR',T:[0,1,3,7,14,30,60,90,180,365],life:[],life_till:null,
    apps:[{app_id:${J(AID)},app:${J(APP)},ads:true,st:'Normal',life:[30,15,900,1800],r7:null,u7:null,r30:null,
      cut_save:{n:1,spend:50,spend_src:4500,rev90:30,rev90_inr:3420,weeks:2,spend_all:100}}]}); ROI._.hero('')`);
  // G11 · 💰 Source: a Custom period's days (each day at its month's rate)
  tryRun('g11 days ' + v, out.g11, 'days|' + v, set(v) + `JSON.stringify(SRC._.xSumDays({d0:'2026-01-30',rd:[[0,3]],c:{AA:[[0,10,0,0,0,5],[1,10,0,0,0,5],[2,8,0,0,0,5],[3,8,0,0,0,5]]}},'2026-01-30','2026-02-02').c.AA.map((x,j)=>j<4?x*cfx():x))`);
}
// no month table (a build before it): every number at today's rate, as before
tryRun('g3 nofx', out.g3, 'nofx', set('INR', true) + 'MED=null; MEDLOADING=false; renderMediation().innerHTML');
tryRun('g7 nofx', out.g7, 'nofx', set('INR', true) + `JSON.stringify((()=>{ BPERIOD='all'; BMONTH=null; const u={id:'u1',rev_total:36,rev_inr:3600,range:{},latest:{},status:{},months_n:2,
  series:{mo:['2026-01','2026-02'],rev:[20,16],ctr:[0,0],match:[0,0],show:[0,0],ecpm:[0,0],impr:[1,1]}}; bReframe([u]); return {all:u.rev_total*cfx()}; })())`);
// G11 · a period's sums (the build's ₹ at 5 … 8) and a phone window (no days: its last day's month) — the lazy files fed in
const SAID = AID, SKEY = '000000000001';
const SFILES = {
  'source.json.gz': { v: 1, at: '2026-02-03T00:00:00Z', groups: [['paid', 'Paid', ['Cross-network']], ['notif', 'Notification', []], ['org', 'Organic', []], ['oth', 'Other', []]],
    apps: [{ app_id: SAID, key: SKEY, app: APP, tz: 'UTC', today: D[4], d0: D[0], rev: [], ses: [], mk: {}, bf: true, ch: ['Cross-network'], file: 'source_' + SKEY + '.json.gz',
      cc: { file: 'source_cc_' + SKEY + '.json.gz', v: 'c1', days: 'source_ccd_' + SKEY + '.json.gz', dv: 'd1', bf: true },
      dv: { file: 'source_dv_' + SKEY + '.json.gz', v: 'p1' } }] },
  ['source_cc_' + SKEY + '.json.gz']: { v: 1, key: SKEY, d0: D[0], today: D[4], P: { '30': { lo: D[0], hi: D[3], miss: 0, c: { AA: [36, 0, 0, 0, 20, 3600, 0, 0, 0] } } } },
  ['source_dv_' + SKEY + '.json.gz']: { v: 1, key: SKEY, names: {}, w: { all: { lo: '2026-01-01', hi: '2026-02-02', rows: [['XP-1', 36, 0, 0, 0, 20]] },
    '90': { lo: '2026-01-01', hi: '2026-02-02', rows: [['XP-3', 20, 4, 0, 0, 9, 2100, 240, 0, 0]] } } },
};
ctx.__SF = SFILES;
(async () => {
  try {
    run(`fetchGzJson=u=>Promise.resolve(JSON.parse(JSON.stringify(__SF[String(u).split('?')[0]]||null)));`);
    for (const v of V) {
      run(set(v) + `DATA.source={file:'source.json.gz',v:'s1',apps:{[${J(SAID)}]:{file:'source_${SKEY}.json.gz',v:'a1'}}};
        SRC._.set('ALL',__SF['source.json.gz']); SRC._.xset('XPER','30'); SRC._.xset('XWIN','all');`);
      run(`SRC._.xCtyIn(${J(SAID)}); SRC._.xDevIn(${J(SAID)});`);
      for (let i = 0; i < 5; i++) await new Promise(r => setImmediate(r));
      out.g11['cty|' + v] = run(`SRC._.xCtyIn(${J(SAID)})`);
      out.g11['dev|' + v] = run(`SRC._.xDevIn(${J(SAID)})`);
      run(`SRC._.xset('XWIN','90');`);
      out.g11['dv90|' + v] = run(`SRC._.xDevIn(${J(SAID)})`);
    }
  } catch (e) { errors.push('g11 files: ' + (e.stack || e.message).split('\n').slice(0, 3).join(' | ')); }
  process.stdout.write(J(out));
})();
