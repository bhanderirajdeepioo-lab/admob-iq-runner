"""LP20 (B) — Daily Review on a PARTNER host (spec §4.7.3 "Partner hosts", LP16): every partner-host user is read-only
(/api/me ro:true + a tenant) and the Worker answers /api/review/* (and /api/marks) there with 404 — owner-only. The page
must read that as "these cards are to look at", not as a failure:

  * ro + 404: the cards only (their titles and numbers as today), one neutral line, and NO failure banner / "Try
    again", status chip, "Pending", progress, pending count, bulk button, Summary sub-tab, History review colours or
    counts, Review Studio stats — and the 404 is asked once (a page reload asks again), never in a loop;
  * every other answer keeps today's behaviour: 503 / no answer → today's "Buttons abhi band hain" banner, 401 → the
    login banner, the owner host (ro:false) + 404 → today's banner, ro + 200 → today's read-only view with its chips;
  * the app page's review card and the 📌 saved dates / 📅 saved compares row stay quiet the same way.
tests/review_ro_frontend.js is the harness (the REAL page script in node, a tiny DOM, a mock fetch)."""

import contextlib
import datetime
import gzip
import io
import json
import os
import re
import shutil
import subprocess

import pytest

from admob_iq import build_static
from admob_iq.config import settings
from tests import review_studio_synth as ss
from tests import review_synth as rs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DS = rs.DAY.isoformat()
NEUTRAL = "Ye cards sirf dekhne ke liye hain — review owner ki team karti hai."
API_DOWN = "Buttons abhi band hain — review server se jud nahi paaye"


def _script(tmp):
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    js = max(re.findall(r"<script>([\s\S]*?)</script>", html), key=len)
    p = os.path.join(tmp, "page.js")
    with open(p, "w", encoding="utf-8") as f:
        f.write(js)
    return p


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    if shutil.which("node") is None:
        pytest.skip("node not installed")
    tmp = str(tmp_path_factory.mktemp("rvro"))
    site, data, dash = ss.make(tmp)
    with contextlib.redirect_stderr(io.StringIO()):
        assert build_static._review_studio_step(dash, data, site, dict(settings()), now=rs.NOW) == ["/review/*"]
    with open(os.path.join(site, "review", "index.json"), encoding="utf-8") as f:
        index = json.load(f)
    with gzip.open(os.path.join(data, "review", "days", f"{DS}.json.gz"), "rt", encoding="utf-8") as f:
        day = json.load(f)
    with gzip.open(os.path.join(site, "review", "studio", f"{DS}.json.gz"), "rt", encoding="utf-8") as f:
        studio = json.load(f)
    # LP24: one PAST review day with its own day doc (no Studio file for it: the card's own text)
    pd = (rs.DAY - datetime.timedelta(days=1)).isoformat()
    pday = dict(day, day=pd, weekday="Wednesday", built_at=pd + "T04:17:09Z")
    index = dict(index, go_live=pd, days=[dict(index["days"][0], d=pd, file=f"review/days/{pd}.json.gz")] + index["days"])
    fx = {"index": index, "day": day, "pday": pday, "studio": studio, "state": rs.daystate(rs.DAY),
          "me": {"email": "team@example.test", "admin": False, "open_day": DS, "go_live": index["go_live"],
                 "server_time": f"{DS}T05:30:00.000Z"}}
    fp = os.path.join(tmp, "fx.json")
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(fx, f, ensure_ascii=False)
    r = subprocess.run(["node", os.path.join(ROOT, "tests", "review_ro_frontend.js"), _script(tmp), fp],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    out = json.loads(r.stdout)
    out["_fx"] = fx
    return out


@pytest.fixture(scope="module")
def css():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    return html[html.index("<style>"):html.index("</style>")]


def _text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", re.sub(r"<style[\s\S]*?</style>", "", h or "")))


def _names(fx):
    return [str(a.get("name") or a.get("dname") or "").strip() for a in fx["day"]["apps"]]


def test_no_errors(report):
    for part in ("old", "studio", "extras", "loading", "retry", "inflight", "banners", "shell"):
        for k, v in report[part].items():
            assert v["errors"] == [], (part, k, v["errors"][:3])


def test_partner_404_shows_the_cards_only(report):
    o, fx = report["old"]["p404"], report["_fx"]
    assert o["meErr"] == "off" and o["off"] is True
    t = _text(o["today"])
    # no failure banner, no "Try again"
    assert API_DOWN not in o["today"] and "Try again" not in t and 'data-rvcmd="retry"' not in o["today"]   # (raw: no title either)
    # the neutral line, exactly once, from the constant
    assert t.count(NEUTRAL) == 1 and NEUTRAL in _text(o["bans"])
    # no status chip, no "Pending", no progress, no pending count, no bulk button, no Summary tab
    assert 'class="rv-rs' not in o["today"] and "Pending" not in t and "pending" not in t
    assert not re.search(r"\d+\s*/\s*\d+ reviewed", t) and "apps reviewed today" not in t
    assert o["prog"]["hidden"] is True
    assert o["tabs"]["today"] == "" and o["tabs"]["sum"] == "" and o["tabs"]["sumHidden"] is True
    assert all(b is None or b["hidden"] is True for b in o["bulk"]) and "All reviewed" not in t
    assert o["sum"] == ""
    assert o["sumSwitch"] == {"view": "today", "panelHidden": True, "hash": "#review"}
    # the cards: every app's title and its money line, as today
    for n in _names(fx):
        assert n and n in t, n
    assert t.count("Yesterday") >= len(fx["day"]["apps"]) and "Open full card" in t


def test_partner_404_history_has_no_review_state(report):
    o, fx = report["old"]["p404"], report["_fx"]
    h = _text(o["hist"])
    assert DS in o["hist"] and "rv-day" in o["hist"]                         # the calendar is there (a day to tap)
    for w in ("Pending", "pending", "all reviewed", "reviewed", "half", "Who did what", "koi click", "ginti abhi nahi mili", "review baaki"):
        assert w not in h, w
    assert not re.search(r'class="rv-day (green|amber|red)', o["hist"])
    assert 'class="rv-rs' not in o["hist"]
    for n in _names(fx):                                                      # the open day's cards
        assert n in h, n
    assert _text(o["histVis"]).count(NEUTRAL) == 1 and API_DOWN not in _text(o["histVis"])
    _no_day_counts(o["hist"], "rvday")


def _no_day_counts(h, attr):
    """Raw History markup (attributes too): no "n/N" count or "reviewed" anywhere; the open day (it has cards) reads
    only its date — aria-label and label carry no count and no "no cards" / "cards not made"."""
    assert not re.search(r"\d+\s*/\s*\d+", h) and "reviewed" not in h
    cell = re.search(r'<button[^>]*data-%s="%s"[\s\S]*?</button>' % (attr, DS), h).group(0)
    assert 'aria-label="%s"' % DS in cell and "no cards" not in cell and "cards not made" not in cell, cell
    assert all(x == "" for x in re.findall(r'<span class="rs-cx">([^<]*)</span>', h))


def test_partner_404_is_asked_once_never_in_a_loop(report):
    o = report["old"]["p404"]
    assert o["req"]["first"] == ["/api/review/me"]
    assert o["req"]["later"] == []


@pytest.mark.parametrize("k", ["p503", "pnet"])
def test_partner_5xx_and_no_answer_keep_todays_banner(report, k):
    o = report["old"][k]
    t = _text(o["today"])
    assert o["meErr"] == "down" and API_DOWN in t and "Try again" in t
    assert NEUTRAL not in t and "Pending" in t and 'class="rv-rs' in o["today"]
    assert o["prog"]["hidden"] is False and o["tabs"]["sumHidden"] is False


def test_partner_401_keeps_the_login_banner(report):
    o = report["old"]["p401"]
    t = _text(o["today"])
    assert o["meErr"] == "auth" and "Login session khatam" in t and NEUTRAL not in t and API_DOWN not in t


@pytest.mark.check("C-G1")
def test_owner_host_404_is_unchanged(report):
    o = report["old"]["o404"]
    t = _text(o["today"])
    assert o["meErr"] == "down" and o["off"] is False
    assert API_DOWN in t and "Try again" in t and NEUTRAL not in t
    assert "⏳ Pending" in t and 'class="rv-rs' in o["today"] and o["prog"]["hidden"] is False
    assert o["tabs"]["sumHidden"] is False and o["sumSwitch"]["view"] == "sum"
    _review_texts_kept(report["studio"]["o404"], o)


# LP22 "LP20 B leftovers": in the 404 mode no text asks for a review action or names review state, and no empty slot
OH_ALL = "Purana Review tab — Aaj ka review · Summary · History · 💤 Pata hai · admin sudhaar: sab kuch wahi, wahi buttons"
OH_OFF = "Purana Review tab — Aaj ka review · History"
REVIEW_WORDS = ("✅ kar", "jaldi se", "reviewed", "Reviewed", "review karo", "Pending", "pending", "🚩", "flag", "Flag", "Re-review",
                "Got it", "Undo", "Mark all", "Summary", "admin", "buttons", "Tomorrow", "tomorrow", "👤", "Pata hai", "important",
                "Important", "Review API", "Snooz", "💤", "team ne", "Buttons", "khula", "band ho", "save", "robot check")


def _vis(h):
    """What the partner sees: html.ro hides every data-rw control (each review button carries it), then the text."""
    return _text(re.sub(r"<button[^>]*\sdata-rw[\s>][\s\S]*?</button>", "", h or ""))


def _khint(h):
    return _text(re.search(r'<div class="rs-khint">([\s\S]*?)</div>', h).group(1)).strip()


def _story(h):
    """The Studio story row's cards, in order: (filter, wide?) — the row ends with the "Biggest change" box."""
    i = h.index('<div class="rs-story')
    return [(m.group(2), "rs-wide" in m.group(1)) for m in
            re.finditer(r'<(?:button|div) class="rs-sc([^"]*)"[^>]*?(?:data-rsfilter="(\w+)"|data-rsgo)', h[i:])][:5]


def _gaps(cards, cols, span):
    """Auto-placement of the story cards on `cols` columns; the empty cells left in rows that have a card."""
    rows, cur = [], 0
    for c in cards:
        w = min(span(c), cols)
        if cur + w > cols:
            rows.append(cur)
            cur = 0
        cur += w
    rows.append(cur)
    return sum(cols - r for r in rows if r)


def _review_texts_kept(s, o):
    """o404 / p503 / p200: the Studio and the older views keep every review text, key and widget as today."""
    r = s["root"]
    assert 'class="rs-me"' in r and "👤" in r
    k = _khint(r)
    assert "r reviewed" in k and "i important" in k and "n note" in k, k
    assert [x["toast"] for x in s["rin"]] == [x["toast"] for x in s["rin"][:1]] * 3 and s["rin"][0]["toast"]   # r / i / n answer
    assert s["helpOpen"] is True and all(w in s["help"] for w in ("Got it · Reviewed", "Important · Re-review", "📝 Note", "(note likhte waqt)"))
    assert "Saare features Normal / N/A — jaldi se ✅ kar sakte ho" in r
    assert "badi / medium apps jinme Worse ya Watch hai (ya khula 🚩)" in r and "Worse ya Watch baat hai (ya khula 🚩) —" in r
    assert "Flags · Re-review" in r and '<span class="rs-k">🚩 flagged</span>' in r
    assert '<span class="rs-sw" style="background:var(--rs-c-snz)"></span>💤 Snoozed</span>' in r
    assert '<div id="rs-dw-acts"><div class="rs-acts" role="group" aria-label="Review actions">' in s["drawer"]
    assert '<span class="rs-oh" id="rs-oh">' + OH_ALL + "</span>" in r
    assert '<div class="rs-story">' in r and "rs-nost" not in r
    assert "Har click asli Review API" in r and "ya koi khula 🚩 Re-review flag" in r
    assert "IST). Buttons sirf aaj ke card pe hain." in s["pastCard"]["drawer"]                # LP24: a past day's full card
    for h in (r, o["today"]):
        assert "🚩 = Important · Re-review" in h and "Sab 7 apps review hote hi Summary khulta hai" in h


def test_partner_404_leftovers_are_gone(report):
    s, o, fx = report["studio"]["p404"], report["old"]["p404"], report["_fx"]
    r = s["root"]
    # 1. no 👤 chip; 2. the keys hint keeps j / k, o, ?; r / i / n do nothing (no toast, no panel); the help has no review rows
    assert 'class="rs-me"' not in r and "👤" not in r
    assert _khint(r) == "Keys: j / k move · o open · ? help", _khint(r)
    assert s["rin"] == [{"toast": "", "drawer": s["rin"][0]["drawer"], "panel": False}] * 3 and s["rin"][0]["drawer"]
    assert s["helpOpen"] is True and "Next / previous card" in s["help"] and "Open full card" in s["help"] and "This help" in s["help"]
    for w in ("Got it", "Important", "Re-review", "📝", "Note", "note"):
        assert w not in s["help"], w
    # 3. the all-normal line stays without its ✅ ask; 4. no "(ya khula 🚩)"; 5. no 🚩 legend entry
    assert "Saare features Normal / N/A" in r and "jaldi se" not in r and "kar sakte ho" not in r
    assert "badi / medium apps jinme Worse ya Watch hai</span>" in r and "ya khula" not in r
    assert "flagged" not in r and "Flags · Re-review" not in r and "Snoozed" not in r
    # the open full card: no empty "Review actions" group where the hidden review buttons were
    assert 'id="rs-dw-acts"' not in s["drawer"] and "Review actions" not in s["drawer"] and 'id="rs-dw-pslot"' in s["drawer"]
    # 6. the Old views caption without Summary / admin / buttons
    assert '<span class="rs-oh" id="rs-oh">' + OH_OFF + "</span>" in r
    # 8. the sweep: the Studio, its table, the open full card, History, the help and the older views (today, History)
    # LP24: a PAST day (History → that day → an app's full card): its frozen card, without "Buttons sirf aaj ke card pe hain."
    pc = s["pastCard"]
    assert pc["dday"] == fx["pday"]["day"] and pc["key"] and "🔒 Read-only" in pc["drawer"] and "frozen card · read-only" in pc["drawer"]
    assert "(🧊 frozen " in pc["drawer"] and "Buttons sirf" not in pc["drawer"]
    for name, h in (("root", r), ("table", s["table"]), ("drawer", s["drawer"]), ("hist", s["hist"]), ("help", s["help"]),
                    ("old", o["today"]), ("oldhist", o["hist"]), ("pastday", s["pastDay"]), ("pastcard", pc["drawer"])):
        v = _vis(h)
        for w in REVIEW_WORDS:
            assert w not in v, (name, w, v[max(0, v.find(w) - 80):v.find(w) + 40])
        assert not re.search(r"\b[Nn]ote\b", v), name
    assert all(n in _vis(s["drawer"]) for n in _names(fx)[:1]) and "Yesterday" in _vis(s["drawer"])
    # the how-this-works lines: the order note keeps its start, the review-state lines are out
    assert "pehle wo apps jinme koi 🔴 baat 🆕 New (10 din ke andar shuru) hai — phir baaki kamai" in _text(r)
    assert "Yesterday = " in _text(o["today"]) and "Jin features ka is app ke liye data nahi" in _text(o["today"])


def test_partner_404_story_row_leaves_no_empty_slot(report, css):
    """7 + 9. The Flags card is gone; the Biggest-change box (desktop, 3 columns) and the All clear card (≤1000 px and
    phone, 2 columns) take a whole row, so no slot stays empty. The owner layout has no gap either."""
    s = report["studio"]
    r = s["p404"]["root"]
    assert '<div class="rs-story rs-nost" style="grid-column:1/-1">' in r                     # still full width in the hero
    off, own = _story(r), _story(s["o404"]["root"])
    assert [f for f, _ in off] == ["attn", "nb", "clear", None] and [f for f, _ in own] == ["attn", "nb", "flag", "clear", None]
    two = re.findall(r"@container rs \(max-width:(?:1000|700)px\)\{([\s\S]*?)\n\}", css)
    wide_full = ".rs-story.rs-nost .rs-sc.rs-wide{grid-column:1/-1}" in css
    clr_full = len(two) == 2 and '#rs-root .rs-story.rs-nost [data-rsfilter="clear"]{grid-column:1/-1}' in two[0]
    d3 = lambda nost: lambda c: (3 if nost and wide_full else 2) if c[1] else 1
    d2 = lambda nost: lambda c: 2 if c[1] or (nost and clr_full and c[0] == "clear") else 1
    assert _gaps(off, 3, d3(True)) == 0 and _gaps(off, 2, d2(True)) == 0
    assert _gaps(own, 3, d3(False)) == 0 and _gaps(own, 2, d2(False)) == 0


def test_partner_404_open_day_reads_today(report):
    """9. In the 404 mode the open day's label reads exactly "today" in both calendars."""
    for part, attr, cls in (("old", "rvday", "rv-ds"), ("studio", "rsday", "rs-xs")):
        h = report[part]["p404"]["hist"]
        cell = re.search(r'<button[^>]*data-%s="%s"[\s\S]*?</button>' % (attr, DS), h).group(0)
        assert re.findall(r'<span class="%s">([^<]*)</span>' % cls, cell) == ["today"], (part, cell)


def test_partner_200_is_todays_read_only_view(report):
    o = report["old"]["p200"]
    t = _text(o["today"])
    assert o["meErr"] is None and NEUTRAL not in t and API_DOWN not in t
    assert 'class="rv-rs' in o["today"] and "reviewed" in o["prog"]["txt"] and o["prog"]["hidden"] is False
    assert o["tabs"]["sumHidden"] is False and o["sum"] != ""


def test_studio_partner_404_has_no_stats(report):
    s, fx = report["studio"]["p404"], report["_fx"]
    assert s["on"] and s["ready"] and s["meErr"] == "off"
    t = _text(s["today"]).replace("Got it · Reviewed", "")   # (the ✅ button: data-rw, hidden on a read-only page)
    assert t.count(NEUTRAL) == 1 and API_DOWN not in s["today"] and "Try again" not in t and "review server" not in t
    for w in ("rs-ringp", "rs-bdown", "rs-mbar", 'data-rsv="sum"', 'data-rsfilter="pend"', 'data-rsfilter="done"', 'data-rsfilter="flag"',
              "rs-bulk-", 'class="rs-pill rs-p-', "rs-by", "rs-cw", "rs-ro"):
        assert w not in s["today"], w
    for w in ("Pending", "pending", "Not reviewed yet", "Not reviewed", "Read-only", "Flags · Re-review", "of " + str(len(fx["day"]["apps"])) + " apps reviewed"):
        assert w not in t, w
    for n in _names(fx):
        assert n in t, n
    tb = _text(s["table"])
    tw = s["table"][s["table"].index('class="rs-st"'):]
    nth, rows = len(re.findall(r"<th[\s>]", tw.split("</thead>")[0])), re.findall(r"<tr data-key[\s\S]*?</tr>", tw)
    assert rows and all(r.count("<td") == nth for r in rows), (nth, [r.count("<td") for r in rows])   # every cell has its column
    assert ">Review<" not in s["table"] and ">Flags<" not in s["table"] and "Pending" not in tb and "rs-p-" not in s["table"]
    for n in _names(fx):
        assert n in tb, n
    d = _text(s["drawer"])
    assert "Yesterday" in d and "who did what" not in d and "Not reviewed" not in d and "Team ke liye note" not in d and "rs-p-" not in s["drawer"]
    assert s["sum"]["view"] == "today" and "rs-tiles" not in s["sum"]["html"]
    h = _text(s["hist"])
    assert 'data-rsday="' + DS + '"' in s["hist"] and not re.search(r"rs-c-(green|amber|red)", s["hist"])
    for w in ("rs-hsum", "rs-pstat", "rs-legend", "Who did what", "Not loaded", "Review server se", "ginti abhi nahi mili", "not reviewed", "Pending"):
        assert w not in s["hist"] and w not in h, w
    for n in _names(fx):
        assert n in h, n
    _no_day_counts(s["hist"], "rsday")
    assert s["req"] == ["/api/review/me"]


def test_tab_keys_step_through_the_drawn_tabs(report):
    """off: Summary is not drawn, so the arrow keys and End go Today ↔ History (focus on the tab shown); else as today."""
    off = {"right": ["hist", "%s-tb-hist"], "left": ["today", "%s-tb-today"], "end": ["hist", "%s-tb-hist"], "home": ["today", "%s-tb-today"]}
    on = dict(off, right=["sum", "%s-tb-sum"], left=["sum", "%s-tb-sum"])
    for part, px in (("old", "rv"), ("studio", "rs")):
        for k, want in (("p404", off), ("p503", on), ("p200", on), ("o404", on)):
            assert report[part][k]["keys"] == {x: [v, f % px] for x, (v, f) in want.items()}, (part, k)


def test_studio_other_answers_unchanged(report):
    p5, p2, o4 = report["studio"]["p503"], report["studio"]["p200"], report["studio"]["o404"]
    for s in (p5, o4):
        assert s["meErr"] == "down" and API_DOWN in _text(s["today"]) and "rs-ringp" in s["today"] and 'data-rsv="sum"' in s["today"]
        assert NEUTRAL not in _text(s["today"]) and "Review server se" in _text(s["hist"]) and "rs-legend" in s["hist"]
    assert p2["meErr"] is None and "rs-ringp" in p2["today"] and 'class="rs-pill rs-p-' in p2["today"] and NEUTRAL not in _text(p2["today"])
    assert "rs-hsum" in p2["hist"] and "rs-legend" in p2["hist"] and "rs-tiles" in p2["sum"]["html"]
    for k in ("p503", "p200"):                                                 # the LP22 leftovers: every review text kept
        _review_texts_kept(report["studio"][k], report["old"][k])


def test_hub_card_and_saved_dates_stay_quiet(report):
    p4, p5, o4 = report["extras"]["p404"], report["extras"]["p503"], report["extras"]["o404"]
    assert "login ke baad dikhega" not in p4["hub"] and "review state" not in p4["hub"]
    assert "har feature ka status. Din pe" in p4["hub"] and "team ne kya kiya" not in p4["hub"]
    assert "login ke baad dikhega" in o4["hub"]                               # the owner host: as today
    for h in (o4["hub"], p5["hub"]):
        assert "har feature ka status, aur team ne kya kiya. Din pe" in h
    assert p4["marks"]["html"] == "" and p4["marks"]["err"] == "off" and p4["marks"]["req"] == 1
    assert "abhi nahi mil paye" in p5["marks"]["html"] and p5["marks"]["err"] != "off"
    assert "abhi nahi mil paye (Nahi mila)" in o4["marks"]["html"]


def test_old_views_caption_is_there_while_the_studio_loads(report):
    """The "🗂 Old views" caption is written when the fold is built, before the Studio file arrives (owner host and
    every non-404 answer as before LP22; the 404 mode reads its short caption from the start)."""
    L = report["loading"]
    for k, want in (("o404", OH_ALL), ("o200", OH_ALL), ("p503", OH_ALL), ("p200", OH_ALL), ("p404", OH_OFF)):
        r = L[k]["root"]
        assert L[k]["on"] and not L[k]["ready"] and "Review Studio load ho raha hai" in r, k
        assert '<span class="rs-oh" id="rs-oh">' + want + "</span>" in r, (k, r[r.find("rs-oh"):][:200])


@pytest.mark.parametrize("first", ["net", "503"])
def test_try_again_into_404_refreshes_the_old_views_caption(report, first):
    """LP24: a partner page whose review API first fails (no answer / 503), then answers 404 on the page's own "Try
    again": the Old views caption reads the 404 text (render() refreshes it) and no review word is left anywhere."""
    o = report["retry"][first]
    assert o["before"]["meErr"] == "down" and o["before"]["oh"] == OH_ALL and o["before"]["retry"] == 1
    a = o["after"]
    assert a["meErr"] == "off" and a["off"] is True and a["oh"] == OH_OFF
    assert '<span class="rs-oh" id="rs-oh">' + OH_OFF + "</span>" in a["root"] and _text(a["bans"]).count(NEUTRAL) == 1
    v = _vis(a["bans"]) + " ‖ " + _vis(a["root"])
    for w in REVIEW_WORDS:
        assert w not in v, (first, w, v[max(0, v.find(w) - 80):v.find(w) + 40])
    assert API_DOWN not in v and "Try again" not in v and not re.search(r"\b[Nn]ote\b", v)


def test_hub_card_waits_for_the_first_review_answer_on_a_read_only_page(report):
    """LP24: the app page's Review history opened before the Review tab loaded, /api/review/me still in flight: a
    read-only page shows neither the intro's ", aur team ne kya kiya" nor the "Review state: login ke baad dikhega" line;
    the owner host shows both as today. hubRvShow() repaints once rvEnsure() resolves: then they follow rvOff()."""
    I, intro, line, chip = report["inflight"], ", aur team ne kya kiya", "Review state: login ke baad dikhega", 'class="hub-rs hub-rs-'
    for k, v in I.items():
        assert v["loading"] and v["answered"] and "har feature ka status" in v["flight"] and "Open card" in v["flight"], k
    for k in ("p404", "p200", "p503"):                                         # read-only, in flight: neither
        assert intro not in I[k]["flight"] and "team ne" not in I[k]["flight"] and line not in I[k]["flight"], k
        assert "har feature ka status. Din pe" in I[k]["flight"] and "review state" not in I[k]["flight"], k
    for k in ("o404", "o200"):                                                 # the owner host, in flight: as today
        assert intro in I[k]["flight"] and line in I[k]["flight"], k
    assert intro not in I["p404"]["after"] and line not in I["p404"]["after"] and chip not in I["p404"]["after"]
    for k in ("p200", "o200"):                                                 # answered 200: the intro + the team's chip
        assert intro in I[k]["after"] and chip in I[k]["after"] and line not in I[k]["after"], k
    for k in ("o404", "p503"):                                                 # an error answer: as today
        assert intro in I[k]["after"] and line in I[k]["after"], k


_MAP_CELL = re.compile(r'<(?:div|button)(?: type="button")? class="((?:rs-hh|rs-rk|rs-nm|rs-rv|rs-hc|rs-iss|rs-stc|rs-ftl|rs-ft|rs-gsep)(?=[ "])[^"]*)"([^>]*)>')


def _map(h):
    """The Studio feature map: its grid's classes and its grid cells in order (classes, inline style)."""
    i = h.index('<div class="rs-hm')
    j = h.index('<div class="rs-legend', i)
    g = re.match(r'<div class="([^"]*)"', h[i:]).group(1).split()
    return g, [(m.group(1).split(), m.group(2)) for m in _MAP_CELL.finditer(h[i:j])]


def _tracks(tpl):
    tpl = re.sub(r"repeat\((\d+),(minmax\([^()]*\)|[^(),]+)\)", lambda m: " ".join([m.group(2)] * int(m.group(1))), tpl)
    return re.findall(r"minmax\([^()]*\)|[^\s]+", tpl)


def _grid_tpl(css, classes, width):
    """The grid-template-columns the real CSS gives the map grid (its classes) at a #rs-root width: the base rules plus
    every `@container rs (max-width:N)` block with N >= width; the most specific (then the last) selector wins."""
    blocks = [(10 ** 9, css)] + [(int(n), b) for n, b in re.findall(r"@container rs \(max-width:(\d+)px\)\{([\s\S]*?)\n\}", css)]
    base = re.sub(r"@container[^{]*\{[\s\S]*?\n\}", "", css)
    best = None
    for n, body in [(10 ** 9, base)] + blocks[1:]:
        if n < width:
            continue
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", body):
            d = re.search(r"grid-template-columns:([^;}]+)", m.group(2))
            if not d:
                continue
            for sel in re.split(r",(?![^()]*\))", m.group(1)):                  # (commas inside :is(…) stay)
                last = sel.strip().split()[-1]
                need = re.findall(r"\.([\w-]+)", last)
                if "rs-hm" not in need or not set(need) <= set(classes) or re.search(r"[\[:>]", last):
                    continue
                one = lambda x: (x.count("#"), len(re.findall(r"\.[\w-]+", x)))
                sp = one(re.sub(r":is\(([^()]*)\)", lambda q: max(q.group(1).split(","), key=one), sel))   # :is() = its most specific
                key = (sp, m.start() + (0 if n == 10 ** 9 else css.index(body)))
                if best is None or key >= best[0]:
                    best = (key, d.group(1).strip())
    return best[1]


def _rows(cells, ntr, hide=()):
    """Auto-placement row by row (rs-gsep: a whole row; rs-ftl: 3 tracks; style span N; rs-nm 3 / rs-rv 2 / rs-hh.rs-l 3 /
    rs-hh.rs-hr 2 on the phone grid): every row must fill the tracks exactly, so no cell is left empty."""
    cur, rows = 0, 0
    for c, st in cells:
        if any(set(x.split(".")) <= set(c) for x in hide):
            continue
        if "rs-gsep" in c:
            assert cur == 0, c
            continue
        m = re.search(r"grid-column:span (\d+)", st)
        w = int(m.group(1)) if m else 3 if "rs-ftl" in c else 1
        if ntr == 5:
            w = 3 if ("rs-nm" in c or "rs-l" in c) else 2 if ("rs-rv" in c or "rs-hr" in c) else w
        cur += w
        assert cur <= ntr, (c, cur, ntr)
        if cur == ntr:
            cur, rows = 0, rows + 1
    assert cur == 0, cur
    return rows


def test_partner_404_feature_map_has_no_review_column(report, css):
    """LP24: in the 404 mode the Studio feature map leaves out the Review column right of "Issues": its header cell,
    every row's cell, the footer's span and the grid track, at desktop width and at 375 px. The owner host and every
    non-404 answer keep it as today."""
    s, fx = report["studio"], report["_fx"]
    napps = len(fx["day"]["apps"])
    phone_hide = ("rs-hh.rs-fh", "rs-ft", "rs-rk", "rs-iss", "rs-stc", "rs-hh.rs-x", "rs-ftl")   # the ≤980 px rule's display:none
    g, cells = _map(s["p404"]["root"])
    assert "rs-norv" in g and not any("rs-stc" in c for c, _ in cells) and ">Review</div>" not in s["p404"]["root"]
    hdr = [c for c, _ in cells if "rs-hh" in c]
    last = max(i for i, c in enumerate(hdr) if "rs-fh" in c)
    assert hdr[last + 1:] == [["rs-hh", "rs-x"]] and _text(s["p404"]["root"]).count(" Issues ") == 1   # only "Issues" right of the features
    assert len(_tracks(_grid_tpl(css, g, 1280))) == 14 and _rows(cells, 14) == napps + 2
    assert _tracks(_grid_tpl(css, g, 375)) == ["minmax(0,1fr)"] * 5 and _rows(cells, 5, phone_hide) >= napps * 2
    for k in ("o404", "p503", "p200"):
        g, cells = _map(s[k]["root"])
        assert "rs-norv" not in g and sum("rs-stc" in c for c, _ in cells) == napps, k
        assert '<div class="rs-hh rs-x rs-hr" role="columnheader">Review</div>' in s[k]["root"], k
        assert '<div class="rs-ft rs-x" style="grid-column:span 2"></div>' in s[k]["root"], k
        assert len(_tracks(_grid_tpl(css, g, 1280))) == 15 and _rows(cells, 15) == napps + 2, k
        assert _tracks(_grid_tpl(css, g, 375)) == ["minmax(0,1fr)"] * 5 and _rows(cells, 5, phone_hide) >= napps * 2, k


def test_partner_404_app_tooltip_has_no_review_state(report):
    """P8: the Studio's app tooltip (the map's App column, the Biggest-change rows) keeps its numbers and the feature
    statuses, but in the 404 mode not the "Review ⏳ Pending" row; the owner host and every non-404 answer keep it."""
    S = report["studio"]
    t = _text(S["p404"]["tip"])
    assert "Yesterday" in t and "Worse" in t and "Watch" in t and "Click → full card" in t, t
    assert "Review" not in t and "Pending" not in t and "rs-row\"><span>Review" not in S["p404"]["tip"], t
    for k in ("o404", "p503", "p200"):
        assert '<div class="rs-row"><span>Review</span><b>' in S[k]["tip"], (k, S[k]["tip"])
    assert "Review</span><b>⏳ Pending</b>" in S["o404"]["tip"]


def test_partner_404_history_day_is_not_called_open(report):
    """P8: the open day's History panel reads "Selected day · today" in the 404 mode; elsewhere "(open)" as today."""
    S = report["studio"]
    assert '<div class="rs-eyebrow">Selected day · today</div>' in S["p404"]["hist"] and "(open)" not in S["p404"]["hist"]
    for k in ("o404", "p503", "p200"):
        assert '<div class="rs-eyebrow">Selected day · today (open)</div>' in S[k]["hist"], k


GONE_BANS = ("ka review band ho gaya", "click save nahi hoga", "ka review khula hai", "robot check karo")


def test_partner_404_index_banners_name_no_review_state(report):
    """P8: the index banners on a pinned clock (the day's cards still to come, a failed build, 2 days without new cards,
    a newer open day seen by the page's own poll): in the 404 mode they keep the facts and the Open button, without
    the review's open / closed state, the "click save nahi hoga" clause or the "robot check karo" ask. The owner host
    and every non-404 answer keep today's text."""
    B = report["banners"]
    p = B["p404"]
    assert p["meErr"] == "off"
    for v in ("plain", "pending", "retry", "late", "newday"):
        t = _vis(p[v])
        assert t.count(NEUTRAL) == 1, (v, t)
        for w in GONE_BANS + REVIEW_WORDS:
            assert w not in t, (v, w, t)
    assert "din se nahi bane" not in _text(p["plain"]) and "Tab tak" not in _text(p["plain"])
    assert "Today (2 Oct)’s cards 09:00 IST ke baad pehle robot run pe aayenge (aam taur pe ~10 baje tak). Tab tak 1 Oct ke cards dikh rahe hain." in _text(p["pending"])
    assert "Aaj ke cards abhi nahi bane — robot agle run me phir koshish karega. Tab tak 1 Oct ke cards dikh rahe hain." in _text(p["retry"])
    assert "New cards 2 din se nahi bane. Aakhri cards 1 Oct ke." in _text(p["late"])
    assert "New day (2 Oct) ke cards aa gaye" in _text(p["newday"]) and 'data-rvcmd="newday"' in p["newday"]
    for k in ("o404", "p503", "p200"):
        b = B[k]
        assert "Tab tak 1 Oct ka review khula hai." in _text(b["pending"]) and "Tab tak 1 Oct ka review khula hai." in _text(b["retry"]), k
        assert "New cards 2 din se nahi bane — robot check karo. Aakhri cards 1 Oct ke." in _text(b["late"]), k
        assert "New day (2 Oct) ke cards aa gaye — 1 Oct ka review band ho gaya, yahan ab click save nahi hoga." in _text(b["newday"]), k
        assert 'data-rvcmd="newday"' in b["newday"] and NEUTRAL not in _text(b["late"]), k


def test_old_shell_has_no_summary_tab_before_the_first_answer_on_a_read_only_page(report):
    """P8 / LP24: on a read-only page, while the first /api/review/me answer is in flight, the old Review shell's
    loading screen draws no "Summary" sub-tab and the tab keys skip it; after the answer it follows rvOff(). The owner
    host shows it in flight as today."""
    S = report["shell"]
    for k, v in S.items():
        assert not v["answered0"] and v["answered"] and "⏳ Review load ho raha hai" in _text(v["flight"]["root"]), k
    for k in ("p404", "p200", "p503"):
        f = S[k]["flight"]
        assert f["sumHidden"] is True and f["right"] == "hist" and "Summary" not in _text(f["root"]), k
    for k in ("o404", "o200"):
        f = S[k]["flight"]
        assert f["sumHidden"] is False and f["right"] == "sum" and "Summary" in _text(f["root"]), k
    a = S["p404"]["after"]
    assert a["sumHidden"] is True and a["right"] == "hist"
    for k in ("p200", "p503", "o404", "o200"):
        assert S[k]["after"]["sumHidden"] is False and S[k]["after"]["right"] == "sum", k
