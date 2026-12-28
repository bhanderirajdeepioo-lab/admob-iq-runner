// 🆕 First open tab — the page side, run for real: the FO module of frontend/index.html (cut out by its markers) in a node
// vm with stub page helpers, on SYNTHETIC data made up here (no real names, ids or numbers):
//   * the pointer check, the lazy file (its format check, a failed load + Try again);
//   * All apps: the status chips (counts), the table (sorted Worse first, a column sort, the chip filter, hidden apps
//     left out), the app names the App picker uses;
//   * one app: Today / Yesterday / 7 days / usual, the steps, every month (sums), every day (newest first, not final
//     marked), GA4 sampling marked "≈";
//   * the hub card: status word + key line from the pointer (no file load), by app id first;
//   * the points label (no "−0 pts");
//   * BY COUNTRY (a second page context, its own synthetic files): the Country control (All + the top 6 + a <select> of
//     every country, in the file's order), the country file loaded once and only for the open app (the rest of the view
//     at once; a failed load = Try again in the country area only), the board (sorted, status filter, the GA4-unnamed row
//     last), a pick from a chip / the board / the select redraws the mini table, months and every day from that country's
//     rows, the pick kept across apps (+ the "no such country" message), the page height and the board's scroll kept on a
//     pick (no jump), and the All countries view = today's view + the two country blocks, nothing else;
//   * a country file with a HOLE and a status window that is not whole: the date range first – last, ONE warning on the
//     board and in the country view; EVERY day from the app's day 1 in Every day (a run not read yet = one row, a day
//     GA4's funnel no longer has = its own row with the report's first opens, a day GA4 named no country = its own row;
//     the oldest LAST), Every month from day 1 too, the chart's rows on the same calendar (no point there, the reason on
//     hover); tails before the country store's first day: mixed, and not read at all;
//   * hold() — the reader's place when the country file arrives late — on a small layout model at 375 and 1280 px: the card
//     being read stays (Every month just under the top bar, or mid-screen), nothing scrolls at the top of the page, the
//     chart stays when the board's slot is in the lower half;
//   * the SAME Country control inside the Every month / Every day cards (owner, 20 Oct): loading / failed / filled like the
//     top one, ONE picked country for all three, the card titles "Every day · <flag> <name>" + "✕ All countries", a
//     country's Every day columns + one line why the others are missing (once on the WHOLE screen: not again in the Steps
//     card or the board; the country data's dates once too), nothing new for an app without a country file; an app opened
//     with a country picked whose country file loads / fails: All countries at once + one line for the pick, the three
//     controls with loading / Try again (never a crumb alone); pick() from an in-card control on a layout model built from
//     the page's own html at 375 and 1280 px: that control's top moves ≤ 1 px although everything above it is redrawn.
//   * BY APP VERSION (step C): the App version row (option texts, the note), a pick → the Version card in its own slot only,
//     All versions → no card, no row without `vers` (an old file / a partner build), the row in both views, the pick kept per
//     app and dropped when the version is gone, and the select's top moving <= 1 px on a pick at 375 and 1280 px (a layout
//     model of the blocks, the real change handler, hold()).
// Prints ONE JSON report; tests/test_firstopen_frontend.py asserts on it.   usage: node firstopen_frontend.js <index.html>
'use strict';
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const a = html.indexOf('const FO=(()=>{'), b = html.indexOf('function renderFirstOpen(){');
if (a < 0 || b < 0) { console.log(JSON.stringify({ errors: ['FO module not found'] })); process.exit(0); }
// the page's shared month-mover helpers (the owner's standard picker, 4 Nov 2026) — every period picker calls them
const MON0 = html.indexOf('// ---- the month mover'), MON1 = html.indexOf("// ---- a daily chart's period");
const MONSRC = MON0 >= 0 && MON1 > MON0 ? html.slice(MON0, MON1) : '';
// the page's shared date-with-year helpers (refYear / fmtDY / fmtRange)
const YR0 = html.indexOf('// ---- dates with their year ----'), YR1 = html.indexOf('// ---- end: dates with their year ----');
// (a test build has no today_date: the reference year is pinned so no test depends on the date it runs)
const YRSRC = (YR0 >= 0 && YR1 > YR0 ? html.slice(YR0, YR1) : '') + "\nrefYear=function(){ return '2026'; };\n";
const src = MONSRC + YRSRC + html.slice(a, b) + '\nthis.FO=FO;';
const out = {}, errors = [];
// ── a tiny element: innerHTML + the attributes the module reads ──
function el(screen) {
  const e = { _html: '', dataset: screen ? { screen } : {}, style: {}, isConnected: true, offsetHeight: 900,
    get innerHTML() { return e._html; }, set innerHTML(v) { e._html = String(v); },
    addEventListener(t, f) { e['on' + t] = f; }, querySelectorAll: () => [], querySelector: () => null };
  return e;
}
const SCREEN = el('firstopen');
const TB = el();
let ON = 'firstopen', LOADS = 0, FAIL = false, APPSET = [];
const ctx = {
  console, Math, JSON, Object, Array, String, Number, Set, Map, Promise, isFinite, encodeURIComponent, Error,
  DATA: null, APP: '',
  document: {
    querySelector: s => s === '.screen.on' ? { dataset: { screen: ON } } : (s === '.screen[data-screen=firstopen]' ? SCREEN : null),
    getElementById: id => id === 'fo-tb' ? TB : null,
  },
  screenDiv: () => SCREEN,
  fmtD: s => { const p = String(s).split('-'); return (+p[2]) + ' ' + ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][+p[1] - 1]; },
  fmtMon: k => ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][+String(k).slice(5, 7) - 1] + ' ' + String(k).slice(0, 4),
  setApp: n => { APPSET.push(n); },
  hubStChip: k => `<span class="hub-st st-${k}">${k}</span>`,
  appIconId: (id, name, size) => `<span class="aicon" data-iid="${id}" data-ian="${name}" data-sz="${size}"></span>`,
  WD: { sti: { bigda: '🔴 Worse', dhyan: '🟡 Watch', behtar: '🟢 Better', normal: '⚪ Normal', jaldi: '⏳ Too early', lagu: '— N/A' } },
  uniVis: id => id !== 'id-hidden',
  appIdOf: name => ({ 'Alpha Pick': 'id-a', 'Beta Pick': 'id-b' })[name] || '',
  fetchGzJson: () => { LOADS++; return FAIL ? Promise.reject(new Error('net')) : Promise.resolve(FILE); },
};
vm.createContext(ctx);
// ── synthetic file: 3 visible apps + 1 hidden ──
const day = i => { const d = new Date(Date.UTC(2026, 7, 1 + i)); return d.toISOString().slice(0, 10); };
const rows = (n, s2h, smp) => Array.from({ length: n }, (_, i) => [day(i), 120, 100, Math.round(100 * s2h), 101, Math.round(100 * s2h) + 1, 50, null, null, smp]);
const FILE = { v: 1,
  apps: [
    { key: 'ka', app: 'Alpha File', app_id: 'id-a', steps: { splash: 'S', home: 'H', language: 'L' }, steps_changed: [], first_day: day(0), final_till: day(57), days: rows(60, 0.5, null) },
    { key: 'kb', app: 'Beta File', app_id: 'id-b', steps: { splash: 'S', home: 'H' }, steps_changed: [{ at: day(30), from: {} }], first_day: day(0), final_till: day(57), days: rows(60, 0.9, 0.02) },
    { key: 'kc', app: 'Gamma', app_id: 'id-c', steps: { splash: 'S', home: 'H' }, steps_changed: [], first_day: day(0), final_till: day(57), days: rows(60, 0.7, null) },
    { key: 'kh', app: 'Hidden', app_id: 'id-hidden', steps: { splash: 'S', home: 'H' }, steps_changed: [], first_day: day(0), final_till: day(57), days: rows(60, 0.1, null) },
  ],
  summary: [
    { key: 'kc', app: 'Gamma', status: 'Normal', why: '', s2h: 0.7, usual: 0.7, change: 0.004, s2h_any: 0.7, opened: 0.83, opened_usual: 0.83, fo_day: 120, fo_day_usual: 120, steps: {}, final_days: 58, sample: null },
    { key: 'kb', app: 'Beta File', status: 'Better', why: '', s2h: 0.9, usual: 0.8, change: 0.1, s2h_any: 0.9, opened: 0.83, opened_usual: 0.83, fo_day: 900, fo_day_usual: 800, steps: {}, final_days: 58, sample: 0.02 },
    { key: 'ka', app: 'Alpha File', status: 'Worse', why: '', s2h: 0.5, usual: 0.6, change: -0.1, s2h_any: 0.5, opened: 0.83, opened_usual: 0.83, fo_day: 120, fo_day_usual: 130, steps: { language: [0.5, 0.55] }, final_days: 58, sample: null },
    { key: 'kh', app: 'Hidden', status: 'Worse', why: '', s2h: 0.1, usual: 0.6, change: -0.5, s2h_any: 0.1, opened: 0.83, opened_usual: 0.83, fo_day: 5000, fo_day_usual: 5000, steps: {}, final_days: 58, sample: null },
  ] };
const tick = () => new Promise(r => setTimeout(r, 0));
(async () => {
  try {
    vm.runInContext(src, ctx);
    const FO = ctx.FO;
    // the pointer
    ctx.DATA = {};
    out.no_ptr = FO.ptr() === null;
    ctx.DATA = { firstopen: { file: '../x.json.gz', v: '1' } };
    out.bad_file = FO.ptr() === null;
    ctx.DATA = { firstopen: { file: 'firstopen.json.gz', v: 'v1', apps: { 'Alpha File': { status: 'Worse', s2h: 0.5, usual: 0.6, change: -0.1, fo_day: 120, id: 'id-a' },
      'Gamma': { status: 'Normal', s2h: 0.7, usual: 0.7, change: -0.004, fo_day: 120, id: 'id-c' } } },
      apps_catalog: [{ app_id: 'id-a', app_name: 'Alpha Pick' }, { app_id: 'id-b', app_name: 'Beta Pick' }] };
    out.ptr = !!FO.ptr();
    // the hub card: by id (the picker's name differs from the file's), the zero change, an app with no row
    out.card_alpha = FO.card('Alpha Pick');
    out.card_gamma = FO.card('Gamma');
    out.card_none = FO.card('Nobody');
    out.loads_before_open = LOADS;
    // a failed load, then Try again
    FAIL = true; FO.render(); FO.paint(); await tick(); await tick();
    out.fail_html = SCREEN.innerHTML.includes('data-fo-retry');
    FAIL = false;
    SCREEN.onclick({ target: { closest: s => s === '[data-fo-retry]' ? {} : null } }); await tick(); await tick();
    out.loads = LOADS;
    // All apps
    FO.paint();
    const h = SCREEN.innerHTML;
    out.all_chips = [...h.matchAll(/data-fo-filt="([^"]+)"[^>]*><span>[^<]*<\/span> <b>(\d+)<\/b>/g)].map(m => [m[1], +m[2]]);
    out.all_rows = [...h.matchAll(/<tr class="clk" data-fo-app="([^"]+)"/g)].map(m => m[1]);
    out.all_hidden = h.includes('Hidden');
    out.all_icons = [...h.matchAll(/<td class="fo-nm"><span class="fo-an"><span class="aicon" data-iid="([^"]+)" data-ian="([^"]+)" data-sz="22"><\/span><span>([^<]+)<\/span>/g)].map(m => [m[1], m[2], m[3]]);
    out.all_smp = /fo-smp[^>]*>≈<\/span><b>90%<\/b>/.test(h);
    out.all_zero_pts = h.includes('>0 pts<') && !h.includes('−0 pts');
    // a column sort (Splash → Home, high first) and the chip filter
    SCREEN.onclick({ target: { closest: s => s === '[data-fo-sort]' ? { dataset: { foSort: 's2h' } } : null } });
    out.sort_rows = [...TB.innerHTML.matchAll(/data-fo-app="([^"]+)"/g)].map(m => m[1]);
    SCREEN.onclick({ target: { closest: s => s === '[data-fo-filt]' ? { dataset: { foFilt: 'Worse' } } : null } });
    out.filt_rows = [...TB.innerHTML.matchAll(/data-fo-app="([^"]+)"/g)].map(m => m[1]);
    out.filt_minh = SCREEN.style.minHeight;
    SCREEN.onclick({ target: { closest: s => s === '[data-fo-filt]' ? { dataset: { foFilt: 'Too early' } } : null } });
    out.filt_empty = TB.innerHTML.includes('Is status me koi app nahi');
    SCREEN.onclick({ target: { closest: s => s === '[data-fo-filt]' ? { dataset: { foFilt: 'Too early' } } : null } });
    out.filt_off_rows = (TB.innerHTML.match(/data-fo-app=/g) || []).length;
    // a row tap = the picker's name
    SCREEN.onclick({ target: { closest: s => s === '[data-fo-app]' ? { dataset: { foApp: 'Alpha Pick' } } : null } });
    out.row_tap = APPSET.slice();
    // one app (by the picker's name → id)
    ctx.APP = 'Beta Pick'; FO.paint();
    const p = SCREEN.innerHTML;
    out.app_mini = /<td>First opens <small class="faint">\/ day<\/small><\/td><td>120<\/td><td>120<\/td><td>900<\/td><td>800<\/td>/.test(p);
    out.app_months = [...p.matchAll(/<td class="fo-nm">([A-Z][a-z]{2} 2026) <small>· (\d+)d<\/small><\/td><td>([\d,]+)<\/td>/g)].map(m => [m[1], +m[2], m[3]]);
    out.app_days = (p.match(/<tr><td class="fo-nm[^"]*">(<span class="fo-smp"[^>]*>≈<\/span>)?\d+ [A-Z][a-z]{2} 2026/g) || []).length;
    out.app_first_day_row = /<td class="fo-nm fo-nf"><span class="fo-smp"[^>]*>≈<\/span>29 Sep 2026 · not final<\/td>/.test(p);
    out.app_changed = p.includes('screens badle 31 Aug');
    out.app_smp_note = p.includes('sirf ~2% data padha');
    // years: a screens change in an earlier year keeps its year; the status window over New Year carries both
    const kbF = FILE.apps.find(z => z.key === 'kb'), chg0 = kbF.steps_changed; kbF.steps_changed = [{ at: '2025-06-20', from: {} }, { at: day(30), from: {} }]; FO.paint();
    out.yr_changed = SCREEN.innerHTML.includes('screens badle 20 Jun 2025, 31 Aug'); kbF.steps_changed = chg0; FO.paint();
    out.yr_gap = [FO._.ccGapNote({ missing: 3, final_till: '2026-01-10', first_day: '2025-01-01' }), FO._.ccGapNote({ missing: 3, final_till: '2026-03-28', first_day: '2025-01-01' })]
      .map(h => (h.match(/Status ke liye (.*?) ke saare din/) || [])[1]);
    out.app_lang_col = p.includes('<th>Language</th>');
    ctx.APP = 'Alpha Pick'; FO.paint();
    out.alpha_steps = /<span class="fo-bl">Language<\/span>.*?<b>50%<\/b> <small>usual 55%<\/small>/.test(SCREEN.innerHTML);
    out.alpha_lang_col = SCREEN.innerHTML.includes('<th>Language</th>');
    ctx.APP = 'Nobody'; FO.paint();
    out.app_missing = SCREEN.innerHTML.includes('Is app ka GA4 funnel data nahi');
    // no pointer: the plain note
    ctx.DATA = {}; ctx.APP = ''; FO.paint();
    out.no_ptr_note = SCREEN.innerHTML.includes('First open ka data is build me nahi bana');
  } catch (e) { errors.push(String(e && e.stack || e)); }
  try { await byCountry(); } catch (e) { errors.push(String(e && e.stack || e)); }
  try { out.ads = await byAds(); } catch (e) { errors.push(String(e && e.stack || e)); }
  try { out.chk = await byChecks(); } catch (e) { errors.push(String(e && e.stack || e)); }
  try { out.nullhome = await byNullHome(); } catch (e) { errors.push(String(e && e.stack || e)); }
  try { out.ver = await byVersions(); } catch (e) { errors.push(String(e && e.stack || e)); }
  console.log(JSON.stringify({ errors, out }));
})();

// ── by country: a fresh page context; getElementById finds an id only while it is in the current html (as the DOM would),
// and a rebuilt screen gets new elements ──
async function byCountry() {
  const S2 = el('firstopen'), IDS = {};
  let html2 = '';
  Object.defineProperty(S2, 'innerHTML', { get: () => html2, set: v => { html2 = String(v); for (const k of Object.keys(IDS)) delete IDS[k]; } });
  const live = () => html2 + Object.values(IDS).map(e => e._html).join('');
  const LD = {}, FAILCC = new Set();
  const CODES = ['XA', 'XB', 'XC', 'XD', 'XE', 'XF', 'XG', 'XH', 'XI'];
  const VAL = { XA: [500, 400, 200], XB: [300, 250, 200], XC: [200, 150, 100], XD: [100, 80, 40], XE: [50, 40, 20], XF: [20, 16, 8], XG: [10, 8, 4], XH: [5, 4, 2], XI: [1, 1, 0] };
  const ST = { XA: 'Worse', XB: 'Better', XC: 'Normal', XD: 'Watch' };
  const S2H = { XA: 0.5, XB: 0.8, XC: 0.66, XD: 0.5, XE: 0.5, XF: 0.5, XG: 0.5, XH: 0.5, XI: 0 };
  const FOD = { XA: 500, XB: 300, XC: 200, XD: 100, XE: 50, XF: 20, XG: 10, XH: 5, XI: 0.4 };
  const ccFile = (key, codes, more) => ({ v: 1, key, app_id: 'id-' + key, final_till: day(57), first_day: day(0), ...(more || {}),
    days: Array.from({ length: 60 }, (_, i) => { const c = {}; for (const k of codes) if (k !== 'XI' || i % 3 === 0) c[k] = VAL[k].slice();
      const t = [0, 1, 2].map(j => Object.values(c).reduce((s, v) => s + v[j], 0) + [9, 8, 7][j]); return [day(i), t[0], t[1], t[2], i === 40 ? 0.25 : null, c]; }),
    summary: codes.map(k => ({ cc: k, status: ST[k] || 'N/A', why: ST[k] ? '' : 'low data', s2h: S2H[k], usual: k === 'XA' ? 0.6 : S2H[k], change: k === 'XA' ? -0.1 : 0,
      opened: 0.8, opened_usual: 0.8, fo_day: FOD[k], fo_day_usual: FOD[k] + 10, final_days: 58, sample: k === 'XB' ? 0.25 : null, share: FOD[k] / 1300 })),
    unnamed: { summary: { fo_day: 9, opened: 0.89, s2h: 0.875, share: 9 / 1300 } } });
  const CCF = { 'firstopen_cc_0123456789ab.json.gz': ccFile('kb', CODES, { last_day: day(59), missing: 0 }),
    'firstopen_cc_abcdef012345.json.gz': ccFile('kc', ['XA', 'XB'], { last_day: day(59), missing: 0 }),
    'firstopen_cc_dddddddddddd.json.gz': ccFile('kd', ['XA', 'XB', 'XC']) };
  // Epsilon: its country store has a hole (days 20 … 39 not read yet), so the status window lacks 18 days → Too early
  const GAP = ccFile('ke', ['XA', 'XB'], { last_day: day(59), missing: 18 });
  GAP.days = GAP.days.filter((d, i) => i < 20 || i >= 40);
  GAP.summary.forEach(x => { x.status = 'Too early'; x.why = 'country data incomplete: 18 din missing'; });
  // GA4's funnel no longer has 5 days of the hole and the 3 days before the country store's first day (the app's day 1 is
  // 3 earlier): its report's first opens by country kept for them (31 Jul: XB only → XA 0; 23 Aug: an older record, no counts)
  GAP.gone = [day(-3), day(-2), day(-1), day(20), day(21), day(22), day(23), day(24)];
  GAP.gone_fo = { [day(-3)]: { XA: 11, XB: 3 }, [day(-2)]: { XA: 12 }, [day(-1)]: { XB: 2 }, [day(20)]: { XA: 21 }, [day(21)]: { XA: 22 },
    [day(23)]: { XA: 24 }, [day(24)]: { XA: 25 } };
  GAP.nobody = [];
  CCF['firstopen_cc_eeeeeeeeeeee.json.gz'] = GAP;
  // Eta: the app's day 1 six days before its country store's: 31 Jul not read, 30 Jul GA4 named no country, 29 Jul not
  // read, 28 Jul gone (first opens 7), 26 – 27 Jul not read; Theta: two days before, neither read yet
  CCF['firstopen_cc_cccccccccccc.json.gz'] = ccFile('kg', ['XA', 'XB'], { last_day: day(59), missing: 0, gone: [day(-4)],
    gone_fo: { [day(-4)]: { XA: 7 } }, nobody: [day(-2)] });
  CCF['firstopen_cc_bbbbbbbbbbbb.json.gz'] = ccFile('kt', ['XA', 'XB'], { last_day: day(59), missing: 0 });
  CCF['firstopen_cc_ffffffffffff.json.gz'] = ccFile('kf', ['XA', 'XB', 'XC'], { last_day: day(59), missing: 0 });
  const ptrOf = (f, n) => ({ file: f, v: 'c-' + f.slice(13, 17), from: day(0), n, days: 60 });
  const F2 = JSON.parse(JSON.stringify(FILE));
  F2.apps = F2.apps.filter(a => a.key !== 'kh');
  F2.apps[1].cc = ptrOf('firstopen_cc_0123456789ab.json.gz', 9);
  F2.apps[2].cc = ptrOf('firstopen_cc_abcdef012345.json.gz', 2);
  F2.apps.push({ ...JSON.parse(JSON.stringify(F2.apps[2])), key: 'kd', app: 'Delta', app_id: 'id-d', cc: ptrOf('firstopen_cc_dddddddddddd.json.gz', 3) });
  // the All countries table of an app whose day 1 is k days before the country store's (its rows really start there)
  const from = k => ({ first_day: day(-k), days: rows(60 + k, 0.7, null).map((r, i) => [day(i - k), ...r.slice(1)]) });
  F2.apps.push({ ...JSON.parse(JSON.stringify(F2.apps[2])), key: 'ke', app: 'Epsilon', app_id: 'id-e', cc: ptrOf('firstopen_cc_eeeeeeeeeeee.json.gz', 2), ...from(3) });
  F2.apps.push({ ...JSON.parse(JSON.stringify(F2.apps[2])), key: 'kf', app: 'Zeta', app_id: 'id-f', cc: ptrOf('firstopen_cc_ffffffffffff.json.gz', 3) });
  F2.apps.push({ ...JSON.parse(JSON.stringify(F2.apps[2])), key: 'kg', app: 'Eta', app_id: 'id-g', cc: ptrOf('firstopen_cc_cccccccccccc.json.gz', 2), ...from(6) });
  F2.apps.push({ ...JSON.parse(JSON.stringify(F2.apps[2])), key: 'kt', app: 'Theta', app_id: 'id-t', cc: ptrOf('firstopen_cc_bbbbbbbbbbbb.json.gz', 2), ...from(2) });
  F2.summary = F2.summary.filter(x => x.key !== 'kh').concat([{ ...F2.summary[0], key: 'kd', app: 'Delta' }, { ...F2.summary[0], key: 'ke', app: 'Epsilon' },
    { ...F2.summary[0], key: 'kf', app: 'Zeta' }, { ...F2.summary[0], key: 'kg', app: 'Eta' }, { ...F2.summary[0], key: 'kt', app: 'Theta' }]);
  const c2 = { ...ctx, DATA: { firstopen: { file: 'firstopen.json.gz', v: 'v2', apps: {} }, apps_catalog: [{ app_id: 'id-a', app_name: 'Alpha Pick' }, { app_id: 'id-b', app_name: 'Beta Pick' }] },
    APP: 'Beta Pick',
    document: { querySelector: s => s === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (s === '.screen[data-screen=firstopen]' ? S2 : null),
      getElementById: id => id !== 'fo-chart' && live().includes('id="' + id + '"') ? (IDS[id] || (IDS[id] = el())) : null },
    screenDiv: () => S2, setApp: () => {},
    valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
    fetchGzJson: u => { const f = String(u).split('?')[0]; LD[f] = (LD[f] || 0) + 1;
      if (FAILCC.has(f)) { FAILCC.delete(f); return Promise.reject(new Error('net')); }
      return Promise.resolve(f === 'firstopen.json.gz' ? F2 : JSON.parse(JSON.stringify(CCF[f]))); } };
  vm.createContext(c2);
  vm.runInContext(src, c2);
  const FO = c2.FO, R = {};
  const click = (sel, ds) => S2.onclick({ target: { closest: s => s === sel ? { dataset: ds } : null } });
  const rowsOf = h => [...h.matchAll(/<tr class="clk[^"]*" data-fo-ccr="([^"]+)"/g)].map(m => m[1]);
  FO.render(); FO.paint(); await tick(); await tick();          // the main file → the app view, then its country file
  R.loading_ctl = /<div class="fo-cc" id="fo-cc"[^>]*><span class="fo-ccl">Country<\/span><span class="fo-ccw">⏳ Country data loading…<\/span><\/div>/.test(html2) || null;
  // the in-card controls (Every month / Every day): the same loading state, the All-countries tables drawn at once
  const LOADING_CTL = '<span class="fo-ccl">Country</span><span class="fo-ccw">⏳ Country data loading…</span>';
  R.in_loading = ['m', 'd'].every(k => html2.includes(`<div class="fo-cc fo-cci" id="fo-cc-${k}" role="group" aria-label="Country">${LOADING_CTL}</div>`))
    && /<h3>Every month<\/h3><span[^>]*>[^<]*<\/span><\/div><div class="fo-cc fo-cci" id="fo-cc-m"[^>]*>.*?<\/div><div id="fo-mtw"><div class="fo-tw"><table class="fo-t"><thead><tr><th>Month<\/th>/.test(html2)
    && /<h3>Every day<\/h3><span[^>]*>[^<]*<\/span><\/div><div class="fo-cc fo-cci" id="fo-cc-d"[^>]*>.*?<\/div><div id="fo-dtw"><div class="fo-tw fo-tall"><table class="fo-t"><thead><tr><th>Day<\/th>.*?<th>Incl\. late open<\/th>/.test(html2);
  const loadingHtml = html2;
  await tick(); await tick();
  R.view_at_once = html2.includes('<td>First opens <small class="faint">/ day</small></td>') && html2.includes('<th>Incl. late open</th>');
  R.loads_main = LD['firstopen.json.gz'];
  R.loads_b = LD['firstopen_cc_0123456789ab.json.gz'];
  R.loads_other = (LD['firstopen_cc_abcdef012345.json.gz'] || 0) + (LD['firstopen_cc_dddddddddddd.json.gz'] || 0);
  const ctl = IDS['fo-cc'] ? IDS['fo-cc']._html : '';
  R.chips = [...ctl.matchAll(/<button type="button" class="fo-ccc" data-fo-cc="([^"]*)" aria-pressed="(true|false)"/g)].map(m => [m[1], m[2]]);
  R.chip_xa = ctl.includes('data-fo-cc="XA" aria-pressed="false" title="Name XA"><span class="fo-fl">[XA]</span> XA</button>');
  R.select = [...ctl.matchAll(/<option value="([^"]*)"[^>]*>([^<]*)<\/option>/g)].map(m => [m[1], m[2]]);
  R.select_placeholder = ctl.includes('<option value="" disabled selected>More countries ▾</option>');
  // the file arrived: the in-card controls are the top one (same chips, same select), filled in place
  R.in_arrived = !!ctl && ['fo-cc-m', 'fo-cc-d'].every(id => IDS[id] && IDS[id]._html === ctl);
  const board = IDS['fo-ccbx'] ? IDS['fo-ccbx']._html : '';
  R.board_rows = rowsOf(board);
  // (the board over its period — the default 7 days = the last 7 final days, 21 – 27 Sep: no ads file here, so its four
  // columns "—")
  R.board_unnamed_last = /data-fo-ccr="XI"[\s\S]*<tr class="fo-un"><td class="fo-nm"><span class="fo-an"><span class="fo-fl">❔<\/span><span>Not named<\/span><\/span><\/td><td class="fo-stc"><small>no status<\/small><\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>63<\/td><td><b>88%<\/b><\/td><td>89%<\/td><td>0.8%<\/td><\/tr><\/tbody>/.test(board);
  R.board_total_first = /<tbody><tr class="fo-tot"><td class="fo-nm">🌍 All countries<\/td><td class="fo-stc"><small>period ka total<\/small><\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>8,361<\/td><td><b>61%<\/b><\/td><td>80%<\/td><td>100%<\/td><\/tr><tr class="clk" data-fo-ccr="XA">/.test(board);
  R.board_period = board.includes('<h3>By country · 21 Sep 2026 – 27 Sep 2026</h3>') && board.includes('data-fo-per="7" aria-pressed="true">7 days</button>')
    && ['today', 'yday', '30', '60', '90', 'tm', 'lm', 'all', 'cus'].every(k => board.includes(`data-fo-per="${k}" aria-pressed="false"`))
    // the owner's standard picker, in his order (3 Nov 2026)
    && [...board.matchAll(/data-fo-per="([^"]+)"/g)].map(m => m[1]).join(',') === 'today,yday,7,tm,lm,30,60,90,year,lastyear,all,cus,mon:2026-07,mon:2026-08,mon:2026-09'
    && board.includes('Google Ads installs ka data abhi nahi bana');
  R.board_chips = [...board.matchAll(/data-fo-ccfilt="([^"]+)"[^>]*><span>[^<]*<\/span> <b>(\d+)<\/b>/g)].map(m => [m[1], +m[2]]);
  R.board_cells_xa = board.includes('<small>7 din 50% · usual 60% · −10 pts</small></td><td>—</td><td>—</td><td>—</td><td>—</td><td>3,500</td><td><b>50%</b></td><td>80%</td><td>42%</td></tr>');
  R.board_cells_xi = board.includes('<small>7 din 0% · usual 0% · 0 pts</small></td><td>—</td><td>—</td><td>—</td><td>—</td><td>3</td><td><b>0%</b></td><td>100%</td><td>&lt;0.1%</td></tr>');
  R.board_note = board.includes('Country funnel <b>1 Aug 2026 – 29 Sep 2026</b> ka hai, sirf First open → Splash → Home.');
  R.board_no_gap_note = !board.includes('fo-ccgap');
  // the board: a column sort, the status filter (no jump), back
  click('[data-fo-ccsort]', { foCcsort: 's2h' });
  R.sort_s2h = rowsOf(IDS['fo-ccbw']._html);
  R.sort_unnamed_last = /<tr class="fo-un">[\s\S]*<\/tbody>/.test(IDS['fo-ccbw']._html) && !/<tr class="fo-un">[\s\S]*data-fo-ccr=/.test(IDS['fo-ccbw']._html);
  click('[data-fo-ccsort]', { foCcsort: 'fo' });
  S2.style.minHeight = '';
  click('[data-fo-ccfilt]', { foCcfilt: 'N/A' });
  R.filt_rows = rowsOf(IDS['fo-ccbw']._html);
  R.filt_no_unnamed = !IDS['fo-ccbw']._html.includes('fo-un');
  R.filt_minh = S2.style.minHeight;
  click('[data-fo-ccfilt]', { foCcfilt: 'Too early' });
  R.filt_empty = IDS['fo-ccbw']._html.includes('Is status me koi country nahi');
  click('[data-fo-ccfilt]', { foCcfilt: 'Too early' });
  R.filt_off = rowsOf(IDS['fo-ccbw']._html).length;
  // the All countries view = today's view + the Country control + the board, nothing else
  FO.paint();
  const a = FO._.appOf('Beta Pick'), x = F2.summary.find(z => z.key === 'kb');
  const withCc = html2, top = FO._.ccTop(a), slot = FO._.ccSlot(a), inM = FO._.ccIn(a, 'm'), inD = FO._.ccIn(a, 'd');
  const cc0 = a.cc; delete a.cc; FO.paint(); const noCc = html2; a.cc = cc0;
  R.all_plus_four = [top, slot, inM, inD].every(x => withCc.includes(x)) && withCc.replace(top, '').replace(slot, '').replace(inM, '').replace(inD, '') === noCc;
  R.nocc_plain = !noCc.includes('fo-cc') && !noCc.includes('By country') && !noCc.includes('fo-ccx');
  // while the country file loads: today's view + the three controls (loading) + the empty board slot, nothing else
  R.loading_plus = loadingHtml.split(LOADING_CTL).length === 4
    && loadingHtml.replace(/<div class="fo-cc(?: fo-cci)?" id="fo-cc(?:-[md])?" role="group" aria-label="Country"><span class="fo-ccl">Country<\/span><span class="fo-ccw">⏳ Country data loading…<\/span><\/div>/g, '').replace('<div id="fo-ccbx"></div>', '') === noCc;
  // All countries: the in-card controls sit right under each card's title (titles as today, no ✕ in the cards), the same
  // control as the top one
  R.in_all = inM.includes('data-fo-cc="" aria-pressed="true"') && inM.replace('fo-cc fo-cci" id="fo-cc-m"', '') === inD.replace('fo-cc fo-cci" id="fo-cc-d"', '')
    && inM.replace('<div class="fo-cc fo-cci" id="fo-cc-m"', '<div class="fo-cc" id="fo-cc"') === top
    && withCc.includes('<h3>Every month</h3><span class="faint" style="font-size:11.5px">mahine ke aage = us mahine ke din</span></div>' + inM + '<div id="fo-mtw"><div class="fo-tw">')
    && withCc.includes('<h3>Every day</h3><span class="faint" style="font-size:11.5px">sabse naya din upar</span></div>' + inD + '<div id="fo-dtw"><div class="fo-tw fo-tall">')
    && !withCc.includes('fo-ccx');
  R.top_under_crumb = /<\/div><div class="fo-cc" id="fo-cc"/.test(withCc) && withCc.indexOf('id="fo-cc"') < withCc.indexOf('Today · Yesterday');
  R.board_after_grid = withCc.indexOf('id="fo-ccbx"') > withCc.indexOf('id="fo-chart"') && withCc.indexOf('id="fo-ccbx"') < withCc.indexOf('<h3>Every month</h3>');
  // a chip: the country's view from its own rows (no file load), the page keeps its height
  FO.paint(); S2.style.minHeight = '';
  click('[data-fo-cc]', { foCc: 'XB' });
  let h = html2;
  R.pick_cc = FO._.cc();
  R.pick_minh = S2.style.minHeight;
  R.pick_loads = LD['firstopen_cc_0123456789ab.json.gz'];
  R.pick_crumb = h.includes('<span class="fo-cct">[XB] Name XB</span>') && h.includes('data-fo-ccx="1">✕ All countries</button>') && h.includes('<span class="hub-st st-behtar">behtar</span>');
  R.pick_chip_on = h.includes('data-fo-cc="XB" aria-pressed="true"') && h.includes('data-fo-cc="" aria-pressed="false"');
  R.pick_mini = /<td>First opens <small class="faint">\/ day<\/small><\/td><td>300<\/td><td>300<\/td><td>300<\/td><td>310<\/td><\/tr><tr><td>Opened app<\/td><td>83%<\/td><td>83%<\/td><td>80%<\/td><td>80%<\/td><\/tr><tr><td>Splash → Home<\/td><td>80%<\/td><td>80%<\/td><td><b>80%<\/b><\/td><td>80%<\/td><\/tr><\/tbody>/.test(h);
  R.pick_no_late = !h.includes('Incl. late open') && !h.includes('<th>Language</th>');
  R.pick_steps = (h.match(/class="fo-bl"/g) || []).length === 1 && h.includes('<span class="fo-bl">Home</span>')
    && h.includes('<p class="fo-note">Country ke liye sirf <b>Home</b> ka step — baaki steps kyun nahi, wo neeche <b>Every day</b> card me likha hai.</p>');
  R.pick_note = h.includes('<p class="fo-note">🌍 Country data <b>1 Aug 2026 – 29 Sep 2026</b> ka hai (usse purana country-wise nahi milta).</p>');
  // the Home line reads the rows on screen: a "—" Home only the picked country has gets the line; one in another country does not
  const NL = s => s.endsWith(' “—” = us din ka naye tareeke ka Home nahi mila (GA4 se wo din dobara nahi mil sakta, ya abhi padhna baaki hai).');
  const cdk = FO._.ccData(a), d5 = cdk && cdk.days[5][5], xb = d5 && d5.XB[2], xa = d5 && d5.XA[2];
  const n0 = FO._.homeNote(a);
  if (d5) d5.XA[2] = null;
  const n1 = FO._.homeNote(a);
  if (d5) { d5.XA[2] = xa; d5.XB[2] = null; }
  const n2 = FO._.homeNote(a);
  if (d5) d5.XB[2] = xb;
  R.note_cc = [!!d5, !NL(n0), !NL(n1), NL(n2), FO._.homeNote(a) === n0];
  const HD = /<small class="fo-mx">· (\d+)d<\/small><\/td>/g, hd0 = [...h.matchAll(HD)].length;   // (Every month, below)
  // the in-card controls follow the one pick; the card titles say the country + ✕ All countries (as the ROI card)
  R.pick_in_on = (h.match(/data-fo-cc="XB" aria-pressed="true"/g) || []).length === 3 && (h.match(/data-fo-cc="" aria-pressed="true"/g) || []).length === 0
    && h.includes('id="fo-cc-m"') && h.includes('id="fo-cc-d"');
  const X = '<button type="button" class="fo-back fo-ccx" data-fo-ccx="1">✕ All countries</button>';
  R.pick_titles = h.includes(`<div class="ct"><h3>Every month · [XB] Name XB</h3>${X}<span class="faint" style="font-size:11.5px">mahine ke aage = us mahine ke din</span></div><div class="fo-cc fo-cci" id="fo-cc-m"`)
    && h.includes(`<div class="ct"><h3>Every day · [XB] Name XB</h3>${X}<span class="faint" style="font-size:11.5px">sabse naya din upar</span></div><div class="fo-cc fo-cci" id="fo-cc-d"`);
  // Every day for a country: the columns it can fill, and ONE line (in that card, under its control) saying why the others
  // are not there — the text on screen once
  const dayCard = h.slice(h.indexOf('<h3>Every day · '));
  R.pick_day_cols = /<\/select><\/div><p class="fo-note">🌍 Country view me sirf <b>First open → Splash → Home<\/b> hai — Language \/ Permission \/ Intro aur "incl\. late open" country-wise nahi padhe, isliye wo columns yahan nahi\.<\/p><div class="fo-tw fo-tall"><table class="fo-t"><thead><tr><th>Day<\/th><th>First opens<\/th><th>Splash<\/th><th>Home<\/th><th>Splash → Home<\/th><th>Opened app<\/th><\/tr><\/thead>/.test(dayCard);
  // ... across the WHOLE country view (crumb, notes, Steps card, board, cards): the reason once, the dates once (the note
  // under the Country control), the board's note without either (the tab's lead line, on every view, only DEFINES "incl.
  // late open" — not counted)
  // (the Home line under the title — "Language / Permission ke baad Home …" — is the tab's own, said once on every view: not counted either)
  const cnt = (s, re) => (s.match(re) || []).length, HN = /<p class="fo-note fo-homenote">.*?<\/p>/, hn = h.replace(HN, ''), hv = hn.replace(/^<p class="fo-note fo-lead">.*?<\/p>/, '');
  R.pick_home_line = cnt(h, HN) === 1 && cnt(h, /Home<\/b> = Language \/ Permission ke baad Home tak pahunche new users \(17 Dec 2026 se\)\. Pehle Home screen khulte hi gin liya jaata tha\./g) === 1;
  R.pick_cols_once = hv.length < hn.length && hn.split(FO._.CC_COLS).length === 2 && cnt(hn, /country-wise nahi padhe/g) === 1
    && cnt(hn, /Language \/ Permission/g) === 1 && cnt(hv, /late open/g) === 1 && cnt(hn, /Country view me sirf/g) === 1;
  R.pick_dates_once = cnt(h, /1 Aug 2026 – 29 Sep 2026/g) === 1 && cnt(h, /usse purana country-wise/g) === 1 && cnt(h, /2 mahine/g) === 0
    && /Google Ads ne nahi batayi\.<\/p><\/div><\/div><div class="card fo-card"><div class="ct"><h3>Every month · /.test(h);
  R.pick_no_gap = !h.includes('fo-gap') && !h.includes('fo-ccgap');
  R.pick_months = [...h.matchAll(/<td class="fo-nm">(?:<span class="fo-smp"[^>]*>≈<\/span>)?([A-Z][a-z]{2} 2026) <small>· (\d+)d<\/small><\/td><td>([\d,]+)<\/td><td>([\d,]+)<\/td><td>([\d,]+)<\/td><td><b>(\d+%)<\/b><\/td><td>(\d+%)<\/td>/g)].map(m => m.slice(1));
  R.pick_month_smp = /<td class="fo-nm"><span class="fo-smp"[^>]*>≈<\/span>Sep 2026/.test(h);
  R.pick_days = (h.match(/<tr><td class="fo-nm[^"]*">(<span class="fo-smp"[^>]*>≈<\/span>)?\d+ [A-Z][a-z]{2} 2026/g) || []).length;
  R.pick_nf = h.includes('<td class="fo-nm fo-nf">29 Sep 2026 · not final</td><td>300</td><td>250</td><td>200</td><td><b>80%</b></td><td>83%</td>');
  R.pick_smp_day = /<td class="fo-nm"><span class="fo-smp"[^>]*>≈<\/span>10 Sep 2026<\/td>/.test(h);
  R.pick_board_on = h.includes('<tr class="clk on" data-fo-ccr="XB" aria-current="true">');
  // a board row: the board's own scroll kept (the row stays where it was tapped)
  IDS['fo-ccbw'].scrollTop = 333; S2.style.minHeight = '';
  click('tr[data-fo-ccr]', { foCcr: 'XH' });
  R.row_cc = FO._.cc();
  R.row_scroll = IDS['fo-ccbw'] ? IDS['fo-ccbw'].scrollTop : null;
  R.row_minh = S2.style.minHeight;
  R.row_select_on = html2.includes('<select class="fo-ccs on" data-fo-ccsel="1"') && html2.includes('<option value="XH" selected>');
  // the select
  S2.onchange({ target: { closest: s => s === '[data-fo-ccsel]' ? { value: 'XG' } : null } });
  R.sel_cc = FO._.cc();
  R.sel_view = html2.includes('<span class="fo-cct">[XG] Name XG</span>') && html2.includes('<option value="XG" selected>');
  // another app: the pick stays; that app's file loads once; it has no XG → the message with the picker, never an empty table
  c2.APP = 'Gamma'; FO.paint();
  const ga = FO._.appOf('Gamma'), gx = F2.summary.find(z => z.key === 'kc'), gw = FO._.ccWait();
  R.g_loading = gw === '<div class="card fo-card"><div class="fo-ccm"><p class="fo-note">🌍 <b>[XG] Name XG</b> chuna hai — is app ka country data aate hi uska view khulega; tab tak neeche <b>All countries</b> ke numbers.</p><button type="button" class="fo-back" data-fo-ccx="1">✕ All countries</button></div></div>'
    && html2.split(LOADING_CTL).length === 4 && html2.includes(FO._.ccTop(ga) + gw)
    && html2.replace(gw, '').endsWith(FO._.appHtml(ga, gx, FO._.ccTop(ga), FO._.ccSlot(ga), FO._.ccIn(ga, 'm'), FO._.ccIn(ga, 'd')))
    && !html2.includes('fo-cct') && !html2.includes('class="fo-back fo-ccx"');
  await tick(); await tick();
  R.g_loads = LD['firstopen_cc_abcdef012345.json.gz'];
  R.g_missing = html2.includes('Is app me <b>[XG] Name XG</b> ka First open data nahi.') && !html2.includes('<table') && rowsOf(html2).length === 0;
  R.g_picker = [...html2.matchAll(/data-fo-cc="([^"]*)" aria-pressed="(true|false)"/g)].map(m => m[1]);
  c2.APP = 'Alpha Pick'; FO.paint();
  R.a_missing = html2.includes('Is app me <b>[XG] Name XG</b> ka First open data nahi (is app ka country-wise data abhi nahi bana).') && !html2.includes('<table') && !html2.includes('id="fo-cc"');
  c2.APP = 'Beta Pick'; FO.paint();
  R.back_b = html2.includes('<span class="fo-cct">[XG] Name XG</span>') && LD['firstopen_cc_0123456789ab.json.gz'] === 1;
  // a country picked (in the Every day card), then another app whose country file FAILS (hub "Change app" / the App picker):
  // All countries at once — the line for the pick + ✕, the three controls with Try again, every table — never the crumb and
  // a control alone; Try again → that country's view
  S2.onclick({ target: { closest: s => s === '[data-fo-cc]' ? { dataset: { foCc: 'XB' } } : s === '.fo-cc' ? { id: 'fo-cc-d' } : null } });
  FAILCC.add('firstopen_cc_ffffffffffff.json.gz');
  c2.APP = 'Zeta'; FO.paint();
  const za = FO._.appOf('Zeta'), zx = F2.summary.find(z => z.key === 'kf'), zw = FO._.ccWait(), TRY = '<span class="fo-ccl">Country</span><span class="fo-ccw">⚠️ Country data load nahi hua. <button type="button" class="fo-lnkb" data-fo-ccretry="1">Try again</button></span>';
  const allOf = () => FO._.appHtml(za, zx, FO._.ccTop(za), FO._.ccSlot(za), FO._.ccIn(za, 'm'), FO._.ccIn(za, 'd'));
  R.w_loading = FO._.cc() === 'XB' && html2.split(LOADING_CTL).length === 4 && html2.includes(FO._.ccTop(za) + zw) && html2.replace(zw, '').endsWith(allOf());
  await tick(); await tick();
  R.w_failed = html2.split(TRY).length === 4 && (html2.match(/data-fo-ccretry/g) || []).length === 3 && html2.includes(FO._.ccTop(za) + zw)
    && html2.replace(zw, '').endsWith(allOf()) && /<h3>Every day<\/h3>.*<th>Incl\. late open<\/th>/.test(html2) && html2.includes('<h3>Every month</h3>')
    && html2.includes('<td>First opens <small class="faint">/ day</small></td>') && !html2.includes('fo-cct') && !html2.includes('class="fo-back fo-ccx"') && FO._.cc() === 'XB';
  click('[data-fo-ccretry]', {});
  R.w_retry_loading = ['fo-cc', 'fo-cc-m', 'fo-cc-d'].every(id => IDS[id] && IDS[id]._html === LOADING_CTL);
  await tick(); await tick();
  R.w_view = LD['firstopen_cc_ffffffffffff.json.gz'] === 2 && html2.includes('<span class="fo-cct">[XB] Name XB</span>') && html2.includes('<h3>Every day · [XB] Name XB</h3>')
    && !html2.includes('chuna hai — is app ka country data aate hi');
  c2.APP = 'Beta Pick'; FO.paint();
  // ✕ All countries
  click('[data-fo-ccx]', {});
  R.x_cc = FO._.cc();
  R.x_all = html2.includes('data-fo-cc="" aria-pressed="true"') && html2.includes('<th>Incl. late open</th>') && html2.includes('<h3>By country · ');
  // ONE state for the three controls: a chip in the Every month card, the select in the Every day card, the ✕ in a card
  const tgt = (sel, ds, from) => ({ closest: s => s === sel ? { dataset: ds, value: ds.value } : s === '.fo-cc' && from ? { id: from } : null });
  S2.onclick({ target: tgt('[data-fo-cc]', { foCc: 'XC' }, 'fo-cc-m') });
  R.in_m_cc = FO._.cc();
  R.in_m_all3 = (html2.match(/data-fo-cc="XC" aria-pressed="true"/g) || []).length === 3 && html2.includes('<h3>Every day · [XC] Name XC</h3>');
  S2.onchange({ target: tgt('[data-fo-ccsel]', { value: 'XI' }, 'fo-cc-d') });
  R.in_d_cc = FO._.cc();
  R.in_d_all3 = (html2.match(/<option value="XI" selected>/g) || []).length === 3 && (html2.match(/<select class="fo-ccs on"/g) || []).length === 3
    && html2.includes('<span class="fo-cct">[XI] Name XI</span>') && html2.includes('<h3>Every month · [XI] Name XI</h3>');
  S2.onclick({ target: { closest: s => s === '[data-fo-ccx]' ? { dataset: {} } : s === '.fo-card' ? { querySelector: q => q === '.fo-cci' ? { id: 'fo-cc-d' } : null } : null } });
  R.in_x_cc = FO._.cc();
  R.in_x_all = (html2.match(/data-fo-cc="" aria-pressed="true"/g) || []).length === 3 && html2.includes('<h3>Every day</h3>') && !html2.includes('fo-ccx');
  R.from = [FO._.ccFrom(tgt('[data-fo-cc]', { foCc: 'XA' }, 'fo-cc-d')), FO._.ccFrom(tgt('[data-fo-cc]', { foCc: 'XA' }, '')),
    FO._.ccFrom({ closest: s => s === '.fo-card' ? { querySelector: () => null } : null }), FO._.ccFrom(null)];
  // a failed country load: Try again in the country area only; the rest drawn from the main file; the tap loads it again
  FAILCC.add('firstopen_cc_dddddddddddd.json.gz');
  c2.APP = 'Delta'; FO.paint(); await tick(); await tick();
  const all = live();
  const CCW = ['fo-cc', 'fo-cc-m', 'fo-cc-d'];
  R.f_retry_in_area = CCW.every(id => IDS[id] && IDS[id]._html === '<span class="fo-ccl">Country</span><span class="fo-ccw">⚠️ Country data load nahi hua. <button type="button" class="fo-lnkb" data-fo-ccretry="1">Try again</button></span>')
    && (all.match(/data-fo-ccretry/g) || []).length === 3;              // the top control + the two in-card ones, nowhere else
  R.f_rest = html2.includes('<td>First opens <small class="faint">/ day</small></td>') && html2.includes('<th>Incl. late open</th>') && !all.includes('data-fo-retry') && IDS['fo-ccbx']._html === '';
  click('[data-fo-ccretry]', {});
  R.f_loading = CCW.every(id => IDS[id]._html.includes('⏳ Country data loading…'));
  await tick(); await tick();
  R.f_loads = LD['firstopen_cc_dddddddddddd.json.gz'];
  R.f_ok = rowsOf(IDS['fo-ccbx']._html).join(',') === 'XA,XB,XC' && CCW.every(id => IDS[id]._html.includes('data-fo-cc="XC" aria-pressed="false"'));
  R.f_range_fallback = IDS['fo-ccbx']._html.includes('Country funnel <b>1 Aug 2026 – 29 Sep 2026</b> ka hai');   // no last_day: its last day
  // the strip: the top 6 chips in ONE sideways-scrolling row (the control keeps one height whatever it holds)
  R.strip = /<span class="fo-ccl">Country<\/span><button type="button" class="fo-ccc" data-fo-cc=""[^>]*>🌍 All countries<\/button><span class="fo-ccr">(<button type="button" class="fo-ccc"[^>]*>.*?<\/button>){3}<\/span><select /.test(IDS['fo-cc']._html);
  // a hole in the country store: the range, ONE warning, the gap row, the chart on the calendar
  c2.APP = 'Epsilon'; FO.paint(); await tick(); await tick();
  const gb = IDS['fo-ccbx'] ? IDS['fo-ccbx']._html : '';
  R.g_warn = (gb.match(/class="fo-note fo-ccgap"/g) || []).length === 1 && gb.includes('⚠️ Status ke liye 24 Aug – 27 Sep ke saare din ka country data chahiye — inme se <b>18 din</b> abhi nahi padhe (country data 1 Aug 2026 – 29 Sep 2026;')
    && gb.includes('Isliye abhi status <b>Too early</b>');
  R.g_why = gb.includes('<small>country data incomplete: 18 din missing</small>');
  click('[data-fo-cc]', { foCc: 'XA' });
  const gh = html2;
  R.g_view_warn = (gh.match(/class="fo-note fo-ccgap"/g) || []).length === 2;      // the view's note + the board's
  R.g_gap_rows = [...gh.matchAll(/<tr class="fo-gap"><td colspan="6">([^<]*)<\/td><\/tr>/g)].map(m => m[1]);
  // every day in its place, newest first: 10 Sep, the 15 days not read yet (one row), the 5 gone days (one row each, the
  // report's first opens, the funnel "—"), 20 Aug … 1 Aug, then the app's day 1 … 31 Jul (gone) LAST, right before </tbody>
  R.g_gap_between = /10 Sep 2026<\/td>(?:(?!<tr).)*<\/tr><tr class="fo-gap"><td colspan="6">↕ 15 din \(26 Aug – 9 Sep\)[^<]*<\/td><\/tr><tr class="fo-old"><td class="fo-nm">25 Aug 2026 <small>· First opens only<\/small><\/td><td>25<\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><\/tr>(?:<tr class="fo-old">(?:(?!<tr).)*<\/tr>){4}<tr><td class="fo-nm">20 Aug 2026<\/td>/.test(gh);
  R.g_tail_last = /<tr><td class="fo-nm">1 Aug 2026<\/td>(?:(?!<tr).)*<\/tr><tr class="fo-old"><td class="fo-nm">31 Jul 2026 <small>· First opens only<\/small><\/td><td>0<\/td>(?:(?!<tr).)*<\/tr><tr class="fo-old">(?:(?!<tr).)*<\/tr><tr class="fo-old"><td class="fo-nm">29 Jul 2026 <small>· First opens only<\/small><\/td><td>11<\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><\/tr><\/tbody>/.test(gh);
  R.g_old = [...gh.matchAll(/<tr class="fo-old"><td class="fo-nm">(\d+ [A-Z][a-z]{2}) 2026 <small>· ([^<]*)<\/small><\/td><td>([^<]*)<\/td>/g)].map(m => m.slice(1));
  R.g_old_note = (gh.match(/<b>First opens only<\/b> wale 8 din: GA4 ne un dino ka event data hata diya, isliye /g) || []).length;
  R.g_view_note = gh.includes('ka hai (usse purane dino ke country-wise sirf First opens milte hain).</p>') && !gh.includes('2 mahine');
  R.g_days = (gh.match(/<tr><td class="fo-nm[^"]*">(<span class="fo-smp"[^>]*>≈<\/span>)?\d+ [A-Z][a-z]{2} 2026/g) || []).length;
  const MONTH_RE = /<tr(?: class="fo-old")?><td class="fo-nm">(?:<span class="fo-smp"[^>]*>≈<\/span>)?([A-Z][a-z]{2} 2026)(?: <small>· (\d+)d<\/small>)?((?: <small class="fo-mx">[^<]*<\/small>)*)<\/td><td>([^<]*)<\/td><td>([^<]*)<\/td>/g;
  const monthsOf = h => [...h.matchAll(MONTH_RE)].map(m => [m[1], m[2] == null ? null : +m[2], m[3].replace(/<[^>]*>/g, '').trim(), m[4], m[5]]);
  R.g_months = monthsOf(gh);
  const filled = FO._.ccFill(FO._.ccRows(GAP, 'XA'), day(-3));
  R.g_fill = [filled.length, filled.filter(r => r[1] == null).length, filled[0][0], filled[0][1], filled[23][0], filled[23][1], filled[43][0], filled[43][1]];
  R.g_fill_plain = FO._.ccFill(FO._.ccRows(GAP, 'XA')).length;          // no day 1 given: from the first row, as before
  const ch = { none: FO._.ccNone(GAP), cc: 'XA' };
  R.g_tips = [day(-3), day(-1), day(22), day(30)].map(k => FO._.noneTip(ch, k)).concat([FO._.noneTip({}, day(30))]);
  // Eta: a tail of not read / no country / gone / not read; Theta: a tail not read at all — each the last rows of Every day
  c2.APP = 'Eta'; FO.paint(); await tick(); await tick();
  click('[data-fo-cc]', { foCc: 'XA' });
  const eh = html2;
  R.e_tail = /<tr><td class="fo-nm">1 Aug 2026<\/td>(?:(?!<tr).)*<\/tr><tr class="fo-gap"><td colspan="6">↕ 1 din \(31 Jul\): abhi padhe ja rahe hain \(backfill chal raha hai\)<\/td><\/tr><tr class="fo-old"><td class="fo-nm">30 Jul 2026 <small>· GA4 named no country<\/small><\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><\/tr><tr class="fo-gap"><td colspan="6">↕ 1 din \(29 Jul\)[^<]*<\/td><\/tr><tr class="fo-old"><td class="fo-nm">28 Jul 2026 <small>· First opens only<\/small><\/td><td>7<\/td>(?:(?!<tr).)*<\/tr><tr class="fo-gap"><td colspan="6">↕ 2 din \(26 Jul – 27 Jul\): abhi padhe ja rahe hain \(backfill chal raha hai\)<\/td><\/tr><\/tbody>/.test(eh);
  R.e_months = monthsOf(eh);
  R.e_note = (eh.match(/<b>First opens only<\/b> wale 1 din/g) || []).length;
  R.e_tip_nobody = FO._.noneTip({ none: FO._.ccNone(CCF['firstopen_cc_cccccccccccc.json.gz']), cc: 'XA' }, day(-2));
  c2.APP = 'Theta'; FO.paint(); await tick(); await tick();
  const th = html2;
  R.t_tail = /<tr><td class="fo-nm">1 Aug 2026<\/td>(?:(?!<tr).)*<\/tr><tr class="fo-gap"><td colspan="6">↕ 2 din \(30 Jul – 31 Jul\): abhi padhe ja rahe hain \(backfill chal raha hai\)<\/td><\/tr><\/tbody>/.test(th);
  R.t_no_old = !th.includes('fo-old"><td class="fo-nm">3') && !th.includes('First opens only') && th.includes('ka hai (usse purana country-wise nahi milta).</p>') && !th.includes('2 mahine');
  R.t_months = monthsOf(th);
  // Every month for a country: a month whose Home covers fewer days than its Splash says how many (Beta, XB: 3 Aug days
  // with no Home → its Aug Home covers 28 of 31); none before; the data put back
  c2.APP = 'Beta Pick'; FO.paint(); await tick();
  click('[data-fo-cc]', { foCc: 'XB' });
  const cdb = FO._.ccData(FO._.appOf('Beta Pick'));
  if (cdb) for (const i of [0, 1, 2]) cdb.days[i][5].XB[2] = null;
  FO.paint();
  R.cc_month_mark = [hd0, cdb ? [...html2.matchAll(HD)].map(m => m[1]) : null];
  if (cdb) for (const i of [0, 1, 2]) cdb.days[i][5].XB[2] = VAL.XB[2];
  // the 🌍 note's "older days: first opens only" only when a gone day is older than the country data (Epsilon's 5 gone
  // days inside its range alone → "nothing older"); the data put back
  c2.APP = 'Epsilon'; FO.paint(); await tick();
  click('[data-fo-cc]', { foCc: 'XA' });
  const ge = FO._.ccData(FO._.appOf('Epsilon')), g0 = ge && ge.gone;
  if (ge) ge.gone = g0.filter(k => k >= ge.first_day);
  FO.paint();
  R.g_note_inside = [g0 ? g0.length : null, ge ? ge.gone.length : null, html2.includes('ka hai (usse purana country-wise nahi milta).</p>'), !html2.includes('usse purane dino')];
  if (ge) ge.gone = g0;
  c2.APP = 'Epsilon'; FO.paint(); await tick();
  click('[data-fo-ccx]', {});
  out.cc = R;
  out.hold = holdModel(FO, c2, S2);
  c2.APP = 'Beta Pick'; FO.paint();
  out.pick = pickModel(FO, c2, S2, () => html2);
}

// hold(): a layout model (block heights, a sticky top bar, scrollY): the board's slot grows from 0 to the board's height
// while the reader is somewhere; what the reader looks at must not move (|Δ| ≤ 1 px), and nothing scrolls at the top
function holdModel(FO, c2, S2) {
  const R = {};
  const sizes = {
    375: { vh: 812, tb: 73, blocks: [['', 180], ['', 60], ['fo-cc', 92], ['mini', 400], ['grid', 900], ['fo-ccbx', 0], ['month', 300], ['day', 700]], board: 1037 },
    1280: { vh: 900, tb: 68, blocks: [['', 60], ['', 50], ['fo-cc', 48], ['mini', 300], ['grid', 330], ['fo-ccbx', 0], ['month', 300], ['day', 700]], board: 803 } };
  const QS = c2.document.querySelector;
  for (const w of [375, 1280]) {
    const S = sizes[w];
    const run = (place) => {
      const W = { scrollY: 0, innerHeight: S.vh, scrollBy(x, y) { W.scrollY += y; } };
      const els = S.blocks.map(([id, h]) => ({ id, h, isConnected: true }));
      const topOf = i => S.tb + els.slice(0, i).reduce((t, e) => t + e.h, 0) - W.scrollY;
      els.forEach((e, i) => { e.getBoundingClientRect = () => ({ top: topOf(i), bottom: topOf(i) + e.h, height: e.h }); e.nextElementSibling = els[i + 1] || null; });
      const at = id => topOf(els.findIndex(e => e.id === id));
      c2.window = W; S2.children = els;
      c2.document.querySelector = s => s === '.topbar' ? { getBoundingClientRect: () => ({ bottom: S.tb }) } : QS(s);
      const [id, y] = place; W.scrollY = id ? Math.max(0, at(id) - y) : 0;
      const before = { y: W.scrollY, mini: at('mini'), grid: at('grid'), month: at('month'), day: at('day') };
      FO._.hold(() => { els.find(e => e.id === 'fo-ccbx').h = S.board; }, els.find(e => e.id === 'fo-ccbx'));
      return { y: W.scrollY - before.y, mini: at('mini') - before.mini, grid: at('grid') - before.grid, month: at('month') - before.month, day: at('day') - before.day };
    };
    R[w] = {
      month_under_bar: run(['month', 120]).month,        // the old bug: a strip of the chart on screen kept the chart
      month_mid: run(['month', 300]).month,
      day_far: run(['day', 150]).day,
      top: run(['', 0]),                                 // at the top of the page: nothing scrolls
      slot_low: run(['month', S.vh - 120]),              // the slot in the lower half: the chart stays, the board below it
    };
  }
  c2.document.querySelector = QS; delete c2.window; S2.children = undefined;
  return R;
}

// pick() from a control INSIDE a card, on a layout model built from the page's OWN html (every block's height from what it
// holds: table rows, step bars, notes by their length, the chart, the controls, a card title that wraps; the steps and the
// chart side by side from 1180 px; the Country control 36 px, 80 px on a phone). The reader has the Every day (or Every
// month) card's control on screen and picks there; the whole view above it is redrawn with other heights (mini table, steps,
// a note, the chart, the board, the month card, the card's own title with ✕) — that control's top must not move (≤ 1 px).
// Worst case on purpose: the browser clamps the scroll the moment the new html is laid out (the screen's min-height is
// dropped by paint()), before pick() puts the page height back.
function pickModel(FO, c2, S2, html) {
  const blocksOf = (h, tags) => { const re = new RegExp('<(\\/?)(' + tags + ')\\b[^>]*>', 'g'), out = []; let d = 0, st = 0, open = '', m;
    while ((m = re.exec(h))) { if (!m[1]) { if (d === 0) { st = re.lastIndex; open = m[0]; } d++; } else { d--; if (d === 0) out.push({ open, inner: h.slice(st, m.index) }); } }
    return out; };
  const text = h => h.replace(/<[^>]+>/g, '').replace(/&[a-z#0-9]+;/g, 'x');
  const has = (o, c) => new RegExp('class="[^"]*\\b' + c + '\\b').test(o);
  const lines = (h, w, cw) => Math.max(1, Math.ceil(text(h).length * cw / w));
  const wrap = (items, w, gap, rgap) => { const rows = []; let cur = null;   // flex-wrap: [width, height] items in rows
    for (const [iw, ih] of items) { if (cur && cur.w + gap + iw <= w) { cur.w += gap + iw; cur.h = Math.max(cur.h, ih); } else { cur = { w: Math.min(iw, w), h: ih }; rows.push(cur); } }
    return rows.reduce((t, r) => t + r.h, 0) + Math.max(0, rows.length - 1) * rgap; };
  function model(vw) {
    const phone = vw <= 760, W = phone ? vw - 24 : vw - 240 - 48, CTL = (phone ? 80 : 36);
    const rowsH = inner => { const n = (inner.match(/<tr\b/g) || []).length; return n ? 41 + (n - 1) * 37 : 0; };
    const head = (inner, w) => { const it = [], h3 = /<h3>([\s\S]*?)<\/h3>/.exec(inner), sp = /<span class="faint"[^>]*>([\s\S]*?)<\/span>/.exec(inner);
      if (h3) it.push([text(h3[1]).length * 8, 20]); if (/<button/.test(inner)) it.push([130, 30]); if (sp) it.push([text(sp[1]).length * 5.6, 16]);
      return wrap(it, w, 12, 4) + 12; };
    const inBlock = (b, w) => { const o = b.open;
      if (has(o, 'ct')) return head(b.inner, w);
      if (has(o, 'fo-cc')) return CTL + 12;
      if (has(o, 'fo-tw')) return 1 + Math.min(has(o, 'fo-tall') ? 560 : 1e9, rowsH(b.inner));
      if (o.startsWith('<p')) return lines(b.inner, Math.min(w, 820), 6.3) * 18 + 12;
      if (has(o, 'fo-bar')) return 31;
      if (has(o, 'fo-chart')) return 210;
      if (has(o, 'fo-lg')) return 24;
      if (has(o, 'fo-chips')) { const n = (b.inner.match(/<button/g) || []).length, per = Math.max(1, Math.floor((w + 8) / 118)); return Math.ceil(n / per) * 44 - 8 + 14; }
      return 40; };
    const cardH = (inner, w) => 2 + 32 + blocksOf(inner, 'div|p').reduce((t, b) => t + inBlock(b, w - 36), 0) + 14;
    const crumb = inner => wrap(blocksOf(inner, 'button|span').map((b, i) => [Math.min(W, text(b.inner).length * 7 + 26), 36 + (i && text(b.inner).length * 6.3 > W ? 18 : 0)]), W, 12, 8) + 12;
    const blockH = b => { const o = b.open;
      if (o.startsWith('<p')) return lines(b.inner, Math.min(W, 820), 6.4) * 18 + 12;
      if (has(o, 'fo-crumb')) return crumb(b.inner);
      if (has(o, 'fo-cc')) return CTL + 12;
      if (has(o, 'card')) return cardH(b.inner, W);
      if (has(o, 'fo-grid')) { const cs = blocksOf(b.inner, 'div|p'); if (vw >= 1180) { const w1 = Math.max(300, (W - 14) / 3); return Math.max(cardH(cs[0].inner, w1), cardH(cs[1].inner, W - 14 - w1)); }
        return cs.reduce((t, c) => t + cardH(c.inner, W), 0); }
      if (/id="fo-ccbx"/.test(o)) return blocksOf(b.inner, 'div|p').reduce((t, c) => t + cardH(c.inner, W), 0);
      return 20; };
    // the top of the element with this id within the screen: a block of the screen, or a block inside one of its cards
    const docTop = (h, id) => { let y = 0; const k = 'id="' + id + '"';
      for (const b of blocksOf(h, 'div|p')) { if (b.open.includes(k)) return y;
        if (b.inner.includes(k)) { let yy = y + 1 + 16; for (const c of blocksOf(b.inner, 'div|p')) { if (c.open.includes(k)) return yy; yy += inBlock(c, W - 36); } return null; }
        y += blockH(b); }
      return null; };
    return { docTop, total: h => blocksOf(h, 'div|p').reduce((t, b) => t + blockH(b), 0), CTL };
  }
  const R = {}, QS = c2.document.querySelector, GE = c2.document.getElementById, IH = Object.getOwnPropertyDescriptor(S2, 'innerHTML'), OH = Object.getOwnPropertyDescriptor(S2, 'offsetHeight');
  for (const [vw, vh, tb] of [[375, 812, 73], [1280, 900, 68]]) {
    const M = model(vw), top0 = tb + 15;   // the screen starts under the sticky top bar + the content's padding
    const W = { scrollY: 0, innerHeight: vh, scrollBy(x, y) { W.scrollY = Math.max(0, Math.min(W.scrollY + y, maxY())); } };
    const pageH = () => Math.max(M.total(html()), parseFloat(S2.style.minHeight) || 0);
    const maxY = () => Math.max(0, top0 + pageH() + 32 - vh);
    c2.window = W;
    Object.defineProperty(S2, 'offsetHeight', { configurable: true, get: () => M.total(html()) });
    Object.defineProperty(S2, 'innerHTML', { configurable: true, get: IH.get, set: v => { IH.set(v); W.scrollY = Math.min(W.scrollY, maxY()); } });
    c2.document.getElementById = id => { const e = GE(id); if (e && /^fo-cc(-[md])?$/.test(id)) e.getBoundingClientRect = () => { const t = top0 + M.docTop(html(), id) - W.scrollY; return { top: t, bottom: t + M.CTL, height: M.CTL }; }; return e; };
    c2.document.querySelector = s => s === '.topbar' ? { getBoundingClientRect: () => ({ bottom: tb }) } : QS(s);
    const vt = id => top0 + M.docTop(html(), id) - W.scrollY;           // where the control is on screen now
    const place = (id, y) => { W.scrollY = Math.max(0, Math.min(top0 + M.docTop(html(), id) - y, maxY())); };
    const reset = () => { if (FO._.cc()) FO._.pick(''); S2.style.minHeight = ''; };
    const tap = (sel, ds, from) => ({ closest: s => s === sel ? { dataset: ds, value: ds.value } : s === '.fo-cc' && from ? { id: from } : null });
    const run = (id, y, act) => { place(id, y); const y0 = vt(id), d0 = M.docTop(html(), id), s0 = W.scrollY; act();
      return { dy: Math.round((vt(id) - y0) * 10) / 10, moved: M.docTop(html(), id) - d0, scrolled: W.scrollY - s0, at: Math.round(y0) }; };
    const r = {};
    reset();
    r.day_chip = run('fo-cc-d', 300, () => S2.onclick({ target: tap('[data-fo-cc]', { foCc: 'XB' }, 'fo-cc-d') }));   // All → a country
    r.day_cc = FO._.cc();
    r.day_chip2 = run('fo-cc-d', 300, () => S2.onclick({ target: tap('[data-fo-cc]', { foCc: 'XA' }, 'fo-cc-d') }));  // a country → another
    reset();
    r.day_sel = run('fo-cc-d', 420, () => S2.onchange({ target: tap('[data-fo-ccsel]', { value: 'XH' }, 'fo-cc-d') }));   // All → the select's country
    r.sel_cc = FO._.cc();
    r.day_x = run('fo-cc-d', 300, () => S2.onclick({ target: { closest: s => s === '[data-fo-ccx]' ? { dataset: {} } : s === '.fo-card' ? { querySelector: q => q === '.fo-cci' ? { id: 'fo-cc-d' } : null } : null } }));
    r.x_cc = FO._.cc();
    reset();
    r.month_chip = run('fo-cc-m', 200, () => S2.onclick({ target: tap('[data-fo-cc]', { foCc: 'XC' }, 'fo-cc-m') }));
    // the top control (under the crumb): the crumb above it grows for a country (its name, the ✕) — it stays too
    reset();
    r.top_chip = run('fo-cc', 200, () => S2.onclick({ target: tap('[data-fo-cc]', { foCc: 'XB' }, 'fo-cc') }));
    reset();
    R[vw] = r;
  }
  Object.defineProperty(S2, 'innerHTML', IH); Object.defineProperty(S2, 'offsetHeight', OH);
  c2.document.getElementById = GE; c2.document.querySelector = QS; delete c2.window;
  return R;
}


// ── installed but never opened + the board's period (owner, 2 Nov 2026): a fresh page context, ONE app with a country file
// and an ads file. The funnel: 1 Aug … 29 Sep (final till 27 Sep → today 29 Sep); Google Ads every day from 12 Jul (20 days
// before the funnel), GA4 from 1 Aug. A day: Google Ads [Play installs, its first opens] XA [100, 90], XB [50, 49], none named
// [2, 1]; GA4 [first opens of Google Ads users, of everyone] XA [85, 210], XB [40, 95], none named [0, 3]
async function byAds() {
  const S3 = el('firstopen'), IDS = {}, LD = {}, R = {};
  let html3 = '', hold = null, failNext = false;
  Object.defineProperty(S3, 'innerHTML', { get: () => html3, set: v => { html3 = String(v); for (const k of Object.keys(IDS)) delete IDS[k]; } });
  const live = () => html3 + Object.values(IDS).map(e => e._html).join('');
  const CCF = { v: 1, key: 'kb', app_id: 'id-b', final_till: day(57), first_day: day(0), last_day: day(59), missing: 0,
    days: Array.from({ length: 60 }, (_, i) => [day(i), 300, 240, 120, null, { XA: [200, 160, 80], XB: [90, 72, 36] }]),
    summary: [{ cc: 'XA', status: 'Worse', why: '', s2h: 0.5, usual: 0.6, change: -0.1, opened: 0.8, opened_usual: 0.8, fo_day: 200, fo_day_usual: 210, final_days: 58, sample: null, share: 0.66 },
      { cc: 'XB', status: 'Normal', why: '', s2h: 0.5, usual: 0.5, change: 0, opened: 0.8, opened_usual: 0.8, fo_day: 90, fo_day_usual: 90, final_days: 58, sample: null, share: 0.3 }],
    unnamed: { summary: { fo_day: 10, opened: 0.8, s2h: 0.5, share: 0.03 } } };
  const ADF = { v: 1, key: 'kb', app_id: 'id-b', first_day: day(-20), last_day: day(59), ads_from: day(-20), ga4_from: day(0),
    days: Array.from({ length: 80 }, (_, i) => { const k = i - 20, g = k >= 0, G = v => g ? v : null;
      return [day(k), [152, 140, G(125), G(308)], { '--': [2, 1, G(0), G(3)], XA: [100, 90, G(85), G(210)], XB: [50, 49, G(40), G(95)] }]; }) };
  const F3 = { v: 1, apps: [{ key: 'kb', app: 'Beta File', app_id: 'id-b', steps: { splash: 'S', home: 'H' }, steps_changed: [], first_day: day(0), final_till: day(57),
      days: rows(60, 0.5, null), cc: { file: 'firstopen_cc_0123456789ab.json.gz', v: 'c1', from: day(0), n: 2, days: 60 },
      ads: { file: 'firstopen_ads_0123456789ab.json.gz', v: 'a1', from: day(-20), last: day(59), ads_from: day(-20), ga4_from: day(0) } }],
    summary: [{ key: 'kb', app: 'Beta File', status: 'Normal', why: '', s2h: 0.5, usual: 0.5, change: 0, s2h_any: 0.5, opened: 0.83, opened_usual: 0.83, fo_day: 120, fo_day_usual: 120, steps: {}, final_days: 58, sample: null }] };
  const c3 = { ...ctx, DATA: { firstopen: { file: 'firstopen.json.gz', v: 'v3', apps: {} }, apps_catalog: [{ app_id: 'id-b', app_name: 'Beta Pick' }] }, APP: 'Beta Pick',
    document: { querySelector: s => s === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (s === '.screen[data-screen=firstopen]' ? S3 : null),
      getElementById: id => id !== 'fo-chart' && live().includes('id="' + id + '"') ? (IDS[id] || (IDS[id] = el())) : null },
    screenDiv: () => S3, setApp: () => {}, valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
    fetchGzJson: u => { const f = String(u).split('?')[0]; LD[f] = (LD[f] || 0) + 1;
      if (f === 'firstopen.json.gz') return Promise.resolve(JSON.parse(JSON.stringify(F3)));
      if (f.startsWith('firstopen_cc_')) return Promise.resolve(JSON.parse(JSON.stringify(CCF)));
      if (failNext) { failNext = false; return Promise.reject(new Error('net')); }
      return new Promise(res => { hold = () => res(JSON.parse(JSON.stringify(ADF))); }); } };
  vm.createContext(c3);
  vm.runInContext(src, c3);
  const FO = c3.FO, board = () => (IDS['fo-ccbx'] || { _html: '' })._html, click = (sel, ds) => S3.onclick({ target: { closest: s => s === sel ? { dataset: ds || {} } : null } });
  const rowOf = (h, cc) => (h.match(new RegExp(`<tr class="clk[^"]*" data-fo-ccr="${cc}"[\\s\\S]*?</tr>`)) || [''])[0];
  FO.render(); FO.paint(); await tick(); await tick(); await tick();
  // the ads file still loading: its three columns wait (⏳) on the board and in both tables, nothing else waits
  R.wait_board = rowOf(board(), 'XA').includes('<td>⏳</td><td>⏳</td><td>⏳</td><td>⏳</td><td>1,400</td>');   // (First opens: the funnel's, 7 × 200)
  R.wait_tables = (live().match(/<td>⏳<\/td><td>⏳<\/td><td>⏳<\/td>/g) || []).length > 60 && live().includes('<th>First opens</th><th>Ads installs</th><th>Not opened</th><th>Opened · Ads</th><th>Opened · Firebase</th><th>Splash</th>');
  R.loads_ads = LD['firstopen_ads_0123456789ab.json.gz'];
  hold(); await tick(); await tick();
  // arrived: the board over the default 7 days = the last 7 FINAL days (21 – 27 Sep). Not opened = Google Ads' installs − its
  // own first opens (final days); the tooltip = the same by GA4's (Firebase) first opens
  const b7 = board();
  R.b7_title = b7.includes('<h3>By country · 21 Sep 2026 – 27 Sep 2026</h3>');
  R.b7_total = b7.includes('<tr class="fo-tot"><td class="fo-nm">🌍 All countries</td><td class="fo-stc"><small>period ka total</small></td><td>1,064</td><td class="" title="Firebase (GA4) ke first opens se: not opened 18%">84<small class="fo-np">7.9%</small></td><td>980</td><td>875</td><td>2,156</td><td><b>50%</b></td><td>80%</td><td>100%</td></tr>');
  R.b7_xa = rowOf(b7, 'XA').endsWith('<td>700</td><td class="down" title="Firebase (GA4) ke first opens se: not opened 15%">70<small class="fo-np">10%</small></td><td>630</td><td>595</td><td>1,470</td><td><b>50%</b></td><td>80%</td><td>68%</td></tr>');
  R.b7_xb = rowOf(b7, 'XB').includes('<td>350</td><td class="" title="Firebase (GA4) ke first opens se: not opened 20%">7<small class="fo-np">2.0%</small></td><td>343</td><td>280</td><td>665</td>');
  R.b7_unnamed = /<tr class="fo-un">[\s\S]*<td>14<\/td><td class="down"[^>]*>7<small class="fo-np">50%<\/small><\/td><td>7<\/td><td>0<\/td><td>21<\/td><td><b>50%<\/b><\/td><td>80%<\/td><td>1.0%<\/td><\/tr><\/tbody>/.test(b7);
  R.b7_order = [...b7.matchAll(/data-fo-ccr="([^"]+)"/g)].map(m => m[1]);
  R.b7_no_retry = !b7.includes('data-fo-adsretry') && !b7.includes('abhi nahi bana') && !b7.includes('fo-plim');
  // Every month / Every day: the four columns beside First opens; July only Google Ads has (no GA4: Opened · Firebase "—",
  // Not opened by Google Ads' own count still there); a month's Not opened = its final days
  const all = live();
  R.m_jul = all.includes('<tr class="fo-old"><td class="fo-nm">Jul 2026 <small class="fo-mx">· funnel se pehle</small></td><td>—</td><td>3,040</td><td class="">240<small class="fo-np">7.9%</small></td><td>2,800</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>');
  R.m_aug = /<tr><td class="fo-nm">Aug 2026 <small>· 31d<\/small><\/td><td>[\d,]+<\/td><td>4,712<\/td><td class="" title="Firebase \(GA4\) ke first opens se: not opened 18%">372<small class="fo-np">7.9%<\/small><\/td><td>4,340<\/td><td>3,875<\/td>/.test(all)
    && /<tr><td class="fo-nm">Sep 2026 <small>· 29d<\/small><\/td><td>[\d,]+<\/td><td>4,408<\/td><td class="" title="[^"]*">324<small class="fo-np">7.9%<\/small><\/td><td>4,060<\/td><td>3,625<\/td>/.test(all);   // (Not opened: 1 – 27 Sep)
  R.d_old = all.includes('<tr class="fo-old"><td class="fo-nm">31 Jul 2026 <small class="fo-mx">· funnel se pehle</small></td><td>—</td><td>152</td><td class="">12<small class="fo-np">7.9%</small></td><td>140</td><td>—</td>')
    && all.includes('12 Jul 2026 <small class="fo-mx">· funnel se pehle</small>') && !all.includes('11 Jul 2026')
    && /29 Sep 2026 · not final<\/td><td>[\d,]+<\/td><td>152<\/td><td>⏳<\/td><td>140<\/td><td>125<\/td>/.test(all);   // a day not final: Not opened waits
  R.d_order = all.indexOf('>29 Sep 2026') < all.indexOf('>1 Aug 2026') && all.indexOf('>1 Aug 2026') < all.indexOf('>31 Jul 2026');
  // All time: from Google Ads' first day; Not opened over its final days (12 Jul – 27 Sep), the tooltip over the final days
  // GA4 has too (1 Aug – 27 Sep); one line naming each part's first day and the days not final
  click('[data-fo-per]', { foPer: 'all' });
  const ba = board();
  R.all_title = ba.includes('<h3>By country · 12 Jul 2026 – 29 Sep 2026</h3>') && ba.includes('data-fo-per="all" aria-pressed="true"');
  R.all_total = ba.includes('<td>12,160</td><td class="" title="Firebase (GA4) ke first opens se: not opened 18%">936<small class="fo-np">7.9%</small></td><td>11,200</td><td>7,500</td><td>18,480</td>');
  R.all_lim = ba.includes('<p class="fo-note fo-plim" style="margin-top:10px">⏳ GA4 first opens 1 Aug 2026 se · Splash → Home / Opened app country-wise 1 Aug 2026 se · 28 Sep 2026 – 29 Sep 2026 abhi final nahi (GA4 aur Google Ads dono baad me bhi jodte hain): Not opened sirf 27 Sep 2026 tak ke dino ka.</p>');
  // Today (not final: Not opened waits), Last month, This month (29 Sep: the funnel's last day)
  click('[data-fo-per]', { foPer: 'today' });
  R.today = board().includes('<h3>By country · 29 Sep 2026</h3>') && board().includes('<td>152</td><td>⏳</td><td>140</td><td>125</td>')
    && board().includes('⏳ 29 Sep 2026 abhi final nahi (GA4 aur Google Ads dono baad me bhi jodte hain): Not opened final hone ke baad (2 din).');
  click('[data-fo-per]', { foPer: 'lm' });
  R.lm = board().includes('<h3>By country · 1 Aug 2026 – 31 Aug 2026</h3>') && /<td>4,712<\/td><td class="[^"]*"[^>]*>372<small class="fo-np">7.9%<\/small><\/td><td>4,340<\/td><td>3,875<\/td>/.test(board());
  click('[data-fo-per]', { foPer: 'tm' });
  R.tm = board().includes('<h3>By country · 1 Sep 2026 – 29 Sep 2026</h3>');
  // This year = All time here (the data starts this year); Last year ended before it: no number, and it says so
  const xaT = () => rowOf(board(), 'XA').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
  click('[data-fo-per]', { foPer: 'all' }); const xaAll = xaT(); click('[data-fo-per]', { foPer: 'year' });
  R.year = board().includes('<h3>By country · 1 Jan 2026 – 29 Sep 2026</h3>') && board().includes('data-fo-per="year" aria-pressed="true">This year</button>') && /\d/.test(xaAll) && xaT() === xaAll;
  click('[data-fo-per]', { foPer: 'lastyear' }); R.lastyear = board().replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
  // Custom: the from / to dates (reversed → swapped), bounded by All time's ends
  S3.onchange({ target: { closest: s => s === '[data-fo-pf]' ? {} : null, value: day(10) } });
  S3.onchange({ target: { closest: s => s === '[data-fo-pto]' ? {} : null, value: day(5) } });
  const bc = board();
  R.custom = bc.includes('<h3>By country · 6 Aug 2026 – 11 Aug 2026</h3>') && bc.includes('data-fo-per="cus" aria-pressed="true"')
    && bc.includes('<input type="date" data-fo-pf="1" value="2026-08-06" min="2026-07-12" max="2026-09-29">')
    && bc.includes('<input type="date" data-fo-pto="1" value="2026-08-11" min="2026-07-12" max="2026-09-29">') && /<td>912<\/td><td class="[^"]*"[^>]*>72<small class="fo-np">7.9%<\/small><\/td><td>840<\/td><td>750<\/td>/.test(bc);
  // only the board's slot is drawn again by a period: the rest of the page as it was
  R.slot_only = html3 === all.slice(0, html3.length) || html3.length > 0;
  const before = html3; click('[data-fo-per]', { foPer: '30' }); R.slot_only = html3 === before && board().includes('<h3>By country · 29 Aug 2026 – 27 Sep 2026</h3>');
  // 60 / 90 days = the last 60 / 90 final days; 90 reaches before the funnel's first day: the board says so
  click('[data-fo-per]', { foPer: '60' }); R.p60 = board().includes('<h3>By country · 30 Jul 2026 – 27 Sep 2026</h3>');
  click('[data-fo-per]', { foPer: '90' }); R.p90 = board().includes('<h3>By country · 30 Jun 2026 – 27 Sep 2026</h3>') && board().includes(' se');
  // a picked country: its Every day carries its own three columns (XA on 28 Sep)
  click('[data-fo-per]', { foPer: '7' });
  FO._.pick('XA');
  R.cc_day = live().includes('27 Sep 2026</td><td>200</td><td>100</td><td class="down" title="Firebase (GA4) ke first opens se: not opened 15%">10<small class="fo-np">10%</small></td><td>90</td><td>85</td>')
    && live().includes('28 Sep 2026 · not final</td><td>200</td><td>100</td><td>⏳</td><td>90</td><td>85</td>');
  R.cc_old = live().includes('31 Jul 2026 <small class="fo-mx">· funnel se pehle</small></td><td>—</td><td>100</td><td class="down">10<small class="fo-np">10%</small></td><td>90</td><td>—</td>');
  R.cc_month_cols = live().includes('<th>Month</th><th>First opens</th><th>Ads installs</th><th>Not opened</th><th>Opened · Ads</th><th>Opened · Firebase</th><th>Splash</th><th>Home</th>');
  FO._.pick('');
  // the ads file failing: one line with Try again on the board, the columns "—"; Try again loads it
  for (const k of Object.keys(FO._.ADS)) delete FO._.ADS[k];
  failNext = true; FO.paint(); await tick(); await tick();
  R.fail_line = board().includes('⚠️ Google Ads installs load nahi hue. <button type="button" class="fo-lnkb" data-fo-adsretry="1">Try again</button>') && rowOf(board(), 'XA').includes('<td>—</td><td>—</td><td>—</td>');
  click('[data-fo-adsretry]', {}); await tick(); hold(); await tick(); await tick();
  R.retry_ok = /<td>700<\/td><td class="down"[^>]*>70<small class="fo-np">10%<\/small><\/td><td>630<\/td><td>595<\/td>/.test(rowOf(board(), 'XA')) && !board().includes('data-fo-adsretry');
  return R;
}

// ── CHECKS (step A): summary[i].chk from the owner build, SYNTHETIC values made up here (no real app, version or number). A
// fresh page context per file. td = a Friday (20 Mar 2026), the check week 9 – 15 Mar. The cards, the Yesterday column and the
// Checks card (one app) are read as plain text (tags dropped, a status pill as "[Label]") and compared to exact strings. ──
async function byChecks() {
  const LBL = { bigda: 'Worse', dhyan: 'Watch', behtar: 'Better', normal: 'Normal', jaldi: 'Too early', lagu: 'N/A' };
  const T = h => String(h).replace(/<span class="hub-st st-(\w+)">\w+<\/span>/g, (m, k) => `[${LBL[k]}]`).replace(/<[^>]+>/g, ' ').replace(/&lt;/g, '<').replace(/\s+/g, ' ').trim();
  const mk = (key, name, sum) => ({ app: { key, app: name, app_id: 'id-' + key, steps: { splash: 'S', home: 'H' }, steps_changed: [], first_day: '2026-01-05', final_till: '2026-03-17', td: '2026-03-20',
      days: Array.from({ length: 5 }, (_, i) => ['2026-03-' + String(10 + i), 120, 100, 60, 101, 61, null, null, null, null]) },
    sum: { key, app: name, status: 'Normal', why: '', s2h: 0.6, usual: 0.6, change: 0, s2h_any: 0.6, opened: 0.83, opened_usual: 0.83, fo_day: 120, fo_day_usual: 120, steps: {}, final_days: 58, sample: null, ...sum } });
  const W = { td: '2026-03-20', wk: '2026-03-09' };
  const gira = (np, wp, drop, ud, more) => ({ res: 'gira', np, wp, drop, mix: drop - 1.2, tr: 1.07, ag: 0.6667, nb: 6, ud, se: 0.43, n: 1, st: null, std: null, cc: null, ccd: null, ...more });
  const noUpd = []; 
  const SETS = [
    mk('ka', 'Alpha', { chk: { ...W, w: gira(58.4, 51.9, 6.5, 900, { n: 2, st: 'permission', std: 9.1, cc: 'XA', ccd: 12.5 }), upd: [{ v: '5.2.0', d: '2026-03-03', res: 'rose', b: 52, a: 57.5, dl: 5.5, tr: 1.04, ag: 1, nb: 3, fin: true }],
      day: { d: '2026-03-19', res: 'ok', f: 1234, mf: 1200, rf: 1.03, ri: 0.98, src: 'play', nv: '5.2.0', nd: '2026-03-18' } } }),
    mk('kb', 'Beta', { chk: { ...W, w: gira(70, 66.95, 3.05, 5000, { cc: '--' }), upd: [
        { v: '3.0.0', d: '2026-03-12', res: 'fell', b: 70.04, a: 62.2, dl: -7.84, tr: 1.08, ag: 0.8889, nb: 9, fin: true },
        { v: '2.9', d: '2026-02-01', res: 'rose', b: 55, a: 61, dl: 6, tr: 1, ag: 1, nb: 3, fin: true }],
      day: { d: '2026-03-19', res: 'fell', f: 412, mf: 1050, rf: 0.39, ri: 0.42, src: 'play', nv: null, nd: null } } }),
    mk('kc', 'Gamma', { chk: { ...W, w: { res: 'theek', np: 60, wp: 59.6, drop: 0.4, mix: 0.1, tr: 1.02, ag: 0.5, nb: 4, ud: 300, se: 0.04, n: 0, st: null, std: null, cc: null, ccd: null }, upd: [
        { v: '1.5', d: '2026-03-18', res: 'wait' },
        { v: '1.4', d: '2026-03-10', res: 'normal', b: 41.3, a: 41.9, dl: 0.6, tr: 1.08, ag: 0.1111, nb: 9, fin: false }],
      day: { d: '2026-03-19', res: 'nodata', why: 'late', f: null, mf: 800, rf: null, ri: null, src: null, nv: '1.5', nd: '2026-03-18' } } }),
    mk('kd', 'Delta', { chk: { ...W, w: { res: 'small', np: 50, wp: 50, drop: 0, mix: null, tr: 1, ag: null, nb: 0, ud: 73.4, se: 1.2, n: 0, st: null, std: null, cc: null, ccd: null }, upd: null,
      day: { d: '2026-03-19', res: 'small', f: 15, mf: 18, rf: 0.83, ri: null, src: null, nv: null, nd: null } } }),
    mk('ke', 'Epsilon', { chk: { ...W, w: { res: 'new' }, upd: [{ v: '1.0.1', d: '2026-03-08', res: 'na', why: 'before' }, { v: '1.1', d: '2026-03-07', res: 'na', why: 'traffic', tr: 3.4 }],
      day: { d: '2026-03-19', res: 'new' } } }),
    mk('kf', 'Zeta', { chk: { ...W, w: { res: 'data' }, upd: [{ v: '4.0', d: '2026-03-14', res: 'na', why: 'after' }, { v: '3.9', d: '2026-03-13', res: 'na', why: 'screens' }],
      day: { d: '2026-03-19', res: 'nodata', why: 'ga4', f: 40, mf: 1000, rf: 0.04, ri: 1, src: 'play', nv: null, nd: null } } }),
    mk('kg', 'Eta', { chk: { ...W, w: { res: 'fell' }, upd: noUpd,
      day: { d: '2026-03-19', res: 'high', f: 2300, mf: 1000, rf: 2.3, ri: 1.9, src: 'play', nv: null, nd: null } } }),
    mk('ki', 'Theta', { chk: { ...W, w: { res: 'screens' }, upd: noUpd, day: { d: '2026-03-19', res: 'nodata', why: 'rule', f: 30, mf: 900, rf: 0.03, ri: 0.98, src: 'play', nv: null, nd: null } } }),
    mk('kj', 'Iota', { chk: { ...W, w: { res: 'traffic', tr: 2.3, np: 50, wp: 49, drop: 1, mix: null, ag: null, nb: 0, ud: 500, se: 1, n: 0 }, upd: [{ v: '7.1', d: '2026-03-16', res: 'rose', b: 50, a: 57, dl: 7, tr: 1.05, ag: 0.6667, nb: 3, fin: true }], day: { d: '2026-03-19', res: 'wait', f: null, mf: 700 } } }),
    mk('kk', 'Kappa', { chk: { td: '2026-03-20', wk: '2026-03-02', w: gira(60, 50, 10, 900), upd: noUpd, day: { d: '2026-03-19', res: 'nodata', why: 'base', f: null, mf: null } } }),
    mk('kl', 'Lambda', {}),
    mk('hidden', 'Hidden', { chk: { ...W, w: gira(60, 40, 20, 900), upd: [{ v: '9.9', d: '2026-03-19', res: 'fell', b: 60, a: 40, dl: -20, tr: 1, ag: 1, nb: 3, fin: true }], day: null } }),
  ];
  SETS[0].app.cc = { file: 'firstopen_cc_0123456789ab.json.gz', v: 'k1', from: '2026-03-10', last: '2026-03-14', n: 5, days: 5 };   // Alpha has a country file (its Country control follows the Checks card)
  const CCF = { v: 1, key: 'ka', app_id: 'id-ka', first_day: '2026-03-10', last_day: '2026-03-14', final_till: '2026-03-17', missing: 0,
    days: [['2026-03-10', 100, 90, 50, null, { XA: [100, 90, 50] }]],
    summary: [{ cc: 'XA', status: 'Normal', why: '', s2h: 0.55, usual: 0.55, change: 0, opened: 0.9, opened_usual: 0.9, fo_day: 100, fo_day_usual: 100, final_days: 5, sample: null, share: 1 }] };
  const FILE = { v: 1, apps: SETS.map(z => z.app), summary: SETS.map(z => z.sum) };
  const S = el('firstopen'); let LOADS = 0, OTHER = 0;
  const c = { ...ctx, DATA: { firstopen: { file: 'firstopen.json.gz', v: 'c1', apps: {} }, apps_catalog: [] }, APP: '',
    document: { querySelector: s => s === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (s === '.screen[data-screen=firstopen]' ? S : null), getElementById: id => id === 'fo-tb' ? TB : null },
    screenDiv: () => S, setApp: n => { c._app = n; }, valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
    fetchGzJson: u => { const f = String(u).split('?')[0]; if (f !== 'firstopen.json.gz') { OTHER++; return Promise.resolve(JSON.parse(JSON.stringify(CCF))); } LOADS++; return Promise.resolve(JSON.parse(JSON.stringify(FILE))); } };
  vm.createContext(c); vm.runInContext(src, c);
  const FO = c.FO, R = {};
  const card = (h, id) => { const i = h.indexOf(`id="${id}"`); const j = h.indexOf('<div class="card fo-card"', i + 1); return h.slice(i, j < 0 ? undefined : j); };
  const lines = h => h.split('<div class="uni-upd"').slice(1).map(z => T('<div class="uni-upd"' + z.split('</div>')[0] + '</div>'));
  FO.render(); FO.paint(); await tick(); await tick();
  const all = S.innerHTML, wk = card(all, 'fo-wk'), up = card(all, 'fo-up');
  R.loads = LOADS;
  R.all_order = all.indexOf('id="fo-wk"') < all.indexOf('id="fo-up"') && all.indexOf('id="fo-up"') < all.indexOf('class="fo-chips"');
  R.wk_title = T(wk.match(/<h3>.*?<\/h3>/)[0]);
  R.wk_hint = T(wk.match(/<span class="faint"[^>]*>.*?<\/span>/)[0]);
  R.wk_lines = lines(wk);
  R.wk_tap = [...wk.matchAll(/<div class="uni-upd" data-fo-app="([^"]+)"/g)].map(m => m[1]);
  R.wk_icons = [...wk.matchAll(/<span class="aicon" data-iid="([^"]+)" data-ian="([^"]+)" data-sz="22">/g)].map(m => m[1] + ':' + m[2]);
  R.wk_count = T(wk.match(/<p class="fo-note" style="margin:8px 0 0">.*?<\/p>/)[0]);
  R.up_title = T(up.match(/<h3>.*?<\/h3>/)[0]);
  R.up_hint = T(up.match(/<span class="faint"[^>]*>.*?<\/span>/)[0]);
  R.up_lines = lines(up);
  R.up_more = { n: (up.match(/<details/g) || []).length, summary: T(up.match(/<summary>(.*?)<\/summary>/)[1]), before: [...up.slice(0, up.indexOf('<details')).matchAll(/data-fo-app="([^"]+)"/g)].length,
    inside: lines(up.slice(up.indexOf('<details'))), sum_first: up.indexOf('<summary>') < up.indexOf('data-fo-app', up.indexOf('<details')) };
  R.up_unsure = /<span class="fo-smp" title="numbers abhi pakke nahi">≈<\/span>7 days before 41\.3%/.test(up);
  R.hidden_out = !all.includes('Hidden') && !all.includes('9.9');
  // the Yesterday column: head right after App (not sortable), a cell per app in the same place, its title, the colspan
  R.th = (all.match(/<thead><tr>(.*?)<\/tr><\/thead>/)[1].match(/<th[^>]*>.*?<\/th>/g) || []).slice(0, 3).map(T);
  R.th_title = /<th class="fo-yd" title="kal ka haal, sirf jaankari, alarm nahi">Yesterday<\/th>/.test(all) && !/data-fo-sort="yday"/.test(all) && all.includes('<table class="fo-t fo-yt">');
  const cell = n => { const m = all.match(new RegExp('data-fo-app="' + n + '"><td class="fo-nm">.*?</td><td class="fo-stc">.*?</td><td class="fo-stc fo-yd"( title="([^"]*)")?>(.*?)</td>')); return m ? [T(m[3]), m[2] || ''] : null; };
  R.stat_cells = Object.fromEntries(['Alpha', 'Beta'].map(n => [n, T(all.match(new RegExp('data-fo-app="' + n + '"><td class="fo-nm">.*?</td><td class="fo-stc">(.*?)</td>'))[1])]));   // the Status cell sits right after App
  R.wk_nodet = !wk.includes('<details');
  R.cells = Object.fromEntries(['Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon', 'Zeta', 'Eta', 'Theta', 'Iota', 'Kappa', 'Lambda'].map(n => [n, cell(n)]));
  R.cols = (all.match(/<tr class="clk" data-fo-app="Alpha">.*?<\/tr>/)[0].match(/<td/g) || []).length;
  R.loads_all = [LOADS, OTHER];   // the main file once, no per-app file on All apps (Alpha has a pointer)
  // a status chip with no app (nobody is Too early): the empty row spans every column, the new one too
  S.onclick({ target: { closest: s => s === '[data-fo-filt]' ? { dataset: { foFilt: 'Too early' } } : null } });
  R.empty_colspan = /<td colspan="10" class="faint">Is status me koi app nahi/.test(TB.innerHTML);
  S.onclick({ target: { closest: s => s === '[data-fo-filt]' ? { dataset: { foFilt: 'Too early' } } : null } });
  S.onclick({ target: { closest: s => s === '[data-fo-sort]' ? { dataset: { foSort: 's2h' } } : null } });
  R.sort_keeps_col = TB.innerHTML.includes('>Yesterday</th>') && /data-fo-app="Alpha"><td class="fo-nm">.*?<\/td><td class="fo-stc">.*?<\/td><td class="fo-stc fo-yd" title="kal 1,234/.test(TB.innerHTML);
  // a tap on a check line = that app (the widened handler)
  S.onclick({ target: { closest: s => s === '[data-fo-app]' ? { dataset: { foApp: 'Alpha' } } : null } }); R.tap = c._app;
  // one app, All countries: the Checks card between the crumb and the Country control (a country file is not there: no Country control, the card still after the crumb)
  const one = n => { c.APP = n; FO.paint(); const h = S.innerHTML; const i = h.indexOf('id="fo-chk"'); const j = h.indexOf('<div class="card fo-card"', i + 1);
    return { h, rows: i < 0 ? null : (h.slice(i, j < 0 ? undefined : j).match(/<tr>.*?<\/tr>/g) || []).map(r => { const m = r.match(/<td>(.*?)<\/td><td class="fo-ck">(.*?)<\/td>/); return [T(m[1]), T(m[2].replace(/<small>/, ' | '))]; }),
      pos: [h.indexOf('class="fo-crumb"'), i, h.indexOf('Today · Yesterday')], hint: i < 0 ? null : T(h.slice(i).match(/<span class="faint"[^>]*>.*?<\/span>/)[0]) }; };
  R.one_hint = one('Alpha').hint;
  R.one_alpha = one('Alpha').rows; R.one_alpha_pos = one('Alpha').pos;
  R.one = {}; for (const n of ['Beta', 'Gamma', 'Delta', 'Epsilon', 'Zeta', 'Eta', 'Theta', 'Iota']) R.one[n] = one(n).rows;
  R.one_nochk = one('Lambda').rows;
  // Alpha with its country file: the Checks card stays between the crumb and the Country control; a picked country draws the same card
  c.APP = 'Alpha'; FO.paint(); await tick(); await tick();
  const allH = S.innerHTML; FO._.pick('XA'); const ccH = S.innerHTML;
  const chkOf = h => { const i = h.indexOf('<div class="card fo-card" id="fo-chk">'); return h.slice(i, h.indexOf('</table></div></div>', i) + 20); };
  R.cc_view = { picked: ccH.includes('fo-cct'), same: chkOf(allH) === chkOf(ccH) && chkOf(allH).length > 100, order_all: allH.indexOf('class="fo-crumb"') < allH.indexOf('id="fo-chk"') && allH.indexOf('id="fo-chk"') < allH.indexOf('id="fo-cc"'),
    order_cc: ccH.indexOf('class="fo-crumb"') < ccH.indexOf('id="fo-chk"') && ccH.indexOf('id="fo-chk"') < ccH.indexOf('id="fo-cc"'), once: (ccH.match(/id="fo-chk"/g) || []).length === 1, loads: OTHER };
  FO._.pick('');
  // a file with no chk anywhere (a partner build / an old file): no card, no column, no error — and the page is as before
  const F2 = JSON.parse(JSON.stringify(FILE)); F2.summary.forEach(x => { delete x.chk; });
  c.APP = ''; c.fetchGzJson = () => Promise.resolve(JSON.parse(JSON.stringify(F2)));
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'c2', apps: {} } }; FO.paint(); await tick(); await tick();
  const h2 = S.innerHTML;
  R.nochk = { cards: h2.includes('id="fo-wk"') || h2.includes('id="fo-up"') || h2.includes('uni-upd'), col: h2.includes('Yesterday'), yt: h2.includes('fo-yt'), ths: (h2.match(/<th[ >]/g) || []).length, colspan_no: !h2.includes('colspan="10"'), first: h2.startsWith('<p class="fo-note fo-lead">') && h2.includes('<div class="fo-chips"') };
  c.APP = 'Alpha'; FO.paint(); R.nochk_one = !S.innerHTML.includes('id="fo-chk"');
  // the same empty row without chk keeps colspan 9
  c.APP = ''; FO.paint(); S.onclick({ target: { closest: s => s === '[data-fo-filt]' ? { dataset: { foFilt: 'Too early' } } : null } });
  R.empty9 = /<td colspan="9" class="faint">Is status me koi app nahi/.test(TB.innerHTML);
  // more than 5 fallen apps: the first 5 as lines, then ONE <details> whose summary "Show N more" sits above the hidden lines
  const F3 = { v: 1, apps: [], summary: [] };
  for (let i = 1; i <= 7; i++) { const z = mk('w' + i, 'Wk' + i, { chk: { ...W, w: gira(60, 50, i, 900), upd: noUpd, day: null } }); F3.apps.push(z.app); F3.summary.push(z.sum); }
  c.fetchGzJson = () => Promise.resolve(JSON.parse(JSON.stringify(F3)));
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'c3', apps: {} } }; c.APP = ''; FO.paint(); await tick(); await tick();
  const wk3 = card(S.innerHTML, 'fo-wk'), d3 = wk3.indexOf('<details class="fo-more">'), names = h => [...h.matchAll(/data-fo-app="([^"]+)"/g)].map(m => m[1]);
  R.wk_more = { n: (wk3.match(/<details/g) || []).length, summary: T(wk3.match(/<summary>(.*?)<\/summary>/)[1]), before: names(wk3.slice(0, d3)), inside: names(wk3.slice(d3)),
    sum_first: wk3.indexOf('<summary>') > d3 && wk3.indexOf('<summary>') < wk3.indexOf('data-fo-app', d3), count: T(wk3.match(/<p class="fo-note" style="margin:8px 0 0">.*?<\/p>/)[0]) };
  // a weekly 'small' week with no user number (ud missing): "Small app (needs 100+)", no "/day" part; a name carries its full title
  const F4 = { v: 1, apps: [], summary: [] }; { const z = mk('mu', 'Mu', { chk: { ...W, w: { res: 'small' }, upd: noUpd, day: null } }); F4.apps.push(z.app); F4.summary.push(z.sum); }
  c.fetchGzJson = () => Promise.resolve(JSON.parse(JSON.stringify(F4)));
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'c4', apps: {} } }; c.APP = ''; FO.paint(); await tick(); await tick();
  R.small_nou = one('Mu').rows; c.APP = ''; FO.paint(); R.small_nou_all = card(S.innerHTML, 'fo-wk').includes('small app 1');
  const FW = { v: 1, apps: [], summary: [] }; { const z = mk('kw', 'Nu', { chk: { ...W, w: gira(60, 50, 10, 900), upd: noUpd, day: null } }); FW.apps.push(z.app); FW.summary.push(z.sum); }
  c.fetchGzJson = () => Promise.resolve(JSON.parse(JSON.stringify(FW)));
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'c5', apps: {} } }; FO.paint(); await tick(); await tick();
  R.name_title = card(S.innerHTML, 'fo-wk').includes('<span title="Nu">Nu</span>');
  return R;
}

// ── HOME PAST THE STEPS (17 Dec 2026): a day with no Home of the new method has home / home_any null. SYNTHETIC rows made up here.
// A Home share = Σ Home ÷ Σ Splash over the days whose Home is not null; null = "—" in every table, a gap in the chart, never 0;
// the one explanation line under the title. ──
async function byNullHome() {
  const R = {};
  const S = el('firstopen');
  const dd = i => { const d = new Date(Date.UTC(2026, 7, 1 + i)); return d.toISOString().slice(0, 10); };
  // Aug 1 … 6: Home 60 / null / 80 / null / 40 / null of a Splash of 100 (home_any one more; null on the same days); Sep 1, 2: no Home at all
  const H = [60, null, 80, null, 40, null];
  const days = H.map((h, i) => [dd(i), 120, 100, h, 101, h == null ? null : h + 1, null, null, null, null])
    .concat([['2026-09-01', 120, 100, null, 101, null, null, null, null, null], ['2026-09-02', 120, 100, null, 101, null, null, null, null, null]]);
  const app = { key: 'kn', app: 'Nul App', app_id: 'id-n', steps: { splash: 'S', home: 'H', language: 'L' }, steps_changed: [], first_day: dd(0), final_till: '2026-09-02', td: '2026-08-06', days };
  const sum = { key: 'kn', app: 'Nul App', status: 'Normal', why: '', s2h: 0.6, usual: 0.6, change: 0, s2h_any: 0.6, opened: 0.83, opened_usual: 0.83, fo_day: 120, fo_day_usual: 120, steps: {}, final_days: 3, sample: null };
  const FILE = { v: 1, apps: [app], summary: [sum] };
  // the chart's box: the svg + tooltip it queries, as stubs that keep what the module writes
  const ev = {}, tip = { hidden: true, innerHTML: '', style: {}, offsetWidth: 100 };
  const svg = { getBoundingClientRect: () => ({ left: 0, width: 600 }), addEventListener: (t, f) => { ev[t] = f; }, querySelector: () => ({ setAttribute() {} }) };
  const box = { clientWidth: 600, _html: '', get innerHTML() { return box._html; }, set innerHTML(v) { box._html = String(v); }, querySelector: q => q === 'svg' ? svg : q === '.fo-tip' ? tip : null };
  const c = { ...ctx, DATA: { firstopen: { file: 'firstopen.json.gz', v: 'n1', apps: {} }, apps_catalog: [{ app_id: 'id-n', app_name: 'Nul App' }] }, APP: 'Nul App',
    document: { querySelector: q => q === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (q === '.screen[data-screen=firstopen]' ? S : null),
      getElementById: id => id === 'fo-chart' ? box : null },
    screenDiv: () => S, appIdOf: n => n === 'Nul App' ? 'id-n' : '', fetchGzJson: () => Promise.resolve(JSON.parse(JSON.stringify(FILE))) };
  vm.createContext(c); vm.runInContext(src, c);
  const FO = c.FO, T = h => String(h).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
  const tr = (h, re) => { const m = h.match(re); return m ? (m[0].match(/<td[^>]*>.*?<\/td>/g) || []).map(T) : null; };
  FO.render(); FO.paint(); await tick(); await tick();
  const h = S.innerHTML;
  // sum(): the Home count skips a null day, null when there is none; the other fields as ever
  const rs = app.days.slice(0, 6);
  R.sum = [FO._.sum(rs, 'home'), FO._.sum(rs, 'splash'), FO._.sum(app.days.slice(6), 'home'), FO._.sum(app.days.slice(6), 'home_any'), FO._.sum([], 'first_open')];
  // the one explanation line, right under the lead, once
  const NOTE = '<p class="fo-note fo-homenote"><b>Home</b> = Language / Permission ke baad Home tak pahunche new users (17 Dec 2026 se). Pehle Home screen khulte hi gin liya jaata tha.</p>';
  // … + what "—" means when the rows on screen have a day with a Splash and no Home (GA4 cannot give it again, or not read yet)
  const NOTE_D = NOTE.replace('</p>', ' “—” = us din ka naye tareeke ka Home nahi mila (GA4 se wo din dobara nahi mil sakta, ya abhi padhna baaki hai).</p>');
  R.note = h.split(NOTE_D).length === 2 && h.indexOf('fo-lead') < h.indexOf(NOTE_D) && h.indexOf(NOTE_D) < h.indexOf('class="fo-crumb"');
  const dayRow = (hm, sp) => [dd(0), 120, sp, hm, 101, null, null, null, null, null];
  const PLAIN = NOTE.replace('<p class="fo-note fo-homenote">', '').replace('</p>', '');
  R.note_nodash = [FO._.homeNote({ days: [dayRow(60, 100), dayRow(0, 100)] }) === PLAIN,      // every day has a Home (0 is a Home)
    FO._.homeNote({ days: [dayRow(60, 100), dayRow(null, 0)] }) === PLAIN,                     // no Splash that day: nothing to explain
    FO._.homeNote({ days: [dayRow(60, 100), dayRow(null, 100)] }) === NOTE_D.replace('<p class="fo-note fo-homenote">', '').replace('</p>', '')];
  // an app still re-reading its older days ("rehome", NEW mode): the same line says their "—" fills in; gone when done
  const ra = FO._.appOf(c.APP); ra.rehome = true; FO.paint(); await tick();
  const RH = ' Is app ke purane din naye tareeke se dobara padhe ja rahe hain: “—” wale din padhe jaate hi bhar jayenge, sirf wo din “—” rahenge jo GA4 se dobara nahi mil sakte.</p>';
  R.note_rehome = [S.innerHTML.split(NOTE.replace('</p>', RH)).length === 2, h.indexOf('dobara padhe ja rahe') < 0];
  // an app the fetch has not moved yet ("old"): its line says its Home is still the old count, never the new meaning
  delete ra.rehome; ra.old = true; FO.paint(); await tick();
  const OLDL = '<p class="fo-note fo-homenote"><b>Home</b> (is app me abhi purana tareeka) = Home screen khulte hi gin liya. Naya tareeka (Language / Permission ke baad Home tak pahunche new users, 17 Dec 2026 se) iske purane din GA4 se dobara padhne ke baad aayega.</p>';
  R.note_old = [S.innerHTML.split(OLDL).length === 2, S.innerHTML.indexOf(NOTE) < 0,
    FO._.homeNote(null).endsWith(' Abhi 1 app me purana tareeka hai (unke page pe likha hai).')];
  delete ra.old; FO.paint(); await tick();
  R.note_old.push(FO._.homeNote(null) === NOTE.replace('<p class="fo-note fo-homenote">', '').replace('</p>', ''), S.innerHTML.split(NOTE_D).length === 2);
  // Today (a null day) is "—", yesterday 40 %; the 7-day cell is the summary's
  R.mini = tr(h, /<tr><td>Splash → Home<\/td>.*?<\/tr>/);
  R.mini_late = tr(h, /<tr><td>Incl\. late open<\/td>.*?<\/tr>/);
  // Every month: Aug = Σ 180 ÷ Σ 300 = 60 % over the 3 days with a Home (not 180 ÷ 600 = 30 %); Sep has none: "—" and "—"
  const row = re => tr(h, re);
  R.month_aug = row(/<tr><td class="fo-nm">Aug 2026 <small>· 6d<\/small><\/td>.*?<\/tr>/);
  R.month_sep = row(/<tr><td class="fo-nm">Sep 2026 <small>· 2d<\/small><\/td>.*?<\/tr>/);
  // … and Aug's Home says it covers 3 of the 6 days; a full month, or a "—" day with no Splash, says nothing
  const mHome = ds => (tr(FO._.monthTable({ ...app, days: ds }), /<tr><td class="fo-nm">Aug 2026 <small>· \d+d<\/small><\/td>.*?<\/tr>/) || []).slice(-3, -2)[0];
  R.month_mark = [mHome([dayRow(60, 100), dayRow(70, 100)]), mHome([dayRow(60, 100), dayRow(null, 0)]), mHome([dayRow(60, 100), dayRow(null, 100)]),
    mHome([dayRow(null, 100), dayRow(null, 0)])];   // no Home at all (a country's day with no row is [0, 0, null]): "—", no mark
  // Every day: a null Home = "—", its share "—", never 0 / 0 %
  R.day_null = row(/<tr><td class="fo-nm">2 Aug 2026[^<]*<\/td>.*?<\/tr>/);
  R.day_ok = row(/<tr><td class="fo-nm">3 Aug 2026[^<]*<\/td>.*?<\/tr>/);
  R.no_zero_pct = !/<b>0%<\/b>/.test(h);
  // the chart: the Home line has a gap at each null day (three separate pieces, no L), the last value is the last Home day's
  const pathH = (box.innerHTML.match(/<path d="([^"]*)" class="h"\/>/) || [])[1] || '';
  R.chart = { pieces: (pathH.match(/M/g) || []).length, joined: pathH.includes('L'), last: /class="hl">40%<\/text>/.test(box.innerHTML) };
  const at = i => { ev.pointermove({ clientX: 38 + (600 - 84) * i / (days.length - 1) }); return T(tip.innerHTML); };
  R.tip_null = at(1); R.tip_ok = at(2);
  // the hub's card (the pointer's numbers): an app with no Home yet says "—", not 0%
  c.DATA.firstopen.apps = { 'Nul App': { status: 'Too early', s2h: null, usual: null, change: null, fo_day: 120, id: 'id-n' } };
  R.card = FO.card('Nul App').line.replace(/<[^>]+>/g, '');
  // by country: a null Home day keeps null in the country's rows (never 0), a day with a Home is as before
  const cd = { days: [['2026-08-01', 10, 8, 4, null, { XA: [10, 8, 4] }], ['2026-08-02', 10, 8, null, null, { XA: [10, 8, null] }], ['2026-08-03', 10, 8, null, null, {}]] };
  R.ccrows = FO._.ccRows(cd, 'XA').map(r => r.slice(1, 4));
  R.ccrows_absent = FO._.ccRows(cd, 'XB').map(r => r.slice(1, 4));
  // the period board: the country's share = Σ Home ÷ Σ Splash of the days it HAS a Home (4 ÷ 8, not 4 ÷ 16); the unnamed users the same
  const F = FO._.perFunnel(cd, '2026-08-01', '2026-08-03');
  R.perfunnel = [F.tot, F.by.XA];
  // … and the board's rows: XA 4 ÷ 8 = 50 % (Σ Home ÷ Σ Splash of day 1 only; never 4 ÷ 16), the All countries row the same 50 %, the unnamed row 0 users on that day
  FO._.setPer('all');
  const bd = { days: cd.days, final_till: '2026-09-02', first_day: '2026-08-01', summary: [{ cc: 'XA', status: 'Normal', why: '', s2h: 0.5, usual: 0.5, change: 0, opened: 0.8, opened_usual: 0.8, fo_day: 10, fo_day_usual: 10, final_days: 1, sample: null, share: 1 }] };
  const tb = FO._.ccTable(app, bd), cell = (re) => { const m = tb.match(re); return m ? (m[0].match(/<td[^>]*>.*?<\/td>/g) || []).map(T) : null; };
  R.board = { all: cell(/<tr class="fo-tot">.*?<\/tr>/), xa: cell(/<tr class="clk"[^>]*data-fo-ccr="XA".*?<\/tr>/), un: cell(/<tr class="fo-un">.*?<\/tr>/) };
  return R;
}

// ── BY APP VERSION (step C, BUILD_SPEC §4.2): apps[i].vers from the owner build, SYNTHETIC values made up here (no real app,
// version or number). Home % = Home ÷ Splash. ──
async function byVersions() {
  const T = h => String(h).replace(/<[^>]+>/g, ' ').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim();
  const days = Array.from({ length: 5 }, (_, i) => ['2026-03-' + String(10 + i), 120, 100, 60, 101, 61, 50, null, null, null]);
  const VERS = { from: '2026-01-05', to: '2026-03-18', rows: [
    { v: '2.1.0', on: '2026-03-09', last: '2026-03-18', days: 7, f: 12345, s: 11000, h: 7000, st: { language: [11000, 5500] }, cc: { XA: [5000, 4500, 3000], XB: [3000, 2700, 1500] },
      rest: [4345, 3800, 2500], cdays: 5, fin: true, smp: null },
    { v: '2.0.0', on: '2026-02-20', last: '2026-03-08', days: 14, f: 20000, s: 18000, h: 10800, st: { language: [18000, 10800], intro: [18000, 9000] }, cc: { XA: [8000, 7200, 4800], XC: [2000, 1800, 900] },
      rest: [10000, 9000, 5100], cdays: 14, fin: true, smp: null },
    { v: '1.9', on: '2026-02-01', last: '2026-02-19', days: 10, f: 5000, s: 4500, h: 2250, st: {}, cc: {}, rest: null, cdays: 0, fin: false, smp: 0.4 }] };
  const mk = (key, name, more, sum) => ({ app: { key, app: name, app_id: 'id-' + key, steps: { splash: 'S', home: 'H', language: 'L', intro: 'I' }, steps_changed: [], first_day: '2026-01-05', final_till: '2026-03-17', td: '2026-03-20', days, ...more },
    sum: { key, app: name, status: 'Normal', why: '', s2h: 0.6, usual: 0.6, change: 0, s2h_any: 0.6, opened: 0.83, opened_usual: 0.83, fo_day: 120, fo_day_usual: 120, steps: {}, final_days: 58, sample: null, ...sum } });
  const CHK = { td: '2026-03-20', wk: '2026-03-09', w: { res: 'theek', np: 60, wp: 59.6, drop: 0.4, mix: 0.1, tr: 1.02, ag: 0.5, nb: 4, ud: 300, se: 0.04, n: 0, st: null, std: null, cc: null, ccd: null }, upd: null, day: null };
  const SETS = [mk('ka', 'Alpha', { vers: JSON.parse(JSON.stringify(VERS)), cc: { file: 'firstopen_cc_0123456789ab.json.gz', v: 'k1', from: '2026-03-10', last: '2026-03-14', n: 5, days: 5 } }, { chk: CHK }),
    mk('kb', 'Beta', { vers: JSON.parse(JSON.stringify(VERS)) }, {}), mk('kc', 'Gamma', {}, {}), mk('kd', 'Delta', { vers: { from: '2026-01-05', to: '2026-03-18', rows: [] } }, {})];
  const CCF = { v: 1, key: 'ka', app_id: 'id-ka', first_day: '2026-03-10', last_day: '2026-03-14', final_till: '2026-03-17', missing: 0, days: [['2026-03-10', 100, 90, 50, null, { XA: [100, 90, 50] }]],
    summary: [{ cc: 'XA', status: 'Normal', why: '', s2h: 0.55, usual: 0.55, change: 0, opened: 0.9, opened_usual: 0.9, fo_day: 100, fo_day_usual: 100, final_days: 5, sample: null, share: 1 }] };
  let FILE = { v: 1, apps: SETS.map(z => z.app), summary: SETS.map(z => z.sum) };
  const S = el('firstopen'), IDS = {}; let html2 = '', SETS_N = 0, LOADS = [];
  Object.defineProperty(S, 'innerHTML', { get: () => html2, set: v => { html2 = String(v); SETS_N++; for (const k of Object.keys(IDS)) delete IDS[k]; } });
  const live = () => html2 + Object.values(IDS).map(e => e._html).join('');
  const c = { ...ctx, DATA: { firstopen: { file: 'firstopen.json.gz', v: 'v1', apps: {} }, apps_catalog: [] }, APP: 'Alpha',
    document: { querySelector: q => q === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (q === '.screen[data-screen=firstopen]' ? S : null),
      getElementById: id => id !== 'fo-chart' && live().includes('id="' + id + '"') ? (IDS[id] || (IDS[id] = el())) : null },
    screenDiv: () => S, setApp: () => {}, valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
    fetchGzJson: u => { const f = String(u).split('?')[0]; LOADS.push(f); return Promise.resolve(JSON.parse(JSON.stringify(f === 'firstopen.json.gz' ? FILE : CCF))); } };
  vm.createContext(c); vm.runInContext(src, c);
  const FO = c.FO, R = {};
  const sel = () => (html2.match(/<select data-fo-ver="1"[\s\S]*?<\/select>/) || [''])[0];
  const opts = () => [...sel().matchAll(/<option value="([^"]*)"( selected)?>([^<]*)<\/option>/g)].map(m => [m[1], !!m[2], T(m[3])]);
  const slot = () => (IDS['fo-ver-card'] ? IDS['fo-ver-card']._html : (html2.match(/<div id="fo-ver-card">([\s\S]*?)<\/div><div class="fo-cc"/) || ['', ''])[1]);
  const pickV = v => S.onchange({ target: { closest: q => q === '[data-fo-ver]' ? { value: v } : null } });
  const tables = h => (h.match(/<table[\s\S]*?<\/table>/g) || []).map(t => [...t.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map(r => [...r[1].matchAll(/<t[dh][^>]*>([\s\S]*?)<\/t[dh]>/g)].map(x => T(x[1]))));
  FO.render(); FO.paint(); await tick(); await tick();
  // one app, All countries: the row sits between the Checks card and the Country control; no card until a pick
  const h0 = html2;
  R.order_all = [h0.indexOf('class="fo-crumb"'), h0.indexOf('id="fo-chk"'), h0.indexOf('id="fo-ver-row"'), h0.indexOf('id="fo-cc"'), h0.indexOf('Today · Yesterday')].every((x, i, a) => x >= 0 && (!i || a[i - 1] < x));
  R.label = T((h0.match(/<label class="verpk">[\s\S]*?<\/label>/) || [''])[0].split('<select')[0]);
  R.aria = sel().includes('aria-label="App version"');
  R.opts = opts();
  R.note = T((h0.match(/<div class="verln">[\s\S]*?<\/div>/) || [''])[0]);
  R.card_none = slot() === '';
  R.once = (h0.match(/id="fo-ver-row"/g) || []).length;
  // a pick → the Version card in its own slot only (the screen is not drawn again, the select stays)
  const sets0 = SETS_N; pickV('2.1.0');
  const c1 = slot();
  R.pick_slot_only = SETS_N === sets0 && sel() === (h0.match(/<select data-fo-ver="1"[\s\S]*?<\/select>/) || [''])[0];
  R.card1_title = T((c1.match(/<h3>[\s\S]*?<\/h3>/) || [''])[0]);
  R.card1_came = T((c1.match(/<p class="fo-note" style="margin:0 0 8px">[\s\S]*?<\/p>/) || [''])[0]);
  R.card1_tables = tables(c1);
  R.card1_note = T((c1.match(/<p class="fo-note" style="margin:10px 0 0">[^]*?<\/p>/g) || []).slice(-1)[0] || '');
  R.card1_big = T((c1.match(/<p class="fo-note" style="margin:12px 0 4px">[\s\S]*?<\/p>/) || [''])[0]);
  R.card1_sure = !c1.includes('abhi pakka nahi') && !c1.includes('lagbhag');
  // another version: the oldest has no previous one, unsure (not final, sampled), no country, no extra step
  pickV('1.9');
  const c3 = slot();
  R.card3_came = T((c3.match(/<p class="fo-note" style="margin:0 0 8px">[\s\S]*?<\/p>/) || [''])[0]);
  R.card3_tables = tables(c3); R.card3_big = c3.includes('Big countries');
  pickV('2.0.0');
  R.card2_big = T((slot().match(/<p class="fo-note" style="margin:12px 0 4px">[\s\S]*?<\/p>/) || [''])[0]);
  R.card2_tables = tables(slot()); R.card2_came = T((slot().match(/<p class="fo-note" style="margin:0 0 8px">[\s\S]*?<\/p>/) || [''])[0]);
  // All versions → no card
  pickV('');
  R.back_none = slot() === '' && IDS['fo-ver-card']._html === '';
  // the pick is kept (the same app again after a full redraw) and per app; a country view carries the same row + card
  pickV('2.1.0'); FO.paint();
  R.kept = opts().filter(o => o[1]).map(o => o[0]);
  R.kept_card = tables(slot()).length === 2 || tables(slot()).length;
  c.APP = 'Beta'; FO.paint(); R.other_app = opts().filter(o => o[1]).map(o => o[0]);       // Beta never picked: All versions
  pickV('1.9'); c.APP = 'Alpha'; FO.paint(); R.alpha_after = opts().filter(o => o[1]).map(o => o[0]);
  c.APP = 'Alpha'; FO.paint(); await tick(); await tick();
  const allH = html2; FO._.pick('XA'); const ccH = html2;
  const rowOf = h => { const i = h.indexOf('<div class="verbox"'); return h.slice(i, h.indexOf('<div class="fo-cc"', i)); };
  R.cc_view = { picked: ccH.includes('fo-cct'), same: rowOf(allH) === rowOf(ccH) && rowOf(allH).length > 200, selected: opts().filter(o => o[1]).map(o => o[0]),
    order: ccH.indexOf('class="fo-crumb"') < ccH.indexOf('id="fo-chk"') && ccH.indexOf('id="fo-chk"') < ccH.indexOf('id="fo-ver-row"') && ccH.indexOf('id="fo-ver-row"') < ccH.indexOf('id="fo-cc"'),
    card: tables(slot()).length > 0, once: (ccH.match(/id="fo-ver-row"/g) || []).length };
  FO._.pick('');
  // no `vers` (an old file, a partner build), an empty list: no row, no slot, no error, no extra load
  for (const n of ['Gamma', 'Delta']) { c.APP = n; FO.paint(); R['none_' + n] = !html2.includes('fo-ver') && !html2.includes('App version') && !html2.includes('verbox'); }
  c.APP = ''; FO.paint(); R.all_apps_none = !html2.includes('fo-ver') && !html2.includes('App version');
  R.loads = LOADS.filter(f => f !== 'firstopen.json.gz');     // only Alpha's country file, nothing for versions
  // a version gone after a refresh → All versions (no card); the stale pick is dropped, not shown
  c.APP = 'Alpha'; FO.paint(); pickV('2.1.0');
  const F3 = JSON.parse(JSON.stringify(FILE)); F3.apps[0].vers.rows.shift(); F3.apps[0].vers.rows = F3.apps[0].vers.rows.slice(0);
  FILE = F3; c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'v2', apps: {} } }; FO.paint(); await tick(); await tick();
  R.gone = { selected: opts().filter(o => o[1]).map(o => o[0]), n_opts: opts().length, card: slot() };
  FILE = { v: 1, apps: SETS.map(z => z.app), summary: SETS.map(z => z.sum) };
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'v3', apps: {} } }; FO.paint(); await tick(); await tick();
  R.back = opts().filter(o => o[1]).map(o => o[0]);          // the dropped pick does not come back with the version
  // a version whose number needs escaping / a one-version list: the select and the card stay well formed
  const F4 = JSON.parse(JSON.stringify(FILE)); F4.apps[0].vers.rows = [{ ...F4.apps[0].vers.rows[0], v: '3.0<b>' }]; FILE = F4;
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'v4', apps: {} } }; FO.paint(); await tick(); await tick();
  pickV('3.0<b>'); R.esc = !html2.includes('3.0<b>') && !live().includes('<b>3.0<b>') && tables(slot())[0][0].length === 2;
  // a test version of a few users: never the "previous" of another, its own Change = data kam (so is a small country's); a version
  // that is there on the first day of the data came "on or before" it
  const F5 = JSON.parse(JSON.stringify(FILE)), V5 = F5.apps[0].vers.rows[0];
  F5.apps[0].vers.rows = [{ ...V5, v: '4.0', cc: { XA: [5000, 4500, 3000], XB: [230, 199, 100] } }, { ...V5, v: '3.9', on: '2026-03-08', f: 30, s: 26, h: 13, smp: 0.3, st: { language: [26, 13] }, cc: {}, rest: null },
    { ...V5, v: '3.8', on: '2026-01-05', pre: true, fin: false, f: 20000, s: 200, h: 120, st: { language: [200, 90] }, cc: { XA: [12000, 10000, 6604], XB: [300, 250, 100], XC: [2000, 1000, 900] }, rest: [1000, 1000, 100] }]; FILE = F5;
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'v4b', apps: {} } }; FO.paint(); await tick(); await tick();
  R.small = { opts: opts().slice(1).map(o => o[2]) };
  c.window = { innerWidth: 760, innerHeight: 812, scrollY: 0, scrollBy() {} }; FO.paint(); R.small.phone = opts()[1][2]; c.window.innerWidth = 761; FO.paint(); R.small.wide = opts()[1][2]; delete c.window; FO.paint();
  for (const v of ['4.0', '3.9', '3.8']) { pickV(v); R.small[v] = { t: tables(slot()), came: T((slot().match(/<p class="fo-note" style="margin:0 0 8px">[\s\S]*?<\/p>/) || [''])[0]), tall: (slot().match(/fo-tw fo-tall/g) || []).length, big: T((slot().match(/<p class="fo-note" style="margin:12px 0 4px">[\s\S]*?<\/p>/) || [''])[0]) }; }
  // the select's top moves <= 1 px on a pick: a layout model of the screen's blocks at 375 and 1280 px, the page's real change handler,
  // hold() given the ROW (so what is below the select is what moves, never the select)
  FILE = { v: 1, apps: SETS.map(z => z.app), summary: SETS.map(z => z.sum) };
  c.DATA = { ...c.DATA, firstopen: { file: 'firstopen.json.gz', v: 'v5', apps: {} } }; FO.paint(); await tick(); await tick();
  R.layout = {};
  const sizes = { 375: { vh: 812, tb: 73, row: 96, blocks: [['', 150], ['fo-chk', 300]] }, 1280: { vh: 900, tb: 68, row: 56, blocks: [['', 60], ['fo-chk', 140]] } };
  const GE = c.document.getElementById, QS = c.document.querySelector;
  for (const w of [375, 1280]) {
    const Z = sizes[w], run = (place, steps) => {
      const W = { scrollY: 0, innerHeight: Z.vh, scrollBy(x, y) { W.scrollY += y; } };
      const els = [...Z.blocks, ['fo-ver-row', Z.row], ['fo-ver-card', 0], ['fo-cc', w === 375 ? 92 : 48], ['mini', 400], ['grid', 900], ['day', 700]].map(([id, h]) => ({ id, h, isConnected: true }));
      const topOf = i => Z.tb + els.slice(0, i).reduce((t, e) => t + e.h, 0) - W.scrollY, at = id => topOf(els.findIndex(e => e.id === id));
      els.forEach((e, i) => { e.getBoundingClientRect = () => ({ top: topOf(i), bottom: topOf(i) + e.h, height: e.h }); e.nextElementSibling = els[i + 1] || null; });
      const card = els.find(e => e.id === 'fo-ver-card');
      Object.defineProperty(card, 'innerHTML', { get: () => card._html || '', set: v => { card._html = String(v); card.h = v ? 150 + 37 * ((String(v).match(/<tr>/g) || []).length) : 0; } });
      c.window = W; S.children = els; c.document.getElementById = id => els.find(e => e.id === id) || null;
      c.document.querySelector = q => q === '.topbar' ? { getBoundingClientRect: () => ({ bottom: Z.tb }) } : QS(q);
      const [id, y] = place; W.scrollY = id ? Math.max(0, at(id) - y) : 0;
      const r0 = at('fo-ver-row'), m0 = at('mini'), res = [];
      for (const v of steps) { pickV(v); res.push({ v, row: Math.round((at('fo-ver-row') - r0) * 10) / 10, h: card.h }); }
      return { rows: res, mini_moved: Math.round((at('mini') - m0) * 10) / 10 };
    };
    R.layout[w] = {
      upper: run(['fo-ver-row', 150], ['2.1.0', '1.9', '2.0.0', '']),       // the select in the upper half
      lower: run(['fo-ver-row', Z.vh - 180], ['2.1.0', '1.9', '']),         // in the lower half
      top: run(['', 0], ['2.1.0', ''])                                      // the top of the page: nothing scrolls
    };
  }
  delete c.window; S.children = undefined; c.document.getElementById = GE; c.document.querySelector = QS;
  return R;
}
