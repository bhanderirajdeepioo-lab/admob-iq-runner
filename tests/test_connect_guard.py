"""Phase 2 connect guards (plan C-D7, C-D10, C-D11): text checks over the repo file set (tracked + untracked, not
ignored) and, when QA_SITE is set, the built site. Failures name paths only, never the matched bytes."""
import ast
import gzip
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECT = "review_worker/src/connect.js"
RUNNER = "review_worker/src/runner.js"
LINK = "review_worker/src/link.js"
# D33 (owner, 16 Dec 2026: "ye sab ak hi connect dabane se ho jaye"): the root company's owner Connect also asks the two
# permissions only Darpan (admanager) uses, from link.js's LINK_SCOPES only; the registry stays the plan scopes
LINK_SCOPES = {"https://www.googleapis.com/auth/devstorage.read_only", "https://www.googleapis.com/auth/androidpublisher"}
PLAN_SCOPES = {  # plan §8 (29 Nov): exactly the permissions today's system asks, nothing else
    "admob": ["https://www.googleapis.com/auth/admob.readonly"],
    "ga4": ["https://www.googleapis.com/auth/analytics.readonly"],
    "ads": ["https://www.googleapis.com/auth/adwords"],
}
TOKEN = re.compile(rb"1//0[A-Za-z0-9_-]{30,}|ya29\.[A-Za-z0-9_-]{20,}")
# the runner's own Ads developer token (GitHub secret GOOGLE_ADS_DEVELOPER_TOKEN, admob_iq/config.py) is a real secret: its
# value must never sit in plain in this public repo or the site. A quoted value (16+ token chars, Google's are 22) right after
# a developer-token name; tests' fakes say FAKE
DEV_TOKEN = re.compile(rb"""(?:developer[-_]?token|dev_token)["']?\s*[:=]\s*["']([A-Za-z0-9_-]{16,})["']""", re.I)
DEV_NAME = "GOOGLE_ADS_DEVELOPER_TOKEN"
ADS_LINK = re.compile(rb":mutate|customer(?:manager|client)links?|createcustomerclient", re.I)
GZ_CAP = 50 << 20  # shortcut: bytes past 50 MB of a .gz are not scanned; the biggest site file is ~30 MB today


def _files():
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode().split("\0")
    files = sorted(f for f in set(out) if f and (ROOT / f).is_file())
    assert CONNECT in files, "file set misses connect.js"
    return files


def _py_const(rel, name):
    tree = ast.parse((ROOT / rel).read_text())
    vals = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
            and any(getattr(t, "id", None) == name for t in n.targets)]
    assert len(vals) == 1, (rel, name)
    return vals[0]


def _plain_token(b):
    return TOKEN.search(b) or any(b"fake" not in m.group(1).lower() for m in DEV_TOKEN.finditer(b))


def _bytes(p):
    if p.suffix == ".gz":
        with gzip.GzipFile(p) as g:
            return g.read(GZ_CAP)
    return p.read_bytes()


@pytest.mark.check("C-D11")
def test_registry_scopes_are_the_plan_scopes():
    reg = json.loads((ROOT / "review_worker/src/sections.json").read_text())["connect"]
    assert {k: v["scopes"] for k, v in reg.items()} == PLAN_SCOPES
    assert reg["ga4"]["scopes"] == [_py_const("admob_iq/fetch/authorize.py", "GA4_SCOPES")[0]]
    js = (ROOT / CONNECT).read_text()
    runner = (ROOT / RUNNER).read_text()          # the Phase 3 token broker asks Google for registry scopes only, too
    # D17 (C-D11): + the Gmail of a consent (openid email, as the sign-in asks) from this one line of connect.js only
    id_line = 'export const ID_SCOPES = ["openid", "email"];'
    assert js.count(id_line) == 1
    for name, text in (("registry", json.dumps(reg)), (CONNECT, js.replace(id_line, "")), (RUNNER, runner)):
        assert not re.search(r"openid|userinfo|[\"'`]email[\"'`]", text), name
    assert "https://www.googleapis.com/auth/" not in js
    assert "https://www.googleapis.com/auth/" not in runner
    link = (ROOT / LINK).read_text()
    assert set(re.findall(r"https://www\.googleapis\.com/auth/[a-z._]+", link)) == LINK_SCOPES
    assert len(re.findall(r"https://www\.googleapis\.com/auth/", link)) == len(LINK_SCOPES)
    # the Worker reads Ads at the runner's API version, from one literal base
    assert re.findall(r"googleads\.googleapis\.com/(v\d+)", js) == [_py_const("admob_iq/fetch/google_ads.py", "API_VERSION")]


@pytest.mark.check("C-D7")
def test_no_ads_developer_token_in_worker_or_frontend():
    # plan §8 (29 Nov, "Haan, mat daalo"): Google ignores the token since 9 Sep 2026, a later version rejects it
    names = ("developer-token", DEV_NAME)
    worker = [f for f in _files() if f.startswith("review_worker/src/")]
    assert CONNECT in worker
    assert [f for f in worker if any(n in (ROOT / f).read_text() for n in names)] == []
    # the one allowed place: the existing ROAS card's list of the RUNNER's own GitHub secrets (runner untouched)
    fe = (ROOT / "frontend/index.html").read_text().replace('<span class="tag">' + DEV_NAME + "</span>", "", 1)
    assert [n for n in names if n in fe] == []
    # no Worker secret or var line; the on-disk glob also covers the ignored local wrangler.toml
    assert [p.name for p in (ROOT / "review_worker").glob("wrangler*.toml") if DEV_NAME in p.read_text()] == []


@pytest.mark.check("C-D7")
def test_no_ads_link_or_mutate_anywhere():
    # test dirs are left out: they name these strings to forbid them
    bad = [f for f in _files() if not (f.startswith("tests/") or "/test/" in f) and ADS_LINK.search(_bytes(ROOT / f))]
    assert bad == []


@pytest.mark.check("C-D10")
def test_no_plain_google_token_in_repo_or_site():
    paths = [ROOT / f for f in _files() if not f.startswith("data/")]
    site = os.environ.get("QA_SITE")
    if site:
        sp = sorted(p for p in Path(site).rglob("*") if p.is_file())
        assert any(p.suffix == ".gz" for p in sp), "QA_SITE has no .gz file"
        paths += sp
    bad = [str(p) for p in paths if _plain_token(_bytes(p))]
    assert bad == []


@pytest.mark.check("C-D10")
def test_connect_logs_error_types_only():
    for rel in (CONNECT, LINK):
        js = (ROOT / rel).read_text()
        # every console call is console.error("<step>", errType(e)): no token, code, email or Google body in a log
        assert js.count("console.") == len(re.findall(r'console\.error\("[a-z: _-]+", errType\(e\)\)', js)), rel


@pytest.mark.check("C-D10")
def test_plain_token_shapes():
    v = b"Ab3-" * 6  # built at run time so this file never holds a token-shaped literal
    assert _plain_token(b"x ya29." + v) and _plain_token(b'{"developer-token": "' + v + b'"}')
    assert _plain_token(b"GOOGLE_ADS_DEVELOPER_TOKEN='" + v + b"'")
    assert not _plain_token(b'"developer-token": "devtok-FAKE-' + v + b'"')
    assert not _plain_token(b'"google_ads_dev_token": "dev-SECRET"; dev_token = settings_google_ads_dev_token')
