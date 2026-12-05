// Settings saves (SPEC_CONFIG_SAVE), frontend side: runs the REAL dashboard script (frontend/index.html's largest
// <script>) in a node vm with stub browser globals and a scripted fetch, then checks
//   - the pure helpers: cfgFileKey, cfgStatusOf, cfgApiErrMsg (the error texts with their HTTP status);
//   - ghCommitFile's path: /api/config/save only; unreachable (404 / network error) → 'dobara try karo', never GitHub;
//   - what each saver sends: only the keys its click changes ({v:1, ops}), whatever the page's copy holds (a failed
//     load, an old build); two forecast starts in one tab; approve during the country load (saved once), a failed
//     country load (toast); an empty / reversed range refused with a toast; Approve all skipping a metric with no range;
//   - a failed save leaves the page's copy as saved (a retry sends the same ops); a failed load of the served copy
//     refuses the save and every tick; the app-selection overlay a reload reads holds only this device's still-pending
//     accounts (over two reloads too; an older page version's overlay is dropped); a change made while its own save is
//     on the way is sent next (a toast says so); two saves of one file go in click order;
//   - an old browser GitHub token (gh_tok) is removed when the page loads;
//   - the Settings screen: the server note (no token box; "band hai" when the server cannot save), save buttons off
//     for a non-admin.
// Prints ONE JSON report; tests/test_config_save_frontend.py asserts on it.   usage: node config_save_frontend.js <script.js>
'use strict';
const fs = require('fs'), vm = require('vm');
const [scriptPath] = process.argv.slice(2);
const any = new Proxy(function () {}, {
  get: (t, k) => k === Symbol.toPrimitive ? (() => '') : (k === 'then' ? undefined : (k === 'length' ? 0 : any)),
  apply: () => any, construct: () => any, set: () => true, has: () => true,
});
const errors = [];
const LS = new Map([['gh_tok', 'test-browser-token']]);   // localStorage; an old browser GitHub token in it (gh_tok): never used
const removed = [];
const local = { getItem: k => (LS.has(k) ? LS.get(k) : null), setItem: (k, v) => { LS.set(k, String(v)); },
                removeItem: k => { removed.push(k); LS.delete(k); } };
const session = { getItem: () => null, setItem() {}, removeItem() {} };
const ctx = {
  console: { log() {}, info() {}, warn() {}, error: (...a) => errors.push('console.error ' + a.join(' ')) },
  window: any, document: any, localStorage: local, sessionStorage: session,
  navigator: any, location: { href: 'http://localhost/', search: '', hash: '', pathname: '/', origin: 'http://localhost', reload() {} },
  history: any, fetch: () => new Promise(() => {}), setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0,
  clearInterval() {}, requestAnimationFrame: () => 0, cancelAnimationFrame() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {}, DecompressionStream: any, Response: any, Blob: any, AbortController: any,
  URLSearchParams, URL, TextDecoder, TextEncoder, Intl, Date, Math, JSON, Promise, Array, Object, Number, String, Boolean,
  RegExp, Error, TypeError, Set, Map, WeakMap, Symbol, Float64Array, Uint8Array, isNaN, isFinite, parseInt, parseFloat,
  encodeURIComponent, decodeURIComponent, unescape, escape, btoa, atob, performance: { now: () => 0 },
  getComputedStyle: () => any, innerWidth: 375, innerHeight: 812, scrollTo() {}, alert() {}, confirm: () => false,
  prompt: () => null, IntersectionObserver: any, ResizeObserver: any, MutationObserver: any, Event: any, CustomEvent: any,
  HTMLElement: any, Node: any,
};
ctx.globalThis = ctx; ctx.self = ctx;
vm.createContext(ctx);
const SRC = fs.readFileSync(scriptPath, 'utf8');
try { vm.runInContext(SRC, ctx, { filename: 'index.js' }); }
catch (e) { errors.push('TOPLEVEL ' + e.message); }
const removedAtLoad = removed.slice();
// fcSaveStart lives inside the ROI module (not global): its own text, run here as it is
try { const i = SRC.indexOf('function fcSaveStart('), j = SRC.indexOf('\nfunction fcAll(', i);
  if (i < 0 || j < 0) throw new Error('not found'); vm.runInContext(SRC.slice(i, j), ctx); }
catch (e) { errors.push('fcSaveStart ' + e.message); }
const run = code => vm.runInContext(code, ctx);
const out = { errors, fns: {}, pure: {}, flows: {}, render: {}, removedAtLoad };
// a document whose elements the flows hand in (ELS); set after the script ran (its top level needs the stub)
const ELS = {};
const doc = new Proxy({}, { get: (t, k) => k === 'getElementById' ? (id => ELS[id] || null)
  : (k === 'querySelector' ? (() => null) : (k === 'querySelectorAll' ? (() => []) : any)) });
for (const f of ['ghCommitFile', 'ghCommit', 'cfgFileKey', 'cfgStatusOf', 'cfgApiErrMsg', 'cfgStatus', 'renderSettings', 'loadBaselineGeo',
  'ghCommitDirect', 'ghErrMsg', 'ghToken', 'ghSetToken', 'ghForget', 'GH_REPO']) {
  try { out.fns[f] = run(`typeof ${f}`); } catch (e) { out.fns[f] = 'error'; }
}
const J = JSON.stringify;
function pure(name, code) {
  try { out.pure[name] = JSON.parse(J(run(code))); } catch (e) { errors.push(name + ': ' + e.message); }
}

// ── pure helpers ──
pure('file_keys', `['config/account_names.json','config/app_names.json','config/selected_apps.json','config/approved_ranges.json',
  'config/other.json','approved_ranges.json','config/app_names.json.bak','../config/app_names.json',''].map(cfgFileKey)`);
pure('status_of', `[{status:0,data:null},{status:404,data:{error:'not_found'}},{status:200,data:{server_save:true,admin:true}},
  {status:200,data:{server_save:false,admin:false}},{status:200,data:null},{status:200,data:{hello:1}},{status:401,data:null},
  {status:503,data:{error:'x'}}].map(cfgStatusOf)`);
pure('api_err', `[cfgApiErrMsg(403,{error:'admin_only',msg:'Sirf admin settings badal sakta hai'}),
  cfgApiErrMsg(503,{error:'token_missing',msg:'GitHub token abhi Cloudflare me nahi daala'}),
  cfgApiErrMsg(502,{error:'github_auth',msg:'GitHub token expire/galat',gh_status:401}),
  cfgApiErrMsg(502,{error:'github_forbidden',msg:'Token ko repo me likhne ki permission nahi',gh_status:403}),
  cfgApiErrMsg(409,{error:'github_conflict',msg:'Kisi aur ne abhi save kiya — dobara try karo',gh_status:409}),
  cfgApiErrMsg(400,{error:'bad_request',msg:'Account id galat.',field:'content'}),
  cfgApiErrMsg(401,null), cfgApiErrMsg(500,{error:'server_error'}), cfgApiErrMsg(502,{msg:'x',gh_status:0})]`);

// ── flows: a scripted fetch (the Worker's two routes; anything else is recorded and fails) ──
function resp(status, json) {
  return { status, ok: status >= 200 && status < 300, type: 'basic',
           json: async () => { if (json === undefined) throw new SyntaxError('not json'); return JSON.parse(J(json)); } };
}
/** plan: {status: [code, json] | 'throw', statusQ: [one answer per status call, …], save: [[code, json] | 'throw', …],
 *  files: {'selected_apps.json': [[code, json] | 'throw', …] (one per load)}} */
function scripted(plan) {
  const calls = [];
  const statusQ = (plan.statusQ || []).slice(), saveQ = (plan.save || []).slice(), files = {};
  for (const [k, v] of Object.entries(plan.files || {})) files[k] = v.slice();
  const fetch = async (url, opt = {}) => {
    url = String(url);
    const method = opt.method || 'GET';
    calls.push({ url, method, body: opt.body ? JSON.parse(opt.body) : null });
    if (url === '/api/config/status') {
      const st = statusQ.length ? statusQ.shift() : plan.status;
      if (st === 'throw') throw new TypeError('Failed to fetch');
      return resp(...(st || [404, { error: 'not_found' }]));
    }
    if (url === '/api/config/save') {
      const r = saveQ.shift() || [200, { ok: true }];
      if (r === 'throw') throw new TypeError('Failed to fetch');
      if (r === 'hold') return new Promise(res => ctx.__held.push((st = 200, j = { ok: true }) => res(resp(st, j))));   // answered by __release([status, json])
      return resp(...r);
    }
    const f = files[url.split('?')[0]];
    if (f && f.length) {
      const r = f.shift();
      if (r === 'throw') throw new TypeError('Failed to fetch');
      return resp(...r);
    }
    throw new TypeError('unexpected fetch ' + method + ' ' + url);
  };
  return { calls, fetch };
}
const flush = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setImmediate(r)); };
let GEO = null;                                   // the scripted baseline_geo load: {resolve, reject} of the one in flight
async function flow(name, plan, code, after) {
  try {
    LS.clear();
    if (plan.token) LS.set('gh_tok', plan.token);
    const s = scripted(plan);
    ctx.fetch = s.fetch; ctx.__calls = s.calls;
    ctx.__toasts = [];
    for (const k of Object.keys(ELS)) delete ELS[k];
    run(`CFGST = null; CFGST_P = null; bToast = function (m) { __toasts.push(String(m)); };`);
    const ret = await run(code);
    await flush();
    out.flows[name] = { ret: ret === undefined ? '__undefined__' : ret, toasts: ctx.__toasts.slice(), calls: s.calls,
                        st: JSON.parse(J(run('CFGST'))), after: after ? JSON.parse(J(await run(after))) : null };
  } catch (e) { errors.push(name + ': ' + e.message + ' @ ' + ((e.stack || '').match(/at [^\n]*/g) || []).slice(0, 3).join(' < ')); }
}
const SRV = [200, { server_save: true, admin: true }];
const CHANGE = `{v:1,ops:[{path:['accounts','pub-1111111111'],value:{decided:true,selected:['ca-app-pub-1111111111~2222222222']}}]}`;
const SAVE = `ghCommitFile('config/selected_apps.json', ${CHANGE}, 'OK-MSG')`;
const A1 = 'ca-app-pub-1111111111~2222222222', A2 = 'ca-app-pub-1111111111~3333333333', A3 = 'ca-app-pub-1111111111~4444444444';
const U1 = 'ca-app-pub-1111111111/5555555555', U2 = 'ca-app-pub-1111111111/6666666666';
const B1 = 'ca-app-pub-2222222222~1111111111', B2 = 'ca-app-pub-2222222222~3333333333';
// baseline_geo rows (geoDecode): country, months, rev, low sample, then per metric lo, hi, latest, status; IN has no eCPM range
const geoRow = (cc, ecpm) => [cc, 3, 10, 0, 0.01, 0.02, 0.015, 0, 0.9, 0.95, 0.92, 0, 0.8, 0.9, 0.85, 0, ...ecpm, 2.5, 0];
const GEOJ = { [U1]: [geoRow('US', [2, 3]), geoRow('IN', [null, null])] };
const HALF = geoRow('GB', [2, 3]); HALF[5] = null;                // GB: CTR low only (a half-empty suggested range)
// the page state a reload leaves when its own copies failed to load (or are from an older build)
ctx.ctx_setup = () => run(`
  DATA = Object.assign({}, (typeof DATA==='object'&&DATA)||{}, {currency:'USD', usd_inr:88, roi:{starts:{}},
    accounts:[{account_id:'pub-1111111111', label:'Acct One', token:'ok', apps:[1], last_sync:'today'}],
    apps_catalog:[{account_id:'pub-1111111111', app_id:'${A1}', app_name:'App One', rev:12},
                  {account_id:'pub-1111111111', app_id:'${A2}', app_name:'App Two', rev:5}]});
  BASELINE = {data_range:{last:'2026-09'}, units:[{id:'${U1}', name:'Banner', appr_by_metric:{},
    range:{ctr:[0.01,0.02], match:[0.9,0.95], show:[0.8,0.9], ecpm:[null,null]}}]};
  APPR = {placements:{}}; APPROK = true; APPNAMES = {}; ACCNAMES = {}; ACCDIRTY = {};
  APPSEL = {accounts:{}}; APPSELDIRTY = {}; APPSELMINE = {}; APPSELOFF = {}; APPSELOK = true;   // loaded: no decision saved for any account yet
  BGEO = ${J(GEOJ)}; BGLOADING = false; BGWAIT = [];
  rerender = function () {}; rerenderSettings = function () {}; bRerender = function () {};
  fetchGzJson = function () { return new Promise(function (resolve, reject) { __geo.push({resolve, reject}); }); };`);
ctx.__geo = []; ctx.__held = []; ctx.__release = (...a) => ctx.__held.shift()(...a); ctx.__ELS = ELS; ctx.setImmediate = setImmediate;
ctx.tick = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r)); };
// a reload: the page's own state back to how the script starts it (localStorage stays)
ctx.reload = () => run(`APPSEL = {accounts:{}}; APPSELDIRTY = {}; APPSELMINE = {}; APPSELOFF = {}; APPSELOK = false;`);
const posts = f => f.calls.filter(c => c.url === '/api/config/save');

(async () => {
  ctx.document = doc;
  // the save path itself
  await flow('server_ok', { status: SRV, save: [[200, { ok: true, file: 'selected_apps', sha: 'c1' }]] }, SAVE);
  await flow('server_gh401', { status: SRV, save: [[502, { error: 'github_auth', msg: 'GitHub token expire/galat', gh_status: 401 }]] }, SAVE);
  await flow('server_admin403', { status: [200, { server_save: true, admin: false }],
    save: [[403, { error: 'admin_only', msg: 'Sirf admin settings badal sakta hai' }]] }, SAVE);
  await flow('server_no_token503', { status: [200, { server_save: false, admin: true }],
    save: [[503, { error: 'token_missing', msg: 'GitHub token abhi Cloudflare me nahi daala' }]] }, SAVE);
  await flow('server_auth401', { status: [401, { error: 'unauthorized', msg: 'Login zaroori — page reload karo' }],
    save: [[401, { error: 'unauthorized', msg: 'Login zaroori — page reload karo' }]] }, SAVE);
  await flow('unreach_404', { status: [404, { error: 'not_found' }], token: 'test-browser-token' }, SAVE);
  await flow('unreach_net', { status: 'throw', token: 'test-browser-token' }, SAVE);
  await flow('unreach_html', { status: [200, undefined] }, SAVE);
  await flow('save_net', { status: SRV, save: ['throw'], token: 'test-browser-token' }, SAVE);
  await flow('save_404', { status: SRV, save: [[404, { error: 'not_found' }]] }, SAVE);
  await flow('status_cached', { status: SRV, save: [[200, { ok: true }], [200, { ok: true }]] },
    `(async () => { await ${SAVE}; return await ${SAVE}; })()`);
  await flow('reask_after_unreachable', { statusQ: ['throw', SRV], save: [[200, { ok: true }]] },
    `(async () => { const a = await ${SAVE}; const b = await ${SAVE}; return [a, b]; })()`);

  // what each saver sends (the page's own copies failed to load: empty)
  await flow('fc_two', { status: SRV }, `(async () => { ctx_setup(); await fcSaveStart('${A1}','2025-10-01');
    await fcSaveStart('${A2}','2025-11-01'); await fcSaveStart('${A3}',null); })()`);
  await flow('fc_fail', { status: SRV, save: [[409, { error: 'github_conflict', msg: 'x' }]] },
    `(async () => { ctx_setup(); await fcSaveStart('${A1}','2025-10-01'); })()`);
  await flow('app_name', { status: SRV }, `(async () => { ctx_setup(); APPNAMES = {'${A2}':'Old copy of someone else'};
    ADAPP = 'App One'; __ELS['ad-nameinput'] = {value:'  New Name  '}; appNameSave(); await new Promise(r => setImmediate(r));
    ADAPP = 'App Two'; __ELS['ad-nameinput'] = {value:''}; appNameSave(); })()`, `APPNAMES`);
  await flow('acc_names', { status: SRV }, `(async () => { ctx_setup(); accNameSet('pub-1111111111','  Main  ');
    await accNameSave(); await accNameSave(); accNameSet('pub-2222222222',''); await accNameSave(); })()`);
  await flow('app_pick', { status: SRV }, `(async () => { ctx_setup(); appPickToggle('pub-1111111111','${A2}');
    await appPickSave(); await appPickSave(); })()`);
  // a failed save keeps what is not saved yet: the next Save sends the same op
  await flow('acc_names_retry', { status: SRV, save: ['throw', [200, { ok: true }]] }, `(async () => { ctx_setup();
    accNameSet('pub-1111111111','Main'); await accNameSave(); await accNameSave(); })()`);
  await flow('app_pick_retry', { status: SRV, save: [[502, { error: 'github_unavailable', msg: 'x' }], [200, { ok: true }]] },
    `(async () => { ctx_setup(); appPickToggle('pub-1111111111','${A2}'); await appPickSave(); await appPickSave(); })()`);
  await flow('app_pick_none', { status: SRV }, `(async () => { ctx_setup(); appPickAll('pub-1111111111', false); await appPickSave(); })()`);
  // selected_apps.json did not load: the picker shows a guess → a tick / Select all changes nothing (toast) and keeps
  // nothing for a reload; after the reload the toast asks for, the saved choice shows and nothing is sent over it
  await flow('app_pick_load_failed', { status: SRV, files: { 'selected_apps.json': [[500, {}],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A2] } } }]] } }, `(async () => { ctx_setup();
    loadAppSel(); await tick(); appPickToggle('pub-1111111111','${A2}'); appPickAll('pub-1111111111', true); await appPickSave();
    const guess = {sel: JSON.parse(JSON.stringify(APPSEL.accounts)), dirty: Object.keys(APPSELDIRTY), stored: localStorage.getItem('app_sel')};
    reload(); loadAppSel(); await tick(); await appPickSave(); return {guess, shown: JSON.parse(JSON.stringify(APPSEL.accounts))}; })()`);
  // two saves of one file: the second goes only once the first has its answer (a failure too); another file does not wait
  await flow('same_file_in_order', { status: SRV, save: ['hold'] }, `(async () => { ctx_setup();
    const a = ghCommitFile('config/account_names.json', {v:1,ops:[{path:['pub-1111111111'],value:'First'}]}); await tick();
    const b = ghCommitFile('config/account_names.json', {v:1,ops:[{path:['pub-1111111111'],value:'Second'}]});
    const c = ghCommitFile('config/app_names.json', {v:1,ops:[{path:['${A1}'],value:'Other file'}]}); await tick();
    const mid = __calls.filter(x => x.url === '/api/config/save').length;
    __release(502, {error:'github_unavailable', msg:'x'}); return [mid, await a, await b, await c]; })()`);
  // the load writes the overlay back with only the still-pending accounts (a caught-up one goes, so it can never cover a
  // later save from another device); nothing pending: the key is removed
  await flow('appsel_load_rewrites', { status: SRV, files: { 'selected_apps.json': [
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] }, 'pub-2222222222': { decided: true, selected: [B1] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] }, 'pub-2222222222': { decided: true, selected: [B1, B2] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1] }, 'pub-2222222222': { decided: true, selected: [B1, B2] } } }]] } },
    `(async () => { ctx_setup(); localStorage.setItem('app_sel_v', String(APPSEL_VER));
      localStorage.setItem('app_sel', JSON.stringify({accounts: {'pub-1111111111': {decided: true, selected: ['${A1}']},
        'pub-2222222222': {decided: true, selected: ['${B1}']}}, dirty: ['pub-1111111111', 'pub-2222222222']}));
      reload(); loadAppSel(); await tick(); const stored = JSON.parse(localStorage.getItem('app_sel'));
      reload(); loadAppSel(); await tick(); const shown = JSON.parse(JSON.stringify(APPSEL.accounts)); await appPickSave();
      reload(); loadAppSel(); await tick(); return {stored, shown, last: localStorage.getItem('app_sel')}; })()`);
  // reload: this device's saved account shows until the build catches up; another device's save of an account this
  // device never touched shows and is never sent back
  await flow('appsel_other_device', { status: SRV, files: { 'selected_apps.json': [
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] }, 'pub-2222222222': { decided: true, selected: [B1] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] }, 'pub-2222222222': { decided: true, selected: [B1, B2] } } }]] } },
    `(async () => { ctx_setup(); APPSELOK = false; loadAppSel(); await tick(); appPickToggle('pub-1111111111','${A2}'); await appPickSave();
      reload(); loadAppSel(); await tick(); const shown = JSON.parse(JSON.stringify(APPSEL.accounts));
      await appPickSave(); appPickToggle('pub-1111111111','${A1}'); await appPickSave(); return shown; })()`);
  // a change that was never saved (the save failed) is still sent after a reload
  await flow('appsel_unsaved', { status: SRV, save: ['throw', [200, { ok: true }]], files: { 'selected_apps.json': [
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }]] } },
    `(async () => { ctx_setup(); APPSELOK = false; loadAppSel(); await tick(); appPickToggle('pub-1111111111','${A2}'); await appPickSave();
      reload(); loadAppSel(); await tick(); await appPickSave(); })()`);
  // the same, failing twice over two reloads: the change is still this device's and still sent on the 3rd Save
  await flow('appsel_unsaved_twice', { status: SRV, save: ['throw', 'throw', [200, { ok: true }]], files: { 'selected_apps.json': [
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }]] } },
    `(async () => { ctx_setup(); APPSELOK = false; loadAppSel(); await tick(); appPickToggle('pub-1111111111','${A2}'); await appPickSave();
      reload(); loadAppSel(); await tick(); await appPickSave(); reload(); loadAppSel(); await tick(); await appPickSave(); })()`);
  // a save the build has not picked up yet: still shown after two reloads
  await flow('appsel_saved_two_reloads', { status: SRV, files: { 'selected_apps.json': [
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }],
      [200, { accounts: { 'pub-1111111111': { decided: true, selected: [A1, A2] } } }]] } },
    `(async () => { ctx_setup(); APPSELOK = false; loadAppSel(); await tick(); appPickToggle('pub-1111111111','${A2}'); await appPickSave();
      reload(); loadAppSel(); await tick(); reload(); loadAppSel(); await tick(); return JSON.parse(JSON.stringify(APPSEL.accounts)); })()`);
  // an overlay an older page version wrote (app_sel_v 2: the whole APPSEL) is dropped, never shown or sent
  await flow('appsel_old_overlay', { status: SRV, files: { 'selected_apps.json': [
      [200, { accounts: { 'pub-2222222222': { decided: true, selected: [B1, B2] } } }]] } },
    `(async () => { ctx_setup(); APPSELOK = false; localStorage.setItem('app_sel_v', '2');
      localStorage.setItem('app_sel', JSON.stringify({accounts: {'pub-2222222222': {decided: true, selected: ['${B1}']}}, dirty: ['pub-2222222222']}));
      reload(); loadAppSel(); await tick(); const shown = JSON.parse(JSON.stringify(APPSEL.accounts)); await appPickSave(); return shown; })()`,
    `localStorage.getItem('app_sel')`);
  // a change made while its own save is on the way is still sent by the next Save
  await flow('acc_names_during_save', { status: SRV, save: ['hold', [200, { ok: true }]] }, `(async () => { ctx_setup();
    accNameSet('pub-1111111111','First'); const p = accNameSave(); await tick(); accNameSet('pub-1111111111','Second');
    __release(); await p; await accNameSave(); })()`);
  await flow('app_pick_during_save', { status: SRV, save: ['hold', [200, { ok: true }]] }, `(async () => { ctx_setup();
    appPickToggle('pub-1111111111','${A2}'); const p = appPickSave(); await tick(); appPickToggle('pub-1111111111','${A1}');
    __release(); await p; await appPickSave(); })()`, `JSON.parse(localStorage.getItem('app_sel'))`);
  await flow('appr_metric', { status: SRV }, `(() => { ctx_setup();
    APPR = {placements:{'${U2}':{metrics:{ctr:{range:[1,2],approved_at:'2026-01'}}}}};   // an old copy: never sent
    bApprMetricSave('${U1}','ctr',[0.011,0.021]); })()`);
  await flow('appr_geo_loading', { status: SRV }, `(async () => { ctx_setup(); BGEO = null; __pageCb = 0;
    loadBaselineGeo(() => { __pageCb++; });                   // the ad-unit page starts the load …
    bApprMetricSave('${U1}','show',[0.8,0.9]);                // … Approve is clicked while it runs
    await new Promise(r => setImmediate(r)); const n = __geo.length; __geo.shift().resolve(${J(GEOJ)}); return n; })()`,
    `({pageCb: __pageCb, wait: BGWAIT.length, geo: BGEO ? Object.keys(BGEO) : null})`);
  await flow('appr_geo_throwing_cb', { status: SRV }, `(async () => { ctx_setup(); BGEO = null;
    loadBaselineGeo(() => { throw new Error('page render'); });   // the ad-unit page's own callback fails …
    bApprMetricSave('${U1}','show',[0.8,0.9]);                     // … the Approve queued after it still saves
    await new Promise(r => setImmediate(r)); __geo.shift().resolve(${J(GEOJ)}); })()`);
  await flow('appr_geo_fail', { status: SRV }, `(async () => { ctx_setup(); BGEO = null;
    bApprMetricSave('${U1}','show',[0.8,0.9]); __geo.shift().reject(new Error('http 404')); })()`,
    `({wait: BGWAIT.length, loading: BGLOADING})`);
  await flow('appr_bad_boxes', { status: SRV }, `(() => { ctx_setup(); const r = [];
    for (const v of [['', '2.1'], ['5', '2'], ['x', '1'], ['', '']]) {
      r.push(bReadMet({querySelectorAll: () => [{value:v[0]},{value:v[1]}]}, 'ctr'));
      bApprMetricBtn({closest: () => ({querySelectorAll: () => [{value:v[0]},{value:v[1]}]})}, '${U1}', 'ctr');
      bSaveCountryBtn({closest: () => ({querySelectorAll: () => [{value:v[0]},{value:v[1]}]})}, '${U1}', 'US', 'ctr');
    }
    bApprMetricSave('${U1}','ecpm',null);                     // "Approve update" with no suggested range
    bSaveCountryMetric('${U1}','US','ctr',null);
    r.push(bReadMet({querySelectorAll: () => [{value:'1.5'},{value:'2.5'}]}, 'ctr'), bReadMet({querySelectorAll: () => [{value:'3'}]}, 'ecpm'));
    return r; })()`, `APPR`);
  await flow('appr_all', { status: SRV }, `(() => { ctx_setup();
    const vals = {ctr:['1.00','2.00'], match:['90.0','95.0'], show:['80.0','90.0'], ecpm:['','']};
    const panel = {querySelector: (q) => { const k = /data-mk="(\\w+)"/.exec(q)[1];
      return {querySelectorAll: () => [{value:vals[k][0]},{value:vals[k][1]}]}; }};
    bApprAll({closest: () => panel}, '${U1}'); })()`);
  await flow('appr_all_none', { status: SRV }, `(() => { ctx_setup();
    BASELINE.units[0].appr_by_metric = {ctr:'approved', match:'approved', show:'approved'};
    bApprAll({closest: () => ({querySelector: () => ({querySelectorAll: () => [{value:''},{value:''}]})})}, '${U1}'); })()`);
  // a failed save puts the page's copy back: the retry sends the same ops (country snapshots too)
  await flow('appr_retry', { status: SRV, save: ['throw', [200, { ok: true }]] }, `(async () => { ctx_setup();
    bApprMetricSave('${U1}','ctr',[0.011,0.021]); await tick(); const mid = JSON.stringify(APPR);
    bApprMetricSave('${U1}','ctr',[0.011,0.021]); await tick(); return mid; })()`, `APPR`);
  await flow('appr_all_retry', { status: SRV, save: [[502, { error: 'github_unavailable', msg: 'x' }], [200, { ok: true }]] }, `(async () => {
    ctx_setup(); const vals = {ctr:['1.00','2.00'], match:['90.0','95.0'], show:['80.0','90.0'], ecpm:['','']};
    const panel = {querySelector: (q) => { const k = /data-mk="(\\w+)"/.exec(q)[1];
      return {querySelectorAll: () => [{value:vals[k][0]},{value:vals[k][1]}]}; }};
    bApprAll({closest: () => panel}, '${U1}'); await tick(); const mid = JSON.stringify(APPR);
    bApprAll({closest: () => panel}, '${U1}'); await tick(); return mid; })()`);
  // approved_ranges.json did not load (or not yet): an Approve from the empty copy is refused; a good load allows it
  await flow('appr_load_failed', { status: SRV, files: { 'approved_ranges.json': [[500, {}]] } }, `(async () => { ctx_setup();
    APPROK = false; loadApprovals(); await tick(); bApprMetricSave('${U1}','ctr',[0.011,0.021]); await tick();
    bSaveCountryMetric('${U1}','US','ctr',[0.01,0.02]); bKeepMetric('${U1}','ctr'); await tick(); return APPROK; })()`, `APPR`);
  await flow('appr_load_ok', { status: SRV, files: { 'approved_ranges.json': [[200, { placements: {} }]] } }, `(async () => { ctx_setup();
    APPROK = false; loadApprovals(); await tick(); bApprMetricSave('${U1}','ctr',[0.011,0.021]); await tick(); return APPROK; })()`);
  // a country whose suggested range is half empty is not snapshotted
  await flow('appr_half_geo', { status: SRV }, `(() => { ctx_setup(); BGEO['${U1}'].push(${J(HALF)});
    bApprMetricSave('${U1}','ctr',[0.011,0.021]); })()`);
  // a placement whose first save was a country edit has no "metrics": not an old flat entry, never sent whole
  await flow('appr_after_country_edit', { status: SRV }, `(() => { ctx_setup();
    APPR = {placements:{'${U1}':{countries:{US:{metrics:{ctr:{range:[0.012,0.018],approved_at:'2026-09'}}}}}}};
    bApprMetricSave('${U1}','show',[0.8,0.9]); })()`);
  // per-metric placement with one old flat country: sent whole first (the flat country would be hidden otherwise)
  await flow('appr_mixed', { status: SRV }, `(() => { ctx_setup();
    APPR = {placements:{'${U1}':{metrics:{ctr:{range:[0.01,0.02],approved_at:'2026-09'}}, countries:{US:{ecpm:[2,3]}}}}};
    bApprMetricSave('${U1}','show',[0.8,0.9]); })()`);
  await flow('appr_old_flat', { status: SRV }, `(() => { ctx_setup();
    APPR = {placements:{'${U1}':{approved_at:'2026-05', range:{show:[0.8,0.9]}, countries:{US:{ecpm:[2,3]}}}}};
    bApprMetricSave('${U1}','ctr',[0.01,0.02]); })()`);
  await flow('appr_country_edit', { status: SRV }, `(() => { ctx_setup();
    bSaveCountryBtn({closest: () => ({querySelectorAll: () => [{value:'1.20'},{value:'1.80'}]})}, '${U1}', 'US', 'ctr'); })()`);
  await flow('appr_keep', { status: SRV }, `(() => { ctx_setup(); BASELINE.data_range.current_month = '2026-10';
    APPR = {placements:{'${U1}':{metrics:{ecpm:{range:[2,3],approved_at:'2026-08'}}}}}; bKeepMetric('${U1}','ecpm'); })()`);

  // ── Settings screen render (plain object instead of a DOM element) ──
  try {
    run(`screenDiv = function (id) { return {dataset:{screen:id}, classList:{add(){}, contains(){ return false; }}, innerHTML:'', querySelector(){ return null; }, querySelectorAll(){ return []; }}; };
      ctx_setup(); CURVIEW = 'USD';`);
    const states = { none: 'null', unreachable: '{reach:false}', server_admin: '{reach:true,server_save:true,admin:true}',
                     server_team: '{reach:true,server_save:true,admin:false}', noserver_admin: '{reach:true,server_save:false,admin:true}',
                     noserver_team: '{reach:true,server_save:false,admin:false}', auth_unknown: '{reach:true,server_save:false,admin:null,status:401}' };
    for (const [k, st] of Object.entries(states)) {
      for (const tok of [null, 'test-browser-token']) {
        LS.clear();
        if (tok) LS.set('gh_tok', tok);
        out.render[k + (tok ? '_tok' : '')] = String(run(`(() => { CFGST = ${st}; return renderSettings().innerHTML; })()`));
      }
    }
  } catch (e) { errors.push('render: ' + e.message); }
  process.stdout.write(J(out));
})();
