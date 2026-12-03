"""The Worker's asset allow-list guard (review_worker/src/index.js, LP22) accepts every file name the site ships.
Why: LP22's accepted cost is that a future file name the guard refuses would 404 on the owner host; this makes QA show it.
Synthetic mock build only; QA_SITE (when set) is read-only and a failure names paths only, never file bytes."""
import os
import re
import string
from datetime import date
from pathlib import Path

import pytest

from admob_iq import build_static
from admob_iq.config import settings
from admob_iq.fetch import google_ads
from tests import review_studio_synth as ss
from tests import review_synth as rs

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "review_worker" / "src" / "index.js"
TAIL = '.test(dp)) throw new ApiError(404, "not_found");'


def _guard():
    lines = INDEX.read_text(encoding="utf-8").splitlines()
    t = [i for i, s in enumerate(lines) if 'lh === "/t"' in s]
    assert len(t) == 1, "index.js: the /t guard line was not found exactly once"
    hits = [s for s in lines[t[0] + 1:] if s.rstrip().endswith(TAIL)]
    assert len(hits) == 1, f"index.js: the asset guard line ending {TAIL!r} after the /t guard was found {len(hits)} times, want 1"
    m = re.search(r"if \(/(.+)/\.test\(dp\)\) throw", hits[0])
    assert m, "index.js: the asset guard is not a plain `if (/<regex>/.test(dp))` literal without flags"
    # JS → Python: "\/" is a plain "/", and a JS "$" outside [...] (no m flag) is the very end of the string
    return re.compile(re.sub(r"(?<!\\)\$(?![^\[]*\])", r"\\Z", m.group(1).replace("\\/", "/")))


def _refused(paths):
    g = _guard()
    return [p for p in paths if g.search(p)]


@pytest.mark.check("C-G1")
def test_guard_regex_sanity():
    bad = ["/a;b", "/a b", "/a~b", "/a%b", "/é", "/a./b", "/./x", "/../x", "/a\\b", "/a.", "/t/beta."]
    good = ["/", "/index.html", "/sec/_core.json.gz", "/.well-known/x", "/t/beta/sec/_core.json.gz"]
    assert [p for p in bad if not _guard().search(p)] == []
    assert _refused(good) == []
    # the exact set: every printable ASCII character outside [A-Za-z0-9._/-] is refused, every one inside passes
    ok = set(string.ascii_letters + string.digits + "._/-")
    assert [c for c in map(chr, range(0x20, 0x7F)) if bool(_guard().search("/a" + c + "b")) == (c in ok)] == []


def _site_paths(site):
    return sorted("/" + p.relative_to(site).as_posix() for p in Path(site).rglob("*") if p.is_file())


@pytest.mark.check("C-G1")
def test_mock_site_names_pass_the_guard(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)   # offline: no live FX lookup, no write to the repo's data/fx_cache.json
    monkeypatch.setattr(google_ads, "_fx_to_usd", lambda c: 1.0 if c == "USD" else 0.012)
    out, data = str(tmp_path / "site"), str(tmp_path / "data")
    build_static.build(out_dir=out, data_dir=data, today=date(2026, 7, 23), mode="mock")
    paths = _site_paths(out)
    assert paths, "the mock build wrote no files"
    bad = _refused(paths)
    assert bad == [], f"{len(bad)} mock-site file names the asset guard refuses (first 20): {bad[:20]}"


@pytest.mark.check("C-G1")
def test_synthetic_app_site_names_pass_the_guard(tmp_path):
    """The per-app and per-day name families (the mock build writes none): <family>_<hash>.json.gz and review/*/<date>."""
    site, data, dash = ss.make(str(tmp_path))
    assert build_static._review_studio_step(dash, data, site, dict(settings()), now=rs.NOW) == ["/review/*"]
    paths = _site_paths(site)
    for fam in (r"/active_\w+\.json\.gz", r"/uninstall_c_\w+\.json\.gz", r"/review/studio/\d{4}-\d\d-\d\d\.json\.gz"):
        assert any(re.fullmatch(fam, p) for p in paths), fam
    bad = _refused(paths)
    assert bad == [], f"{len(bad)} synthetic-site file names the asset guard refuses (first 20): {bad[:20]}"


@pytest.mark.check("C-G1")
@pytest.mark.skipif(not os.environ.get("QA_SITE"), reason="QA_SITE not set")
def test_qa_site_names_pass_the_guard():
    paths = _site_paths(os.environ["QA_SITE"])
    assert paths, "QA_SITE has no files"
    bad = _refused(paths)
    assert bad == [], f"{len(bad)} QA_SITE file names the asset guard refuses (first 20): {bad[:20]}"
