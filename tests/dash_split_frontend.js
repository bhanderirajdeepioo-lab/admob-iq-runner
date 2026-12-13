// The page's dashParts() / dashPart() and the shell's kept() / turn() / pull() / __iqKeep on the files admob_iq/dash_split.py wrote, and its file() / stay()
// on every other data file: the REAL functions out of frontend/index.html, on a made-up device (its stores, its network).
//   usage: node dash_split_frontend.js <index.html> <site dir> <site dir of the build before>      (prints ONE JSON report: {check: true|false})
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), zlib = require('zlib');
const [page, dir, dirBefore] = process.argv.slice(2), html = fs.readFileSync(page, 'utf8');
const cut = (a, b) => { const i = html.indexOf(a), j = html.indexOf(b, i); if (i < 0 || j < 0) throw new Error('not in the page: ' + a); return html.slice(i, j + b.length); };
const PAGE = [cut('async function fetchGzJson(', '\n}'), cut('async function gzJson(', '\n}'), cut('async function loadDashboardData(', '\n}'), cut('async function dashPart(', 'return null; } }')].join('\n');
const SHELL = cut('const DASH=', "catch(()=>{}); }catch(e){} };");
const NEW = '/dashboard_new.json.gz', un = b => JSON.parse(zlib.gunzipSync(b)), file = (d, u) => fs.readFileSync(path.join(d, u.slice(1)));
const build = d => ({ whole: JSON.stringify(un(file(d, '/dashboard.json.gz'))), v: un(file(d, NEW)).__old__.v.map(x => '/dashboard_old_' + x + '.json.gz') });
const now = build(dir), before = build(dirBefore), added = now.v.filter(u => !before.v.includes(u));
const tick = ms => new Promise(r => setTimeout(r, ms));

// one device: its store (or none), its network (bad: address → [what goes wrong on each try: a status, 'cut' = the line
// drops, 'stuck' = no byte more, 'slow' = a few bytes every 8 s, 'moved' = the sign-in page instead, 'away' = the app is put
// away for 5 minutes meanwhile]; busy / most = downloads running at one time)
function device(store, site = dir) {
  const dev = { asked: [], bad: {}, kept: new Map(), files: new Map(), put: {}, site, busy: 0, most: 0, skip: 0 };
  const net = async (u, o) => { dev.asked.push(u); const w = (dev.bad[u] || []).shift(), at = u.split('?')[0], mine = dev.put[at], f = path.join(dev.site, at.replace(/^\//, ''));
    if (w === 'cut' || (w === 'moved' && o.redirect === 'error')) throw new TypeError('network'); if (w === 'moved') return o.redirect === 'manual' ? { ok: false, status: 0, type: 'opaqueredirect', body: null } : new Response('Sign in', { status: 200 }); if (w > 0 || (!mine && !fs.existsSync(f))) return new Response('{"ok":false}', { status: w || 404 });
    if (w === 'late') await tick(60); if (w === 'away') dev.skip += 3e5; if (/^turn/.test(w)) await new Promise((ok, no) => { setTimeout(ok, +w.slice(4)); o.signal.addEventListener('abort', () => no(new DOMException('', 'AbortError'))); }); const b = mine || fs.readFileSync(f);
    if (w !== 'stuck') { dev.most = Math.max(dev.most, ++dev.busy); return new Response(new ReadableStream({ async start(c) { for (let i = 0, n = w === 'slow' ? 4 : 1; i < n; i++) { await tick(w === 'slow' ? 80 : 2); if (o.signal && o.signal.aborted) return; c.enqueue(b.subarray(b.length * i / n, b.length * (i + 1) / n)); } dev.busy--; c.close(); } }), { status: 200 }); }
    return new Response(new ReadableStream({ start(c) { c.enqueue(b.subarray(0, 5)); o.signal.addEventListener('abort', () => c.error(new DOMException('', 'AbortError'))); } })); };
  const X = 'https://x.example.test', cache = m => ({ match: async (u, o) => { const k = m.has(u) ? u : o && o.ignoreSearch ? [...m.keys()].find(x => x.split('?')[0] === u) : null, b = m.get(k); return b && new Response(b); }, keys: async () => [...m.keys()].map(u => ({ url: X + u })),
    put: async (u, r) => { m.set(u, Buffer.from(await r.arrayBuffer())); }, delete: async q => m.delete(q.url.replace(X, '')) });
  const W = dev.W = { location: { href: X + '/' }, crypto: require('crypto').webcrypto,
    caches: store === 'none' ? undefined : { open: async n => { if (store === 'broken') throw new Error('SecurityError'); if (store === 'stuck') await new Promise(() => {}); return cache({ 'iq-dash': dev.kept, 'iq-files': dev.files }[n]); } } };
  const said = dev.said = []; dev.sub = { set textContent(t) { said.push(t); } };
  const ls = dev.ls = {}; dev.me = { email: 'o@example.test' }; dev.now = '2026-11-29T18:29:00Z';   // (the last minute of the build's day, IST)
  const ctx = dev.ctx = vm.createContext({ Response, Blob, DecompressionStream, TextDecoder, Uint8Array, AbortController, URL, W, window: W, isAll: () => false, document: { querySelector: q => (q === '#bootload .lsub' ? dev.sub : null) },
    localStorage: { getItem: k => ls[k] || null, setItem: (k, v) => { ls[k] = v; }, removeItem: k => { delete ls[k]; } }, Date: class extends Date { constructor(...a) { if (a.length) super(...a); else super(dev.now); } static now() { return super.now() * 100 + dev.skip; } },   // (the shell's clock runs 100 × here, as oST below)
    tBase: () => '', onPartner: () => false, loadMe: async () => { dev.asked.push('/api/me'); await tick(10); dev.with = dev.asked.includes(NEW); const x = Array.isArray(dev.me) ? dev.me.shift() : dev.me; if (x === 'silent') await new Promise(() => {}); return x; }, refreshData: () => { dev.refreshed = (dev.refreshed || 0) + 1; }, oF: net, oST: (f, ms, ...a) => setTimeout(f, ms / 100, ...a), oCT: clearTimeout, setTimeout: (f, ms) => setTimeout(f, ms / 100 + 2), console });   // (+ 2: never before its time by the clock above, which counts whole ms)
  vm.runInContext(SHELL + '\nvar DATA=null, fetch=(u,o)=>data(u,o)||oF(u,o);\n' + PAGE, ctx);
  // → the dashboard as text, null (the page reads the whole file), or 'net' (the network stopped it: the page keeps what it shows)
  dev.open = async (mode, data) => { dev.asked = []; ctx.mode = mode; vm.runInContext('DATA=' + (data ? '{}' : 'null'), ctx);
    const D = await vm.runInContext('dashParts(mode)', ctx).catch(e => (e.net ? 'net' : String(e))); await tick(20); return D && typeof D === 'object' ? JSON.stringify(D) : D; };   // (the keys' order too)
  // any other data file → what is in it, or what went wrong (what the shell keeps is in place by then)
  dev.get = async u => { dev.asked = []; const j = await vm.runInContext('fetchGzJson(' + JSON.stringify(u) + ')', ctx).catch(e => e.message || e.name); await tick(20); return typeof j === 'object' ? j.n : j; };
  dev.fetch = (u, o) => { ctx.ask = [u, o]; return vm.runInContext('fetch(...ask)', ctx); };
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
  out['… one download at a time'] = now.v.length > 1 && d.most === 1;
  out['next open: only the new part'] = await d.open() === now.whole && eq(d.asked, [NEW]);
  out["this device's own copy: the whole, nothing asked"] = await d.open('only-if-cached') === now.whole && d.asked.length === 0;
  d.kept.delete(now.v[1]); d.ls.iq2v = 'ffffffffffff';
  out['… not when a piece is missing: none, nothing asked (and the list of a visit on its way stays)'] = await d.open('only-if-cached') === null && d.asked.length === 0 && 'iq2v' in d.ls; delete d.ls.iq2v;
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
  d.ls.iq2v = 'ffffffffffff'; d.bad[NEW] = [404, 404];
  out['… the pieces an earlier visit did not finish are asked once more then, not at every open'] = await d.open() === null && d.asked.length === 3 && await d.open() === null && eq(d.asked, [NEW]);
  d.bad[now.v[1]] = [404, 404];
  out['… a piece that is not there: asked twice, then the whole file'] = await d.open() === null && d.asked.filter(u => u === now.v[1]).length === 2;
  d.bad[now.v[1]] = ['turn80', 'turn80']; const visit = d.open(); await tick(60); const left = d.ls.iq2v; await visit;   // (a visit closed while its last piece comes leaves this list)
  d.ls.iq2v = left; d.kept.delete(now.v[1]); d.kept.delete(now.v[2]); d.said.length = 0;
  out['a visit that ended with two pieces missing: the next asks them first (the card counts them), then the new part'] = await d.open() === now.whole && JSON.stringify(d.asked) === JSON.stringify([now.v[1], now.v[2], NEW])
    && [1, 0].every(k => d.said.includes('Purane din sirf pehli baar aate hain: ' + (now.v.length - k) + ' / ' + now.v.length));
  out['… and the one after that only the new part'] = await d.open() === now.whole && eq(d.asked, [NEW]) && !('iq2v' in d.ls);
  d.ls.iq2v = ['ffffffffffff', 'eeeeeeeeeeee', 'dddddddddddd', now.v[0].slice(15, 27)].join(); for (const c of 'ed') d.kept.set('/dashboard_old_' + c.repeat(12) + '.json.gz', zlib.gzipSync('{}')); d.kept.delete(now.v[0]); d.kept.delete(now.v[1]);
  d.bad[now.v[0]] = [500, 500, 'late']; d.bad[now.v[1]] = ['late']; d.said.length = 0;
  out['… pieces that are gone or no longer used, one the server failed on: the new part says what is needed, the card counts those'] = await d.open() === now.whole && !('iq2v' in d.ls)
    && eq(d.asked, [...Array(2).fill('/dashboard_old_ffffffffffff.json.gz'), ...Array(3).fill(now.v[0]), NEW, now.v[1]])
    && JSON.stringify(d.said.slice(-2)) === JSON.stringify([1, 0].map(k => 'Purane din sirf pehli baar aate hain: ' + (now.v.length - k) + ' / ' + now.v.length));
  d = device(); d.bad[NEW] = ['cut']; d.bad[now.v[1]] = Array(5).fill('cut'); let t = Date.now();
  out['the line drops at the start: asked until it is here (2 s between the tries), the whole ones not again'] = await d.open() === now.whole && Date.now() - t > 118 && eq(d.asked, [NEW, NEW, ...now.v, ...Array(5).fill(now.v[1])]);
  out['… and the loading card says so'] = d.said[0] === 'Internet atak raha hai, phir se maang rahe hain…';
  d.bad[NEW] = ['cut', 'cut']; d.said.length = 0;
  out['the line drops twice on a refresh: asked three times, nothing said'] = await d.open(undefined, true) === now.whole && eq(d.asked, [NEW, NEW, NEW]) && d.said.length === 0;
  d.bad[NEW] = ['cut', 'cut', 'cut'];
  out['… three times: what is on screen stays'] = await d.open(undefined, true) === 'net' && eq(d.asked, [NEW, NEW, NEW]);
  d.bad[NEW] = [404];
  out['no parts on a refresh: the whole file instead'] = await d.open(undefined, true) === null;
  d.bad[NEW] = ['moved'];
  out['the sign-in page is never kept as data'] = await d.open(undefined, true) === null && await d.open('only-if-cached') === now.whole;
  d.bad[NEW] = ['moved'];
  out['… and is an answer: not asked for ever at the start'] = await d.open() === null && eq(d.asked, [NEW]);
  d.kept.delete(now.v[1]); d.bad[now.v[1]] = ['cut', 'cut', 'cut'];
  out['a piece the line drops three times on a refresh: what is on screen stays'] = await d.open(undefined, true) === 'net' && eq(d.asked, [NEW, ...Array(3).fill(now.v[1])]);
  d = device(); d.bad[NEW] = ['stuck', 'stuck'];
  out['a download that stands still: asked again'] = await d.open() === now.whole && d.asked.filter(u => u === NEW).length === 3;
  d = device(); d.bad[NEW] = ['slow'];
  out['a slow one with a few bytes every 8 s: asked once'] = await d.open() === now.whole && eq(d.asked, [NEW, ...now.v]);
  d.bad[NEW] = Array(9).fill('stuck'); t = Date.now();
  out['… the wait doubles (12 + 24 + 48 s), three times over on a refresh'] = await d.open(undefined, true) === 'net' && d.asked.length === 9 && Math.abs(Date.now() - t - 2560) < 450;
  d = device(); now.v.forEach(u => { d.bad[u] = ['turn80']; });   // (each one's first byte 8 s after its own turn came)
  out['pieces wait their turn: asked once each, however long the ones before took'] = await d.open() === now.whole && eq(d.asked, [NEW, ...now.v]);
  out['… meanwhile the loading card counts them'] = JSON.stringify(d.said) === JSON.stringify([0, ...now.v].map((u, i) => 'Purane din sirf pehli baar aate hain: ' + i + ' / ' + now.v.length));
  d.said.length = 0; await d.open(); await d.open('only-if-cached');
  out['… and says nothing when they come from this device'] = d.said.length === 0;
  // ---- the start: what is drawn first, and when
  d = device(undefined, dirBefore); d.now = '2026-10-20T08:00:00Z';
  out['first visit: the login is asked first, then the parts'] = await d.start() === before.whole && !d.late && !d.with && d.asked[0] === '/api/me' && d.refreshed === 0 && d.ls.iq2 === 'o@example.test';
  d.bad[NEW] = ['late'];
  out["next visit, the same day: this device's copy at once, the new data after"] = await d.start() === before.whole && d.late && d.with && await d.next() === before.whole;
  out['… the new part is asked once for both, the login once for each'] = d.asked.filter(u => u === NEW).length === 1 && d.asked.filter(u => u === '/api/me').length === 2;
  d.site = dir; d.bad[NEW] = ['late'];
  out['a new build the same day: the copy first, then the new build'] = await d.start() === before.whole && d.late && await d.next() === now.whole;
  out["the last minute of the build's day (IST): its copy is today's"] = (d.now = '2026-11-29T18:29:00Z', await d.start() === now.whole) && d.late;
  d.site = dirBefore; d.now = '2026-11-29T18:31:00Z';
  out['a minute later it is yesterday’s: never drawn, the network is waited for'] = await d.start() === before.whole && !d.late && d.refreshed === 0;
  const owner = { email: 'o@example.test' }; d.now = '2026-11-29T10:00:00Z';
  d = device(undefined, dirBefore); d.now = '2026-10-20T08:00:00Z'; d.me = [null, owner];
  out['no answer about the login on a first visit: asked again once the data is there'] = await d.start() === before.whole && d.ls.iq2 === owner.email && d.asked.filter(u => u === '/api/me').length === 2 && !d.late;
  d = device(undefined, dirBefore); d.now = '2026-10-20T08:00:00Z'; d.me = [null, 'silent'];
  out['… it stays silent: what is here is drawn after 3 s all the same'] = await d.start() === before.whole && d.ls.iq2 === '?';
  d = device(undefined, dirBefore); d.now = '2026-10-20T08:00:00Z'; d.bad[before.v[0]] = ['away'];
  out['a start of over 5 minutes: drawn, and the newest days asked again at once'] = await d.start() === before.whole && d.late && (d.site = dir, await d.next()) === now.whole && d.asked.filter(u => u === NEW).length === 2;
  d = device(undefined, dirBefore); d.now = '2026-11-29T10:00:00Z';
  // a login after this one's visit today: its copy is still there when /api/me answers (the new part comes late)
  const then = async me => { d.site = dir; d.me = owner; await d.start(); const had = d.ls.iq2 === owner.email && await d.open('only-if-cached') === now.whole;
    d.site = dirBefore; d.bad[NEW] = ['late']; d.me = me; return had && await d.start() === before.whole && !d.late && d.refreshed === 0; };
  out['another login on this device: the copy is never drawn'] = await then({ email: 'other@example.test' });
  out['no answer about the login: the copy is never drawn'] = await then(null);
  d.site = dir; await d.start(); d.site = dirBefore; d.bad[NEW] = ['late']; d.me = owner;
  out['… and the next visit of that login has no copy either'] = d.ls.iq2 === '?' && await d.open('only-if-cached') === now.whole && await d.start() === before.whole && !d.late;
  d.site = dir; d.bad[NEW] = [404];
  out['no parts in the site: the whole file'] = (d.kept.clear(), await d.start()) === now.whole && !d.late && d.asked.includes('/dashboard.json.gz');
  // ---- every other data file (the GA4 cards' file stood still and nobody asked again; the same file came twice at every open)
  const A = '/ga4.json.gz', text = n => JSON.stringify({ n, pad: 'x'.repeat(400) }), gz = n => zlib.gzipSync(text(n)), fp = n => require('crypto').createHash('sha1').update(text(n)).digest('hex').slice(0, 12), v = n => 'ga4.json.gz?v=' + fp(n);
  const fresh = (bad, store) => { const x = device(store); x.put[A] = gz(1); x.bad[A + '?v=' + fp(1)] = bad || []; return x; }, has = (x, ...k) => JSON.stringify([...x.files.keys()]) === JSON.stringify(k);
  d = fresh();
  out['a file under its fingerprint: downloaded once'] = await d.get(v(1)) === 1 && eq(d.asked, ['/' + v(1)]) && await d.get(v(1)) === 1 && d.asked.length === 0 && has(d, '/' + v(1));
  d.put[A] = gz(2);
  out['… its next version: downloaded once, the older copy goes'] = await d.get(v(2)) === 2 && d.asked.length === 1 && await d.get(v(2)) === 2 && d.asked.length === 0 && has(d, '/' + v(2));
  const other = await d.get(v(3)), n3 = d.asked.length; d.put[A] = gz(3);
  out['… the server still has the older one: kept as what it is, so the right one is asked and shown when it is there'] = other === 2 && n3 === 1 && has(d, '/' + v(2)) && await d.get(v(3)) === 3 && d.asked.length === 1 && has(d, '/' + v(3));
  d.put['/plain.json'] = Buffer.from(text(4));
  out['… a file that is not gzipped, the same'] = await d.get('plain.json?v=' + fp(4)) === 4 && await d.get('plain.json?v=' + fp(4)) === 4 && d.asked.length === 0 && d.files.size === 2;
  d.files.set('/' + v(3), Buffer.from('damaged')); d.files.delete('/plain.json?v=' + fp(4));
  out['… a damaged copy on this device: asked again and replaced'] = await d.get(v(3)) === 3 && d.asked.length === 1 && await d.get(v(3)) === 3 && d.asked.length === 0;
  d = device(); d.put['/m.json'] = Buffer.from(text(1)); const b1 = await d.get('m.json?b=2026-12-13T13%3A49') === 1 && await d.get('m.json?b=2026-12-13T13%3A49') === 1 && d.asked.length === 0; d.put['/m.json'] = Buffer.from(text(2));
  out["a file asked for a build (?b=): once for that build, the next build's is asked"] = b1 && await d.get('m.json?b=2026-12-13T14%3A04') === 2 && d.asked.length === 1 && has(d, '/m.json?b=2026-12-13T14%3A04');
  d = device(); let every = true; for (const u of ['review/days/2026-12-12.json.gz?v=2026-12-12', 'ga4.json.gz', 'ga4.json.gz?v=' + fp(1) + '+' + fp(2), 'ga4.json.gz?v=', 'ga4.json.gz?b=', 'ga4.json?t=1']) { d.put['/' + u.split('?')[0]] = gz(1); for (let i = 0; i < 2; i++) every = every && await d.get(u) === 1 && d.asked.length === 1; }
  out['a day, no version, a joined one: asked every time, never kept'] = every && d.files.size === 0;
  // this device's older copy of a file (owner, 13 Dec 2026: the app put away before the new GA4 file was in showed ⏳ at the next open)
  const own = async (x, u) => { x.asked = []; x.ctx.ask = [u]; const j = await vm.runInContext("fetchGzJson(ask[0],'only-if-cached')", x.ctx).catch(e => e.message); return [typeof j === 'object' ? j.n : j, x.asked.length].join(); };
  d = fresh(); const none = await own(d, v(1)); await d.get(v(1));
  out["an older copy of the file on this device: given until the new one is here, nothing asked"] = none === 'http 504,0' && await own(d, v(2)) === '1,0' && has(d, '/' + v(1));
  out['… not when the very one is here'] = await own(d, v(1)) === 'http 504,0';
  d.put[A] = gz(2); await d.get(v(2));
  out['… the newer one is here: that is the copy from now on'] = await own(d, v(3)) === '2,0' && await own(d, v(2)) === 'http 504,0';
  d.W.location.href = 'https://x.example.test/t/demo/#home';
  out["… never another company's copy of the same name"] = await own(d, v(3)) === 'http 504,0';
  for (const s of ['none', 'broken', 'stuck']) out['… store ' + s + ': none, nothing asked'] = await own(fresh([], s), v(2)) === 'http 504,0';
  d = fresh(['stuck']);
  out['one that stands still is asked again by itself'] = await d.get(v(1)) === 1 && d.asked.length === 2;
  d = fresh(Array(3).fill('stuck')); t = Date.now();
  out['… each time: an error after 12 + 24 + 48 s (then the page says so), never "loading" for ever'] = await d.get(v(1)) === 'AbortError' && d.asked.length === 3 && Math.abs(Date.now() - t - 860) < 200 && d.files.size === 0;
  d = fresh(['cut', 'cut']); t = Date.now();
  out['the line is cut: asked again 2 s later, three times in all'] = await d.get(v(1)) === 1 && d.asked.length === 3 && Date.now() - t > 38;
  d = fresh(Array(3).fill('cut'));
  out['… then an error'] = await d.get(v(1)) === 'network' && d.asked.length === 3;
  d = fresh(['moved']);
  out['the sign-in is over: an error at once, nothing kept'] = await d.get(v(1)) === 'sign-in' && d.asked.length === 1 && d.files.size === 0;
  d = fresh([404]);
  out['a file that is not there: its answer, at once'] = await d.get(v(1)) === 'http 404' && d.asked.length === 1 && d.files.size === 0;
  d = device(); const no = []; for (let i = 0; i < 2; i++) { d.bad['/m.json?b=1'] = [404]; no.push((await d.fetch('m.json?b=1')).status); await tick(20); }
  out['… such an answer is never kept as a file'] = no.join() === '404,404' && d.asked.length === 2 && d.files.size === 0;
  // a slow line that is busy with another download (a few bytes every 8 s, 32 s long): the GA4 file's first byte comes after 30 s
  d = fresh(['turn300']); d.put['/big.json'] = Buffer.from(text(9)); d.bad['/big.json'] = ['slow']; const big = d.fetch('big.json'); const turn = await d.get(v(1));
  out['a slow line busy with another file: this one waits its turn, it is not asked again'] = turn === 1 && d.asked.length === 1 && (await (await big).json()).n === 9;
  d = fresh(['turn300']);
  out['… with nothing else coming it is'] = await d.get(v(1)) === 1 && d.asked.length === 2;
  const slow = x => { x.put['/big.json'] = Buffer.from(text(9)); x.bad['/big.json'] = ['slow']; return x.fetch('big.json'); };
  d = fresh(['stuck', 'turn330']); setTimeout(() => slow(d), 130);
  out['… the same on its second try'] = await d.get(v(1)) === 1 && d.asked.length === 3;   // (its two and the other file's one)
  d = device(); d.bad[NEW] = ['stuck']; slow(d); t = Date.now();
  out["… the dashboard's own parts never wait for other files: asked again after 12 s all the same"] = await d.open() === now.whole && Date.now() - t < 300 && d.asked.filter(u => u === NEW).length === 2;
  for (const s of ['none', 'broken', 'stuck']) { d = fresh([], s); out['store ' + s + ': such a file from the network each time'] = await d.get(v(1)) === 1 && await d.get(v(1)) === 1 && d.asked.length === 1; }
  d = fresh(); d.W.location.href = 'https://x.example.test/t/demo/#home'; d.put['/t/demo/ga4.json.gz'] = gz(1); d.bad['/t/demo/' + v(1)] = ['cut']; const was = d.get(v(1)); await tick(5); d.W.location.href = 'https://x.example.test/t/second/';
  out["a switch to another company between two tries: still the first one's file"] = await was === 1 && eq(d.asked, ['/t/demo/' + v(1), '/t/demo/' + v(1)]) && has(d, '/t/demo/' + v(1));
  d = device(); for (let i = 0; i < 104; i++) { d.put['/f' + i + '.json.gz'] = gz(i); await d.get('f' + i + '.json.gz?v=' + fp(i)); }
  out['the 100 newest files stay'] = d.files.size === 100 && !d.files.has('/f3.json.gz?v=' + fp(3)) && d.files.has('/f4.json.gz?v=' + fp(4)) && d.files.has('/f103.json.gz?v=' + fp(103));
  const raw = []; d = device(); vm.runInContext('oF=async(...a)=>{ raw.push(a); return new Response("{}"); }', Object.assign(d.ctx, { raw })); const rest = [['/api/me', { cache: 'no-store' }], ['dashboard.json.gz', { method: 'HEAD' }], ['save.json', { method: 'POST', body: '1' }], ['https://other.example.test/a.json', undefined]];
  for (const a of rest) await d.fetch(...a);
  out['anything else goes out exactly as it was asked'] = raw.length === 4 && raw.every((a, i) => a[0] === rest[i][0] && a[1] === rest[i][1]);
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
