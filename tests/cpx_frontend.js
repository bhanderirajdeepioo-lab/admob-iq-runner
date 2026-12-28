// 📉 CPI vs eCPM — the page side, run for real: the CPX module of frontend/index.html (cut out by its own markers, with the
// page's month-mover helpers) in a node vm with stub page helpers, on the SYNTHETIC build output of tests/cpx_fixture.js
// (SPEC §3.3 shapes; no real names, ids or numbers):
//   * the picker: every key (Last 14 days first, the standard list, month keys, Custom swapped / clamped) → its dates (N days
//     end at the alarm's data day t; Today / Yesterday after t), the saved choice (bad keys / months / half a Custom ignored,
//     a throwing localStorage harmless);
//   * the "now" sums per app from DATA in ₹ (as billed) and $ (each day's own rate), CPI judged in ₹;
//   * normal / status / since / money of §1.2 for the default view (the pointer) and any other period (cpi.json.gz): the
//     frozen baseline of an episode open at the period's end (a settled one never), else the healthy level the day before;
//     the worst overlapping tier; Paused / New; money lost in ₹ and $ with its "since c" line;
//   * the list (sorted Alarm, Watch, OK, New, Paused; then money lost; then spend), the summary, the footer, one app;
//   * the details: the verdict, the money line, every tab (Chart printed numbers, Day-wise paging, Countries + Rest,
//     Campaigns' tROAS, eCPM kyun, Loss math, History) and the file states (⏳ Loading… / ⚠️ + Try again / no file);
//   * keep(): the tapped row back to its place at 375 and 1280 px; one row open at a time;
//   * 📈 the Chart tab's three charts move together (the screen's HTML in a small DOM, miniDom): the pointer over / a tap on any
//     chart of a set → the rule + tooltip on every chart of it at the same 14-day window (by its end date; "—" / nothing where a
//     chart has no number / no such day), leaving → none, a chart outside a set as before, nothing touched inside one day;
//   * the developer copy renders nothing; a hostile app name escaped; the hub card + the Alerts note + the nav count;
//   * 🤖 the level agent (cpx_fixture.js agent(): AGENT SPEC §6.3–§6.6 ship fields): the row tag per status word, the lines
//     under the verdict, History · Levels (scoreboard, the blocked / on-hold / reverted level rows, Agent decisions with the
//     details on tap and keep()), the owner's buttons and POST bodies, hostile text, the dev view, money never summed — and
//     the plain fixture (no agent field) rendering none of it;
//   * 🎯 Breakeven (cpx_fixture.js be(): spec_be_tab §5 + the agreed additions): the tab after Countries, its file fetched only
//     when it opens (⏳ / ⚠️ + Try again, a late file filling its slot), the 14 days newest first with every cell and every "—"'s
//     why, a day opened (countries, "data kam" + names on tap, the ROAS card's printed points), the period's days, one day at a
//     time, keep(), the missing / refused / hostile / developer cases, and the layout facts a phone needs (miniDom);
//   * ⚖️ the users switch (cpx_fixture.js paid(): the build's be_paid on): an old file (no "src") hashed byte for byte against the
//     16 Nov 2026 page (with the switch on Organic and an "org" pointer present), Google Ads | Organic on top of a file with "src",
//     the Google Ads view = today's tab + its one line, src "a" by the walk's state (busy: its progress; none / fail / off / cal:
//     their own words — and the Organic view's note beside each), the Organic file fetched once Organic opens (⏳ / ⚠️ + Try again
//     / refused / no pointer), its day table (the answer first), one day open at a time (per-age table + chart: one country set),
//     the build's null users, its own words (no mark, day N tak), keep(), hostile / developer / phone.
// Prints ONE JSON report; tests/test_cpx_frontend.py asserts on it.   usage: node cpx_frontend.js <index.html>
'use strict';
const fs = require('fs'), vm = require('vm'), path = require('path');
const { build, addD } = require(path.join(__dirname, 'cpx_fixture.js'));
const html = fs.readFileSync(process.argv[2], 'utf8');
const a = html.indexOf('const CPX=(()=>{'), b = html.indexOf('function renderCpx(){');
if (a < 0 || b < 0 || b < a) { console.log(JSON.stringify({ errors: ['CPX module not found'] })); process.exit(0); }
const MON0 = html.indexOf('// ---- the month mover'), MON1 = html.indexOf("// ---- a daily chart's period");
const src = (MON0 >= 0 && MON1 > MON0 ? html.slice(MON0, MON1) : '') + html.slice(a, b) + '\nthis.CPX=CPX;';
const out = {}, errors = [];
function el(screen) {
  const e = { _html: '', dataset: screen ? { screen } : {}, style: {}, isConnected: true, offsetHeight: 900, children: [],
    get innerHTML() { return e._html; }, set innerHTML(v) { e._html = String(v); },
    addEventListener(t, f) { (e._on[t] = e._on[t] || []).push(f); }, _on: {}, querySelectorAll: () => [], querySelector: () => null };
  return e;
}
// a small DOM of the screen's HTML for the charts' pointer: tags + attributes; one compound selector (tag, .class, [attr],
// [attr="v"]) for closest / querySelector(All); hidden; a tip's innerHTML writes counted (_n); every DOM write and read logged in
// OPS — w a write, b a box read, o a tip's width read (each tip 200 px wide); a box per chart from lay()
const OPS = [];
function miniDom(h) {
  const VOID = new Set(['BR', 'IMG', 'INPUT', 'HR', 'META', 'LINK', 'WBR', 'COL', 'SOURCE']);
  const one = s => { const re = /([a-zA-Z][\w-]*)|\.([\w-]+)|\[([\w-]+)(?:="([^"]*)")?\]/y, ps = []; let p = 0;
    while (p < s.length) { re.lastIndex = p; const m = re.exec(s); if (!m) throw new Error('selector not modelled: ' + s); ps.push(m); p = re.lastIndex; }
    return e => ps.every(m => m[1] ? e.tagName === m[1].toUpperCase() : m[2] ? e.cls().includes(m[2]) : (v => v != null && (m[4] === undefined || v === m[4]))(e.getAttribute(m[3]))); };
  class N {
    constructor(tag, a) { this.tagName = tag; this._a = a; this.children = []; this.parentNode = null; this._html = ''; this._n = 0; this._r = null;
      this.style = new Proxy({}, { set(o, k, v) { OPS.push('w'); o[k] = v; return true; } }); }
    getAttribute(k) { const x = this._a.find(p => p[0] === k); return x ? x[1] : null; }
    setAttribute(k, v) { OPS.push('w'); const x = this._a.find(p => p[0] === k); if (x) x[1] = String(v); else this._a.push([k, String(v)]); }
    removeAttribute(k) { OPS.push('w'); this._a = this._a.filter(p => p[0] !== k); }
    cls() { return String(this.getAttribute('class') || '').split(/\s+/); }
    get classList() { return { contains: c => this.cls().includes(c) }; }
    get dataset() { const d = {}; for (const [k, v] of this._a) if (k.startsWith('data-')) d[k.slice(5).replace(/-([a-z])/g, (m, c) => c.toUpperCase())] = v; return d; }
    get hidden() { return this.getAttribute('hidden') != null; }
    set hidden(v) { if (v) this.setAttribute('hidden', ''); else this.removeAttribute('hidden'); }
    get innerHTML() { return this._html; }
    set innerHTML(v) { OPS.push('w'); this._html = String(v); this._n++; }
    get offsetWidth() { OPS.push('o'); return this.hidden ? 0 : 200; }
    getBoundingClientRect() { OPS.push('b'); return this._r || { left: 0, top: 0, width: 0, height: 0 }; }
    closest(s) { const f = one(s); for (let x = this; x && x.tagName !== '#R'; x = x.parentNode) if (f(x)) return x; return null; }
    querySelectorAll(s) { const f = one(s), o = [], w = e => e.children.forEach(c => { if (f(c)) o.push(c); w(c); }); w(this); return o; }
    querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  }
  const root = new N('#R', []), st = [root], re = /<!--[^]*?-->|<(\/?)([a-zA-Z][a-zA-Z0-9]*)((?:[^>"']|"[^"]*"|'[^']*')*)>|[^<]+/g; let m;
  while ((m = re.exec(h))) { if (!m[2]) continue; const tag = m[2].toUpperCase();
    if (m[1]) { for (let i = st.length - 1; i > 0; i--) if (st[i].tagName === tag) { st.length = i; break; } continue; }
    const a = [], ar = /([^\s="'\/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g, self = /\/\s*$/.test(m[3]); let x;
    while ((x = ar.exec(m[3].replace(/\/\s*$/, '')))) a.push([x[1], x[2] ?? x[3] ?? x[4] ?? '']);
    const e = new N(tag, a); e.parentNode = st[st.length - 1]; st[st.length - 1].children.push(e); if (!VOID.has(tag) && !self) st.push(e); }
  return root;
}
// the boxes: each set's charts side by side as .cpx-chs lays them (cols across, 8 px gaps, cw px wide in all), a chart outside a
// set one box of its own below
function lay(R, cw, cols) { const W = (cw - (cols - 1) * 8) / cols, H = W * 176 / 360;
  R.querySelectorAll('.cpx-chs').forEach((s, j) => s.querySelectorAll('.cpx-chw').forEach((w, k) => { const v = w.querySelector('svg');
    if (v) v._r = { left: 16 + (k % cols) * (W + 8), top: 400 + j * 900 + Math.floor(k / cols) * (H + 8), width: W, height: H }; }));
  R.querySelectorAll('svg').forEach(v => { if (!v._r) v._r = { left: 16, top: 2400, width: W, height: H }; }); }
const SCREEN = el('cpx');
let ON = 'cpx', LOADS = [], URLS = [], FAIL = new Set(), SCROLL = [], LS = null, LS_THROW = false, PUSHED = [], DROPPED = [], CURV = 'INR', SHOWN = [];
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
let FX = build();
const ctx = {
  console, Math, JSON, Object, Array, String, Number, Set, Map, WeakMap, Promise, isFinite, encodeURIComponent, Error, Date, parseFloat,
  setTimeout: (f) => { f(); return 0; }, clearTimeout: () => {},
  DATA: FX.DATA, APP: '',
  document: { querySelector: s => s === '.screen.on' ? { dataset: { screen: ON } } : (s === '.screen[data-screen=cpx]' ? SCREEN : null), getElementById: () => null },
  window: { scrollBy: (x, y) => { SCROLL.push(y); }, innerWidth: 1280, innerHeight: 800, scrollY: 0, addEventListener() {}, removeEventListener() {} },
  get localStorage() { if (LS_THROW) throw new Error('blocked'); return { getItem: k => (LS && k in LS ? LS[k] : null), setItem: (k, v) => { if (LS) LS[k] = String(v); } }; },
  SP: { quietly: f => f() }, HB: { st: [] }, hbPush: (t) => { PUSHED.push(t); }, hbDrop: (t) => { DROPPED.push(t); },
  screenDiv: () => SCREEN,
  fmtD: s => { const p = String(s).split('-'); return (+p[2]) + ' ' + MON[+p[1] - 1]; },
  appIconId: (id, name, size, cls) => `<span class="aicon ${cls}" data-iid="${id}" data-sz="${size}"></span>`,
  appVisibleByName: nm => nm !== 'Hidden App',
  curView: () => CURV, baseCur: () => 'USD',
  roasFxDated: () => true,
  roasDaily: e => (e && ((CURV === 'USD' && e.daily_dated) || e.daily)) || {},
  valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
  show: id => { SHOWN.push(id); },   // (the page's own; the module calls it as window.show)
  fetchGzJson: url => { const f = String(url).split('?')[0]; LOADS.push(f); URLS.push(String(url)); if (FAIL.has(f) || !(f in FX.FILES)) return Promise.reject(new Error('net')); return Promise.resolve(JSON.parse(JSON.stringify(FX.FILES[f]))); },
};
ctx.window.show = ctx.show;
vm.createContext(ctx);
try { vm.runInContext(src, ctx); } catch (e) { console.log(JSON.stringify({ errors: ['TOPLEVEL ' + e.message] })); process.exit(0); }
const CPX = ctx.CPX, _ = CPX._, ID = FX.IDS, KEY = FX.KEYS;
const tick = () => new Promise(r => setImmediate(r));
const strip = h => String(h).replace(/<[^>]+>/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
const by_id = rows => Object.fromEntries(rows.map(r => [r.id, r]));
const reset = () => { for (const k in _.FILES) delete _.FILES[k]; Object.assign(_.ALLF, { raw: null, v: null, busy: false, err: false }); _.set({ PER: '14', PF: '', PTO: '', OPEN: null, TAB: 'ch', DN: 30, PREAD: true }); ctx.APP = ''; };
const rowJ = r => ({ id: r.id, st: r.st, since: r.since, wait: r.wait, fam: r.fam, nrm: Object.fromEntries(Object.entries(r.nrm).map(([k, v]) => [k, v ? [v.v, v.b] : null])),
  s: { sp: r.s.sp, spi: r.s.spi, n: r.s.n, cpi: r.s.cpi, cpiV: r.s.cpiV, ecpm: r.s.ecpm, roas: r.s.roas, k: r.s.k, last3: r.s.last3 },
  lost: r.lost ? { inr: r.lost.inr, usd: r.lost.usd, sinr: r.lost.sinr, susd: r.lost.susd, from: r.lost.from, pre: !!r.lost.pre, ptr: !!r.lost.ptr, na: !!r.lost.na } : null });
(async () => {
  try {
    // ── load: inert until the first paint (no fetch, no storage) ──
    out.inert = { loads: LOADS.length, html: SCREEN.innerHTML };
    // ── the picker ──
    const R = {}; for (const k of ['today', 'yday', '7', '14', '30', '60', '90', 'tm', 'lm', 'all', 'mon:2026-02', 'mon:2026-03', 'mon:2025-06', 'year', 'lastyear', 'bogus']) R[k] = _.rng(k);
    R.cus = _.rng('cus', '2026-03-20', '2026-03-10'); R.cus_clamp = _.rng('cus', '2020-01-01', '2030-01-01'); R.cus_empty = _.rng('cus', '', '');
    out.rng = R; out.cal = _.cal();
    out.restore = { k14: _.perRestore('{"k":"14"}', FX.DAY0, FX.TODAY), mon: _.perRestore('{"k":"mon:2026-01"}', FX.DAY0, FX.TODAY), monOld: _.perRestore('{"k":"mon:2024-01"}', FX.DAY0, FX.TODAY),
      monNew: _.perRestore('{"k":"mon:2026-05"}', FX.DAY0, FX.TODAY), bad: _.perRestore('{"k":"365"}', FX.DAY0, FX.TODAY), junk: _.perRestore('not json', FX.DAY0, FX.TODAY),
      half: _.perRestore('{"k":"cus","f":"2026-03-01"}', FX.DAY0, FX.TODAY), cus: _.perRestore('{"k":"cus","f":"2026-03-20","t":"2025-01-01"}', FX.DAY0, FX.TODAY) };
    LS_THROW = true; _.set({ PREAD: false }); _.perLoad(FX.DAY0, FX.TODAY); out.ls_throw = _.get().PER; LS_THROW = false;
    LS = { cpx_per_v1: '{"k":"30"}' }; _.set({ PREAD: false }); _.perLoad(FX.DAY0, FX.TODAY); out.ls_read = _.get().PER; reset(); LS = null;
    // ── the sums (₹ / $) ──
    out.sums = {};
    for (const cur of ['INR', 'USD']) { CURV = cur; const s14 = _.sums(...R['14']), s7 = _.sums(...R['7']), sy = _.sums(...R.yday);
      out.sums[cur] = { a14: s14['Alpha App'], b14: s14['Beta App'], c14: s14['Gamma App'], e7: s7['Epsilon App'], a7: s7['Alpha App'], ay: sy['Alpha App'], memo: _.sums(...R['14']) === s14 }; }
    CURV = 'INR';
    // ── the default view: the pointer only (no file) ──
    reset(); CPX.paint(); await tick();
    const H0 = SCREEN.innerHTML;
    out.def = { loads: LOADS.slice(), rows: _.rows(...R['14']).map(rowJ), text: strip(H0), html_len: H0.length };
    out.def.order = [...H0.matchAll(/data-cpx-app="([^"]+)"/g)].map(m => m[1]);
    out.def.gap_head = H0.includes('>Ads to pay back</div><div>Since</div>'); out.def.gap_tile = H0.includes('<div class="cpx-k">Ads to pay back</div>');
    out.def.hostile_raw = H0.includes('<img src=x onerror'); out.def.hostile_esc = H0.includes('&lt;img src=x onerror=alert(1)&gt;Zeta');
    CURV = 'USD'; out.def_usd = { rows: _.rows(...R['14']).map(rowJ), text: strip((CPX.paint(), SCREEN.innerHTML)) }; CURV = 'INR';
    // ── another period: cpi.json.gz (⏳ while it loads, then judged by the page) ──
    LOADS = []; _.set({ PER: '7' }); CPX.paint(); out.p7_wait = { text: strip(SCREEN.innerHTML), rows: _.rows(...R['7']).map(rowJ) }; await tick(); await tick();
    out.p7 = { loads: LOADS.slice(), rows: _.rows(...R['7']).map(rowJ) };
    out.pdec = _.rows('2025-12-01', '2025-12-31').map(rowJ);
    out.pfeb = _.rows('2026-02-01', '2026-02-28').map(rowJ);
    out.pyday = _.rows(...R.yday).map(rowJ);
    CURV = 'USD'; out.pdec_usd = _.rows('2025-12-01', '2025-12-31').map(rowJ); CURV = 'INR';
    out.p14_from_file = _.rows(...R['14']).map(rowJ);            // the default view still the pointer's (file loaded)
    // normal(): a settled episode never gives the normal; an episode closed by the period's end neither
    const A = _.ALLF.raw.apps[ID.a];
    out.normal = { settled: _.normal('CPI', [{ fam: 'CPI', opened: '2026-03-01', closed: '2026-03-28', why: 'settled', c: '2026-02-20', base: 99 }], A, '2026-03-15', '2026-03-20'),
      open: _.normal('CPI', [{ fam: 'CPI', opened: '2026-03-01', closed: null, why: null, c: '2026-02-20', base: 33 }], A, '2026-03-15', '2026-03-20'),
      closed: _.normal('CPI', [{ fam: 'CPI', opened: '2026-03-01', closed: '2026-03-18', why: 'recovered', c: '2026-02-20', base: 33 }], A, '2026-03-15', '2026-03-20'),
      later: _.normal('CPI', [{ fam: 'CPI', opened: '2026-03-25', closed: null, why: null, c: '2026-03-20', base: 33 }], A, '2026-03-15', '2026-03-20'),
      h: _.normal('ECPM', [], A, '2026-02-01', '2026-02-28'), after_t: _.normal('ECPM', [], A, FX.TODAY, FX.TODAY) };
    out.judge = { line: _.judge([{ fam: 'ROAS_C0', tier: 'LINE', c: '2026-03-01', closed: null }], '2026-03-15', '2026-03-28'),
      two: _.judge([{ fam: 'CPI', tier: 'WATCH', c: '2026-03-01', closed: null }, { fam: 'ROAS_G', tier: 'ALERT', c: '2026-03-12', closed: null }, { fam: 'GAP', tier: 'ALERT', c: '2026-03-05', closed: '2026-03-10' }], '2026-03-01', '2026-03-28'),
      fixed: _.judge([{ fam: 'GAP', tier: 'ALERT', c: '2026-03-05', opened: '2026-03-07', closed: '2026-03-10' }, { fam: 'ECPM', tier: 'WATCH', c: '2026-03-02', opened: '2026-03-04', closed: '2026-03-08' }], '2026-03-01', '2026-03-28'),
      late: _.judge([{ fam: 'CPI', tier: 'ALERT', c: '2026-03-20', opened: '2026-03-30', closed: null }], '2026-03-01', '2026-03-28') };
    // the footer's "Not linked spend" follows the picked period (per-day arrays + the store ids' runs of days); the old one-total shape stays as it was
    const U0 = FX.DATA.cpi.unlinked;
    FX.DATA.cpi.unlinked = { d0: '2026-03-20', inr: Array(9).fill(100), usd: Array(9).fill(1), n: 2, runs: [[[0, 8]], [[5, 8]]] };
    const foot = (per, f, t) => { _.set({ PER: per, PF: f || '', PTO: t || '' }); CPX.paint(); const m = strip(SCREEN.innerHTML).match(/Not linked spend:[^—]*—/); return m ? m[0] : null; };
    reset(); out.foot = { d14: foot('14'), d7: foot('7'), cus: foot('cus', '2026-03-20', '2026-03-24'), cus_late: foot('cus', '2026-03-26', '2026-03-28'),
      yday: foot('yday'), before: foot('cus', '2025-11-01', '2025-11-30'), all: foot('all') };
    CURV = 'USD'; out.foot.d7_usd = foot('7'); CURV = 'INR';
    FX.DATA.cpi.unlinked = { d0: 'junk', inr: [1, 2], n: 1 }; out.foot.junk = foot('14');
    FX.DATA.cpi.unlinked = U0; reset(); out.foot.old_shape = foot('7'); await tick(); await tick();    // (the loads these paints started settle here)
    // the all file fails: the default view keeps working; another period says so + Try again
    reset(); FAIL.add('cpi.json.gz'); _.set({ PER: '30' }); CPX.paint(); await tick(); await tick(); CPX.paint();
    out.all_fail = { text: strip(SCREEN.innerHTML), retry: SCREEN.innerHTML.includes('data-cpx-allretry') };
    FAIL.delete('cpi.json.gz'); LOADS = [];
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-allretry]' ? {} : null } }); await tick(); await tick();
    out.all_retry = { loads: LOADS.slice(), wait: _.rows(...R['30']).some(r => r.wait) };
    // ── the details: a tap opens one row (one at a time), its file loads, every tab ──
    reset(); CPX.paint(); LOADS = [];
    const tap = (sel) => SCREEN._on.click[0]({ target: { closest: s => s === sel ? { dataset: sel.startsWith('[data-cpx-app') ? { cpxApp: tapId } : sel.startsWith('[data-cpx-tab') ? { cpxTab: tapTab } : {} } : null } });
    let tapId = ID.a, tapTab = 'ch';
    tap('[data-cpx-app]'); out.open1 = { open: _.get().OPEN, wait: strip(SCREEN.innerHTML).includes('⏳ Loading…'), loads: LOADS.slice() };
    await tick(); await tick(); CPX.paint();
    const det = h => { const i = h.indexOf('class="cpx-det"'); return i < 0 ? '' : h.slice(i); };
    out.tabs = {};
    for (const [k] of [['ch'], ['dw'], ['cc'], ['cp'], ['ek'], ['lm'], ['hi']]) { tapTab = k; tap('[data-cpx-tab]'); const h = det(SCREEN.innerHTML); out.tabs[k] = { text: strip(h), html: h.length, err: h.includes('padha nahi ja saka') }; }
    tapTab = 'ch'; tap('[data-cpx-tab]');
    out.tabs.ch.svgs = (SCREEN.innerHTML.match(/<svg class="cpx-svg"/g) || []).length;
    out.tabs.ch.labels = [...SCREEN.innerHTML.matchAll(/class="cpx-(?:pt|nt)"[^>]*>([^<]+)</g)].map(m => m[1]);
    out.chd = Object.keys(_.CHD);
    const F = _.FILES['cpi_' + KEY.a + '.json.gz'].raw;
    out.series = _.series(F, '2026-03-01', '2026-03-28', 'CPI').map(p => [p.x, p.v, p.n]);
    out.series_usd = (CURV = 'USD', _.series(F, '2026-03-20', '2026-03-28', 'CPI').map(p => [p.x, p.v, p.n])); CURV = 'INR';
    const rA = _.rows(...R['14']).find(r => r.id === ID.a);
    out.verdict = strip(_.verdict(rA)); out.money = strip(_.moneyLine(rA));
    // ads to pay back one install: the same number in ₹ and $ (USD spend either way), and the sentence when GAP is the alarm
    const gapIn = _.sums(...R['14'])['Alpha App'].gap; CURV = 'USD'; const gapUs = _.sums(...R['14'])['Alpha App'].gap, nowG = _.now3(_.rows(...R['14']).find(r => r.id === ID.a)).GAP; CURV = 'INR';
    out.gap = { in: gapIn, us: gapUs, now: nowG, verdict: strip(_.verdict(Object.assign({}, rA, { fam: 'GAP', st: 'alarm', since: '2026-03-12', sinceOpen: true }))) };
    const dr = _.dayRows(rA, F); out.day = { n: dr.length, first: dr.slice(0, 4).map(z => [z.x, z.nf, z.spi, z.n, z.ro]), t: dr.find(z => z.x === FX.T), gap_nf: dr[0].gap };
    { // a country's "—": its own cause (the last 14 days, one synthetic line per cause)
      const N = F.d.sp_inr.length, line = (cc, g) => ({ cc, from: F.day0, ep: [], d: Object.fromEntries(['sp_inr', 'sp_usd', 'dl', 'rev', 'imp'].map(k => [k, Array.from({ length: N }, (_x, i) => (i < N - 14 ? null : g(i - (N - 14))[k]))])) });
      const pay = { sp_inr: 100, sp_usd: 1, dl: 10 }, ad = { rev: 1, imp: 100 }, none = { rev: null, imp: null }, nopay = { sp_inr: null, sp_usd: null, dl: null };
      const F1 = Object.assign({}, F, { ctys: [line('AA', () => ({ ...pay, ...none })), line('BB', i => (i < 7 ? { ...pay, ...none } : { ...nopay, ...ad })), line('CC', () => ({ ...pay, dl: 0, ...ad })),
        line('DD', () => ({ ...pay, ...ad, rev: 0 })), line('EE', () => ({ ...pay, sp_usd: 0, ...ad }))] });
      const h1 = _.ctyHtml(rA, F1), why = cc => [...h1.split('<tr>').find(r => r.includes('[' + cc + ']')).matchAll(/<small class="cpx-nv">([^<]+)<\/small>/g)].pop()[1];
      out.gap_why = { none: why('AA'), apart: why('BB'), noinst: why('CC'), norev: why('DD'), nosp: why('EE') }; }
    { const F0 = JSON.parse(JSON.stringify(F)); F0.d.rev[F0.d.rev.length - 1] = null; out.gap.no_rev = _.dayRows(rA, F0).find(z => z.x === FX.T).gap;
      out.gap.no_rev_title = _.dayHtml(rA, F0).includes('title="us din spend, installs ya AdMob kamai nahi"'); }
    { // ❓ eCPM kyun: the first session / returning days after the nvr file's final till (notes.nvr_till, GA4_FINAL_DAYS 7:
      // today − 7) are in it, said not final; a final till at t (the rollback) or none (a file before it): no such line
      const T0 = _.get().TAB, nt0 = F.notes.nvr_till, ek = till => { if (till === undefined) delete F.notes.nvr_till; else F.notes.nvr_till = till;
        _.set({ TAB: 'ek' }); const h = strip(_.tabBody(rA)), i = h.indexOf('⏳ First session'); return i < 0 ? '' : h.slice(i, h.indexOf('hain.', i) + 5); };
      out.ek_nf = { f7: ek('2026-03-23'), old: ek('2026-03-28'), early: ek('2026-02-01'), none: ek(undefined) };
      if (nt0 === undefined) delete F.notes.nvr_till; else F.notes.nvr_till = nt0; _.set({ TAB: T0 }); }
    tapTab = 'dw'; tap('[data-cpx-tab]'); const n30 = (det(SCREEN.innerHTML).match(/<tr/g) || []).length;
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-more]' ? {} : null } }); const n60 = (det(SCREEN.innerHTML).match(/<tr/g) || []).length;
    out.day.rows = [n30, n60, _.get().DN];
    // a second row: the first closes (one open at a time), its tab back to Chart
    tapId = ID.b; tap('[data-cpx-app]'); out.open2 = { open: _.get().OPEN, tab: _.get().TAB, dets: (SCREEN.innerHTML.match(/class="cpx-det"/g) || []).length };
    tap('[data-cpx-app]'); out.close = { open: _.get().OPEN, dets: (SCREEN.innerHTML.match(/class="cpx-det"/g) || []).length };
    // file states of the details: failed → ⚠️ + Try again; the retry loads again; a file of another key is refused; no key
    reset(); FAIL.add('cpi_' + KEY.c + '.json.gz'); _.set({ OPEN: ID.c }); CPX.paint(); await tick(); await tick(); CPX.paint();
    out.app_fail = { text: strip(det(SCREEN.innerHTML)), retry: SCREEN.innerHTML.includes('data-cpx-retry="cpi_' + KEY.c + '.json.gz"') };
    FAIL.delete('cpi_' + KEY.c + '.json.gz'); LOADS = [];
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-retry]' ? { dataset: { cpxRetry: 'cpi_' + KEY.c + '.json.gz' } } : null } }); await tick(); await tick(); CPX.paint();
    out.app_retry = { loads: LOADS.slice(), ok: !strip(det(SCREEN.innerHTML)).includes('⚠️') };
    reset(); const fz = FX.FILES['cpi_' + KEY.z + '.json.gz']; FX.FILES['cpi_' + KEY.z + '.json.gz'] = Object.assign({}, fz, { key: 'ffffffffffff' });
    _.set({ OPEN: ID.z }); CPX.paint(); await tick(); await tick(); CPX.paint(); out.wrong_key = strip(det(SCREEN.innerHTML)); FX.FILES['cpi_' + KEY.z + '.json.gz'] = fz;
    reset(); const pz = FX.DATA.cpi.apps[ID.z]; FX.DATA.cpi.apps[ID.z] = Object.assign({}, pz, { key: 'NOT-HEX', file: '../x.json.gz' });
    _.set({ OPEN: ID.z }); LOADS = []; CPX.paint(); out.bad_key = { text: strip(det(SCREEN.innerHTML)), loads: LOADS.slice() }; FX.DATA.cpi.apps[ID.z] = pz;
    // ── one app (classic APP / the hub's app page): only its row, its details open, no name beside the top bar's ──
    reset(); ctx.APP = 'Alpha App'; CPX.paint(); await tick(); await tick(); CPX.paint();
    out.one = { rows: (SCREEN.innerHTML.match(/data-cpx-app="/g) || []).length, open: _.get().OPEN, det: SCREEN.innerHTML.includes('class="cpx-det"'), name: SCREEN.innerHTML.includes('>Alpha App<'),
      sum: SCREEN.innerHTML.includes('id="cpx-sum"') };
    tapId = ID.a; tap('[data-cpx-app]'); out.one.after_tap = _.get().OPEN;
    ctx.APP = 'Nope App'; CPX.paint(); out.one.none = strip(SCREEN.innerHTML); ctx.APP = '';
    // ── keep(): the tapped row back to its place (1280 and 375 px; the phone takes a Back step) ──
    // (the row above the tapped one closes: the tapped row would move up 120 px — keep() scrolls it back; the page's height
    // is held through the repaint)
    out.keep = {};
    for (const w of [1280, 375]) { reset(); ctx.window.innerWidth = w; _.set({ OPEN: ID.a }); CPX.paint(); SCROLL = []; PUSHED = []; DROPPED = [];
      const ROW = { getBoundingClientRect: () => ({ top: _.get().OPEN === ID.a ? 500 : 380 }) }; SCREEN.querySelector = s => s === '[data-cpx-app="' + ID.c + '"]' ? ROW : null;
      let held = null; const p0 = SCREEN.style.minHeight;
      tapId = ID.c; const paint0 = CPX.paint;
      tap('[data-cpx-app]');
      out.keep[w] = { dy: SCROLL.slice(), open: _.get().OPEN, held: SCREEN.style.minHeight, before: p0, pushed: PUSHED.slice() };
      SCROLL = []; tap('[data-cpx-app]'); out.keep[w].close = { open: _.get().OPEN, dy: SCROLL.slice(), dropped: DROPPED.slice() };
      SCREEN.querySelector = () => null; void held; void paint0; }
    // a phone: opening a row from none takes one Back step (the Back closes it); a desktop never
    for (const w of [375, 1280]) { reset(); ctx.window.innerWidth = w; CPX.paint(); PUSHED = []; tapId = ID.c; tap('[data-cpx-app]'); out.keep['push_' + w] = PUSHED.slice(); }
    ctx.window.innerWidth = 1280;
    // ── the period select / month mover through the screen's own handlers ──
    reset(); CPX.paint();
    SCREEN._on.change[0]({ target: { value: '60', closest: s => s === '[data-cpx-sel]' ? {} : null } }); out.sel = _.get().PER;
    SCREEN._on.change[0]({ target: { value: '999', closest: s => s === '[data-cpx-sel]' ? {} : null } }); out.sel_bad = _.get().PER;
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-per]' ? { dataset: { cpxPer: 'mon:2026-02' } } : null } }); out.mon = [_.get().PER, _.rng()];
    SCREEN._on.change[0]({ target: { value: '2026-03-02', closest: s => s === '[data-cpx-pf]' ? {} : null } }); out.cus = [_.get().PER, _.rng()];
    out.mover = [...SCREEN.innerHTML.matchAll(/data-cpx-per="([^"]+)"/g)].map(m => m[1]);
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-roas]' ? {} : null } }); out.roas_link = SHOWN.slice();
    // ── outside the screen: the nav count, the Alerts note, the hub card ──
    reset(); out.alarmN = CPX.alarmN(); out.note = CPX.alertNote(); ctx.APP = 'Beta App'; out.note_beta = CPX.alertNote(); out.alarmN_beta = CPX.alarmN(); ctx.APP = '';
    out.card = { a: CPX.card('Alpha App'), b: CPX.card('Beta App'), c: CPX.card('Gamma App'), d: CPX.card('Delta App'), none: CPX.card('Nope App') };
    // ── the developer copy: nothing ──
    ctx.window.__DEV_VIEW__ = true; reset(); CPX.paint();
    out.dev = { ptr: CPX.ptr(), html: SCREEN.innerHTML, n: CPX.alarmN(), note: CPX.alertNote(), card: CPX.card('Alpha App') }; ctx.window.__DEV_VIEW__ = false;
    // ── no pointer / a bad pointer ──
    const P0 = ctx.DATA.cpi; ctx.DATA.cpi = undefined; reset(); CPX.paint(); out.no_ptr = { ptr: CPX.ptr(), text: strip(SCREEN.innerHTML), n: CPX.alarmN(), card: CPX.card('Alpha App') };
    ctx.DATA.cpi = Object.assign({}, P0, { v: 2 }); out.bad_v = CPX.ptr(); ctx.DATA.cpi = Object.assign({}, P0, { apps: [] }); out.bad_apps = CPX.ptr();
    await tick(); await tick(); ctx.DATA.cpi = Object.assign({}, P0, { file: '../evil.json.gz' }); reset(); LOADS = []; _.set({ PER: '30' }); CPX.paint(); await tick(); out.bad_file = { loads: LOADS.slice(), text: strip(SCREEN.innerHTML) };
    ctx.DATA.cpi = P0;
    // the whole screen's classes: cpx- only (+ the page's card)
    reset(); _.set({ OPEN: ID.a }); CPX.paint(); await tick(); await tick(); const all = []; for (const k of ['ch', 'dw', 'cc', 'cp', 'ek', 'lm', 'hi']) { _.set({ TAB: k }); CPX.paint(); all.push(SCREEN.innerHTML); }
    out.classes = [...new Set(all.join('').match(/class="[^"]*"/g).flatMap(c => c.slice(7, -1).split(/\s+/)).filter(Boolean))];
    out.ids = [...new Set(all.join('').match(/\sid="[^"]*"/g).map(c => c.trim()))];
    out.bad_words = ['undefined', 'NaN', '[object Object]', 'Infinity'].filter(w => all.concat([H0]).some(h => strip(h).includes(w)));
    // ── review round (owner decisions D1–D4 + the minors) ──
    const det2 = h => { const i = h.indexOf('class="cpx-det"'); return i < 0 ? '' : h.slice(i); };
    const paintP = async (o) => { reset(); _.set(o); CPX.paint(); await tick(); await tick(); CPX.paint(); return strip(SCREEN.innerHTML); };
    const rowT = (txt, nm) => { const i = txt.indexOf(nm); return i < 0 ? '' : txt.slice(i, i + 230); };
    // D1: a settled episode counts as open until its close — B on [opened, closed), then H; skipped only when closed by the period's end
    await paintP({ PER: '7' });
    const A1 = _.ALLF.raw.apps[ID.a], se = (closed) => [{ fam: 'CPI', opened: '2026-03-01', closed, why: 'settled', c: '2026-02-20', base: 99 }];
    out.d1 = { open: _.normal('CPI', se('2026-03-28'), A1, '2026-03-15', '2026-03-20'), on_close: _.normal('CPI', se('2026-03-20'), A1, '2026-03-15', '2026-03-20'),
      closed: _.normal('CPI', se('2026-03-18'), A1, '2026-03-15', '2026-03-20') };
    // D2: money ONLY from the D0 ROAS episodes — an AdMob install-day (ROAS_C0) alarm and a pointer number of that line give none
    reset(); const gA = FX.FILES['cpi.json.gz'].apps[ID.c].ep, gF = FX.FILES['cpi_' + KEY.c + '.json.gz'].ep, lB = FX.DATA.cpi.apps[ID.b].lost;
    FX.FILES['cpi.json.gz'].apps[ID.c].ep = [['ROAS_C0', 'DRIFT', 'ALERT', '2026-03-10', '2026-03-14', null, null, 0.5]];
    FX.FILES['cpi_' + KEY.c + '.json.gz'].ep = [{ kind: 'app', id: ID.c, app: ID.c, fam: 'ROAS_C0', opener: 'DRIFT', tier: 'ALERT', c: '2026-03-10', opened: '2026-03-14', closed: null, why: null, base: 0.5 }];
    FX.DATA.cpi.apps[ID.b].lost = { inr: 999, usd: 12, from: '2026-03-12', fam: 'ROAS_C0', sc: { inr: 999, usd: 12 } };
    { const z = FX.DATA.cpi.day0; FX.DATA.cpi.day0 = '2026-02-10';   // a company whose first day is after last year
      out.late = { r: [_.rng('lastyear'), _.rng('year')], cc: await paintP({ PER: 'lastyear', OPEN: ID.a, TAB: 'cc' }), cp: await paintP({ PER: 'lastyear', OPEN: ID.a, TAB: 'cp' }) }; FX.DATA.cpi.day0 = z; }
    const t2 = await paintP({ PER: '7', OPEN: ID.c }); const g2 = _.rows(..._.rng('7')).find(r => r.id === ID.c), b2 = _.rows(..._.rng('14')).find(r => r.id === ID.b);
    out.d2 = { gamma: { st: g2.st, lost: g2.lost }, beta_def: b2.lost, sum: (t2.match(/Money lost: [^·]*/) || [''])[0].trim(), money_line: _.moneyLine(g2) };
    FX.FILES['cpi.json.gz'].apps[ID.c].ep = gA; FX.FILES['cpi_' + KEY.c + '.json.gz'].ep = gF; FX.DATA.cpi.apps[ID.b].lost = lB;
    // D3: All time / an early Custom / a period before H exists never turns every app "New"; the cell says which normal it is
    const t3a = await paintP({ PER: 'all' }), r3a = by_id(_.rows(..._.rng('all')));
    const t3b = await paintP({ PER: 'cus', PF: '2025-10-01', PTO: '2025-11-15' }), r3b = by_id(_.rows(..._.rng('cus', '2025-10-01', '2025-11-15')));
    const t3c = await paintP({ PER: 'cus', PF: '2025-10-01', PTO: '2025-10-20' }), r3c = by_id(_.rows(..._.rng('cus', '2025-10-01', '2025-10-20')));
    out.d3 = { all: { st: Object.fromEntries(Object.entries(r3a).map(([k, v]) => [k, v.st])), nrm: r3a[ID.c].nrm, a: r3a[ID.a].nrm, cell: rowT(t3a, 'Gamma App'), verdict: strip(_.verdict(r3a[ID.c])) },
      early: { st: Object.fromEntries(Object.entries(r3b).map(([k, v]) => [k, v.st])), nrm: r3b[ID.c].nrm, cell: rowT(t3b, 'Gamma App') },
      pre: { st: Object.fromEntries(Object.entries(r3c).map(([k, v]) => [k, v.st])), cell: rowT(t3c, 'Gamma App'), verdict: strip(_.verdict(r3c[ID.c])) },
      h: _.hLvl([null, null, 5, 6], '2025-10-01', '2025-10-01', '2025-10-04', 1), h0: _.hLvl([5, 6, 7, 8], '2025-10-01', '2025-10-03', '2025-10-04', 1),
      h_none: _.hLvl([null, null], '2025-10-01', '2025-10-01', '2025-10-02', 1), h_after: _.hLvl([5, 6, 7], '2025-10-01', '2025-10-09', '2025-10-10', 1) };
    // years: the period line / spans never print a date from another year without its year (reference year = the alarm's data day)
    const pdOf = h => ((h.match(/class="cpx-pd">([^<]*)/) || [])[1] || '').replace(/ · $/, '');
    reset(); _.set({ PER: 'all' }); CPX.paint(); const yAll = pdOf(SCREEN.innerHTML);
    reset(); _.set({ PER: 'cus', PF: '2025-12-20', PTO: '2026-01-06' }); CPX.paint(); const yCus = pdOf(SCREEN.innerHTML);
    reset(); _.set({ PER: 'mon:2025-12' }); CPX.paint(); const yMon = pdOf(SCREEN.innerHTML);
    reset(); _.set({ PER: 'cus', PF: '2026-02-03', PTO: '2026-02-03' }); CPX.paint(); const yOne = pdOf(SCREEN.innerHTML);
    reset(); _.set({ PER: '14' }); CPX.paint(); const y14 = pdOf(SCREEN.innerHTML);
    out.yr = { all: yAll, cus: yCus, mon: yMon, one: yOne, d14: y14,
      rg: [_.rg('2025-03-01', '2025-03-31'), _.rg('2026-03-01', '2026-03-10'), _.rg('2025-12-23', '2026-01-05'), _.rg('2026-03-04', '2026-03-04'), _.rg('2025-03-04', '2025-03-04'), _.rg('2026-03-01', '2026-03-10', true)],
      fd: [_.fd('2026-03-04'), _.fd('2025-03-04')] };
    // D4: a period that runs past t counts D0 ROAS on the days ≤ t only and says "till <t>"; one with no final day says so
    const sTm = _.sums(..._.rng('tm'))['Alpha App'], sTd = _.sums(..._.rng('today'))['Alpha App'], s14 = _.sums(..._.rng('14'))['Alpha App'];
    const t4 = await paintP({ PER: 'tm' }), t4n = await paintP({ PER: 'today' }), t4d = await paintP({ PER: '14' });
    out.d4 = { tm: { roas: sTm.roas, till: sTm.till, nf: sTm.nf, sp1: sTm.sp1 }, today: { roas: sTd.roas, till: sTd.till, nf: sTd.nf }, d14: { till: s14.till, nf: s14.nf },
      text_tm: rowT(t4, 'Alpha App'), text_today: rowT(t4n, 'Alpha App'), till_in_14: rowT(t4d, 'Alpha App').includes('till 28 Mar') };
    // since: "N din se" only while the since-episode is open at the period's end; else its span
    const t5 = await paintP({ PER: 'cus', PF: '2025-12-01', PTO: '2025-12-31' }), r5 = by_id(_.rows(..._.rng('cus', '2025-12-01', '2025-12-31')))[ID.a];
    const t5o = await paintP({ PER: 'cus', PF: '2025-12-01', PTO: '2025-12-10' }), r5o = by_id(_.rows(..._.rng('cus', '2025-12-01', '2025-12-10')))[ID.a];
    out.since = { closed: { since: r5.since, open: r5.sinceOpen, to: r5.sinceTo, text: rowT(t5, 'Alpha App'), din: t5.includes('din se'), verdict: strip(_.verdict(r5)) },
      open_at_b: { open: r5o.sinceOpen, text: rowT(t5o, 'Alpha App'), verdict: strip(_.verdict(r5o)) } };
    reset(); const pG = FX.DATA.cpi.apps[ID.c]; FX.DATA.cpi.apps[ID.c] = Object.assign({}, pG, { st: 'alarm', since: '2026-03-20', open: [] });   // a closed alarm the pointer still shows
    CPX.paint(); out.since.def_closed = { text: rowT(strip(SCREEN.innerHTML), 'Gamma App'), n: CPX.alarmN() }; FX.DATA.cpi.apps[ID.c] = pG;
    // the pointer's lost.sc is the default view's "since c" line
    reset(); const pA = FX.DATA.cpi.apps[ID.a]; FX.DATA.cpi.apps[ID.a] = Object.assign({}, pA, { lost: Object.assign({}, pA.lost, { sc: { inr: 111111, usd: 1333.33 } }) });
    CPX.paint(); out.sc = strip(SCREEN.innerHTML).includes('since 10 Mar: ≈₹1.1 L'); FX.DATA.cpi.apps[ID.a] = pA;
    // the nav badge / Alerts note: an OPEN ALERT episode in the pointer counts; a closed one the window still touches does not
    reset(); const pB = FX.DATA.cpi.apps[ID.b]; FX.DATA.cpi.apps[ID.c] = Object.assign({}, pG, { st: 'alarm', since: '2026-03-20', open: [] });
    out.alarm0 = CPX.alarmN(); FX.DATA.cpi.apps[ID.b] = Object.assign({}, pB, { open: pB.open.concat([['ROAS_G', 'SUDDEN', 'ALERT', '2026-03-20', '2026-03-23', 0.3]]) });
    out.alarm1 = { n: CPX.alarmN(), note: CPX.alertNote() }; ctx.APP = 'Beta App'; out.alarm1.note_beta = CPX.alertNote(); ctx.APP = ''; FX.DATA.cpi.apps[ID.b] = pB; FX.DATA.cpi.apps[ID.c] = pG;
    // Loss math: the AdMob baseline by the same normal rule (open at the end, else H the day before / the first known inside); Ratio right after Month
    const lm = async (o) => strip(det2(await (async () => { await paintP(Object.assign({ OPEN: ID.a, TAB: 'lm' }, o)); return SCREEN.innerHTML; })()));
    out.lm = { feb: await lm({ PER: 'mon:2026-02' }), early: await lm({ PER: 'cus', PF: '2025-10-01', PTO: '2025-12-31' }), def: await lm({ PER: '14' }) };
    out.lm_head = SCREEN.innerHTML.includes('<th>Month</th><th>Ratio</th><th>Days</th>');
    // the history's money: D0 ROAS episodes only
    out.hist = await lm({ PER: '14', TAB: 'hi' });
    // ── 🌍 the Chart tab's country picker: All countries first (the app's three charts), then the file's countries by the
    // period's spend share; a country = the SAME three charts from its own lines; remembered per app (lazy, try/catch) ──
    reset(); LS = {}; _.set({ OPEN: ID.a, TAB: 'ch', CTY: null }); CPX.paint(); await tick(); await tick(); CPX.paint();
    const chOf = () => { const h = det2(SCREEN.innerHTML); return { opts: [...h.matchAll(/<option value="([^"]*)"( selected)?>([^<]*)</g)].map(m => [m[1], !!m[2], m[3]]),
      titles: [...h.matchAll(/class="cpx-tt">([^<]+)</g)].map(m => m[1]), labels: [...h.matchAll(/class="cpx-(?:pt|nt)"[^>]*>([^<]+)</g)].map(m => m[1]),
      svgs: (h.match(/<svg class="cpx-svg"/g) || []).length, shade: (h.match(/class="cpx-sw2"/g) || []).length + (h.match(/class="cpx-sb"/g) || []).length, text: strip(h) }; };
    const Fa = _.FILES['cpi_' + KEY.a + '.json.gz'].raw, rA2 = _.rows(...R['14']).find(r => r.id === ID.a), US = Fa.ctys.find(c => c.cc === 'US');
    out.cty = { all: chOf(), list: _.ctyList(rA2, Fa).map(z => [z.c.cc, z.sh]), ls_read: LS.cpx_cty_v1 === undefined };
    const pickC = v => SCREEN._on.change[0]({ target: { value: v, closest: s => s === '[data-cpx-cty]' ? {} : null } });
    pickC('US'); out.cty.us = chOf(); out.cty.ls = LS.cpx_cty_v1;
    // hand math: the 14-day sums of the country's own arrays
    const hand = (keys, x, fn) => { const i1 = Math.round((Date.parse(x) - Date.parse(US.from)) / 864e5); const s = {}; keys.forEach(k => { s[k] = 0; }); for (let i = i1 - 13; i <= i1; i++) for (const k of keys) { const v = US.d[k][i]; if (v == null) return null; s[k] += v; } return fn(s); };
    out.cty.us_roas = _.cSeries(US, '2026-03-20', '2026-03-28', 'ROAS_G').map(p => [p.x, p.v, p.n, hand(['r0', 'sp_usd'], p.x, s => s.r0 / s.sp_usd)]);
    out.cty.us_cpi = _.cSeries(US, '2026-03-27', '2026-03-28', 'CPI').map(p => [p.x, p.v, p.n, hand(['sp_inr', 'dl'], p.x, s => s.sp_inr / s.dl)]);
    out.cty.us_ecpm = _.cSeries(US, '2026-03-28', '2026-03-28', 'ECPM').map(p => [p.x, p.v, p.n, hand(['rev', 'imp'], p.x, s => s.rev / s.imp * 1000)]);
    CURV = 'USD'; out.cty.us_cpi_usd = _.cSeries(US, '2026-03-28', '2026-03-28', 'CPI').map(p => [p.x, p.v, p.n, hand(['sp_usd', 'sp_inr', 'dl'], p.x, s => [s.sp_usd / s.dl, 20 * s.sp_usd / s.sp_inr])]); CURV = 'INR';
    pickC('BR'); out.cty.br = chOf();                                          // no country D0 in this build: a note, never a 0 chart
    pickC('ZZ'); out.cty.bad = _.get().CTY[ID.a];                             // a code the file does not have: refused
    pickC(''); out.cty.back = chOf(); out.cty.ls2 = LS.cpx_cty_v1;
    // remembered per app: read once (a fresh viewer), a code the file lost → All countries; a throwing storage is harmless
    LS = { cpx_cty_v1: JSON.stringify({ [ID.a]: 'IN', [ID.b]: 'XX' }) }; _.set({ CTY: null });
    const Fb = Fa; out.cty.read = [_.ctyOf(ID.a, _.ctyList(rA2, Fa)), _.ctyOf(ID.b, _.ctyList(rA2, Fb))];
    LS_THROW = true; _.set({ CTY: null }); CPX.paint(); out.cty.throw = { titles: chOf().titles, err: chOf().text.includes('padha nahi') }; pickC('US'); out.cty.throw.after = chOf().titles; LS_THROW = false; LS = null;
    // keep(): the picker back in its place after the repaint (the charts above it never move it)
    reset(); _.set({ OPEN: ID.a, TAB: 'ch', CTY: {} }); CPX.paint(); await tick(); await tick(); CPX.paint(); SCROLL = [];
    let n0 = 0; SCREEN.querySelector = s => s === '[data-cpx-cty]' ? { getBoundingClientRect: () => ({ top: n0++ ? 452 : 400 }) } : null;
    pickC('US'); out.cty.keep = { dy: SCROLL.slice(), cty: _.get().CTY[ID.a] }; SCREEN.querySelector = () => null;
    // an app whose file has no country: no picker, the three charts as before
    reset(); _.set({ OPEN: ID.a, TAB: 'ch' }); CPX.paint(); await tick(); await tick(); const Fn = _.FILES['cpi_' + KEY.a + '.json.gz'].raw; Fn.ctys = []; CPX.paint(); out.cty.none = chOf();
    _.set({ CTY: {} });   // the blocks below start from All countries (the picker remembered US above)
    // ── 📈 the three charts move together (owner, 7 Nov: "koi ak chart pe arrow kru to vo data baki ke dono chart me bhi same
    // period ka data selct ho"): the pointer over / a tap on ANY chart of a set → the rule + the tooltip on every chart of that set
    // at the SAME 14-day window, matched by its end date; leaving → none; a chart outside a set as before; nothing touched while
    // the pointer stays inside one day, and a tip rebuilt only when its day changed ──
    const PM = SCREEN._on.pointermove[0], PL = SCREEN._on.pointerleave[0], CK = SCREEN._on.click;
    const dom = (cw, cols) => { const R = miniDom(SCREEN.innerHTML); lay(R, cw, cols); SCREEN.querySelectorAll = s => R.querySelectorAll(s); SCREEN.querySelector = s => R.querySelector(s); return R; };
    const chs = R => R.querySelectorAll('svg[data-cpx-ch]');
    const snap = R => chs(R).map(v => { const tp = v.parentNode.querySelector('.cpx-tip'), rl = v.querySelector('.cpx-rule');
      return { id: v.getAttribute('data-cpx-ch'), on: !tp.hidden, win: tp.hidden ? null : ((tp._html.match(/^<b>([^<]*)<\/b>/) || [])[1] || ''), text: tp.hidden ? null : strip(tp._html),
        left: tp.hidden ? null : parseFloat(tp.style.left), w: v._r.width, rule: rl.getAttribute('visibility'), x: Math.round(+rl.getAttribute('x1') * 100) / 100, n: tp._n }; });
    // the pointer at a fraction f of chart k's width (its line the target); exp: each chart's own tooltip of that window (found by date)
    const at = (R, k, f) => { const v = chs(R)[k], r = v._r, c = _.CHD[v.getAttribute('data-cpx-ch')]; OPS.length = 0;
      PM({ target: v.querySelector('.cpx-ln') || v, clientX: r.left + f * r.width, clientY: r.top + 20 });
      const ops = OPS.join(''), i = Math.max(0, Math.min(c.N - 1, Math.round((f * c.W - c.Lm) / (c.W - c.Lm - c.Rm) * (c.N - 1)))), day = c.P[i].x;
      return { k, f, from: c.P[0].x, N: c.N, day, ops, s: snap(R), exp: chs(R).map(w => { const q = _.CHD[w.getAttribute('data-cpx-ch')], j = q.P.findIndex(p => p.x === day); return j < 0 ? null : strip(_.tipHtml(q, j)); }) }; };
    const sweep = R => chs(R).flatMap((v, k) => [0.25, 0.6, 0.95].map(f => at(R, k, f)));
    const syncSet = async cc => { reset(); _.set({ OPEN: ID.a, TAB: 'ch', CTY: cc ? { [ID.a]: cc } : {} }); CPX.paint(); await tick(); await tick(); CPX.paint(); };
    out.sync = {};
    for (const [cc, tag] of [['', 'all'], ['US', 'us'], ['BR', 'br']]) { await syncSet(cc);
      for (const [cw, cols, wt] of [[1000, 3, 'd'], [343, 1, 'm']]) { const R = dom(cw, cols); out.sync[tag + '_' + wt] = sweep(R);
        out.sync[tag + '_' + wt + '_titles'] = R.querySelectorAll('.cpx-tt').length; PL({}); out.sync[tag + '_' + wt + '_leave'] = snap(R); } }
    // a phone's tap: the finger lifted (pointerleave) and then the click (the screen's two click listeners); the details stay open
    await syncSet(''); { const R = dom(343, 1), v = chs(R)[1], r = v._r; PL({ pointerType: 'touch' });
      const ev = { target: v.querySelector('.cpx-ln'), clientX: r.left + 0.4 * r.width, clientY: r.top + 30 }; CK.forEach(f => f(ev));
      out.sync.tap = { s: snap(R), open: _.get().OPEN, tab: _.get().TAB, det: SCREEN.innerHTML.includes('class="cpx-det"') }; }
    // leaving onto a non-chart area of the screen (the gap of the set, the note under it) hides all of them
    { const R = dom(1000, 3); at(R, 0, 0.5); PM({ target: R.querySelector('.cpx-chs'), clientX: 500 }); out.sync.gap = snap(R);
      at(R, 2, 0.5); PM({ target: R.querySelector('.cpx-fn'), clientX: 40 }); out.sync.fn = snap(R); }
    // cheap: the pointer inside one day (the same chart, another chart of the set) touches nothing; the next day rebuilds the three
    // tips once, every box read before the first write and every tip's width before the first move; back after leaving: no rebuild
    { const R = dom(1000, 3), m1 = at(R, 0, 0.6), same = at(R, 0, 0.601), other = at(R, 1, 0.6), n1 = snap(R).map(z => z.n), next = at(R, 2, 0.7), n2 = snap(R).map(z => z.n);
      PL({}); const back = at(R, 0, 0.7);
      out.sync.cheap = { first: m1.ops, same: same.ops, other: other.ops, next: next.ops, back: back.ops, days: [m1.day, same.day, other.day, next.day, back.day], n1, n2, n3: snap(R).map(z => z.n), on: snap(R).map(z => z.on) }; }
    // made-up series that do NOT share their days: s2 starts 20 days later (no number in its first 14 days), s3 ends 20 days
    // earlier and has no point on its 11th day; a lone chart outside any set
    const S0 = '2026-01-05', ser = (a, b, v0, skip, nul) => { const o = []; for (let x = a; x <= b; x = addD(x, 1)) if (x !== skip) o.push({ x, v: nul && x <= nul ? null : v0 * (1 + (Date.parse(x) / 864e5 % 5) / 50), n: v0 }); return o; };
    const P1 = ser(S0, addD(S0, 59), 20), P2 = ser(addD(S0, 20), addD(S0, 59), 4, null, addD(S0, 33)), P3 = ser(S0, addD(S0, 39), 0.4, addD(S0, 10));
    SCREEN.innerHTML = `<div class="cpx-det"><div class="cpx-chs">${_.chart('cpx-s1', 'S1', P1, 'CPI', [], 'cpx-l1', null, 1)}${_.chart('cpx-s2', 'S2', P2, 'ECPM', [], 'cpx-l2', null, 1)}${_.chart('cpx-s3', 'S3', P3, 'ROAS_G', [], 'cpx-l3', null, 1)}</div>`
      + `<div class="cpx-x">${_.chart('cpx-o1', 'Lone', P1, 'CPI', [], 'cpx-l1', null, 1)}</div></div>`;
    { const R = dom(1000, 3), fx = (id, i) => { const c = _.CHD[id]; return (c.Lm + (c.W - c.Lm - c.Rm) * i / (c.N - 1)) / c.W; };
      const g = {}; for (const [nm, k, id, i] of [['s1_5', 0, 'cpx-s1', 5], ['s1_10', 0, 'cpx-s1', 10], ['s1_25', 0, 'cpx-s1', 25], ['s1_50', 0, 'cpx-s1', 50], ['s2_0', 1, 'cpx-s2', 0], ['s3_last', 2, 'cpx-s3', 38], ['lone_7', 3, 'cpx-o1', 7], ['s1_after_lone', 0, 'cpx-s1', 12]])
        g[nm] = at(R, k, fx(id, i));
      g.lone_tip = strip(_.tipHtml(_.CHD['cpx-o1'], 7)); g.N = ['cpx-s1', 'cpx-s2', 'cpx-s3', 'cpx-o1'].map(id => [_.CHD[id].P[0].x, _.CHD[id].N]); out.sync.syn = g; }
    SCREEN.querySelectorAll = () => []; SCREEN.querySelector = () => null; PL({}); reset();
    // ── 🕘 History · Levels (a synthetic level history on Alpha's file: sums from the fixture's closed forms) ──
    const T = FX.T;
    const FA = FX.FILES['cpi_' + KEY.a + '.json.gz'], sumOf = (f, a, b) => { const s = {}; for (const x of require(path.join(__dirname, 'cpx_fixture.js')).days(a, b)) { const m = FX.M.a(x);
      const add = (k, v) => { s[k] = (s[k] || 0) + v; };
      if (f === 'CPI') { add('sp_inr', m.sp); add('sp_usd', Math.round(m.sp * FX.fxd(x) * 100) / 100); add('inst', m.inst); }
      if (f === 'ECPM') { add('rev', Math.round(m.imp * m.ecpm / 1000 * 100) / 100); add('imp', m.imp); }
      if (f === 'ROAS_G') { add('d0_inr', Math.round(m.sp * m.d0 * 100) / 100); add('sp_inr', m.sp); } }
      return s; };
    const lvr = (o) => Object.assign({ id: 'L-0000000000', from: '2025-12-01', to: null, v: 1, days: null, sums: null, src: 'auto', ep: null, act: null, st: 'earlier', seen: '2026-03-30T05:22:00Z', rs: null, gone: null, rejected: null }, o);
    const cA = sumOf('CPI', '2026-02-24', '2026-03-09'), cF = sumOf('CPI', '2025-11-01', '2025-11-14'), eF = sumOf('ECPM', '2025-11-01', '2025-11-14'), rP = sumOf('ROAS_G', '2026-03-01', '2026-03-28');
    const tam = Object.assign({}, cF, { inst: cF.inst * 1.01 });
    FA.lv = { CPI: [
        lvr({ id: 'L-00000000a1', src: 'alarm', from: '2026-03-13', v: cA.sp_inr / cA.inst, days: ['2026-02-24', '2026-03-09'], sums: cA, st: 'now', ep: { opened: '2026-03-13', c: FX.C, why: null, opener: 'SUDDEN' } }),
        lvr({ id: 'L-00000000a2', src: 'accepted', from: '2026-01-10', to: '2026-03-12', v: 21, days: ['2025-12-14', '2026-01-10'], sums: null, st: 'rest', ep: { opened: '2025-11-15', old: 20 } }),
        lvr({ id: 'L-00000000a3', src: 'first', from: '2025-12-01', to: '2026-01-09', v: cF.sp_inr / cF.inst, days: ['2025-11-01', '2025-11-14'], sums: cF, st: 'earlier' }),
        lvr({ id: 'L-00000000a4', src: 'auto', from: '2025-11-20', to: '2025-11-30', v: tam.sp_inr / tam.inst, days: ['2025-11-01', '2025-11-14'], sums: tam, st: 'gone', gone: '2026-03-01T00:00:00Z' }),
        lvr({ id: 'L-00000000a5', src: 'manual', from: '2025-11-10', to: '2025-11-19', v: 19.5, days: null, sums: null, st: 'earlier', act: 'a-0000000000c1' })],
      ECPM: [lvr({ id: 'L-00000000e1', src: 'first', from: '2025-12-01', v: eF.rev / eF.imp * 1000, days: ['2025-11-01', '2025-11-14'], sums: eF, st: 'now' })],
      SPEND: [lvr({ id: 'L-00000000s1', src: 'first', from: '2025-12-01', v: 600, days: null, st: 'now' })] };
    FA.lp = [{ fam: 'ROAS_G', opened: '2026-03-14', day: '2026-03-20', why: 'money', v: rP.d0_inr / rP.sp_inr, days: ['2026-03-01', '2026-03-28'], sums: rP, old: 0.4, gap: { inr: 123456, usd: 1500 } }];
    FA.la = [{ id: 'a-0000000000c1', at: '2026-03-29T10:12:00Z', act: 'set', fam: 'CPI', from: '2025-11-10', value: 19.5, note: '<img src=x onerror=alert(2)>', st: 'applied' },
      { id: 'a-0000000000c2', at: '2026-03-29T10:13:00Z', act: 'rollback', fam: 'CPI', from: T, level: 'L-ffffffffff', st: 'bad', why: 'UnknownLevel' }];
    const POSTS = [], TOASTS = []; let ANS = null;
    ctx.bToast = m => { TOASTS.push(String(m)); }; ctx.confirm = () => true;
    ctx.fetch = async (u, o) => { const b = o && o.body ? JSON.parse(o.body) : null; if (o && o.method === 'POST') POSTS.push({ u, b });
      const a = ANS ? ANS(u, o, b) : { status: 404, j: null }; return { status: a.status, type: 'basic', json: async () => a.j }; };
    const settle = async () => { for (let i = 0; i < 6; i++) await tick(); };
    const lvTab = async (o) => { reset(); _.set(Object.assign({ OPEN: ID.a, TAB: 'hi', LVQ: { st: 'ok', admin: true, save: true, acts: [] }, PEND: [] }, o || {})); CPX.paint(); await settle(); CPX.paint(); await settle(); CPX.paint(); return det2(SCREEN.innerHTML); };
    const clickD = (sel, ds) => SCREEN._on.click[0]({ target: { closest: s => s === sel ? { dataset: ds || {} } : null } });
    // read-only (no API: GET answers 404) — the history, ✓ / ⚠, no buttons
    ANS = () => ({ status: 404, j: null });
    reset(); _.set({ OPEN: ID.a, TAB: 'hi', LVQ: { st: null, admin: false, save: false, acts: [] }, PEND: [] }); CPX.paint(); await settle(); CPX.paint(); await settle(); CPX.paint();
    const ro = det2(SCREEN.innerHTML);
    out.lv = { ro: { text: strip(ro), checks: (ro.match(/class="cpx-lvc"/g) || []).length, warn: (ro.match(/Day-wise ka jod is level se nahi milta/g) || []).length, typed: (ro.match(/>typed</g) || []).length,
      buttons: /data-cpx-lv(act|set|undo)=/.test(ro), q: _.LVQ().st, hostile_raw: ro.includes('<img src=x onerror=alert(2)>'), hostile_esc: ro.includes('&lt;img src=x onerror=alert(2)&gt;'),
      fams: [...ro.matchAll(/data-cpx-lvf="([^"]+)"/g)].map(m => m[1]), more: ro.includes('data-cpx-lvmore'), classes: [...new Set([...ro.matchAll(/class="([^"]+)"/g)].flatMap(m => m[1].split(/\s+/)))] } };
    ANS = () => ({ status: 403, j: { error: 'admin_only', msg: 'Sirf admin level badal sakta hai' } });
    reset(); _.set({ OPEN: ID.a, TAB: 'hi', LVQ: { st: null, admin: false, save: false, acts: [] }, PEND: [] }); CPX.paint(); await settle(); CPX.paint(); await settle(); CPX.paint();
    out.lv.ro403 = { q: _.LVQ().st, text: strip(det2(SCREEN.innerHTML)).includes('Sirf admin level badal sakta hai'), buttons: /data-cpx-lv(act|set|undo)=/.test(SCREEN.innerHTML) };
    // the checks against the fixture's hand math (₹ and $)
    const rowA3 = FA.lv.CPI[2]; CURV = 'INR'; out.lv.v_inr = _.lvV(FA, 'CPI', rowA3); out.lv.chk = _.lvCheck(FA, 'CPI', rowA3).k; CURV = 'USD'; out.lv.v_usd = _.lvV(FA, 'CPI', rowA3);
    out.lv.chk_tam = _.lvCheck(FA, 'CPI', FA.lv.CPI[3]).k; out.lv.chk_typed = _.lvCheck(FA, 'CPI', FA.lv.CPI[4]).k; out.lv.chk_e = _.lvCheck(FA, 'ECPM', FA.lv.ECPM[0]).k; CURV = 'INR';
    out.lv.v_ecpm = _.lvV(FA, 'ECPM', FA.lv.ECPM[0]);
    // admin: the buttons and every POST body
    const ACTION = (b) => Object.assign({ id: 'a-00000000ab' + String(POSTS.length).padStart(2, '0'), at: '2026-03-30T06:40:00Z', by: 'x@example.test' }, b);
    ANS = (u, o, b) => o && o.method === 'POST' ? { status: 200, j: { ok: true, action: ACTION(b), actions: [] } } : { status: 200, j: { actions: [], me: 'x', admin: true, server_save: true } };
    const adm = await lvTab();
    out.lv.adm = { set: adm.includes('data-cpx-lvset'), rollback: [...adm.matchAll(/data-cpx-lvact="rollback" data-cpx-lvid="([^"]+)"/g)].map(m => m[1]),
      reject: [...adm.matchAll(/data-cpx-lvact="reject" data-cpx-lvid="([^"]+)"/g)].map(m => m[1]), auto: adm.includes('data-cpx-lvact="auto"'),
      undo: [...adm.matchAll(/data-cpx-lvundo="([^"]+)"/g)].map(m => m[1]), fams: [...adm.matchAll(/data-cpx-lvf="([^"]+)"/g)].map(m => m[1]) };
    _.set({ LVF: 'ROAS_G' }); CPX.paint(); out.lv.adm.accept = SCREEN.innerHTML.includes('data-cpx-lvact="accept" data-cpx-lvp="0"'); out.lv.adm.prop = strip(det2(SCREEN.innerHTML)).includes('🆕 New level ready: 33.2%'); _.set({ LVF: 'CPI' }); CPX.paint();
    clickD('[data-cpx-lvact]', { cpxLvact: 'rollback', cpxLvid: 'L-00000000a3' }); await tick(); await tick();
    clickD('[data-cpx-lvact]', { cpxLvact: 'reject', cpxLvid: 'L-00000000a2' }); await tick(); await tick();
    clickD('[data-cpx-lvact]', { cpxLvact: 'auto' }); await tick(); await tick();
    _.set({ LVF: 'ROAS_G' }); clickD('[data-cpx-lvact]', { cpxLvact: 'accept', cpxLvp: '0' }); await tick(); await tick(); _.set({ LVF: 'CPI' });
    clickD('[data-cpx-lvundo]', { cpxLvundo: 'a-0000000000c1' }); await tick(); await tick();
    clickD('[data-cpx-lvset]'); const form = det2(SCREEN.innerHTML); out.lv.form = { open: form.includes('id="cpx-lvx"'), set: _.get().LVSET, text: strip(form) };
    SCREEN._on.change[0]({ target: { value: '2026-03-10', closest: s => s === '[data-cpx-lva]' ? {} : null } }); out.lv.form.after = _.get().LVSET;
    out.lv.form.preview = strip(det2(SCREEN.innerHTML)).match(/Level [^·]+= [^✓]+✓/) ? strip(det2(SCREEN.innerHTML)).match(/Level [^·]+= [^✓]+✓/)[0] : null;
    SCREEN._on.input && SCREEN._on.input[0]({ target: { value: 'naya normal <b>', closest: s => s === '[data-cpx-lvnote]' ? {} : null } });
    clickD('[data-cpx-lvsave]'); await tick(); await tick();
    _.set({ LVSET: { fam: 'CPI', mode: 'val', a: addD(T, -27), b: T, val: '31.5', note: '' } }); clickD('[data-cpx-lvsave]'); await tick(); await tick();
    _.set({ LVF: 'ROAS_G', LVSET: { fam: 'ROAS_G', mode: 'val', a: addD(T, -27), b: T, val: '35', note: '' } }); clickD('[data-cpx-lvsave]'); await tick(); await tick(); _.set({ LVF: 'CPI' });
    _.set({ LVSET: { fam: 'CPI', mode: 'days', a: addD(T, -3), b: T, val: '', note: '' } }); const nP = POSTS.length; clickD('[data-cpx-lvsave]'); await tick(); out.lv.short_days = POSTS.length - nP;
    out.lv.posts = POSTS.map(p => ({ u: p.u, b: p.b })); out.lv.toasts = TOASTS.slice();
    // pending: the saved actions show until the build's la has them
    _.set({ LVSET: null }); CPX.paint(); const pend = strip(det2(SCREEN.innerHTML)); out.lv.pending = (pend.match(/⏳ Saved/g) || []).length; out.lv.pending_txt = pend.includes('agle update me lagega (1–1½ ghante)');
    const ids = _.PEND().map(a => a.id), LF = _.FILES['cpi_' + KEY.a + '.json.gz'].raw, la0 = LF.la;
    LF.la = la0.concat(ids.map(id => ({ id, at: '2026-03-30T06:40:00Z', act: 'set', fam: 'CPI', st: 'applied' })));
    CPX.paint(); out.lv.pending_after = (strip(det2(SCREEN.innerHTML)).match(/⏳ Saved/g) || []).length; LF.la = la0;
    // an error answer: the API's Hinglish reason + the HTTP status in the toast
    TOASTS.length = 0; ANS = (u, o) => o && o.method === 'POST' ? { status: 409, j: { error: 'github_conflict', msg: 'Kisi aur ne abhi save kiya — dobara try karo', gh_status: 409 } } : { status: 200, j: { actions: [], admin: true, server_save: true } };
    clickD('[data-cpx-lvact]', { cpxLvact: 'auto' }); await tick(); await tick(); out.lv.err_toast = TOASTS.slice();
    // keep(): the family switch puts the tapped button back (1280 / 375)
    out.lv.keep = {};
    for (const w of [1280, 375]) { await lvTab(); ctx.window.innerWidth = w; SCROLL = []; let n = 0;
      const BTN = { getBoundingClientRect: () => ({ top: n++ === 0 ? 400 : 520 }) }; SCREEN.querySelector = s => s === '[data-cpx-lvf="ECPM"]' ? BTN : null;
      clickD('[data-cpx-lvf]', { cpxLvf: 'ECPM' }); out.lv.keep[w] = { dy: SCROLL.slice(), f: _.get().LVF }; SCREEN.querySelector = () => null; }
    ctx.window.innerWidth = 1280;
    // ── review fixes (the Levels block): Save only for a level the build takes · From never before the file's first day · one save at a
    // time · the $ view's typed CPI goes out in ₹ · the owner's actions and Undo stay when the build shipped no history ──
    const FXM = require(path.join(__dirname, 'cpx_fixture.js')), r2 = v => Math.round(v * 100) / 100;
    const saveTag = h => (h.match(/<button[^>]*data-cpx-lvsave="1"[^>]*>/) || [''])[0], lvb = h => [...h.matchAll(/<button[^>]*class="cpx-lvb[^"]*"[^>]*>/g)].map(m => m[0]);
    const setDays = (fam, a, b2) => ({ LVF: fam, LVSET: { fam, mode: 'days', a, b: b2, val: '', note: '' } }), setVal = (fam, val) => ({ LVF: fam, LVSET: { fam, mode: 'val', a: addD(T, -27), b: T, val, note: '' } });
    ANS = (u, o, b) => o && o.method === 'POST' ? { status: 200, j: { ok: true, action: ACTION(b), actions: [] } } : { status: 200, j: { actions: [], me: 'x', admin: true, server_save: true } };
    out.lvfix = { save: {} };
    let hx = await lvTab(setDays('CPI', '2026-03-10', T));                                         // data for every day, worth more than 0: Save on
    out.lvfix.save.ok = !/disabled/.test(saveTag(hx));
    hx = await lvTab(setDays('CPI', '2025-09-01', '2025-10-14'));                                  // 30 of its 44 days are before the file's first day
    out.lvfix.save.nodata = { disabled: /disabled/.test(saveTag(hx)), text: strip(hx).includes('In dino ka data poora nahi') };
    const i0 = FXM.nD(FA.day0, '2025-11-01') - 1, rev0 = FA.d.rev.slice(); for (let i = i0; i < i0 + 14; i++) FA.d.rev[i] = 0;   // no revenue on 1–14 Nov: eCPM exactly 0
    hx = await lvTab(setDays('ECPM', '2025-11-01', '2025-11-14'));
    out.lvfix.save.zero = { disabled: /disabled/.test(saveTag(hx)), text: strip(hx).includes('Is level ki value 0 hai'), shown: /Level <b>/.test(hx) };
    const nz = POSTS.length; clickD('[data-cpx-lvsave]'); await tick(); await tick(); out.lvfix.save.zero_posts = POSTS.length - nz;   // (a stray tap sends nothing)
    FA.d.rev = rev0;
    hx = await lvTab(setDays('CPI', '2026-03-10', T));                                             // a date before the file's first day is moved to it
    SCREEN._on.change[0]({ target: { value: '2025-09-01', closest: s => s === '[data-cpx-lva]' ? {} : null } });
    out.lvfix.from_clamp = [_.get().LVSET.a, FA.day0, _.get().LVSET.b];
    const d00 = FA.day0; FA.day0 = addD(T, -9); await lvTab(); clickD('[data-cpx-lvset]'); out.lvfix.from_default = [_.get().LVSET.a, FA.day0, _.get().LVSET.b]; FA.day0 = d00;   // a young file: the default From is its first day
    await lvTab(); clickD('[data-cpx-lvset]'); out.lvfix.from_default_old = _.get().LVSET.a;                                                                              // an old file: the last 28 days as before
    // one save at a time: a double tap commits once, the owner buttons are disabled while it is in flight and enabled after
    const BT = [{ disabled: false }, { disabled: false }];
    await lvTab(); SCREEN.querySelectorAll = s => s === 'button.cpx-lvb' ? BT : []; const n1 = POSTS.length;
    clickD('[data-cpx-lvact]', { cpxLvact: 'auto' }); const mid = BT.map(b => b.disabled), busy = _.get().LVBUSY;
    clickD('[data-cpx-lvact]', { cpxLvact: 'auto' }); clickD('[data-cpx-lvundo]', { cpxLvundo: 'a-0000000000c1' });    // the second tap · another button
    await tick(); await tick();
    out.lvfix.dbl = { posts: POSTS.length - n1, mid, busy, after: BT.map(b => b.disabled), idle: _.get().LVBUSY };
    SCREEN.querySelectorAll = () => [];
    await lvTab(setDays('CPI', '2026-03-10', T)); const hb0 = lvb(det2(SCREEN.innerHTML));         // a repaint during the flight keeps them disabled
    _.set({ LVBUSY: true }); CPX.paint(); const hb1 = lvb(det2(SCREEN.innerHTML)); _.set({ LVBUSY: false });
    out.lvfix.lock_paint = { n: hb1.length, off: hb0.filter(x => /disabled/.test(x)).length, on: hb1.filter(x => /disabled/.test(x)).length };
    const nf = POSTS.length; clickD('[data-cpx-lvsave]'); clickD('[data-cpx-lvsave]'); await tick(); await tick();   // the form's Save: a double tap, one commit
    out.lvfix.save_dbl = POSTS.length - nf;
    // the $ view: a typed CPI is in $ — sent in ₹ at the view's rate (Σ$ ÷ Σ₹ of the 14 days ending the data day), and the form says so
    // (the last 14 days' $ cost is raised 10 % in this file so that the 14-day rate differs from the page's one flat rate)
    const su0 = FA.d.sp_usd.slice(); for (let i = FA.d.sp_usd.length - 14; i < FA.d.sp_usd.length; i++) FA.d.sp_usd[i] = r2(FA.d.sp_usd[i] * 1.1);
    CURV = 'USD'; const kD = FXM.days(addD(T, -13), T).reduce((q, x) => q + r2(r2(50000 * FX.fxd(x)) * 1.1), 0) / (14 * 50000);
    hx = await lvTab(setVal('CPI', ''));
    out.lvfix.usd = { text: strip(hx), save_off: /disabled/.test(saveTag(hx)), k: kD };
    const nu = POSTS.length; _.set(setVal('CPI', '0.38')); clickD('[data-cpx-lvsave]'); await tick(); await tick();
    out.lvfix.usd.body = POSTS.slice(nu).map(p => p.b);
    const si0 = FA.d.sp_inr.slice(); for (let i = FA.d.sp_inr.length - 14; i < FA.d.sp_inr.length; i++) FA.d.sp_inr[i] = 0;   // no spend in those 14 days: no rate
    hx = await lvTab(setVal('CPI', '0.38'));
    out.lvfix.usd_norate = { text: strip(hx).includes('rate nahi mila'), save_off: /disabled/.test(saveTag(hx)) };
    const nn = POSTS.length; TOASTS.length = 0; clickD('[data-cpx-lvsave]'); await tick(); await tick(); out.lvfix.usd_norate.posts = POSTS.length - nn; out.lvfix.usd_norate.toast = TOASTS.slice();
    FA.d.sp_inr = si0; FA.d.sp_usd = su0;
    hx = await lvTab(setVal('ECPM', ''));                                                          // eCPM is $ per 1000 in both views: no conversion note
    out.lvfix.usd_ecpm = { unit: strip(hx).includes('$ per 1000 impressions'), note: strip(hx).includes('₹ me badal') };
    CURV = 'INR'; hx = await lvTab(setVal('CPI', ''));                                             // the ₹ view: ₹ per install, nothing converted
    out.lvfix.inr = { unit: strip(hx).includes('₹ per install'), note: strip(hx).includes('₹ me badal'), save_off: /disabled/.test(saveTag(hx)) };
    // the owner's actions and Undo without a history block (the build shipped none: its history file / step failed)
    const lv0 = FA.lv, la0x = FA.la; delete FA.lv;
    hx = await lvTab();
    out.lvfix.nolv = { note: strip(hx).includes('Is build me level history nahi bani'), actions: strip(hx).includes('Owner actions'),
      undo: [...hx.matchAll(/data-cpx-lvundo="([^"]+)"/g)].map(m => m[1]), switches: (hx.match(/data-cpx-lvf=/g) || []).length, set: hx.includes('data-cpx-lvset') };
    hx = await lvTab({ LVQ: { st: 'ro', admin: false, save: false, acts: [] } });
    out.lvfix.nolv_ro = { actions: strip(hx).includes('Owner actions'), undo: (hx.match(/data-cpx-lvundo=/g) || []).length };
    delete FA.la;                                                                                  // … nor the actions (the whole step skipped): the saved ones show as pending
    const q = [{ id: 'a-0000000000d1', at: '2026-03-29T10:12:00Z', act: 'set', app: ID.a, fam: 'CPI', from: T, value: 19.5 }];
    hx = await lvTab({ LVQ: { st: 'ok', admin: true, save: true, acts: q } });
    out.lvfix.nolv_pending = { pending: (strip(hx).match(/⏳ Saved/g) || []).length, undo: [...hx.matchAll(/data-cpx-lvundo="([^"]+)"/g)].map(m => m[1]) };
    const nq = POSTS.length; clickD('[data-cpx-lvundo]', { cpxLvundo: 'a-0000000000d1' }); await tick(); await tick(); out.lvfix.nolv_pending.undo_post = POSTS.slice(nq).map(p => p.b);
    const p1 = _.PEND().length; FA.lv = lv0; FA.la = la0x; out.lvfix.nolv_pending.pend = p1;
    // the chart: a marker + printed label per level change inside the days; the proposal hollow; the tooltip names the level
    await lvTab({ TAB: 'ch', PER: 'all' }); const chH = SCREEN.innerHTML;
    out.lv.chart = { marks: (chH.match(/class="cpx-lvm"/g) || []).length, labels: [...chH.matchAll(/class="cpx-lvn"[^>]*>([^<]+)</g)].map(m => m[1]), hollow: (chH.match(/class="cpx-lvo"/g) || []).length };
    out.lv.ticks = [...chH.matchAll(/class="cpx-ax"[^>]*>([^<]+)</g)].map(m => m[1]);   // (a tick at the right edge carries text-anchor="end")
    // a chart wholly inside the reference year: the month ticks stay as short as before (no year on the first one)
    const cy = []; for (let d = new Date(Date.UTC(2026, 4, 1)); d <= Date.UTC(2026, 8, 1); d = new Date(+d + 864e5)) cy.push({ x: d.toISOString().slice(0, 10), v: 10, n: 10 });
    const cyH = _.chart('cx-y', 'T', cy, 'CPI', [], 'cpx-ok', null, false);
    out.lv.ticks_cur = [...cyH.matchAll(/class="cpx-ax"[^>]*>([^<]+)</g)].map(m => m[1]);
    // (D23) the last tick sits on the chart's right edge (1 Sep): drawn leftwards from its line, so it stays inside the chart
    out.lv.ticks_cur_at = { w: +((cyH.match(/viewBox="0 0 ([\d.]+) /) || [])[1]),
      ticks: [...cyH.matchAll(/<text x="([\d.]+)"[^>]*class="cpx-ax"([^>]*)>([^<]+)</g)].map(m => ({ t: m[3], x: +m[1], end: / text-anchor="end"/.test(m[2]) })) };
    // … and one that starts on 1 Jan of the reference year: no year on the January tick either
    const cj = []; for (let d = new Date(Date.UTC(2026, 0, 1)); d <= Date.UTC(2026, 3, 1); d = new Date(+d + 864e5)) cj.push({ x: d.toISOString().slice(0, 10), v: 10, n: 10 });
    out.lv.ticks_jan = [..._.chart('cx-j', 'T', cj, 'CPI', [], 'cpx-ok', null, false).matchAll(/class="cpx-ax"[^>]*>([^<]+)</g)].map(m => m[1]);
    const c1 = _.CHD['cpx-c1']; out.lv.tip = c1 ? strip(_.tipHtml(c1, c1.P.length - 1)) : null;
    // a country picked: its own three charts carry no app level marker / proposal and the tooltip names no app level;
    // back to All countries: the app's markers again
    pickC('US'); const cH = SCREEN.innerHTML, cc1 = _.CHD['cpx-c1'];
    out.lv.cty = { svgs: (cH.match(/<svg class="cpx-svg"/g) || []).length, marks: (cH.match(/class="cpx-lvm"|class="cpx-lvo"/g) || []).length,
      F: cc1 ? cc1.F : 'none', tip: cc1 ? strip(_.tipHtml(cc1, cc1.P.length - 1)) : null };
    pickC(''); out.lv.cty.back = (SCREEN.innerHTML.match(/class="cpx-lvm"/g) || []).length; _.set({ CTY: {} });
    // the row tag (pointer lp) and the proposal line in the details
    const pA2 = FX.DATA.cpi.apps[ID.a]; FX.DATA.cpi.apps[ID.a] = Object.assign({}, pA2, { lp: 1 }); reset(); _.set({ OPEN: ID.a }); CPX.paint(); await tick(); await tick(); CPX.paint();
    out.lv.tag = { row: SCREEN.innerHTML.includes('class="cpx-lvt"'), det: strip(det2(SCREEN.innerHTML)).includes('D0 ROAS: new level ready') };
    FX.DATA.cpi.apps[ID.a] = pA2; delete FA.lv; delete FA.lp; delete FA.la; delete ctx.fetch;
    // ── 🤖 the level agent (AGENT SPEC §6.3–§6.6 ship fields → §7 page) ──
    // without the agent's fields (every render above): none of its words, classes or controls
    const NOAG = [H0, ...all, ro, adm].join('');
    out.noag = { words: ['🤖', 'cpx-ag', 'Agent decisions', 'Agent since', 'Accept — trial', 'Engine settle', 'not a loss', 'data-cpx-ag'].filter(w => NOAG.includes(w)),
      classes: [...new Set(NOAG.match(/class="[^"]*"/g).flatMap(c => c.slice(7, -1).split(/\s+/)).filter(Boolean))] };
    // a fresh build with the agent's fields laid on (tests/cpx_fixture.js agent())
    FX = FXM.agent(build()); ctx.DATA = FX.DATA;
    const txt = h => strip(String(h).replace(/<br>/g, ' | ')).replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>');
    const ADM = { st: 'ok', admin: true, save: true, acts: [] }, RO = { st: 'no', admin: false, save: false, acts: [] };
    const agP = async (o) => { reset(); _.set(Object.assign({ AGD: null, LVF: 'CPI', LVSET: null, LVQ: RO, PEND: [] }, o || {})); CPX.paint(); await settle(); CPX.paint(); await settle(); CPX.paint(); return SCREEN.innerHTML; };
    const chunk = (h, id) => { const i = h.indexOf('data-cpx-app="' + id + '"'); if (i < 0) return ''; const j = h.indexOf('data-cpx-app="', i + 10); return h.slice(i, j < 0 ? h.length : j); };
    const AGR = [];                                                            // every agent render (the classes / words checks)
    out.ag = {};
    // T-P1 the row tag: one text per status (+N; nothing for an unknown one, the 🆕 tag then stays)
    const tagOf = (st, o) => txt(_.agTag({ ag: Object.assign({ st, fam: 'CPI', short: 'S1', day: '2026-03-21', more: 0 }, o || {}) }));
    out.ag.tags = Object.fromEntries(['kept', 'blocked', 'waiting', 'hold', 'trial', 'accepted', 'reverted', 'overridden', 'held', 'passed', 'closed', 'bogus', 'constructor'].map(s => [s, tagOf(s)]));
    Object.assign(out.ag.tags, { more: tagOf('kept', { more: 2 }), more_txt: tagOf('kept', { more: 'x' }), no_day: tagOf('waiting', { day: 'soon' }), past: tagOf('accepted', { day: '2025-12-30' }),
      none: [_.agTag({}), _.agTag({ ag: null }), _.agTag({ ag: 'kept' }), _.agTag(null)], title: (_.agTag({ ag: { st: 'kept', fam: 'GAP', short: 'S1' } }).match(/title="([^"]*)"/) || [])[1] });
    const L0 = await agP({}); AGR.push(L0);
    out.ag.list = Object.fromEntries(['a', 'b', 'c', 'd', 'e', 'z'].map(k => { const h = chunk(L0, ID[k]), m = h.match(/<span class="(cpx-lvt[^"]*)"[^>]*>([\s\S]*?)<\/span>/);
      return [k, m ? { cls: m[1], text: txt(m[2]) } : null]; }));
    out.ag.list_raw = L0.includes('<img src=x onerror=alert(3)>');
    // T-P9 the money: the list's summary and each row's money lost are the D0 ROAS ones, exactly as without the agent
    const sumOfL = h => txt((h.match(/Money lost: <b[^>]*>([^<]*)<\/b>/) || [])[1] || '');
    out.ag.money = { ag: sumOfL(L0), noag: sumOfL(H0), rows: _.rows(..._.rng('14')).map(r => [r.id, r.lost ? r.lost.inr : null]), card: CPX.card('Alpha App') };
    // T-P2 the details' lines under the verdict
    const linesOf = h => [...det2(h).matchAll(/<p class="cpx-vm[^"]*">([\s\S]*?)<\/p>/g)].map(m => txt(m[1]));
    const DA = await agP({ OPEN: ID.a }); AGR.push(DA);
    out.ag.lines = { a: linesOf(DA), links: [...DA.matchAll(/data-cpx-ago="([^"]+)" data-cpx-agf="([^"]+)"/g)].map(m => [m[1], m[2]]),
      cls: [...det2(DA).matchAll(/<p class="(cpx-vm[^"]*)">/g)].map(m => m[1]) };
    for (const k of ['b', 'c', 'd']) { const h = await agP({ OPEN: ID[k] }); AGR.push(h); out.ag.lines[k] = linesOf(h); }
    out.ag.money.det = (await agP({ OPEN: ID.a })) && strip(SCREEN.innerHTML).match(/💸[^—]*/)[0].trim();
    // a late app file fills the lines under the verdict too (arrive(): that slot and the tab body, nothing else repainted)
    const SLOT = { 'cpx-vls': { innerHTML: '' }, 'cpx-tb': { innerHTML: '' } }, gid0 = ctx.document.getElementById;
    ctx.document.getElementById = k => SLOT[k] || null;
    reset(); _.set({ OPEN: ID.a, TAB: 'ch', LVQ: RO }); CPX.paint(); const vls0 = SCREEN.innerHTML.includes('cpx-agv'); await settle();
    out.ag.arrive = { before: vls0, lines: (SLOT['cpx-vls'].innerHTML.match(/<p class="cpx-vm cpx-agv">/g) || []).length, tb: SLOT['cpx-tb'].innerHTML.length > 0,
      slot: SCREEN.innerHTML.includes('<div id="cpx-vls"></div>') };
    ctx.document.getElementById = gid0;
    // the line's link: History, that decision open, its family's levels
    await agP({ OPEN: ID.a });
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-tab]' ? { dataset: { cpxTab: 'hi', cpxAgo: 'D-00000000s2', cpxAgf: 'GAP' } } : null } });
    out.ag.link = { tab: _.get().TAB, agd: _.get().AGD, lvf: _.get().LVF, open: txt(det2(SCREEN.innerHTML)).includes('Cause: eCPM part 85% of the move') };
    // keep() holds the control that was tapped: the agent line's own link, a tab button itself (the lines above the tabs link
    // to the same tab); a target without a class keeps the old selector
    const QS = []; SCREEN.querySelector = s => { QS.push(s); return null; };
    await agP({ OPEN: ID.a }); QS.length = 0;
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-tab]' ? { dataset: { cpxTab: 'hi', cpxAgo: 'D-00000000s1', cpxAgf: 'CPI' } } : null } });
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-tab]' ? { dataset: { cpxTab: 'ch' }, classList: { contains: c => c === 'cpx-tab' } } : null } });
    SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-tab]' ? { dataset: { cpxTab: 'dw' } } : null } });
    out.ag.keep_sel = [...new Set(QS)]; SCREEN.querySelector = () => null;
    // T-P3 History · Levels: the decisions, one line each, newest first; a tap opens the details under the line
    const HA = await agP({ OPEN: ID.a, TAB: 'hi' }); AGR.push(HA);
    const lvsOf = h => { const i = h.indexOf('id="cpx-lvs"'); return i < 0 ? '' : h.slice(i); }, hText = txt(lvsOf(HA));
    out.ag.hist = { ids: [...HA.matchAll(/data-cpx-agd="([^"]+)"/g)].map(m => m[1]), lines: [...HA.matchAll(/<button type="button" class="cpx-agr"[^>]*>([\s\S]*?)<\/button>/g)].map(m => txt(m[1])),
      order: ['🤖 Agent since', 'Levels', 'Measured on', 'Agent decisions'].map(w => hText.indexOf(w)), hinglish: (hText.match(/Agent khud decide karta hai/g) || []).length,
      closed: !HA.includes('class="cpx-agx"'), expanded: (HA.match(/class="cpx-agr"[^>]*aria-expanded="true"/g) || []).length };
    const detOf = async (app, id) => { const h = await agP({ OPEN: app, TAB: 'hi', AGD: id }); AGR.push(h); const m = h.match(/<div class="cpx-agx">([\s\S]*?)<\/div>/);
      return m ? [...m[1].matchAll(/<p>([\s\S]*?)<\/p>/g)].map(z => txt(z[1])) : null; };
    out.ag.det = {}; for (const id of out.ag.hist.ids) out.ag.det[id] = await detOf(ID.a, id);
    out.ag.det_b = await detOf(ID.b, 'D-00000000t1');
    const hb = await agP({ OPEN: ID.b, TAB: 'hi' }); out.ag.hist_b = [...hb.matchAll(/<button type="button" class="cpx-agr"[^>]*>([\s\S]*?)<\/button>/g)].map(m => txt(m[1]));
    // the two early-return paths (no level history · no level yet) carry the scoreboard and the decisions too
    const hd = await agP({ OPEN: ID.d, TAB: 'hi' }), hz = await agP({ OPEN: ID.z, TAB: 'hi' }); AGR.push(hd, hz);
    out.ag.early = { d: { note: txt(hd).includes('Is build me level history nahi bani'), board: txt(hd).includes('🤖 Agent since'), list: [...hd.matchAll(/class="cpx-agr"[^>]*>([\s\S]*?)<\/button>/g)].map(m => txt(m[1])) },
      z: { note: txt(hz).includes('Is app ka abhi tak koi level nahi bana'), board: txt(hz).includes('🤖 Agent since'), list: (hz.match(/class="cpx-agr"/g) || []).length } };
    // a tap through the screen's own handler: opens, a second tap closes; an empty id does nothing
    await agP({ OPEN: ID.a, TAB: 'hi' });
    clickD('[data-cpx-agd]', { cpxAgd: 'D-00000000s1' }); out.ag.tap = [{ agd: _.get().AGD, open: SCREEN.innerHTML.includes('class="cpx-agx"'), exp: SCREEN.innerHTML.includes('data-cpx-agd="D-00000000s1" aria-expanded="true"') }];
    clickD('[data-cpx-agd]', { cpxAgd: 'D-00000000s1' }); out.ag.tap.push({ agd: _.get().AGD, open: SCREEN.innerHTML.includes('class="cpx-agx"') });
    clickD('[data-cpx-agd]', { cpxAgd: '' }); out.ag.tap.push({ agd: _.get().AGD });
    // newest first by the page itself (rows shipped in another order); another app opened: no decision open
    const FAg = FX.FILES['cpi_' + KEY.a + '.json.gz'], rows0 = FAg.ag.rows.slice(); FAg.ag.rows = rows0.slice().reverse();
    out.ag.shuffled = [...(await agP({ OPEN: ID.a, TAB: 'hi' })).matchAll(/data-cpx-agd="([^"]+)"/g)].map(m => m[1]); FAg.ag.rows = rows0;
    await agP({ AGD: 'D-00000000s1' }); tapId = ID.a; tap('[data-cpx-app]'); out.ag.reopen = _.get().AGD;
    // keep(): the tapped line stays where it was (1280 / 375)
    out.ag.keep = {};
    for (const w of [1280, 375]) { await agP({ OPEN: ID.a, TAB: 'hi' }); ctx.window.innerWidth = w; SCROLL = []; let n = 0;
      const LN = { getBoundingClientRect: () => ({ top: n++ === 0 ? 300 : 420 }) }; SCREEN.querySelector = s => s === '[data-cpx-agd="D-00000000s1"]' ? LN : null;
      clickD('[data-cpx-agd]', { cpxAgd: 'D-00000000s1' }); out.ag.keep[w] = { dy: SCROLL.slice(), agd: _.get().AGD, held: SCREEN.style.minHeight }; SCREEN.querySelector = () => null; }
    ctx.window.innerWidth = 1280;
    // T-P4 the scoreboard: live / trial / trial again, with and without the backtest; nothing when absent / off / another version
    const B0 = JSON.stringify(FX.DATA.cpi.agent), bd = o => { FX.DATA.cpi.agent = Object.assign(JSON.parse(B0), o); const s = _.agBoard(); FX.DATA.cpi.agent = JSON.parse(B0); return s; };
    const BTK = { v: 1, years: 1.8, proposals: { moments: 12, c1_accept: 2, c1_right: 1, c1_wrong: 0, accept: 0 }, settles: { checked: 5, passed: 1, blocked: 3, hold: 1, level_held: 2 }, note: 'Synthetic backtest note.' };
    const BTx = o => Object.assign(JSON.parse(JSON.stringify(BTK)), o);
    out.ag.board = { live: txt(bd({})), html: bd({}),
      trial: txt(bd({ trial: { st: 'trial', since: '2026-03-10', day: 18, need: 28, why: 'start', exit: null } })),
      again: txt(bd({ trial: { st: 'trial', since: '2026-03-14', day: 14, need: 28, why: 'vintage', exit: null } })),
      parity: txt(bd({ trial: { st: 'trial', since: '2026-03-20', day: 8, need: 28, why: 'parity', exit: null } })),
      rule: txt(bd({ trial: { st: 'trial', since: '2025-12-20', day: 3, need: 28, why: 'rule', exit: null } })),
      bt: txt(bd({ bt: BTK })), bt_v2: txt(bd({ bt: BTx({ v: 2 }) })),
      bt_bad: [BTx({ years: 0 }), BTx({ v: 3 }), BTx({ v: '2' }), BTx({ proposals: { moments: 12 } }), BTx({ years: 80 }), BTx({ settles: Object.assign({}, BTK.settles, { hold: -1 }) }), 'x']
        .map(b => txt(bd({ bt: b })).includes('Backtest')),
      bt_nolh: txt(bd({ bt: BTx({ settles: { checked: 5, passed: 1, blocked: 3, hold: 1 } }) })),
      note: bd({ bt: BTx({ note: '<img src=x onerror=alert(7)> note' }) }),
      off: bd({ mode: 'off' }), v2: bd({ v: 2 }), junk: txt(bd({ n: 'x', settle: null, trial: null, since: 'soon' })) };
    const PA = FX.DATA.cpi.agent; delete FX.DATA.cpi.agent; out.ag.board.none = _.agBoard(); FX.DATA.cpi.agent = PA;
    AGR.push(out.ag.board.html, out.ag.board.note);
    // T-P5 the level rows: blocked / on hold / reverted with their How, "🤖 passed", an agent accept; the chart skips the never-applied ones
    const lvRows = h => [...det2(h).matchAll(/<tr data-cpx-lvrow="([^"]+)"([^>]*)>([\s\S]*?)<\/tr>/g)].map(m => ({ id: m[1], rest: m[2].includes('cpx-rest'),
      cells: [...m[3].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map(c => txt(c[1])), btn: [...m[3].matchAll(/data-cpx-lvact="([a-z]+)"/g)].map(c => c[1]), wrap: m[3].includes('class="cpx-agw"') }));
    out.ag.lv = {}; out.ag.lv_ro = {};
    for (const f of ['CPI', 'ECPM', 'GAP']) { const h = await agP({ OPEN: ID.a, TAB: 'hi', LVF: f, LVQ: ADM }); AGR.push(h); out.ag.lv[f] = lvRows(h); out.ag.lv_ro[f] = lvRows(await agP({ OPEN: ID.a, TAB: 'hi', LVF: f })).map(r => r.btn.length); }
    const propOf = async (app, f) => [...det2(await agP({ OPEN: app, TAB: 'hi', LVF: f, LVQ: ADM })).matchAll(/<p class="cpx-vm cpx-lvp">([\s\S]*?)<\/p>/g)].map(m => txt(m[1]));
    out.ag.props = { g: await propOf(ID.a, 'ROAS_G'), c7: await propOf(ID.a, 'ROAS_C7'), b: await propOf(ID.b, 'CPI'), c: await propOf(ID.c, 'CPI') };
    // a decision the agent no longer asks: no next check anywhere — an overridden proposal says its override's day (not the stale
    // next), an on-hold settle row of a held family no next check; a hold from the owner's reject points to Undo
    const FAp = FX.FILES['cpi_' + KEY.a + '.json.gz'], lp0 = FAp.lp, rw0 = FAp.ag.rows, rH = rw0.find(x => x.id === 'D-00000000h1');
    FAp.lp = lp0.concat([{ fam: 'ROAS_C0', opened: '2026-03-20', day: '2026-03-20', why: 'money', v: 0.4, days: ['2026-02-21', '2026-03-20'], old: 0.5, sums: null, gap: null,
      ag: { id: 'D-00000000o1', st: 'overridden', short: 'campaign mix 62%', cause: 'x', next: '2026-03-27' } }]);
    out.ag.props.o1 = await propOf(ID.a, 'ROAS_C0'); FAp.lp = lp0;
    FAp.ag.rows = rw0.map(x => x.id === 'D-00000000s2' ? Object.assign({}, x, { st: 'held', held: true }) : x);
    out.ag.lv_held = lvRows(await agP({ OPEN: ID.a, TAB: 'hi', LVF: 'GAP' }))[0].cells[4]; FAp.ag.rows = rw0;
    out.ag.held_reject = txt((_.agDetHtml(FAp, Object.assign({}, rH, { ovr: { at: '2026-03-26T04:00:00Z', act: 'reject' } })).match(/<p><b>Held:<\/b>([\s\S]*?)<\/p>/) || [])[1] || '');
    const chA = await agP({ OPEN: ID.a, TAB: 'ch', PER: 'all' });
    const cg1 = _.CHD['cpx-c1'], cg2 = _.CHD['cpx-c2'];
    out.ag.chart = { labels: [...chA.matchAll(/class="cpx-lvn"[^>]*>([^<]+)</g)].map(m => m[1]), tip1: cg1 ? txt(_.tipHtml(cg1, cg1.P.length - 1)) : null, tip2: cg2 ? txt(_.tipHtml(cg2, cg2.P.length - 1)) : null };
    // T-P6 the owner's buttons: ✖ Reject on an agent accept (the same POST), ↩ Use this level on a blocked / on-hold row, Accept anyway
    ctx.fetch = async (u, o) => { const b = o && o.body ? JSON.parse(o.body) : null; if (o && o.method === 'POST') POSTS.push({ u, b });
      const a = ANS ? ANS(u, o, b) : { status: 404, j: null }; return { status: a.status, type: 'basic', json: async () => a.j }; };
    ANS = (u, o, b) => o && o.method === 'POST' ? { status: 200, j: { ok: true, action: ACTION(b), actions: [] } } : { status: 200, j: { actions: [], me: 'x', admin: true, server_save: true } };
    const CONF = []; ctx.confirm = m => { CONF.push(String(m)); return true; }; POSTS.length = 0;
    const act = async (f, ds) => { await agP({ OPEN: ID.a, TAB: 'hi', LVF: f, LVQ: ADM }); clickD('[data-cpx-lvact]', ds); await tick(); await tick(); };
    await act('ECPM', { cpxLvact: 'reject', cpxLvid: 'L-00000000e2' });
    await act('ECPM', { cpxLvact: 'reject', cpxLvid: 'L-00000000e1' });       // (a reverted row has no Reject: a stray call sends nothing)
    await act('CPI', { cpxLvact: 'reject', cpxLvid: 'L-00000000b1' });        // (… nor a blocked one)
    await act('CPI', { cpxLvact: 'rollback', cpxLvid: 'L-00000000b1' });
    await act('GAP', { cpxLvact: 'rollback', cpxLvid: 'L-00000000g1' });
    await act('ROAS_G', { cpxLvact: 'accept', cpxLvp: '0' });
    out.ag.posts = POSTS.map(p => p.b); out.ag.conf = CONF.slice(); ctx.confirm = () => true;
    // T-P7 hostile text: escaped everywhere (the list tag, the line, the decision list and details, its id, the backtest note)
    const hzo = await agP({ OPEN: ID.z, TAB: 'hi', AGD: 'D-"><img src=x onerror=alert(6)>' }), hzl = await agP({ OPEN: ID.z }); AGR.push(hzo, hzl);
    const HOST = [L0, hzo, hzl, out.ag.board.note].join('');
    out.ag.hostile = { raw: ['<img src=x onerror=alert(3)>', '<script>alert(4)</script>', '<img src=x onerror=alert(6)>', '<img src=x onerror=alert(7)>', '<b>x</b>'].filter(s => HOST.includes(s)),
      esc: ['&lt;img src=x onerror=alert(3)&gt;', '&lt;script&gt;alert(4)&lt;/script&gt;', 'data-cpx-agd="D-&quot;&gt;&lt;img src=x onerror=alert(6)&gt;"', '&lt;img src=x onerror=alert(7)&gt; note', '&lt;b&gt;x&lt;/b&gt;'].map(s => HOST.includes(s)),
      open: hzo.includes('class="cpx-agx"') };
    await agP({ OPEN: ID.z, TAB: 'hi' }); clickD('[data-cpx-agd]', { cpxAgd: 'D-"><img src=x onerror=alert(6)>' }); out.ag.hostile.tap = _.get().AGD;
    // T-P8 the developer copy: nothing of it; every class cpx- (the new ones cpx-ag only)
    ctx.window.__DEV_VIEW__ = true; reset(); _.set({ OPEN: ID.a, TAB: 'hi', AGD: 'D-00000000s1' }); CPX.paint(); await settle(); CPX.paint();
    out.ag.dev = { html: SCREEN.innerHTML, board: _.agBoard(), tag: _.agTag(FX.DATA.cpi.apps[ID.a]), rows: _.agRows(FX.FILES['cpi_' + KEY.a + '.json.gz']).length,
      list: _.agListHtml(FX.FILES['cpi_' + KEY.a + '.json.gz']), lines: _.propLines(FX.FILES['cpi_' + KEY.a + '.json.gz']), ptr: CPX.ptr() };
    ctx.window.__DEV_VIEW__ = false;
    const AGH = AGR.join('');
    out.ag.classes = [...new Set(AGH.match(/class="[^"]*"/g).flatMap(c => c.slice(7, -1).split(/\s+/)).filter(Boolean))];
    out.ag.bad_words = ['undefined', 'NaN', '[object Object]', 'Infinity', 'function'].filter(w => AGR.some(h => txt(h).includes(w)));
    out.ag.causal = (AGR.map(txt).join(' ').match(/\b(follows|because|caused|due to|driven)\b/gi) || []);
    // the $ view: a CPI level of the agent's numbers at the 14 days' rate ending the ask day; eCPM as it is
    CURV = 'USD'; out.ag.usd = { s1: (await detOf(ID.a, 'D-00000000s1')).find(z => z.startsWith('Numbers:')), p2: (await detOf(ID.a, 'D-00000000p2')).find(z => z.startsWith('Numbers:')),
      line: linesOf(await agP({ OPEN: ID.a })).find(z => z.startsWith('🤖 CPI')) }; CURV = 'INR';
    // an older build: the pointer's scoreboard only, files without any agent field → the list / details / Levels as before + the board
    FX = build(); FX.DATA.cpi.agent = JSON.parse(B0); ctx.DATA = FX.DATA; FX.DATA.cpi.apps[ID.a].lp = 1;
    const FO = FX.FILES['cpi_' + KEY.a + '.json.gz'];
    FO.lp = [{ fam: 'ROAS_G', opened: '2026-03-14', day: '2026-03-20', why: 'money', v: 0.3, days: ['2026-03-10', FX.T], sums: null, old: 0.4, gap: { inr: 123456, usd: 1500 } }];
    FO.lv = { CPI: [{ id: 'L-00000000o1', from: '2025-12-01', to: null, v: 20, days: null, sums: null, src: 'accepted', ep: { opened: '2025-11-15', old: 18 }, act: null, st: 'now', seen: '2026-03-30T05:22:00Z', rs: null, gone: null, rejected: null }] };
    const o0 = await agP({}), o1 = await agP({ OPEN: ID.a }), o2 = await agP({ OPEN: ID.a, TAB: 'hi', LVQ: ADM }), o3 = await agP({ OPEN: ID.a, TAB: 'hi', LVF: 'ROAS_G', LVQ: ADM });
    out.ag.older = { tag: (chunk(o0, ID.a).match(/<span class="(cpx-lvt[^"]*)"[^>]*>([^<]*)</) || []).slice(1), lines: linesOf(o1),
      board: txt(o2).includes('🤖 Agent since'), list: o2.includes('Agent decisions') || o2.includes('cpx-agr'), reject: [...o2.matchAll(/data-cpx-lvact="reject" data-cpx-lvid="([^"]+)"/g)].map(m => m[1]),
      how: lvRows(o2).map(r => r.cells[4]), accept: (o3.match(/data-cpx-lvact="accept"[^>]*>([^<]*)</) || [])[1], wrap: o2.includes('cpx-agw') };
    FX = build(); ctx.DATA = FX.DATA; delete ctx.fetch;
    // ── 🎯 Breakeven (spec_be_tab §5 + the agreed additions → the page; tests/cpx_fixture.js be()) ──
    const BO = {}; out.be = BO;
    const BER = [];                                                            // every Breakeven render (classes / ids / words)
    const tbOf = h => { const i = h.indexOf('id="cpx-tb">'); if (i < 0) return ''; const j = h.indexOf('<div class="cpx-row', i), k = h.indexOf('<p class="cpx-ft">', i);   // the tab body only (to the next app's row / the footer)
      const e = [j, k].filter(x => x > 0).sort((x, y) => x - y)[0]; return h.slice(i + 12, e == null ? h.length : e); };
    const dec = s => String(s).replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
    const beGo = async (o) => { reset(); _.set(Object.assign({ TAB: 'be', BOPEN: null, BUNC: false }, o || {})); CPX.paint(); await settle(); CPX.paint(); const h = tbOf(SCREEN.innerHTML); BER.push(h); return h; };
    const tabsOf = h => [...h.matchAll(/class="cpx-tab" role="tab" data-cpx-tab="([a-z]+)" aria-selected="(true|false)">([^<]*)</g)].map(m => [m[1], m[2] === 'true', m[3]]);
    const beL = () => LOADS.filter(f => /^be_|x\.json/.test(f));
    const cellsOf = r => [...r.matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map(c => txt(c[1]));
    const rowsOf = h => [...h.matchAll(/<tr class="(cpx-ber[^"]*)" data-cpx-bed="([^"]+)">([\s\S]*?)<\/tr>/g)].map(m => ({ d: dec(m[2]), on: m[1].includes('cpx-beon'), cells: cellsOf(m[3]),
      titles: [...m[3].matchAll(/title="([^"]*)"/g)].map(t => dec(t[1])), badges: [...m[3].matchAll(/<span class="cpx-sw (cpx-good|cpx-bad)"/g)].map(b => b[1]),
      wat: (m[3].match(/class="cpx-wat"/g) || []).length, exp: (m[3].match(/aria-expanded="(true|false)"/) || [])[1] }));
    // the open day's details (from its box to the next day's row / the table's end)
    const bedOf = h => { const i = h.indexOf('<div class="cpx-bed"'); if (i < 0) return null; const j = h.indexOf('<tr class="cpx-ber', i), e = j < 0 ? h.lastIndexOf('</tbody></table></div>') : j; return h.slice(i, e); };
    const tblOf = (h, head) => { const i = h.indexOf(head); if (i < 0) return null; const t = h.slice(i, h.indexOf('</table>', i));
      return { head: [...t.matchAll(/<th[^>]*>([^<]*)<\/th>/g)].map(m => m[1]), rows: [...t.matchAll(/<tr><td>([\s\S]*?)<\/tr>/g)].map(m => cellsOf('<td>' + m[1])),
        titles: [...t.matchAll(/title="([^"]*)"/g)].map(m => dec(m[1])) }; };
    // the open day's countries table: every "% vs B" (its colour, inside its B span?, its why)
    const ctyT = h => { const i = h.indexOf('<h4 class="cpx-h4">Countries with a benchmark'); return i < 0 ? '' : h.slice(i, h.indexOf('</table>', i) + 8); };
    const dlOf = h => miniDom(ctyT(h)).querySelectorAll('.cpx-dl').map(e => [e.cls()[1], !!e.closest('.cpx-bi'), dec(e.getAttribute('title'))]);
    const svgOf = h => { const m = h.match(/<svg class="cpx-svg cpx-bes"[\s\S]*?<\/svg>/); if (!m) return null; const s = m[0], at = (t, k) => +((t.match(new RegExp(' ' + k + '="([^"]*)"')) || [])[1]);
      const lab = c => [...s.matchAll(new RegExp('<text [^>]*class="' + c + '"[^>]*>([^<]*)<', 'g'))].map(z => ({ v: z[1], x: at(z[0], 'x'), y: at(z[0], 'y') }));
      const dot = c => [...s.matchAll(new RegExp('<circle [^>]*class="' + c + '"[^>]*?(?:/>|>)', 'g'))].map(z => ({ x: at(z[0], 'cx'), y: at(z[0], 'cy') }));
      return { view: (s.match(/viewBox="([^"]*)"/) || [])[1], pt: lab('cpx-pt'), nt: lab('cpx-nt'), ax: lab('cpx-ax').map(z => z.v), dr: dot('cpx-dot cpx-l2'), db: dot('cpx-bep'),
        be1: (s.match(/<line [^>]*class="cpx-be1"\/>/) || [''])[0].length > 0, be1t: lab('cpx-be1t').map(z => z.v), paths: [...s.matchAll(/<path d="([^"]*)" class="([^"]*)"/g)].map(z => [z[2], z[1].split(/[ML]/).filter(Boolean).length]),
        title: lab('cpx-tt').map(z => z.v), ch: s.includes('data-cpx-ch'), filled: (s.match(/class="cpx-bep" data-f="1"/g) || []).length, anchors: [...s.matchAll(/<text x="([\d.]+)"[^>]*class="cpx-pt" text-anchor="(\w+)"/g)].map(z => [+z[1], z[2]]) }; };
    const cardOf = h => { const d = bedOf(h) || ''; return { svg: svgOf(d), idx: tblOf(d, '<table class="cpx-t cpx-bei">'), vs: txt((d.match(/<h4 class="cpx-h4">ROAS so far[^<]*<\/h4>(?:<p class="cpx-vm">([\s\S]*?)<\/p>)?/) || [])[1] || ''),
      note: txt((d.match(/ROAS so far[^<]*<\/h4><p class="cpx-note">([\s\S]*?)<\/p>/) || [])[1] || ''), none: d.includes('ROAS so far') && !d.includes('<svg class="cpx-svg cpx-bes"') && /ROAS so far[^<]*<\/h4><p class="cpx-note">/.test(d), fn: [...d.matchAll(/<p class="cpx-fn">([\s\S]*?)<\/p>/g)].map(m => txt(m[1])) }; };
    // an older build: no DATA.be — the tab is there, says so, and nothing is fetched
    LOADS = []; const h0 = await beGo({ OPEN: ID.a });
    BO.old = { text: txt(h0), loads: beL(), tabs: tabsOf(SCREEN.innerHTML) };
    // the build with the Breakeven files
    FX = FXM.be(build()); ctx.DATA = FX.DATA;
    reset(); _.set({ OPEN: ID.a, TAB: 'ch', BOPEN: null }); LOADS = []; URLS = []; CPX.paint(); await settle(); CPX.paint();
    BO.lazy = { ch: beL(), tabs: tabsOf(SCREEN.innerHTML) };
    const tabTap = k => SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-tab]' ? { dataset: { cpxTab: k }, classList: { contains: c => c === 'cpx-tab' } } : null } });
    tabTap('be'); Object.assign(BO.lazy, { tab: _.get().TAB, wait: txt(tbOf(SCREEN.innerHTML)), on_tap: beL(), urls: URLS.filter(u => u.startsWith('be_')) });
    await settle(); CPX.paint(); BO.lazy.loaded = beL(); BO.lazy.table = SCREEN.innerHTML.includes('id="cpx-bex"');
    tabTap('ch'); tabTap('be'); await settle(); BO.lazy.again = beL().length;                       // back to the tab: the same file, no second fetch
    // a late file fills its slot (arrive(): the tab body)
    const SLB = { 'cpx-vls': { innerHTML: '' }, 'cpx-tb': { innerHTML: '' } }, gidB = ctx.document.getElementById; ctx.document.getElementById = k => SLB[k] || null;
    reset(); _.set({ OPEN: ID.a, TAB: 'be', BOPEN: null }); CPX.paint(); const lw = txt(tbOf(SCREEN.innerHTML)); await settle();
    BO.arrive = { wait: lw, slot: SLB['cpx-tb'].innerHTML.includes('id="cpx-bex"') }; ctx.document.getElementById = gidB;
    // the table (₹ view, then $)
    CURV = 'INR'; const hA = await beGo({ OPEN: ID.a });
    BO.table = { rows: rowsOf(hA), head: [...hA.matchAll(/<th([^>]*)>([^<]*)<\/th>/g)].map(m => [m[2], dec((m[1].match(/title="([^"]*)"/) || [])[1] || '')]),
      sure: txt((hA.match(/<p class="cpx-vd">([\s\S]*?)<\/p>/) || [])[1] || ''), fn: [...hA.matchAll(/<p class="cpx-fn">([\s\S]*?)<\/p>/g)].map(m => txt(m[1])),
      open: (hA.match(/class="cpx-bedr"/g) || []).length, ch: hA.includes('data-cpx-ch') };
    CURV = 'USD'; BO.table_usd = rowsOf(await beGo({ OPEN: ID.a })).map(r => [r.d, r.cells[6]]); CURV = 'INR';
    BO.per = {}; for (const [k, n] of [['7', 30], ['all', 30], ['14', 5]]) { const h = await beGo({ OPEN: ID.a, PER: k, DN: n }); BO.per[k + '/' + n] = { d: rowsOf(h).map(r => r.d), more: /data-cpx-more="1"/.test(h) }; }   // every day whatever the picker; 30 at a time
    { const G = [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360], cv = [0.1, 0.12, 0.14, 0.16, 0.2, 0.28, 0.38, 0.6, 0.6, 0.7, 0.9, 1.0, 1.1];   // an old day: lived ages real (the build's "seen")
      const day = (real) => ({ d: '2026-01-10', age: 78, sp: 100, inst: 10, real, app: { be: [270, null, null], lim: 360, roas: cv.slice(), lo: [], hi: [] }, unc: [], cty: [], now: ['no', 75, 0.6] });
      BO.lived = [cv.slice(0, 8), []].map(rl => { const r = rowsOf(_.beRow(day(rl), 'Alpha', G))[0]; return { cells: r.cells, titles: r.titles }; }); }
    { const G = [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360], cv = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.9997, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7];   // the ROI's kinds of breakeven
      const one = (now, app, real) => { const r = rowsOf(_.beRow({ d: '2026-02-10', age: 50, sp: 100, inst: 10, real: real || [], app, unc: [], cty: [], now }, 'Alpha', G))[0]; return { cells: r.cells, titles: r.titles }; };
      const A = { be: [40, null, null], lim: 360, roas: cv.slice(), lo: [], hi: [] };
      BO.kinds = { x: one(['be', 40, 'x', 45, 1.3], A), nf: one(['be', 40, 'nf', 45, 1.3], A), b: one(['be', 60, 'b', 45, 1.3], A), s: one(['be', 45, 's', 45, 1.02], A),
        old: one(['be', 60, false, 45, 1.3], A), nofit: one(['no', 95, 0.7], null), near: one(['no', 20, 0.5], { be: [31, null, null], lim: 360, roas: cv.slice(), lo: [], hi: [] }) };
      BO.ctyk = [1, 2, 3, 0].map(rk => txt(_.beDet({ d: '2026-02-10', age: 50, cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, 30, rk ? null : 20, rk ? null : 60, 400, rk]], unc: [], now: ['no', 20, 0.5] }, 1, false))); }
    { const G = [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360], cv = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7];
      const one = (x) => { const r = rowsOf(_.beRow(Object.assign({ d: '2026-02-10', age: 70, sp: 100, inst: 10, real: [], unc: [], cty: [] }, x), 'Alpha', G))[0]; return { cells: r.cells, titles: r.titles }; };
      BO.kinds2 = { bn: one({ app: { be: [60, null, null], lim: 360, roas: cv.slice(), lo: [], hi: [] }, now: ['be', 60, 'bn', 66, 1.2] }),
        unjudged: one({ jd: 0, now: ['no', 66, 0.7, 1] }),
        unjudged_det: txt(_.beDet({ d: '2026-02-10', age: 70, jd: 0, cty: [], unc: [], now: ['no', 66, 0.7, 1] }, 1, false)) };
      BO.ctyk2 = [5, 6, 4].map(rk => txt(_.beDet({ d: '2026-02-10', age: 450, cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, rk === 4 ? 60 : 400, null, null, 400, rk]], unc: [], now: ['no', 440, 0.5, 1] }, 1, false)));
      // ⚖️ a small row (under $5 / 30 new users, the build's rk 7): "data kam" in Breakeven, its B line and every other cell as before
      { const sm = _.beDet({ d: '2026-02-10', age: 10, cty: [['IS', 0.02, 0.5, 40.0, 0.1, 0.2, 0.3, null, null, null, null, 7, [0.6, 45.0, 120.0, 300], [8, 0.12, 0.4]]], unc: [], now: ['no', 10, 0.5] }, 1, false);
        const tb = tblOf(sm, '<table class="cpx-t cpx-btc">');
        BO.ctyk3 = { text: txt(sm), cells: tb && tb.rows[0], titles: tb && tb.titles, head: tb && tb.head }; }
      const cd = _.beCard({ roas: [0.2, 0.4, 0.6, 0.8, 0.9, 0.9997], bench: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] });
      BO.card999 = [...cd.matchAll(/14 days: ROAS <b>([^<]*)<\/b>/g)].map(m => m[1]); }
    { const cf = _.beCard({ roas: [0.2, 0.3, 0.4, 0.5, 0.6, 0.7], bench: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], fin: [1, 1, 1, 1, 0, 0] });
      BO.cardfin = { hollow: (cf.match(/cpx-benf/g) || []).length, vs: txt((cf.match(/<p class="cpx-vm">([\s\S]*?)<\/p>/) || [])[1] || '') };
      // the card's eCPM index (be_ecpm: day 1 = the first session = 100; SYNTHETIC numbers)
      const cdx = { roas: [0.2, 0.3, 0.4, 0.5, 0.6, 0.7], bench: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] };
      const ec = { e: [5.0, 1.75, 1.6, 1.5, 1.35, null], x: [100, 35, 32, 30, 27, null], b: [100, 44, 40, 38, 34, null],
        be: [5.5, 2.4, 2.2, 2.1, 1.9, null], cv: [1, 0.8, 0.8, 0.8, 0.7, 0], w: '.....y', wb: '......', p: '000010', q: '001000' };
      const ce = _.beCard(cdx, ec), c0 = _.beCard(cdx), cbad = _.beCard(cdx, { x: [1, 2], b: 'no', e: null }), cnull = _.beCard(cdx, null);
      const ecn = { e: [null, null, null, null, null, null], x: [null, null, null, null, null, null], b: [null, null, null, null, null, null],
        be: [null, null, null, null, null, null], cv: [0, 0, 0, 0, 0, 0], w: 'cccccc', wb: 'hhhhhh', p: '000000', q: '000000' };
      const cn = _.beCard(cdx, ecn), cp = _.beCard(cdx, Object.assign({}, ec, { pl: 1, cv: [null, null, null, null, null, null] }));
      BER.push(ce, c0, cn, cp);
      const svgs = ce.match(/<svg[\s\S]*?<\/svg>/g) || [];
      BO.ec = { vms: [...ce.matchAll(/<p class="cpx-vm">([\s\S]*?)<\/p>/g)].map(m => txt(m[1])), svgs: svgs.length,
        labels: svgs.length > 1 ? [...svgs[1].matchAll(/<text[^>]*class="cpx-(?:pt|nt)"[^>]*>([^<]*)<\/text>/g)].map(m => m[1]) : [],
        hollow: svgs.length > 1 ? (svgs[1].match(/cpx-benf/g) || []).length : -1,
        title: svgs.length > 1 ? txt((svgs[1].match(/class="cpx-tt">([^<]*)</) || [])[1] || '') : '',
        cells: [...(ce.match(/<table class="cpx-t cpx-bect">[\s\S]*?<\/table>/) || [''])[0].matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map(m => cellsOf(m[1])),
        titles: [...((ce.match(/<table class="cpx-t cpx-bect">[\s\S]*?<\/table>/) || [''])[0]).matchAll(/class="cpx-nv" title="([^"]*)"/g)].map(t => dec(t[1])),
        fn: txt((ce.match(/<p class="cpx-fn">(eCPM = [\s\S]*?)<\/p>/) || [])[1] || ''),
        unc_t: dec((ce.match(/eCPM index <b>[^<]*<\/b> vs benchmark [0-9]+ → <span[^>]*>[^<]*<\/span> <small title="([^"]*)">/) || [])[1] || ''),
        vcls: (ce.match(/eCPM index <b>[^<]*<\/b> vs benchmark [0-9]+ → <span class="cpx-dl ([^"]*)"/) || [])[1] || '',
        nf: (ce.match(/<small title="([^"]*)">not final<\/small>/) || [])[1] || '',
        none: { titles: [...((cn.match(/<table class="cpx-t cpx-bect">[\s\S]*?<\/table>/) || [''])[0]).matchAll(/class="cpx-nv" title="([^"]*)"/g)].map(t => dec(t[1])),
          miss: txt((cn.match(/<p class="cpx-fn">eCPM index abhi nahi: ([\s\S]*?)<\/p>/) || [])[1] || ''), vms: (cn.match(/eCPM index <b>/g) || []).length },
        pooled: { note: txt((cp.match(/<p class="cpx-fn"><b>Saari countries mila ke<\/b>([\s\S]*?)<\/p>/) || [])[1] || ''),
          vm: txt((cp.match(/<p class="cpx-vm">(\d+ days: eCPM index[\s\S]*?)<\/p>/) || [])[1] || ''), plain: ce.includes('Saari countries mila ke') },
        same: c0 === cbad && c0 === cnull && !c0.includes('eCPM index') && !c0.includes('cpx-bect') };
      // 16 Nov, the CHAINED index: a card with drops — "↓" after every column's day from a drop day on (who left by then on
      // hover), the footnote's chain words + the "↓" sentence; the "≈" legend only where a ≈ is printed (the pooled card's own
      // footnote too); a pooled card drops nobody (SYNTHETIC)
      const drX = [[2, [['US', 0.14, 'n'], ['JP', 0.12, 'o']]], [4, [['KR', 0.05, 'c']]]], PN = { pl: 1, cv: [null, null, null, null, null, null] };
      const ced = _.beCard(cdx, Object.assign({}, ec, { dr: drX })), cq0 = _.beCard(cdx, Object.assign({}, ec, { q: '000000' })),
        cqn = _.beCard(cdx, Object.assign({}, ec, { q: '000001' })), cpd = _.beCard(cdx, Object.assign({}, ec, PN, { dr: drX })),
        cp0 = _.beCard(cdx, Object.assign({}, ec, PN, { q: '000000' }));
      BER.push(ced, cq0, cqn, cpd, cp0);
      const fnOf = h => txt((h.match(/<p class="cpx-fn">(eCPM = [\s\S]*?)<\/p>/) || [])[1] || '');
      const thOf = h => [...((h.match(/<table class="cpx-t cpx-bect"><thead><tr>([\s\S]*?)<\/tr><\/thead>/) || [])[1] || '').matchAll(/<th[^>]*>([\s\S]*?)<\/th>/g)]
        .map(m => [txt(m[1]), dec((m[1].match(/<span title="([^"]*)">↓<\/span>/) || [])[1] || '')]);
      BO.ecd = { th: thOf(ced), th0: thOf(ce), fn: fnOf(ced), fn0: fnOf(ce), q0: fnOf(cq0), qn: fnOf(cqn), qn_mark: cqn.includes('≈'),
        line: /<p class="cpx-fn" title="[^"]*">Ginti se bahar \(us din se aage\):<br>/.test(ced), line0: /<p class="cpx-fn" title="[^"]*">Ginti se bahar/.test(ce),
        pooled: { th: thOf(cpd), fn: fnOf(cp), fn0: fnOf(cp0), line: /<p class="cpx-fn" title="[^"]*">Ginti se bahar/.test(cpd), arrows: (cpd.match(/↓/g) || []).length } };
      const G = [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360];
      const r = rowsOf(_.beRow({ d: '2026-01-10', age: 47, sp: 100, inst: 10, real: [], unc: [], cty: [], jd: 0, now: ['be', 45, 's', 45, 1.02, 0] }, 'Alpha', G))[0];
      BO.sn = { cells: r.cells, titles: r.titles }; }
    { const G = [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360], cv = [0.1, 0.12, 0.14, 0.16, 0.2, 0.28, 0.38, 0.5, 0.55, 0.7, 0.9, 1.0, 1.1];
      const one = (x) => { const r = rowsOf(_.beRow(Object.assign({ d: '2026-01-10', age: 80, sp: 100, inst: 10, real: [], unc: [], cty: [] }, x), 'Alpha', G))[0]; return { cells: r.cells, titles: r.titles }; };
      const A = { be: [270, null, null], lim: 360, roas: cv.map((v, i) => (G[i] >= 90 ? Math.max(v, 0.6) : v)), lo: [], hi: [] };
      BO.fin = { floor_final: one({ app: A, now: ['no', 75, 0.6, 1] }),
        prov: one({ app: A, prov: [null, null, null, null, null, null, 0.41], now: ['no', 75, 0.6, 1] }),
        least_x: one({ jd: 0, now: ['be', 40, 'x', 45, 1.3, 1] }), least_nf: one({ jd: 0, now: ['be', 40, 'nf', 45, 1.3, 0] }),
        old_nocurve: one({ age: 410, now: ['no', 400, 0.7, 1] }) }; }
    // the "ROAS ab tak" shift (15 Nov): "kitna pakka" with 1 / 7 / 14 days of data (an AUC only where scorable), and a day with a GA4 hole in its first week (made-up skill numbers)
    { const s2 = [_.beSure({ skill: { auc: [96, null, null], c: [90, 91, 92], n: 300 }, origin: '2026-03-30', calib: '2026-03-28' }, {}),
        _.beSure({ skill: { auc: [null, null, null], c: [90, null, 92], n: 300 } }, {}), _.beSure({ skill: { auc: [null, null, null], c: [null, null, null], n: 5 } }, {}),
        _.beSure({ skill: { auc: [80, 60, 45], c: 55, n: 600 } }, {})];
      BER.push(...s2);
      BO.sure2 = { all: txt(s2[0]), noauc: txt(s2[1]), none: txt(s2[2]), old: txt(s2[3]), dash: (s2[1].match(/title="([^"]*)"/g) || []).map(dec) }; }
    { const G = [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360], X = { d: '2026-01-10', age: 20, sp: 100, inst: 10, real: [], unc: [], cty: [], app: { be: [61, 40, null], lim: 360, roas: [], lo: [], hi: [] }, now: ['no', 17, 0.2, 1] };
      const hr = _.beRow(Object.assign({ chk: 1 }, X), 'Alpha', G), hq = _.beRow(X, 'Alpha', G), hd = _.beDet(Object.assign({ chk: 1 }, X), 1, false), hn = _.beDet(X, 1, false);
      BER.push(hr, hd);
      const r = rowsOf(hr)[0], q = rowsOf(hq)[0];
      BO.chk = { cell: r.cells[1], titles: r.titles, plain: q.cells[1], det: txt((hd.match(/<p class="cpx-fn"><b class="cpx-chk">([\s\S]*?)<\/p>/) || [])[1] || ''),
        det_plain: hn.includes('cpx-chk'), cls: (hr.match(/<small class="([^"]*)"[^>]*>data check/) || [])[1] || '' };
      // 20 Nov: the build's "ckw" beside chk — why (its input guard / sanity check; "h" the GA4 hole too; junk = the hole's)
      const ck = w => { const h = _.beRow(Object.assign({ chk: 1, ckw: w }, X), 'Alpha', G), d = _.beDet(Object.assign({ chk: 1, ckw: w }, X), 1, false);
        BER.push(h, d); return { cell: rowsOf(h)[0].cells[1], title: rowsOf(h)[0].titles[0], det: txt((d.match(/<p class="cpx-fn"><b class="cpx-chk">([\s\S]*?)<\/p>/) || [])[1] || '') }; };
      BO.ckw = { f: ck('f'), c: ck('c'), s: ck('s'), hf: ck('hf'), junk: ck('z'), num: ck(7) };
      // 20 Nov (round 3): "ckc" names the countries a letter comes from — the day's title, and each country row's own tag
      const cty = [['AA', 0.6, 1.2, 5.0, null, null, null, 40, 30, 60, 120, 0, null], ['BB', 0.3, 1.0, 4.0, null, null, null, 50, 40, 80, 120, 0, null],
        ['CC', 0.1, 1.0, 4.0, null, null, null, 50, 40, 80, 120, 0, null]];
      const Y = Object.assign({}, X, { chk: 1, ckw: 'fs', ckc: { AA: 'f', BB: 'fs', ZZ: 7 }, cty });
      const hy = _.beRow(Y, 'Alpha', G), dy = _.beDet(Y, 1, false);
      BER.push(hy, dy);
      const tags = [...dy.matchAll(/<tr><td>([^<]*) <small class="cpx-chk" title="([^"]*)">data check<\/small><\/td>/g)].map(m => [m[1], dec(m[2])]);
      const whole = _.beDet(Object.assign({}, X, { chk: 1, ckw: 'f', cty }), 1, false);
      BO.ckc = { title: rowsOf(hy)[0].titles[0], tags, whole_tags: (whole.match(/<small class="cpx-chk"/g) || []).length };
      // 20 Nov (round 5): "g" (a pack-gap date in the row's own days) and "u" (users per install off B's basis, its
      // numbers in "cku" — each country its own; a malformed entry: the words without numbers)
      const Z = Object.assign({}, X, { chk: 1, ckw: 'gu', ckc: { AA: 'g', BB: 'gu', CC: 'u' }, cku: { BB: [1.64, 1.12, 1], CC: [0.7, 1.05, 1] }, cty });
      const hz = _.beRow(Z, 'Alpha', G), dz = _.beDet(Z, 1, false);
      const jz = _.beDet(Object.assign({}, X, { chk: 1, ckw: 'u', ckc: { AA: 'u' }, cku: { AA: [null, 1, 1] }, cty }), 1, false);
      const ez = _.beDet(Object.assign({}, X, { chk: 1, ckw: 'u', ckc: { AA: 'u' }, cku: { AA: [1.4, 1.0] }, cty }), 1, false);   // (no 1: every new user)
      BER.push(ez);
      BER.push(hz, dz, jz);
      const gtags = [...dz.matchAll(/<tr><td>([^<]*) <small class="cpx-chk" title="([^"]*)">data check<\/small><\/td>/g)].map(m => [m[1], dec(m[2])]);
      BO.ckgu = { title: rowsOf(hz)[0].titles[0], tags: gtags,
        junk: txt((jz.match(/<p class="cpx-fn"><b class="cpx-chk">([\s\S]*?)<\/p>/) || [])[1] || ''),
        every: txt((ez.match(/<p class="cpx-fn"><b class="cpx-chk">([\s\S]*?)<\/p>/) || [])[1] || '') };
      // ⚖️ 11 Dec 2026 (the whole read): "p" (the stand-in outside the band: its number / none), "rrd" (read again daily) and
      // "fsr" alone (in the day's one quiet line, no "data check", no ⏳ in the list), a long list ("sab desh (N)" /
      // "N desh") and "u" over 8 countries (the count; each country's numbers stay on its row) — SYNTHETIC codes QA…QJ
      const M = 'ABCDEFGHIJ'.split('').map(c => 'Q' + c), ctyM = M.map(c => [c, 0.1, 1.0, 4.0, null, null, null, 50, 40, 80, 120, 0, null]);
      const tag = (cs, l) => Object.fromEntries(cs.map(c => [c, l])), W = o => Object.assign({}, X, o);
      const fns = x => { const d = _.beDet(x, 1, false); BER.push(d); return [...d.matchAll(/<p class="cpx-fn">([\s\S]*?)<\/p>/g)].map(m => txt(m[1])); };
      const rw = x => { const h = _.beRow(x, 'Alpha', G); BER.push(h); return rowsOf(h)[0]; };
      BO.whole = { p1: rw(W({ chk: 1, ckw: 'p', fsr: 1.234 })), p1d: fns(W({ chk: 1, ckw: 'p', fsr: 1.234 })), p0: rw(W({ chk: 1, ckw: 'p' })),
        p2d: fns(W({ chk: 1, ckw: 'p', fsr: 1.234, rrd: 1 })), r1: rw(W({ rrd: 1, fsr: 0.97 })), r1d: fns(W({ rrd: 1, fsr: 0.97 })), n1: rw(W({ fsr: 1.04 })), n1d: fns(W({ fsr: 1.04 })),
        r2: rw(W({ chk: 1, ckw: 'f', rrd: 2 })), r2d: fns(W({ chk: 1, ckw: 'f', rrd: 2 })),
        l1: rw(W({ chk: 1, ckw: 'f', ckc: tag(M, 'f'), cty: ctyM })).titles[0], l2: rw(W({ chk: 1, ckw: 'f', ckc: tag(M.slice(0, 9), 'f'), cty: ctyM })).titles[0],
        l8: rw(W({ chk: 1, ckw: 'f', ckc: tag(M.slice(0, 8), 'f'), cty: ctyM })).titles[0],
        u1: rw(W({ chk: 1, ckw: 'u', ckc: tag(M, 'u'), cku: Object.fromEntries(M.map(c => [c, [1.6, 1.1, 1]])), cty: ctyM })).titles[0] };
      // ⚖️ 12 Dec 2026 ("thik se proper permantant fix kro sab kuchh ye"): "fix" — what the build put right: one quiet line in the
      // opened day, never a "data check"; junk: nothing
      { const f = 'be_' + KEY.a + '.json.gz', FA = FX.FILES[f]; BO.legend = [];           // the mark's words: only with one in the list
        for (const v of [0, 1]) { FX.FILES[f] = Object.assign({}, FA, { days: FA.days.map(x => Object.assign({}, x, { chk: v })) });
          BO.legend.push((await beGo({ OPEN: ID.a })).includes('data check = us din ka GA4 data')); }
        FX.FILES[f] = FA; }
      const fx = (f, o) => { const x = W(Object.assign({ fix: f, cty }, o || {})); return { cell: rw(x).cells[1], fns: fns(x).filter(t => !t.startsWith('B = benchmark')) }; };   // (the table's own note)
      BO.fix = { n: fx({ n: { BB: [0.5, 1, 2, 0], AA: [1.5, 1, 0.67, 0] } }), na: fx({ n: { '*': [0.5, 1, 2, 0] } }), f: fx({ f: ['AA'] }), fa: fx({ f: ['*'] }),
        fr: fx({ f: ['*'], l: 1 }, { rrd: 2 }), s: fx({ s: ['CC'] }), l: fx({ l: 1 }), d: fx({ d: 1 }), all: fx({ d: 1, l: 1, s: ['AA'], f: ['*', 'BB'], n: { AA: [2, 1, 0.5, 1] } }),
        many: fx({ f: M }, { cty: ctyM }), pv: _.beDet(W({ fix: { l: 1 }, cty }), 1, true).split('Theek kar diya').length - 1,
        junk: [7, [], 'x', null, {}, { f: 7, s: {}, n: [1], l: 0, d: 0 }, { f: [7, ''], n: 'x' }].map(f => fx(f).fns.length) }; }
    // ⚖️ 20 Nov 2026 ("haan ROAS ab tak dikhao"): the countries table's "ROAS so far" — c[13] = [so-far age, ROAS, B's ROAS at that
    // age] (all SYNTHETIC): its format, its % coloured up = good, "B —" (none / past B's watched ages), "(not final)" (the age within
    // the lag of the day's), a day not final yet (plain), an old row (no c[13]) and junk ("—", nothing raw)
    { const CR = s => ['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, 30, null, null, 360, 0, null].concat(s === undefined ? [] : [s]);
      const RS = (s, o) => { const x = Object.assign({ d: '2026-02-10', age: 20, cty: [CR(s)], unc: [], now: ['no', 19, 0.5] }, o || {}), h = _.beDet(x, 1, !!x.pv);
        BER.push(h); const t = tblOf(h, '<h4 class="cpx-h4">Countries with a benchmark'), cell = ([...ctyT(h).matchAll(/<td class="cpx-ben">([\s\S]*?)<\/td>/g)][3] || [])[1] || '';
        return { text: t.rows[0][4], next: t.rows[0][5], n: t.rows[0].length, titles: [...cell.matchAll(/title="([^"]*)"/g)].map(m => dec(m[1])), dl: dlOf(h), html: cell }; };
      const h0 = _.beDet({ d: '2026-02-10', age: 20, cty: [CR([9, 0.736, 0.512])], unc: [], now: ['no', 19, 0.5] }, 1, false);
      BO.rsf = { head: tblOf(h0, '<h4 class="cpx-h4">Countries with a benchmark').head, th: dec((h0.match(/<th class="cpx-ben" title="([^"]*)">ROAS so far<\/th>/) || [])[1] || ''),
        fmt: RS([9, 0.736, 0.512], { age: 11 }), fin: RS([9, 0.736, 0.512]), edge: RS([9, 0.736, 0.512], { age: 12 }),
        low: RS([9, 0.33, 0.512]), flat: RS([9, 0.54, 0.512]), pv: RS([9, 0.736, 0.512], { age: 3, pv: true }),
        nob: RS([9, 0.736, null]), past: RS([400, 0.9, null]), over: RS([45, 1.56, 1.2], { age: 60 }), under: RS([6, 0.99996, 0.5]), zero: RS([6, 0.3, 0]),
        noage: RS([9, 0.736, 0.512], { age: null }), old: RS(), nul: RS(null),
        junk: ['x', {}, [], [null, 0.5, 0.4], [10, null, 0.4], [-1, 0.5, 0.4], [10, -0.1, 0.4], ['10', '0.5', '0.4'],
          ['<img src=x onerror=alert(1)>', '"><b>', '</td>']].map(s => RS(s)), hostile_b: RS([9, 0.5, '<script>alert(1)</script>']) }; }
    // 15 Nov: the countries table's B lines (a null / short / junk "bm" = none; per cell) and the new card fields (all SYNTHETIC)
    { const row = bm => { const h = _.beDet({ d: '2026-02-10', age: 50, cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, 30, null, null, 400, 0].concat(bm === undefined ? [] : [bm])], unc: [], now: ['no', 20, 0.5] }, 1, false); BER.push(h); return tblOf(h, '<h4 class="cpx-h4">Countries with a benchmark').rows[0]; };
      BO.bm_bad = [undefined, null, [0.35], 'x', {}, [null, null, null, null]].map(row);
      BO.bm_part = row([0.35, null, null, 99]);
      const cd = { roas: [0.2, 0.3, 0.4, 0.5, 0.6, 0.7], bench: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] }, vm = h => txt((h.match(/<p class="cpx-vm">([\s\S]*?)<\/p>/) || [])[1] || '');
      const o = _.beCard(Object.assign({ chk: [1, 1, 1, 1, 1, 1], cv: [1, 1, 1, 1, 1, 1] }, cd)), p = _.beCard(Object.assign({ fin: [1, 1, 0, 0, 0, 0], cv: [1, 1, 1, 1, 1, 1], chk: [0, 0, 0, 0, 0, 0] }, cd));
      // every lived point a data check, with an "ec" too (16 Nov): no ROAS chart, only the note — the eCPM chart still in its box
      const oe = _.beCard(Object.assign({ chk: [1, 1, 1, 1, 1, 1], cv: [1, 1, 1, 1, 1, 1] }, cd), { x: [100, 40, 36, 33, 30, 28], b: [100, 42, 38, 35, 32, 30], e: [6, 2, 2, 2, 2, 2], be: [6, 2, 2, 2, 2, 2], cv: [1, 1, 1, 1, 1, 1], w: '......', wb: '......', p: '000000', q: '000000' });
      BER.push(o, p, oe); BO.cardchk = { none: o, ec: oe };
      const rk = (k, m, lim, lo, hi, med) => { const h = _.beDet({ d: '2026-02-10', age: 50, cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, med, lo, hi, lim, k, m]], unc: [], now: ['no', 20, 0.5] }, 1, false); BER.push(h); return tblOf(h, '<h4 class="cpx-h4">Countries with a benchmark').rows[0][5]; };   // (5: after "ROAS so far")
      BO.bm_rk = [rk(1, [0.3, 3, 60, 360], 360, null, null, 33), rk(3, [0.3, 3, 60, 360], 360, null, null, 33), rk(5, [0.3, 3, null, 120], 120, null, null, 120), rk(0, [0.3, 3, 60, 360], 90, 70, null, -90), rk(0, [0.3, 3, 60, 360], 360, null, null, null)];
      { const h = _.beCard({ roas: [0.2, 0.3, 0.4, 0.5, 0.6, 0.7], bench: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] }, { x: [100, 40, 36, 33, 30, 28], b: [100, 42, 38, 35, 32, 30], e: [6, 2, 2, 2, 2, 2], be: [6, 2, 2, 2, 2, 2], cv: [1, 1, 1, 1, 1, 1], w: '......', wb: '......', p: '000001', q: '000000' });
        BO.ec_hollow = { roas_filled: (h.match(/class="cpx-bep" data-f="1"/g) || []).length, ec_plain: (h.match(/class="cpx-bep"\/>/g) || []).length, ec_data_f: (h.match(/cpx-bep"[^>]*data-f/g) || []).length }; }
      BO.cardnone = ['j', 'k', 'c', 'r', undefined].map(w => txt(_.beCard({ roas: [null, null, null, null, null, null], bench: [null, null, null, null, null, null], fin: [0, 0, 0, 0, 0, 0], cv: [null, null, null, null, null, null], chk: [0, 0, 0, 0, 0, 0] }, null, w)));
      BO.cardnone_null = txt(_.beCard(null, null, 'j'));
      // 16 Nov: the countries that stopped counting from which day ("dr") and the day vs its benchmark in % (all SYNTHETIC)
      const dr = [[2, [['US', 0.14, 'n'], ['JP', 0.12, 'o']]], [4, [['A1', 0.01, 'n'], ['A2', 0.01, 'n'], ['A3', 0.01, 'n'], ['A4', 0.01, 'n'], ['A5', 0.01, 'n'], ['A6', 0.01, 'n'], ['A7', 0.02, 'n'], ['A8', 0.03, 'n']]]];
      const hd = _.beEcDr(dr, '000110');
      // what the eye reads (tags dropped, no space added at a tag): one line a day; each name + share + its short reason, its why on hover
      const vis = h => dec(String(h).replace(/<[^>]+>/g, '')).replace(/\s+/g, ' ').trim();
      const drLines = h => { const m = String(h).match(/^<p class="cpx-fn" title="[^"]*">([\s\S]*)<\/p>$/); return m ? m[1].split('<br>').map(vis) : null; };
      const drSp = h => [...String(h).matchAll(/<span title="([^"]*)">((?:[^<]|<span class="cpx-nv" title="[^"]*">—<\/span>)*)<\/span>/g)].map(m => [vis(m[2]), dec(m[1])]);
      const all = _.beEcDr([[1, [['L1', 0.1, 'n'], ['L2', 0.1, 'o'], ['L3', 0.1, 't'], ['L4', 0.1, 'c'], ['L5', 0.1, 'x'], ['L6', 0.1, 's']]],
        [3, [['L7', 0.1, 'l'], ['L8', 0.1, 'w'], ['L9', 0.1, 'y'], ['M1', 0.1, ''], ['M2', 0.1, 'nn'], ['M3', 0.1, null]]]], '000000');
      const junk = _.beEcDr([[1.5, [['US', 0.1, 'n']]], ['3', [['US', 0.1, 'n']]], [0, [['US', 0.1, 'n']]], [6, [['US', 0.1, 'n']]], [true, [['US', 0.1, 'n']]],
        [2, [[5, 0.1, 'n'], 'x', null, ['', 0.1, 'n']]], [5, [['B1', 0.01, 'n'], ['B2', 0.01, 'n'], ['B3', 0.01, 'n'], ['B4', 0.01, 'n'], ['B5', 0.01, 'n'], ['B6', 0.01, 'n'], ['B7', null, 'n'], ['B8', 0.03, 'n']]],
        [3, [['JP', null, 'n'], ['KR', -1, 'x'], ['TW', 'x', 'o']]]], '000000');
      BER.push(hd, all, junk);
      BO.ecdr = { text: txt(hd), lines: drLines(hd), spans: drSp(hd), titles: (hd.match(/title="([^"]*)"/g) || []).map(t => dec(t.slice(7, -1))),
        all: drSp(all), junk: { lines: drLines(junk), dash: [...junk.matchAll(/<span class="cpx-nv" title="([^"]*)">—<\/span>/g)].map(m => dec(m[1])) },
        none: [_.beEcDr(undefined, '000000'), _.beEcDr([], '000000'), _.beEcDr([[9, [['US', 0.1, 'n']]]], '000000'), _.beEcDr([[2, []]], '000000'),
          _.beEcDr([[2, [['', 0.1, 'n'], [null, 0.1], 'US']]], '000000'), _.beEcDr('x', '000000'), _.beEcDr([[2.5, [['US', 0.1, 'n']]]], '000000')] };
      BO.vsb = [_.beVsB(2.57, 1.76, 'CPI'), _.beVsB(120.96, 168.44, 'ECPM'), _.beVsB(160, 119, 'BE'), _.beVsB(1.0, 1.05, 'CPI'), _.beVsB(null, 1, 'CPI'), _.beVsB(1, 0, 'CPI')].map(h => [txt(h), (h.match(/class="cpx-dl ([^"]*)"/) || [])[1] || '']);
      // the colour is the printed %'s (under the floor unrounded, at it once rounded: coloured) · a day not final: plain, and why
      BO.vsb2 = [_.beVsB(1.2496, 1, 'CPI'), _.beVsB(0.8549, 1, 'ECPM'), _.beVsB(1.2449, 1, 'CPI'), _.beVsB(89.5, 120, 'BE'), _.beVsB(2.57, 1.76, 'CPI', true), _.beVsB(120.96, 168.44, 'ECPM', true), _.beVsB(160, 119, 'BE', true)]
        .map(h => [txt(h), (h.match(/class="cpx-dl ([^"]*)"/) || [])[1] || '', dec((h.match(/title="([^"]*)"/) || [])[1] || '')]);
      // the countries table: the % inside its B span (one span), plain on a provisional day; the BE % on an exact / model day only
      const pvRow = pv => _.beDet({ d: '2026-02-10', age: pv ? 2 : 50, cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, 30, null, null, 400, 0, [0.2, 4, 20, 400]]], unc: [], now: ['no', 2, 0.5] }, 1, pv);
      const hpv = pvRow(true), hnp = pvRow(false); BER.push(hpv, hnp);
      BO.pvdet = { pv: dlOf(hpv), np: dlOf(hnp), row: tblOf(hpv, '<h4 class="cpx-h4">Countries with a benchmark').rows[0], row_np: tblOf(hnp, '<h4 class="cpx-h4">Countries with a benchmark').rows[0],
        one: (ctyT(hnp).match(/<span class="cpx-bi" title="[^"]*"> · [^<]* <span class="cpx-dl [^"]*" title="[^"]*">[^<]*<\/span><\/span>/g) || []).length };
      BO.bm_rk2 = [rk(2, [0.3, 3, 60, 360], 360, null, null, 33), rk(4, [0.3, 3, 60, 360], 360, null, null, 33), rk(5, [0.3, 3, 60, 360], 360, null, null, 120),
        rk(6, [0.3, 3, 60, 360], 360, null, null, 120), rk(6, [0.3, 3, null, 120], 120, null, null, 120), rk(0, [0.3, 3, 60, 360], 360, 20, 50, 33)];
      BO.cardnone_svg = [_.beCard(null, null, 'j'), _.beCard({ roas: [null, null, null, null, null, null], bench: [null, null, null, null, null, null] }, null, 'r')].map(h => h.includes('<svg'));
      BO.cardends = { first: svgOf(_.beCard({ roas: [0.451, 0.5, 0.6, 0.7, 0.8, 1.084], bench: [0.4, 0.4, 0.4, 0.4, 0.4, 0.4], fin: [1, 1, 1, 1, 1, 1], cv: [1, 1, 1, 1, 1, 1], chk: [1, 0, 0, 0, 0, 1] })), plain: svgOf(_.beCard({ roas: [0.451, 0.5, 0.6, 0.7, 0.8, 1.084], bench: [0.4, 0.4, 0.4, 0.4, 0.4, 0.4], fin: [1, 1, 1, 1, 1, 1], cv: [1, 1, 1, 1, 1, 1], chk: [0, 0, 0, 0, 0, 0] })) };
      BO.cardnew = { all_chk: (o.match(/<p class="cpx-vm">/g) || []).length, old: _.beCard(cd), old_plain: _.beCard(Object.assign({ cv: null, chk: null }, cd)), skip_nf: vm(p) }; }
    BO.zw = { app: txt(_.beRow({ d: '2026-01-10', age: 80, sp: 100, inst: 10, real: [], unc: [], cty: [], app: { be: [61, 61, 61], lim: 360, roas: [], lo: [0.1], hi: [0.1] }, now: ['no', 60, 0.99, 1] }, 'Alpha', [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360]).match(/<td>([\s\S]*?)<\/td>/g)[1].replace(/<[^>]+>/g, '')),
      cty: txt((_.beDet({ d: '2026-01-10', age: 80, cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, 61, 61, 61, 360, 0]], unc: [], now: ['no', 60, 0.99, 1] }, 1, false).match(/<td>(<b>day[\s\S]*?)<\/td>/) || [])[1] || '') };
    // a day opened: its countries, the "data kam" line (names on tap), its ROAS card (values printed on the points)
    const dayAt = async (d, o) => { const h = await beGo(Object.assign({ OPEN: ID.a, BOPEN: d }, o || {})); const x = bedOf(h) || '';
      return { row: rowsOf(h).find(r => r.d === d), n: (h.match(/class="cpx-bedr"/g) || []).length, cty: tblOf(x, '<h4 class="cpx-h4">Countries with a benchmark'), cty_h4: txt((x.match(/<h4 class="cpx-h4">(Countries with a benchmark[^<]*)</) || [])[1] || ''),
        kam: txt((x.match(/<p class="cpx-vm"><span title="[^"]*">([\s\S]*?)<\/p>/) || [])[1] || ''), kam_t: dec((x.match(/<p class="cpx-vm"><span title="([^"]*)"/) || [])[1] || ''),
        names: txt((x.match(/<p class="cpx-fn cpx-beu">([\s\S]*?)<\/p>/) || [])[1] || ''), note: txt((x.match(/<p class="cpx-note">([\s\S]*?)<\/p>/) || [])[1] || ''),
        pv: x.includes('⏳ <b>Abhi final nahi</b>'), card: cardOf(h), html: x }; };
    CURV = 'USD'; BO.d25 = await dayAt('2026-03-25'); BO.d25u = await dayAt('2026-03-25', { BUNC: true }); CURV = 'INR';
    BO.d25i = await dayAt('2026-03-25');
    for (const d of ['2026-03-15', '2026-03-21', '2026-03-23', '2026-03-26', '2026-03-28', '2026-03-29']) BO['d' + d.slice(8)] = await dayAt(d);
    BO.d26h = BO.d26.html;   // (the opened day's raw html: the card's <title>s and the B lines)
    BO.dl = { d25: dlOf(BO.d25.html), d26: dlOf(BO.d26.html) };   // (25 Mar final: coloured; 26 Mar provisional: plain)
    for (const k in BO) if (/^d\d\d/.test(k)) delete BO[k].html;
    // taps through the screen's own handler: one day open at a time, the same day again closes it, a non-date does nothing; the names
    await beGo({ OPEN: ID.a }); const st = () => ({ open: _.get().BOPEN, unc: _.get().BUNC, n: (SCREEN.innerHTML.match(/class="cpx-bedr"/g) || []).length,
      exp: [...SCREEN.innerHTML.matchAll(/class="cpx-bedb" data-cpx-bed="([^"]+)" aria-expanded="true"/g)].map(m => m[1]) });
    BO.taps = [];
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-25' }); BO.taps.push(st());
    clickD('[data-cpx-beu]'); BO.taps.push(Object.assign(st(), { names: SCREEN.innerHTML.includes('class="cpx-fn cpx-beu"') }));
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-15' }); BO.taps.push(st());                          // another day: the first closes, its names too
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-15' }); BO.taps.push(st());                          // the same day again: closed
    clickD('[data-cpx-bed]', { cpxBed: '"><x>' }); BO.taps.push(st());                               // not a date: nothing
    tapId = ID.b; _.set({ BOPEN: '2026-03-25', BUNC: true }); tap('[data-cpx-app]'); BO.taps.push(Object.assign(st(), { app: _.get().OPEN, tab: _.get().TAB }));   // another app: its Chart, nothing open
    // 🔎 the amber line's link (CPX.beOpen): that app's Breakeven with the day open — from another app's tab with another day and
    // its names open; the users switch (Organic here) stays the viewer's; the drawn day found, scrolled to the middle, flashed
    { const calls = [], ROWF = { classList: { add: c => calls.push('+' + c), remove: c => calls.push('-' + c) }, scrollIntoView: o => calls.push('scroll:' + o.block) };
      const QS = []; SCREEN.querySelector = s => { QS.push(s); return s === 'tr[data-cpx-bed="2026-03-25"]' ? ROWF : null; };
      _.set({ OPEN: ID.b, TAB: 'ch', BOPEN: '2026-03-15', BUNC: true, BSRC: 'o', DN: 90 });
      const nm = CPX.beOpen(ID.a, '2026-03-25'), g = _.get();
      BO.link = { name: nm, st: [g.OPEN === ID.a, g.TAB, g.BOPEN, g.BUNC, g.BSRC, g.DN], calls: calls.slice(), sel: [...new Set(QS)] };
      // not an app of the list / not a date: null, nothing changed (the open day stays)
      BO.link.bad = [CPX.beOpen('ca-app-pub-0000000000000000~9999999999', '2026-03-15'), CPX.beOpen(ID.a, '"><x>')];
      BO.link.kept = _.get().BOPEN === '2026-03-25' && _.get().TAB === 'be';
      BO.link.name2 = CPX.nameOf(ID.b); SCREEN.querySelector = () => null;
      // an app hidden in Settings: no name (no button), no link
      BO.link.hidden = [CPX.nameOf(ID.h), CPX.beOpen(ID.h, '2026-03-25')];
      // two taps before either day is drawn: only the newest seek acts (the older one stops — never its flash / scroll)
      const T0 = ctx.setTimeout, Q = []; ctx.setTimeout = f => { Q.push(f); return 0; };
      const c2 = []; SCREEN.querySelector = s => ({ classList: { add: c => c2.push(s + ' +' + c), remove: () => {} }, scrollIntoView: () => c2.push(s + ' scroll') });
      try { CPX.beOpen(ID.a, '2026-03-15'); CPX.beOpen(ID.b, '2026-03-25'); while (Q.length) Q.shift()(); } finally { ctx.setTimeout = T0; }
      BO.link.race = c2; SCREEN.querySelector = () => null; }
    // keep(): the tapped day stays where it was (1280 / 375); the page's height held through the repaint
    BO.keep = {};
    for (const w of [1280, 375]) { await beGo({ OPEN: ID.a }); ctx.window.innerWidth = w; SCROLL = []; let n = 0; const QS = [];
      const ROW = { getBoundingClientRect: () => ({ top: n++ === 0 ? 300 : 420 }) }; SCREEN.querySelector = s => { QS.push(s); return s === '[data-cpx-bed="2026-03-25"]' ? ROW : null; };
      clickD('[data-cpx-bed]', { cpxBed: '2026-03-25' }); BO.keep[w] = { dy: SCROLL.slice(), open: _.get().BOPEN, held: SCREEN.style.minHeight, sel: [...new Set(QS)] };
      n = 0; SCROLL = []; QS.length = 0; SCREEN.querySelector = s => { QS.push(s); return s === '[data-cpx-beu]' ? ROW : null; };
      clickD('[data-cpx-beu]'); BO.keep[w].beu = { dy: SCROLL.slice(), unc: _.get().BUNC, sel: [...new Set(QS)] }; SCREEN.querySelector = () => null; }
    ctx.window.innerWidth = 1280;
    // missing / failed / refused: Gamma's file is not there (⚠️ + Try again, then it loads), Delta has no entry, Epsilon a bad key
    // (never fetched), Beta no judged day; a file of another key / another version refused; a bad pointer = an older build
    LOADS = []; const hC = await beGo({ OPEN: ID.c }); BO.gamma = { text: txt(hC), retry: (hC.match(/data-cpx-retry="([^"]+)"/) || [])[1], loads: beL() };
    const fC = 'be_' + KEY.c + '.json.gz';
    FX.FILES[fC] = { v: 1, key: KEY.c, origin: '2026-03-30', grid: [0, 1, 2, 3, 6, 13, 30, 60, 90, 120, 180, 270, 360], calib: '2026-03-28', skill: { auc: [null, null, null], c: null, n: 3 },
      days: [{ d: '2026-03-25', age: 4, sp: 120, inst: 300, cov: 1, app: { be: [30, 20, 60], lim: 360, roas: [0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1, 1.2, 1.4, 1.5, 1.7, 1.8, 1.9], lo: [], hi: [] }, unc: [],
        cty: [['IN', 1, 0.4, 3, 0.5, 0.7, 0.9, 30, 20, 60]], card: { roas: [0.2, null, null, null, null, null], bench: [null, null, null, null, null, null] }, now: ['no', 4, 0.25] }] };
    LOADS = []; SCREEN._on.click[0]({ target: { closest: s => s === '[data-cpx-retry]' ? { dataset: { cpxRetry: fC } } : null } }); await settle(); CPX.paint();
    _.set({ BOPEN: '2026-03-25' }); CPX.paint(); const hC2 = tbOf(SCREEN.innerHTML); BER.push(hC2);
    Object.assign(BO.gamma, { after: beL(), text2: txt(hC2), rows: rowsOf(hC2), card: cardOf(hC2), kam: (bedOf(hC2) || '').includes('spend: data kam') });
    LOADS = []; BO.delta = { text: txt(await beGo({ OPEN: ID.d })), loads: beL() };
    LOADS = []; BO.eps = { text: txt(await beGo({ OPEN: ID.e })), loads: beL(), a: _.beA(ID.e) };
    BO.beta = txt(await beGo({ OPEN: ID.b }));
    const fA = 'be_' + KEY.a + '.json.gz', FA0 = FX.FILES[fA];
    FX.FILES[fA] = Object.assign({}, FA0, { key: 'ffffffffffff' }); BO.wrong_key = txt(await beGo({ OPEN: ID.a }));
    FX.FILES[fA] = Object.assign({}, FA0, { v: 2 }); BO.wrong_v = txt(await beGo({ OPEN: ID.a }));
    FX.FILES[fA] = Object.assign({}, FA0, { days: 'x' }); BO.wrong_days = txt(await beGo({ OPEN: ID.a })); FX.FILES[fA] = FA0;
    const BP0 = FX.DATA.be; FX.DATA.be = Object.assign({}, BP0, { v: 2 }); LOADS = []; BO.bad_ptr = { text: txt(await beGo({ OPEN: ID.a })), loads: beL() };
    FX.DATA.be = Object.assign({}, BP0, { apps: [] }); BO.bad_apps = txt(await beGo({ OPEN: ID.a })); FX.DATA.be = BP0;
    // the ₹ rate of a day: the day's own (DATA) · the one rate when DATA has no spend that day · a ₹ base: the page's usd_inr · no
    // rate: the file's $ as it is (never a wrong ₹); a "..." fold marker = "…"
    CURV = 'INR'; BO.k = { day: _.beK('Alpha App', '2026-03-25'), none: _.beK('Nope App', '2026-03-25') };
    const BC0 = ctx.baseCur, UI0 = FX.DATA.usd_inr; ctx.baseCur = () => 'INR'; FX.DATA.usd_inr = 80; BO.k.base = _.beK('Alpha App', '2026-03-25');
    delete FX.DATA.usd_inr; BO.k.base_none = _.beK('Alpha App', '2026-03-25');
    { const hK = await beGo({ OPEN: ID.a, BOPEN: '2026-03-25' }); BO.k.row = rowsOf(hK).find(r => r.d === '2026-03-25').cells[6];
      BO.ecOpen = { panel: (bedOf(hK) || '').includes('eCPM index (1 day = 100)'), table: (bedOf(hK) || '').includes('<table class="cpx-t cpx-bect">') }; BO.k.cpi = tblOf(bedOf(hK) || '', '<h4 class="cpx-h4">Countries with a benchmark').rows.map(r => r[2]); }
    ctx.baseCur = BC0; FX.DATA.usd_inr = UI0;
    { const D0 = FX.FILES[fA].days, i = D0.findIndex(x => x.d === '2026-03-25'), u0 = D0[i].unc; D0[i].unc = [['BR', 0.1], ['...', 0.05]];
      const hF = await beGo({ OPEN: ID.a, BOPEN: '2026-03-25', BUNC: true }); BO.fold = { kam: txt((hF.match(/<p class="cpx-vm"><span title="[^"]*">([\s\S]*?)<\/p>/) || [])[1] || ''),
        names: txt((hF.match(/<p class="cpx-fn cpx-beu">([\s\S]*?)<\/p>/) || [])[1] || '') }; D0[i].unc = u0; }
    // hostile text (Zeta's file): escaped everywhere, a day with a bad date dropped, a day of junk values all "—"
    const hZ = await beGo({ OPEN: ID.z }), hZ1 = await beGo({ OPEN: ID.z, BOPEN: '2026-03-25', BUNC: true }), hZ2 = await beGo({ OPEN: ID.z, BOPEN: '2026-03-26' }), HZ = hZ + hZ1 + hZ2;
    BO.hostile = { raw: ['<img src=x onerror=alert(8)>', '"><b>x</b>', '<i>', '<b>9</b>'].filter(s => HZ.includes(s)), esc: ['&lt;img src=x onerror=alert(8)&gt;', '&quot;&gt;&lt;b&gt;x&lt;/b&gt;'].map(s => HZ.includes(s)),
      rows: rowsOf(hZ).map(r => ({ d: r.d, cells: r.cells, titles: r.titles })), sure: txt((hZ.match(/<p class="cpx-vd">([\s\S]*?)<\/p>/) || [])[1] || ''),
      d25: { cty: tblOf(bedOf(hZ1) || '', '<h4 class="cpx-h4">Countries with a benchmark'), names: txt((hZ1.match(/<p class="cpx-fn cpx-beu">([\s\S]*?)<\/p>/) || [])[1] || ''), card: cardOf(hZ1) },
      d26: txt(bedOf(hZ2) || '') };
    // the developer copy: nothing (no pointer, no fetch, no screen)
    ctx.window.__DEV_VIEW__ = true; reset(); LOADS = []; _.set({ OPEN: ID.a, TAB: 'be' }); CPX.paint(); await settle();
    BO.dev = { p: _.beP(), a: _.beA(ID.a), html: SCREEN.innerHTML, loads: beL() }; ctx.window.__DEV_VIEW__ = false;
    // phone width: every table of the tab inside a scroll box (.cpx-x), the open day in a box of the table's box (td colspan 9 →
    // .cpx-bed: its CSS keeps it exactly the box's visible width), the card an SVG that scales (a viewBox, no fixed size), no inline
    // style / width anywhere; the rows all 9 cells
    const hP = await beGo({ OPEN: ID.a, BOPEN: '2026-03-15', BUNC: true }); ctx.window.innerWidth = 375; const hP2 = await beGo({ OPEN: ID.a, BOPEN: '2026-03-15', BUNC: true }); ctx.window.innerWidth = 1280;
    { const RD = miniDom(hP), anc = (e, f) => { for (let x = e.parentNode; x && x.tagName !== '#R'; x = x.parentNode) if (f(x)) return x; return null; };
      const bed = RD.querySelector('.cpx-bed'), td = bed && bed.parentNode, main = RD.querySelector('table');
      BO.layout = { same: hP === hP2, tables: RD.querySelectorAll('table').map(t => { const b = anc(t, x => x.cls().includes('cpx-x')); return b ? b.getAttribute('class') : null; }),
        bed: bed ? { td: td.tagName, cls: td.getAttribute('class'), span: td.getAttribute('colspan'), box: !!anc(bed, x => x.cls().includes('cpx-bex')) } : null,
        svgs: RD.querySelectorAll('svg').map(s => [s.getAttribute('class'), s.getAttribute('viewBox'), s.getAttribute('width'), s.getAttribute('height'), s.getAttribute('style')]),
        style: /\sstyle="/.test(hP), widths: (hP.match(/\swidth="[^"]*"/g) || []).length,
        head: main.querySelectorAll('th').length - (bed ? bed.querySelectorAll('th').length : 0),
        cells: RD.querySelectorAll('tr.cpx-ber').map(r => r.children.filter(c => c.tagName === 'TD').length) }; }
    // every render: cpx- classes only (the new ones defined in the page's CSS), ids unique per render, no junk words
    const BH = BER.join('');
    BO.classes = [...new Set((BH.match(/class="[^"]*"/g) || []).flatMap(c => c.slice(7, -1).split(/\s+/)).filter(Boolean))];
    BO.dup_ids = BER.map(h => [...h.matchAll(/\sid="([^"]*)"/g)].map(m => m[1])).filter(L => L.length !== new Set(L).size);
    BO.ids = [...new Set([...BH.matchAll(/\sid="([^"]*)"/g)].map(m => m[1]))];
    BO.bad_words = ['undefined', 'NaN', '[object Object]', 'Infinity', 'null'].filter(w => BER.some(h => txt(h).includes(w)));
    // ── ⚖️ an old file (no "src": the build's be_paid off) is today's tab, byte for byte: every state of the tab rendered with the
    // users switch on Organic too and an "org" pointer present (neither may change anything, nor fetch anything more) → one
    // SHA-256, pinned in the test to the 16 Nov 2026 page's (this block run on that page gives the same: _.set ignores BSRC there) ──
    { const OR = [], FA = FX.FILES['be_' + KEY.a + '.json.gz'], DS = FA.days.map(x => x.d); FX.DATA.be.apps[ID.a].org = 'be_' + KEY.a + '_o.json.gz'; LOADS = [];
      const g = async o => { OR.push(await beGo(o)); };
      for (const cur of ['INR', 'USD']) { CURV = cur;
        for (const sw of ['p', 'o']) {
          await g({ OPEN: ID.a, BSRC: sw }); for (const d of DS) await g({ OPEN: ID.a, BOPEN: d, BSRC: sw });
          await g({ OPEN: ID.a, BOPEN: '2026-03-25', BUNC: true, BSRC: sw }); await g({ OPEN: ID.a, DN: 5, BSRC: sw });
          for (const id of [ID.b, ID.c, ID.d, ID.e, ID.z]) await g({ OPEN: id, BSRC: sw });
          await g({ OPEN: ID.z, BOPEN: '2026-03-25', BUNC: true, BSRC: sw }); await g({ OPEN: ID.z, BOPEN: '2026-03-26', BSRC: sw }); } }
      CURV = 'INR'; delete FX.DATA.be.apps[ID.a].org;
      BO.guard = { sha: require('crypto').createHash('sha256').update(OR.join('\u0000')).digest('hex'), n: OR.length, org: LOADS.filter(f => /_o\.json\.gz$/.test(f)),
        sw: OR.filter(h => /data-cpx-besrc|cpx-besw|Organic/.test(h)).length };
      // ⚖️ 20 Nov 2026 ("haan ROAS ab tak dikhao"): the countries table's "ROAS so far" is the only change — an old file's rows
      // have no c[13], so each of its cells is "—"; that column taken out, every render is the 16 Nov page's byte for byte
      const RSFH = '<th class="cpx-ben" title="ab tak ki asli kamai ÷ spend; B = benchmark usi din par">ROAS so far</th>',
        RSFD = '<td class="cpx-ben"><span class="cpx-nv" title="is country ka ab tak ka ROAS nahi aaya">—</span></td>';
      // … and 12 Dec 2026: "data check" explained only where a day carries it, never in the card's footnote or the head's title
      const DCW = ' · data check = us din ka GA4 data adhoora hai aur bhara nahi ja saka — number asal se alag ho sakte hain (kyun: din kholein)', bk = h => h.split(DCW).join('')
        .split('apne asli ROAS pe) · saare Google Ads').join('apne asli ROAS pe) · data check = us din ke pehle hafte me GA4 data me gap (AdMob me kamai normal thi) — uske number asal se kam dikh sakte hain · saare Google Ads')
        .split('ya beyond data">Breakeven').join('ya beyond data · data check: us din ke pehle hafte me GA4 data me gap — number asal se kam dikh sakte hain">Breakeven')
        .split('N din baad) · khokhla').join('N din baad) · data check wale point nahi dikhaye (beech ke kisi din GA4 ka country data adhoora aaya) · khokhla');
      BO.guard.strip = require('crypto').createHash('sha256').update(OR.map(h => bk(h).split(RSFH).join('').split(RSFD).join('').split('<table class="cpx-t cpx-btc">').join('<table class="cpx-t">')).join('\u0000')).digest('hex');   // (+ the countries table's class: its width steps)
      BO.guard.rsf = OR.reduce((n, h) => n + h.split(RSFD).length - 1, 0); BO.guard.rsfh = OR.reduce((n, h) => n + h.split(RSFH).length - 1, 0); }
    // ── ⚖️ the users switch (owner, 16 Nov 2026: "google ads and organic dono ka alag alag dekh saku esa kar do"; cpx_fixture.js
    // paid(): the build's be_paid on) — Google Ads | Organic on top of the tab, the viewer's state, a tap never moves the page; the
    // Google Ads view = today's tab from the Google Ads users' file + its one line; src "a" says the data is every user's (with the
    // walk's progress); Organic: its own file fetched the first time it is opened, refused unless whole, its day table (newest on
    // top, 30 at a time), one day open at a time (its per-age table + the chart), every "—" with its why, escaping, the phone ──
    const PO = {}; out.paid = PO; const PR = [], ORN = [];                    // every render of this block (classes / ids / words); the Organic ones
    const pGo = async (o) => { o = Object.assign({ BSRC: 'p' }, o || {}); let h = await beGo(o);   // (Organic: its file is asked for once the app file is in — one more settle)
      if (o.BSRC === 'o') { await settle(); CPX.paint(); h = tbOf(SCREEN.innerHTML); ORN.push(h); } PR.push(h); return h; };
    const swOf = h => [...h.matchAll(/<button type="button" class="cpx-besb" data-cpx-besrc="([a-z])" aria-pressed="(true|false)">([^<]*)<\/button>/g)].map(m => [m[1], m[2] === 'true', m[3]]);
    const fnOf2 = h => [...h.matchAll(/<p class="cpx-(fn|note|vm)(?: cpx-wait)?">([\s\S]*?)<\/p>/g)].map(m => [m[1], txt(m[2])]);
    const H9 = '<img src=x onerror=alert(9)>';
    FX = FXM.paid(FXM.be(build())); ctx.DATA = FX.DATA;
    const ZA = 'be_' + KEY.a + '_o.json.gz', FBp = FX.FILES['be_' + KEY.a + '.json.gz'];
    // the Google Ads view on src "p": the switch, its one line, then today's tab exactly (the same file without "src", rendered)
    PO.ga = [];
    for (const o of [{ OPEN: ID.a }, { OPEN: ID.a, BOPEN: '2026-03-15' }, { OPEN: ID.a, BOPEN: '2026-03-25', BUNC: true }, { OPEN: ID.a, DN: 5 }]) {
      delete FBp.src; const old = await pGo(o); FBp.src = 'p'; const now = await pGo(o);
      PO.ga.push({ pre: now.slice(0, Math.max(0, now.length - old.length)), tail: now.endsWith(old), sw: swOf(now) }); }
    { const h = await pGo({ OPEN: ID.a, BOPEN: '2026-03-25' }), h2 = await pGo({ OPEN: ID.a, BOPEN: '2026-03-24' });
      PO.ecs = { d25: [...h.matchAll(/class="cpx-tt">([^<]*)</g)].map(m => m[1]), d24: [...h2.matchAll(/class="cpx-tt">([^<]*)</g)].map(m => m[1]) }; }
    // src "a": every user's data, said under the switch with the walk's progress; its Organic view: no file yet, never fetched
    LOADS = []; { const hB = await pGo({ OPEN: ID.b }), hBo = await pGo({ OPEN: ID.b, BSRC: 'o' });
      PO.a = { sw: swOf(hB), lines: fnOf2(hB), swo: swOf(hBo), org: fnOf2(hBo), loads: beL() }; }
    // the line by the build's "pw".st (on its way: busy, no "pw" or a state the page does not know — the progress date then; not
    // there this build: none / fail / off / cal, each its own words, no date) and the Organic view's note beside it (no file: "abhi
    // nahi bana … aane ke baad banega" only while that line says the data is on its way; a src "p" file without one: not this build)
    const PWS = [undefined, { st: 'busy', from: '2026-02-14', next: '2026-02-14' }, { st: 'none', from: '2025-10-01', next: 'x' }, { from: H9, next: H9 }, 'x', [1],
      { st: 'busy', from: '2025-10-01', next: '2025-12-31' }, { st: 'fail', next: '2026-03-01' },
      { st: 'off' }, { st: 'cal', from: '2025-10-01', next: '2026-03-01' }, { st: 'none' }, { st: 'fail', from: '2025-10-01', next: '2026-03-01' }, { st: 'off', from: '2025-10-01', next: '2026-03-01' },
      { st: 'zzz', from: '2025-10-01', next: '2026-03-01' }, { st: H9 }, { st: 'constructor' }, { st: ['none'] }, { st: 'busy' }, { st: 'NONE' }];
    PO.pw = PWS.map(pw => txt(_.beSrcN({ src: 'a', pw }, 'a')));
    PO.pwo = PWS.map(pw => fnOf2(_.beOrg({ id: ID.b, name: 'Beta App' }, { src: 'a', pw }, 'a')));
    PO.pwp = fnOf2(_.beOrg({ id: ID.b, name: 'Beta App' }, { src: 'p' }, 'p'));
    // … and through the tab's own render (Beta's file, each state): the Google Ads view's line, the Organic view's — never a fetch
    { const FB = FX.FILES['be_' + KEY.b + '.json.gz'], pw0 = FB.pw; PO.ast = {};
      for (const st of ['busy', 'none', 'fail', 'off', 'cal']) { FB.pw = { st, from: '2025-10-01', next: '2026-02-14' }; LOADS = [];
        const g = await pGo({ OPEN: ID.b }), o = await pGo({ OPEN: ID.b, BSRC: 'o' });
        PO.ast[st] = { ga: fnOf2(g)[0], org: fnOf2(o), loads: beL().filter(f => /_o\.json\.gz$/.test(f)) }; }
      FB.pw = pw0; }
    // lazy: the Google Ads view never fetches the Organic file; a tap on Organic does (once), ⏳ while it loads, then the table
    reset(); _.set({ OPEN: ID.a, TAB: 'be', BOPEN: null, BSRC: 'p' }); LOADS = []; URLS = []; CPX.paint(); await settle(); CPX.paint();
    PO.lazy = { ga: beL(), sw: swOf(SCREEN.innerHTML) };
    clickD('[data-cpx-besrc]', { cpxBesrc: 'o' });
    PO.lazy.tap = { src: _.get().BSRC, sw: swOf(SCREEN.innerHTML), wait: fnOf2(tbOf(SCREEN.innerHTML)), loads: beL(), urls: URLS.filter(u => u.includes('_o.json.gz')) };
    await settle(); CPX.paint(); PO.lazy.loaded = { table: SCREEN.innerHTML.includes('id="cpx-beox"'), loads: beL() };
    clickD('[data-cpx-besrc]', { cpxBesrc: 'p' }); PO.lazy.back = { src: _.get().BSRC, table: SCREEN.innerHTML.includes('id="cpx-bex"'), org: SCREEN.innerHTML.includes('id="cpx-beox"') };
    clickD('[data-cpx-besrc]', { cpxBesrc: 'o' }); await settle(); PO.lazy.again = beL().filter(f => f === ZA).length;
    // a late Organic file fills the tab's slot (arrive): the app file first, then its Organic file — no paint in between
    { const SL = { 'cpx-vls': { innerHTML: '' }, 'cpx-tb': { innerHTML: '' } }, gid = ctx.document.getElementById; ctx.document.getElementById = k => SL[k] || null;
      reset(); _.set({ OPEN: ID.a, TAB: 'be', BOPEN: null, BSRC: 'o' }); LOADS = []; CPX.paint(); const lw = fnOf2(tbOf(SCREEN.innerHTML)); await settle();
      PO.arrive = { wait: lw, slot: SL['cpx-tb'].innerHTML.includes('id="cpx-beox"'), loads: beL() }; ctx.document.getElementById = gid; }
    // failed → ⚠️ + Try again (its own file), the retry loads it; refused (another key / v / no days / card ages not from 0 up) → ⚠️
    FAIL.add(ZA); LOADS = []; { const h = await pGo({ OPEN: ID.a, BSRC: 'o' }); PO.fail = { lines: fnOf2(h), retry: (h.match(/data-cpx-retry="([^"]+)"/) || [])[1], loads: beL() }; }
    FAIL.delete(ZA); LOADS = []; clickD('[data-cpx-retry]', { cpxRetry: ZA }); await settle(); CPX.paint(); PO.fail.after = { loads: beL(), table: SCREEN.innerHTML.includes('id="cpx-beox"') };
    { const Z0 = FX.FILES[ZA], refuse = async o => { FX.FILES[ZA] = Object.assign({}, Z0, o); const h = await pGo({ OPEN: ID.a, BSRC: 'o' }); FX.FILES[ZA] = Z0; return fnOf2(h).map(l => l[1]).pop(); };
      PO.refused = {}; for (const [k, o] of [['key', { key: 'ffffffffffff' }], ['v', { v: 2 }], ['days', { days: 'x' }], ['ages1', { ages: [1, 2, 3, 4, 7, 14, 30, 60] }], ['agesd', { ages: [0, 2, 1, 3, 6, 13, 30, 60] }],
        ['agesf', { ages: [0, 1.5, 2, 3, 6, 13, 30, 60] }], ['ages0', { ages: [] }], ['noages', { ages: undefined }]]) PO.refused[k] = await refuse(o); }
    // the pointer: anything but this app's own Organic name → no file (never fetched), as no "org" at all
    { const O0 = FX.DATA.be.apps[ID.a].org; PO.ptr = {};
      for (const [k, v] of [['other', 'be_' + KEY.z + '_o.json.gz'], ['path', '../' + ZA], ['app', 'be_' + KEY.a + '.json.gz'], ['none', undefined]]) {
        if (v === undefined) delete FX.DATA.be.apps[ID.a].org; else FX.DATA.be.apps[ID.a].org = v; LOADS = [];
        PO.ptr[k] = { lines: fnOf2(await pGo({ OPEN: ID.a, BSRC: 'o' })), loads: beL().filter(f => /_o\.json\.gz$/.test(f)), o: _.beO(ID.a) }; }
      FX.DATA.be.apps[ID.a].org = O0; }
    // the day table ($ view, then ₹): newest on top, 30 at a time
    CURV = 'USD'; { const h = await pGo({ OPEN: ID.a, BSRC: 'o' });
      PO.table = { head: [...h.matchAll(/<th([^>]*)>([^<]*)<\/th>/g)].map(m => [m[2], dec((m[1].match(/title="([^"]*)"/) || [])[1] || '')]), rows: rowsOf(h), more: /data-cpx-more="1"/.test(h),
        lines: fnOf2(h), sw: swOf(h), open: (h.match(/class="cpx-bedr"/g) || []).length, box: (h.match(/<div class="(cpx-x[^"]*)" id="cpx-beox">/) || [])[1],
        dl: [...h.matchAll(/<tr class="cpx-ber[^"]*" data-cpx-bed="([^"]+)">([\s\S]*?)<\/tr>/g)].map(m => { const q = m[2].match(/<span class="cpx-dl ([^"]+)" title="([^"]*)">([^<]*)</); return [dec(m[1]), q ? q[1] : null, q ? dec(q[2]) : null]; }) };
      clickD('[data-cpx-more]'); PO.table.more60 = rowsOf(tbOf(SCREEN.innerHTML)).map(r => r.d); PO.table.dn = _.get().DN; }
    CURV = 'INR'; PO.table_inr = rowsOf(await pGo({ OPEN: ID.a, BSRC: 'o' })).filter(r => ['2026-03-25', '2026-03-26'].includes(r.d)).map(r => [r.d, r.cells[2]]);
    PO.k = { d25: _.beK('Alpha App', '2026-03-25'), d26: _.beK('Alpha App', '2026-03-26') };
    { const AG = FX.FILES[ZA].ages, x = FX.FILES[ZA].days.find(y => y.d === '2026-03-26'), long = Object.assign({}, x, { r: x.r.concat([1]), pu: x.pu.concat([1]) });   // an array longer than the card ages: unknown
      PO.long = rowsOf(_.beORow(long, 'Alpha App', AG))[0].cells; }
    // a day opened ($ view): its per-age table (the days it has lived), the chart (days 1 … 14, every value printed), the notes
    const oDay = async (d, o) => { const h = await pGo(Object.assign({ OPEN: ID.a, BSRC: 'o', BOPEN: d }, o || {})), x = bedOf(h) || '';
      return { n: (h.match(/class="cpx-bedr"/g) || []).length, row: rowsOf(h).find(r => r.d === d), h4: [...x.matchAll(/<h4 class="cpx-h4">([^<]*)<\/h4>/g)].map(m => m[1]),
        tbl: tblOf(x, '<table class="cpx-t cpx-beot">'), dl: [...x.matchAll(/<span class="cpx-dl ([^"]+)" title="([^"]*)">([^<]*)<\/span>/g)].map(m => [m[3], m[1], dec(m[2])]),
        svg: svgOf(x), dots: [...x.matchAll(/<circle [^>]*class="cpx-dot cpx-l2( cpx-benf)?"(?:\/>|><title>([^<]*)<\/title>)/g)].map(m => [!!m[1], m[2] ? dec(m[2]) : null]),
        lines: fnOf2(x), span: (h.match(/<td class="cpx-bedc" colspan="(\d+)">/) || [])[1] }; };
    CURV = 'USD'; PO.d25 = await oDay('2026-03-25'); PO.d15 = await oDay('2026-03-15'); PO.d28 = await oDay('2026-03-28'); PO.d10 = await oDay('2026-03-10'); PO.d29 = await oDay('2026-03-29');
    PO.d27 = await oDay('2026-03-27');
    PO.j10 = await oDay('2026-01-10', { DN: 60 }); CURV = 'INR'; PO.d25i = await oDay('2026-03-25');
    // taps through the screen's handler: one day open at a time (the same day again closes it, a non-date does nothing); the open day
    // is the tab's (switching the view keeps it open where the other view has that day too); the switch sets the page back to 30
    await pGo({ OPEN: ID.a, BSRC: 'o' }); const ost = () => ({ open: _.get().BOPEN, n: (SCREEN.innerHTML.match(/class="cpx-bedr"/g) || []).length,
      exp: [...SCREEN.innerHTML.matchAll(/class="cpx-bedb" data-cpx-bed="([^"]+)" aria-expanded="true"/g)].map(m => m[1]), org: SCREEN.innerHTML.includes('id="cpx-beox"') });
    PO.taps = [];
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-25' }); PO.taps.push(ost());
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-15' }); PO.taps.push(ost());
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-15' }); PO.taps.push(ost());
    clickD('[data-cpx-bed]', { cpxBed: '"><x>' }); PO.taps.push(ost());
    clickD('[data-cpx-bed]', { cpxBed: '2026-03-25' }); clickD('[data-cpx-besrc]', { cpxBesrc: 'p' }); PO.taps.push(Object.assign(ost(), { src: _.get().BSRC, ga: SCREEN.innerHTML.includes('id="cpx-bex"') }));
    clickD('[data-cpx-besrc]', { cpxBesrc: 'o' }); PO.taps.push(Object.assign(ost(), { src: _.get().BSRC }));
    _.set({ DN: 60 }); clickD('[data-cpx-besrc]', { cpxBesrc: 'p' }); PO.taps.push({ dn: _.get().DN, src: _.get().BSRC });
    // the switch never moves the page: the tapped segment back where it was (1280 / 375), the page's height held through the repaint;
    // the segment already on and a junk value: nothing at all
    PO.keep = {};
    for (const w of [1280, 375]) { await pGo({ OPEN: ID.a, BSRC: 'p' }); ctx.window.innerWidth = w; SCROLL = []; let n = 0; const QS = [];
      const BTN = { getBoundingClientRect: () => ({ top: n++ === 0 ? 300 : 420 }) }; SCREEN.querySelector = s => { QS.push(s); return s === '[data-cpx-besrc="o"]' ? BTN : null; };
      clickD('[data-cpx-besrc]', { cpxBesrc: 'o' }); PO.keep[w] = { dy: SCROLL.slice(), src: _.get().BSRC, held: SCREEN.style.minHeight, sel: [...new Set(QS)] };
      SCROLL = []; QS.length = 0; const h0 = SCREEN.innerHTML; clickD('[data-cpx-besrc]', { cpxBesrc: 'o' }); clickD('[data-cpx-besrc]', { cpxBesrc: 'x' });
      PO.keep[w].same = { dy: SCROLL.slice(), sel: QS.slice(), html: SCREEN.innerHTML === h0, src: _.get().BSRC };
      SCREEN.querySelector = () => null; }
    ctx.window.innerWidth = 1280;
    // the switch is the viewer's: another app (its Chart tab first), the Breakeven tab again → still Organic (Beta: src "a", no file)
    { reset(); _.set({ OPEN: ID.a, TAB: 'be', BSRC: 'o' }); CPX.paint(); await settle(); tapId = ID.b; tap('[data-cpx-app]'); const t1 = _.get().TAB; tabTap('be'); await settle(); CPX.paint();
      PO.kept = { tab: t1, src: _.get().BSRC, sw: swOf(SCREEN.innerHTML), lines: fnOf2(tbOf(SCREEN.innerHTML)) }; }
    // hostile text (Zeta's Organic file): escaped, a bad date dropped, junk values a "—" with why, a value past the day's age unread
    CURV = 'USD'; { const z0 = await pGo({ OPEN: ID.z, BSRC: 'o' }), z1 = await pGo({ OPEN: ID.z, BSRC: 'o', BOPEN: '2026-03-25' }), z2 = await pGo({ OPEN: ID.z, BSRC: 'o', BOPEN: '2026-03-26' });
      const all = z0 + z1 + z2;
      PO.hostile = { raw: [H9, '<b>9</b>', '<i>'].filter(s => all.includes(s)), esc: all.includes('&lt;img src=x onerror=alert(9)&gt;'), rows: rowsOf(z0).map(r => ({ d: r.d, cells: r.cells, titles: r.titles })),
        d25: { tbl: tblOf(bedOf(z1) || '', '<table class="cpx-t cpx-beot">'), svg: svgOf(bedOf(z1) || '') }, d26: fnOf2(bedOf(z2) || '') }; }
    CURV = 'INR';
    // the developer copy: no Breakeven at all (nothing fetched)
    ctx.window.__DEV_VIEW__ = true; reset(); LOADS = []; _.set({ OPEN: ID.a, TAB: 'be', BSRC: 'o' }); CPX.paint(); await settle();
    PO.dev = { html: SCREEN.innerHTML, loads: beL(), o: _.beO(ID.a), of: _.beOF(ID.a) }; ctx.window.__DEV_VIEW__ = false;
    // a phone: the same render at 375 px; the day table and the open day's own table in scroll boxes, the open day a box of the table's
    // box (td colspan 4 → .cpx-bed), the chart an SVG that scales, no inline style / width
    { const hP = await pGo({ OPEN: ID.a, BSRC: 'o', BOPEN: '2026-03-25' }); ctx.window.innerWidth = 375; const hP2 = await pGo({ OPEN: ID.a, BSRC: 'o', BOPEN: '2026-03-25' }); ctx.window.innerWidth = 1280;
      const RD = miniDom(hP), anc = (e, f) => { for (let x = e.parentNode; x && x.tagName !== '#R'; x = x.parentNode) if (f(x)) return x; return null; };
      const bed = RD.querySelector('.cpx-bed'), td = bed && bed.parentNode, main = RD.querySelector('table');
      PO.layout = { same: hP === hP2, tables: RD.querySelectorAll('table').map(t => { const b = anc(t, x => x.cls().includes('cpx-x')); return b ? b.getAttribute('class') : null; }),
        bed: bed ? { td: td.tagName, cls: td.getAttribute('class'), span: td.getAttribute('colspan'), box: !!anc(bed, x => x.cls().includes('cpx-bex')) } : null,
        svgs: RD.querySelectorAll('svg').map(s => [s.getAttribute('class'), s.getAttribute('viewBox'), s.getAttribute('width'), s.getAttribute('height'), s.getAttribute('style')]),
        style: /\sstyle="/.test(hP), widths: (hP.match(/\swidth="[^"]*"/g) || []).length, head: main.querySelectorAll('th').length - (bed ? bed.querySelectorAll('th').length : 0),
        cells: RD.querySelectorAll('tr.cpx-ber').map(r => r.children.filter(c => c.tagName === 'TD').length), sw: !!RD.querySelector('.cpx-besw') }; }
    // every render of this block: cpx- classes only, ids unique per render, no junk words
    const PH = PR.join('');
    PO.classes = [...new Set((PH.match(/class="[^"]*"/g) || []).flatMap(c => c.slice(7, -1).split(/\s+/)).filter(Boolean))];
    PO.dup_ids = PR.map(h => [...h.matchAll(/\sid="([^"]*)"/g)].map(m => m[1])).filter(L => L.length !== new Set(L).size);
    PO.ids = [...new Set([...PH.matchAll(/\sid="([^"]*)"/g)].map(m => m[1]))];
    PO.bad_words = ['undefined', 'NaN', '[object Object]', 'Infinity', 'null'].filter(w => PR.some(h => txt(h).includes(w)));
    // the Organic view's own words: never a mark ("data check", "GA4 farak"), no "by day" (its days are "day N tak", defined once
    // under its table)
    PO.owords = { n: ORN.length, bad: ['data check', 'farak', 'nahi gine', 'Day N ='].filter(w => ORN.some(h => txt(h).includes(w))).concat(ORN.some(h => /by day \d/.test(txt(h))) ? ['by day N'] : []),
      tak: ORN.filter(h => / day \d+ tak/.test(txt(h))).length, foot: ORN.filter(h => h.includes('id="cpx-beox"') && !h.includes('Day 1, 2, 3, 4, 7, 14 = install ke din se utne din')).length };
    _.set({ BSRC: 'p' });
    FX = build(); ctx.DATA = FX.DATA;
  } catch (e) { errors.push(String(e && e.stack || e)); }
  console.log(JSON.stringify({ errors, out }));
})();
