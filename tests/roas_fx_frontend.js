// 💰 Marketing ROAS tab — the $ view at each day's own INR→USD rate (owner-approved), run for real: the dashboard script
// (frontend/index.html's largest <script>) in a node vm with stub browser globals; renderRoas() is the page's own. The
// dashboards come from tests/test_roas_fx_dated.py (the REAL build code on SYNTHETIC data: made-up names, ids and money):
//   dated — the roas payload WITH daily_dated (spend_fx "dated"), one — the same spend WITHOUT it (the payload as before),
//   eur — the dated payload re-labelled as a non-INR spend currency (the page must keep ONE rate and its old note).
// Each is rendered in $ and in ₹ (CURVIEW), all apps and one app; and the screens one tap away read in both views
// (spendByApp = the app page, hubSpend, the date-wise table, Overview) — they must show the tab's own spend.
// Prints ONE JSON report the pytest asserts on.
// usage: node roas_fx_frontend.js <script.js> <fixture.json> [now_ms]
// now_ms: the page's clock, fixed (Date.now() and new Date()) — a test whose moments are relative to "now" passes the
// instant it took them, so a run that reaches the page hours later (Mac sleep, Low Power Mode) renders as a short one does
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, fixturePath, nowMs] = process.argv.slice(2);
const T0 = nowMs === undefined ? null : Number(nowMs);
const PageDate = T0 === null ? Date
  : class extends Date { constructor(...a) { super(...(a.length ? a : [T0])); } static now() { return T0; } };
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
const document = new Proxy({ createElement: mk, body: mk('body'), head: mk('head'), documentElement: mk('html') },
  { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const b = {}; return { getItem: k => (k in b ? b[k] : null), setItem: (k, v) => { b[k] = String(v); }, removeItem: k => { delete b[k]; } }; };
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  document, localStorage: store(), sessionStorage: store(), navigator: any, history: any,
  location: { href: 'http://localhost/', search: '', hash: '', pathname: '/', origin: 'http://localhost', reload() {} },
  fetch: () => new Promise(() => {}), setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {}, matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: any, Response: any, Blob: any, AbortController: any,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date: PageDate, Math, JSON, Promise, Array, Object, Number, String, Boolean, RegExp,
  Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat, unescape, escape,
  encodeURIComponent, decodeURIComponent, performance: { now: () => 0 }, getComputedStyle: () => any, innerWidth: 375,
  innerHeight: 812, scrollY: 0, scrollTo() {}, alert() {}, confirm: () => false, prompt: () => null,
  IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
};
ctx.window = ctx; ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx);
ctx.__FX = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
const out = {}, other = {};
const set = (dash, view, app) => `DATA=JSON.parse(JSON.stringify(__FX[${JSON.stringify(dash)}])); window.__ax=null; RANGE='all';
  RCUSTOM={from:'',to:''}; APP=${JSON.stringify(app)}; CURVIEW=${JSON.stringify(view)};`;
for (const dash of Object.keys(ctx.__FX).filter(k => k !== 'app')) {
  for (const view of ['USD', 'INR']) {
    for (const app of ['', ctx.__FX.app]) {
      const k = `${dash}|${view}|${app ? 'app' : 'all'}`;
      try { out[k] = run(set(dash, view, app) + 'renderRoas().innerHTML'); } catch (e) { errors.push(k + ': ' + (e.stack || e.message)); }
    }
    const k = `${dash}|${view}`;
    try {
      other[k] = JSON.parse(run(set(dash, view, '') + `JSON.stringify({spa: spendByApp(curWin()), hub: hubSpend(__FX.app),
        dw: dateWiseRows(curWinArr()).reduce((t, r) => t + r.spend, 0), ov: renderOverview().innerHTML,
        fb: faultBannerText(), dc: dataCheckBannerText(), bh: faultBannersHtml(),
        bhdev: (()=>{ window.__DEV_VIEW__=true; try{ return faultBannersHtml(); }finally{ window.__DEV_VIEW__=false; } })(),
        go: (()=>{ const c=[], H0=hubGo, P0=CPX.paint; hubGo=(n,t)=>c.push('hubGo '+n+' '+t); CPX.paint=()=>c.push('paint');
          try{ dcGo('ca-app-pub-0000000000000000~102','2026-01-03'); dcGo('ca-app-pub-0000000000000000~103','2026-01-01'); }finally{ hubGo=H0; CPX.paint=P0; }
          return c; })()})`));
    } catch (e) { errors.push(k + ' other: ' + (e.stack || e.message)); }
  }
}
run(`CURVIEW=null; APP='';`);
// the dashboard's Period windows (the owner's standard picker, 3 Nov 2026) on a SYNTHETIC 100-day axis, 1 Aug – 8 Nov 2026
// (8 Nov = the AdMob day of the build: partial) → [days, first, last] per range
let wd = null;
try {
  wd = JSON.parse(run(`(()=>{ const ax=[]; for(let i=0;i<100;i++) ax.push(new Date(Date.UTC(2026,7,1)+i*864e5).toISOString().slice(0,10));
    const keep=DATA; DATA={today_date:ax[99], latest_complete:ax[98]}; const o={};
    ['today','yesterday','7d','month','lastmonth','30d','60d','90d','year','lastyear','all'].forEach(r=>{ const w=windowDates(ax,r,'',''); o[r]=[w.length,w[0],w[w.length-1]]; });
    o.labels=["60d","90d"].map(r=>pRangeLabel(r)); o.yrNames=['year','lastyear'].flatMap(r=>[pRangeLabel(r),stdWord(r),perWord(r)]);
    // a daily chart's period (stdSpan) on the same dates, the chart's own last date 7 Nov (8 Nov not in the chart): first / last
    const cx=ax.slice(0,99), sp={}; ['today','yesterday','7d','month','lastmonth','30d','60d','90d','all'].forEach(r=>{ const q=stdSpan(cx,r,'',''); sp[r]=q?[cx[q[0]],cx[q[1]]]:null; });
    sp.custom=stdSpan(cx,'custom','2026-09-10','2026-09-01').map(i=>cx[i]); sp.year=stdSpan(cx,'1y','','',{'1y':365}).map(i=>cx[i]);
    ['year','lastyear'].forEach(r=>{ const q=stdSpan(cx,r,'',''); sp['yr_'+r]=q?[cx[q[0]],cx[q[1]]]:null; });
    o.yrSpan=[monSpan('year','2026-11-04'),monSpan('lastyear','2026-11-04'),monSpan('year','')];
    o.span=sp;
    // the eCPM chart's points: Last month by day (31) and by month (1); 60 days by day (60); Today none (the day still runs)
    const dm={}; cx.forEach(d=>{ dm[d]=[1e6,1000]; }); const W={comp:cx,L:cx[98]};
    o.ec={lmDay:ecPts(dm,W,'','lastmonth','day').length, lmMon:ecPts(dm,W,'','lastmonth','month').map(p=>p.k), d60:ecPts(dm,W,'','60','day').length,
      today:ecPts(dm,W,'','today','day').length, year:ecPts(dm,W,'','year','day').length, yearMon:ecPts(dm,W,'','year','month').length, lastyear:ecPts(dm,W,'','lastyear','day').length, all:ecPts(dm,W,'','all','day').length, mon:ecPts(dm,W,'','month','month').map(p=>p.k)};
    // the month mover (4 Nov 2026): its helpers, the dashboard Period's month windows, a chart's month, the eCPM chart's month
    const bt=(k,l,on,dis)=>k+'|'+l+'|'+(on?1:0)+'|'+(dis?1:0)+';';
    const mv=(...a)=>{ const h=monMover(...a), o='<span class="mvm">'; return h.startsWith(o)&&h.endsWith('</span>')?h.slice(o.length,-7):'not one piece'; };   // ‹ month › never wraps between the arrows
    o.mon={add:[monAdd('2026-01',-1),monAdd('2026-12',1),monAdd('2026-11',-14)], last:[monLastDay('2026-02'),monLastDay('2028-02'),monLastDay('2026-10')],
      span:monSpan('mon:2026-11','2026-11-04'), past:monSpan('mon:2026-10','2026-11-04'), none:monSpan('7d','2026-11-04'),
      mvLast:mv('7d','2026-11-08','2026-08-01',bt), mvPicked:mv('mon:2026-08','2026-11-08','2026-08-01',bt),
      mvTm:mv('month','2026-11-08','2026-08-01',bt), mvCap:mv('mon:2026-10','2026-11-08','2026-08-01',bt,'2026-09'),
      win10:(w=>[w.length,w[0],w[w.length-1]])(windowDates(ax,'mon:2026-10','','')), win11:(w=>[w.length,w[0],w[w.length-1]])(windowDates(ax,'mon:2026-11','','')),
      chart:(q=>[cx[q[0]],cx[q[1]]])(stdSpan(cx,'mon:2026-09','','')), word:stdWord('mon:2026-09'), label:pRangeLabel('mon:2026-09'),
      ecDay:ecPts(dm,W,'','mon:2026-10','day').length, ecMon:ecPts(dm,W,'','mon:2026-10','month').map(p=>p.k)};
    // the two years around 1 January, on days from 1 Dec 2024: [days, first, last] of the top bar, days of a chart (no today)
    const jan=(t,l)=>{ DATA={today_date:t, latest_complete:l}; const a2=[]; for(let i=0;i<800;i++){ const d=new Date(Date.UTC(2024,11,1)+i*864e5).toISOString().slice(0,10); if(d<=t) a2.push(d); }
      return ['year','lastyear'].map(r=>{ const w=windowDates(a2,r,'',''), q=stdSpan(a2.filter(d=>d<t),r,'',''); return [w.length,w[0],w[w.length-1],q?q[1]-q[0]+1:0]; }); };
    o.jan1=jan('2027-01-01','2026-12-31'); o.jan2=jan('2027-01-02','2027-01-01');
    DATA=keep; return JSON.stringify(o); })()`));
} catch (e) { errors.push('wd: ' + (e.stack || e.message)); }
// 🔎 the amber line, managed on this device (owner, 3 Dec 2026): seen → gone, and (4 Dec: "kahi bar dekh liya kiya fir bhi
// aa raha he") it stays gone for that check + app: its new days, another company's dashboard and back, an app gone and come
// again, a day the old rule left unseen — no line; a new app or a new check → back; no check → no line, the history says
// gone; storage blocked → the line as before, "Dekh liya" for this page only
let dcs = null;   // (only with the fixture that has the app-days: tests/test_gads_d0_fix.py; test_roas_fx_dated.py has none)
if (ctx.__FX.dclinks) try {
  dcs = JSON.parse(run(`(()=>{ const o={}, F=k=>JSON.parse(JSON.stringify(__FX[k])), has=()=>faultBannersHtml().indexOf('banner dcheck')>=0, P='ca-app-pub-0000000000000000~';
    localStorage.removeItem('iq_dc_seen_v1'); DCS=null; DATA=F('dclinks'); APP=''; CURVIEW='USD';
    o.items=dcItems().map(x=>x.k); o.first=has();
    dcSeen(); o.afterSeen=has(); o.stored=Object.values(JSON.parse(localStorage.getItem('iq_dc_seen_v1')).items).map(e=>!!e.seen);
    DCS=null; o.reload=has();
    DATA.be.dc[P+'101'].push('2026-01-04'); o.newDay=has(); o.hist1=dcHistoryCard();
    const mine=DATA; DATA=F('daymiss'); o.other=has(); DATA=mine; o.switchBack=has();
    delete DATA.be.dc[P+'102']; o.gone=has(); o.hist2=dcHistoryCard();
    DATA.be.dc[P+'102']=['2026-01-03']; o.back=has();
    DATA.be.dc[P+'104']=['2026-01-05']; o.newApp=has(); o.hist4=dcHistoryCard(); dcSeen(); o.newAppSeen=has();
    DATA.build_faults[0].steps.push({name:'fx month',error:'DataWarning'}); o.newCheck=has(); dcSeen();
    const s=JSON.parse(localStorage.getItem('iq_dc_seen_v1')); s.items['be guard|'+P+'101|2026-01-04'].seen=null;
    localStorage.setItem('iq_dc_seen_v1',JSON.stringify(s)); DCS=null; o.oldMix=has();
    DATA.build_faults=[]; o.none=faultBannersHtml(); o.hist3=dcHistoryCard();
    const ls=localStorage; DATA=F('dclinks'); DCS=null;
    localStorage={getItem(){ throw new Error('blocked'); }, setItem(){ throw new Error('blocked'); }, removeItem(){}};
    try{ o.blocked=has(); dcSeen(); o.blockedSeen=has(); DCS=null; o.blockedReload=has(); }finally{ localStorage=ls; DCS=null; }
    return JSON.stringify(o); })()`));
} catch (e) { errors.push('dcs: ' + (e.stack || e.message)); }
process.stdout.write(JSON.stringify({ errors, out, other, wd, dcs, now: run('[Date.now(), +new Date()]') }));
