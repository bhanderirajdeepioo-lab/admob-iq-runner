"""Team step T1, build part (firstopen_build.write_team + fetch.app_icons store names): synthetic data only."""
import gzip
import json
import os

import pytest

from admob_iq import firstopen_build as fb
from admob_iq.fetch import app_icons as ai
from admob_iq.fetch import ga4_uninstall as gu
from tests.test_firstopen_build import NOW, _chk_cc, _dirs, _read, _store

K1, K2, K3 = (gu.file_key("a~%d" % i) for i in (1, 2, 3))
OWNER = {"partner_build": False}
NAMES = {"com.example.1": {"t": "Alpha Maker", "dev": "Example Studio", "at": 1},
         "com.example.2": {"t": "Beta Tool", "dev": "", "at": 1}}


def _setup(tmp_path, apps=("a~1", "a~2"), labels=None):
    data, out = _dirs(tmp_path)
    for aid in apps:
        _store(data, aid, 60, 0.6, 0.6)
        _chk_cc(data, aid, 550)
    if labels is not None:
        os.makedirs(str(tmp_path / "config"), exist_ok=True)
        with open(str(tmp_path / "config" / "account_names.json"), "w") as f:
            json.dump(labels, f)
    return data, out


def _dash(**kw):
    return dict({"generated_at": "2026-10-13T06:00:00Z", "app_store_ids": {"a~1": "com.example.1", "a~2": "com.example.2"},
                 "app_icons": {"a~1": "https://img.example/a1.png"},
                 "uninstall": {"apps": [{"app_id": "a~1", "app": "Alpha App · Lab One"},
                                        {"app_id": "a~2", "app": "Beta App"}]}}, **kw)


def _run(data, out, s=OWNER, dash=None, names=NAMES):
    dash = _dash() if dash is None else dash
    fb.run(dash, data, out, s, now=NOW, names=names)
    return dash


def _team(out):
    return os.path.join(out, "team")


def test_fields_equal_main_except_identity_and_stripped(tmp_path):
    data, out = _setup(tmp_path, labels={"pub-1": "Lab One"})
    _run(data, out)
    main = _read(os.path.join(out, fb.FILE))
    fo = _read(os.path.join(_team(out), "fo_%s.json.gz" % K1))
    m_app = next(a for a in main["apps"] if a["key"] == K1)
    m_sum = next(a for a in main["summary"] if a["key"] == K1)
    assert fo["id"] == {"name": "Alpha Maker", "acct": "Example Studio", "icon": "https://img.example/a1.png"}
    assert fo["app"]["app_id"] == K1 and fo["app"]["app"] == "Alpha Maker · Example Studio" == fo["sum"]["app"]
    assert {k: v for k, v in fo["app"].items() if k not in ("app_id", "app")} == {k: v for k, v in m_app.items() if k not in ("app_id", "app")}
    assert {k: v for k, v in fo["sum"].items() if k != "app"} == {k: v for k, v in m_sum.items() if k not in ("app", "status", "why", "usual", "change")}
    assert fo["td"] == m_app.get("td") and fo["tz"] == "Asia/Kolkata" and fo["key"] == K1 and fo["v"] == 1
    cc = _read(os.path.join(_team(out), "firstopen_cc_%s.json.gz" % K1))
    mcc = _read(os.path.join(out, "firstopen_cc_%s.json.gz" % K1))
    assert cc["app_id"] == K1 and {k: v for k, v in cc.items() if k != "app_id"} == {k: v for k, v in mcc.items() if k != "app_id"}
    assert _read(os.path.join(out, fb.FILE)) is not None
    b2 = _read(os.path.join(_team(out), "fo_%s.json.gz" % K2))["id"]
    assert b2 == {"name": "Beta Tool"}                      # no developer: no acct, no icon
    assert json.load(open(os.path.join(_team(out), "build.json"))) == {"v": 1, "built_at": "2026-10-13T06:00:00Z"}
    assert sorted(os.listdir(_team(out))) == sorted(["build.json", "fo_%s.json.gz" % K1, "fo_%s.json.gz" % K2,
                                                     "firstopen_cc_%s.json.gz" % K1, "firstopen_cc_%s.json.gz" % K2])


def test_fallback_name_cuts_our_label(tmp_path):
    data, out = _setup(tmp_path, labels={"pub-1": "Lab One"})
    _run(data, out, names={})
    assert _read(os.path.join(_team(out), "fo_%s.json.gz" % K1))["id"]["name"] == "Alpha App"
    assert "acct" not in _read(os.path.join(_team(out), "fo_%s.json.gz" % K1))["id"]
    assert "no account name 2" in (fb.pop_line() or "")


@pytest.mark.check("C-T6")
@pytest.mark.parametrize("s", [None, {"partner_build": True}])
def test_partner_or_unknown_build_has_no_team(tmp_path, s):
    data, out = _setup(tmp_path)
    _run(data, out)
    assert os.path.isdir(_team(out))
    _run(data, out, s=s)
    assert not os.path.exists(_team(out)) and "team:" not in (fb.pop_line() or "")


def test_off_and_early_return_remove_team(tmp_path):
    data, out = _setup(tmp_path)
    _run(data, out)
    fb.off(out)
    assert not os.path.exists(_team(out))
    _run(data, out)
    import shutil
    shutil.rmtree(os.path.join(data, fb.gf.DIR), ignore_errors=True)      # no store: run() returns early
    assert fb.run(_dash(), data, out, OWNER, now=NOW, names=NAMES) == [] and not os.path.exists(_team(out))


def test_removed_app_loses_its_files(tmp_path):
    data, out = _setup(tmp_path)
    _run(data, out)
    os.remove(fb.gf.store_path(data, "a~2"))
    os.remove(fb.fc.store_path(data, "a~2")) if hasattr(fb, "fc") else None
    _run(data, out)
    left = os.listdir(_team(out))
    assert not [f for f in left if K2 in f] and "fo_%s.json.gz" % K1 in left


def _planted(tmp_path, title):
    data, out = _setup(tmp_path)
    _run(data, out, names={"com.example.1": {"t": title, "dev": "", "at": 1}, "com.example.2": NAMES["com.example.2"]})
    return out, fb.pop_line()


@pytest.mark.check("C-T2")
@pytest.mark.parametrize("bad", ["ca-app-pub-0000000000000000~1", "ca-app-pub-x", "x@example.com", "properties/123456", "pub-0000000000000", "pub-1234…"])
def test_id_or_email_in_a_name_drops_only_that_app(tmp_path, bad, capsys):
    out, line = _planted(tmp_path, "Alpha " + bad)
    left = os.listdir(_team(out))
    import re
    assert not [f for f in left if K1 in f] and "fo_%s.json.gz" % K2 in left
    assert "team files skipped: DataWarning (leak 1)" in capsys.readouterr().err
    assert re.search(r"team: apps 1, kb \d+, no account name 1, leak 1, failed 0", line)


@pytest.mark.check("C-T2")
def test_our_label_is_a_leak_but_not_inside_acct_or_name(tmp_path, capsys):
    names = {"com.example.1": {"t": "Alpha Maker", "dev": "Lab One Apps", "at": 1},     # acct contains a label: allowed
             "com.example.2": {"t": "Beta Tool", "dev": "", "at": 1}}
    data, out = _setup(tmp_path, labels={"pub-1": "Lab One"})
    _run(data, out, names=names)
    assert "fo_%s.json.gz" % K1 in os.listdir(_team(out))
    # the label somewhere else (here the icon URL) is a leak for that app only
    dash = _dash()
    dash["app_icons"]["a~2"] = "https://img.example/LAB ONE.png"
    _run(data, out, names=names, dash=dash)
    left = os.listdir(_team(out))
    assert not [f for f in left if K2 in f] and "fo_%s.json.gz" % K1 in left
    assert "team files skipped: DataWarning" in capsys.readouterr().err


@pytest.mark.check("C-T2")
def test_fallback_name_earns_no_label_allowance(tmp_path, capsys):
    # no Play title: the name is our own (AdMob) name — a label inside it is a leak, never "the app's own name" (review BUG 1)
    names = {"com.example.1": {"t": "Alpha Maker", "dev": "Example Studio", "at": 1}}
    data, out = _setup(tmp_path, labels={"pub-1": "Lab One"})
    dash = _dash(uninstall={"apps": [{"app_id": "a~1", "app": "Alpha App"}, {"app_id": "a~2", "app": "Lab One Beta"}]})
    _run(data, out, names=names, dash=dash)
    left = os.listdir(_team(out))
    assert "fo_%s.json.gz" % K1 in left and not [f for f in left if K2 in f]
    assert "team files skipped: DataWarning (leak 1)" in capsys.readouterr().err


@pytest.mark.check("C-T2")
def test_duplicate_name_tag_is_cut_and_any_pub_digit_is_a_leak(tmp_path):
    # the dashboard tags a duplicate name with the account: its label or "pub-1234…" (build_static) — cut, not shipped
    names = {"com.example.1": {"t": "Alpha Maker", "dev": "Example Studio", "at": 1}}
    data, out = _setup(tmp_path, labels={"pub-1": "Lab One"})
    dash = _dash(uninstall={"apps": [{"app_id": "a~1", "app": "Alpha App"}, {"app_id": "a~2", "app": "Beta App · pub-1234…"}]})
    _run(data, out, names=names, dash=dash)
    fo2 = _read(os.path.join(_team(out), "fo_%s.json.gz" % K2))
    assert fo2["id"]["name"] == "Beta App" and fo2["app"]["app"] == "Beta App"
    # the same tag in another shape is not cut: the pub-<digit> scan holds the whole app back
    dash = _dash(uninstall={"apps": [{"app_id": "a~1", "app": "Alpha App"}, {"app_id": "a~2", "app": "Beta App (pub-1234)"}]})
    _run(data, out, names=names, dash=dash)
    assert not [f for f in os.listdir(_team(out)) if K2 in f]


@pytest.mark.check("C-T2")
def test_money_words_only_as_exact_keys():
    assert fb._money_key({"a": [{"rev": 1}]}) and fb._money_key({"X": {"ROI": 1}})
    assert not fb._money_key({"name": "Android Preview Reverse cost usd inr", "IN": [1]})
    assert fb._team_leak({"f": {"rev": 1}}, "n", "", [])
    assert not fb._team_leak({"f": {"id": {"name": "Android Preview"}}}, "n", "", [])


def test_main_file_and_pointer_byte_identical_with_and_without_team(tmp_path, monkeypatch):
    data, out = _setup(tmp_path)
    d1 = _run(data, out)
    a = open(os.path.join(out, fb.FILE), "rb").read()
    monkeypatch.setattr(fb, "write_team", lambda d, da, dd, o, c, *a, **k: c.update(team_apps=0, team_kb=0, team_noacct=0,
                                                                                    team_leak=0, team_failed=0))
    d2 = _run(data, out)
    assert a == open(os.path.join(out, fb.FILE), "rb").read() and d1["firstopen"] == d2["firstopen"]
    assert os.path.isdir(_team(out))                       # (no-op team step leaves the old folder: not removed by it)
    assert os.path.exists(os.path.join(out, "firstopen_cc_%s.json.gz" % K1))


@pytest.mark.check("C-T6")
def test_owner_main_file_bytes_unchanged_by_the_team_step(tmp_path):
    data, out = _setup(tmp_path)
    _run(data, out)
    on = open(os.path.join(out, fb.FILE), "rb").read()
    team_bytes = {f: open(os.path.join(_team(out), f), "rb").read() for f in os.listdir(_team(out))}
    _run(data, out)                                        # unchanged data: team bytes stable too
    assert on == open(os.path.join(out, fb.FILE), "rb").read()
    assert team_bytes == {f: open(os.path.join(_team(out), f), "rb").read() for f in os.listdir(_team(out))}


def test_health_line_shape(tmp_path):
    data, out = _setup(tmp_path)
    _run(data, out)
    import re
    assert re.search(r", team: apps 2, kb \d+, no account name 1, leak 0, failed 0", fb.pop_line())


# ── store names ──────────────────────────────────────────────────────────────────────────────────────────────────────
LD = '<script type="application/ld+json">{"@type":"SoftwareApplication","name":"Alpha &amp; Co","author":{"@type":"Organization","name":"Example Studio"}}</script>'
OG = ('<meta property="og:title" content="Beta Tool - Apps on Google Play">'
      '<a href="/store/apps/dev?id=123">Example Dev</a>')


def test_parse_play_page():
    assert ai.parse_play_page("<html>" + LD) == ("Alpha &amp; Co", "Example Studio")
    assert ai.parse_play_page(OG) == ("Beta Tool", "Example Dev")
    assert ai.parse_play_page('<meta property="og:title" content="Gamma - Apps on Google Play"><a href="/store/apps/developer?id=Z"><span>Zed Ltd</span></a>') == ("Gamma", "Zed Ltd")
    assert ai.parse_play_page("<html>nothing</html>") is None and ai.parse_play_page("") is None
    assert ai.parse_play_page('<script type="application/ld+json">{bad</script>' + OG)[0] == "Beta Tool"


def test_store_name_cache(tmp_path):
    d = str(tmp_path)
    calls = []

    def fetch(p):
        calls.append(p)
        return OG
    now = 1_000_000
    by, c = ai.fill_store_names(d, ["com.example.1", "ios", "12345678"], fetch=fetch, now=now)
    assert calls == ["com.example.1"] and c["read"] == 1 and c["known"] == 1
    ai.fill_store_names(d, ["com.example.1"], fetch=fetch, now=now + 6 * 86400)
    assert len(calls) == 1                                          # fresh: not re-read
    ai.fill_store_names(d, ["com.example.1"], fetch=lambda p: calls.append(p) or LD, now=now + 8 * 86400)
    assert len(calls) == 2 and ai.load_store_names(d)["com.example.1"]["dev"] == "Example Studio"
    by, c = ai.fill_store_names(d, ["com.example.1"], fetch=lambda p: 1 / 0, now=now + 20 * 86400)
    assert c["failed"] == 1 and by["com.example.1"]["t"] == "Alpha &amp; Co"   # old entry kept
    assert ai.load_store_names(d)["com.example.1"]["at"] == now + 8 * 86400
    seen = []
    by, c = ai.fill_store_names(str(tmp_path / "x"), ["com.example.p%d" % i for i in range(55)],
                                fetch=lambda p: seen.append(p) or OG, now=now)
    assert len(seen) == 40 and c["read"] == 40 and c["waiting"] == 15
    assert "40 read" in ai.store_names_line(c)


@pytest.mark.check("C-T2")
def test_label_inside_own_account_name_is_allowed_anywhere_in_that_app():
    # real case (17 Dec): screen classes named after the app's Play account — the label sits in steps, not in the name
    body = {"fo_x.json.gz": {"app": {"steps": {"home": "AcmeHomeActivity", "splash": "AcmeSplash"}}}}
    assert not fb._team_leak(body, "Photo Keeper", "Acme Studio", ["Acme"])          # inside the app's own acct
    assert not fb._team_leak(body, "Acme Photo Keeper", "", ["Acme"])                # inside the app's own title
    assert fb._team_leak(body, "Photo Keeper", "Other Studio", ["Acme"])             # another account's label
    assert fb._team_leak(body, "Photo Keeper", "", ["Acme"])                         # no Play name to hold it


def test_store_names_read_first_open_apps_first(tmp_path):
    seen = []
    pk = ["com.example.p%02d" % i for i in range(50)]
    fo = {"com.example.p48", "com.example.p49"}
    ai.fill_store_names(str(tmp_path), pk, fetch=lambda p: seen.append(p) or OG, now=1_000_000, max_reads=3, first=fo)
    assert set(seen[:2]) == fo and len(seen) == 3


def test_store_names_marker_only_when_not_on_play(tmp_path):
    from urllib.error import HTTPError

    def gone(p):
        raise HTTPError("u", 404, "Not Found", {}, None)

    def slow(p):
        raise TimeoutError()
    by, c = ai.fill_store_names(str(tmp_path), ["com.example.gone"], fetch=gone, now=1_000_000)
    assert c["failed"] == 1 and by["com.example.gone"] == {"t": "", "dev": "", "at": 1_000_000}   # not re-read for 7 days
    by, c = ai.fill_store_names(str(tmp_path), ["com.example.slow"], fetch=slow, now=1_000_000)
    assert c["failed"] == 1 and "com.example.slow" not in by                                       # read again next build


def test_leak_line_is_an_amber_data_check_and_a_whole_failure_is_red():
    from admob_iq import health
    health.FAULTS.clear()
    health.scan("team files skipped: DataWarning (leak 2)")
    health.scan("team names skipped: DataWarning (URLError)")
    assert health.FAULTS == {"team files": health.CHECK, "team names": health.CHECK}
    health.scan("team files skipped: OSError")
    assert health.FAULTS["team files"] == "OSError"
    health.FAULTS.clear()


@pytest.mark.check("C-T8")
def test_team_file_carries_the_three_check_weeks_before_and_the_main_file_none(tmp_path):
    """S1 (T2): fo_<K> has wks = the 3 check weeks before sum.chk.wk (each {wk, w} from weekly()), newest first; the owner's
    main file never gets them."""
    from datetime import date, timedelta
    data, out = _setup(tmp_path)
    _run(data, out)
    fo = _read(os.path.join(_team(out), "fo_%s.json.gz" % K1))
    m = date.fromisoformat(fo["sum"]["chk"]["wk"])
    assert [x["wk"] for x in fo["wks"]] == [(m - timedelta(days=7 * i)).isoformat() for i in (1, 2, 3)]
    assert all(isinstance(x["w"], dict) and x["w"]["res"] in ("gira", "theek", "data", "new", "small", "screens", "traffic", "fell")
               and set(x["w"]) >= {"res", "n", "st", "cc"} for x in fo["wks"])
    assert "wks" not in json.dumps(_read(os.path.join(out, fb.FILE)))


def test_the_apps_own_events_go_to_the_team_as_in_the_main_file(tmp_path):
    from tests.test_firstopen_build import _ev_store
    data, out = _setup(tmp_path, labels={"pub-1": "Lab One"})
    _ev_store(data, "a~1")
    _run(data, out)
    m_app = next(a for a in _read(os.path.join(out, fb.FILE))["apps"] if a["key"] == K1)
    assert m_app["ev"]["n"]["splash"] == "app_splash_created"
    assert _read(os.path.join(_team(out), "fo_%s.json.gz" % K1))["app"]["ev"] == m_app["ev"]
    cc, mcc = (_read(os.path.join(d, "firstopen_cc_%s.json.gz" % K1)) for d in (_team(out), out))
    assert cc["ev"] == mcc["ev"] and len(cc["ev"]) == 60
