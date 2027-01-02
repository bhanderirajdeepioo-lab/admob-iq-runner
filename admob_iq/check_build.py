"""🔎 Check now — the build step (rules: admob_iq.engine.check; the owner's words are there).

Every full build, for every selected app: reads what the steps before it wrote THIS build (through the dashboard's own
pointers, never a listing of the folder), runs the check and writes
    check_<key>.json.gz      the whole answer of one app (nothing in it changes when nothing changed: no build time)
    check_index.json.gz      {"v", "at": the day, "apps": {key: the one line}, "score", "learn"}: the Review page's one file
and keeps data/check/ledger.json (private): every line it gave, since when, the answer, and whether it proved right.

  inputs   active_<key> (users, time, ads, its alerts, updates), roi_<key> + its country packs (new users and who came back
           by install day), roi_build's Google Ads users' rows (PAID_DIR, made in this same process), the page's ad units
           and ad networks, the CPI / Uninstall / First open answers.
  answers  config/check_marks.json, written only by the Worker (/api/checks): Right / Wrong / We did this, and how long a
           trial runs. An answer counts from the next build on; the page shows it at once by itself.
  learns   a line that went away by itself, or got "Wrong", was wrong; one that is still true 14 days later, or was fixed by
           an update, was right. The money rule is replayed on the apps' own last 12 months. A kind of line under SCORE_MIN
           right (of SCORE_N or more) leaves the one line and stays in the panel. What happened to free users each time ads
           really stopped in a country is measured from the data itself, so the owner's own actions teach it.

Owner only: files the Worker gives nobody else (sections.json "owner_only"), nothing in the shared dashboard and nothing in a
partner's build. One app's country rows in memory at a time; one app failing costs that app (its last file goes, counted).
Logs: counts only."""
import copy
import gzip
import json
import math
import os
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone

from .db import write_json_gz_stable
from .engine import check as ck

V = 1
APP_RE = re.compile(r"^check_[0-9a-f]{12}\.json\.gz$")
INDEX = "check_index.json.gz"
PACK_RE = re.compile(r"^roi_[0-9a-f]{12}_[cp]\d{2,3}\.json\.gz$")
HEADER_PATHS = ["/check_*"]
DIR, LEDGER, MARKS = "check", "ledger.json", "check_marks.json"
SKIP_CC = {"--", "XX", "ZZ", "(not split)"}
STALE = 7                                           # an input whose newest day is older says "no data", never OK
WIN = 150                                           # days of ad units looked at
JUDGE = 14                                          # days after which a problem line is judged
MARK_DAYS = 30                                      # "Wrong" / "We did this" on a money line counts this long
SCORE_MIN, SCORE_N = .70, 10
PAST_N = 12
LINE = None


def enabled(s):
    return bool((s or {}).get("check_tab", True)) and not (s or {}).get("partner_build")


def _read(folder, name):
    with gzip.open(os.path.join(folder, name), "rt", encoding="utf-8") as f:
        return json.load(f)


def _r(v, n=4):
    """n significant digits (None stays)."""
    return None if v is None else int(v) if isinstance(v, int) or v == int(v) else float("%.*g" % (n, v))


def _round(x):
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_round(v) for v in x]
    return _r(x) if isinstance(x, float) else x


# ── the answers and the ledger ───────────────────────────────────────────────────────────────────────────────────────────
def load_marks(data_dir):
    """config/check_marks.json → {(app key, line id): {"ans", "at"}} ({}: no file). A broken file raises."""
    p = os.path.join(os.path.dirname(os.path.abspath(data_dir)), "config", MARKS)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict) or raw.get("v") != 1 or not isinstance(raw.get("marks"), list):
        raise ValueError("check_marks")
    return {(m["app"], m["line"]): {"ans": m["ans"], "at": m["at"]} for m in raw["marks"]}


def load_ledger(data_dir):
    p = os.path.join(data_dir, DIR, LEDGER)
    if not os.path.exists(p):
        return {"v": V, "apps": {}}
    with open(p, encoding="utf-8") as f:
        led = json.load(f)
    if led.get("v") != V or not isinstance(led.get("apps"), dict):
        raise ValueError("ledger")
    return led


def save_ledger(data_dir, led):
    p = os.path.join(data_dir, DIR, LEDGER)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(led, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    os.replace(p + ".tmp", p)


SHUT = ("wrong", "ours")                            # the answers that take a line away


def _same(e, x, ans):
    """Is the event e the ledger's line x? It has one of its measures; an ad place, network or Home fall it has must be in x
    too. After an answer that took x away: every one of those, and the measure that leads e (a second ad that stops, or
    returning users that fall after "ads per user" was answered, is a new line)."""
    has, was = [(m["k"], m.get("x")) for m in e["m"]], {(k, v) for k, v in x["m"]}
    hard = {m for m in has if m[0] in ck.HARD}
    return {has[0], *hard} <= was if ans in SHUT else bool((hard or set(has)) & was)


def ids(evs, book, marks, key):
    """Every event keeps the id it got first: the ledger's line that is the same and was last seen starting within 10 days
    (which measure leads, and the day, move a little as days become final: the owner's answer must stay with it). The
    closest pair first, each id once."""
    near = sorted((abs(ck.o(x["since"]) - e["since"]), (x["k"], x.get("x")) != (e["m"][0]["k"], e["m"][0].get("x")), i, n)
                  for n, e in enumerate(evs) for i, x in book.items()
                  if abs(ck.o(x["since"]) - e["since"]) <= 10 and _same(e, x, (marks.get((key, i)) or {}).get("ans")))
    used = set()
    for *_, i, n in near:
        if i not in used and "id" not in evs[n]:
            evs[n]["id"] = i
            used.add(i)
    for e in evs:
        d = e["since"]
        while "id" not in e:                        # (a new one; its day is taken: the day before)
            i, d = "e:%s:%s" % (e["m"][0]["k"], ck.iso(d)), d - 1
            if i not in used and i not in book:
                e["id"] = i
                used.add(i)


def answer(evs, book, marks, key):
    """The ids and answers of an app's events: "We did this" and "Wrong" leave the line; after a "Wrong" the same average must
    fall 1.5 × as much before it comes back (an ad place that stops again is a new fact)."""
    no = [x for i, x in book.items() if (marks.get((key, i)) or {}).get("ans") == "wrong"]
    ids(evs, book, marks, key)
    for e in evs:
        e["ans"] = (marks.get((key, e["id"])) or {}).get("ans")
        m = e["m"][0]
        e["hide"] = e["ans"] in SHUT or m["k"] not in ck.HARD and any(
            x["k"] == m["k"] and x.get("rel") and m.get("rel") and abs(m["rel"]) < 1.5 * abs(x["rel"]) for x in no)


def keep_book(book, evs, marks, key, rels, today, have):
    """Today's events into the ledger, and every line old enough judged once. One only watched is kept too, for its id and its
    answer (w: it is no line to judge). have = the checks with data today: a line gone with its data is not judged, nor one
    whose fall is still there in another event."""
    now = {e["id"]: e for e in evs}
    for i, e in now.items():
        if e["st"] != "known" or e["ans"]:
            m = e["m"][0]
            x = book.setdefault(i, {"k": m["k"], "x": m.get("x"), "since": ck.iso(e["since"]), "first": ck.iso(today), "res": None,
                                    "w": True, "m": []})
            m = next((m for m in e["m"] if (m["k"], m.get("x")) == (x["k"], x.get("x"))), m)
            if e["ans"] not in SHUT or not x["m"]:
                x["m"] += [v for v in ([m["k"], m.get("x")] for m in e["m"]) if v not in x["m"]]
            if x["w"] and e["st"] == "bad":
                x.update(w=False, first=ck.iso(today))
            x.update(last=ck.iso(today), since=ck.iso(e["since"]), b=_r(m.get("b")), a=_r(m.get("a")), rel=_r(m.get("rel")))
    for i, x in book.items():
        a = (marks.get((key, i)) or {}).get("ans")
        if x.get("ans") and not a:                  # (taken back: judged like any other)
            x["res"] = None
        x["ans"] = a
        if x["w"]:
            continue
        there = [now[i]] if i in now else [e for e in evs if e["since"] <= ck.o(x["last"]) and any([m["k"], m.get("x")] in x["m"] for m in e["m"])]
        if there:
            x["last"] = ck.iso(today)
        first, gone = ck.o(x["first"]), today - ck.o(x["last"])
        if a in ("right", "wrong", "ours"):
            x["res"] = "wrong" if a == "wrong" else "right"
        elif x["res"] is None and any(e["st"] == "bad" for e in there) and today - first >= JUDGE:
            x["res"] = "right"                      # (still there two weeks later)
        elif x["res"] is None and gone >= 3 and have.get(ck.OF.get(x["k"], x["k"])):
            fixed = x["k"] in ("place", "net", "drop0") or any(first < d <= today for d, _ in rels)     # (it did stop, whoever brought it back)
            x["res"] = "right" if fixed or ck.o(x["last"]) - first >= JUDGE else "wrong"
    for i in [i for i, x in book.items() if today - ck.o(x["last"]) > 400]:
        del book[i]


# ── one app's inputs ───────────────────────────────────────────────────────────────────────────────────────────────────
def series(act, cpi):
    """The app's own daily series (ordinals from its first day), final days only. Its ads and their income are every ad source's
    ("every") once the Active users file has them: AdMob's own network alone falls when another source takes over a part. A day
    without a row of any source is unknown there; where the network's report says 0 that day, the app showed no ad at all."""
    q, a0 = act["daily"], ck.o(act["daily"]["start"])
    every = "aimp" in q
    n = ck.o(act["settled_till"]) - a0 + 1 if act.get("settled_till") else 0
    col = lambda k: [b if a is None and b == 0 else a for a, b in zip(q["a" + k], q[k])] if every and k in ("rev", "imp") else q[k]
    cut = {k: ck.Ser(a0, list(col(k)[:n])) for k in ("a1", "new", "ret", "rev", "imp")}
    for k in ("s", "t", "u"):                       # sessions, seconds and number of the returning users (as that tab's alerts)
        cut[k] = ck.Ser(a0, list((q.get(k) or {}).get("r") or [])[:n])
    big = [v if v is not None and v >= 200 else None for v in cut["a1"].v]
    S = {"new": cut["new"], "a1": cut["a1"], "old": cut["ret"], "sess": ck.ratio(cut["s"], cut["u"]),
         "time": ck.ratio(cut["t"], cut["u"]), "adsu": ck.ratio(cut["imp"], ck.Ser(a0, big)),
         "rev": ck.ratio(cut["rev"], ck.Ser(a0, big)), "ecpm": ck.ratio(cut["rev"], cut["imp"]), "every": every}
    for k, f in (("adsu", 1000), ("ecpm", 1000)):
        S[k].v = [None if v is None else v * f for v in S[k].v]
    if cpi:
        S["ads"] = ck.Ser(ck.o(cpi["day0"]), list(cpi["d"]["inst"]))
    return S


def countries(out_dir, body):
    """(country, its rows) of the app's ROI packs, one pack in memory at a time."""
    for f, _ in (body.get("cd") or {}).get("packs") or []:
        if not PACK_RE.match(f):
            raise ValueError("pack name")
        for cc, rows in _read(out_dir, f)["c"].items():
            if cc not in SKIP_CC:
                yield cc, rows


def monday(d):
    return d - date.fromordinal(d).weekday()


def groups(wk):
    """The users apps of a kind are compared on, as [(their last install day, 30 or 7)]: 28 install days whose day 30 (or, for a
    new app, day 7) is final on the Monday wk, or on one of the two before it (an app can be a week behind the others)."""
    return [(wk - 7 * i - ck.FIN - H, H) for H in (30, 7) for i in range(3)] if wk else []


def visits(out_dir, body, end, t=None, want=(), ads=None, mon=0, wk=None):
    """The app's country rows → ({age: {country: {install day: (back, new users)}}}, {last day of one of groups(wk): {"d1", "d7",
    "d30": {country: (back, new users)}, "cc": {country: Google Ads installs}}}, [what happened when ads stopped or grew: engine
    acts], {name: the money all new users of its countries brought, as engine free wants it on day t; None: not one of them is
    there}, {country: its free new users as engine as_good wants them, on the Monday mon}). want = {name: its countries}; ads =
    {country: its Google Ads users' sums} (None: not known, no free users)."""
    ages, peer, did, free = {j: {} for j in ck.AGES}, {}, [], {}
    lo = end - 84 - 28 - 30 - ck.FIN
    money = dict.fromkeys(want)
    for cc, rows in countries(out_dir, body):
        for k in money:
            if cc in want[k]:
                money[k] = tuple(x + y for x, y in zip(money[k] or (0, 0, 0), everyone(rows, t)))
        days = [(ck.o(r[0]), r) for r in rows if len(r) > 6]
        for j in ck.AGES:
            d = {X: (r[6][j], r[6][0]) for X, r in days
                 if lo <= X <= end - j - ck.FIN and r[6] and len(r[6]) > j and r[6][0] and r[6][j] is not None}
            if d:
                ages[j][cc] = d
        by = dict(days)
        for e, H in groups(wk):                     # the same users in every measure: a day that lacks one of them is in none
            v = [by[X] for X in range(e - 27, e + 1) if X in by]
            g = [r[6] for r in v if r[6] and len(r[6]) > H and r[6][0] and None not in (r[6][1], r[6][7], r[6][H])]
            got = {m: (sum(x[j] for x in g), sum(x[0] for x in g)) for m, j in (("d1", 1), ("d7", 7), ("d30", 30)) if g and j <= H}
            got["cc"] = sum(r[2] or 0 for r in v if r[3])
            for m, x in got.items():
                if x:
                    peer.setdefault(e, {}).setdefault(m, {})[cc] = x
        did += ck.acts([(X, math.nan if r[3] is None else r[3], max(0, (r[1] or 0) - (r[2] or 0))) for X, r in days], end - ck.FIN)
        if ads is not None:                         # (91 install days that are 30, and 7, days old)
            e, q = mon - ck.FIN - 30, [v for X, v in ages[7].get(cc, {}).items() if 0 <= mon - ck.FIN - 7 - X < 91]
            v = [(max(0, (r[1] or 0) - (r[2] or 0)), r[7][5] - (ads[cc].win(30, X, X) if cc in ads else 0)) for X, r in days
                 if 0 <= e - X < 91 and len(r) > 7 and len(r[7]) > 5 and None not in (r[3], r[7][5])]
            free[cc] = [sum(x[0] for x in v), max(0, sum(x[1] for x in v)),
                        sum(x[0] for x in q), sum(x[1] for x in q)]
    return ages, peer, did, money, free


def everyone(rows, t):
    """US$ all new users brought: by day 7 (the 28 days the money rule reads on day t), by day 7 and 180 (its older days).
    A day whose ads cost is not known is left out, as in paid()."""
    e, hi = t - ck.FIN - 7, t - ck.FIN - 180
    d = [(ck.o(r[0]), r[7]) for r in rows if len(r) > 7 and len(r[7]) > 8 and r[3] is not None]
    return (sum(v[3] or 0 for X, v in d if e - 28 < X <= e), *(sum(v[i] or 0 for X, v in d if hi - 90 < X <= hi) for i in (3, 8)))


def day60(rows, end, table):
    """Day 60 has no country rows here: the app's own rate, corrected by what day 30 says today's countries changed."""
    out = {"j": 60, "b": None, "a": None, "rel": None, "n": 0, "w": None, "st": "nodata", "since": None}
    e, v = end - 60 - ck.FIN, {}
    for r in rows:
        if len(r) > 16 and r[16] and r[16][0] is not None and r[1]:
            v[ck.o(r[0])] = (r[16][0], r[1])
    now, was = ([v[d] for d in range(a, z + 1) if d in v] for a, z in ((e - 27, e), (e - 111, e - 28)))
    if sum(x[1] for x in now) < 1000 or len(was) < 42 or not sum(x[0] for x in was):
        return out
    a, b = (sum(x[0] for x in w) / sum(x[1] for x in w) for w in (now, was))
    b *= next((r["mix"] for r in table if r["j"] == 30 and r.get("mix")), 1)
    out.update(b=b, a=a, rel=a / b - 1, n=sum(x[1] for x in now), st="ok")
    return out


def paid(rbm, key):
    """roi_build's Google Ads users' rows of this build → ({country: Paid}, the app's own, last day final in both, last day with a
    known cost), or None (not read yet / failed: the check says "no data"). The app's come from its own rows, not from its
    countries': a day whose cost by country is still missing is in them (an old app looked 100 days old without)."""
    e = (rbm.PAID if isinstance(rbm.PAID, dict) else {}).get(key) or {}
    if e.get("st") != "ok" or not rbm.PAID_DIR:
        return None
    body = _read(rbm.PAID_DIR, e["file"])
    if not body.get("rows") or not body.get("packs"):
        return None
    a, thru = ck.o(body["rows"][0][0]), ck.o(body["thru"])
    n, ccs = thru - a + 1, {}

    def fill(rows):
        p = ck.Paid(a, n)
        for r in rows:
            if len(r) < 14 or not r[3]:
                continue
            X, t, d = ck.o(r[0]), r[7], r[4]
            for q, v in (("sp", r[3]), (7, t[3]), (14, t[4]), (21, d[21] if d and len(d) > 21 else None), (30, t[5]),
                         (60, t[6]), (90, t[7]), (180, t[8])):
                p.add(X, q, v)
        return p.sums()

    for f, _ in body["packs"]:
        if not PACK_RE.match(f):
            raise ValueError("pack name")
        ccs.update((cc, fill(rows)) for cc, rows in _read(rbm.PAID_DIR, f)["c"].items() if cc not in SKIP_CC)
    unk = {d for x, y in body.get("unk") or [] for d in range(ck.o(x), ck.o(y) + 1)}
    till = min(thru, ck.o(body.get("newest") or body["thru"]))     # (the app's own rows are another read: it can be days behind)
    last = next((d for d in range(till, a - 1, -1) if d not in unk), None)
    fin = ck.o(body["newest"]) - ck.FIN if body.get("all") == "cohort" else 9 ** 9      # (past it the app's own rows have a cost and no income)
    return last and (ccs, fill(body["rows"]), min(ck.o(body["fthru"]), fin), last)


def ad_rows(dashboard, end):
    """{app name: {(place, format): {"usd", "req", "mat", "imp"}}} over the last WIN days (one pass over the page's ad units)."""
    out, lo = {}, end - WIN + 1
    for p in dashboard.get("placements") or []:
        rows = p.get("daily") or []
        if not rows or ck.o(rows[-1][0]) < lo:
            continue
        g = out.setdefault(p.get("app"), {}).setdefault((ck.group(p.get("name")), p.get("format")), None)
        if g is None:
            g = out[p.get("app")][(ck.group(p.get("name")), p.get("format"))] = {f: [0.0] * WIN for f in ("usd", "req", "mat", "imp")}
        for r in rows[-(WIN + 3):]:
            i = ck.o(r[0]) - lo
            if 0 <= i < WIN:
                g["usd"][i] += (r[1] or 0) / 1e6
                g["imp"][i] += r[2] or 0
                g["req"][i] += r[3] or 0
                g["mat"][i] += r[4] or 0
    return out


def newest(dashboard, end):
    """{app name: the newest AdMob day of its account}, at most end: one account can stop answering while the others go on."""
    day, of = {}, {}
    for p in dashboard.get("placements") or []:
        if p.get("daily"):
            a = p.get("account")
            day[a] = max(day.get(a, 0), ck.o(p["daily"][-1][0]))
            of.setdefault(p.get("app"), set()).add(a)
    return {n: min(end, max(day[a] for a in v)) for n, v in of.items()} if end else {}


def net_rows(med, end):
    """{app name: {ad network: US$ a day}} over the last WIN days, from the page's mediation file."""
    out, lo = {}, end - WIN + 1
    ds = [ck.o(d) - lo for d in (med or {}).get("dates") or []]
    for app, src in ((med or {}).get("by_app") or {}).items():
        for k, rows in src.items():
            v = None
            for r in rows:
                i = ds[r[0]]
                if 0 <= i < WIN:
                    v = v or out.setdefault(app, {}).setdefault(med["names"].get(k) or "?", [0.0] * WIN)
                    v[i] += r[1] / 1e6
    return out


def _level(ser, end, n):
    """A series' last n days up to end, a day not known at the last known level."""
    last, out = 0.0, []
    for d in range(end - n + 1, end + 1):
        v = ser.v[d - ser.a] if 0 <= d - ser.a < len(ser.v) else None
        last = last if v is None else v
        out.append(last)
    return out


# ── one app ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
class Ctx:
    """What every app's check reads from the dashboard, looked up once."""

    def __init__(self, dashboard, data_dir, out_dir, med, today):
        from . import roi_build
        self.rbm, self.out_dir, self.today = roi_build, out_dir, today
        self.adm = ck.o(dashboard["latest_complete"]) if dashboard.get("latest_complete") else None
        self.act = {str(a["app_id"]): a for a in (dashboard.get("active") or {}).get("apps") or [] if a.get("file")}
        self.roi, self.cpi = ((dashboard.get(k) or {}).get("apps") or {} for k in ("roi", "cpi"))
        self.un = {str(a["app_id"]): a for a in (dashboard.get("uninstall") or {}).get("apps") or [] if a.get("app_id")}
        self.al = {k: (dashboard.get(k) or {}).get("alerts") or [] for k in ("uninstall", "cpi")}
        fo = dashboard.get("firstopen") or {}
        self.fo = {}
        if fo.get("file"):
            self.fo = {x["key"]: x for x in _read(out_dir, fo["file"]).get("summary") or [] if x.get("key")}
        self.places = ad_rows(dashboard, self.adm) if self.adm else {}
        self.adms = newest(dashboard, self.adm)
        self.nets = net_rows(med, self.adm) if self.adm else {}


def look(C, aid, name, key, marks):
    """One app: everything that needs its big files → a small dict (the other apps' numbers come after)."""
    A = {"key": key, "id": aid, "name": name, "cat": ck.cat_of(name), "S": {}, "found": [], "rels": [], "acfg": [], "table": [],
         "peer": {}, "cost": None, "wk": None, "did": [], "free": {}, "have": {}, "till": {}, "mon": {"st": "nodata", "rows": [], "trial": None, "r180": None, "own": [], "new": [], "weak": []}}
    have, found, fresh = A["have"], A["found"], lambda d: d is not None and C.today - d <= STALE
    adm = A["till"]["adm"] = C.adms.get(name, C.adm)
    e = C.cpi.get(aid) or {}
    cpi = _read(C.out_dir, e["file"]) if e.get("file") else None
    have["cpi"] = bool(cpi) and e.get("st") not in ("new", "paused") and fresh(ck.Ser(ck.o(cpi["day0"]), cpi["d"]["inst"]).last())
    act = _read(C.out_dir, C.act[aid]["file"]) if aid in C.act else None
    if act and act.get("settled_till"):
        S = A["S"] = series(act, cpi)
        end = ck.o(act["settled_till"])
        A["till"].update(act=ck.o(act["data_till"]), fin=end)
        A["rels"] = sorted((ck.o(r["date"]), r.get("version") or "") for r in act.get("releases") or [])
        found += ck.act_found(act["changes"], S, end)
        free = ck.ratio(S["new"], ck.Ser(S["new"].a, [1] * len(S["new"].v)))
        if S.get("ads") is not None:
            g = S["ads"]
            free.v = [None if v is None else max(0, v - (g.v[free.a + i - g.a] or 0)) if 0 <= free.a + i - g.a < len(g.v) else v
                      for i, v in enumerate(free.v)]
        found += ck.level_found("new", free, end, .30, 200)
        users = S["a1"].mean(end - 27, end) or 0
        found += ck.level_found("rev", S["rev"], end, .25, 20 / users if users >= 1000 else 9e9)
        have["update"] = live = fresh(A["till"]["act"])
        for k in ("old", "time", "adsu", "ecpm", "rev", "new"):
            have[k] = live and S[k].mean(end - 13, end) is not None
        if C.today - ck.o(act["data_till"]) > 5:
            found.append({"k": "drop0", "x": "GA4", "since": ck.o(act["data_till"]) + 1, "b": None, "a": None, "rel": None, "exact": True, "sure": True})
        last = min(adm or 0, ck.o(act["data_till"]))                # (users of the same days, also those not final yet: else
        mine = {k: {f: v[:len(v) - (C.adm - last)] for f, v in p.items()} for k, p in (C.places.get(name) or {}).items()}
        a0 = S["a1"].a                                              # a stop of the ads looks like a place that stopped)
        found += ck.place_found(mine, *(_level(ck.Ser(a0, act["daily"][k]), last, WIN - (C.adm - last)) for k in ("a1", "new")),
                                last) if mine and C.adm - last < 14 else []
    have["data"] = bool(act) or name in C.places
    have["place"] = bool(C.places.get(name)) and fresh(adm) and bool(have.get("update"))
    have["net"] = bool(C.nets.get(name)) and fresh(adm)
    if adm:
        n = WIN - (C.adm - adm)
        found += ck.net_found({k: v[:n] for k, v in (C.nets.get(name) or {}).items()}, adm) if n > 28 else []
        if C.today - adm > 4 and sum(sum(p["usd"][max(0, n - 28):n]) for p in (C.places.get(name) or {}).values() if n > 0) >= 28:
            found.append({"k": "drop0", "x": "AdMob", "since": adm + 1, "b": None, "a": None, "rel": None, "exact": True, "sure": True})
    un = C.un.get(aid) or {}
    have["uninst"] = bool(un.get("ready")) and not un.get("stale")
    found += ck.impact_found(un.get("updates"), C.today)
    found += ck.gone_found([x for x in C.al["uninstall"] if str(x.get("app_id")) == aid])
    found += ck.cpi_found([x for x in C.al["cpi"] if str(x.get("app_id")) == aid])
    chk = (C.fo.get(key) or {}).get("chk")
    have["home"] = ((chk or {}).get("w") or {}).get("res") in ("theek", "gira") and C.today - ck.o(chk["wk"]) <= 28     # (a week's first day)
    found += ck.home_found(chk, C.today) if chk else []
    e = C.roi.get(aid) or {}
    roi = _read(C.out_dir, e["file"]) if e.get("file") and act and act.get("data_till") else {}
    known = (roi.get("cd") or {}).get("fthru")                  # the last final day of its country rows: the Organic part is theirs
    known = ck.o(known) if known else 0
    A["wk"] = monday(min(C.today, known + ck.FIN)) if known else None
    cut = money_of(C, A, marks, known, roi.get("rows") or ())
    if roi:
        end = min(ck.o(act["data_till"]), ck.o(roi["newest"]) if roi.get("newest") else 9 ** 9)
        ages, A["peer"], A["did"], every, A["free"] = visits(C.out_dir, roi, end, cut[0], cut[1], cut[3], monday(C.today), A["wk"])
        if cut[0] and min(end, known) >= cut[0] - ck.FIN:       # (all users' numbers behind the ads' ones: not known)
            for r in A["mon"]["rows"] + [dict(c="*", r=A["mon"]["r180"])]:
                if r["r"] is not None and every[r["c"]]:
                    r["f"] = ck.free(cut[2][r["c"]], r["r"], cut[0], *every[r["c"]])
                    if r["c"] == "*":
                        A["mon"]["f"] = r["f"]
        if fresh(end):                              # (else nothing about "now" can be said from them)
            A["table"] = [ck.returns(ages[j], j, end) for j in ck.AGES]
            A["table"].append(day60(roi.get("rows") or [], end, A["table"]))
            found += ck.ret_found(A["table"])
            have["ret"] = any(r["st"] != "nodata" for r in A["table"][:-1])       # (day 60 alone is only a hint)
        else:
            A["peer"], A["cost"], A["wk"] = {}, None, None
        A["acfg"] = [(ck.o(x["d"]), x.get("unit") or x.get("fmt"), x.get("j")) for x in ((roi.get("fc") or {}).get("acfg") or {}).get("ev") or []
                     if x.get("st") != "reverted" and x.get("d")]
    return A


def never(rbm, key, rows, today):
    """No Google Ads at all: the ads users' read of this build found none, and every day of the last 13 weeks says US$ 0 (not
    "not known": a new app whose ads users are not read yet has a cost). rows = the app's own ROI rows."""
    day = [(ck.o(r[0]), r[3]) for r in rows if len(r) > 3 and today - ck.o(r[0]) <= 98]
    last = max((x for x, usd in day if usd is not None), default=0)
    return ((rbm.PAID if isinstance(rbm.PAID, dict) else {}).get(key) or {}).get("st") == "none" and today - last <= STALE and \
        all(usd == 0 for x, usd in day if x <= last)


def money_of(C, A, marks, known, rows=()):
    """The ads money of one app into A → (its weekly day, {country of a line, "+", "*": its countries}, {the same: its sums},
    {country: its sums}). known = the last final day of all users' country rows: a few days behind = last week's answer stays
    till they are there. rows = the app's own ROI rows."""
    key, p = A["key"], paid(C.rbm, A["key"])
    if never(C.rbm, key, rows, C.today):            # (its free users are asked: finish)
        A["mon"].update(st="noads", opp=None)
        return None, {}, {}, {}
    if not p or C.today - p[3] > STALE:
        return None, {}, {}, None
    ccs, app, fthru, last = p
    t = min(C.today, (known if 0 < fthru - known <= ck.FIN else fthru) + ck.FIN)
    t = monday(t)                                   # (one answer a week, from Monday on: a line never flips day by day)
    ext, over = 0, False
    for (k, line), m in marks.items():
        if k == key and line.startswith("trial:"):
            ext += {"t15": 15, "t30": 30}.get(m["ans"], 0)
            over = over or m["ans"] == "tend"
    A["wk"] = min(t, A["wk"] or t)
    A["cost"] = {e: ck.cost_back(app, rows, e, H) for e, H in groups(A["wk"])}
    m = ck.money(ccs, app, t, last, ext, over)
    A["mon"] = dict(m, opp=None if m["trial"] else ck.chance(ccs, app, t, last))
    A["replay"] = ck.replay(ccs, app, t)
    A["till"]["paid"] = last
    for r in A["mon"]["rows"]:                      # "Wrong" / "We did this" on a money line: its countries, MARK_DAYS long
        r["hide"] = any(k == key and line.startswith(r["a"] + ":") and covers(line.split(":")[1].split("."), r["c"])
                        and m["ans"] in SHUT and C.today - ck.o(m["at"]) < MARK_DAYS for (k, line), m in marks.items())
    who = {"*": set(A["mon"]["on"]), "+": set(A["mon"]["rest"]), **{r["c"]: {r["c"]} for r in A["mon"]["rows"] if r["c"] in ccs}}
    return t, who, {k: ck.Group(app.a, app.n).of(ccs, v) for k, v in who.items()}, ccs


def covers(told, c):
    """Does an answer given on these countries hold for c? "*" (every ad) for all; "+" and "*" are one when no country has an
    answer of its own any more."""
    return "*" in told or c in told or c == "*" and "+" in told


def share(x):
    """How much of the ads' cost came back from these users, by the last day known of all of them."""
    return x.get("r30", x["r7"]) / x["sp"]


def costs(A, kind, e):
    """These apps with enough installs from Google Ads in the 28 days to e, by the share of the ads' cost that came back, the best first
    → [{"id", "me": this app, "n", "sp", "r7", "r30", "cc": [[country, share of those installs]] the top 5 of 1 % or more}]."""
    out = []
    for x in kind:
        c, cc = (x["cost"] or {}).get(e), (x["peer"].get(e) or {}).get("cc") or {}
        if c:
            n = sum(cc.values())
            out.append(dict(c, id=x["id"], me=x is A, cc=[[c, cc[c] / n] for c in sorted(cc, key=lambda c: -cc[c])[:5] if cc[c] >= .01 * n]))
    return sorted(out, key=lambda x: -share(x))


def beside(A, apps):
    """This app beside the owner's other apps of its kind → {"n": how many, "k": how many of them "rows" are against, "h", "of": [first,
    last install day], "cost": costs(), "rows": ck.peers()}. Every number is of one group of users (owner, 2 Jan 2027: "a period nu
    j jovanu hoi / 7 days ma new user ne 30 me old user ne avu no hoi"): the newest 28 install days with 30 finished days in every
    app; where the cost cannot be compared on them (an app too new), the newest with 7."""
    same = [x for x in apps if x["cat"] and x["cat"] == A["cat"] and x["wk"]]
    kind, out = [x for x in same if x["peer"] or x["cost"]], []      # (an app that nobody installed in those weeks moves no week)
    if A in kind:
        top = max(x["wk"] for x in kind)            # (an app three weeks behind waits alone)
        t = min(x["wk"] for x in kind if x["wk"] > top - 21)
        for H in (30, 7):
            e = t - ck.FIN - H
            them = [x["peer"][e] for x in kind if x is not A and "d1" in x["peer"].get(e, ())]
            out.append({"k": len(them), "h": H, "of": [ck.iso(e - 27), ck.iso(e)], "cost": costs(A, kind, e), "rows": ck.peers(A["peer"].get(e) or {}, them)})
    both = [g for g in out if {x["me"] for x in g["cost"]} == {True, False}] or [g for g in out if g["rows"]] or out
    return dict(both[0] if both else {"k": 0, "h": None, "of": None, "cost": [], "rows": []}, n=sum(x is not A for x in same))


def behind(cost):
    """This app's share of the cost back against the middle one of the others → −.3 = 30 % less, or None (nothing to compare)."""
    mine, them = ([share(x) for x in cost if x["me"] is me] for me in (True, False))
    mid = statistics.median(them) if them else 0
    return mine[0] / mid - 1 if mine and mid else None


def finish(A, apps, book, marks, off, today, go=ck.FREE):
    """The answer of one app, now that every app's numbers are known."""
    others = [x["S"] for x in apps if x is not A and x["S"]]
    evs = ck.events(A["found"], A["S"], A["rels"], others, A["acfg"], A["till"].get("fin"), today)
    for e in evs:
        e["st"] = ck.ev_state(e)
    answer(evs, book, marks, A["key"])
    keep_book(book, evs, marks, A["key"], A["rels"], today, A["have"])
    side = beside(A, apps)
    peer = side["rows"]
    low = [{"rel": r} for r in [behind(side["cost"])] if r is not None]
    have, mon = dict(A["have"], peer=bool(peer or low)), ck.worth(A["mon"], go)
    have["money"] = mon["st"] not in ("nodata", "wait", "cut")
    names = lambda r: mon["on"] if r["c"] == "*" else mon["rest"] if r["c"] == "+" else [r["c"]]
    down = {c for r in mon["rows"] if r["a"] != "raise" for c in names(r)}
    A["cut"] = {**{c: d for c, d in A["cut"].items() if today - ck.o(d) <= ck.AGO}, **dict.fromkeys(down, ck.iso(today))}
    if mon["st"] == "noads" and not mon["opp"] and A["cut"]:         # (told by a forecast, on US$ 100 and more: no "start" either)
        mon["opp"] = {"by": "ads", "r": None, "h": None, "cc": []}
    if mon.get("opp"):                              # (told to stop or halve, alone or with others: not offered for AGO days)
        mon["opp"] = dict(ck.left(mon["opp"], {*A["cut"], *mon["weak"], *(c for r in mon["rows"] for c in names(r))}), cut=bool(A["cut"]))
        if any(r["a"] != "raise" and r["c"] == "*" for r in mon["rows"]):
            mon["opp"].update(cc=[], n=0)           # ("Stop ads: all countries" and "More ads in …" do not go together)
    if mon["st"] == "noads" and not mon["opp"]:     # (no ads, and no answer of its own from the last months)
        mon["opp"] = ck.as_good(A["free"], [x["free"] for x in apps if x is not A])
    if mon.get("opp"):                              # (an answer holds for the whole line: the next best countries are no news)
        mon["opp"]["hide"] = any(k == A["key"] and i.startswith("start:") and m["ans"] in SHUT and today - ck.o(m["at"]) < MARK_DAYS
                                 for (k, i), m in marks.items())
    st, line, usd = ck.parts(evs, mon, off)
    chk = ck.checks(have, evs, mon, peer + low)
    why = {"money": mon["st"] if mon["st"] in ("noads", "wait", "cut") else None, "cpi": "noads" if mon["st"] == "noads" else None,
           "peer": None if peer or not A["wk"] else "alone" if not side["n"] else "few"}
    for c in chk:
        if why.get(c["id"]) and (c["st"] == "nodata" or c["id"] == "money"):
            c["why"] = why[c["id"]]
            c["st"] = "ok" if why[c["id"]] == "noads" else c["st"]
    n = {s: sum(c["st"] == s for c in chk) for s in ("bad", "watch", "nodata")}
    for e in evs:
        e["since"] = ck.iso(e["since"])
    for p in line:
        if "since" in p:
            p["since"] = ck.iso(p["since"])
    past = sorted((dict(x, id=i) for i, x in book.items() if not x.get("w") and i not in {e["id"] for e in evs}), key=lambda x: x["last"], reverse=True)
    body = {"v": V, "key": A["key"], "till": {k: ck.iso(v) if v else None for k, v in A["till"].items()}, "st": st, "p": line,
            "ev": evs, "money": {"st": mon["st"], "rows": mon["rows"], **{k: mon.get(k) for k in ("r180", "o", "h", "s7", "new", "opp")}},
            "trial": mon["trial"], "ret": [{k: ck.iso(v) if k == "since" and v else v for k, v in r.items() if k not in ("w", "mix")} for r in A["table"]],
            "peer": dict(side, cat=A["cat"]), "checks": chk,
            "past": [{k: x.get(k) for k in ("id", "k", "x", "since", "first", "last", "b", "a", "ans", "res")} for x in past[:PAST_N]]}
    return _round(body), dict(st=st, p=_round(line), nb=n["bad"], nw=n["watch"], nd=n["nodata"], n=len(chk), usd=_r(float(usd), 3),
                              mon=mon["st"])


# ── the step ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _clean(out_dir, keep=()):
    for f in os.listdir(out_dir) if os.path.isdir(out_dir) else []:
        if (APP_RE.match(f) or f == INDEX) and f not in keep:
            os.remove(os.path.join(out_dir, f))


def off(out_dir):
    global LINE
    LINE = None
    _clean(out_dir)


def pop_line():
    global LINE
    line, LINE = LINE, None
    return line


def score(led, apps):
    """{kind: [right, judged, apps]}: problems from the ledger, the money rule from its replay on the apps' own last 12
    months; "err" = how far its 180-day share usually was from what really came back."""
    res = [(k, x["res"]) for k, b in led["apps"].items() for x in b.values() if x.get("res")]
    out = {"problem": [sum(r == "right" for _, r in res), len(res), len({k for k, _ in res})]}
    for k in ("stop", "half", "raise", "start"):
        v = [a["replay"][k] for a in apps if a.get("replay")]
        out[k] = [sum(x[0] for x in v), sum(x[1] for x in v), sum(x[1] > 0 for x in v)]
    err = [e for a in apps for e in (a.get("replay") or {}).get("err") or ()]
    out["err"] = _r(statistics.median(err), 2) if len(err) >= 50 else None
    return out


def learnt(apps):
    """What the owner's own changes did, over every app and country: free users when ads stopped, return when they grew."""
    out = {}
    for k in ("stop", "raise"):
        v = [x[1] for a in apps for x in a["did"] if x[0] == k]
        if len(v) >= 5:
            out[k] = {"n": len(v), "ch": _r(float(statistics.median(v)), 3)}
    return out


def run(dashboard, data_dir, out_dir, s=None, now=None, med=None):
    """This build's files → HEADER_PATHS, or [] (nothing to check)."""
    from .fetch.ga4_uninstall import file_key
    global LINE
    LINE = None
    now = now or datetime.now(timezone.utc)
    today = (now + timedelta(hours=5, minutes=30)).date().toordinal()          # (IST: the owner's day)
    cat = {}
    for c in dashboard.get("apps_catalog") or []:
        if c.get("app_id") and c.get("app_name") and c.get("selected", True):
            cat.setdefault(str(c["app_id"]), c["app_name"])
    marks, led = load_marks(data_dir), load_ledger(data_dir)
    C, apps, lost = Ctx(dashboard, data_dir, out_dir, med, today), [], []
    for aid, name in sorted(cat.items(), key=lambda x: x[1]):
        try:
            apps.append(look(C, aid, name, file_key(aid), marks))
        except Exception as e:                      # one app costs only itself: no file and no line of it this build
            lost.append(type(e).__name__)
    apps = [a for a in apps if a["have"].get("data")]
    bad = tuple(k for k, v in score(led, apps).items() if k != "err" and v[1] >= SCORE_N and v[0] < SCORE_MIN * v[1])
    did = learnt(apps)
    go = min(1.0, max(0.0, -did["stop"]["ch"])) if "stop" in did else ck.FREE
    ptr, keep = {}, {INDEX}
    for A in apps:
        f, book = "check_%s.json.gz" % A["key"], copy.deepcopy(led["apps"].get(A["key"]) or {})
        A["cut"] = led.setdefault("cut", {}).get(A["key"]) or {}         # {country: the last day a line told to stop or halve it}
        try:
            body, x = finish(A, apps, book, marks, bad, today, go)
        except Exception as e:
            lost.append(type(e).__name__)
            continue
        write_json_gz_stable(os.path.join(out_dir, f), body)
        ptr[A["key"]], led["apps"][A["key"]], led["cut"][A["key"]] = dict(x, id=A["id"]), book, A["cut"]
        keep.add(f)
    if not ptr:
        _clean(out_dir)
        if lost:
            raise RuntimeError("every app failed")
        return []
    write_json_gz_stable(os.path.join(out_dir, INDEX), {"v": V, "at": ck.iso(today), "apps": ptr,
                                                        "score": score(led, apps), "learn": did, "off": list(bad)})
    _clean(out_dir, keep)
    save_ledger(data_dir, led)
    n = {}
    for x in ptr.values():
        n[x["st"]] = n.get(x["st"], 0) + 1
    LINE = "check: apps %d, %s" % (len(ptr), ", ".join("%s %d" % (k, n.get(k, 0)) for k in ck.ORDER))
    if lost:
        print("check apps skipped: %s" % lost[0], file=sys.stderr)
    return list(HEADER_PATHS)
