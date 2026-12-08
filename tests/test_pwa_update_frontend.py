"""📱 The home-screen app takes a newer page by itself (owner, 8 Dec 2026: "iphone me add to home screen kiya he to app icon new
update automatic ho jana chaihye"): the page shell's PV block, run in node against stubs — the first answer is the page's own;
coming back with a different ETag reloads, also after a company switch (every address serves the same page file: one tag); never
while a text field is in focus or a shown textarea holds unsaved text; a browser tab, a failed / tagless / redirected answer and a
second look within 60 s do nothing."""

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
const S = { app: true, tag: 'A', ok: true, path: '/', now: 1e6, heads: 0, reloads: 0, ls: {} };
const W = { navigator: { standalone: S.app }, matchMedia: () => ({ matches: false }),
            location: { get pathname() { return S.path; }, reload() { S.reloads++; } } };
const D = { visibilityState: 'visible', activeElement: null, querySelectorAll: q => (q === 'textarea' ? S.tas : []) };
S.tas = [];
const oF = (p, o) => { S.heads++; S.last = [p, o.method, o.redirect];
  return Promise.resolve({ ok: S.ok, headers: { get: k => (k === 'etag' ? S.tag : null) } }); };
const oAdd = function (type, fn) { S.ls[type] = fn; };
const ctx = { W, D, oF, oAdd, Date: { now: () => S.now }, out: null };
vm.createContext(ctx);
const run = async () => {
  vm.runInContext(code + '\nout = pvCheck;', ctx);
  const tick = () => new Promise(r => setImmediate(r));
  const show = async (dt) => { S.now += dt; S.ls.visibilitychange(); await tick(); await tick(); };
  const R = {};
  await tick(); await tick();
  R.start = { heads: S.heads, reloads: S.reloads, last: S.last };
  await show(30000); R.soon = { heads: S.heads, reloads: S.reloads };
  await show(40000); R.same = { heads: S.heads, reloads: S.reloads };
  S.path = '/t/1/'; S.tag = 'B'; D.activeElement = { tagName: 'INPUT', type: 'text' };
  await show(61000); R.typing = { heads: S.heads, reloads: S.reloads, path: S.last[0] };
  D.activeElement = null; S.tas = [{ value: 'x', defaultValue: '', offsetParent: {} }];
  await show(61000); R.draft = { heads: S.heads, reloads: S.reloads };
  S.tas = [{ value: 'x', defaultValue: '', offsetParent: null }]; D.activeElement = { tagName: 'INPUT', type: 'checkbox' };
  await show(61000); R.switched = { heads: S.heads, reloads: S.reloads };
  S.ok = false; S.tag = 'D'; await show(61000); R.failed = { heads: S.heads, reloads: S.reloads };
  S.ok = true; S.tag = null; await show(61000); R.tagless = { heads: S.heads, reloads: S.reloads };
  S.tag = 'E'; S.now += 61000; S.ls.pageshow({ persisted: false }); await tick(); await tick();
  R.pageshow_fresh = { heads: S.heads, reloads: S.reloads };
  S.ls.pageshow({ persisted: true }); await tick(); await tick(); R.pageshow_back = { heads: S.heads, reloads: S.reloads };
  W.navigator.standalone = false; S.tag = 'F'; await show(61000); R.tab = { heads: S.heads, reloads: S.reloads };
  console.log(JSON.stringify(R));
};
run().catch(e => { console.error(e); process.exit(1); });
"""


def _block():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        page = f.read()
    m = re.search(r"\nconst PV=\{tag:null,at:0\};\n.*?\npvCheck\(\);\n(?=run\(\);\n\}\)\(\);\n</script>)", page, re.S)
    assert m, "the shell's PV block (just before run();) is missing"
    return m.group(0)


@needs_node
def test_home_screen_app_takes_a_newer_page():
    out = subprocess.run([NODE, "-e", HARNESS, _block()], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    R = json.loads(out.stdout)
    assert R["start"] == {"heads": 1, "reloads": 0, "last": ["/", "HEAD", "manual"]}   # the page's own tag, no reload
    assert R["soon"] == {"heads": 1, "reloads": 0}            # back within 60 s: no second look
    assert R["same"] == {"heads": 2, "reloads": 0}            # the same page on the server: nothing
    assert R["typing"] == {"heads": 3, "reloads": 0, "path": "/t/1/"}   # newer page, but a text field in focus: waits
    assert R["draft"] == {"heads": 4, "reloads": 0}           # a shown textarea with unsaved text: waits
    assert R["switched"] == {"heads": 5, "reloads": 1}        # after a company switch, nothing typed: loaded (one tag)
    assert R["failed"] == {"heads": 6, "reloads": 1}          # no answer (sign-in redirect / error): nothing
    assert R["tagless"] == {"heads": 7, "reloads": 1}         # an answer without an ETag: nothing
    assert R["pageshow_fresh"] == {"heads": 7, "reloads": 1}  # a first show is not a coming back
    assert R["pageshow_back"] == {"heads": 8, "reloads": 2}   # back from the page cache with a newer page: loaded
    assert R["tab"] == {"heads": 8, "reloads": 2}             # a browser tab: never looked, never reloaded


def test_the_check_runs_from_the_shell_with_its_own_fetch_and_listeners():
    b = _block()
    assert "oF.call(W,W.location.pathname,{method:'HEAD'" in b and "oAdd.call(D,'visibilitychange'" in b and "oAdd.call(W,'pageshow'" in b
    assert "redirect:'manual'" in b and "cache:'no-store'" in b
