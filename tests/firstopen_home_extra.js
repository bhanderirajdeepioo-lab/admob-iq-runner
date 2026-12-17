// First open "Home past the steps": the page-side branches the main harness (firstopen_frontend.js) leaves open, on
// SYNTHETIC data made up here — a Home share with null days in the COUNTRY view (mini table, month table), the guard of a
// share whose Splash is 0, and a country with days that have no Home. Prints ONE JSON report; usage: node firstopen_home_extra.js <index.html>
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
const dd = i => new Date(Date.UTC(2026, 7, 1 + i)).toISOString().slice(0, 10);
(async () => {
  try {
    const S = el(), IDS = {};
    // the chart's box: the svg + tooltip it queries, as stubs that keep what the module writes
    const tip = { hidden: true, innerHTML: '', style: {}, offsetWidth: 100 };
    const svg = { getBoundingClientRect: () => ({ left: 0, width: 600 }), addEventListener() {}, querySelector: () => ({ setAttribute() {} }) };
    const box = { clientWidth: 600, _html: '', get innerHTML() { return box._html; }, set innerHTML(v) { box._html = String(v); }, querySelector: q => q === 'svg' ? svg : q === '.fo-tip' ? tip : null };
    let H = '';
    Object.defineProperty(S, 'innerHTML', { get: () => H, set: v => { H = String(v); for (const k of Object.keys(IDS)) delete IDS[k]; } });
    // Aug 1 … 6: country XA has a Home on days 1, 3, 5 (4 of 8, 6 of 8, 2 of 8) and none on 2, 4, 6 (today = Aug 6)
    const HX = [4, null, 6, null, 2, null];
    const days = HX.map((h, i) => [dd(i), 20, 16, h, null, { XA: [10, 8, h] }]);
    const app = { key: 'kn', app: 'Nul App', app_id: 'id-n', steps: { splash: 'S', home: 'H', language: 'L' }, steps_changed: [], first_day: dd(0),
      final_till: dd(5), td: dd(5), cc: { file: 'firstopen_cc_aaaaaaaaaaaa.json.gz', v: 'c1', from: dd(0), n: 1, days: 6 },
      days: HX.map((h, i) => [dd(i), 20, 16, h, 17, h == null ? null : h + 1, null, null, null, null]).concat([[dd(6), 5, 0, 0, 0, 0, null, null, null, null]]) };
    const sum = { key: 'kn', app: 'Nul App', status: 'Normal', why: '', s2h: 0.5, usual: 0.5, change: 0, s2h_any: 0.5, opened: 0.8, opened_usual: 0.8, fo_day: 20, fo_day_usual: 20, steps: {}, final_days: 3, sample: null };
    const CC = { v: 1, key: 'kn', app_id: 'id-n', final_till: dd(5), first_day: dd(0), last_day: dd(5), missing: 0, days,
      summary: [{ cc: 'XA', status: 'Normal', why: '', s2h: 0.5, usual: 0.5, change: 0, opened: 0.8, opened_usual: 0.8, fo_day: 10, fo_day_usual: 10, final_days: 3, sample: null, share: 1 }],
      unnamed: { summary: { fo_day: 0, opened: null, s2h: null, share: 0 } } };
    const FILE = { v: 1, apps: [app], summary: [sum] };
    const ctx = { console, Math, JSON, Object, Array, String, Number, Set, Map, Promise, isFinite, encodeURIComponent, Error,
      DATA: { firstopen: { file: 'firstopen.json.gz', v: 'n1', apps: {} }, apps_catalog: [{ app_id: 'id-n', app_name: 'Nul App' }] }, APP: 'Nul App',
      document: { querySelector: q => q === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (q === '.screen[data-screen=firstopen]' ? S : null),
        getElementById: id => id === 'fo-chart' ? box : (H + Object.values(IDS).map(e => e._html).join('')).includes('id="' + id + '"') ? (IDS[id] || (IDS[id] = el())) : null },
      screenDiv: () => S, setApp: () => {},
      fmtD: s => { const p = String(s).split('-'); return (+p[2]) + ' ' + MONTHS[+p[1] - 1]; },
      fmtMon: k => MONTHS[+String(k).slice(5, 7) - 1] + ' ' + String(k).slice(0, 4),
      hubStChip: k => `<span class="hub-st st-${k}">${k}</span>`,
      appIconId: (id, name, size) => `<span class="aicon"></span>`,
      WD: { sti: { bigda: 'Worse', dhyan: 'Watch', behtar: 'Better', normal: 'Normal', jaldi: 'Too early', lagu: 'N/A' } },
      uniVis: () => true, appIdOf: n => n === 'Nul App' ? 'id-n' : '', valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
      fetchGzJson: u => Promise.resolve(JSON.parse(JSON.stringify(String(u).split('?')[0] === 'firstopen.json.gz' ? FILE : CC))) };
    vm.createContext(ctx); vm.runInContext(src, ctx);
    const FO = ctx.FO, T = h => String(h).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
    const tr = (h, re) => { const m = h.match(re); return m ? (m[0].match(/<td[^>]*>.*?<\/td>/g) || []).map(T) : null; };
    FO.render(); FO.paint(); await tick(); await tick(); await tick();
    const h0 = S.innerHTML;
    out.chart = /class="h"/.test(box.innerHTML) && !/NaN|Infinity/.test(box.innerHTML);   // the Home line has no point for a day with a Home of 0 Splash
    FO._.pick('XA');
    const h = S.innerHTML;
    out.is_cc_view = h.includes('class="fo-back fo-ccx"') || h.includes('✕ All countries');
    // the country's Today (Aug 6, no Home) is "—", Yesterday (Aug 5) 2 ÷ 8 = 25 %
    out.mini = tr(h, /<tr><td>Splash → Home<\/td>.*?<\/tr>/);
    // its Aug month: Σ Home 12 ÷ Σ Splash of the 3 days with a Home (24) = 50 %, never 12 ÷ 48 = 25 %
    out.month = tr(h, /<tr><td class="fo-nm">[^<]*Aug 2026 <small>· 6d<\/small>.*?<\/tr>/);
    // the period board: a country whose days all lack a Home has no Home share ("—"), though it has a Splash (not NaN / 0 %)
    FO._.setPer('all');
    const nd = [[dd(0), 10, 8, null, null, { XA: [10, 8, null] }], [dd(1), 10, 8, null, null, { XA: [10, 8, null] }]];
    const tb = FO._.ccTable(app, { days: nd, final_till: dd(5), first_day: dd(0), summary: CC.summary });
    const m = tb.match(/<tr class="clk[^"]*"[^>]*data-fo-ccr="XA".*?<\/tr>/);
    out.board_nohome = m ? (m[0].match(/<td[^>]*>.*?<\/td>/g) || []).map(T) : null;
    // a day that HAS a Home but no Splash (0 of 0): "—", not NaN / Infinity — the main view's rows, before the country is picked
    out.day_zero = tr(h0, /<tr><td class="fo-nm fo-nf">7 Aug 2026.*?<\/tr>/);
  } catch (e) { errors.push(String(e && e.stack || e)); }
  console.log(JSON.stringify({ errors, out }));
})();
