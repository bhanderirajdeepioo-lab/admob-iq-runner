// 🗂 Review Studio — the page side, run for real: the dashboard script (frontend/index.html's largest <script>) in a node
// vm with stub browser globals and a tiny DOM (elements that keep their children, ids and innerHTML), on a synthetic
// Studio file + card document the REAL build code made (tests/test_review_studio_frontend.py). The Review API is a mock
// fetch that answers like the Worker and records every request. Prints ONE JSON report; the Python test asserts on it.
//   usage: node review_studio_frontend.js <script.js> <fixture.json>
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath, fixturePath] = process.argv.slice(2);
const FX = JSON.parse(fs.readFileSync(fixturePath, 'utf8'));
const errors = [];
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
// ── a tiny DOM ──
const cls = () => { const s = new Set(); return { add: (...a) => a.forEach(x => s.add(x)), remove: (...a) => a.forEach(x => s.delete(x)),
  toggle: (x, f) => { const on = f === undefined ? !s.has(x) : !!f; on ? s.add(x) : s.delete(x); return on; }, contains: x => s.has(x), get size() { return s.size; } }; };
let ROOT = null;
class El {
  constructor(tag, id) { this.tagName = String(tag || 'div').toUpperCase(); this.id = id || ''; this.children = []; this.parentNode = null; this._html = '';
    this.attrs = {}; this.classList = cls(); this.style = { setProperty() {}, getPropertyValue: () => '' }; this.dataset = {}; this.hidden = false;
    this.open = false; this.value = ''; this.textContent = ''; this.scrollTop = 0; this.className = ''; this.listeners = {}; this.disabled = false; }
  get innerHTML() { return this._html; } set innerHTML(v) { this._html = String(v); this.children.forEach(c => { c.parentNode = null; }); this.children = []; }
  get firstChild() { return this.children[0] || null; } get lastChild() { return this.children[this.children.length - 1] || null; }
  appendChild(c) { if (c.parentNode) c.parentNode.removeChild(c); this.children.push(c); c.parentNode = this; return c; }
  insertBefore(c, ref) { if (c.parentNode) c.parentNode.removeChild(c); const i = ref ? this.children.indexOf(ref) : -1; if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); c.parentNode = this; return c; }
  removeChild(c) { const i = this.children.indexOf(c); if (i >= 0) this.children.splice(i, 1); c.parentNode = null; return c; }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  get isConnected() { let p = this; while (p) { if (p === ROOT) return true; p = p.parentNode; } return false; }
  contains(x) { while (x) { if (x === this) return true; x = x.parentNode; } return false; }
  find(id) { for (const c of this.children) { if (c.id === id) return c; const f = c.find(id); if (f) return f; } return null; }
  querySelector(sel) { return sel[0] === '#' && /^#[\w-]+$/.test(sel) ? this.find(sel.slice(1)) : null; }
  querySelectorAll() { return []; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === 'id') this.id = String(v); } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; } hasAttribute(k) { return k in this.attrs; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); } removeEventListener() {}
  getBoundingClientRect() { return { left: 0, top: 0, width: 100, height: 20, right: 100, bottom: 20 }; }
  focus() {} blur() {} scrollIntoView() {} closest() { return null; } get offsetParent() { return {}; }
}
const body = new El('body', 'body'); ROOT = body;
const PH = {};      // ids that are not in the tree (panel slots, the layer's parts…): one stable stand-in each
const NOT_PH = new Set(['rs-root', 'rs-old']);
const document = new Proxy({
  body, head: new El('head'), documentElement: new El('html'), activeElement: null,
  getElementById: id => body.find(id) || (NOT_PH.has(id) ? null : (/^r[sv]-/.test(String(id)) ? (PH[id] = PH[id] || new El('div', id)) : any)),
  createElement: t => new El(t), querySelector: () => null, querySelectorAll: () => [], addEventListener() {}, removeEventListener() {},
}, { get: (t, k) => (k in t ? t[k] : any) });
const store = () => { const m = {}; return { getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; } }; };
// ── the Review API: a mock fetch answering like the Worker (§B.7), every request recorded ──
const REQ = []; let REV = 100, FID = 500, NID = 500, SID = 500; let NEXT = null;   // NEXT: a forced response for the next call
const NOW = '2026-10-01T06:00:00.000Z';
function apiAnswer(path, method, body) {
  // an action on a PAST day (History's admin fixes) works on that day's state; everything else on the open day's
  const d = body && body.d && body.d !== FX.day.day ? body.d : FX.day.day;
  const S = d === FX.day.day ? vm.runInContext('RV.S', ctx) : vm.runInContext(`RV.hS[${JSON.stringify(d)}]`, ctx), me = vm.runInContext('RV.me.email', ctx);
  const view = app => ({ ok: true, rev: ++REV, d, app, state: S.states[app] || null, notes: S.notes.filter(n => n.app === app),
    flags: S.flags.filter(f => f.app === app), snoozes: S.snoozes.filter(z => z.app === app) });
  if (path === 'action') {
    const a = body.app; const st = s => ({ st: s, who: me, at: NOW, snz: [] });
    if (body.act === 'ok' || body.act === 'kal') { const v = view(a); v.state = st(body.act); return v; }
    if (body.act === 'note') { const v = view(a); v.notes = v.notes.concat([{ id: ++NID, app: a, text: body.note, who: me, at: NOW }]); if (!v.state) v.state = st('ok'); return v; }
    if (body.act === 'note_edit') { const v = view(a); v.notes = v.notes.filter(n => n.id !== body.note_id).concat([{ id: ++NID, app: a, text: body.note, who: me, at: NOW }]); return v; }
    if (body.act === 'flag') { const v = view(a); v.flags = v.flags.concat([{ id: ++FID, day: d, app: a, app_label: '', feature: body.feature, note: body.note || '', raised_by: me, raised_at: NOW, status: 'open', decision: null }]); if (body.feature == null) v.state = st('flag'); return v; }
    if (body.act === 'unflag') { const v = view(a); v.flags = v.flags.map(f => f.id === body.flag_id ? { ...f, status: 'withdrawn', wd_by: me, wd_at: NOW } : f); return v; }
    if (body.act === 'undo') { const v = view(a); v.state = null; v.notes = []; v.flags = v.flags.map(f => f.day === d && f.status === 'open' ? { ...f, status: 'withdrawn' } : f); return v; }
    if (body.act === 'snooze') { const v = view(a); v.snoozes = v.snoozes.filter(z => z.feature !== body.feature).concat([{ id: ++SID, app: a, feature: body.feature, day: d, until: '2026-10-' + String(1 + body.days).padStart(2, '0'), days: body.days, note: body.note || '', who: me, at: NOW }]); return v; }
    if (body.act === 'unsnooze') { const v = view(a); v.snoozes = v.snoozes.filter(z => z.feature !== body.feature); return v; }
    if (body.act === 'bulk_ok') { const ch = body.apps.filter(k => !S.states[k]); const states = {}; ch.forEach(k => { states[k] = st('ok'); }); return { ok: true, rev: ++REV, d, changed: ch, states }; }
  }
  if (path === 'decide') { const f = S.flags.find(x => x.id === body.flag_id); const dec = body.decision;
    return { ok: true, rev: ++REV, flag: { ...f, status: dec === 'kaam' ? 'kaam' : 'closed', decision: dec === 'done' ? f.decision : dec, dec_note: dec === 'done' ? f.dec_note : body.note, dec_by: me, dec_at: NOW, ...(dec === 'done' ? { done_note: body.note, done_by: me, done_at: NOW } : {}) } }; }
  if (path.startsWith('day')) { const q = new URLSearchParams(path.split('?')[1] || '').get('d');
    if (FX.past && q === FX.past.day) return { ...FX.past.state, writable: !!vm.runInContext('RV.me&&RV.me.admin', ctx) };
    return { ...FX.state, d }; }
  if (path.startsWith('calendar')) return { days: { [d]: { rev: 3, kal: 1, flag: 1, notes: 1, people: 2 } } };
  if (path === 'me') return FX.me;
  return { error: 'not_found', msg: 'Nahi mila' };
}
async function fetchMock(url, opt) {
  opt = opt || {};
  const u = String(url);
  if (!u.startsWith('/api/review/')) return new Promise(() => {});
  const path = u.slice('/api/review/'.length), body = opt.body ? JSON.parse(opt.body) : null;
  REQ.push({ url: u, method: opt.method, headers: opt.headers || {}, credentials: opt.credentials, body });
  let status = 200, j;
  if (NEXT) { ({ status, j } = NEXT); NEXT = null; } else j = apiAnswer(path.startsWith('day') ? path : path.split('?')[0], opt.method, body);
  return { type: 'basic', status, ok: status >= 200 && status < 300, json: async () => j };
}
const timers = [];
// history: replaceState as before + pushState / go recorded (the full card's phone-Back step, via the dashboard's hbOv)
const HIST = []; let HSTATE = null;
const HISTORY = { replaceState(st) { HSTATE = st == null ? null : st; }, pushState(st) { HIST.push('push'); HSTATE = st; }, go(n) { HIST.push('go' + n); }, back() { HIST.push('back'); }, get state() { return HSTATE; } };
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  window: any, document, localStorage: store(), sessionStorage: store(), navigator: any,
  location: { href: 'http://localhost/', search: '', hash: '', pathname: '/', origin: 'http://localhost', reload() {} }, history: HISTORY,
  fetch: fetchMock, setTimeout: f => { timers.push(f); return timers.length; }, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {}, matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: any, Response: any, Blob: any, AbortController: undefined,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean, RegExp, Error,
  TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat, encodeURIComponent, decodeURIComponent,
  performance: { now: () => 0 }, getComputedStyle: () => any, innerWidth: 1280, innerHeight: 900, scrollY: 0, scrollTo() {}, alert() {},
  confirm: () => false, prompt: () => null, IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any, HTMLElement: any, Node: any,
};
ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
try { vm.runInContext(fs.readFileSync(scriptPath, 'utf8'), ctx, { filename: 'index.js' }); } catch (e) { errors.push('TOPLEVEL ' + e.message); }
const run = code => vm.runInContext(code, ctx);
const out = { fns: {} };
const tick = () => new Promise(r => setImmediate(r));
async function step(name, code) {
  try { let v = run(code); if (v && typeof v.then === 'function') v = await v; await tick(); out[name] = v === undefined ? '__undefined__' : JSON.parse(JSON.stringify(v)); }
  catch (e) { errors.push(name + ': ' + e.message + ' @ ' + ((e.stack || '').match(/at [^\n]*/g) || []).slice(0, 3).join(' < ')); }
}
(async () => {
  for (const f of ['RVS', 'rvAction', 'rvPost', 'rvApi', 'rvLayout', 'rvStOf']) out.fns[f] = run(`typeof ${f}`);
  ctx.__FX = FX;
  // the older tab's root, as rvShell builds it (its children as real nodes, so the fold can move them)
  run(`DATA={currency:'USD',usd_inr:__FX.day.fx||88,app_icons:{},apps:[],apps_catalog:__FX.day.apps.map(a=>({app_id:a.app_id,app_name:a.dname,selected:true}))}; CURVIEW='USD';
    (()=>{ const r=document.createElement('section'); r.id='rv-root'; document.body.appendChild(r);
      [['div','',' rv-head'],['div','','rv-tabs'],['div','rv-bans',''],['div','rv-v-today',''],['div','rv-v-sum',''],['div','rv-v-hist',''],['div','rv-toast','rv-toast']]
        .forEach(([t,id,c])=>{ const e=document.createElement(t); if(id) e.id=id; e.className=c; r.appendChild(e); });
      RV.root=r; })();
    RV.idx=__FX.index; RV.doc=__FX.day; RV.me=__FX.me; RV.S={...rvS(__FX.state,__FX.day.day),open_day:__FX.day.day,me:__FX.me}; RV.view='today';`);
  out.order0 = run(`RV.root.children.map(c=>c.id||c.className)`);
  // ── no file yet (loading): the Studio shell + the fold; the file arrives: the Studio ──
  await step('loading', `(()=>{ RVS._.syncNow(); return {on:RVS.on(), ready:RVS.ready(), st:document.getElementById('rs-root').getAttribute('data-st'), html:document.getElementById('rs-root').innerHTML}; })()`);
  await step('layout', `(()=>{ RVS._.load(__FX.studio); RVS._.syncNow(); const r=RV.root, f=document.getElementById('rs-old');
    return {on:RVS.on(), order:r.children.map(c=>c.id||c.className), fold:f.children.map(c=>c.tagName+':'+(c.className||'')), folded:f.lastChild.children.map(c=>c.id||c.className), rson:r.classList.contains('rs-on')}; })()`);
  // ── every app rendered, every view ──
  await step('apps', `RVS._.A.map(a=>({key:a.key, name:a.name, acct:a.acct, tag:a.tag, grp:a.grp, raw:!!a.raw}))`);
  await step('html', `(()=>{ const r={}; r.root=document.getElementById('rs-root').innerHTML; r.map=RVS._.mapHtml(); r.hero=RVS._.heroHtml(); r.list=RVS._.listHtml();
    RVS._.ST.mode='table'; r.table=RVS._.listHtml(); RVS._.ST.mode='cards';
    r.sum=RVS._.sumHtml(); r.hist=RVS._.histHtml(); r.drawers={}; RVS._.A.forEach(a=>{ r.drawers[a.key]=RVS._.drawerHtml(a.key); });
    r.tips={}; const T=RVS._.TIPS; RVS._.A.forEach(a=>{ r.tips[a.key]=['kamai','uninstall','active','value','update','ads','deduct','mediation','health','setup'].map(f=>T.cell(a.key,f,false)).join('|')+T.app(a.key); });
    r.frtips=['frozen','rev','ga4','final','next'].map(k=>T.fr(k)).join('|'); return r; })()`);
  // years: the same card read on 3 Jan 2027 (the open day moved): every date of the card's year (2026) says its year, over-the-year ranges carry both
  await step('years', `(()=>{ const keep=RV.idx, k=RVS._.A[0].key, tx=h=>String(h).replace(/<style[\\s\\S]*?<\\/style>/g,'').replace(/<[^>]*>/g,' ').replace(/\\s+/g,' ');
    const r={ now: tx(RVS._.drawerHtml(k)) + tx(RVS._.histHtml()) }; RV.idx=Object.assign({},keep,{open_day:'2027-01-03'});
    try { r.next=tx(RVS._.drawerHtml(k)) + tx(RVS._.histHtml()); } finally { RV.idx=keep; } return r; })()`);
  await step('inr', `(()=>{ CURVIEW='INR'; const h=RVS._.heroHtml()+RVS._.drawerHtml(RVS._.A[0].key); CURVIEW='USD'; return h; })()`);
  // ── every action → the right endpoint, the right body (the older tab's own request shape) ──
  const K = FX.keys;
  const reqs = () => { const r = REQ.splice(0); return r.map(x => ({ url: x.url, method: x.method, ct: x.headers['Content-Type'] || null, cred: x.credentials, body: x.body })); };
  const stOf = k => run(`rvStOf(RV.S,${JSON.stringify(k)})`);
  const toast = () => run(`document.getElementById('rv-toast').textContent`);
  REQ.splice(0);
  await step('a_ok', `RVS._.doOk(${JSON.stringify(K.ok)}, null)`); out.r_ok = { req: reqs(), st: stOf(K.ok), toast: toast() };
  await step('a_ok_again', `RVS._.doOk(${JSON.stringify(K.ok)}, null)`); out.r_ok_again = { req: reqs(), toast: toast() };
  await step('a_kal', `RVS._.doKal(${JSON.stringify(K.kal)}, null)`); out.r_kal = { req: reqs(), st: stOf(K.kal), toast: toast() };
  await step('a_note', `(()=>{ RVS._.cardAct('note',${JSON.stringify(K.note)},null); const p=RVS._.PNL; document.getElementById('rs-pta').value='Synthetic note <b>x</b>'; return RVS._.panelAct('note-save',null); })()`);
  out.r_note = { req: reqs(), st: stOf(K.note), pnl: run('RVS._.PNL') };
  await step('a_note_empty', `(()=>{ RVS._.cardAct('note',${JSON.stringify(K.note)},null); document.getElementById('rs-pta').value='  '; RVS._.panelAct('note-save',null); const p=!!RVS._.PNL; RVS._.panelAct('close',null); return p; })()`);
  out.r_note_empty = { req: reqs(), toast: toast() };
  await step('a_imp', `(()=>{ RVS._.cardAct('imp',${JSON.stringify(K.imp)},null); document.getElementById('rs-pta').value='Admin dekho'; return RVS._.panelAct('imp-save',null); })()`);
  out.r_imp = { req: reqs(), st: stOf(K.imp), toast: toast() };
  await step('a_ok_flagged', `RVS._.doOk(${JSON.stringify(K.imp)}, null)`); out.r_ok_flagged = { req: reqs(), toast: toast() };
  await step('a_undo', `(()=>{ RVS._.cardAct('undo',${JSON.stringify(K.imp)},null); return RVS._.panelAct('undo-yes',null); })()`);
  out.r_undo = { req: reqs(), st: stOf(K.imp) };
  await step('a_fflag', `(()=>{ RVS._.featAct(${JSON.stringify(K.feat)},${JSON.stringify(K.f)},null); document.getElementById('rs-pta').value='Sirf ye'; return RVS._.panelAct('fflag-save',null); })()`);
  out.r_fflag = { req: reqs(), flags: run(`RV.S.flags.filter(x=>x.app===${JSON.stringify(K.feat)}).map(x=>[x.feature,x.status])`) };
  await step('a_unflag', `(()=>{ RVS._.featAct(${JSON.stringify(K.feat)},${JSON.stringify(K.f)},null); return RVS._.panelAct('fflag-off',null); })()`);
  out.r_unflag = { req: reqs(), flags: run(`RV.S.flags.filter(x=>x.app===${JSON.stringify(K.feat)}).map(x=>[x.feature,x.status])`) };
  await step('a_snz', `(()=>{ RVS._.snzAct(${JSON.stringify(K.feat)},${JSON.stringify(K.f)},null); RVS._.PNL.days=14; document.getElementById('rs-pta').value='Pata hai'; return RVS._.panelAct('snz-save',null); })()`);
  out.r_snz = { req: reqs(), eff: run(`rvEffSt(RV.doc,RV.S,${JSON.stringify(K.feat)},${JSON.stringify(K.f)})`) };
  await step('a_unsnz', `(()=>{ RVS._.snzAct(${JSON.stringify(K.feat)},${JSON.stringify(K.f)},null); return RVS._.panelAct('snz-off',null); })()`);
  out.r_unsnz = { req: reqs(), eff: run(`rvEffSt(RV.doc,RV.S,${JSON.stringify(K.feat)},${JSON.stringify(K.f)})`) };
  await step('a_bulk', `(()=>{ RVS._.prep(); const g=RVS._.A.some(a=>a.grp==='ok'&&rvStOf(RV.S,a.key)==='pend')?'ok':'small'; RVS._.bulkAct(g,null); return RVS._.panelAct('bulk-yes',null); })()`);
  out.r_bulk = { req: reqs() };
  await step('a_dec', `(async()=>{ const f=RV.S.flags.find(x=>x.status==='open'); RVS._.decAct(f.id,'kaam',null); document.getElementById('rs-pta').value=''; await RVS._.panelAct('dec-save',null);
    const empty=document.getElementById('rv-toast').textContent; document.getElementById('rs-pta').value='Developer ko bolo'; await RVS._.panelAct('dec-save',null);
    const a=RV.S.flags.find(x=>x.id===f.id).status; RVS._.decAct(f.id,'done',null); document.getElementById('rs-pta').value=''; await RVS._.panelAct('dec-save',null);
    return {id:f.id, empty, after_kaam:a, after_done:RV.S.flags.find(x=>x.id===f.id).status}; })()`);
  out.r_dec = { req: reqs() };
  // an API refusal: the older tab's own message (rvFail), nothing changes
  NEXT = { status: 409, j: { error: 'conflict', why: 'flagged', msg: 'Ye card 🚩 Re-review me hai — admin ke faisle tak aise hi rahega' } };
  const pend = FX.keys.pend;
  await step('a_409', `RVS._.doOk(${JSON.stringify(pend)}, null)`); out.r_409 = { req: reqs(), st: stOf(pend), toast: toast(), fail: run(`rvFailMsg({msg:'Ye card 🚩 Re-review me hai — admin ke faisle tak aise hi rahega'})`) };
  NEXT = { status: 401, j: { error: 'unauthorized', msg: 'Login zaroori — page reload karo' } };
  await step('a_401', `RVS._.doOk(${JSON.stringify(pend)}, null)`); out.r_401 = { req: reqs(), auth: run('RV.auth'), toast: toast(), canW: run('rvCanWrite()') };
  await step('a_ro', `RVS._.doOk(${JSON.stringify(pend)}, null)`); out.r_ro = { req: reqs(), toast: toast() };
  run('RV.auth=true; RV.meErr=null;');
  // ── the older views: no pointer / a failed load → the tab exactly as before (the nodes back in their order) ──
  await step('fallback', `(()=>{ const r={}; const ptr=RV.idx.studio; RV.idx={...RV.idx}; delete RV.idx.studio; RVS._.syncNow();
    r.noptr={on:RVS.on(), order:RV.root.children.map(c=>c.id||c.className), rson:RV.root.classList.contains('rs-on'), rs:!!document.getElementById('rs-root'), old:!!document.getElementById('rs-old')};
    RV.idx={...RV.idx,studio:ptr}; RVS._.load(__FX.studio); RVS._.syncNow(); r.back=RVS.on();
    RVS._.fail(); RVS._.syncNow(); r.failed={on:RVS.on(), order:RV.root.children.map(c=>c.id||c.className)};
    RVS._.load(__FX.studio); RVS._.syncNow(); r.back2=RVS.on();
    RV.doc={...RV.doc,built_at:'2026-10-01T05:00:00Z'}; RVS._.syncNow(); r.otherCard={on:RVS.on()}; RV.doc=__FX.day; RVS._.syncNow(); r.back3=RVS.on();
    return r; })()`);
  // ── an app the file left out (its card could not be read at build time): still shown, from the card itself ──
  await step('raw', `(()=>{ const j=JSON.parse(JSON.stringify(__FX.studio)); const k=j.apps[0].key; j.apps=j.apps.slice(1); RVS._.load(j); RVS._.syncNow(); RVS._.prep();
    const a=RVS._.A.find(x=>x.key===k), h=RVS._.listHtml(), m=RVS._.mapHtml(), d=RVS._.drawerHtml(k);
    const r={key:k, n:RVS._.A.length, raw:!!(a&&a.raw), card:h.indexOf('id="rs-c-'+k+'"')>=0, pill:h.indexOf('Studio data nahi — card ka text')>=0, map:m.indexOf('data-rsgo="'+k+'"')>=0, drawer:d.length>500};
    RVS._.load(__FX.studio); RVS._.syncNow(); return r; })()`);
  // ── 📱 mobile fixes ──
  // the toast: a tap clears it (the tap itself goes to the button under it — CSS pointer-events:none, tested on the CSS)
  await step('toast_tap', `(()=>{ rvToast('✅ Reviewed — x'); const t=document.getElementById('rv-toast'); const shown=t.textContent; RV.toastAt=Date.now()-5000; rvToastTap(); const after=t.textContent;
    rvToast('Fresh'); rvToastTap(); return {shown, afterTap:after, freshKept:t.textContent}; })()`);
  // the Studio's own view: a tab picked in the "🗂 Old views" fold (rvSwitch) never switches the Studio, not even on the next render
  await step('views', `(()=>{ const r={}; RVS._.setView('today'); rvSwitch('sum',false); RVS._.syncNow(); RVS._.render();
    r.afterOldSum={studio:RVS.view(), old:RV.view, hash:rvHashFor(), panel:document.getElementById('rs-root').innerHTML.indexOf('id="rs-v-today"')>=0};
    rvSwitch('hist',false); RVS._.render(); r.afterOldHist={studio:RVS.view(), old:RV.view, hash:rvHashFor()};
    RVS._.setView('sum'); r.studioSum={studio:RVS.view(), old:RV.view, hash:rvHashFor(), panel:document.getElementById('rs-root').innerHTML.indexOf('id="rs-v-sum"')>=0};
    RVS.want('hist'); r.want={studio:RVS.view(), hash:rvHashFor()}; RVS._.setView('today');
    // all done on a ✅: the Studio says where the summary is, it does not jump
    const pc=rvPendCount; rvPendCount=()=>0; RV.lastPend=1; RV.toastHold=0; rvMaybeDone(); rvPendCount=pc;
    r.allDone={studio:RVS.view(), toast:document.getElementById('rv-toast').textContent}; return r; })()`);
  // a teammate's change (the poll's render) waits while a Studio note box has focus; it runs once the box lets go
  await step('typing', `(async()=>{ RVS._.cardAct('note',${JSON.stringify(K.pend)},null); const ta=document.getElementById('rs-pta'); ta.tagName='TEXTAREA'; Object.defineProperty(ta,'isConnected',{value:true});
    document.activeElement=ta; const root=document.getElementById('rs-root'); root.innerHTML='SENTINEL'; RVS._.syncNow(); const held=root.innerHTML==='SENTINEL', typing=RVS._.typing();
    document.activeElement=null; RVS._.flushLater(); await Promise.resolve(); await Promise.resolve(); RVS._.panelAct('close',null);
    return {typing, held, rendered:root.innerHTML!=='SENTINEL'&&root.innerHTML.indexOf('rs-v-today')>=0}; })()`);
  // coming back to Review: the reader's place (same day, same view), not the top of the page
  await step('backY', `(()=>{ const sc=[]; const w0=window; window={scrollY:0,scrollTo:(x,y)=>{ sc.push(y); },addEventListener(){}};
    RV.lastShow='review'; RV.lastY=12345; rvOnShow('uninstall'); const saved=RV.backY&&RV.backY.y; const keep=rvKeepScroll('review'); rvOnShow('review');
    const r={saved, keep, restoredTo:sc.slice(-1)[0]};
    RV.lastY=500; rvOnShow('overview'); RVS._.setView('sum'); r.otherView=rvKeepScroll('review'); RVS._.setView('today'); RV.backY=null; rvOnShow('review'); window=w0; return r; })()`);
  // the full card adds ONE history entry (phone Back closes it); ✕ goes Back itself, a close that navigates on does not
  const mt = 'await Promise.resolve(); await Promise.resolve();';
  await step('drawerBack', `(async()=>{ const k=RVS._.A[0].key, r={};
    RVS._.openDrawer(k); ${mt} RVS._.openDrawer(RVS._.A[1].key); ${mt}          // one step, also when the card moves to another app
    RVS._.closeDrawer(); ${mt} hbPop({state:{iqb:0}}); ${mt}                     // ✕ takes the step off (the browser lands back)
    RVS._.openDrawer(k); ${mt} hbPop({state:{iqb:0}}); ${mt}                     // the phone's Back closes the card
    r.closedByBack=RVS._.ST.drawer===null; r.lock=document.body.classList.contains('rs-lock'); r.stack=HB.st.map(x=>x.tag); return r; })()`);
  out.hist = HIST.slice();
  // ── 📅 History: a PAST day, from ITS OWN files (the card document; its Studio file only when the index names one for
  // it), never from today's; the list, read-only cards, the admin fixes through the older views' own requests ──
  const PD = FX.past.day, h0 = HIST.length;
  run(`(()=>{ const PD=${JSON.stringify(PD)}, doc=JSON.parse(JSON.stringify(__FX.day)); doc.day=PD; doc.weekday='Wednesday'; doc.built_at=PD+'T04:00:00Z';
    const k0=doc.apps[0].key; doc.apps[0].f.kamai.line='PAST-ONLY card line';
    const st=JSON.parse(JSON.stringify(__FX.studio)); st.day=PD; st.card_built_at=doc.built_at; st.meta={...st.meta,day:PD,fx:50};
    const sa=st.apps.find(a=>a.key===k0); sa.f.kamai.line='PAST-STUDIO line'; if(sa.f.kamai.q) sa.f.kamai.q.kya='PAST-STUDIO line';
    __PAST={doc,studio:st,k0}; __FETCH=[];
    fetchGzJson=async u=>{ __FETCH.push(String(u).split('?')[0]); if(String(u).indexOf('review/days/'+PD)===0) return __PAST.doc; if(String(u).indexOf('review/studio/'+PD)===0) return __PAST.studio; throw new Error('not found'); };
    RV.idx={...RV.idx,go_live:PD,days:[{d:PD,apps:doc.apps.length,file:'review/days/'+PD+'.json.gz'}].concat(RV.idx.days)}; })()`);
  const K0 = run('__PAST.k0');
  await step('h_pick', `(async()=>{ RVS._.closeDrawer(true); RV.histDay=${JSON.stringify(PD)}; RVS._.setView('hist'); for(let i=0;i<20;i++) await Promise.resolve(); return true; })()`);
  await tick(); await tick();
  await step('h_day', `(()=>{ const PD=${JSON.stringify(PD)}, x=RVS._.hctx(PD), h=RVS._.dayHtml(PD);
    return {html:h, keys:x.A.map(a=>a.key), k7:x.A.map(a=>+a.k7||0), studio:x.studio, known:x.known, fetched:__FETCH.slice(), stack:HB.st.map(y=>y.tag), adm:RVS._.hAdm(PD),
      today:RVS._.drawerHtml(${JSON.stringify(K0)})}; })()`);
  await step('h_card', `(()=>{ RVS._.openDrawer(${JSON.stringify(K0)},null,true,${JSON.stringify(PD)}); const d=document.getElementById('rs-drawer');
    return {html:d.innerHTML, dday:RVS._.ST.dday, drawer:RVS._.ST.drawer, cx:RVS._.CX===null}; })()`);
  // the 5-min refresh / a poll: the Studio renders again — the past card and the day stay
  await step('h_render', `(()=>{ RVS._.render(); return {dday:RVS._.ST.drawer&&RVS._.ST.dday, past:document.getElementById('rs-drawer').innerHTML.indexOf('PAST-ONLY card line')>=0, view:RVS.view(), day:RV.histDay}; })()`);
  // the phone's Back: the card first, then the day (back to the calendar on today)
  await step('h_back', `(async()=>{ const r={stack0:HB.st.map(y=>y.tag)}; hbPop({state:{iqb:1}}); await Promise.resolve(); await Promise.resolve();
    r.card={drawer:RVS._.ST.drawer, dday:RVS._.ST.dday, stack:HB.st.map(y=>y.tag)}; hbPop({state:{iqb:0}}); await Promise.resolve(); await Promise.resolve();
    r.day={histDay:RV.histDay, stack:HB.st.map(y=>y.tag), view:RVS.view()}; return r; })()`);
  // the index names a Studio file for that day (and it is that card's): the past card is drawn from it
  await step('h_studio', `(async()=>{ const PD=${JSON.stringify(PD)}; RV.histDay=PD; RV.idx={...RV.idx,studio:{...RV.idx.studio,[PD]:{file:'review/studio/'+PD+'.json.gz',card:__PAST.doc.built_at,v:'s1'}}};
    delete RVS._.HF[PD]; RVS._.render(); for(let i=0;i<20;i++) await Promise.resolve(); return true; })()`);
  await tick(); await tick();
  await step('h_studio2', `(()=>{ const PD=${JSON.stringify(PD)}, x=RVS._.hctx(PD); RVS._.openDrawer(${JSON.stringify(K0)},null,true,PD); const h=document.getElementById('rs-drawer').innerHTML; RVS._.closeDrawer(true);
    const bad=JSON.parse(JSON.stringify(__PAST.studio)); bad.card_built_at=PD+'T01:00:00Z'; __PAST.studio=bad; delete RVS._.HF[PD]; RVS._.render();
    return {studio:x.studio, html:h, fetched:__FETCH.slice()}; })()`);
  await tick(); await tick();
  await step('h_studio_other', `(()=>{ const x=RVS._.hctx(${JSON.stringify(PD)}); return {studio:x.studio, hf:RVS._.HF[${JSON.stringify(PD)}].st}; })()`);
  // admin fixes: ✅ / 📝 add / 📝 edit / ↩ (after its in-page confirm) / ✅ All pending (after its in-page confirm)
  const P = FX.past;
  REQ.splice(0); run('RV.toastHold=0;');                                       // (an earlier step's toast is not held any more)
  await step('h_ok', `RVS._.hRowAct('ok',${JSON.stringify(P.pend)},null)`); out.r_hok = { req: reqs(), st: run(`RVS._.hst(RV.hS[${JSON.stringify(PD)}],${JSON.stringify(P.pend)})`), toast: toast() };
  await step('h_ok_again', `RV.toastHold=0, RVS._.hRowAct('ok',${JSON.stringify(P.pend)},null)`); out.r_hok_again = { req: reqs(), toast: toast() };
  await step('h_note_add', `(()=>{ RVS._.hRowAct('note',${JSON.stringify(P.pend)},null); const p=RVS._.PNL, r={kind:p.kind, mode:p.mode, slot:p.slot}; document.getElementById('rs-pta').value='Admin note — synthetic'; RVS._.panelAct('hnote-save',null); return r; })()`);
  out.r_hnote = { req: reqs(), notes: run(`RV.hS[${JSON.stringify(PD)}].notes.filter(n=>n.app===${JSON.stringify(P.pend)}).map(n=>n.text)`) };
  await step('h_note_edit', `(()=>{ RV.toastHold=0; RVS._.hRowAct('note',${JSON.stringify(P.noted)},null); const p=RVS._.PNL, r={mode:p.mode, draft:p.draft, panel:document.getElementById(p.slot).innerHTML};
    document.getElementById('rs-pta').value=p.draft; RVS._.panelAct('hnote-save',null); r.same=document.getElementById('rv-toast').textContent; r.open=!!RVS._.PNL;
    document.getElementById('rs-pta').value='Old note — edited'; RVS._.panelAct('hnote-save',null); return r; })()`);
  out.r_hedit = { req: reqs(), notes: run(`RV.hS[${JSON.stringify(PD)}].notes.filter(n=>n.app===${JSON.stringify(P.noted)}).map(n=>n.text)`) };
  await step('h_undo', `(()=>{ RVS._.hRowAct('undo',${JSON.stringify(P.noted)},null); const r={kind:RVS._.PNL.kind}; r.reqBefore=0; return r; })()`);
  out.r_hundo0 = { req: reqs() };
  await step('h_undo2', `RVS._.panelAct('hundo-yes',null)`);
  out.r_hundo = { req: reqs(), st: run(`RVS._.hst(RV.hS[${JSON.stringify(PD)}],${JSON.stringify(P.noted)})`) };
  await step('h_bulk', `(()=>{ RVS._.hBulk(null); const p=RVS._.PNL; return {kind:p.kind, keys:p.keys, panel:document.getElementById(p.slot).innerHTML, order:RVS._.hctx(${JSON.stringify(PD)}).A.map(a=>a.key)}; })()`);
  out.r_hbulk0 = { req: reqs() };
  await step('h_bulk2', `RVS._.panelAct('hbulk-yes',null)`);
  out.r_hbulk = { req: reqs(), pend: run(`RVS._.hctx(${JSON.stringify(PD)}).A.filter(a=>RVS._.hst(RV.hS[${JSON.stringify(PD)}],a.key)==='pend').length`) };
  // a teammate: the same day, the same list — no admin buttons, and a click does nothing
  await step('h_team', `(()=>{ const me=RV.me; RV.me={...me,admin:false}; RV.hS[${JSON.stringify(PD)}]={...RV.hS[${JSON.stringify(PD)}],writable:false};
    const h=RVS._.dayHtml(${JSON.stringify(PD)}); RVS._.hRowAct('ok',${JSON.stringify(P.noted)},null); RV.me=me; return {html:h, adm:RVS._.hAdm(${JSON.stringify(PD)})}; })()`);
  out.r_hteam = { req: reqs() };
  out.hhist = HIST.slice(h0);
  // ── 📱 chart labels: every app's full card and list card, at 360 / 375 / 414 / 1280, in $ and ₹, with long amounts
  // (the series ×60, uneven): no two labels of a chart overlap, none leaves its chart, the key values are printed ──
  await step('labels', `(()=>{ const out={charts:0, texts:0, issues:[], missing:[], xl:{}};
    const st=JSON.parse(JSON.stringify(__FX.studio)); st.apps.forEach((a,k)=>{ ['y','us','k7','kp7'].forEach(f=>{ if(a[f]!=null) a[f]=a[f]*60; });
      if(a.ser) a.ser=a.ser.map((v,i,s)=>i===s.length-1?a.y:Math.round(a.us*(0.72+0.5*Math.abs(Math.sin(i*1.7+k))))); });
    const d0=RV.doc; RV.doc=JSON.parse(JSON.stringify(RV.doc)); RV.doc.apps.forEach(a=>{ ['y','us','k7','kp7'].forEach(f=>{ if(a[f]!=null) a[f]=a[f]*60; }); });
    RVS._.closeDrawer(true); RVS._.load(st); RVS._.syncNow(); RVS._.prep();
    const strip=t=>t.replace(/<[^>]*>/g,'').replace(/&(?:amp|lt|gt|quot|#39);/g,'x');
    const check=(html,where,keys)=>{ const re=/<svg class="rs-(?:chart|spk)"[^>]*viewBox="0 0 ([\\d.]+) ([\\d.]+)"[^>]*aria-label="([^"]*)"[^>]*>([\\s\\S]*?)<\\/svg>/g; let m;
      while((m=re.exec(html))){ const W=+m[1], cap=m[3], R=[]; out.charts++;
        const tr=/<text x="([-\\d.]+)" y="([-\\d.]+)" text-anchor="(\\w+)" font-size="([\\d.]+)" font-weight="(\\d+)"[^>]*>([\\s\\S]*?)<\\/text>/g; let t;
        while((t=tr.exec(m[4]))){ const x=+t[1], y=+t[2], fs=+t[4], txt=strip(t[6]), w=RVS._.tw(txt,fs,+t[5]); out.texts++;
          if(t[3]!=='start') out.issues.push([where,cap,'anchor',txt]);
          const r={x0:x,x1:x+w,y0:y-fs*0.95,y1:y+fs*0.3,t:txt};
          if(r.x0<-0.5||r.x1>W+0.5) out.issues.push([where,cap,'outside',txt,Math.round(r.x0),Math.round(r.x1),W]);
          R.forEach(q=>{ if(Math.min(r.x1,q.x1)-Math.max(r.x0,q.x0)>0.5&&Math.min(r.y1,q.y1)-Math.max(r.y0,q.y0)>0.5) out.issues.push([where,cap,'overlap',q.t,txt]); }); R.push(r); }
        (keys[cap]||[]).forEach(k=>{ if(!R.some(q=>q.t===k)) out.missing.push([where,cap,k]); });
        if(/^App AdMob revenue/.test(cap)) (out.xl[where.split(' ')[0]]=out.xl[where.split(' ')[0]]||new Set()).add(R.filter(q=>q.y0>130).map(q=>q.t).join('|')); } };
    const fx=RV.doc.fx, M=(v,s)=>rvMoney(v,s||'',0,0,fx);
    for(const w of [360,375,414,1280]) for(const cur of ['USD','INR']){ innerWidth=w; CURVIEW=cur;
      RVS._.A.forEach(a=>{ const k=a.key, keys={'App AdMob revenue · /day':a.ser?[M(a.ser[a.ser.length-1]),'usual/day',M(a.us)]:[]};
        check(RVS._.drawerHtml(k), w+' '+cur+' '+k, keys);
      });
      const L=RVS._.listHtml(); check(L, w+' '+cur+' list', {});   // (every list card's sparkline: Yesterday and usual on it)
      RVS._.A.forEach(a=>{ if(!a.ser) return; ['Yesterday '+M(a.y),'usual '+M(a.us,'/day')].forEach(t=>{ if(strip(L).indexOf(t)<0) out.missing.push([w+' '+cur,'spark',a.key,t]); }); }); }
    innerWidth=1280; CURVIEW='USD'; RV.doc=d0; RVS._.load(__FX.studio); RVS._.syncNow(); RVS._.prep();
    Object.keys(out.xl).forEach(k=>{ out.xl[k]=[...out.xl[k]]; }); out.issues=out.issues.slice(0,20); out.missing=out.missing.slice(0,20); return out; })()`);
  // ── D21 (All companies, C-U4): two companies' cards of one day — the header lists each company's own dates when they
  // differ, every card (Studio or the day document's) uses its own company's ──
  await step('cos', `(()=>{ RVS._.closeDrawer(true); RVS._.load(__FX.studio); RVS._.syncNow(); RVS._.prep();
    const K2=RVS._.A.slice(0,2).map(x=>x.key), st=JSON.parse(JSON.stringify(__FX.studio)), m=st.meta, a=st.apps.find(x=>x.key===K2[0]), b=st.apps.find(x=>x.key===K2[1]);
    const sh=(s,n)=>{ if(!s) return s; const d=new Date(s+'T00:00:00Z'); d.setUTCDate(d.getUTCDate()+n); return d.toISOString().slice(0,10); };
    const mine={admob_till:m.admob_till,ga4_till:m.ga4_till,ga4_lag:m.ga4_lag,settled_till:m.settled_till,usual:m.usual,w7:m.w7,p7:m.p7,d14:m.d14,built_ist:m.built_ist};
    const own=Object.assign({},mine,{admob_till:sh(m.admob_till,-1),ga4_till:sh(m.ga4_till,1),ga4_lag:(+m.ga4_lag||0)+1,settled_till:sh(m.settled_till,1),
      usual:m.usual&&{from:sh(m.usual.from,-1),to:sh(m.usual.to,-1)},w7:m.w7&&{from:sh(m.w7.from,-1),to:sh(m.w7.to,-1)},d14:(m.d14||[]).map(x=>sh(x,-1)),built_ist:'19:53'});
    m._co=[{i:0,n:'Alpha Demo',m:mine},{i:1,n:'Beta Demo',m:own}]; a._m=mine; b._m=own;
    const T=h=>String(h).replace(/<[^>]*>/g,' ').replace(/&amp;/g,'&').replace(/ +/g,' ').trim();
    const art=(L,k)=>{ const i=L.indexOf('id="rs-c-'+k+'"'); return i<0?'':T(L.slice(i,L.indexOf('</article>',i))); };
    const win=()=>{ const h=document.getElementById('rs-root').innerHTML, i=h.indexOf('id="rs-win"'); return i<0?'':h.slice(i,h.indexOf('</div>',i)); };
    RVS._.load(st); RVS._.syncNow(); RVS._.prep();
    RVS._.A.forEach(x=>{ if((x.key===a.key||x.key===b.key)&&!x.ser) x.ser=Array.from({length:(m.d14||[]).length||14},(_,i)=>1+i); });   // (both cards draw their 14-day chart)
    const r={mine,own,ka:a.key,kb:b.key,day:m.day}, w=win();
    r.win=T(w); r.cos=(w.match(/rs-cos/g)||[]).length;
    r.tip={rev:T(RVS._.TIPS.fr('rev')),ga4:T(RVS._.TIPS.fr('ga4'))};
    const L=RVS._.listHtml(); r.ca=art(L,a.key); r.cb=art(L,b.key); r.db=T(RVS._.drawerHtml(b.key));
    // the second card's 14-day chart: its last point's tooltip names its own company's freeze time
    const chOf=k=>{ const i=L.indexOf('id="rs-c-'+k+'"'), seg=i<0?'':L.slice(i,L.indexOf('</article>',i)), q=/data-ch="(rs-ch[0-9]+)"/.exec(seg); return q?q[1]:null; };
    const cb=chOf(b.key), ca=chOf(a.key); r.spk={a:ca&&RVS._.CH[ca]?T(RVS._.CH[ca].tip(RVS._.CH[ca].n-1)):null,b:cb&&RVS._.CH[cb]?T(RVS._.CH[cb].tip(RVS._.CH[cb].n-1)):null};
    // the second company's card not in the Studio file: the day document's card, its dates carried through fromDoc
    const j=JSON.parse(JSON.stringify(st)); j.apps=j.apps.filter(x=>x.key!==b.key); const d0=RV.doc; RV.doc=JSON.parse(JSON.stringify(d0));
    RV.doc.apps.forEach(x=>{ if(x.key===b.key) x._m=own; }); RVS._.load(j); RVS._.syncNow(); RVS._.prep();
    r.raw=RVS._.A.filter(x=>x.key===b.key).map(x=>({raw:!!x.raw,till:x._m&&x._m.admob_till})); r.craw=art(RVS._.listHtml(),b.key);
    // the Studio file joined one company only (no meta._co) while the day document has both: the header still names each company's dates
    { const j2=JSON.parse(JSON.stringify(st)); delete j2.meta._co; RV.doc=JSON.parse(JSON.stringify(d0)); RV.doc._co=m._co;
      RVS._.load(j2); RVS._.syncNow(); RVS._.prep(); r.win_doc=T(win()); r.cos_doc=(win().match(/rs-cos/g)||[]).length; r.tip_doc=T(RVS._.TIPS.fr('rev')); }
    // one company (no _co / _m): the header exactly as before
    RV.doc=d0; RVS._.load(__FX.studio); RVS._.syncNow(); RVS._.prep(); r.win1=T(win()); r.cos1=(win().match(/rs-cos/g)||[]).length;
    return r; })()`);
  out.errors = errors;
  process.stdout.write(JSON.stringify(out));
})();
