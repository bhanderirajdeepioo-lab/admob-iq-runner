"""All companies (plan 3b, stage 1 "join core"), the page side. tests/all_join_frontend.js runs the page's own script
(frontend/index.html's largest <script>, after `node --check`) in a node vm with a scripted fetch that serves each company's
tree the way the owner host does (the root at "/", a partner at "/t/beta/"), and reports what the All page (/t/all/) did:
  * N1: every company's dashboard joined by its class table (rows, maps, sums, min/max, versions, per-company, root);
  * the schema guard: a dashboard key with no class is a red line, never joined silently (C-A17);
  * N2 router: per-app files from their own company, unit-only files per company in its own cache, never /t/all/<file> (C-A18);
  * N3: the same app name in two companies gets " · <company>" in the later one, look-alikes too; CO[i] never written (C-A15);
  * N6: the build key joins every company's, the chip shows the oldest with each company's age on hover;
  * N7: an account in two trees counts only in its D1 owner's tree, with a line (C-A20, first half);
  * a company 404 / 500 / old / failing on a refresh: its line, the rest still shows (C-A19);
  * only the root company: All's DATA is the root page's plus all_key, every lazy file the same (C-A1);
  * the dropdown has All on top, nothing read-only, every tab opens on All as on the root page (C-A16, automatic part);
  * D21b: a company whose build has no data yet (the engine's own empty dashboard) is one line and out of the join; its build
    problems stay on the red banner (C-U13).
Synthetic data only: the harness makes its companies up; the tabs check also runs on the engine's own mock build (built here
in a temp folder). QA_SITE (when set) is read by the harness for its dashboard's key paths only. Skipped where node is not
installed."""

import json
import os
import re
import shutil
import subprocess
from datetime import date

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")
P1, P2, P3 = ("pub-" + str(d) * 10 for d in (1, 2, 3))   # the made-up AdMob accounts (built at run time: no pub-<digits> literal)
KEY_A1 = "80cecd83065c"   # sha1(f"ca-app-{P1}~101")[:12], the made-up root app's file key


@pytest.fixture(scope="module")
def rep(tmp_path_factory):
    from admob_iq import build_static
    tmp = tmp_path_factory.mktemp("allj")
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as f:
        js = max(re.findall(r"<script>(.*?)</script>", f.read(), re.S), key=len)
    path = str(tmp / "app.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(js)
    subprocess.run([NODE, "--check", path], check=True, capture_output=True)
    build_static.build(out_dir=str(tmp / "site"), data_dir=str(tmp / "data"), today=date(2026, 7, 23), mode="mock")
    from admob_iq.api.dataservice import empty_dashboard   # C-U13: the engine's own "no data yet" dashboard
    with open(tmp / "empty.json", "w", encoding="utf-8") as f:
        json.dump(empty_dashboard(1), f)
    out = subprocess.run([NODE, os.path.join(ROOT, "tests", "all_join_frontend.js"), path, str(tmp / "site" / "dashboard.json.gz"), str(tmp / "empty.json")],
                         check=True, capture_output=True, text=True, timeout=300)
    r = json.loads(out.stdout)
    assert r["errors"] == [], r["errors"]
    return r


def texts(lines):
    return [x["t"] for x in lines]


@pytest.mark.check("C-A1")
def test_only_the_root_company_all_is_the_root_page_and_every_lazy_file_the_same(rep):
    r = rep["one_company"]
    assert r["same"] and r["same_as_file"], "All's DATA (minus all_key) = the root page's = the root's file"
    assert r["key"] == "alpha@2026-11-30T10:00:00+00:00"
    assert r["lazy_same"], "per-app, portfolio, unit-only and plain files: the same answer as on the root page"
    assert r["lines"] == []
    paths = [u.split(" ")[1].split("?")[0] for u in r["fetched"]]
    assert paths == ["/api/me", "/dashboard_new.json.gz", "/dashboard.json.gz", f"/value_{KEY_A1}.json.gz", "/cpi.json.gz", "/adunit_country_daily.json.gz",
                     "/mediation_daily.json", "/selected_apps.json", "/review/index.json"], "the root's files by their absolute path"


def test_the_root_in_parts_joins_the_same(rep):
    assert rep["root_in_parts"] == {"same": True, "asked": ["/dashboard_new.json.gz", "/t/beta/dashboard.json.gz"]}


def test_two_companies_join_by_class(rep):
    r = rep["two_companies"]
    assert r["co"] == [{"id": "alpha", "st": "ok", "base": ""}, {"id": "beta", "st": "ok", "base": "/t/beta"}]
    assert r["apps"] == r["placements"] == r["cat"] == ["Calc", "Bob's Notes", "Calc · Beta Demo", "Bob’s Notes · Beta Demo", "Weather"]
    assert r["kpis"]["apps"] == 5 and r["kpis"]["accounts"] == 2
    assert r["kpis"]["revenue"] == 9, "a never-read key keeps the first company's value"
    assert r["alerts_counts"] == {"critical": 2, "warning": 5, "watch": 0}
    assert r["active_counts"] == {"apps": 5, "ret": {"whole": 5}}, "sums go deep"
    assert r["gen"] == "2026-11-30T09:30:00+00:00", "the chip's build = the oldest company's"
    assert r["key"] == r["med_build"] == "alpha@2026-11-30T10:00:00+00:00|beta@2026-11-30T09:30:00+00:00"
    assert r["chip"]["title"].split("\n")[0].startswith("Alpha Demo: ") and r["chip"]["title"].split("\n")[1].startswith("Beta Demo: ")
    assert r["today"] == "2026-11-30" and r["health"] == "amber"
    assert r["issues"] == [["warning", "2 placement(s) with invalid-traffic risk"]], "N18: one IVT line, the companies' counts added"
    assert r["unlinked"] == {"d0": "2026-11-01", "inr": [1, 12, 23, None]}, "unlinked spend summed by date; a null day stays null"
    assert r["faults"] == [{"kind": "step", "steps": [{"name": "be guard", "error": "DataWarning"}, {"name": "Alpha Demo: gads fetch", "error": "KeyError"}]}]
    assert r["asset_v"] == "ava|avb" and r["studio"] == {"file": "active_studio.json.gz", "v": "sta|stb"}
    assert r["is_demo"] is False and r["report_tz_label"] == "Asia/Calcutta (IST)" and r["usd_inr"] == 88
    assert r["co_of"] == [1, 1, 1, 1, 0, 1, 0], "unit id, app id, name, file key, root unit, an unknown app of beta's account, unknown"
    assert r["co_same"] == [True, True]
    assert texts(r["lines"]) == ['Beta Demo: 2 app ke naam doosri company jaise the — inke aage " · Beta Demo" laga diya']


@pytest.mark.check("C-A15")
def test_same_and_look_alike_names_get_the_later_company_and_go_away_with_the_clash(rep):
    r = rep["names"]
    want = ["Calc", "Bob's Notes", "Calc · Beta Demo", "Bob’s Notes · Beta Demo", "Weather"]
    for k in ("apps", "cat", "cd", "floor", "active", "bqu"):
        assert r[k] == want, k
    assert r["name_co"] == [0, 1, 0, 1]
    assert r["co_same"] == [True, True], "CO[i] is exactly as parsed after the rename"
    assert r["lazy_url"] == "GET /t/beta/value_13a65448973e.json.gz?v=1" and r["lazy"]["app"] == "Calc · Beta Demo"
    assert r["next"] == {"apps": ["Calc", "Bob's Notes", "Calc Pro", "Notes Two", "Weather"], "lines": []}


@pytest.mark.check("C-A17")
def test_schema_guard_a_key_with_no_class_is_a_red_line(rep):
    r = rep["guard"]
    assert sorted(texts(r["red"])) == ["All: active.zz_sub ka jod tay nahi", "All: kpis.zz_k ka jod tay nahi", "All: zz_new ka jod tay nahi"]
    assert all(x["red"] for x in r["red"])
    assert (r["zz_new"], r["zz_sub"], r["zz_k"]) == (7, 2, 1), "the value of the one company that has it"
    assert r["clean"] == [] and r["mock"] == [], "every key of the synthetic and the engine's mock dashboards has a class"


@pytest.mark.check("C-A17")
@pytest.mark.skipif(not os.environ.get("QA_SITE"), reason="QA_SITE not set")
def test_schema_guard_every_key_of_the_real_build_has_a_class(rep):
    assert rep["guard"]["site"] == [], rep["guard"]["site"]


@pytest.mark.check("C-A18")
def test_router_files_from_their_own_company_units_in_their_own_cache_never_t_all(rep):
    r = rep["router"]
    assert [(s["uco"], s["geo_same"], s["windowed"], s["daily_same"]) for s in r["seq"]] == [("alpha", True, True, True), ("beta", True, True, True), ("alpha", True, True, True)]
    assert [u.split("?")[0] for u in r["acd_gets"]] == ["GET /adunit_country_daily.json.gz", "GET /t/beta/adunit_country_daily.json.gz"], "each company's file once"
    assert [u.split("?")[0] for u in r["bd_gets"]] == ["GET /baseline_daily.json.gz", "GET /t/beta/baseline_daily.json.gz"]
    assert r["keyed"] == {"Calc@" + P1: f"GET /value_{KEY_A1}.json.gz?v=1", "Calc@" + P2: "GET /t/beta/value_13a65448973e.json.gz?v=1"}
    assert r["unknown"] == "rejected" and [u.split("?")[0] for u in r["unknown_tries"]] == ["GET /value_ffffffffffff.json.gz", "GET /t/beta/value_ffffffffffff.json.gz"]
    assert "All: value_ffffffffffff.json.gz kisi company me nahi mila" in texts(r["lines"])
    assert r["selected"] == {"accounts": {P1: [f"ca-app-{P1}~101"], P2: [f"ca-app-{P2}~201"]}}
    assert r["race"] == {"in_view": "alpha", "view_acd": True, "beta_acd": True}, "a late load lands in its own company's copy"
    assert r["fallback"] == {"gets": ["GET /t/beta/baseline_daily.json.gz", "GET /t/beta/baseline_daily.json"], "in_view": "alpha", "view_bd": True, "beta_bd": True}, \
        "the .json fallback, started after the view moved on: still the asking company's file, into its copy"
    assert r["t_all"] == []


@pytest.mark.check("C-A19", "C-U9")
def test_a_failing_or_old_company_is_a_line_and_the_rest_still_shows(rep):
    r = rep["failures"]
    assert r["s404"] == {"apps": ["Calc", "Bob's Notes"], "lines": [{"red": False, "t": "Beta Demo: abhi data nahi bana", "id": "beta"}]}
    # D27 (C-U9): with the partner + user lists in (asked on every load, quietly), the line names beta's next step
    s = r["s404step"]
    assert s["lines"] == [{"red": False, "t": "Beta Demo: abhi data nahi bana", "id": "beta"}]
    assert sorted(x.split(" ", 1)[1].split("?")[0] for x in s["asked"]) == ["/api/admin/tenants", "/api/admin/users"], s["asked"]
    assert '<div class="banner dcheck">⚠️ Beta Demo: abhi data nahi bana — User add karein</div>' in s["html"], s["html"]
    # the 5-minute refresh (same page): the lists are asked again and the line moves on (a user logged in → the Connect step)
    a = r["s404again"]
    assert sorted(x.split(" ", 1)[1].split("?")[0] for x in a["asked"]) == ["/api/admin/tenants", "/api/admin/users"], a["asked"]
    assert '<div class="banner dcheck">⚠️ Beta Demo: abhi data nahi bana — AdMob Connect baaki</div>' in a["html"], a["html"]
    assert r["s500"] == {"apps": ["Calc", "Bob's Notes"], "lines": [{"red": True, "t": "Beta Demo: data load nahi hua (500) — All ke total Beta Demo ke bina hain"}]}
    assert texts(r["net"]["lines"]) == ["Beta Demo: data load nahi hua (network) — All ke total Beta Demo ke bina hain"]
    assert texts(r["bad"]["lines"]) == ["Beta Demo: data load nahi hua (format) — All ke total Beta Demo ke bina hain"]
    assert r["body"] == {"apps": ["Calc", "Bob's Notes"], "lines": [{"red": True, "t": "Beta Demo: data load nahi hua (network) — All ke total Beta Demo ke bina hain"}]}, \
        "a download cut off mid-way: that company's line, the rest still shows"
    assert r["old"]["html"] == '<div class="banner fault">⚠️ Beta Demo ka data 200 min purana</div>'
    f = r["refresh"]
    assert f["apps"] == ["Calc", "Bob's Notes", "Calc · Beta Demo", "Bob’s Notes · Beta Demo", "Weather"] and f["same_key"] and f["st"] == ["ok", "old"]
    assert re.fullmatch(r"Beta Demo: purana data \(\d\d:\d\d IST\) — naya load nahi hua \(500\)", texts(f["lines"])[0])
    assert r["lazy"] == {"by_app": ["Calc"], "lines": [{"red": True, "t": "Beta Demo: mediation_daily.json load nahi hua — ye hissa Beta Demo ke bina"}]}
    assert r["all_fail"] == "all" and "Data load nahi ho paya" in r["all_fail_note"]


@pytest.mark.check("C-A20")
def test_a_moved_account_counts_only_in_its_owners_tree_with_a_line(rep):
    r = rep["moved"]
    o = r["owned"]
    assert o["cat"] == o["cd"] == o["bqu"] == ["Calc", "Weather", "Moved App"], "the moved app once, from its owner's (beta's) tree"
    assert (o["units"], o["active"], o["cpi"]) == (1, 1, 1)
    assert o["known"] == [P1, P2, P3]
    assert texts(o["lines"]) == ["Alpha Demo: 1 apps yahan se nahi jode — inka AdMob account doosri company ke data me bhi hai (wahan se dikh rahe hain)"]
    assert (o["kpis"]["apps"], o["kpis"]["accounts"]) == (3, 3), "the Apps · Accounts tile counts the moved app and its account once"
    assert o["alerts_counts"] == {"critical": 2, "warning": 2, "watch": 0} and o["alerts"] == ["Calc", "Weather"], "the dropped app's alert leaves the badge too"
    assert o["co_same"] and (o["app_co"], o["key_co"]) == (1, 1)
    n = r["no_d1"]
    assert n["cat"] == ["Calc", "Moved App", "Weather"] and n["lines"][0]["red"]
    assert "owner pata nahi chala" in n["lines"][0]["t"]
    b = r["owner_not_built"]
    assert b["cat"] == ["Calc", "Moved App", "Weather"]
    assert b["lines"][0] == {"red": False, "t": f"AdMob account {P3} gamma ka hai par uske data me abhi nahi — Alpha Demo ka purana data dikh raha hai"}
    assert b["lines"][1]["t"].endswith("; Alerts ki ginti me inke kuchh alerts abhi bhi ho sakte hain (us company ki list sirf top 1)"), \
        "a tree whose alert list is cut (counts > items): the line says its count may still hold the dropped app's alerts"


@pytest.mark.check("C-A16")
def test_all_on_top_nothing_read_only_and_every_tab_opens_as_on_the_root_page(rep):
    r = rep["tabs"]
    assert r["mock"], "the engine's mock build was used"
    assert r["tpick"].startswith('<option value="/t/all/" selected>All companies</option>')
    assert r["ro"] is False and r["tabs_off"] == 0
    root, al = r["root"], r["all"]
    assert len(root["res"]) == len(al["res"]) == 20
    assert set(root["res"].values()) == {"ok"}, root["res"]
    assert al["res"] == root["res"], "every tab, reco and settings open on All as on the root page"
    for x in (root, al):
        assert x["boot"] is None and x["note"] == "" and x["last_build"] and not x["ro"]
        assert x["dikkat"] is False, "no 'Server me dikkat' anywhere"
        assert x["t_all"] == []
    assert al["data"] == 2 * root["data"] and al["apps_shown"] == 4
    syn = r["all_syn"]
    assert set(syn["res"].values()) == {"ok"}, syn["res"]
    for x in (al, syn):   # the tabs joined their lazy files (each company's), and no join or load fault came up
        assert {"/t/beta/selected_apps.json", "/t/beta/account_names.json", "/t/beta/mediation_daily.json"} <= set(x["lazy_joined"]), x["lazy_joined"]
        assert not [t for t in x["lines"] if "jod tay nahi" in t] and x["red"] == [], x["lines"]
    assert r["all_apps"] == ["Puzzle Blast", "Photo Editor Pro", "Puzzle Blast · Beta Demo", "Photo Studio"]


# ── stage 2: per-company semantics (N4 windows, N5 money, N8 unmatched spend, N9-N20) ─────────────────────────────────
@pytest.mark.check("C-A2")
def test_root_and_its_rekeyed_copy_sums_double_rows_same_pooled_numbers_own(rep):
    r = rep["ca2"]
    k, a = r["sum"], r["sum"]["a"]
    assert k["kpis"]["apps"] == 2 * a[0]["apps"] and k["kpis"]["accounts"] == 2 * a[0]["accounts"], "SUM paths = 2x"
    assert k["alerts"] == {x: 2 * v for x, v in a[1].items()}
    if a[2]:
        assert k["active"]["apps"] == 2 * a[2]["apps"]
    assert r["rows_same"] and r["maps_same"], "every per-app row / map entry byte-same as its company's"
    assert r["gen"] == r["gen_want"], "the chip = the oldest company"
    assert r["real"] == bool(os.environ.get("QA_SITE")), "the live root when QA_SITE is set, else the engine's mock"
    p = r["pooled"]
    assert p["b_ctx"] == p["want_b"] and p["b_app"] == p["want_b"], "the copy's app reads the copy's pooled numbers (allAt / the app in view)"
    assert p["a_ctx"] == p["want_a"], "the root's app reads the root's"
    assert r["valH"][0] == 60, "value horizon: the row's own company's"
    assert json.loads(r["lazy_pooled"]) == [[2, 2, 2], [1, 1, 1]], "f4c / lateness / bench of the app's own company"
    roi = r["roi"]
    assert roi["life"] == [["2026-11-01", 2, 4, 6], ["2026-11-02", 10, 20, 30], ["2026-11-03", 10, 20, 30], ["2026-11-23", 200, 0, 0]], \
        "life summed by date; each company to its own till: alpha's live 22 Nov (beta's settled day) left out, the shared live day kept"
    assert roi["till"] == "2026-11-22" and roi["ccy"] is None, "the newest till (every company's settled days); N11: as billed only when every company is in one currency"
    assert "Install value lifetime P/L: har company apne pakke din tak — Alpha Demo 21 Nov, Beta Demo 22 Nov" in r["lines"]
    assert roi["mix"] == {"adm": {"2026-11": 10}, "m": {"2026-11": {"a": 2}}, "sp": {"2026-11": [2, 4]}, "till": "2026-11-21"}
    assert roi["months"] == [["2026-11", 2, 4, [2, 4], 6, 8, 10]] and roi["apps"] == ["x1", "x2"]
    d = r["ded"]
    assert d["dates"] == ["2026-11-26", "2026-11-27", "2026-11-28"], "AXIS: the union date list"
    assert d["data"] == {"u1": [[1, 5, 4], [2, 7, 6]], "u2": [[0, 5, 4], [2, 7, 6]]}, "each company's rows re-indexed onto it"
    assert not [x for x in r["lines"] if "jod tay nahi" in x], r["lines"]


def _days(w):
    """A window's first … last day as the page writes it: "28 Nov" / "22 Nov–28 Nov" (this world's year: no year)."""
    md = lambda d: "%d %s" % (int(d[8:]), "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(d[5:7]) - 1])
    return md(w[0]) if w[0] == w[1] else md(w[0]) + "–" + md(w[1])


@pytest.mark.check("C-A14")
def test_money_and_windows_per_company_utc8_partner_own_month_rate_non_inr_ads(rep):
    r = rep["ca14"]
    P = r["P"]
    A, B, L = P["/"], P["/t/beta/"], P["/t/all/"]
    near = lambda x, y: abs(x - y) <= 1e-6 * max(1, abs(x), abs(y))
    for key in [k for k in L if k.endswith("_USD") or k.endswith("_INR")]:
        a, b, l = A[key], B[key], L[key]
        own = lambda m, i: a[m][i] if i in a[m] else b[m][i]
        assert all(near(l["uctx"][i], own("units", i)) for i in l["uctx"]), (key, "an app's number = its company page's")
        assert all(near(l["spend"][n], own("spend", n)) for n in l["spend"]), (key, "spend per app = its page's")
        assert all(near(l["cv"][n], own("cv", n)) for n in l["cv"]), (key, "kS per company: non-INR Ads company as on its page")
        assert near(l["tot"], a["tot"] + b["tot"]) and near(l["dw"], a["dw"] + b["dw"]), (key, "All total = each company's own window, added")
        assert near(l["dws"], a["dws"] + b["dws"]) and near(l["dwn"], a["dwn"] + b["dwn"])
        if key.endswith("_USD"):
            assert all(near(l["units"][i], own("units", i)) for i in l["units"]), (key, "$ view: All apps rows = the company pages")
        # D32: a 1–1 tie → the first company's own label (Alpha's) + only Beta's days (the UTC-8 partner is a day behind)
        assert a["win"] != b["win"] and l["lbl"] == a["lbl"] + " · Beta Demo: " + _days(b["win"]), (key, "the label: Alpha's + Beta's dates")
    assert L["fx_b"] == B["fx_page"] and L["fx_a"] == A["fx_page"], "a partner's own 💱 month: its app's ₹ = its page's"
    assert "Beta Demo: Oct 2026 ka ₹ rate alag — All apps ke ₹ total me Alpha Demo ka rate, app kholne pe uska apna" in r["lines"]
    assert "Beta Demo (America/Los_Angeles): 29 Nov abhi chal raha hai, 13:30 IST pe poora" in r["html"], "the open day: an amber line"
    assert r["end"] == "13:30 IST"


def test_last_year_of_a_company_that_began_later_is_a_dash(rep):
    r = rep["years"]
    assert r["last"] == [["$5", "$5.00"], ["—", "—"]], r
    assert all(x[0].startswith("$") for x in r["year"]) and len(r["year"]) == 2
    # the app cards: each on its own company's days
    assert r["lastc"] == [["$5.00", "Revenue", "$5.00", "eCPM"], ["—", "Revenue · is range me data nahi", "—", "eCPM"]], r
    assert len(r["yearc"]) == 2 and all(c[0].startswith("$") and c[1] == "Revenue" for c in r["yearc"])


@pytest.mark.check("C-U20")
def test_companies_on_different_days_one_label_and_only_the_others_days(rep):
    # D32 (owner, 8 Dec: "itna lamba lamba sab company ka likhna jaruri nhi"): the label most companies with data share, as on
    # one company's page, + only the other companies' "name: days" — never every company's whole label
    r = rep["cu20"]
    assert r["two_one"] == ["Today · 8 Dec · live · Gamma: 7 Dec", "8 Dec · live · Gamma: 7 Dec"]
    assert r["one_two"] == ["Today · 7 Dec · live · Alpha: 8 Dec", "7 Dec · live · Alpha: 8 Dec"]           # most companies: 7 Dec
    assert r["tie"] == ["9 Nov–8 Dec · 30d · Gamma: 8 Nov–7 Dec"] * 2                                  # 1–1: the first (Alpha)
    assert r["empty"] == ["Today · 8 Dec · live · Gamma: is range me data nahi", "8 Dec · live · Gamma: is range me data nahi"]
    # two companies without data in the range never make the label: the one with data does
    assert r["most_empty"] == ["Today · 8 Dec · live · Beta: is range me data nahi · Gamma: is range me data nahi",
                               "8 Dec · live · Beta: is range me data nahi · Gamma: is range me data nahi"]
    assert r["same"] == ["", ""]                                                                         # one company's label


@pytest.mark.check("C-A20")
def test_unmatched_spend_another_company_spends_on_is_not_counted_twice(rep):
    r = rep["ca20b"]
    assert r["kept"] == ["com.203", "com.999"], "same store + same Ads account → dropped; another account / no such app → kept"
    assert (r["usd"], r["dated"]) == (700, 602), "the dropped row's daily / daily_dated left out of the totals"
    assert "Alpha Demo: 1 Google Ads app ka spend doosri company me usi app pe juda hai — \"match nahi\" spend me do baar nahi gina" in r["lines"]
    assert r["a_same"], "CO[i] untouched"


@pytest.mark.check("C-A20", "C-P15")
def test_an_owner_mcc_campaign_is_matched_by_its_campaign_id_not_counted_twice(rep):
    """D26: the partner's copy shows account "owner-1" (via): the root's unmatched app with the same campaign id is the
    same spend (dropped); a different campaign stays, even when both companies' copies say "owner-1"."""
    r = rep["ca20c"]
    assert r["kept"] == ["com.203"] and (r["usd"], r["dated"]) == (700, 602)
    assert "Alpha Demo: 1 Google Ads app ka spend doosri company me usi app pe juda hai — \"match nahi\" spend me do baar nahi gina" in r["lines"]


@pytest.mark.check("C-A2")
def test_studio_files_on_one_span_and_the_older_days_file(rep):
    r = rep["studio"]
    assert r["rt"] == [True] * 4, "the series code round trip"
    assert r["meta"] == {"S": "2026-11-19", "E": "2026-11-27", "n": 9, "H0": "2026-11-01", "gen": "g1|g2", "bandDays": 4, "apps": 3, "today": "2026-11-30"}
    assert r["ia1"] == {"nw": [9] + list(range(10, 18)), "a1": [-18] + list(range(0, 8)), "pre": [7, 8], "lo": [None, 1, 2, 3]}, "a later start: its day from pre / the older file"
    assert r["ib1"] == {"nw": list(range(20, 28)) + [None], "lo": [1, 2, 3, None]}, "an earlier end: an empty day behind"
    assert r["alerts"] == [0, 1] and r["noga"] == ["n1", "n2"]
    assert r["hist"] == {"S": "2026-11-01", "n": 18, "gen": "g1|g2", "ia1": 18, "ib1": [None] + list(range(200, 217)), "ib1lo": [None, 9]}
    assert "Beta Demo: active_studio.json.gz ka today 2026-11-31 — All me 2026-11-30" in r["lines"]


# ── stage 3: stores and writes (design §5 "Kept") ──────────────────────────────────────────────────────────────────────
KA1, KA2 = "80cecd83065c", "31f696453670"   # sha1(app id)[:12] of the made-up root apps (= their Review card keys)


@pytest.mark.check("C-A11")
def test_review_all_companies_cards_in_one_list_in_day_order_studio_valid(rep):
    r = rep["ca11"]
    assert r["idx"]["open_day"] == "2026-11-30" and r["idx"]["go_live"] == "2026-11-28" and r["idx"]["on"] == "alpha,beta"
    assert [(d["d"], d["apps"], d["top"], d["small"]) for d in r["idx"]["days"]] == [("2026-11-28", 2, 1, 0), ("2026-11-29", 3, 1, 1), ("2026-11-30", 5, 2, 1)], "days by date, counts added"
    card = "2026-11-30T03:00:00Z|2026-11-30T03:30:00Z"
    assert r["idx"]["studio"] == {"file": "review/studio/2026-11-30.json.gz", "v": "va.vb", "card": card}
    # review/day.py's order over both companies: a new red first, then red by k7; fine by k7; small
    assert r["doc"]["apps"] == ["Calc · Beta Demo", "Calc", "Bob’s Notes · Beta Demo", "Bob's Notes", "Weather"]
    assert r["doc"]["order"]["top"][1] == KA1 and r["doc"]["order"]["ok"][1] == KA2
    assert r["doc"]["counts"] == {"apps": 5, "attn": 2, "ok": 2, "small": 1, "nb": 1, "red": 2, "amber": 0, "failed": 0}
    assert r["doc"]["how"] == "Sab 5 apps review hote hi Summary khulta hai." and r["doc"]["built_at"] == card
    s = r["studio"]
    assert s["apps"] == [["Calc · Beta Demo", "top", 0, 1], ["Calc", "top", 1, 2], ["Bob’s Notes · Beta Demo", "ok", 0, 3], ["Bob's Notes", "ok", 1, 4], ["Weather", "small", 0, 5]], "grp / gi / rank renumbered"
    assert s["valid"] and s["same_as_doc"] and s["card"] == card and s["counts"] == {"apps": 5}
    assert s["file_gets"] == ["/review/studio/2026-11-30.json.gz?v=va", "/t/beta/review/studio/2026-11-30.json.gz?v=vb"], "each company's own file at its own version"


@pytest.mark.check("C-A11")
def test_review_state_from_every_store_and_each_click_to_its_cards_company(rep):
    r = rep["ca11"]
    st = r["state"]
    assert st["gets"] == ["alpha me", "beta me", "alpha day", "beta day", "alpha calendar", "beta calendar"], "one request per company store"
    assert st["notes"] == [[1024, "alpha note"], [1025, "beta note"]] and st["flags"] == [1024, 1025], "the same store ids never collide"
    assert st["rev"] == 11 and st["w"] == {"0": True, "1": True} and st["kal"] == 2 and st["log"] == [1, 0], "log newest first across stores"
    assert st["cal"]["2026-11-30"] == {"rev": 4, "kal": 2, "flag": 0, "notes": 2, "people": 1}, "calendar counts added; people: the most of any store (one reviewer in two stores is one)"
    assert r["can"] == [True, True]
    assert all(x["method"] == "POST" for x in r["writes"])
    w = [(x["store"], x["sub"], x["t"], x["body"].get("act"), x["body"].get("note_id"), x["body"].get("flag_id"), x["body"].get("apps")) for x in r["writes"]]
    assert w == [("beta", "action", "beta", "ok", None, None, None), ("alpha", "action", None, "kal", None, None, None),
                 ("beta", "action", "beta", "note_edit", 1, None, None), ("alpha", "action", None, "unflag", None, 1, None),
                 ("beta", "decide", "beta", None, None, 1, None), ("alpha", "action", None, "bulk_ok", None, None, [KA2]),
                 ("beta", "action", "beta", "bulk_ok", None, None, ["3dcf0e1166be", "10a619787341"])], \
        "the card's company with its ?t= (the root: none); note / flag ids sent as the store's own; a bulk split per company"
    assert r["w1"] == {"notes": [2 * 1024 + 1], "flags": [3 * 1024 + 1]} and r["decide_flag"] == 1025, "answers mapped back to All's ids"
    assert r["bulk"] == {"changed": [KA2, "3dcf0e1166be", "10a619787341"], "states": 3}
    assert r["e2e"] == {"keys": 5, "w": '{"0":true,"1":true}', "err": None}, "the Review tab loads end to end on the All page"
    assert r["t_all"] == [], "no Review request ever carries t=all"


@pytest.mark.check("C-A11")
def test_review_one_store_failing_turns_off_only_its_cards_and_a_not_started_company_is_a_line(rep):
    f = rep["ca11"]["fail"]
    assert f["ok"] and f["w"] == {"0": True, "1": False} and f["notes"] == 1
    assert f["can"] == [True, False], "only the failing company's cards are read-only"
    assert f["lines"] == ["Beta Demo: Review buttons abhi band (server se nahi jude) — uske cards sirf dekh sakte hain"]
    n = rep["ca11"]["not_started"]
    assert n["ok"] and n["days"] == ["2026-11-28", "2026-11-30"]
    assert n["lines"] == ["2 me se 1 companies ka Review abhi shuru nahi (Beta Demo)"]


@pytest.mark.check("C-A12")
def test_marks_every_store_and_alls_own_star_scoped_each_write_to_its_store(rep):
    r = rep["ca12"]
    assert r["gets"] == [None, "beta", "all"], "every company store (the root without t) + All's own"
    assert len(set(r["ids"])) == 5, "ids never collide"
    assert r["for_a1"] == ["a1", "all-star", "a-star"] and r["for_b3"] == ["b3", "all-star", "b-star"], "a company's '*' only on its own apps, All's '*' on every app"
    assert r["label"].endswith("Beta Demo apps")
    assert all(x["method"] == "POST" for x in r["writes"])
    w = [(x["store"], x["t"], x["sub"], x["body"].get("app_id"), x["body"].get("id")) for x in r["writes"]]
    assert w == [("beta", "beta", "", f"ca-app-{P2}~203", None), ("all", "all", "", "*", None), ("alpha", None, "", f"ca-app-{P1}~102", None),
                 ("beta", "beta", "/delete", None, 1), ("all", "all", "/delete", None, 1)], "B's app → B; '*' → All's own; delete → the row's store, its own id"
    assert r["add_b"] == {"id": 9 * 1024 + 1, "s": 1, "n": 6}
    assert r["fail"]["names"] == ["a1", "a-star", "all-star"], "a failing store: only its rows out"
    assert r["fail"]["lines"] == ["Beta Demo: 📌 saved dates abhi nahi mil paye — uske 📌 abhi nahi dikh rahe"]
    assert all(u.split(" ")[1].startswith("/api/marks") for u in r["t_all"]), "t=all only on marks (All's own '*' store)"


@pytest.mark.check("C-A12")
def test_levels_every_company_store_act_to_the_apps_company_undo_to_the_refs_store(rep):
    lv = rep["ca12"]["lv"]
    assert lv["gets"] == [None, "beta"] and lv["acts"] == ["a-aaa@0", "a-bbb@1"] and lv["off"] == "{}" and lv["can_b"]
    assert lv["writes"] == [{"store": "beta", "method": "POST", "t": "beta", "act": "auto", "ref": None}, {"store": "beta", "method": "POST", "t": "beta", "act": "undo", "ref": "a-bbb"},
                            {"store": "alpha", "method": "POST", "t": None, "act": "auto", "ref": None}, {"store": "alpha", "method": "POST", "t": None, "act": "undo", "ref": "a-aaa"}]
    assert sorted(lv["after"]) == ["a-aaa@0", "a-bbb@1", "a-newalpha@0", "a-newbeta@1"], "a store's answer replaces only its own part"
    f = lv["fail"]
    assert f["acts"] == ["a-aaa"] and f["off"] == '{"1":"no"}' and not f["can_b"] and f["can_a"], "a failing store: only its apps' buttons off"
    assert f["lines"] == ["Beta Demo: CPI levels abhi nahi mil paye — uske apps pe level buttons band"]


@pytest.mark.check("C-A13")
def test_settings_saves_from_all_only_the_changed_companys_file_through_its_own_t(rep):
    r = rep["ca13"]
    assert r["joined_name"] == "Calc · Beta Demo", "beta's own app name is shown with its N3 suffix in All"
    ops = lambda *o: {"v": 1, "ops": [{"path": p, "value": v} for p, v in o]}   # main's save format: only the change (audit fix 2)
    assert r["acc"] == [{"t": "beta", "file": "account_names", "content": ops(([P2], "Beta renamed"))}], "only beta's file, only its account"
    assert r["app"] == [{"t": "beta", "file": "app_names", "content": ops(([f"ca-app-{P2}~202"], "Notes Pro"))}], "the N3 suffix never written back"
    assert r["appr"] == [{"t": None, "file": "approved_ranges", "content": ops((["placements", f"ca-app-{P1}/1011", "metrics", "ctr", "range"], [0, 3]))}], \
        "the root: no t; no other company's units"
    assert r["sel"] == [{"t": "beta", "file": "selected_apps", "content": {"v": 1, "ops": [{"path": ["accounts", P2],     # + the rows it unticks (D17b)
        "value": {"decided": True, "selected": [f"ca-app-{P2}~201", f"ca-app-{P2}~202"]}, "off": [f"ca-app-{P2}~203"]}]}}]
    assert r["fc"] == [{"t": "beta", "file": "forecast_starts", "content": ops(([f"ca-app-{P2}~203"], "2026-11-10"))}], "the app's company's own starts"
    assert r["fx"] == [{"t": "beta", "file": "fx_month", "content": {"v": 1, "op": {"m": "2026-10", "rate": 91.25}}}], "💱: the picked company"
    assert r["none"] == [], "nothing changed: nothing sent"
    assert r["unread"] == [{"t": None, "content": ops(([P1], "Alpha two"))}] and r["unread_ok"] is False, "a file All could not read is never written to"
    assert r["t_all"] == []



@pytest.mark.check("C-A13")
def test_all_with_one_company_built_saves_to_that_companys_own_file_never_t_all(rep):
    r = rep["ca13_one"]
    ops = lambda *o: {"v": 1, "ops": [{"path": p, "value": v} for p, v in o]}
    assert r["root"] == {"alln": 1, "ok": True, "reqs": [{"t": None, "file": "account_names", "content": ops(([P1], "One co"))}]}, \
        "only the root built: the root's own file (no t)"
    assert r["beta"] == {"alln": 1, "ok": True, "reqs": [{"t": "beta", "file": "account_names", "content": ops(([P2], "One co"))}]}, \
        "only a partner built: that partner's own file"
    assert r["none_ok"] is False and r["none_reqs"] == 0, "nothing built: refused, nothing sent"
    assert r["t_all"] == []

# ── fix round 1 ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.check("C-A2")
def test_rerank_lists_are_sorted_again_on_the_join_a_partners_bigger_loss_first(rep):
    r = rep["rerank"]
    assert r["items"] == [500, 50, 40, 30, 20, 10], "alerts by $ loss (lost, else base_rev), every company's together"
    assert r["inc"] == ["b1", "a1", "b0", "a2"] and r["dec"] == ["b2", "a3", "a4"], "movers by change_pct (up: biggest first, down: most negative first)"
    assert r["ra"] == ["rb1", "ra1", "ra2", "rb2"], "out-of-range: warning first, then revenue"
    assert r["attn"] == ["<b>P500</b>", "<b>P50</b>", "<b>P40</b>", "<b>P30</b>"], "Overview's Needs attention: the true top 4 of the union"
    assert r["co_same"], "CO[i] is never written by the sort"


@pytest.mark.check("C-A2")
def test_cpi_list_each_app_on_its_own_companys_final_day_and_an_opened_partner_app_reads_its_own_company(rep):
    r = rep["per_app"]
    assert r["rows"] == {"Calc": ["2026-11-16", "2026-11-29", True], "Weather": ["2026-11-12", "2026-11-25", True]}, \
        "N15: Last 14 days ends on each app's own company's final day (its page's default view)"
    d = r["drill"]
    assert d["open"] and d["acc"] == ["7 accepted"], "the partner app opened from the All apps list: only its own company's agent board"
    assert d["head"] == ["Data till 29 Nov 2026 (final) · Last check 29 Nov, 11:30 IST", "Data till 25 Nov 2026 (final) · Last check 25 Nov, 11:30 IST"]
    assert d["names"] == ["Alpha Demo", "Beta Demo"], "each company's final day, labelled"
    assert any("har app apni company ke final din tak" in t for t in r["lines"])
    f = r["f4"]
    assert f["flag"] == [f"ca-app-{P2}~203"] and f["big"] == "1", "4 forms: each app judged on its own company's gap (the partner's 20%, not the root's 30%)"
    assert f["notes"] == ["<b>Alpha Demo:</b>", "<b>Beta Demo:</b>"] and f["gap"], "the research note and the gap line per company"


@pytest.mark.check("C-A14")
def test_today_ecpm_tile_chart_one_per_company_on_all_apps(rep):
    s = rep["per_app"]["spark"]
    assert s["svgs"] == 2 and s["names"] == ["Alpha Demo", "Beta Demo"], "each company's own points (its minutes, its zone), named"
    assert s["one"] == 1, "an app's company in context: its one chart"


@pytest.mark.check("C-G1")
def test_value_helpers_never_throw_before_the_data_loads(rep):
    assert rep["per_app"]["val_null"] == [90, None]


@pytest.mark.check("C-A19")
def test_a_lazy_files_join_line_stays_through_the_dashboard_refresh(rep):
    assert rep["studio"]["after_refresh"], "the Studio's line stays while its joined data is still the one on screen"


# ── batched fix 1 ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.check("C-A2")
def test_audience_fallback_journey_pools_only_the_rows_own_company(rep):
    r = rep["fix1_portj"]   # rows carry the app id in `id`: days = 1 + 29 x the pooled share
    assert r["beta"] == 1 + 29 * (0.1 * 10 + 0.3 * 30) / 40, "a partner row: only its company's apps"
    assert r["alpha"] == 1 + 29 * 0.5 and r["pooled"] == pytest.approx(1 + 29 * 0.3), "the root's row: its own; no row: every company's"


@pytest.mark.check("C-A2")
def test_not_linked_spend_joined_by_date_usd_count_and_runs_too(rep):
    r = rep["fix1_cpx"]
    assert r["unl"]["d0"] == "2026-11-18" and r["unl"]["inr"] == [10, 20, 31, 42]
    assert r["unl"]["usd"] == pytest.approx([1, 2, 3.1, 4.2]), "$ summed by date like the ₹, onto the joined d0"
    assert r["unl"]["n"] == 5 and r["unl"]["runs"] == [[[2, 3]], [[3, 3]], [[0, 3]], [[2, 3]], [[0, 0]]], "the companies' runs moved onto it"
    assert r["card"].startswith("Not linked spend: ₹103 (5 store ids)") and r["card_usd"].startswith("Not linked spend: $10.30 (5 store ids)"), "₹ and $ say the same thing"
    assert r["one"] == "Not linked spend: ₹3 (2 store ids) — Marketing ROAS me", "one company: as on its page, no note"


@pytest.mark.check("C-A20")
def test_not_linked_card_says_a_shared_ads_account_can_count_twice(rep):
    assert "ek hi Ads account do companies me ho to uska spend do baar aa sakta hai" in rep["fix1_cpx"]["card"]
    assert "ek hi Ads account" not in rep["fix1_cpx"]["one"]


@pytest.mark.check("C-A16")
def test_cpx_tab_renders_when_a_company_has_no_google_ads_data(rep):
    r = rep["fix1_cpx"]
    assert r["nocpi_err"] is None and r["nocpi_rows"] == ["Calc"], "the company with no cpi adds no rows and breaks nothing"
    assert r["nocpi"]["title"] and r["nocpi"]["head"] == ["Data till 29 Nov 2026 (final) · Last check 29 Nov, 11:30 IST"], "its header piece is left out"


@pytest.mark.check("C-A2")
def test_install_value_target_is_each_rows_own_companys(rep):
    r = rep["fix1_val"]
    assert r["loss"][0].startswith("30 din me") and r["loss"][1].startswith("60 din me"), "the pay-loss line: the row's company's target"
    assert "1 of 2" in r["tile"] and r["label"] == "Money back within target", "a 45-day payback is inside beta's 60, outside alpha's 30"
    assert "Alpha Demo 30 din · Beta Demo 60 din" in r["tip"]
    assert r["one"] == "Money back in 60 days", "one target: the plain label"


@pytest.mark.check("C-A14")
def test_ecpm_tiles_each_company_on_its_own_windows_then_added(rep):
    r = rep["fix1_ec"]
    assert f"{r['own']['y'][1]} impr" in r["html"], "Yesterday = alpha's 29 Nov + beta's 28 Nov (beta is a day behind)"
    assert "Alpha Demo: 29 Nov · Beta Demo: 28 Nov" in r["html"] and "Alpha Demo: 23 Nov–29 Nov · Beta Demo: 22 Nov–28 Nov" in r["html"], "the windows named when they differ"
    d = r["rederive"]
    assert d["got"] == pytest.approx(d["want"]) and (d["e"], d["i"]) == (d["we"], d["wi"]), "RE-DERIVE: eCPM = the summed earnings / impressions"


@pytest.mark.check("C-A2")
def test_d0_header_max_dates_and_keep_old_month_are_the_apps_own_companys(rep):
    r = rep["fix1_misc"]
    assert r["max"] == {"till": "2026-11-28", "settled": "2026-11-26", "apps": 4, "want_apps": 4}, "MAX of the companies' dates, active apps summed"
    assert [x["ft"] for x in r["d0"]] == ["2026-11-20", "2026-11-27"], "d0State: the partner app reads its own D0 header"
    assert r["kept"] == ["2026-12", "2026-11"], "Keep old stamps the unit's own company's current month"
    assert r["banner_before"] == [True, True] and r["banner_after"] == [False, False], "and the banner reads it back the same way"


@pytest.mark.check("C-A13")
def test_a_company_added_or_removed_starts_the_page_again_and_co_stays(rep):
    r = rep["fix1_reload"]
    assert r["same"] == {"res": "ok", "reloads": 0}, "the same companies: no reload"
    assert r["moved"] == {"res": "moved", "reloads": 1, "co": "alpha,beta", "co0": "alpha,beta"}, "a new company: reload, CO (the position-keyed caches' key) untouched"


@pytest.mark.check("C-A19")
def test_every_company_failing_mediation_daily_is_a_line_each_and_a_network_failure_sets_medErr(rep):
    r = rep["fix1_med"]
    both = ["Alpha Demo: mediation_daily.json load nahi hua", "Beta Demo: mediation_daily.json load nahi hua"]
    assert r["s500"]["lines"] == both and r["s500"]["empty"], "500 everywhere: a line each (an empty file, as on a company page)"
    assert r["net"]["lines"] == both and r["net"]["err"], "a network failure rejects as fetch does: the tiles' error state"
    assert r["s404"]["lines"] == [] and not r["s404"]["err"], "not built yet: no line"


@pytest.mark.check("C-A2")
def test_a_company_with_no_gap_set_is_marked_default_in_the_gap_line(rep):
    assert rep["per_app"]["gap_default"].startswith("blended se Alpha Demo 30% · Beta Demo 20% (default)")


@pytest.mark.check("C-A17")
@pytest.mark.skipif(not os.environ.get("QA_SITE"), reason="QA_SITE not set")
def test_every_feature_of_mains_page_has_a_design_row():
    """main's live page (QA_SITE/index.html, read here only): a function or fixed-name file it has and this page lacks must be one
    the design §2 maps (a row to build at the merge), never a silent gap."""
    MERGE = {   # main-only function → its design §2 row (built at the merge with main)
        **{f: "Overview 📡 Ad units · mediation 📈 daily chart: per_app; `more` = the app's company's own MED dates" for f in
           ("bqcDays", "bqcHov", "bqcHtml", "bqcK", "bqcPick", "bqcRead", "bqcSeries", "bqcSvg", "bqcTop", "bqcVerMonths")},
        **{f: "Revenue / Mediation / 📡 🔢 App version views: per_app; ver.apps APP-MAP + N3, ver_<key> by key, VERX per name + medBuild" for f in
           ("verBqu", "verCov", "verEach", "verEnsure", "verIx", "verMed", "verMedWin", "verMo", "verMonth", "verNm", "verNone", "verOn", "verPick",
            "verRepaint", "verReq", "verSel", "verSet", "verSt", "verUnitDaily", "verWant")},
        "unmatchedSpend": "N8: unmatched_spend_usd / _dated summed minus the deduped rows",
        "kI": "N5: money helper reads fxD()", "kRm": "N5: money helper reads fxD()", "bAm": "N5: money helper reads fxD()",
    }
    GONE = {   # main-only function this page removed on purpose (no All row needed: no page has it after the push)
        "hubYWire": "D34 (8 Dec): the hub's own scroll memory → the NAV block (navWire / navTo / navLand) for every view",
        "openStore": "D34 (8 Dec): the app name opens the app's report; the Play Store only through storeLnk's ↗ link",
    }
    def page(p):
        with open(p, encoding="utf-8") as f:
            js = max(re.findall(r"<script>(.*?)</script>", f.read(), re.S), key=len)
        fns = set(re.findall(r"(?m)^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", js))
        files = set(re.findall(r"\b(?:fetchGzJson|fetch|dfetch|loadF|cfgFetch)\(\s*['\"`]([A-Za-z0-9_./-]+\.json(?:\.gz)?)", js))
        return fns, files, js
    mf, mx, _ = page(os.path.join(os.environ["QA_SITE"], "index.html"))
    tf, _, tjs = page(os.path.join(ROOT, "frontend", "index.html"))
    assert sorted(mf - tf - set(MERGE) - set(GONE)) == [], "a feature of main with no All row: map it in the design §2 first"
    assert not set(GONE) & tf, "a function listed as removed is back: take it out of GONE"
    assert sorted(f for f in mx if f not in tjs) == [], "a fixed-name file main fetches that this page (its router / joiners) does not know"


@pytest.mark.check("C-U4")
def test_d21_all_companies_lines_only_for_a_real_difference(rep):
    r = rep["cu4"]
    # (1)(2) the first company's own extra months / countries and a ₹0.0004 gap are not differences; the tiers are joined
    assert r["quiet"] == {"lines": [], "tier": {"US": 1, "BR": 2, "AF": 3}}
    assert sorted(r["loud"]["lines"]) == sorted([
        "Beta Demo: Oct 2026, Dec 2026 ka ₹ rate alag — All apps ke ₹ total me Alpha Demo ka rate, app kholne pe uska apna",
        "Beta Demo: country_tier me US Alpha Demo se alag — All me Alpha Demo wala"]), "₹0.02 apart, a month the first company lacks, one country in two tiers"
    assert r["loud"]["tier"] == {"US": 1, "AF": 3}, "the first company's tier kept"
    # (3) no deductions / CPI file yet in a company (404): no line; any other failure still is one
    assert r["opt404"] == []
    assert r["opt500"] == ["Beta Demo: deductions_daily.json load nahi hua — ye hissa Beta Demo ke bina"]
    # one country's file (the Overview row): every company's apps; a company with no users there has no file: no line
    assert r["cc"] == {"both": {"cc": "XA", "a1": [5, 7]}, "one": {"cc": "XA", "a1": [9]}, "lines": [],
                       "bad": ["Beta Demo: active_cc_XA.json.gz load nahi hua — ye hissa Beta Demo ke bina"]}
    # … its money past the apps' top 50 countries: every company's apps, known up to the earlier company's day
    assert r["cty"] == {"v": 1, "to": "2026-11-26", "apps": [{"app": a, "rows": [["2026-11-01", 5]]} for a in "PQ"]}
    # … app by app: [app, known up to, first money]. A company whose build made none (its older file is still served) or whose file fails: not known;
    # one without a file for the country (404): nobody pays there
    known = lambda a, b, m: [["Calc", a, 5], ["Bob's Notes", a, 0], ["Calc · Beta Demo", b, m], ["Bob’s Notes · Beta Demo", b, 0], ["Weather", b, 0]]
    assert r["cty2"] == {"both": known("2026-11-26", "2026-11-26", 7), "old": known("2026-11-26", "", 0), "fail": known("2026-11-27", "", 0),
                         "none": known("2026-11-27", "2026-11-27", 0)}
    # … and the money by days since install (the Overview's Revenue card): the same way; no company's file: the plain 404
    assert r["dn"] == {"ptr": {"v": "a|b", "n": [0, 1]}, "jod": [], "all": [3, 4], "xa": [2], "none": "http 404", "lines": []}
    # (4) source groups: every company's channels, each in its group; a channel in two groups is a line (the first group kept)
    assert r["src"] == {"lines": [], "groups": [["paid", "Paid", ["Cross-network", "Display", "Paid Search"]], ["notif", "Notification", []],
                                               ["org", "Organic", ["Direct", "Organic Search", "Email", "SMS"]], ["oth", "Other", ["Unassigned"]]]}
    assert r["src_bad"]["lines"] == ["Beta Demo: source.json.gz: groups me Display ka group Alpha Demo se alag — All me pehle mila group"]
    assert r["src_bad"]["groups"][2] == ["org", "Organic", ["Direct", "Organic Search", "Email"]]
    # (5) Review: each company's own dates (header + its cards), no warning line; the ₹ rate line only from ₹0.01
    rv = r["rv"]
    assert rv["co"] == [["Alpha Demo", "2026-11-27", 3, "2026-11-22", "09:01"], ["Beta Demo", "2026-11-28", 2, "2026-11-23", "19:53"]]
    assert rv["m"] == [["Calc", "2026-11-27", "09:01"], ["Weather", "2026-11-28", "19:53"]], "each card carries its own company's dates"
    assert rv["sco"] == rv["co"] and rv["sm"] == rv["m"], "the joined Studio file the same"
    assert rv["strip"] == ("Revenue: till 29 Nov Users & uninstall: till 27 Nov Alpha Demo · till 28 Nov Beta Demo "
                           "(Google 3 din Alpha Demo · 2 din Beta Demo baad deta hai) Final: till 22 Nov Alpha Demo · till 23 Nov Beta Demo")
    assert rv["lines"] == [], "dates apart and ₹ under 0.01 apart: no line"
    assert r["rv_fx"]["lines"] == ["Beta Demo: 30 Nov ke Review cards ka ₹ rate Alpha Demo se alag — upar aur cards pe ₹ Alpha Demo ka"]
    assert r["rv_fx"]["m"] == rv["m"]
    s = r["rv_same"]
    assert s["strip"] == "Revenue: till 29 Nov Users & uninstall: till 27 Nov (Google 3 din baad deta hai) Final: till 22 Nov" and s["lines"] == []
    # (6) known_accounts: a company with no list (null or no key) shows all its accounts on its own page → its apps are seen in All
    # too (live 4 Dec: a new partner's apps were hidden in All, its All apps count = the root's alone); a company's own account
    # that is not on its own list stays hidden until its apps are picked (opt-in, as on its page)
    assert r["list_failed"] == {"here": True, "vis": [False, True, True, False], "save_off": [False, True]}
    for k in ("known_null", "known_absent", "known_list"):
        assert r[k] == {"known": [P2], "vis": [False, True, True]}, k
    # (7) ₹0.01 apart at the float edge (88.02 − 88.01 = 0.00999…) is ₹0.01: a line
    assert r["edge"] == ["Beta Demo: Oct 2026 ka ₹ rate alag — All apps ke ₹ total me Alpha Demo ka rate, app kholne pe uska apna"]
    # (7b) either company's running month (fx_month.prov) is never a line (owner, 5 Dec: "Haan, chhupao"); a closed month still is
    assert r["prov_same"] == [] and r["prov_turn"] == [], "the running month: paise apart at two build times"
    assert r["prov_closed"] == ["Beta Demo: Oct 2026 ka ₹ rate alag — All apps ke ₹ total me Alpha Demo ka rate, app kholne pe uska apna"]
    # (8) only one company has older days: its older-days file is joined on the joined Studio's span + gen, so the module takes it
    o = r["one_old"]
    assert o["meta"] == ["2026-11-20", "2026-11-01", "g1|g2", "active_studio_old.json.gz"]
    assert o["hist"] == ["2026-11-01", 19, "g1|g2", 19] and o["accepted"] and o["lines"] == []
    # (9) three companies: the line names the company whose group the channel clashes with (Beta placed X first, not Alpha)
    assert r["grp3"] == {"g": [["paid", "Paid", ["A", "X"]], ["org", "Organic", []]],
                         "lines": ["Gamma: source.json.gz: groups me X ka group Beta se alag — All me pehle mila group"]}


@pytest.mark.check("C-U13")
def test_an_empty_company_is_one_line_and_out_of_the_join(rep):
    """D21b (owner, 7 Dec: "Haan, badlo"): live, a partner with no data yet put 6 long lines on All companies (its files 404, its
    carried-on ₹ table, Review not started, "is range me data nahi"). Now: its one line; All as without it; real lines and its build
    problems stay."""
    r = rep["cu13"]
    t = r["three"]
    assert t["two_lines"] == [], "the two data companies alone: no line (the world is quiet)"
    assert t["lines"] == ["Gamma Demo: abhi koi data nahi"], t["lines"]
    assert t["st"] == ["ok", "ok", "empty"], t["st"]
    assert t["admin"] == t["two_admin"], "the empty company asks for no partner / user list (no D27 next step)"
    assert t["same_data"] and t["diff_lazy"] == [] and t["same_lbl"] and t["same_key"], \
        "All's data, its lazy files, the period label and the build key: the same as without the empty company"
    assert not any("Gamma" in x or "is range me data nahi" in x for x in t["lbl"]), t["lbl"]
    assert t["gamma_gets"] == ["GET /t/gamma/dashboard.json.gz"], "none of its files is asked for"
    assert t["html"] == '<div class="banner dcheck">⚠️ Gamma Demo: abhi koi data nahi</div>', t["html"]
    # no D27 next step: the line says it (D27c: its step would be "AdMob me data nahi")
    assert r["step"]["html"] == '<div class="banner dcheck">⚠️ Gamma Demo: abhi koi data nahi</div>', r["step"]["html"]
    assert r["step"]["html_lists"] == r["step"]["html"], "the partner lists already loaded (Partners tab): still no step"
    assert r["step"]["admin"] == r["step"]["two_admin"], r["step"]
    # its build problems: still on the red banner, named, next to a data company's own (as when it was in the join)
    fl = r["faults"]
    assert fl["bf"] == [{"kind": "tz", "names": ["Gamma Demo: Asia/Calcutta"]},
                        {"kind": "step", "steps": [{"name": "Alpha Demo: roi", "error": "KeyError"},
                                                   {"name": "Gamma Demo: admob account", "error": "RefreshError"}]}], fl["bf"]
    assert "Gamma Demo: admob account" in fl["banner"] and "Alpha Demo: roi" in fl["banner"] and "Gamma Demo: Asia/Calcutta" in fl["banner"], fl
    assert fl["lines"] == ["Gamma Demo: abhi koi data nahi"], fl["lines"]
    assert r["faults_one"]["bf"] == [{"kind": "step", "steps": [{"name": "Gamma Demo: admob account", "error": "RefreshError"}]}], r["faults_one"]
    assert r["faults_one"]["banner"] == ("⚠️ Build problem: ye hisse update nahi ho rahe: Gamma Demo: admob account (robot me error)."
                                         " Fix hone tak ye numbers update nahi honge."), r["faults_one"]["banner"]
    # the root alone has data (the usual first partner, one company in the join): the same — one line, out of the join, every problem named
    o = r["one"]
    assert o["lines"] == ["Gamma Demo: abhi koi data nahi"] and o["st"] == ["ok", "empty"] and o["alln"] == 1, o
    assert o["gamma_gets"] == ["GET /t/gamma/dashboard.json.gz"], o["gamma_gets"]
    assert o["bf"] == [{"kind": "step", "steps": [{"name": "Alpha Demo: roi", "error": "KeyError"},
                                                  {"name": "Gamma Demo: admob account", "error": "RefreshError"}]}], o["bf"]
    assert r["one_quiet"] == {"bf": [{"kind": "step", "steps": [{"name": "Alpha Demo: roi", "error": "KeyError"}]}],
                              "lines": ["Gamma Demo: abhi koi data nahi"]}, r["one_quiet"]
    # the page open: its fault-free hourly build refreshes nothing; a new problem (and its end) reaches the banner on the next refresh
    q = r["refresh"]
    assert q["quiet_same"] and q["fault_new"] and q["other_new"] and q["gone_back"], q
    assert q["fault_bf"] == [{"kind": "step", "steps": [{"name": "Gamma Demo: admob account", "error": "RefreshError"}]}], q["fault_bf"]
    # its build not renewed (the partner job stopped): still the red stale line
    assert r["stale"]["html"] == ('<div class="banner dcheck">⚠️ Gamma Demo: abhi koi data nahi</div>'
                                  '<div class="banner fault">⚠️ Gamma Demo ka data 200 min purana</div>'), r["stale"]["html"]
    # a data company's real failure: still its line
    assert r["real_fail"] == ["Gamma Demo: abhi koi data nahi", "Beta Demo: mediation_daily.json load nahi hua — ye hissa Beta Demo ke bina"], r["real_fail"]
    # every company empty: the page's own empty state (no line, no load error)
    assert r["all_empty"] == {"empty": True, "lines": []}, r["all_empty"]
    # its first data: joined on the next refresh, a new build key, no line
    f = r["first_data"]
    assert f["apps"] == ["Calc", "Bob's Notes", "Weather", "Gamma App"], f["apps"]
    assert f["new_key"] and f["key"] == ["alpha", "beta", "gamma"] and f["lines"] == [] and f["st"] == ["ok", "ok", "ok"], f
