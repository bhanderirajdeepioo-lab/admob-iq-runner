// The page's dashParts() and the shell's kept() / pull() / __iqKeep on the files admob_iq/dash_split.py wrote: the REAL functions out of
// frontend/index.html, on a made-up device (its store, its network).
//   usage: node dash_split_frontend.js <index.html> <site dir> <site dir of the build before>      (prints ONE JSON report: {check: true|false})
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), zlib = require('zlib');
const [page, dir, dirBefore] = process.argv.slice(2), html = fs.readFileSync(page, 'utf8');
const cut = (a, b) => { const i = html.indexOf(a), j = html.indexOf(b, i); if (i < 0 || j < 0) throw new Error('not in the page: ' + a); return html.slice(i, j + b.length); };
const PAGE = [cut('async function fetchGzJson(', '\n}'), cut('async function gzJson(', '\n}'), cut('async function loadDashboardData(', '\n}'), cut('let DP=null, LATE=false;', 'throw e; return null; } }')].join('\n');
const SHELL = cut('const DASH=', "catch(()=>{}); }catch(e){} };");
const NEW = '/dashboard_new.json.gz', un = b => JSON.parse(zlib.gunzipSync(b)), file = (d, u) => fs.readFileSync(path.join(d, u.slice(1)));
const build = d => ({ whole: JSON.stringify(un(file(d, '/dashboard.json.gz'))), v: un(file(d, NEW)).__old__.v.map(x => '/dashboard_old_' + x + '.json.gz') });
const now = build(dir), before = build(dirBefore), added = now.v.filter(u => !before.v.includes(u));
const tick = ms => new Promise(r => setTimeout(r, ms));

// one device: its store (or none), its network (bad: address → [what goes wrong on each try: a status, 'cut' = the line drops, 'stuck' = no byte more])
function device(store, site = dir) {
  const dev = { asked: [], bad: {}, kept: new Map(), site };
  const net = async (u, o) => { dev.asked.push(u); const w = (dev.bad[u] || []).shift(), f = path.join(dev.site, u.replace(/^\//, ''));
    if (w === 'cut' || (w === 'moved' && o.redirect === 'error')) throw new TypeError('network'); if (w === 'moved') return new Response('Sign in', { status: 200 }); if (w > 0 || !fs.existsSync(f)) return new Response('', { status: w || 404 });
    if (w === 'late') await tick(60); if (/^turn/.test(w)) await new Promise((ok, no) => { setTimeout(ok, +w.slice(4)); o.signal.addEventListener('abort', () => no(new DOMException('', 'AbortError'))); }); const b = fs.readFileSync(f); if (w !== 'stuck') return new Response(b, { status: 200 });
    return new Response(new ReadableStream({ start(c) { c.enqueue(b.subarray(0, 5)); o.signal.addEventListener('abort', () => c.error(new DOMException('', 'AbortError'))); } })); };
  const X = 'https://x.example.test', cache = { match: async u => { const b = dev.kept.get(u); return b && new Response(b); }, keys: async () => [...dev.kept.keys()].map(u => ({ url: X + u })),
    put: async (u, r) => { dev.kept.set(u, Buffer.from(await r.arrayBuffer())); }, delete: async q => dev.kept.delete(q.url.replace(X, '')) };
  const W = { caches: store === 'none' ? undefined : { open: async () => { if (store === 'broken') throw new Error('SecurityError'); if (store === 'stuck') await new Promise(() => {}); return cache; } } };
  const said = dev.said = []; dev.sub = { set textContent(t) { said.push(t); } };
  const ls = dev.ls = {}; dev.me = { email: 'o@example.test' }; dev.now = '2026-11-29T18:29:00Z';   // (the last minute of the build's day, IST)
  const ctx = vm.createContext({ Response, Blob, DecompressionStream, TextDecoder, Uint8Array, AbortController, URL, W, window: W, isAll: () => false, document: { querySelector: q => (q === '#bootload .lsub' ? dev.sub : null) },
    localStorage: { getItem: k => ls[k] || null, setItem: (k, v) => { ls[k] = v; } }, Date: class extends Date { constructor(...a) { if (a.length) super(...a); else super(dev.now); } static now() { return super.now() * 100; } },   // (the shell's clock runs 100 × here, as oST below)
    tBase: () => '', onPartner: () => false, loadMe: async () => { dev.asked.push('/api/me'); await tick(10); return dev.me; }, refreshData: () => { dev.refreshed = (dev.refreshed || 0) + 1; }, oF: net, oST: (f, ms, ...a) => setTimeout(f, ms / 100, ...a), oCT: clearTimeout, setTimeout: (f, ms) => setTimeout(f, ms / 100), console });
  vm.runInContext(SHELL + '\nvar DATA=null, fetch=(u,o)=>DASH.test(u)?kept(u,o&&o.cache):oF(u,o);\n' + PAGE, ctx);
  // → the dashboard as text, null (the page reads the whole file), or 'net' (the network stopped it: the page keeps what it shows)
  dev.open = async (mode, data) => { dev.asked = []; ctx.mode = mode; vm.runInContext('DATA=' + (data ? '{}' : 'null'), ctx);
    const D = await vm.runInContext('dashParts(mode)', ctx).catch(e => (e.net ? 'net' : String(e))); await tick(20); return D && typeof D === 'object' ? JSON.stringify(D) : D; };   // (the keys' order too)
  // the page's start → [the dashboard, "more is on its way"], then the quiet refresh it asked for → the dashboard again
  dev.start = async () => { await tick(5); dev.asked = []; dev.refreshed = 0; vm.runInContext('DATA=null; LATE=false; DP=null', ctx);
    const D = await vm.runInContext('loadDashboardData()', ctx); dev.late = vm.runInContext('LATE', ctx); return JSON.stringify(D); };
  dev.next = async () => { await tick(5); if (dev.refreshed !== 1) return 'no refresh asked'; vm.runInContext('DATA={}', ctx); return JSON.stringify(await vm.runInContext('loadDashboardData()', ctx)); };
  return dev;
}
const eq = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
(async () => {
  const out = {};
  let d = device();
  out['first open: the whole, every part asked once'] = await d.open() === now.whole && eq(d.asked, [NEW, ...now.v]) && eq(d.kept.keys(), [NEW, ...now.v]);
  out['next open: only the new part'] = await d.open() === now.whole && eq(d.asked, [NEW]);
  out["this device's own copy: the whole, nothing asked"] = await d.open('only-if-cached') === now.whole && d.asked.length === 0;
  d.kept.delete(now.v[1]);
  out['… not when a piece is missing: none, nothing asked'] = await d.open('only-if-cached') === null && d.asked.length === 0;
  out['a missing piece: that one asked'] = await d.open() === now.whole && eq(d.asked, [NEW, now.v[1]]);
  d.kept.set(now.v[0], Buffer.from('damaged'));
  out['a damaged copy: that one asked again and replaced'] = await d.open() === now.whole && eq(d.asked, [NEW, now.v[0]]) && await d.open() === now.whole && eq(d.asked, [NEW]);
  d = device(undefined, dirBefore); const a = await d.open() === before.whole; d.site = dir;
  out['after a later build: the new part and the added piece only'] = a && added.length === 1 && before.v.every(u => now.v.includes(u)) && await d.open() === now.whole && eq(d.asked, [NEW, ...added]);
  d.kept.set('/dashboard_old_ffffffffffff.json.gz', Buffer.from('x')); await d.open();
  out['a piece no longer in use is dropped'] = eq(d.kept.keys(), [NEW, ...now.v]);
  for (const s of ['none', 'broken', 'stuck']) { d = device(s); out['store ' + s + ': from the network each time'] = await d.open() === now.whole && await d.open() === now.whole && eq(d.asked, [NEW, ...now.v]); }
  d = device(); d.bad[NEW] = [404];
  out['no parts in the site: the whole file instead'] = await d.open() === null && eq(d.asked, [NEW]);
  d = device(); d.bad[now.v[1]] = ['cut', 'cut'];
  out['the line drops at the start: the whole file instead, the other pieces kept'] = await d.open() === null && eq(d.kept.keys(), [NEW, ...now.v.filter(u => u !== now.v[1])]);
  out['… and the next open asks the missing one only'] = await d.open() === now.whole && eq(d.asked, [NEW, now.v[1]]);
  d.bad[NEW] = ['cut'];
  out['the line drops on a refresh: what is on screen stays'] = await d.open(undefined, true) === 'net' && eq(d.asked, [NEW]);
  d.bad[NEW] = [404];
  out['no parts on a refresh: the whole file instead'] = await d.open(undefined, true) === null;
  d.bad[NEW] = ['moved'];
  out['the sign-in page is never kept as data'] = await d.open(undefined, true) === 'net' && await d.open('only-if-cached') === now.whole;
  d = device(); d.bad[NEW] = ['stuck', 'stuck'];
  out['a download that stands still: asked again'] = await d.open() === now.whole && d.asked.filter(u => u === NEW).length === 3;
  d.bad[NEW] = ['stuck', 'stuck', 'stuck', 'stuck']; let t = Date.now();
  out['… three times at most, the wait doubles (12 + 24 + 48 s)'] = await d.open(undefined, true) === 'net' && d.asked.length === 3 && Math.abs(Date.now() - t - 840) < 150;
  d = device(); d.bad[now.v[0]] = ['stuck']; d.bad[now.v[1]] = ['stuck']; t = Date.now();
  out['two pieces stand still while the rest arrives: both asked again after 12 s'] = await d.open() === now.whole && Date.now() - t < 220;
  d = device(); now.v.forEach((u, i) => { d.bad[u] = ['turn' + (i + 1) * 80]; });   // (their first byte after 8, 16, 24, 32 s: never 12 s without any byte)
  out['pieces that come one after another only wait their turn: asked once each'] = await d.open() === now.whole && eq(d.asked, [NEW, ...now.v]);
  out['… meanwhile the loading card counts them'] = JSON.stringify(d.said.slice(1 - now.v.length)) === JSON.stringify(now.v.slice(1).map((u, i) => 'Purane din sirf pehli baar aate hain: ' + (i + 1) + ' / ' + now.v.length));
  d.said.length = 0; await d.open(); await d.open('only-if-cached');
  out['… and says nothing when they come from this device'] = d.said.length === 0;
  // ---- the start: what is drawn first, and when
  d = device(undefined, dirBefore); d.now = '2026-10-20T08:00:00Z';
  out['first visit: the login is asked first, then the parts'] = await d.start() === before.whole && !d.late && d.asked[0] === '/api/me' && d.refreshed === 0 && d.ls.iq2 === 'o@example.test';
  d.bad[NEW] = ['late'];
  out["next visit, the same day: this device's copy at once, the new data after"] = await d.start() === before.whole && d.late && d.asked[0] === NEW && await d.next() === before.whole;
  out['… the new part is asked once for both'] = d.asked.filter(u => u === NEW).length === 1;
  d.site = dir; d.bad[NEW] = ['late'];
  out['a new build the same day: the copy first, then the new build'] = await d.start() === before.whole && d.late && await d.next() === now.whole;
  out["the last minute of the build's day (IST): its copy is today's"] = (d.now = '2026-11-29T18:29:00Z', await d.start() === now.whole) && d.late;
  d.site = dirBefore; d.now = '2026-11-29T18:31:00Z';
  out['a minute later it is yesterday’s: never drawn, the network is waited for'] = await d.start() === before.whole && !d.late && d.refreshed === 0;
  const owner = { email: 'o@example.test' }; d.now = '2026-11-29T10:00:00Z';
  // a login after this one's visit today: its copy is still there when /api/me answers (the new part comes late)
  const then = async me => { d.site = dir; d.me = owner; await d.start(); const had = d.ls.iq2 === owner.email && await d.open('only-if-cached') === now.whole;
    d.site = dirBefore; d.bad[NEW] = ['late']; d.me = me; return had && await d.start() === before.whole && !d.late && d.refreshed === 0; };
  out['another login on this device: the copy is never drawn'] = await then({ email: 'other@example.test' });
  out['no answer about the login: the copy is never drawn'] = await then(null);
  d.site = dir; await d.start(); d.site = dirBefore; d.bad[NEW] = ['late']; d.me = owner;
  out['… and the next visit of that login has no copy either'] = d.ls.iq2 === '?' && await d.open('only-if-cached') === now.whole && await d.start() === before.whole && !d.late;
  d.site = dir; d.bad[NEW] = [404];
  out['no parts in the site: the whole file'] = (d.kept.clear(), await d.start()) === now.whole && !d.late && d.asked.includes('dashboard.json.gz');
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
