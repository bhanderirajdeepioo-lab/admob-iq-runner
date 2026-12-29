// 📱 Native feel on a phone (8 Dec 2026) — the page's own functions (frontend/index.html's largest <script>), cut out by name and
// run for real in a node vm with only the stubs each needs, a fake clock and a page whose height can grow:
//   * navTo: holds the reader's place until the page settles (a file landing above grows it; the browser clamps a scroll to the
//     page's height and its scroll anchoring moves the rows), gives up on a touch / wheel / key, a view change or after 3 s
//     (10 s while the page is still too short for the place);
//   * navLand / navBack / navSib: a Back or a tab tap lands on the view's own place, a new page on the top; the slide direction;
//   * navPeek / navBoot: a reload comes back to its place (the same view only, at most 12 h old);
//   * navWire's scroll memory (not while a restore is pending) and tapWire's press feel (touch / pen only, kept ≥ 90 ms, a move
//     drops it, tall blocks / charts / form fields get none, one 8 ms tick on a real finger tap);
//   * appNm / appChip: the name + a ↗ stuck to its last word (never a line of its own); no ↗ without a store link;
//   * the More page (moreFill / moreGo): the side menu's entries as tiles — same order, the ones hidden for this user left out, the bar's counts.
// Made-up names only. Prints ONE JSON report; tests/test_native_feel_frontend.py asserts on it.
// usage: node native_feel_frontend.js <script.js>
'use strict';
const fs = require('fs'), vm = require('vm');
const src = fs.readFileSync(process.argv[2], 'utf8');
const errors = [];
// one top-level `function name(` up to its matching brace: the page's own text
function fnSrc(name) {
  const i = src.indexOf('\nfunction ' + name + '(');
  if (i < 0) throw new Error('missing function ' + name);
  let d = 0, j = src.indexOf('{', i);
  for (; j < src.length; j++) { const c = src[j]; if (c === '{') d++; else if (c === '}' && --d === 0) break; }
  return src.slice(i + 1, j + 1);
}
const lineOf = pre => { const i = src.indexOf('\n' + pre); if (i < 0) throw new Error('missing ' + pre); return src.slice(i + 1, src.indexOf('\n', i + 1)); };

// ── a fake clock + timers ───────────────────────────────────────────────────────────────────────────────────────────────
let NOW = 1.9e12, tid = 0; const T = [];
const setT = (fn, ms) => { T.push({ at: NOW + (+ms || 0), fn, id: ++tid }); return tid; };
const clearT = id => { const i = T.findIndex(t => t.id === id); if (i >= 0) T.splice(i, 1); };
const advance = ms => { const end = NOW + ms; for (;;) { T.sort((a, b) => a.at - b.at || a.id - b.id); const t = T[0]; if (!t || t.at > end) break; T.shift(); NOW = t.at; t.fn(); } NOW = end; };
class FakeDate extends Date { static now() { return NOW; } }

// ── a page: its height H (grows when a file lands), the browser's clamp, the listeners ─────────────────────────────────────
const P = { H: 5000, y: 0, calls: [] };
const L = { win: {}, doc: {} };
const on = (bag) => (t, f) => { (bag[t] = bag[t] || []).push(f); };
const fire = (bag, t, e) => (bag[t] || []).forEach(f => f(e || {}));
const scrollTo = a => { const top = a && typeof a === 'object' ? a.top : a; P.calls.push(top); P.y = Math.max(0, Math.min(top, P.H - 800)); };
const grow = (dh, above) => { P.H += dh; if (above) P.y += dh; };          // above: the browser's scroll anchoring keeps the rows → y moves
const el = (o = {}) => { const c = new Set(); return { h: 40, w: 60, input: false, disabled: false, chart: null, ...o,
  classList: { add: x => c.add(x), remove: (...a) => a.forEach(x => c.delete(x)), contains: x => c.has(x) }, has: x => c.has(x),
  getBoundingClientRect() { return { height: this.h, width: this.w }; }, matches(sel) { return this.input && /input/.test(sel); } }; };
const tgt = (hit, chart) => ({ closest: s => (/svg/.test(s) ? chart || null : hit) });
const SCREEN = el(), BODY = el(), VIB = [];
const store = {}, IDS = {}, QSA = {}, BAR = {};
const ctx = {
  console, Math, JSON, Number, String, Object, Array, Set, Map, Error, Date: FakeDate, setTimeout: setT, clearTimeout: clearT,
  history: {}, navigator: { vibrate: ms => VIB.push(ms) }, scrollTo, innerHeight: 800,
  addEventListener: on(L.win),
  document: { addEventListener: on(L.doc), documentElement: {}, body: BODY, getElementById: id => IDS[id] || null, querySelectorAll: s => QSA[s] || [],
    querySelector: s => { if (s === '.screen.on') return SCREEN; const m = /^#hub-nav button\[data-hnav="([^"]*)"\]$/.exec(s);
      if (m) return (QSA['#hub-nav button[data-hnav]'] || []).find(b => b.dataset.hnav === m[1]) || null;
      const k = /^\.botbar \[data-hnav="([^"]*)"\],\.botbar \[data-screen="\1"\]$/.exec(s); return k ? BAR[k[1]] || null : null; } },
  localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
  // the view the reader is on: app + screen (the page's own navVK also carries the hub tab and the Studio's pick)
  SCR: 'overview',
  _appStoreUrl: n => (/^Alpha|^Solo/.test(n) ? 'https://play.google.com/store/apps/details?id=demo.' + n.length : null),
  appIconId: () => '<i class="ico"></i>',
};
Object.defineProperty(ctx, 'scrollY', { get: () => P.y });
ctx.document.documentElement = { get scrollHeight() { return P.H; } };
ctx.window = ctx;
ctx.matchMedia = q => ({ matches: q === '(pointer:coarse)' && !!ctx.COARSE }); ctx.PICKS = [];   // (the company switch itself: recorded)
vm.createContext(ctx);
const run = code => vm.runInContext(code, ctx);
try {
  run([lineOf('const NAV='), lineOf('const HUB_DRILL='), 'let APP="", DETAIL_OPEN=false, POPEN="";',
    'function hubScr(){ return SCR; }', 'function navVK(){ return APP+"|"+hubScr(); }', 'function navK(){ return "navstate"; }',
    ...['navSub', 'navWire', 'navTo', 'navLand', 'navBack', 'navSib', 'navAnim', 'navPeek', 'navBoot', 'tapWire', 'hAttr', 'storeLnk', 'appNm', 'appChip', 'moreFill', 'moreGo', 'tchOn', 'tpPick', 'tchPick'].map(fnSrc), 'function tpGo(el){ PICKS.push(el.value); }'].join('\n'));
  run('navWire()');
} catch (e) { errors.push('SETUP ' + e.message); }
const out = {};
const step = (name, fn) => { try { out[name] = fn(); } catch (e) { errors.push(name + ': ' + (e.stack || e.message)); } };
const reset = (H) => { P.H = H; P.calls.length = 0; T.length = 0; run('NAV.want=null'); };
const user = y => { P.y = y; fire(L.win, 'scroll'); };                     // the reader scrolls (the page's own listener saves it)
const view = (app, scr) => { run(`APP=${JSON.stringify(app)}; SCR=${JSON.stringify(scr)}`); };

// 1. a place below a growing page: clamped at first, re-applied as files land, then the anchoring shift undone; done once calm
step('settle', () => {
  reset(1500); view('', 'overview'); run('navTo(2000,navVK())');
  const first = P.y; advance(300); grow(1100); advance(400); grow(600); advance(200); const mid = P.y;
  grow(163, true); const pushed = P.y; advance(200); const back = P.y;
  advance(1000); const pending = run('!!NAV.want'), saved = run('NAV.y["|overview"]'), n = P.calls.length; advance(2000);
  return { first, mid, pushed, back, end: P.y, pending, saved, quiet: P.calls.length === n };
});
// 2. the reader takes over (touch / wheel / key / pointer): no more moves, even as the page grows
step('cancel', () => {
  const r = {};
  for (const t of ['touchstart', 'wheel', 'keydown', 'pointerdown']) {
    reset(1500); view('', 'overview'); run('navTo(2600,navVK())'); advance(200); fire(L.win, t); const n = P.calls.length;
    grow(3000); advance(1500); r[t] = { stopped: P.calls.length === n, y: P.y, pending: run('!!NAV.want') };
  }
  return r;
});
// 3. a different view / 3 s: stop; a top (0) is one plain move
step('stop', () => {
  reset(1500); view('', 'overview'); run('navTo(2600,navVK())'); advance(200); view('Alpha', 'overview'); const n1 = P.calls.length; grow(3000); advance(500);
  const other = { stopped: P.calls.length === n1, pending: run('!!NAV.want') };
  // a page still too short for the place (its files on a slow line): held up to 10 s
  reset(1000); view('', 'overview'); run('navTo(9000,navVK())'); advance(3200); const at3 = run('!!NAV.want'); advance(6600); const at98 = run('!!NAV.want');
  advance(400); const n3 = P.calls.length; advance(1000);
  const cap = { at3, at98, stopped: P.calls.length === n3, pending: run('!!NAV.want') };
  // a page tall enough that never stops moving: 3 s
  reset(20000); view('', 'overview'); run('navTo(9000,navVK())'); let on = true; const jig = () => { if (on) { grow(3); setT(jig, 50); } }; jig();
  advance(2900); const t29 = run('!!NAV.want'); advance(300); const t32 = run('!!NAV.want'); on = false; T.length = 0;
  const moving = { t29, t32, y: P.y };
  reset(5000); run('navTo(0,navVK())'); const top = { calls: P.calls.slice(), pending: run('!!NAV.want') };
  // the file lands after 5 s (a slow line): the place still comes back, then the hold ends once calm
  reset(1000); view('', 'overview'); run('navTo(4000,navVK())'); advance(5000); grow(5000); advance(1500);
  const late = { y: P.y, pending: run('!!NAV.want'), saved: run('NAV.y["|overview"]') };
  // the place fits, a re-render makes the page short (the browser pulls the reader up), it is tall again after 5 s: the place comes back
  reset(5000); view('', 'overview'); run('navTo(4000,navVK())'); advance(200); grow(-4000); P.y = Math.min(P.y, P.H - 800); advance(4800); grow(4000); advance(1500);
  const regrow = { y: P.y, pending: run('!!NAV.want'), saved: run('NAV.y["|overview"]') };
  return { other, cap, moving, late, regrow, top };
});
// 4. scroll memory: saved per view; not while a restore is pending (its own moves would overwrite the place)
step('memory', () => {
  reset(9000); run('NAV.y={}'); view('', 'overview'); user(1234); const a = run('NAV.y["|overview"]');
  run('navTo(3000,navVK())'); P.y = 50; fire(L.win, 'scroll'); const during = run('NAV.y["|overview"]'); advance(1000);
  return { a, during, after: run('NAV.y["|overview"]') };
});
// 5. where a view lands + its slide: new page = top (+ in), Back = its place (+ under), tab = its place (no slide)
step('land', () => {
  reset(9000); run('NAV.y={}; NAV.cur=null; NAV.back=0; NAV.tab=0'); const cls = () => ['nav-in', 'nav-under'].filter(x => SCREEN.has(x)).join() || '-';
  const r = [];
  const rec = (name, f) => { P.calls.length = 0; f(); const slide = cls(), body = BODY.has('navanim'); advance(1000); r.push({ name, y: P.y, slide, body }); };
  view('', 'overview'); rec('first', () => run('navLand()')); user(1500);
  rec('open app', () => { view('Alpha', 'overview'); run('navLand()'); }); user(700);
  rec('back to all', () => run('navBack(()=>{ APP=""; SCR="overview"; })'));
  rec('tab roas', () => run('navSib(()=>{ SCR="roas"; navLand(); })')); user(400);
  rec('tab overview', () => run('navSib(()=>{ SCR="overview"; navLand(); })'));
  rec('drill', () => { view('', 'datewise'); run('navLand()'); }); user(222);
  rec('back from drill', () => run('navBack(()=>{ SCR="overview"; })'));
  rec('app again', () => { view('Alpha', 'overview'); run('navLand()'); });
  rec('studio back', () => run('navBack()'));
  const counters = run('[NAV.back,NAV.tab]');
  let threw = false; try { run('navBack(()=>{ throw new Error("x"); })'); } catch (e) { threw = true; }
  return { r, counters, after_throw: run('[NAV.back,NAV.tab]'), threw, gone: (advance(500), !SCREEN.has('nav-in') && !SCREEN.has('nav-under') && !BODY.has('navanim')) };
});
// 6. a reload: the saved place comes back for the same view only, at most 12 h old
step('reload', () => {
  const peek = v => { store.navstate = typeof v === 'string' ? v : JSON.stringify(v); return run('navPeek()'); };
  const r = { ok: peek({ y: 900, vk: '|overview', t: NOW - 3600e3 }), old: peek({ y: 900, vk: '|overview', t: NOW - 13 * 3600e3 }),
    zero: peek({ y: 0, vk: '|overview', t: NOW }), novk: peek({ y: 900, t: NOW }), junk: peek('{nope'), none: (delete store.navstate, run('navPeek()')) };
  reset(9000); view('', 'overview'); run('navBoot({y:900,vk:"Alpha|overview"})'); advance(1000); r.other = P.calls.slice();
  run('navBoot(null)'); r.nul = P.calls.slice();
  run('navBoot({y:900,vk:"|overview"})'); advance(1000); r.same = P.y;
  return r;
});
// 7. tap feel
step('tap', () => {
  const r = {}; const down = (target, o = {}) => fire(L.doc, 'pointerdown', { target, pointerType: 'touch', isPrimary: true, clientX: 10, clientY: 10, ...o });
  const up = (o = {}) => fire(L.doc, 'pointerup', { pointerType: 'touch', ...o });
  T.length = 0; VIB.length = 0;
  let b = el(); down(tgt(b)); const on0 = b.has('prs'); advance(30); up(); const held = b.has('prs'); advance(59); const at89 = b.has('prs'); advance(2);
  r.button = { on0, held, at89, off: !b.has('prs'), vib: VIB.slice() };
  VIB.length = 0; b = el(); down(tgt(b)); advance(200); up(); advance(0); r.slow = { off: !b.has('prs'), vib: VIB.slice() };
  VIB.length = 0; b = el(); down(tgt(b), { pointerType: 'mouse' }); r.mouse = b.has('prs');
  b = el(); down(tgt(b), { isPrimary: false }); r.second_finger = b.has('prs');
  b = el(); down(tgt(b)); fire(L.doc, 'pointermove', { clientX: 15, clientY: 15 }); const small = b.has('prs');
  fire(L.doc, 'pointermove', { clientX: 20, clientY: 18 }); up(); r.move = { small, dropped: !b.has('prs'), vib: VIB.slice() };
  b = el({ h: 400 }); down(tgt(b)); r.tall = b.has('prs');
  b = el({ input: true }); down(tgt(b)); r.field = b.has('prs');
  b = el({ disabled: true }); down(tgt(b)); r.disabled = b.has('prs');
  b = el(); down(tgt(b, el({ w: 300 }))); r.chart = b.has('prs');
  b = el(); down(tgt(b, el({ w: 20 }))); r.icon = b.has('prs'); up(); advance(100);
  down(tgt(null)); r.nothing = true;
  b = el(); down(tgt(b)); fire(L.win, 'scroll'); r.scroll = b.has('prs');
  b = el(); down(tgt(b)); fire(L.doc, 'pointercancel'); r.cancel = b.has('prs');
  b = el(); down(tgt(b)); fire(L.doc, 'visibilitychange'); r.hidden = b.has('prs');
  VIB.length = 0; b = el(); down(tgt(b), { pointerType: 'pen' }); const pen = b.has('prs'); up({ pointerType: 'pen' }); advance(100); r.pen = { pen, vib: VIB.slice() };
  return r;
});
// 8. app names: the ↗ stays with the last word; no store link = the plain name
step('names', () => ({
  two: run('appNm("Alpha Notes")'), one: run('appNm("Solo")'), none: run('appNm("Beta Clock")'), empty: run('appNm("")'),
  chip: run('appChip("Alpha Notes",16,"x")'), chip_none: run('appChip("Beta Clock",16,"x")'),
}));
// 8b. the Revenue tab's card grid and an app's placement detail (drawn inside the same screen) keep separate places
step('sub', () => ({ grid: run('navSub("placements")'), detail: run('DETAIL_OPEN=true; POPEN="Alpha Notes"; navSub("placements")'),
  closed: run('DETAIL_OPEN=false; navSub("placements")'), other: run('navSub("overview")') }));
// 9. the More page: the side menu's buttons NOT in the bottom bar, as tiles (menu order, an entry hidden for this user left out, Review's count from
//    the bar's More), a tile = its button's tap
step('more', () => {
  const clicks = [];
  const btn = (k, icon, label) => ({ dataset: { hnav: k }, li: { hidden: false }, closest(x) { return x === 'li' ? this.li : null; },
    querySelector: x => (x === '.i' ? { textContent: icon } : null), childNodes: [{ nodeType: 1, textContent: icon }, { nodeType: 3, textContent: ' ' + label + ' ' },
      { nodeType: 1, textContent: '9' }], click() { clicks.push(k); } });
  const badge = (t, on, rvn) => ({ textContent: t, classList: { contains: c => (c === 'on' ? on : c === 'rv-n' ? rvn : false) } });
  const NB = [btn('review', '✅', 'Review'), btn('home', '🏠', 'Home'), btn('alerts', '🔔', 'Alerts'), btn('reco', '💡', 'Recommendations'), btn('settings', '⚙️', 'Accounts & Apps')];
  QSA['#hub-nav button[data-hnav]'] = NB; BAR.home = {}; BAR.alerts = {}; BAR.reco = {};         // what the bottom bar already has
  const GRID = { innerHTML: '' }; IDS['more-grid'] = GRID; IDS['tab-review'] = badge('28', true, true);
  run('moreFill()'); const html = GRID.innerHTML;
  IDS['tab-review'] = badge('28', true, false); run('moreFill()'); const red = GRID.innerHTML;
  IDS['tab-review'] = badge('', false, true); NB[4].li.hidden = true; run('moreFill()'); const none = GRID.innerHTML;
  run('moreGo("settings"); moreGo("nope")');
  delete IDS['more-grid']; let quiet = true; try { run('moreFill()'); } catch (e) { quiet = false; }
  return { html, red, none, clicks, quiet };
});
// 10. the company picker: a phone lets go of the picker's focus, then switches 120 ms later (iOS keeps its option list on screen
//     while the picker is focused); a mouse / keyboard switches at once and the picker keeps its focus
step('pick', () => {
  const blurs = [], mk = v => ({ value: v, blur() { blurs.push(v); } });
  T.length = 0; ctx.COARSE = true; ctx.PK = mk('/t/all/'); run('tpPick(PK)');
  const phone = { blurs: blurs.slice(), picks: ctx.PICKS.slice() };
  advance(100); const at100 = ctx.PICKS.slice(); advance(40); const at140 = ctx.PICKS.slice();
  blurs.length = 0; ctx.PICKS.length = 0; ctx.COARSE = false; ctx.PK = mk('/t/1/'); run('tpPick(PK)');
  const desk = { blurs: blurs.slice(), picks: ctx.PICKS.slice() };
  // every other dropdown: a pick on a phone lets go of the focus; a mouse / keyboard keeps it, so do the picker (it has its own) and any other field
  const pick = (id, tag, touch) => { let n = 0; ctx.COARSE = touch; ctx.EV = { target: { id, tagName: tag, blur() { n++; } } }; run('tchPick(EV)'); return n; };
  const any = { phone: pick('trio-kdau', 'SELECT', true), desk: pick('trio-kdau', 'SELECT', false), picker: pick('tpick', 'SELECT', true), field: pick('q', 'INPUT', true) }; ctx.COARSE = false;
  return { phone, at100, at140, desk, any };
});
console.log(JSON.stringify({ errors, out }));
