"""📱 Native feel on a phone (owner, 8 Dec 2026: "app link pe app open krte he fir vaps aate he to reload hota he ya satrting se
aata he … proper native app jesa feel chahiye / click feel bhi add karo"; "abhi jo info he vo miss nahi hona chaiye").

Run for real by tests/native_feel_frontend.js (the page's own functions in a node vm, a fake clock, a page whose height grows
while files land) on made-up names. Checked here:
  * a Back / ← / tab tap lands on the view's own place, a new page (an app, a drill page) on the top; the slide direction;
  * the place is held until the page settles (the browser's clamp + scroll anchoring), and given up on a touch / view change /
    3 s (10 s while the page is still too short for it);
  * a reload comes back to its place (same view, ≤ 12 h); the press feel (touch only, ≥ 90 ms, one 8 ms tick, none on a scroll,
    a tall card, a chart or a form field);
  * an app name opens the app's report; the Play Store only through the ↗, which sticks to the name's last word;
  * the wiring: every Back path counts as a Back, files revalidate (no ?t= busters), no splash on a same-tab reload,
    the bottom bar (Review inside More; More lit on its pages);
  * the More page (owner, 8 Dec: "more me icon greed kr do page me / side drawer nikal do", "ye home alert idea to already
    main page pe niche he hi to more me repeat kyu?"): the side menu's entries not in the bottom bar, as an icon grid (same
    order and taps, the ones hidden for this user left out, Review's count); no side drawer on a phone.
Skipped where node is not installed."""

import json
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _page():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        return f.read()


def _script():
    return max(re.findall(r"<script>(.*?)</script>", _page(), re.S), key=len)


def _fn(js, head):
    """the first top-level `[async ]function <head>…` up to its matching brace"""
    i = re.search(r"\n(?:async )?function " + re.escape(head), js).start() + 1
    d, j = 0, js.index("{", i)
    while True:
        d += {"{": 1, "}": -1}.get(js[j], 0)
        if d == 0:
            return js[i:j + 1]
        j += 1


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("native_js") / "app.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(_script())
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "native_feel_frontend.js"), path],
                         check=True, capture_output=True, text=True, timeout=120)
    r = json.loads(out.stdout)
    assert not r["errors"], r["errors"]
    return r["out"]


@needs_node
def test_place_held_until_the_page_settles(report):
    s = report["settle"]
    assert s["first"] == 700                      # the page is still short: the browser clamps
    assert s["mid"] == 2000                       # re-applied as the files land
    assert s["pushed"] == 2163 and s["back"] == 2000   # the anchoring shift (a card landing above) is undone
    assert s["end"] == 2000 and s["pending"] is False and s["saved"] == 2000 and s["quiet"] is True


@needs_node
def test_reader_wins_over_a_restore(report):
    for t, c in report["cancel"].items():
        assert c == {"stopped": True, "y": 700, "pending": False}, t
    st = report["stop"]
    assert st["other"] == {"stopped": True, "pending": False}          # another view opened meanwhile
    assert st["cap"] == {"at3": True, "at98": True, "stopped": True, "pending": False}   # too short for the place: up to 10 s
    assert st["moving"] == {"t29": True, "t32": False, "y": 9000}                     # tall but never calm: 3 s
    assert st["late"] == {"y": 4000, "pending": False, "saved": 4000}                 # a file landing after 5 s: still its place
    assert st["regrow"] == {"y": 4000, "pending": False, "saved": 4000}               # short again for a while, then tall: still its place
    assert st["top"] == {"calls": [0], "pending": False}               # a new page: one plain move to the top


@needs_node
def test_scroll_memory_per_view(report):
    m = report["memory"]
    assert m["a"] == 1234 and m["during"] == 1234 and m["after"] == 3000


@needs_node
def test_back_tab_and_new_page_land(report):
    land = report["land"]
    got = [(x["name"], x["y"], x["slide"], x["body"]) for x in land["r"]]
    assert got == [
        ("first", 0, "-", False),                 # the first view: no slide
        ("open app", 0, "nav-in", True),          # a new page: the top, slides in
        ("back to all", 1500, "nav-under", True),  # Back: the list where it was left
        ("tab roas", 0, "-", False),              # a tab never opened: its top, no slide
        ("tab overview", 1500, "-", False),       # a tab opened before: its place
        ("drill", 0, "nav-in", True),
        ("back from drill", 1500, "nav-under", True),
        ("app again", 0, "nav-in", True),         # opening an app again = a new page
        ("studio back", 700, "-", False),         # a Studio's ← inside the same view: its place
    ]
    assert land["counters"] == [0, 0] and land["after_throw"] == [0, 0] and land["threw"] is True
    assert land["gone"] is True                   # the slide classes leave after 400 ms


@needs_node
def test_placement_detail_has_its_own_place(report):
    assert report["sub"] == {"grid": "", "detail": "Alpha Notes", "closed": "", "other": ""}


@needs_node
def test_reload_comes_back_to_its_place(report):
    r = report["reload"]
    assert r["ok"] == {"y": 900, "vk": "|overview"}
    assert r["old"] is None and r["zero"] is None and r["novk"] is None and r["junk"] is None and r["none"] is None
    assert r["other"] == [] and r["nul"] == [] and r["same"] == 900


@needs_node
def test_press_feel(report):
    t = report["tap"]
    assert t["button"] == {"on0": True, "held": True, "at89": True, "off": True, "vib": [8]}
    assert t["slow"] == {"off": True, "vib": [8]}
    assert t["move"] == {"small": True, "dropped": True, "vib": []}
    assert t["pen"] == {"pen": True, "vib": []}
    for k in ("mouse", "second_finger", "tall", "field", "disabled", "chart", "scroll", "cancel", "hidden"):
        assert t[k] is False, k
    assert t["icon"] is True and t["nothing"] is True


@needs_node
def test_app_name_and_store_arrow(report):
    n = report["names"]
    lnk = ('<a class="stlnk" href="https://play.google.com/store/apps/details?id=demo.{}" target="_blank" rel="noopener" '
           'onclick="event.stopPropagation()" title="Play Store pe kholo ↗" aria-label="Open {} in Play Store">↗</a>')
    assert n["two"] == 'Alpha <span class="nwl">Notes' + lnk.format(11, "Alpha Notes") + "</span>"
    assert n["one"] == '<span class="nwl">Solo' + lnk.format(4, "Solo") + "</span>"
    assert n["none"] == "Beta Clock" and n["empty"] == ""
    assert n["chip"] == '<span class="appchip"><i class="ico"></i><span>Alpha Notes</span>' + lnk.format(11, "Alpha Notes") + "</span>"
    assert n["chip_none"] == '<span class="appchip"><i class="ico"></i><span>Beta Clock</span></span>'


@needs_node
def test_more_page_tiles(report):
    m = report["more"]
    tile = lambda k, i, t, n="": (f'<button type="button" class="more-tile" data-more="{k}" onclick="moreGo(\'{k}\')"><span class="mt-i">{i}</span>'
                                  f'<span class="mt-t">{t}</span>{n}</button>')
    acc = tile("settings", "⚙️", "Accounts &amp; Apps")
    assert m["html"] == tile("review", "✅", "Review", '<span class="mt-n rv-n">28</span>') + acc   # Home / Alerts / Ideas: in the bar, not here
    assert m["red"] == tile("review", "✅", "Review", '<span class="mt-n">28</span>') + acc
    assert m["none"] == tile("review", "✅", "Review")                                            # no count; a hidden entry left out
    assert m["clicks"] == ["settings"] and m["quiet"] is True


@needs_node
def test_phone_company_pick_lets_its_list_close(report):
    k = report["pick"]
    assert k["phone"] == {"blurs": ["/t/all/"], "picks": []}           # a phone: the picker lets go of its focus, no switch yet
    assert k["at100"] == [] and k["at140"] == ["/t/all/"]               # the switch 120 ms later, once iOS has closed its list
    assert k["desk"] == {"blurs": [], "picks": ["/t/1/"]}               # a mouse / keyboard: at once, the picker keeps its focus
    assert '<select class="ctrl" id="tpick" style="display:none" aria-label="Partner" onchange="tpPick(this)"></select>' in _page()


@needs_node
def test_phone_pick_in_any_dropdown_lets_its_list_close(report):
    """(owner, 29 Dec 2026: "day ka jo drop down he vo selected ke baad vaps dikhata he") the page draws itself again on a pick and hands
    the focus to the new copy of the dropdown: iOS opened its list a second time. Heard before the dropdown's own handler (capture)."""
    assert report["pick"]["any"] == {"phone": 1, "desk": 0, "picker": 0, "field": 0}
    assert "\ndocument.addEventListener('change',tchPick,true);\n" in _page()


def test_more_page_wiring():
    page, js = _page(), _script()
    bot = page[page.index('<nav class="botbar"'):page.index("</nav>", page.index('<nav class="botbar"'))]
    assert '<button class="tabbtn tb-more" onclick="hubNavPage(\'more\')">' in bot and "toggleNav()" not in bot
    assert "const HUB_PAGE={review:1,reco:1,settings:1,more:1};" in js and 'more:["More","Menu"]};' in js
    assert "renderSettings(),renderValue(),renderMore());" in _fn(js, "render(")
    assert "if(id==='more') moreFill();" in _fn(js, "show(")
    assert "if(hubScr()==='more') moreFill();" in _fn(js, "rvBadgeSet(")
    tab = page[page.index("/* ---------- TABLET ---------- */"):]
    tab = tab[:tab.index("\n  }\n")]
    assert ".app>aside{display:none}" in tab and "nav-open" not in tab and ".hamb{display:inline-flex}" not in page
    # only the page's sidebar: the Review full card and the App view are <aside> drawers too, and must still open on a phone
    assert not re.search(r"(?m)^\s*aside\s*[,{]", tab), "a bare aside rule hides the full-card drawers"
    assert ".more-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))" in page


def test_every_back_path_counts_as_back():
    js = _script()
    pop = _fn(js, "hbPop(")
    assert "HB.mute++; NAV.back++;" in pop and "finally{ HB.mute--; NAV.back--; }" in pop
    assert "if(!_rvKeep&&!REFRESH_SILENT&&!SP.keep&&!HUB.hold) navLand();" in _fn(js, "show(")
    assert _fn(js, "hubExit(").endswith("navBack(()=>hubRestore(to)); }")
    for f in ("ecAppUndo", "ecAllApps", "bBack", "bBackToApp", "uniBack", "actBack", "valBack"):
        assert "navBack(" in _fn(js, f + "("), f
    assert "function hubHome(){ navSib(()=>hubGo(APP,HUB.inHub?'overview':HUB.tab)); }" in js
    assert "function hubTab(t){ navSib(()=>hubGo(APP,t)); }" in js
    assert "HUB.nav=true; navSib(()=>show(p)); }" in _fn(js, "hubNavPage(")
    load = _fn(js, "load()")
    assert load.index("const navY0=navPeek();") < load.index("_navRestore();") < load.index("hubReady();") < load.index("navBoot(navY0);")
    assert "vk:navVK()" in _fn(js, "_navSave(")
    assert "history.scrollRestoration='manual'" in _fn(js, "navWire(")


def test_files_revalidate_not_redownload():
    js = _script()
    assert len(re.findall(r"\?t=['\"]\s*\+\s*Date\.now\(\)", js)) == 1      # only loadDashboardData's own custom-URL fallback
    assert 'const bust="?t="+Date.now();' in _fn(js, "loadDashboardData(")
    assert "cache:mode||'no-cache'" in _fn(js, "fetchGzJson(")
    assert "opt=opt||{cache:'no-cache'};" in _fn(js, "dfetch(")


def test_page_markup_and_css():
    page = _page()
    head = page[:page.index("</head>")]
    assert "<script>try{if(sessionStorage.getItem('iq-sp'))document.documentElement.classList.add('nosp');else sessionStorage.setItem('iq-sp','1')}catch(e){}</script>" in head
    assert "html.nosp #splash{display:none!important}" in page
    assert "html{touch-action:manipulation}" in page and ".nwl{white-space:nowrap}" in page
    assert ".botbar:not(:has(.tabbtn.active)) .tb-more{color:var(--cyan)}" in page
    bot = page[page.index('<nav class="botbar"'):page.index("</nav>", page.index('<nav class="botbar"'))]
    assert "review" not in bot.replace('id="tab-review"', "")                # Review lives in More; its count rides on More
    assert bot.count('class="tabbtn tb-more"') == 1 and 'id="tab-review"' in bot[bot.index("tb-more"):]
    phone = page[page.index("@keyframes navIn"):]
    assert "body.navanim main{overflow-x:clip}" in phone[:phone.index("prefers-reduced-motion")]
    rm = phone[phone.index("@media(prefers-reduced-motion:reduce)"):]
    assert ".screen.nav-in,.screen.nav-under{animation:none}" in rm[:200] and ".prs{transform:none!important}" in rm[:200]
    assert "openStore(" not in page and 'class="applink"' not in page   # the name itself never opens the Play Store
