// 👥 D35 T1 — the First open module (frontend/index.html, cut out by its markers) run for real in a node vm, SYNTHETIC data only
// (invented app names, fake 12-hex keys, no real id or number):
//   * owner (no TEAM in the page): every view — All apps (Weekly check, Update check, Yesterday, the status chips), a column sort,
//     a status filter, one app (crumb, Checks card, Country control, board), a picked country, an app whose country data has a
//     hole — drawn by this page and by the page from before the team gate (argv[3]); the two must be byte-identical (C-T6);
//   * team (TEAM = true, the team files: the summary without status / why / usual / change, app_id = the key): no status chip,
//     no status filter row, no Status / Usual / Change column, no crumb chip, no per-country chips / Status column / status
//     note; Weekly check, Update check and Yesterday stay; every app of the file is shown (vis() true, even one the owner hid);
//     each table row has as many cells as its head.
// Prints ONE JSON report; tests/test_team_frontend.py asserts on it.   usage: node team_frontend.js <index.html> [<old index.html>]
'use strict';
const fs = require('fs'), vm = require('vm');
const NEW = fs.readFileSync(process.argv[2], 'utf8'), OLD = process.argv[3] ? fs.readFileSync(process.argv[3], 'utf8') : null;
function srcOf(html) {
  const a = html.indexOf('const FO=(()=>{'), b = html.indexOf('function renderFirstOpen(){');
  const M0 = html.indexOf('// ---- the month mover'), M1 = html.indexOf("// ---- a daily chart's period");
  const Y0 = html.indexOf('// ---- dates with their year ----'), Y1 = html.indexOf('// ---- end: dates with their year ----');
  if (a < 0 || b < 0 || M0 < 0 || M1 < M0 || Y0 < 0 || Y1 < Y0) throw new Error('FO module or its helpers not found');
  return html.slice(M0, M1) + html.slice(Y0, Y1) + "\nrefYear=function(){ return '2026'; };\n" + html.slice(a, b) + '\nthis.FO=FO;';
}
const tick = () => new Promise(r => setTimeout(r, 0));
const day = i => new Date(Date.UTC(2026, 7, 1 + i)).toISOString().slice(0, 10);
const K = { a: 'a1b2c3d4e5f6', b: 'b2c3d4e5f6a1', c: 'c3d4e5f6a1b2', h: 'd4e5f6a1b2c3' };
const rows = s2h => Array.from({ length: 60 }, (_, i) => [day(i), 120 + i, 100, Math.round(100 * s2h), 101, Math.round(100 * s2h) + 1, 50, null, null, null]);
const W = { td: day(61), wk: day(52) };
const CHK = {
  a: { ...W, w: { res: 'gira', np: 58.4, wp: 51.9, drop: 6.5, mix: 5.3, tr: 1.07, ag: 0.6667, nb: 6, ud: 900, se: 0.43, n: 2, st: 'language', std: 9.1, cc: 'XA', ccd: 12.5 },
    upd: [{ v: '5.2.0', d: day(55), res: 'rose', b: 52, a: 57.5, dl: 5.5, tr: 1.04, ag: 1, nb: 3, fin: true }],
    day: { d: day(60), res: 'ok', f: 1234, mf: 1200, rf: 1.03, ri: 0.98, src: 'play', nv: '5.2.0', nd: day(59) } },
  b: { ...W, w: { res: 'theek', np: 60, wp: 59.6, drop: 0.4, mix: 0.1, tr: 1.02, ag: 0.5, nb: 4, ud: 300, se: 0.04, n: 0, st: null, std: null, cc: null, ccd: null },
    upd: [{ v: '3.0.0', d: day(57), res: 'fell', b: 70.04, a: 62.2, dl: -7.84, tr: 1.08, ag: 0.8889, nb: 9, fin: true }],
    day: { d: day(60), res: 'fell', f: 412, mf: 1050, rf: 0.39, ri: 0.42, src: 'play', nv: null, nd: null } },
  c: { ...W, w: { res: 'new' }, upd: [{ v: '1.1', d: day(58), res: 'wait' }], day: { d: day(60), res: 'wait', f: null, mf: 700 } },
};
const STATUS = { a: ['Worse', 'low week'], b: ['Better', ''], c: ['Too early', 'country data incomplete'], h: ['Watch', ''] };
const NAME = { a: 'Alpha Notes', b: 'Beta Lens', c: 'Gamma Tiles', h: 'Hidden Kit' };
// one country file (key k): 3 countries, statuses on its summary rows (the team copy keeps them: only app_id changes)
const ccFile = (k, appId, more) => ({ v: 1, key: K[k], app_id: appId, final_till: day(57), first_day: day(0), last_day: day(59), missing: 0, ...(more || {}),
  days: Array.from({ length: 60 }, (_, i) => [day(i), 90, 80, 50, null, { XA: [50, 45, 30], XB: [30, 25, 15], XC: [10, 10, 5] }]),
  summary: [['XA', 'Worse', 0.5, 0.6, -0.1], ['XB', 'Better', 0.66, 0.6, 0.06], ['XC', 'N/A', 0.5, 0.5, 0]].map(([cc, status, s2h, usual, change]) => ({
    cc, status, why: status === 'N/A' ? 'low data' : '', s2h, usual, change, opened: 0.9, opened_usual: 0.9, fo_day: 50, fo_day_usual: 52, final_days: 58, sample: null, share: 0.4 })),
  unnamed: { summary: { fo_day: 2, opened: 0.9, s2h: 0.5, share: 0.02 } } });
function files(team) {
  const id = k => team ? K[k] : 'id-' + k, disp = k => team ? NAME[k] + ' · Example Dev' : NAME[k];
  const ks = team ? ['a', 'b', 'c'] : ['a', 'b', 'c', 'h'];
  const apps = ks.map(k => ({ key: K[k], app: disp(k), app_id: id(k), steps: { splash: 'S', home: 'H', language: 'L' }, steps_changed: k === 'a' ? [{ at: day(30), from: {} }] : [],
    first_day: day(0), final_till: day(57), td: day(61), days: rows(k === 'a' ? 0.5 : 0.7),
    ...(k === 'b' || k === 'c' ? { cc: { file: 'firstopen_cc_' + K[k] + '.json.gz', v: 'c' + k, from: day(0), last: day(59), n: 3, days: 60 } } : {}) }));
  const summary = ks.map((k, i) => { const s = { key: K[k], app: disp(k), status: STATUS[k][0], why: STATUS[k][1], s2h: 0.5 + i / 10, usual: 0.6, change: -0.1 + i / 10,
      s2h_any: 0.55, opened: 0.83, opened_usual: 0.83, fo_day: 100 + 50 * i, fo_day_usual: 120, steps: { language: [0.5, 0.55] }, final_days: 58, sample: null, ...(CHK[k] ? { chk: CHK[k] } : {}) };
    if (team) for (const f of ['status', 'why', 'usual', 'change']) delete s[f];   // the build leaves these out of a team file (S4)
    return s; });
  return { main: { v: 1, apps, summary }, cc: { ['firstopen_cc_' + K.b + '.json.gz']: ccFile('b', id('b')),
    ['firstopen_cc_' + K.c + '.json.gz']: ccFile('c', id('c'), { missing: 18 }) } };   // c: the status window lacks 18 days (the gap note)
}
function el(screen) {
  const e = { _html: '', dataset: screen ? { screen } : {}, style: {}, isConnected: true, offsetHeight: 900,
    get innerHTML() { return e._html; }, set innerHTML(v) { e._html = String(v); },
    addEventListener(t, f) { e['on' + t] = f; }, querySelectorAll: () => [], querySelector: () => null };
  return e;
}
// one page: the module on its own context; returns the snapshot of every view (the screen's html + every element filled by id)
async function views(html, team) {
  const F = files(team), S = el('firstopen'), IDS = {}; let H = '';
  Object.defineProperty(S, 'innerHTML', { get: () => H, set: v => { H = String(v); for (const k of Object.keys(IDS)) delete IDS[k]; } });
  const live = () => H + Object.values(IDS).map(e => e._html).join('');
  const cat = team ? ['a', 'b', 'c'].map(k => ({ app_id: K[k], app_name: NAME[k] + ' · Example Dev' })) : ['a', 'b', 'c', 'h'].map(k => ({ app_id: 'id-' + k, app_name: NAME[k] }));
  const c = {
    console, DATA: { firstopen: { file: 'firstopen.json.gz', v: team ? 'tv1' : 'v1', apps: {} }, apps_catalog: cat }, APP: '',
    document: { querySelector: s => s === '.screen.on' ? { dataset: { screen: 'firstopen' } } : (s === '.screen[data-screen=firstopen]' ? S : null),
      getElementById: id => id !== 'fo-chart' && live().includes('id="' + id + '"') ? (IDS[id] || (IDS[id] = el())) : null },
    screenDiv: () => S, setApp: n => { c.APP = n; },
    fmtD: s => { const p = String(s).split('-'); return (+p[2]) + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+p[1] - 1]; },
    fmtMon: k => ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+String(k).slice(5, 7) - 1] + ' ' + String(k).slice(0, 4),
    hubStChip: k => `<span class="hub-st st-${k}">${k}</span>`,
    appIconId: (id, name, size) => `<span class="aicon" data-iid="${id}" data-ian="${name}" data-sz="${size}"></span>`,
    WD: { sti: { bigda: '🔴 Worse', dhyan: '🟡 Watch', behtar: '🟢 Better', normal: '⚪ Normal', jaldi: '⏳ Too early', lagu: '— N/A' } },
    uniVis: id => id !== 'id-h' && id !== K.c,   // the owner hid one app in Settings (and, on this device, the team's Gamma: never applied in team mode)
    appIdOf: name => (cat.find(x => x.app_name === name) || {}).app_id || '',
    valFlag: cc => '[' + cc + ']', valCtyName: cc => 'Name ' + cc,
    fetchGzJson: u => { const f = String(u).split('?')[0]; return Promise.resolve(JSON.parse(JSON.stringify(f === 'firstopen.json.gz' ? F.main : F.cc[f]))); },
  };
  if (team) c.TEAM = true;
  vm.createContext(c);
  vm.runInContext(srcOf(html), c);
  const FO = c.FO, V = {};
  const snap = () => H + '\n--\n' + Object.keys(IDS).sort().map(k => k + '=' + IDS[k]._html).join('\n');
  const click = (sel, ds) => S.onclick({ target: { closest: s => s === sel ? { dataset: ds } : null } });
  const go = async n => { c.APP = n; FO.paint(); for (let i = 0; i < 4; i++) await tick(); };
  FO.render(); await go('');
  V.all = snap();
  click('[data-fo-sort]', { foSort: 's2h' }); V.sort = snap();
  click('[data-fo-sort]', { foSort: 'app' }); V.sort_app = snap();
  if (!team) { click('[data-fo-filt]', { foFilt: 'Worse' }); V.filt = snap(); click('[data-fo-filt]', { foFilt: 'Worse' }); }
  await go(cat[1].app_name); V.app = snap();
  click('tr[data-fo-ccr]', { foCcr: 'XA' }); for (let i = 0; i < 4; i++) await tick(); V.cc = snap();
  click('[data-fo-ccx]', {}); for (let i = 0; i < 4; i++) await tick();
  await go(cat[2].app_name); V.gap = snap();
  await go(cat[0].app_name); V.app_a = snap();
  return V;
}
(async () => {
  const out = { errors: [] };
  try {
    const now = await views(NEW, false);
    out.owner_views = Object.keys(now);
    if (OLD) {
      const was = await views(OLD, false);
      out.owner_same = Object.keys(now).filter(k => now[k] === was[k]);
      out.owner_diff = Object.keys(now).filter(k => now[k] !== was[k]).map(k => { const a = now[k], b = was[k] || ''; let i = 0; while (i < a.length && a[i] === b[i]) i++;
        return { view: k, at: i, now: a.slice(Math.max(0, i - 80), i + 120), was: b.slice(Math.max(0, i - 80), i + 120) }; });
    }
    // the owner's own view still has every status part (a sanity check of the scenario itself)
    out.owner_has = { chips: now.all.includes('data-fo-filt="Worse"'), rank: now.all.includes('data-fo-sort="rank"'), crumb: /class="fo-crumb">.*?hub-st/.test(now.app),
      ccchips: now.app.includes('data-fo-ccfilt='), ccrank: now.app.includes('data-fo-ccsort="rank"'), gap: now.gap.includes('fo-ccgap'), hidden: !now.all.includes('Hidden Kit') };
    const T = await views(NEW, true), all = T.all, A = [T.all, T.sort, T.sort_app, T.app, T.cc, T.gap, T.app_a].join('\n');
    const cells = h => [...h.matchAll(/<table class="fo-t(?: fo-yt)?"><thead><tr>(.*?)<\/tr><\/thead><tbody>(.*?)<\/tbody>/g)]
      .map(m => [(m[1].match(/<th[ >]/g) || []).length, ...[...m[2].matchAll(/<tr[^>]*>(.*?)<\/tr>/g)].map(r => (r[1].match(/<td[ >]/g) || []).length)]);
    out.team = {
      rows: [...all.matchAll(/<tr class="clk" data-fo-app="([^"]+)"/g)].map(m => m[1]),
      heads: [...all.matchAll(/data-fo-sort="(\w+)"/g)].map(m => m[1]),
      yesterday: all.includes('<th class="fo-yd" title="kal ka haal, sirf jaankari, alarm nahi">Yesterday</th>'),
      weekly: all.includes('id="fo-wk"'), update: all.includes('id="fo-up"'),
      title: (all.match(/<h3>(All apps[^<]*)<\/h3>/) || [])[1],
      // (the Steps card's "vs usual" stays: its step numbers are in the team file — only Splash → Home's usual is not)
      status_words: ['data-fo-filt', 'data-fo-ccfilt', 'data-fo-sort="rank"', 'data-fo-ccsort="rank"', 'status chip pe tap', 'Status = ', '<b>Status</b>', 'fo-ccgap',
        'Is status me koi', 'low week', 'country data incomplete', 'class="fo-stc"><span class="hub-st'].filter(w => A.includes(w)),
      crumbs: [...A.matchAll(/<div class="fo-crumb">(.*?)<\/div>/g)].map(m => m[1].replace(/<[^>]+>/g, '|')),
      board_heads: [...T.app.matchAll(/data-fo-ccsort="(\w+)"/g)].map(m => m[1]),
      cells: [T.all, T.app, T.cc].map(cells),
    };
  } catch (e) { out.errors.push(String(e && e.stack || e)); }
  console.log(JSON.stringify(out));
})();
