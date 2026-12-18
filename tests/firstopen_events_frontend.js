// First open — the app's own events (owner, 18 Dec 2026: "app ka event vala bhi chahiye"; first-time users only): the page
// side on SYNTHETIC data made up here — the small table's event rows (Today, Yesterday, the last 7 final days, the 28 before;
// a step's share only over the days that have it), the note, a country's rows (a day it had nobody: "—"), the By country
// board's two event columns over This month (users + share; All countries, a country only the events named, Not named =
// GA4's "(not set)"), and an app with no events (nothing of them drawn). Prints ONE JSON report;
// usage: node firstopen_events_frontend.js <index.html>
'use strict';
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const a = html.indexOf('const FO=(()=>{'), b = html.indexOf('function renderFirstOpen(){');
if (a < 0 || b < 0) { console.log(JSON.stringify({ errors: ['FO module not found'] })); process.exit(0); }
const MON0 = html.indexOf('// ---- the month mover'), MON1 = html.indexOf("// ---- a daily chart's period");
const MONSRC = MON0 >= 0 && MON1 > MON0 ? html.slice(MON0, MON1) : '';
const YR0 = html.indexOf('// ---- dates with their year ----'), YR1 = html.indexOf('// ---- end: dates with their year ----');
const YRSRC = (YR0 >= 0 && YR1 > YR0 ? html.slice(YR0, YR1) : '') + "\nrefYear=function(){ return '2026'; };\n";
const src = MONSRC + YRSRC + html.slice(a, b) + '\nthis.FO=FO;';
const out = {}, errors = [];
function el() {
  const e = { _html: '', dataset: {}, style: {}, isConnected: true, offsetHeight: 900,
    get innerHTML() { return e._html; }, set innerHTML(v) { e._html = String(v); },
    addEventListener() {}, querySelectorAll: () => [], querySelector: () => null };
  return e;
}
const tick = () => new Promise(r => setTimeout(r, 0));
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const dd = i => new Date(Date.UTC(2026, 7, 1 + i)).toISOString().slice(0, 10);   // dd(0) = 1 Aug … dd(44) = 14 Sep (today)
const N = 45, FT = 42, TD = 44;
// the app's events per day: today 10 / 5 / 4 / 2, yesterday 100 / 90 / 45 / 30, the last 7 final days 100 / 80 / 60 / 40,
// the 28 before 100 / 70 / 35 / 35 (Language not read on their first 7 days), older days 100 / 10 / 10 / 10
function evDay(i) {
  if (i === TD) return [10, 5, 4, 2]; if (i === TD - 1) return [100, 90, 45, 30];
  if (i >= FT - 6) return [100, 80, 60, 40]; if (i >= FT - 34) return [100, 70, 35, i < FT - 27 ? null : 35];
  return [100, 10, 10, 10];
}
// the country file's events: XA 60 / 50 / 40 (not on yesterday), XB 30 / 20 / 10, XC only today 5 / 5 / 5, GA4's
// "(not set)" 10 / 5 / 5 every day (in the day's total only)
function ccEv(i) {
  const c = { XB: [30, 20, 10] }; if (i !== TD - 1) c.XA = [60, 50, 40]; if (i === TD) c.XC = [5, 5, 5];
  const t = [10, 5, 5]; for (const v of Object.values(c)) for (let j = 0; j < 3; j++) t[j] += v[j];
  return [dd(i), t, c];
}
(async () => {
  try {
    const S = el(), IDS = {};
    const tip = { hidden: true, innerHTML: '', style: {}, offsetWidth: 100 };
    const svg = { getBoundingClientRect: () => ({ left: 0, width: 600 }), addEventListener() {}, querySelector: () => ({ setAttribute() {} }) };
    const box = { clientWidth: 600, _html: '', get innerHTML() { return box._html; }, set innerHTML(v) { box._html = String(v); }, querySelector: q => q === 'svg' ? svg : q === '.fo-tip' ? tip : null };
    let H = '';
    Object.defineProperty(S, 'innerHTML', { get: () => H, set: v => { H = String(v); for (const k of Object.keys(IDS)) delete IDS[k]; } });
    const range = [...Array(N).keys()];
    const app = { key: 'ke', app: 'Ev App', app_id: 'id-e', steps: { splash: 'S', home: 'H', language: 'L' }, steps_changed: [], first_day: dd(0),
      final_till: dd(FT), td: dd(TD), cc: { file: 'firstopen_cc_eeeeeeeeeeee.json.gz', v: 'c1', from: dd(0), n: 2, days: N },
      days: range.map(i => [dd(i), 100, 90, 80, 90, 80, 50, null, null, null, null]),
      ev: { n: { splash: 'app_splash_created', home: 'app_home_created', language: 'lang_open' }, ch: ['2026-09-01'],
            d: range.map(i => { const v = evDay(i); return [dd(i), v[0], v[1], v[2], v[3], null, null]; }) } };
    const sum = { key: 'ke', app: 'Ev App', status: 'Normal', why: '', s2h: 0.89, usual: 0.89, change: 0, s2h_any: 0.89, opened: 0.9, opened_usual: 0.9,
      fo_day: 100, fo_day_usual: 100, steps: { language: [0.55, 0.55] }, final_days: 40, sample: null };
    const cx = { cc: 'XA', status: 'Normal', why: '', s2h: 0.8, usual: 0.8, change: 0, opened: 0.9, opened_usual: 0.9, fo_day: 60, fo_day_usual: 60, final_days: 40, sample: null, share: 0.6 };
    const CC = { v: 1, key: 'ke', app_id: 'id-e', final_till: dd(FT), first_day: dd(0), last_day: dd(TD), missing: 0,
      days: range.map(i => [dd(i), 100, 90, 80, null, { XA: [60, 54, 48], XB: [30, 27, 24] }]),
      summary: [cx, Object.assign({}, cx, { cc: 'XB', share: 0.3 })], unnamed: { summary: { fo_day: 10, opened: 0.9, s2h: 0.89, share: 0.1 } },
      ev: range.map(ccEv) };
    const FILE = { v: 1, apps: [app], summary: [sum] };
    const ctx = { console, Math, JSON, Object, Array, String, Number, Set, Map, Promise, isFinite, encodeURIComponent, Error,
      DATA: { firstopen: { file: 'firstopen.json.gz', v: 'e1', apps: {} }, apps_catalog: [{ app_id: 'id-e', app_name: 'Ev App' }] }, APP: 'Ev App',
      document: { querySelector: q => q === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (q === '.screen[data-screen=firstopen]' ? S : null),
        getElementById: id => id === 'fo-chart' ? box : (H + Object.values(IDS).map(e => e._html).join('')).includes('id="' + id + '"') ? (IDS[id] || (IDS[id] = el())) : null },
      screenDiv: () => S, setApp: () => {},
      fmtD: s => { const p = String(s).split('-'); return (+p[2]) + ' ' + MONTHS[+p[1] - 1]; },
      fmtMon: k => MONTHS[+String(k).slice(5, 7) - 1] + ' ' + String(k).slice(0, 4),
      hubStChip: k => `<span class="hub-st st-${k}">${k}</span>`,
      appIconId: () => `<span class="aicon"></span>`,
      WD: { sti: { bigda: 'Worse', dhyan: 'Watch', behtar: 'Better', normal: 'Normal', jaldi: 'Too early', lagu: 'N/A' } },
      uniVis: () => true, appIdOf: n => n === 'Ev App' ? 'id-e' : '', valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
      fetchGzJson: u => Promise.resolve(JSON.parse(JSON.stringify(String(u).split('?')[0] === 'firstopen.json.gz' ? FILE : CC))) };
    vm.createContext(ctx); vm.runInContext(src, ctx);
    const FO = ctx.FO, T = h => String(h).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
    const cells = s => (s.match(/<td[^>]*>.*?<\/td>/g) || []).map(T);
    const rowsOf = (h, re) => (h.match(re) || []).map(cells);
    FO.render(); FO.paint(); await tick(); await tick(); await tick();
    const h0 = S.innerHTML;
    out.head = rowsOf(h0, /<tr class="fo-evh">.*?<\/tr>/g);
    out.ev_rows = rowsOf(h0, /<tr class="fo-ev">.*?<\/tr>/g);
    const note = (h0.match(/<p class="fo-note">📲.*?<\/p>/) || [''])[0];
    out.note = T(note);
    out.screens_same = rowsOf(h0, /<tr><td>Splash → Home<\/td>.*?<\/tr>/g);
    // the board over This month (1 – 14 Sep)
    FO._.setPer('tm');
    const tb = FO._.ccTable(app, CC);
    out.board_head = (tb.match(/<th[^>]*>.*?<\/th>/g) || []).map(T);
    out.board = {};
    for (const [k, re] of [['all', /<tr class="fo-tot".*?<\/tr>/], ['XA', /<tr class="clk[^"]*"[^>]*data-fo-ccr="XA".*?<\/tr>/],
      ['XB', /<tr class="clk[^"]*"[^>]*data-fo-ccr="XB".*?<\/tr>/], ['XC', /<tr class="clk[^"]*"[^>]*data-fo-ccr="XC".*?<\/tr>/],
      ['un', /<tr class="fo-un".*?<\/tr>/]]) { const m = tb.match(re); out.board[k] = m ? cells(m[0]) : null; }
    const bd = FO._.ccBoard(app, CC);
    out.board_note = /Splash · app event<\/b> \/ <b>Home · app event<\/b> = app ke apne events \(app_splash_created \/ app_home_created\) ke users: period me pehli baar aaye users \(install ka din\), event kisi bhi session ka, har user ek baar;/.test(bd)
      && !/pehle session/.test(bd);
    FO._.setPer('all');
    const early = FO._.ccBoard(app, Object.assign({}, CC, { ev: CC.ev.slice(10) }));
    out.board_lim = /App events 11 Aug 2026 se/.test(early);
    // one country's view: XA had nobody on yesterday → "—"
    FO._.setPer('7');
    FO._.pick('XA'); await tick(); await tick();
    out.cc_rows = rowsOf(S.innerHTML, /<tr class="fo-ev">.*?<\/tr>/g);
    out.cc_note = /📲 <b>App events<\/b>/.test(S.innerHTML) && !/lang_open/.test((S.innerHTML.match(/<p class="fo-note">📲.*?<\/p>/) || [''])[0]);
    // no events at all: nothing of them, in the app's table, its note and the board
    const bare = Object.assign({}, app); delete bare.ev;
    const ccb = Object.assign({}, CC); delete ccb.ev;
    const hb = FO._.appHtml(bare, sum) + FO._.ccTable(bare, ccb) + FO._.ccBoard(bare, ccb);
    out.bare = /fo-ev|App events|app event/.test(hb);
  } catch (e) { errors.push(String(e && e.stack || e)); }
  console.log(JSON.stringify({ errors, out }));
})();
