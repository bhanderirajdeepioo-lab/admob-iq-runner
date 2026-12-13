"""📱 The home-screen app takes a newer page by itself (owner, 8 Dec 2026: "iphone me add to home screen kiya he to app icon new
update automatic ho jana chaihye") and starts from the page kept on the phone (12 Dec 2026: "clear karke reopen karte to white blank
screen bhi bahot lambi ati he"): the page shell's PV block, run in node against stubs. The first answer is the page's own; coming back
with a different tag reloads, also after a company switch (every address serves the same page file: one tag); never while a text field
is in focus or a shown textarea holds unsaved text; a browser tab, a failed / tagless / redirected answer and a second look within
60 s do nothing. On the owner's host the newest page is kept on the phone first, and the reload starts from it (review_worker/src/sw.js).
Its own download is watched like the data files' (13 Dec 2026: 80 minutes after a repair was live his phone still ran the page before it):
one that stands still or is cut is asked again, and two looks share one download."""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

HARNESS = r"""
const vm = require('vm');
const code = process.argv[1];
const tick = async () => { for (let i = 0; i < 12; i++) await new Promise(r => setImmediate(r)); };
// one installed app: `own` = the owner's host (it has /sw.js), `kept` = the tag of the page on the phone, `from` = this page came from there
function phone({ own = false, kept = null, from = null, app = true, boot = 0, bad = {} } = {}) {
  const S = { app, tag: 'A', etag: undefined, ok: true, path: '/', now: 1e6, heads: 0, gets: 0, reloads: 0, ls: {}, tas: [], page: t => PAGE(t), waits: [], bad, still: 0, caches: [] };
  S.store = kept == null ? null : new Response('old', { headers: { 'X-Page': kept } });
  const W = { navigator: { standalone: S.app, serviceWorker: { register: async u => { if (u !== '/sw.js' || !own) throw new TypeError('no script'); } } }, matchMedia: () => ({ matches: false }), __iqPage: from || undefined,
              caches: { open: async () => { if (S.full) throw new Error('QuotaExceededError'); return { match: async () => S.store && S.store.clone(), put: async (u, r) => { S.store = r; } }; }, delete: async n => { if (n === 'iq-page') S.store = null; } },
              location: { get pathname() { return S.path; }, reload() { S.reloads++; } } };
  const D = { visibilityState: 'visible', activeElement: null, querySelectorAll: q => (q === 'textarea' ? S.tas : []), getElementById: id => (id === 'bootload' && boot-- > 0 ? {} : null) };
  // the network (bad: {HEAD|GET: [what goes wrong on each try: 'stuck' = no byte more, 'half' = the line is cut in the middle, 'hold' = later]})
  const oF = async (p, o) => { const m = o.method || 'GET', w = (S.bad[m] || []).shift(); S.caches.push(o.cache); if (m === 'HEAD') { S.heads++; S.last = [p, m, o.redirect]; } else { S.gets++; if (S.cut) throw new TypeError('network'); }
    const h = {}, tag = S.etag === undefined ? S.tag : S.etag, t = S.tag; if (tag) h.ETag = tag; if (t && !S.nox) h['X-Page'] = t; const i = { status: S.ok ? 200 : 503, headers: h };
    const ends = no => { S.still++; o.signal.addEventListener('abort', () => { S.still--; no(new DOMException('', 'AbortError')); }); };
    if (m === 'HEAD') { if (w === 'stuck') await new Promise((ok, no) => ends(no)); return new Response(S.nox ? new ReadableStream({ start(c) { c.close(); } }) : null, i); }   // (nox: the ETag alone, with an empty body)
    if (w === 'hold') await new Promise(ok => { S.go = ok; }); const b = Buffer.from(S.page(t));
    return new Response(new ReadableStream({ start(c) { if (!w || w === 'hold') { c.enqueue(b); return c.close(); } c.enqueue(b.subarray(0, 40)); if (w === 'stuck') ends(e => c.error(e)); else c.error(new TypeError('network')); } }), i); };
  // the shell's timers: at once, and its clock moves on by them; the watch (12 s and more) only while something stands still
  const timer = (f, ms, a) => { const T = {}, go = () => { if (ms > 2000 && !S.still) { T.h = setImmediate(go); return; } if (ms >= 2000) S.now += ms; f(...a); }; T.h = setImmediate(go); if (ms === 2000) S.waits.push(ms); return T; };
  const oAdd = (type, fn) => { S.ls[type] = fn; };
  const ctx = { W, D, oF, oAdd: { call: (t, type, fn) => oAdd(type, fn) }, oTX: { call: r => r.text() }, oST: { call: (w, f, ms, ...a) => timer(f, ms, a) }, oCT: { call: (w, T) => { if (T) clearImmediate(T.h); } }, Response, Blob, AbortController, Date: { now: () => S.now } };
  vm.createContext(ctx);
  vm.runInContext(code, ctx);
  S.show = async (dt = 61000) => { S.now += dt; S.ls.visibilitychange(); await tick(); };
  S.at = () => ({ heads: S.heads, reloads: S.reloads }); S.D = D; S.W = W; S.ctx = ctx;
  S.copy = async () => (S.store ? [S.store.headers.get('x-page'), await S.store.clone().text()] : null);
  return S;
}
const PAGE = t => '<!doctype html><html><head><title>' + t + '</title></head><body><script id="iqshell"></script></body></html>\n';
const run = async () => {
  const R = {};
  // ---- as on a partner's host (no /sw.js there): nothing is kept, the server's page is looked at
  let S = phone(); await tick();
  R.start = { ...S.at(), last: S.last };
  await S.show(30000); R.soon = S.at();
  await S.show(40000); R.same = S.at();
  S.path = '/t/1/'; S.tag = 'B'; S.D.activeElement = { tagName: 'INPUT', type: 'text' };
  await S.show(); R.typing = { ...S.at(), path: S.last[0] };
  S.D.activeElement = null; S.tas = [{ value: 'x', defaultValue: '', offsetParent: {} }];
  await S.show(); R.draft = S.at();
  S.tas = [{ value: 'x', defaultValue: '', offsetParent: null }]; S.D.activeElement = { tagName: 'INPUT', type: 'checkbox' };
  await S.show(); R.switched = S.at();
  S.ok = false; S.tag = 'D'; await S.show(); R.failed = S.at();
  S.ok = true; S.tag = null; await S.show(); R.tagless = S.at();
  S.tag = 'E'; S.now += 61000; S.ls.pageshow({ persisted: false }); await tick();
  R.pageshow_fresh = S.at();
  S.ls.pageshow({ persisted: true }); await tick(); R.pageshow_back = S.at();
  S.W.navigator.standalone = false; S.tag = 'F'; await S.show(); R.tab = S.at();
  R.partner_keeps = [S.gets, await S.copy()];
  S = phone(); S.nox = true; await S.show(); S.tag = 'B'; await S.show(); R.etag_alone = S.at();
  // ---- the owner's host: the page from the server is kept on the phone, once
  S = phone({ own: true }); await tick();
  R.kept = [S.gets, S.reloads, await S.copy()]; R.kept_headers = Object.fromEntries(S.store.headers);
  await S.show(); R.kept_once = [S.gets, S.reloads];
  S.etag = null; S.tag = 'B'; await S.show(); R.newer = [S.gets, S.reloads, (await S.copy())[0]];   // (Cloudflare takes the ETag off the page)
  // ---- a page from the phone: the same on the server = nothing; newer = on the phone first, then one reload; not on the phone = no reload
  S = phone({ own: true, kept: 'A', from: 'A' }); await tick(); R.phone_same = [S.gets, S.reloads];
  S = phone({ own: true, kept: 'OLD', from: 'OLD', app: false }); await tick(); R.browser_tab = [S.reloads, (await S.copy())[0]];   // (a browser tab that started from the copy)
  S = phone({ own: true, kept: 'A', from: 'A' }); await tick(); S.tag = null; await S.show(); R.taken_back = [S.reloads, await S.copy()];   // (the Worker before /sw.js and X-Page)
  S = phone({ own: true, kept: 'A', from: 'A' }); await tick(); S.tag = null; S.ok = false; await S.show(); R.server_down = [S.reloads, (await S.copy())[0]];
  S = phone({ own: true, kept: 'OLD', from: 'OLD' }); await tick(); R.phone_old = [S.gets, S.reloads, (await S.copy())[0]];
  for (const [k, f] of [['cut', s => { s.cut = true; }], ['login', s => { s.page = () => '<html><body>Sign in</body></html>'; }], ['half', s => { s.page = t => PAGE(t).slice(0, -12); }], ['full', s => { s.full = true; }]]) {
    S = phone({ own: true, kept: 'OLD', from: 'OLD' }); f(S); await tick(); const a = [S.reloads, S.full ? 'OLD' : (await S.copy())[0]];
    S.cut = S.full = false; S.page = PAGE; await S.show(); R['phone_' + k] = [...a, S.reloads, (await S.copy())[0]]; }
  S = phone({ own: true, kept: 'OLD', from: 'OLD' }); S.D.activeElement = { tagName: 'TEXTAREA' }; await tick(); const held = [S.reloads, (await S.copy())[0]];
  S.D.activeElement = null; await S.show(); R.phone_typing = [...held, S.reloads, S.gets];
  // ---- the page's own download is watched: asked again when it stands still (the small look before it too) or is cut
  for (const [k, bad] of [['stuck', { GET: ['stuck'] }], ['stuck_twice', { GET: ['stuck', 'stuck'] }], ['stuck_always', { GET: ['stuck', 'stuck', 'stuck'] }], ['cut_twice', { GET: ['half', 'half'] }], ['cut_always', { GET: ['half', 'half', 'half'] }], ['head_stuck', { HEAD: ['stuck'] }]]) {
    S = phone({ own: true, kept: 'OLD', from: 'OLD', bad }); const t = 1e6; await tick(); await tick(); await tick(); R['watch_' + k] = [S.heads, S.gets, S.reloads, (await S.copy())[0], (S.now - t) / 1000]; R.caches = [...new Set([...(R.caches || []), ...S.caches])]; }
  // ---- a second look while the page is still on its way (the app put away and opened again): one download for both; the next newer page is a new one
  S = phone({ own: true, kept: 'OLD', from: 'OLD', bad: { GET: ['hold'] } }); await tick(); const way = [S.heads, S.gets, S.reloads]; await S.show(); way.push(S.heads, S.gets, S.reloads);
  S.go(); await tick(); R.two_looks = [...way, S.gets, S.reloads > 0, (await S.copy())[0]]; S.tag = 'C'; await S.show(); R.two_looks.push(S.gets, (await S.copy())[0]);
  // ---- the data first: the page's download waits for a dashboard part on its way, a part asked for during it does not wait for the page
  S = phone({ own: true, kept: 'OLD', from: 'OLD', boot: 1, bad: { GET: ['hold'] } }); const part = f => vm.runInContext('turn', S.ctx)(f); let done; part(() => new Promise(ok => { done = ok; }));
  await tick(); R.data_first = [S.heads, S.gets]; done(); await tick(); R.data_first.push(S.gets); let ran = 0; part(async () => { ran++; }); await tick(); R.data_first.push(ran, S.reloads);
  S.go(); await tick(); R.data_first.push(S.gets, S.reloads, (await S.copy())[0]);
  // ---- the first look waits for the first screen (30 s at most): the data has the line first
  S = phone({ own: true, boot: 3 }); R.waits = [S.heads]; await tick(); R.waits.push(S.heads, S.waits);
  S = phone({ own: true, boot: 99 }); await new Promise(r => setTimeout(r, 50)); await tick(); R.waits.push(S.heads, S.waits.length);
  console.log(JSON.stringify(R));
};
run().catch(e => { console.error(e); process.exit(1); });
"""


def _page():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        return f.read()


def _pull():
    """The shell's own watched download (pull + pull3) and the queue of the dashboard's parts (turn), as they are in the page."""
    m = re.search(r"\nlet BYTE=0;.*?\nasync function pull3\([^\n]*\n.*?\nconst turn=[^\n]*\n", _page(), re.S)
    assert m, "the shell's pull / pull3 / turn are missing"
    return m.group(0)


def _block():
    page = _page()
    m = re.search(r"\nconst PV=\{tag:null,at:0\};\n.*?\n\(function first\(n\)\{[^\n]*\n(?=run\(\); W\.__iqUp=1;\n\}\)\(\);\n</script>)", page, re.S)
    assert m, "the shell's PV block (just before run();) is missing"
    return m.group(0)


@pytest.fixture(scope="module")
def R():
    if NODE is None:
        pytest.skip("node is not installed")
    out = subprocess.run([NODE, "-e", HARNESS, _pull() + _block()], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_home_screen_app_takes_a_newer_page(R):
    assert R["start"] == {"heads": 1, "reloads": 0, "last": ["/", "HEAD", "manual"]}   # the page's own tag, no reload
    assert R["soon"] == {"heads": 1, "reloads": 0}            # back within 60 s: no second look
    assert R["same"] == {"heads": 2, "reloads": 0}            # the same page on the server: nothing
    assert R["typing"] == {"heads": 3, "reloads": 0, "path": "/t/1/"}   # newer page, but a text field in focus: waits
    assert R["draft"] == {"heads": 4, "reloads": 0}           # a shown textarea with unsaved text: waits
    assert R["switched"] == {"heads": 5, "reloads": 1}        # after a company switch, nothing typed: loaded (one tag)
    assert R["failed"] == {"heads": 6, "reloads": 1}          # no answer (sign-in redirect / error): nothing
    assert R["tagless"] == {"heads": 7, "reloads": 1}         # an answer without a tag: nothing
    assert R["pageshow_fresh"] == {"heads": 7, "reloads": 1}  # a first show is not a coming back
    assert R["pageshow_back"] == {"heads": 8, "reloads": 2}   # back from the page cache with a newer page: loaded
    assert R["tab"] == {"heads": 8, "reloads": 2}             # a browser tab: never looked, never reloaded
    assert R["etag_alone"] == {"heads": 3, "reloads": 1}      # a server that says the ETag alone
    assert R["partner_keeps"] == [0, None]                    # no /sw.js on this host: no page is downloaded for the phone


def test_the_page_is_kept_on_the_phone_and_a_newer_one_is_there_before_the_reload(R):
    gets, reloads, (tag, page) = R["kept"]
    assert (gets, reloads, tag) == (1, 0, "A")
    # the copy says its own tag first of all, and takes itself off when it has not started in 20 s (a broken page must not stay)
    head = re.match(r'<!doctype html><html><head><script>(.*?)</script><title>A</title>', page)
    assert head and head.group(1).startswith('window.__iqPage="A";setTimeout(') and "!window.__iqUp" in head.group(1) and head.group(1).endswith(",20000)")
    assert R["kept_headers"] == {"content-type": "text/html; charset=utf-8", "x-page": "A", "referrer-policy": "no-referrer",
                                 "content-security-policy": "frame-ancestors 'none'"}      # as the server sends it
    assert R["kept_once"] == [1, 0]                           # the same page again: not downloaded again
    assert R["newer"] == [2, 1, "B"]                          # on the phone first, then one reload (our own tag: no ETag there)
    assert R["browser_tab"] == [1, "A"]                       # a browser tab that started from the phone's copy moves on as well
    assert R["taken_back"] == [0, None] and R["server_down"] == [0, "A"]   # a server without the tag: the copy goes (the next start is its page); one that is down: it stays
    assert R["phone_same"] == [0, 0] and R["phone_old"] == [1, 1, "A"]


@pytest.mark.parametrize("why", ["cut", "login", "half", "full"])
def test_a_page_from_the_phone_never_reloads_in_a_loop(R, why):
    """The newer page could not be kept (the line dropped, a sign-in page, half a page, no room): the reload would bring the same old
    copy again, so there is none; the copy on the phone stays, and the next look brings the newer one."""
    assert R["phone_" + why] == [0, "OLD", 1, "A"]


@pytest.mark.parametrize("why, heads, gets, reloads, tag, secs", [
    ("stuck", 1, 2, 1, "A", 12), ("stuck_twice", 1, 3, 1, "A", 36), ("stuck_always", 1, 3, 0, "OLD", 84),   # 12 + 24 + 48 s, then the next look
    ("cut_twice", 1, 3, 1, "A", 4), ("cut_always", 1, 3, 0, "OLD", 4), ("head_stuck", 2, 1, 1, "A", 12)])
def test_the_pages_own_download_is_asked_again(R, why, heads, gets, reloads, tag, secs):
    assert R["watch_" + why] == [heads, gets, reloads, tag, secs] and R["caches"] == ["no-store"]


def test_two_looks_at_once_are_one_download(R):
    #                           look 1     look 2     the page is in · the next newer page
    assert R["two_looks"] == [1, 1, 0] + [2, 1, 0] + [1, True, "A"] + [2, "C"]


def test_the_dashboards_parts_come_before_the_page(R):
    #                            the part is on its way   it is in   a later part, no reload yet   the page is in
    assert R["data_first"] == [1, 0] + [1] + [1, 0] + [1, 1, "A"]


def test_the_newer_page_waits_for_the_typing_hand_but_is_on_the_phone_already(R):
    assert R["phone_typing"] == [0, "A", 1, 1]


def test_the_first_look_waits_for_the_first_screen(R):
    assert R["waits"] == [0, 1, [2000] * 3, 1, 15]


@needs_node
def test_a_copy_that_does_not_start_takes_itself_off():
    """The script the copy carries, run for real: the shell did not start → the copy goes, then one reload (the server's page)."""
    code = re.search(r"const own='(window\.__iqPage=)'\+JSON\.stringify\(g\)\+'(;setTimeout.*?20000\))';", _block())
    js = ("const run=async up=>{ const log=[]; const window={__iqUp:up}, caches={delete:async n=>{log.push(n)}}, location={reload(){log.push('reload')}}, "
          "setTimeout=(f,ms)=>{log.push(ms); f();}; %s\"A\"%s; await new Promise(r=>setImmediate(r)); return [window.__iqPage,...log]; };"
          "(async()=>console.log(JSON.stringify([await run(undefined),await run(1)])))()") % code.groups()
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [["A", 20000, "iq-page", "reload"], ["A", 20000]]


def test_the_check_runs_from_the_shell_with_its_own_fetch_and_listeners():
    b = _block()
    assert "pull3(W.location.pathname,'no-store','HEAD')" in b and "LAST.then(()=>pull3('/','no-store'))" in b and "oAdd.call(D,'visibilitychange'" in b and "oAdd.call(W,'pageshow'" in b
    assert "fetch(" not in b and "oF.call(W,u,{method,cache," in _pull() and _pull().count("oF.call(") == 1
