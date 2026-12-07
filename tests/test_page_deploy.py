"""TODO #4 page-only deploy: .github/workflows/page.yml and refresh.yml's page_sha.txt keep.

A push that changes only the page (frontend/index.html + its PWA files) or the Worker (review_worker/src) goes live in
minutes instead of after the data build — never a page whose data the live builds did not write, never an older page
back over a newer one. Static checks on the parsed workflows plus tests/test_partner_workflow.py's shell harness running
the REAL `run:` texts (bash -e) against a local bare repo, with a curl that answers GitHub's API from a table.
Synthetic values only: fake commits 111…/222…, tenant beta, fake tokens."""
import base64
import json
import os
import re
import shutil
import sys

import pytest

from tests.test_partner_workflow import GIT_SHIM, PARTNER, REFRESH, ROOT, WRANGLER, Sh, files_under, load, run_of, step

PAGE = ROOT / ".github" / "workflows" / "page.yml"
CODE = ("index.html", "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png")
HEAD, LIVE, PART, LATER, OLDER, BUSY = "1" * 40, "2" * 40, "3" * 40, "4" * 40, "5" * 40, "6" * 40
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="the Worker checks run node")

GH_CURL = r'''#!%s
import json, os, sys
a = sys.argv[1:]
with open(os.environ["SHIM_LOG"], "a") as f:
    f.write(json.dumps(a) + "\n")
url = next((x for x in a if x.startswith("https://")), "")
for k, v in json.loads(os.environ.get("SHIM_GH", "{}")).items():
    if k in url:
        if v is None:
            sys.exit(22)
        sys.stdout.write(v if isinstance(v, str) else json.dumps(v))
        sys.exit(0)
sys.exit(22)
'''

# every line page.yml may print (the public log): fixed text, counts and the masked auth only
LOG_OK = re.compile(r"page-only since the live data's code: (yes|no \([a-z0-9 .:,']+\))"
                    r"|pushed on attempt [1-5]|push attempt [1-5] rejected — retrying on latest main"
                    r"|nothing to commit: the private repo has this page \+ Worker already"
                    r"|a page from later code is in the private repo already: nothing to do"
                    r"|site files: \d+ \(Cloudflare Workers Paid: 100,000\)|deployed on attempt [1-3]"
                    r"|deploy attempt [1-3] failed \(exit \d+\)|workers\.dev / preview URLs: (closed|open|unknown)"
                    r"|the private repo moved during the deploy: deploying its newest tree"
                    r"|::(warning|error)::[A-Za-z0-9_ ():/,.'+—-]+|::add-mask::[A-Za-z0-9+/=]+")


class PSh(Sh):
    """The partner harness with GitHub's API answered from SHIM_GH ({url part: JSON | None = a failed call})."""

    def __init__(self, tmp):
        super().__init__(tmp)
        (self.tmp / "shim" / "curl").write_text(GH_CURL % sys.executable)

    def env(self, **kw):
        e = super().env()
        e.update({"GITHUB_SHA": HEAD, "GITHUB_REPOSITORY": "o/runner", "GH_TOKEN": "gh-tok", "GITHUB_EVENT_NAME": "push"})
        if NODE:
            e["PATH"] += os.pathsep + os.path.dirname(NODE)
        e.update(kw)
        return e

    def go(self, text, gh=None, **env):
        self.out.write_text("")
        r = self.run(text, SHIM_GH=json.dumps(gh or {}), **env)
        bad = [x for x in r.stdout.splitlines() if not LOG_OK.fullmatch(x)]
        assert not bad and r.stderr == "", (bad, r.stdout, r.stderr)
        return r


def page_run(prefix):
    return run_of(load(PAGE), "page", prefix)


def runs(sha, *newer):
    """GitHub's run list, newest first: `newer` = (commit, status, conclusion) runs after the newest good one, then it."""
    rs = [{"head_sha": h, "status": s, "conclusion": c} for h, s, c in newer]
    return {"workflow_runs": rs + ([{"head_sha": sha, "status": "completed", "conclusion": "success"}] if sha else [])}


def ahead(*names):
    return {"status": "ahead", "files": [{"filename": n} for n in names]}


def api(root=LIVE, part=PART, root_cmp=None, part_cmp=None, root_runs=None, part_runs=None):
    t = {"/actions/workflows/refresh.yml/runs?": root_runs or runs(root),
         "/actions/workflows/partner.yml/runs?": part_runs or runs(part)}
    t["/compare/%s...%s" % (part, HEAD)] = part_cmp
    t["/compare/%s...%s" % (root, HEAD)] = root_cmp       # equal shas share one answer: root's
    return t


def decide(sh, gh):
    r = sh.go(page_run("Page-only"), gh)
    assert r.returncode == 0 and len(r.stdout.splitlines()) == 1, r.stdout
    return sh.outputs().strip(), r.stdout.strip()


# ── which push is page-only ─────────────────────────────────────────────────────────────────────────────────────────

PAGE_ONLY = ["frontend/index.html", "frontend/icon-192.png", "frontend/manifest.webmanifest", "review_worker/src/index.js",
             "review_worker/src/tenant.js", "review_worker/test/api.test.js", "review_worker/README.md",
             "review_worker/src/sections.json.md", "tests/test_x.py", "qa/run.py", "README.md", "docs/notes.md",
             "frontend/dashboard_live_demo.html"]
# the section registry is build input too (admob_iq/sections.py reads sections.json; sections.js is generated from it)
NOT_PAGE = ["review_worker/src/sections.json", "review_worker/src/sections.js",
            "admob_iq/build_static.py", "admob_iq/engine/x.py", "config/sections.json", ".github/workflows/refresh.yml",
            ".github/workflows/page.yml", "frontend/app.js", "frontend/index.html.bak", "requirements.txt",
            "cron-worker/worker.js", "data/x.json", ".gitignore", "tests"]


@pytest.mark.check("C-PD1")
def test_only_page_worker_test_or_doc_changes_since_both_live_builds_go(tmp_path):
    sh = PSh(tmp_path)
    assert decide(sh, api(root_cmp=ahead(*PAGE_ONLY), part_cmp=ahead(*PAGE_ONLY))) == \
        ("page=1", "page-only since the live data's code: yes")
    assert decide(sh, api(root_cmp=ahead(), part_cmp=ahead()))[0] == "page=1"          # an empty commit: harmless
    for bad in NOT_PAGE:
        out, line = decide(sh, api(root_cmp=ahead("frontend/index.html", bad), part_cmp=ahead("frontend/index.html")))
        assert out == "page=0" and "refresh.yml publishes it" in line, bad
    # a rename counts both names: a file moved out of the build code is a build change
    moved = {"status": "ahead", "files": [{"filename": "frontend/index.html", "previous_filename": "admob_iq/x.py"}]}
    assert decide(sh, api(root_cmp=moved, part_cmp=ahead()))[0] == "page=0"
    # GitHub lists at most 300 files: 300 may be cut short, so it is never page-only
    assert decide(sh, api(root_cmp=ahead(*["tests/t%d.py" % i for i in range(299)]), part_cmp=ahead()))[0] == "page=1"
    assert decide(sh, api(root_cmp=ahead(*["tests/t%d.py" % i for i in range(300)]), part_cmp=ahead()))[0] == "page=0"


@pytest.mark.check("C-PD1")
def test_a_commit_the_root_build_already_has_or_a_rewritten_history_is_left_to_refresh(tmp_path):
    sh = PSh(tmp_path)
    for st, why in (("identical", "already published"), ("behind", "already published"), ("diverged", "publishes it")):
        out, line = decide(sh, api(root_cmp={"status": st, "files": []}, part_cmp=ahead("frontend/index.html")))
        assert out == "page=0" and why in line, st


@pytest.mark.check("C-PD2")
def test_partner_trees_built_on_older_non_page_code_hold_the_page_back(tmp_path):
    sh = PSh(tmp_path)
    page = ahead("frontend/index.html")
    assert decide(sh, api(root_cmp=page, part_cmp=ahead("admob_iq/be_build.py")))[0] == "page=0"
    assert decide(sh, api(root_cmp=page, part_cmp=ahead("frontend/index.html")))[0] == "page=1"
    for st in ("identical", "behind"):                     # partner builds on this code or later: nothing older to read
        assert decide(sh, api(root_cmp=page, part_cmp={"status": st}))[0] == "page=1", st
    assert decide(sh, api(root_cmp=page, part_cmp={"status": "diverged"}))[0] == "page=0"
    assert decide(sh, api(part="", root_cmp=page))[0] == "page=1"                  # no partner run ever: no tree
    assert decide(sh, api(part=LIVE, root_cmp=page))[0] == "page=1"                # same code for both


@pytest.mark.check("C-PD1", "C-PD2")
def test_anything_unknown_means_no(tmp_path):
    sh = PSh(tmp_path)
    page = ahead("frontend/index.html")
    cases = [dict(api(root_cmp=page, part_cmp=page), **{"/actions/workflows/refresh.yml/runs?": None}),
             dict(api(root_cmp=page, part_cmp=page), **{"/actions/workflows/partner.yml/runs?": None}),
             dict(api(root_cmp=page, part_cmp=page), **{"/actions/workflows/refresh.yml/runs?": "not json"}),
             dict(api(root_cmp=page, part_cmp=page), **{"/actions/workflows/refresh.yml/runs?": {"x": 1}}),
             api(root="", root_cmp=page, part_cmp=page),                              # no good refresh run at all
             api(root="zz" * 20, root_cmp=page, part_cmp=page),                       # not a commit id
             api(part="Z" * 40, root_cmp=page, part_cmp=page),
             api(root_cmp=None, part_cmp=page),                                       # the comparison fails
             api(root_cmp=page, part_cmp=None),
             api(root_cmp={"status": "ahead"}, part_cmp=page),                        # no file list
             api(root_cmp={"status": "ahead", "files": [{"x": 1}]}, part_cmp=page),
             api(root_cmp=page, part_cmp=page, root_runs={"workflow_runs": ["x"]}),  # a run that is not a run
             api(root_cmp=page, part_cmp=page, root_runs=runs(LIVE, ("zz" * 20, "in_progress", None)))]
    for i, gh in enumerate(cases):
        assert decide(sh, gh)[0] == "page=0", i
    calls = [json.loads(x) for x in sh.log.read_text().splitlines()]
    assert calls and all("Authorization: Bearer gh-tok" in c for c in calls)      # the job's own read-only token
    urls = [u for c in calls for u in c if "/runs?" in u]
    assert urls and all(u.endswith("/runs?branch=main&per_page=50") for u in urls)
    assert all("--retry" in c for c in calls)                                     # a passing network blip is no "no"


@pytest.mark.check("C-PD1", "C-PD2")
def test_a_build_on_other_code_still_running_or_ended_badly_holds_the_page_back(tmp_path):
    """The revert case: HEAD undoes a build change whose run is still going, or failed after its push: that run's data
    is (or soon will be) live, so the page waits for refresh.yml. A run on the same page-only code or later code is fine."""
    sh = PSh(tmp_path)
    page, other = ahead("frontend/index.html"), ahead("admob_iq/x.py", "frontend/index.html")
    for wf, good in (("root", LIVE), ("part", PART)):
        for status, concl in (("in_progress", None), ("queued", None), ("waiting", None), ("completed", "failure"),
                              ("completed", "cancelled")):
            gh = api(root_cmp=page, part_cmp=page, **{wf + "_runs": runs(good, (BUSY, status, concl))})
            for busy_cmp, want in ((other, "page=0"), (None, "page=0"), (page, "page=1"), ({"status": "behind"}, "page=1")):
                gh["/compare/%s...%s" % (BUSY, HEAD)] = busy_cmp
                out, line = decide(sh, gh)
                assert out == want and (want == "page=1" or "a build on other code" in line), (wf, status, busy_cmp)
    # a finished run OLDER than the newest good one wrote nothing that is live: ignored; an older one still going is not
    older = runs(LIVE)
    older["workflow_runs"].append({"head_sha": BUSY, "status": "completed", "conclusion": "failure"})
    gh = dict(api(root_cmp=page, part_cmp=page, root_runs=older), **{"/compare/%s...%s" % (BUSY, HEAD): other})
    assert decide(sh, gh)[0] == "page=1"
    older["workflow_runs"][-1].update(status="in_progress", conclusion=None)
    assert decide(sh, dict(gh, **{"/actions/workflows/refresh.yml/runs?": older}))[0] == "page=0"
    # no good run in a whole page of runs: unknown; fewer than a page: every run there is checked
    bad, key = [(BUSY, "completed", "failure")], "/actions/workflows/partner.yml/runs?"
    gh = dict(api(root_cmp=page, part_cmp=page), **{"/compare/%s...%s" % (BUSY, HEAD): page})
    assert decide(sh, dict(gh, **{key: runs("", *bad * 50)}))[0] == "page=0"
    assert decide(sh, dict(gh, **{key: runs("", *bad * 49)}))[0] == "page=1"
    gh["/compare/%s...%s" % (BUSY, HEAD)] = other
    assert decide(sh, dict(gh, **{key: runs("", *bad * 49)}))[0] == "page=0"


# ── the private repo: only the page code, the Worker and the marker change ──────────────────────────────────────────

PNG = {"icon-180.png": b"\x89PNG-a", "icon-192.png": b"\x89PNG-b", "icon-512.png": b"\x89PNG-c"}
PRIV = dict({"wrangler.toml": WRANGLER, "site/index.html": "old page", "site/manifest.webmanifest": "{}",
             "site/_headers": "/*\n  X-Frame-Options: DENY\n", "site/x.json.gz": b"\x1f\x8bx1", "site/robots.txt": "no",
             "site/t/beta/y.json": "y1", "site/t/beta/index.html": "partner copy",
             "worker/index.js": "export default {};\n// old\n", "worker/package.json": '{"type":"module"}\n',
             "worker/gone.js": "export const g = 1;\n", "data/a.json": "a1", "t/beta/data/z.json": "z1",
             "README.md": "private"}, **{"site/" + k: v for k, v in PNG.items()})
NEW_WORKER = {"index.js": "import { u } from './util.js';\nexport default { u };\n", "util.js": "export const u = 1;\n",
              "package.json": '{"type":"module"}\n'}


def runner(sh, page="new page", worker=None):
    """This runner commit's checkout (the job's cwd)."""
    files = dict({"frontend/index.html": page, "frontend/manifest.webmanifest": "{}"},
                 **{"frontend/" + k: v for k, v in PNG.items()},
                 **{"review_worker/src/" + k: v for k, v in (worker or NEW_WORKER).items()})
    for p, v in files.items():
        f = sh.cwd / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(v.encode() if isinstance(v, str) else v)


def changed(before, after):
    return {k for k in set(before) | set(after) if before.get(k) != after.get(k)}


def later_page(st):
    return {"/compare/%s...%s" % (HEAD, LATER): {"status": st}}


@needs_node
@pytest.mark.check("C-PD3")
def test_the_page_job_changes_only_the_page_code_the_worker_and_the_marker(tmp_path):
    sh = PSh(tmp_path)
    sh.commit(PRIV)
    runner(sh)
    before = sh.tree()
    r = sh.go(page_run("Put the page"))
    assert r.returncode == 0 and "pushed on attempt 1" in r.stdout, r.stdout
    after = sh.tree()
    assert changed(before, after) == {"site/index.html", "worker/index.js", "worker/util.js", "worker/gone.js",
                                      "page_sha.txt"}
    assert after["site/index.html"] == b"new page" and after["page_sha.txt"] == (HEAD + "\n").encode()
    assert {k[len("worker/"):]: v for k, v in after.items() if k.startswith("worker/")} == \
        {k: v.encode() for k, v in NEW_WORKER.items()}                        # the Worker as refresh.yml copies it
    assert "deploy=1" in sh.outputs()
    assert not (sh.cwd / "_private" / "data").exists() and not (sh.cwd / "_private" / "t").exists()  # never fetched
    # the deploy uploads _private/site whole: every site file (partner trees too) is there, byte for byte
    assert files_under(sh.cwd / "_private" / "site") == {k[5:]: v for k, v in after.items() if k.startswith("site/")}
    assert sh.curl_calls() == []                                              # no marker yet: nothing to compare
    log = sh.git("-C", str(sh.remote), "log", "-1", "--format=%s", "main").decode().strip()
    assert log == "page + worker from runner 1111111"
    # the deploy step's plain `git fetch` signs in with the header kept in the clone's own config (runner disk only)
    hdr = sh.git("-C", str(sh.cwd / "_private"), "config", "--get", "http.https://github.com/.extraheader")
    assert hdr.decode().strip() == "AUTHORIZATION: basic " + base64.b64encode(b"x-access-token:tok").decode()


@needs_node
@pytest.mark.check("C-PD4")
def test_a_page_from_later_code_is_left_alone_and_an_older_one_is_replaced(tmp_path):
    sh = PSh(tmp_path)
    sh.commit(dict(PRIV, **{"page_sha.txt": LATER + "\n"}))
    runner(sh)
    before = sh.tree()
    r = sh.go(page_run("Put the page"), later_page("ahead"))
    assert r.returncode == 0 and "a page from later code" in r.stdout and sh.tree() == before
    assert "deploy" not in sh.outputs()                                       # the later page's own job deploys it
    shutil.rmtree(sh.cwd / "_private")
    for st in ("behind", "identical", "diverged", None):                      # not later (or unknown): this one goes in
        r = sh.go(page_run("Put the page"), later_page(st) if st else {})
        assert r.returncode == 0 and "pushed on attempt 1" in r.stdout, st
        assert sh.tree()["site/index.html"] == b"new page" and sh.tree()["page_sha.txt"] == (HEAD + "\n").encode()
        shutil.rmtree(sh.cwd / "_private")
        sh.commit({"page_sha.txt": LATER + "\n", "site/index.html": "old page"})   # the next case starts the same


@needs_node
@pytest.mark.check("C-PD4")
def test_a_marker_that_is_not_a_commit_is_never_sent_anywhere(tmp_path):
    sh = PSh(tmp_path)
    sh.commit(dict(PRIV, **{"page_sha.txt": "x$(touch /tmp/no)\n"}))
    runner(sh)
    r = sh.go(page_run("Put the page"))
    assert r.returncode == 0 and "pushed on attempt 1" in r.stdout and sh.curl_calls() == []
    assert sh.tree()["page_sha.txt"] == (HEAD + "\n").encode()


@needs_node
@pytest.mark.check("C-PD3")
def test_nothing_new_redeploys_on_a_push_or_a_click_but_not_after_every_build(tmp_path):
    sh = PSh(tmp_path)
    seed = {k: v for k, v in PRIV.items() if k != "worker/gone.js"}
    sh.commit(dict(seed, **{"page_sha.txt": HEAD + "\n", "site/index.html": "new page"},
                   **{"worker/" + k: v for k, v in NEW_WORKER.items()}))
    runner(sh)
    before = sh.tree()
    for event, deploy in (("push", True), ("workflow_dispatch", True), ("workflow_run", False)):
        r = sh.go(page_run("Put the page"), GITHUB_EVENT_NAME=event)
        assert r.returncode == 0 and "nothing to commit" in r.stdout and sh.tree() == before, event
        assert ("deploy=1" in sh.outputs()) == deploy, event
        shutil.rmtree(sh.cwd / "_private")


@needs_node
@pytest.mark.check("C-PD3")
def test_a_push_that_lands_first_is_kept_and_the_page_goes_on_top(tmp_path):
    """A root refresh pushes between this job's fetch and its push: attempt 1 is rejected, attempt 2 keeps both."""
    sh = PSh(tmp_path)
    sh.commit(PRIV)
    seed = sh.git("-C", str(sh.remote), "rev-parse", "main").decode().strip()
    sh.commit({"site/x.json.gz": b"\x1f\x8bx2", "data/a.json": "a2"}, "refresh")
    other = sh.git("-C", str(sh.remote), "rev-parse", "main").decode().strip()
    sh.git("-C", str(sh.remote), "update-ref", "refs/heads/main", seed)
    real = shutil.which("git")
    for name, body in (("git", GIT_SHIM), ("sleep", "#!/bin/sh\nexit 0\n")):
        (sh.tmp / "shim" / name).write_text(body)
        (sh.tmp / "shim" / name).chmod(0o755)
    runner(sh)
    r = sh.go(page_run("Put the page"), REAL_GIT=real, RACE_REMOTE=str(sh.remote), RACE_SHA=other,
              RACE_DONE=str(sh.tmp / "race.done"))
    for name in ("git", "sleep"):
        (sh.tmp / "shim" / name).unlink()
    assert r.returncode == 0 and "push attempt 1 rejected" in r.stdout and "pushed on attempt 2" in r.stdout, r.stdout
    t = sh.tree()
    assert t["site/x.json.gz"] == b"\x1f\x8bx2" and t["data/a.json"] == b"a2"            # the other push survives
    assert t["site/index.html"] == b"new page" and t["page_sha.txt"] == (HEAD + "\n").encode()


@needs_node
@pytest.mark.check("C-PD3")
def test_a_worker_that_fails_its_checks_keeps_the_last_worker_and_says_so(tmp_path):
    sh = PSh(tmp_path)
    sh.commit(PRIV)
    runner(sh, worker=dict(NEW_WORKER, **{"index.js": "export default {\n"}))
    before = sh.tree()
    r = sh.go(page_run("Put the page"))
    assert r.returncode == 0 and "::warning::the Worker code did not pass its checks" in r.stdout
    assert changed(before, sh.tree()) == {"site/index.html", "page_sha.txt"}


@pytest.mark.check("C-PD3")
def test_missing_secrets_or_an_unreachable_private_repo_stop_with_a_fixed_error(tmp_path):
    sh = PSh(tmp_path)
    sh.commit(PRIV)
    runner(sh)
    before = sh.tree()
    for env, msg in (({"DATA_REPO": ""}, "DATA_REPO secret missing"), ({"DATA_REPO_TOKEN": ""}, "DATA_REPO_TOKEN"),
                     ({"DATA_REPO": "o/missing", "GIT_CONFIG_COUNT": "3",      # mapped to a path that is not there:
                       "GIT_CONFIG_KEY_2": "url.file://%s/missing.git.insteadOf" % sh.tmp,   # no network in a test
                       "GIT_CONFIG_VALUE_2": "https://github.com/o/missing.git"}, "could not clone the private data repo")):
        r = sh.go(page_run("Put the page"), **env)
        assert r.returncode == 1 and "::error::" + msg in r.stdout and sh.tree() == before, env
        assert "deploy" not in sh.outputs()


# ── refresh.yml: a page from later code stays; otherwise its own page + marker go in ────────────────────────────────

def refresh_push(sh, marker, st, **env):
    """refresh.yml's Pull, then its build output (new data, its OWN page + Worker), then its Push; st = how the marker's
    commit compares with this run's (None: the call fails)."""
    sh.commit(dict(PRIV, **({"page_sha.txt": marker + "\n"} if marker else {})))
    assert sh.run(run_of(load(REFRESH), "refresh", "Pull data + config")).returncode == 0
    (sh.cwd / "site" / "x.json.gz").write_bytes(b"\x1f\x8bx3")
    (sh.cwd / "data" / "a.json").write_text("a3")
    runner(sh, page="refresh page")
    gh = {"/compare/%s...%s" % (HEAD, marker): {"status": st}} if (marker and st) else {}
    r = sh.run(run_of(load(REFRESH), "refresh", "Push refreshed data"), SHIM_GH=json.dumps(gh), **env)
    assert r.returncode == 0 and "pushed on attempt 1" in r.stdout, r.stdout + r.stderr
    t = sh.tree()
    assert t["site/x.json.gz"] == b"\x1f\x8bx3" and t["data/a.json"] == b"a3"             # the data always goes in
    return t


@needs_node
@pytest.mark.check("C-PD4")
def test_refresh_keeps_a_page_and_worker_from_later_code_byte_for_byte(tmp_path):
    t = refresh_push(PSh(tmp_path), LATER, "ahead")
    assert t["page_sha.txt"] == (LATER + "\n").encode() and t["site/index.html"] == b"old page"
    assert {k: v for k, v in t.items() if k.startswith("worker/")} == \
        {k: (v.encode() if isinstance(v, str) else v) for k, v in PRIV.items() if k.startswith("worker/")}
    for k in PNG:
        assert t["site/" + k] == PNG[k]


@needs_node
@pytest.mark.check("C-PD4")
def test_refresh_puts_its_own_page_worker_and_marker_otherwise(tmp_path):
    for i, (marker, st) in enumerate(((OLDER, "behind"), (OLDER, "diverged"), (OLDER, None), (None, None),
                                      ("x" * 40, None), (HEAD, None))):
        (tmp_path / str(i)).mkdir()
        t = refresh_push(PSh(tmp_path / str(i)), marker, st)
        assert t["page_sha.txt"] == (HEAD + "\n").encode() and t["site/index.html"] == b"refresh page", i
        assert {k[len("worker/"):] for k in t if k.startswith("worker/")} == set(NEW_WORKER), i


@needs_node
def test_refresh_without_a_commit_id_writes_no_marker(tmp_path):
    """The shell harness of the older tests runs without GITHUB_SHA: no marker, the tree as before this change."""
    t = refresh_push(PSh(tmp_path), None, None, GITHUB_SHA="")
    assert "page_sha.txt" not in t and t["site/index.html"] == b"refresh page"


# ── the deploy: the newest private tree is what stays live ──────────────────────────────────────────────────────────

NPX = r"""#!%s
# wrangler stand-in: records the tree it deploys; while the first SHIM_PUSHES deploys run, another run pushes
import json, os, subprocess, sys, time
log = os.environ["SHIM_DEPLOYS"]
n = len(open(log).read().splitlines())
head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
with open(log, "a") as f:
    f.write(json.dumps([head, open("site/index.html").read(), sys.argv[1:]]) + "\n")
if n < int(os.environ["SHIM_PUSHES"]):
    subprocess.run(["bash", os.environ["SHIM_OTHER"], "%%d-%%d" %% (n + 1, time.time_ns())], check=True, capture_output=True)
"""
OTHER = """set -e
cd "%s"
git fetch -q origin main && git reset -q --hard origin/main
printf 'page from push %%s' "$1" > site/index.html
git add -A && git -c user.name=t -c user.email=t@example.test commit -q -m "other $1" && git push -q origin HEAD:main
"""
TOML = 'name = "w"\nworkers_dev = false\npreview_urls = false\n' + WRANGLER
MISSING = "https://github.com/o/missing.git"


def deploy(sh, pushes, **env):
    """The shared deploy text in the job's _private (wrangler's log kept in the test dir); `pushes` deploys see another
    run push while they run. Returns the run and the deploys: [commit, page, wrangler args]."""
    (sh.tmp / "other.sh").write_text(OTHER % sh.seed)
    npx = sh.tmp / "shim" / "npx"
    npx.write_text(NPX % sys.executable)
    npx.chmod(0o755)
    log = sh.tmp / "deploys.log"
    log.write_text("")
    text = page_run("Deploy the pushed site").replace("/tmp/deploy.log", str(sh.tmp / "deploy.log"))
    r = sh.go(text, {"/subdomain": {"result": {"enabled": False, "previews_enabled": False}}},
              CLOUDFLARE_API_TOKEN="cf-tok", CLOUDFLARE_ACCOUNT_ID="acc", SHIM_DEPLOYS=str(log),
              SHIM_OTHER=str(sh.tmp / "other.sh"), SHIM_PUSHES=str(pushes), **env)
    assert r.returncode == 0 and "workers.dev / preview URLs: closed" in r.stdout, r.stdout
    return r, [json.loads(x) for x in log.read_text().splitlines()]


@pytest.mark.check("C-PD4", "C-PD5")
@pytest.mark.parametrize("job", ["page", "refresh"])
def test_the_deploy_that_finishes_last_deploys_the_newest_tree(tmp_path, job):
    """refresh.yml and page.yml both deploy, and what is live is the deploy that FINISHES last: so each deploys the
    private repo's newest main, and once more when another run pushed while it deployed (twice at most)."""
    sh = PSh(tmp_path)
    sh.commit(dict(PRIV, **{"wrangler.toml": TOML}))
    if job == "page":                                     # page.yml's sparse clone, as its push step leaves it
        runner(sh)
        assert sh.go(page_run("Put the page")).returncode == 0
    else:                                                 # refresh.yml's full clone
        assert sh.run(run_of(load(REFRESH), "refresh", "Pull data + config")).returncode == 0

    def main():
        return sh.git("-C", str(sh.remote), "rev-parse", "main").decode().strip()

    sh.commit({"site/index.html": "page pushed after this run's push"}, "later push")
    r, d = deploy(sh, 0)                                  # the newest main, not this run's own snapshot
    assert d == [[main(), "page pushed after this run's push",
                  ["-y", "wrangler@4.151.1", "deploy", "--tag", main()[:12], "--message", "runner"]]]
    assert "moved" not in r.stdout
    r, d = deploy(sh, 1)                                  # another run pushes during the deploy: its tree goes last
    assert d[0][1] == "page pushed after this run's push" and d[1][0] == main()
    assert d[1][1].encode() == sh.tree()["site/index.html"] and d[1][1].startswith("page from push 1-")
    assert r.stdout.count("the private repo moved during the deploy") == 1 and r.stdout.count("deployed on") == 2
    r, d = deploy(sh, 5)                                  # it keeps moving: two deploys, the later run's own follows
    assert len(d) == 2 and d[1][0] != main() and r.stdout.count("moved during the deploy") == 1
    # the private repo cannot be read: this run's own tree is deployed once, with a warning
    sh.git("-C", str(sh.cwd / "_private"), "remote", "set-url", "origin", MISSING)
    here = sh.git("-C", str(sh.cwd / "_private"), "rev-parse", "HEAD").decode().strip()
    r, d = deploy(sh, 1, GIT_CONFIG_COUNT="3", GIT_CONFIG_KEY_2="url.file://%s/missing.git.insteadOf" % sh.tmp,
                  GIT_CONFIG_VALUE_2=MISSING)
    assert [x[0] for x in d] == [here] and "::warning::the private repo's latest main could not be read" in r.stdout


# ── the workflow itself ─────────────────────────────────────────────────────────────────────────────────────────────

def _deploy(wf, job):
    return step(wf, job, "Deploy the pushed site to Cloudflare")


@pytest.mark.check("C-PD6")
def test_page_job_starts_only_from_main_never_from_a_pull_request():
    wf = load(PAGE)
    on = wf[True]                                                             # YAML 1.1 reads the key `on` as True
    assert set(on) == {"push", "workflow_run", "workflow_dispatch"}
    assert on["push"] == {"branches": ["main"], "paths": ["frontend/**", "review_worker/src/**"]}
    # workflow_run matches by NAME: a renamed refresh / partner workflow would silently stop it
    assert on["workflow_run"] == {"workflows": [load(REFRESH)["name"], load(PARTNER)["name"]], "types": ["completed"],
                                  "branches": ["main"]}
    assert wf["permissions"] == {"contents": "read", "actions": "read"}
    job = wf["jobs"]["page"]
    assert list(wf["jobs"]) == ["page"] and job["runs-on"] == "ubuntu-24.04"
    assert job["if"] == ("github.ref == 'refs/heads/main' && "                   # a click on another branch: never
                         "(github.event_name != 'workflow_run' || github.event.workflow_run.conclusion == 'success')")
    assert wf["concurrency"] == {"group": "admob-iq-page", "cancel-in-progress": False}
    co = job["steps"][0]
    assert co["uses"] == "actions/checkout@v4" and co["with"] == {"persist-credentials": False}
    secrets = set(re.findall(r"secrets\.(\w+)", PAGE.read_text()))
    assert secrets == {"DATA_REPO", "DATA_REPO_TOKEN", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"}


@pytest.mark.check("C-PD5")
def test_page_job_deploys_with_refreshs_own_deploy_text_only_after_its_push():
    page, refresh = load(PAGE), load(REFRESH)
    dep, ref = _deploy(page, "page"), _deploy(refresh, "refresh")
    assert dep["run"] == ref["run"] and dep["env"] == ref["env"] and dep["timeout-minutes"] == ref["timeout-minutes"]
    assert dep["if"] == "steps.push.outputs.deploy == '1'" and "continue-on-error" not in dep
    push = step(page, "page", "Put the page")
    assert push["id"] == "push" and push["if"] == "steps.decide.outputs.page == '1'"
    assert step(page, "page", "Page-only")["id"] == "decide"
    assert [s.get("name", s.get("uses")) for s in page["jobs"]["page"]["steps"]][-1] == dep["name"]


def _worker_sync(text):
    m = re.search(r"^( *)if \[ -f \.\./review_worker/src/index\.js \].*?^\1fi$", text, re.M | re.S)
    return m.group(0)


@pytest.mark.check("C-PD3")
def test_worker_copy_is_refreshs_own_and_the_page_code_is_what_the_build_ships():
    page_push = run_of(load(PAGE), "page", "Put the page")
    refresh_push_text = run_of(load(REFRESH), "refresh", "Push refreshed data")
    assert _worker_sync(page_push) == _worker_sync(refresh_push_text)
    build = (ROOT / "admob_iq" / "build_static.py").read_text()
    pwa = re.search(r'for _asset in \(([^)]*)\):', build).group(1)
    assert ("index.html",) + tuple(re.findall(r'"([^"]+)"', pwa)) == CODE
    assert 'os.path.join(root, "frontend", "index.html")' in build
    assert "for f in %s; do" % " ".join(CODE) in page_push
    assert "for f in worker %s; do" % " ".join("site/" + c for c in CODE) in refresh_push_text
    tenant = (ROOT / "review_worker" / "src" / "tenant.js").read_text()
    served = set(re.findall(r'"/([^"]*)"', re.search(r"CODE_FILES = new Set\(\[([^\]]*)\]", tenant).group(1)))
    assert set(CODE) <= served                                               # every tenant gets the root's copy
