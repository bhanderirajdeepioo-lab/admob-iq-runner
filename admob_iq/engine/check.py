"""🔎 Check now: one app's whole check and its one line (pure rules: no I/O, no clock, no words).

Owner, 28 Dec 2026: "aa app ma check now kru atle aa app nu badhu j kai de … kai pb hoi to … kai miss na thai … short ma j";
"ak line ma ak app nu decision". One engine for both: the same check runs for every app on every full build, its one line
comes out of it, and a tap opens the whole answer. The engine gives codes and numbers, the page makes the words (so the
currency can flip); check_build reads the files, keeps the ledger and the answers.

  found    what the other engines already say (returning users, time, ads per user, uninstalls, CPI, Home reached) and is
           still true, plus the checks they lack: return day 1 … 60 against the same countries, an ad place or network
           that stopped earning, users without ads, income per user. Each with the day it began in the data.
  events   findings with one cause → ONE event: its day, what else changed that day, why (an update / the owner's own ads
           / every app / not known) and whether two different sources say it. Not sure = "watch", never on the line.
  money    Google Ads users' own revenue ÷ their Google Ads cost (never the ROI board's verdict): the last 28 finished
           install days × the growth older installs really had, the same answer 4 weeks in a row, for each country with
           enough cost and for all the small ones together; told only where the organic users that go with the ads do not
           pay for them either.
  chance   where more ads should pay: the app's own ads pay back well and so did a country's, but few run there now; or an app
           without ads whose free users are as good as the other apps'. Else what was seen, so "no" has its reason too.
  checks   every check by name: ok | bad | watch | nodata. A missing input is "nodata", never "ok": that is how "nothing
           missed" can be read off the page.

Long windows only (14 / 28 days against 28 … 84): one day never makes a line. Days are ordinals here (date.toordinal)."""
import math
import re
import statistics
from datetime import date
from operator import sub

CHECKS = ("data", "update", "home", "ret", "old", "time", "new", "uninst", "adsu", "ecpm", "rev", "place", "net", "money",
          "cpi", "peer")
OF = {"sess": "time", "drop0": "data", "impact": "update", "ret1": "ret", "ret3": "ret", "ret7": "ret", "ret14": "ret",
      "ret30": "ret", "ret60": "ret"}               # a measure whose check has another name
SRC = {"old": "users", "time": "use", "sess": "use", "adsu": "ads", "ecpm": "ads", "rev": "ads", "place": "ads", "net": "ads",
       "uninst": "gone", "home": "screens", "new": "installs", "cpi": "gads", "drop0": "data", "impact": "update"}   # (retN: "users")
MIXED = {"old", "time", "sess", "adsu", "ecpm", "rev", "new", "uninst", "cpi"}   # a change in who is new explains these
HARD = ("place", "net", "home", "drop0")            # a fact with its own day, not an average that moved
KEEP = 75                                           # a closed alert, and a fall nobody answered, is looked at this long
JOIN = 7                                            # findings this close are one event …
REL_BACK, REL_FWD = 7, 3                            # … an update from 7 days before to 3 days after it is its cause
AGES = (1, 3, 7, 14, 30)
FIN = 7                                             # GA4's numbers are final after 7 days
# money
UP, STOP, HALF = 1.30, .75, .85                     # back in 90 days ≥ 130 % = raise; in 180 days < 75 % = stop, < 85 % = half
MIN28, MIN7, WEEKS = 500, 20, 4                     # US$ in the 28 days, US$ in the last 7, weeks with the same answer
TRIAL = 45
STEPS = (7, 14, 30, 60, 90, 180)
SURE = .60                                          # a forecast this low two weeks in a row is told as stop (engine low)
FREE = .60                                          # organic new users that go when a country's ads stop (measured: learnt)
AGO, PLACES = 91, 12                                # the app's last own answer is at most this old; countries an opportunity names
AS_GOOD = (.8, 1.0)                                 # free users' 30-day money and day-7 return against the owner's other apps
OPEN_N = 6                                          # measures an event shows
CATS = (("gallery", r"gallery|album"), ("calculator", r"calculator|calc\b"), ("messages", r"messages?\b|messaging|\bsms\b"),
        ("phone", r"caller|dialer|phone call|\bcalls?\b"), ("calendar", r"calendar"), ("alarm", r"alarm|clock|stopwatch"),
        ("music", r"music|mp3"), ("pdf", r"\bpdf\b"), ("weather", r"weather"), ("launcher", r"launcher"),
        ("keyboard", r"keyboard"), ("scanner", r"scanner|\bqr\b"), ("recorder", r"recorder"), ("files", r"file manager"),
        ("cleaner", r"cleaner"), ("video", r"video|player"), ("notes", r"\bnotes?\b|notepad"), ("compass", r"compass"))


def o(s):
    return date.fromisoformat(s[:10]).toordinal()


def iso(n):
    return date.fromordinal(n).isoformat()


def cat_of(name):
    """The kind of app by the earliest such word in its name (a "Demo Calculator with Caller ID" is a calculator), or None."""
    hit = [(m.start(), c) for c, rx in CATS for m in [re.search(rx, name or "", re.I)] if m]
    return min(hit)[1] if hit else None


class Ser:
    """One number a day from day a (an ordinal); None = not known."""
    __slots__ = ("a", "v")

    def __init__(self, a, v):
        self.a, self.v = a, v

    def span(self, lo, hi):
        return [x for x in self.v[max(0, lo - self.a):max(0, hi - self.a + 1)] if x is not None]

    def mean(self, lo, hi):
        """The days' mean, None when under 60 % of them are known."""
        v = self.span(lo, hi)
        return sum(v) / len(v) if v and len(v) >= .6 * (hi - lo + 1) else None

    def last(self):
        return next((self.a + i for i in range(len(self.v) - 1, -1, -1) if self.v[i] is not None), None)


def ratio(a, b):
    """Two series of the same start → a ÷ b by day (None where one is not known or b is 0)."""
    return Ser(a.a, [None if x is None or not y else x / y for x, y in zip(a.v, b.v)])


def change(b, a):
    return a / b - 1 if a is not None and b else None


def step(v, back=28, least=7):
    """A daily list's one step down: the day it fits best as one level for up to `back` days before it and another from it
    to the end (≥ least days) → (index, level before, level after) or None when it never fell."""
    n, s = len(v), [0.0]
    for x in v:
        s.append(s[-1] + x)
    best = None
    for t in range(back, n - least + 1):
        b, a, m = (s[t] - s[t - back]) / back, (s[n] - s[t]) / (n - t), n - t
        if a < b:
            g = (b - a) ** 2 * back * m / (back + m)
            if best is None or g > best[0]:
                best = (g, t, b, a)
    return best[1:] if best else None


# ── findings: what the other engines say ───────────────────────────────────────────────────────────────────────────────
ACT = {"ret_dau": "old", "sess": "sess", "time": "time", "ads": "adsu", "ecpm": "ecpm"}


def use_of(S, b, end):
    """"Fewer opens and less time" is one alert there, with the numbers of the one that moved more: which of the two it is,
    by its size (opens a day are single numbers, seconds a day are hundreds)."""
    lv = {k: S[k].mean(end - 83, end) for k in ("sess", "time") if S.get(k)}
    return min((k for k in lv if lv[k]), key=lambda k: abs(math.log(lv[k] / b)), default=None)


def still(ser, before, now, end):
    """Is at least half of a fall (before → now) still there in the last 14 days up to end? → the level now, or None."""
    m = ser.mean(end - 13, end) if ser and end else None
    return m if m is not None and before and now is not None and (before - m) * (1 if before > now else -1) \
        >= .5 * abs(before - now) else None


def began(ser, since, end):
    """The day a fall really began: its best one step from two weeks before the alert's own start on (an alert starts where
    its test first said so) → (day, level in the 28 days before it, level now) or None."""
    v = [ser.v[d - ser.a] if 0 <= d - ser.a < len(ser.v) else None for d in range(since - 42, end + 1)]
    known = [x for x in v if x is not None]
    if len(known) < .8 * len(v):
        return None
    m = statistics.median(known)
    s = step([m if x is None else x for x in v])
    return (since - 42 + s[0], s[1], sum(known[-14:]) / 14 if len(v) - s[0] >= 14 else s[2]) if s else None


def act_found(changes, S, end):
    """The Active users tab's findings that still hold, one per measure: the open one, else the newest closed in the last
    KEEP days whose fall never came back (that engine closes an alert once its own "before" days have moved past it)."""
    best = {}
    for x in (changes.get("open") or []) + [x for x in changes.get("closed") or [] if (x.get("closed") or "") >= iso(end - KEEP)]:
        k, b, a = ACT.get(x.get("metric")), x.get("before"), x.get("now")
        if x.get("metric") == "usage" and b:
            k = use_of(S, b, end)
        if x.get("dir") != "down" or x.get("family") not in ("act_drift", "act_slow") or not k or not b or a is None \
                or not x.get("started"):
            continue
        if k in ("adsu", "ecpm") and S.get("every"):    # that tab counts AdMob's own network only, which falls too when another ad
            s = began(S[k], o(x["started"]), end)       # source takes over a part: told only where every source together fell a tenth
            if not s or s[2] > .9 * s[1]:
                continue
            b, a = s[1:]
        shut, m = bool(x.get("closed")), None
        if k in S:
            m = still(S[k], b, a, end)
            if shut and m is None:
                continue
        elif shut:
            continue
        a, since = m if shut else a, o(x["started"])
        if k not in best or (shut, -since) < (best[k]["old"], -best[k]["since"]):
            best[k] = {"k": k, "since": since, "b": b, "a": a, "rel": a / b - 1, "old": shut}
    for k, f in best.items():
        s = began(S[k], f["since"], end) if k in S else None
        if s and s[2] < .97 * s[1]:
            f.update(since=s[0], b=s[1], a=s[2], rel=s[2] / s[1] - 1)
    return list(best.values())


def gone_found(alerts):
    """The Uninstall tab's open alerts that say more people leave."""
    return [{"k": "uninst", "since": o(x["started"]), "b": x["before"], "a": x["now"], "rel": x.get("rel") or 0,
             "u": x.get("unit")} for x in alerts
            if x.get("dir") == "up" and x.get("family") not in ("impact", "impact_late") and x.get("started")
            and x.get("before") and x.get("now") is not None and x.get("severity") != "good"]


IMPACT = {"returning_dau": "old", "new_d1": "ret1", "new_d7": "ret7", "sessions": "sess", "time": "time", "arpdau": "adsu",
          "uninstall_d0": "uninst"}


def impact_found(updates, end):
    """The updates the Uninstall tab's update check says to stop (its own before / after test): a second voice."""
    return [{"k": "impact", "x": u.get("label"), "f": IMPACT.get((u.get("head") or {}).get("row")), "since": o(u["date"]),
             "b": None, "a": None, "rel": None, "exact": True} for u in updates or []
            if u.get("level") in ("halt", "hold") and u.get("date") and o(u["date"]) >= end - KEEP]


def cpi_found(alerts):
    """The CPI vs eCPM tab's open app alerts: a dearer install, a lower eCPM, fewer ads per user."""
    fam = {"CPI": ("cpi", "up"), "ECPM": ("ecpm", "down"), "IPU": ("adsu", "down")}
    return [{"k": fam[x["family"]][0], "since": o(x["since"]), "b": x.get("before"), "a": x.get("now"), "rel": x["rel"]}
            for x in alerts if x.get("family") in fam and x.get("dir") == fam[x["family"]][1] and x.get("since")
            and x.get("rel") is not None]


def home_found(chk, end):
    """The First open tab: fewer new users reached Home after an update (its own 3-days-after check), or in the last full
    week. "ag" = the share of the big countries that say the same."""
    out, w = [], (chk or {}).get("w") or {}
    for u in ((chk or {}).get("upd") or [])[:3]:
        if u.get("res") == "fell" and o(u["d"]) >= end - 45:
            out.append({"k": "home", "since": o(u["d"]), "b": u["b"] / 100, "a": u["a"] / 100, "rel": u["a"] / u["b"] - 1,
                        "relv": u.get("v"), "sure": (u.get("ag") or 0) >= .6 and (u.get("nb") or 0) >= 3})
            break
    if w.get("res") == "gira" and not out:
        out.append({"k": "home", "since": o(chk["wk"]) - 7 * (max(w.get("n") or 1, 1) - 1), "b": w["np"] / 100,
                    "a": w["wp"] / 100, "rel": w["wp"] / w["np"] - 1, "sure": (w.get("ag") or 0) >= .6 and (w.get("nb") or 0) >= 3})
    return out


# ── findings: return visits, the same countries ──────────────────────────────────────────────────────────────────────
def returns(cc, j, end, back=84, least=100):
    """Do new users still come back on day j as before? cc = {country: {install day: (users back, new users)}}. The last 28
    install days final for that age against the `back` days before them, country by country: "before" is what TODAY's
    countries would have given at their own earlier rate, so a new country never looks like a fall.
    → {"j", "b", "a", "rel", "n", "w" (its own usual weekly wobble), "st", "since"} (st "nodata": too few new users)."""
    e = end - j - FIN
    lo, cut = e - 27 - back, e - 27
    day, base = {}, {}
    for c, rows in cc.items():
        x = [rows[d] for d in range(lo, cut) if d in rows]
        r, n = sum(v[0] for v in x), sum(v[1] for v in x)
        if n >= least:
            base[c] = r / n
    tot = 0
    for c, rows in cc.items():
        tot += sum(rows[d][1] for d in range(cut, e + 1) if d in rows)
        for d, (r, n) in (rows.items() if c in base else ()):
            if lo <= d <= e:
                t = day.setdefault(d, [0, 0.0, 0])
                t[0] += r
                t[1] += n * base[c]
                t[2] += n
    out = {"j": j, "b": None, "a": None, "rel": None, "n": 0, "w": None, "st": "nodata", "since": None}

    def pool(a, z):
        v = [day[d] for d in range(a, z + 1) if d in day]
        return [sum(t[i] for t in v) for i in range(3)]
    r, x, n = pool(cut, e)
    if n < 1000 or n < .5 * tot or not x:
        return out
    was = pool(lo, cut - 1)
    out["mix"] = x / n * was[2] / was[0] if was[0] else None      # what today's countries alone changed (day 60 uses it)
    wk = [w[0] / w[1] - 1 for w in (pool(cut - 7 * i, cut - 7 * i + 6) for i in range(1, back // 7 + 1)) if w[1] > 0 and w[2] >= least]
    w = statistics.median(abs(v - statistics.median(wk)) for v in wk) * 1.48 if len(wk) >= 6 else None
    out.update(b=x / n, a=r / n, rel=r / x - 1, n=n, w=w, st="ok")
    if w is None:
        return out
    need = max(.10, 2 * w)
    halves = [pool(cut, cut + 13), pool(cut + 14, e)]
    if out["rel"] <= -need and all(h[1] and h[0] / h[1] - 1 <= -.6 * need for h in halves):
        ds = [d for d in range(lo, e + 1) if d in day and day[d][1]]
        s = step([day[d][0] / day[d][1] for d in ds]) if len(ds) >= 49 else None
        out.update(st="fell", since=(ds[s[0]] if s else cut) + j)
    elif out["rel"] >= need:
        out["st"] = "up"
    return out


def ret_found(table):
    return [{"k": "ret%d" % r["j"], "since": r["since"], "b": r["b"], "a": r["a"], "rel": r["rel"], "j": r["j"]}
            for r in table if r["st"] == "fell" and r["since"]]


# ── findings: AdMob ────────────────────────────────────────────────────────────────────────────────────────────────────
def group(name):
    """An ad unit's place: its name without the ending that only numbers it (splash_1 / splash_2, _high / _low)."""
    s = re.sub(r"([ _-]+(\d+|first|second|third|high|medium|low|hf|mf|lf|new|old|backup))+$", "", (name or "").strip(), flags=re.I)
    return s or name or "?"


PLAIN = re.compile(r"admob|app_?open|interstitial|inter|native|banner|activity|backfill|water(fall)?|\bads?\b|\bapp\b", re.I)


def alike(a, b):
    """Two ad units of one place by name: a word of 3+ letters of one inside a word of the other ("after_call_box",
    "aftercall_banner"), the words every ad unit has left out."""
    x, y = (set(re.findall(r"[a-z]{3,}", PLAIN.sub(" ", (n or "").replace("_", " ").lower()))) for n in (a, b))
    return any(p in q or q in p for p in x for q in y)


def _lvl(v, t, back=28):
    n = len(v)
    return sum(v[t - back:t]) / back, sum(v[t:]) / (n - t)


def place_found(places, users, new, end, usd=10.0, share=.01, fall=.6):
    """Ad places that stopped earning. places = {(name, format): {"usd", "req", "mat", "imp": one number a day, the last
    one = end}}; users / new = the app's active and new users on the same days (GA4's last days not known: their last
    level). The day is found on its income per user (fewer users are not the place's fault). It counts when it made ≥ usd a
    day and ≥ share of the app's income; its income per user AND per new user must be down ≥ fall and stay there (a place
    only new users see also earns less when ads stop), and it did not only move: a place with a like name, or one of its
    format that is new, took its income over."""
    out = []
    if not places:
        return out
    tot = [sum(p["usd"][i] for p in places.values()) for i in range(len(next(iter(places.values()))["usd"]))]
    n = len(tot)
    for key, p in places.items():
        v = [y / max(x, 1) for y, x in zip(p["usd"], users)]
        s = step([math.log(max(x, .05 * sum(v) / n)) for x in v]) if any(v) else None      # (log: a stop beats a slow slide)
        if not s:
            continue
        t = s[0]
        b, a = _lvl(p["usd"], t)
        if b < usd or b < share * _lvl(tot, t)[0]:
            continue
        ru, rn = (max(.01, y / x) if x else 1 for x, y in (_lvl(users, t), _lvl(new, t)))
        lim = (1 - fall) * min(1, ru, rn)
        if a > lim * b or sum(p["usd"][-7:]) / 7 > lim * b:
            continue
        gain = 0.0
        for k2, q in places.items():
            if k2 != key:
                b2, a2 = _lvl(q["usd"], t)
                if a2 >= 1.5 * b2 * max(ru, rn) and (alike(key[0], k2[0]) or k2[1] == key[1] and b2 < .1 * a2):
                    gain += a2 - b2 * max(ru, rn)
        if gain >= .5 * (b - a):
            continue
        m = {f: _lvl(p[f], t) for f in ("req", "mat", "imp")}
        x = {"req": change(m["req"][0] / ru, m["req"][1])}
        for f, num, den in (("match", "mat", "req"), ("show", "imp", "mat")):
            if m[den][0] and m[den][1] and m[num][0]:
                x[f] = (m[num][1] / m[den][1]) / (m[num][0] / m[den][0]) - 1
        if m["imp"][0] and m["imp"][1]:
            x["price"] = (a / m["imp"][1]) / (b / m["imp"][0]) - 1
        x = {f: v for f, v in x.items() if v is not None}
        now = sum(p["usd"][-14:]) / 14 if n - t >= 14 else a
        out.append({"k": "place", "x": key[0], "f": key[1], "since": end - n + 1 + t, "b": b, "a": now, "rel": now / b - 1,
                    "lost": max(0, b * min(1, ru) - now), "note": min(x, key=x.get) if x else None, "exact": True})
    return sorted(out, key=lambda x: -x["lost"])


def net_found(nets, end):
    """An ad network that brought ≥ 10 % of the app's income and now brings under a third of that share."""
    out = []
    if not nets:
        return out
    n = len(next(iter(nets.values())))
    tot = [sum(v[i] for v in nets.values()) for i in range(n)]
    for x, v in nets.items():
        s = step([a / t if t else 0.0 for a, t in zip(v, tot)])
        if not s or s[1] < .10 or s[2] > s[1] / 3:
            continue
        b, a = _lvl(v, s[0])
        if b < 10 or sum(v[-7:]) > .34 * s[1] * sum(tot[-7:]):
            continue
        out.append({"k": "net", "x": x, "since": end - n + 1 + s[0], "b": s[1], "a": s[2], "rel": s[2] / s[1] - 1, "exact": True})
    return out


def level_found(k, ser, end, fall, floor):
    """A steady lower level nobody else watches (k "new": users without ads; "rev": income per user): the last 14 days
    against the 56 before them, both weeks of it down."""
    b, a = ser.mean(end - 69, end - 14), ser.mean(end - 13, end)
    w = [change(b, ser.mean(end - 13 + 7 * i, end - 7 + 7 * i)) for i in (0, 1)]
    if a is None or not b or b < floor or change(b, a) > -fall or None in w or max(w) > -.8 * fall:
        return []
    v = [ser.v[d - ser.a] if 0 <= d - ser.a < len(ser.v) else None for d in range(end - 69, end + 1)]
    m = statistics.median(x for x in v if x is not None)
    s = step([m if x is None else x for x in v])
    return [{"k": k, "since": end - 69 + s[0] if s else end - 13, "b": b, "a": a, "rel": a / b - 1}]


# ── events ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def moved(ser, day, before=28, gap=7, after=14):
    """A series around a day: (mean of `before` days up to a week before it, mean of the `after` days around it)."""
    return ser.mean(day - gap - before, day - gap - 1), ser.mean(day - gap, day - gap + after - 1)


def own_ads(S, day, down=False):
    """Did the owner's ads, or a flood of new users, change around that day? → what moved, or None. New users under 0.6 ×
    or over 1.67 ×, or the share of them from ads ± 15 points: who is new explains the app's averages then. down: only
    fewer of them explain it (more new users never make fewer returning ones)."""
    n, g = S.get("new"), S.get("ads")
    if n is None:
        return None
    (nb, na), (gb, ga) = moved(n, day), moved(g, day) if g is not None else (None, None)
    if not nb or na is None:
        return None
    if gb is not None and ga is not None:
        sb, sa = min(1, gb / nb), min(1, ga / na) if na else 0
        if down and ga >= .6 * gb and na >= .6 * nb:
            return None
        if abs(sa - sb) > .15 or (max(gb, ga) > .15 * max(nb, na) and not .6 <= (ga + 1) / (gb + 1) <= 1.67):
            return {"k": "ads", "b": gb, "a": ga}
    return None if .6 <= na / nb <= (9e9 if down else 1.67) else {"k": "users", "b": nb, "a": na}


def everywhere(k, day, rel, others):
    """Did the same number fall in at least half of the other apps (4 or more with data) in those same two weeks?"""
    v = [change(*moved(s[k], day, gap=0)) for s in others if s.get(k) is not None]
    v = [x for x in v if x is not None]
    return len(v) >= 4 and sum(x <= .5 * rel for x in v) >= len(v) / 2


def src(k):
    return SRC.get(k) or "users"


def events(found, S, rels, others=(), acfg=(), end=None, today=None):
    """Findings → events, newest cause first in time, one per cause. rels = [(day, version)] of the app, acfg = [(day,
    ad place or format, change)] = the ad setting changes the ROI tab found, end = the app's last final day (today: where its
    data stopped long ago, old news is old all the same)."""
    ev = []
    for f in sorted(found, key=lambda f: (f["since"], f["k"])):
        near = [r for r in rels if r[0] - REL_FWD <= f["since"] <= r[0] + 14]
        r, gads = max(near)[0] if near else None, f["k"] == "cpi"     # (what an install costs is about the ads: on its own)
        hit = next((e for e in ev if e["gads"] == gads and (f["since"] <= e["d0"] + JOIN or (r and r == e["r"]))), None)
        if hit is None:
            ev.append({"d0": f["since"], "r": r, "gads": gads, "f": [f]})
        else:
            hit["f"].append(f)
            hit["r"] = hit["r"] or r
    out = []
    for e in ev:
        fs, seen = [], set()
        for f in sorted(e["f"], key=lambda f: (f["k"] == "impact", not f.get("exact"), f["k"] != "home", -abs(f["rel"] or 0))):
            if (f["k"], f.get("x")) not in seen:            # (the same measure from two engines: once)
                seen.add((f["k"], f.get("x")))
                fs.append(f)
        exact = [f["since"] for f in fs if f.get("exact") or f["k"] == "home"]
        day = min(exact) if exact else e["d0"]
        near = [r for r in rels if day - REL_BACK <= r[0] <= day + REL_FWD and not e["gads"]]
        rel = min(reversed(near), key=lambda r: (not r[1], abs(day - r[0]))) if near else None      # (a named version first)
        say = [f for f in fs if f["k"] != "impact"] or fs          # (the update check is a voice, not a measure of its own)
        mine = [own_ads(S, f["since"] - f.get("j", 0), f["k"] in ("old", "new")) for f in say]
        hard = [f for f in fs if f["k"] in HARD]
        kind = "update" if rel else "gads" if e["gads"] else "unknown"
        if not hard and all(mine):
            kind = "own"
        elif not hard and all(f["k"] in MIXED and everywhere(f["k"], f["since"], f["rel"], others) for f in say):
            kind = "market"
        same = [{"k": "rel", "x": r[1], "d": iso(r[0])} for r in near]
        same += [dict(m, d=None) for m in [next((m for m in mine if m), None)] if m]
        same += [{"k": "acfg", "x": a[1], "m": a[2], "d": iso(a[0])} for a in acfg
                 if abs(a[0] - day) <= 3 and a[1] not in {f.get("x") for f in fs}][:2]
        lost, says = sum(f["lost"] for f in fs if f["k"] == "place"), {src(f["k"]) for f in fs}
        inc = (S["rev"].mean(day - 28, day - 1), S["rev"].mean(max(day, end - 13), end)) if S.get("rev") and end else (None, None)
        less = (change(*inc) or 0) <= -.10          # (fewer or cheaper ads matter only when a user really earns less)
        fell = (inc[0] - inc[1]) * (S["a1"].mean(end - 13, end) or 0) if less and S.get("a1") else 0
        out.append({"since": day, "kind": kind, "rel": rel[1] if rel else None, "rd": iso(rel[0]) if rel else None,
                    "conf": lost > 0 or any(f.get("sure") for f in fs) or len(says) > 1 and (less or not says <= {"ads", "update"}),
                    "late": bool(end) and day < max(end, (today or end) - FIN) - KEEP, "lost": max(lost, fell), "inc": inc if None not in inc else None, "same": same[:4],
                    "every": bool(S.get("every")),          # (its ads and income are every ad source's: the page says so)
                    "m": [{f: x.get(f) for f in ("k", "b", "a", "rel", "x", "f", "u", "note") if x.get(f) is not None}
                          for x in fs[:OPEN_N]]})
    return sorted(out, key=lambda e: -e["since"])


def ev_state(e):
    """bad = two sources (or a hard fact) say it, it is the app's own and it began in the last KEEP days; the owner's own ads
    and a move every app had are known, one number alone is only a watch."""
    return "known" if e["kind"] in ("own", "market") else "bad" if e["conf"] and not e["late"] else "watch"


# ── money: Google Ads users only ───────────────────────────────────────────────────────────────────────────────────────
class Paid:
    """One country's (or the app's) Google Ads installs by install day: US$ spent, and what those users had earned by day 7,
    14, 21, 30, 60, 90, 180 — as running sums from day a, so any window is one subtraction."""
    COLS = ("sp", 7, 14, 21, 30, 60, 90, 180)

    def __init__(self, a, n):
        self.a, self.n = a, n
        self.v = {c: [0.0] * n for c in self.COLS}
        self.s = None

    def add(self, day, col, x):
        if x and 0 <= day - self.a < self.n:
            self.v[col][day - self.a] += x

    def sums(self):
        self.s = {}
        for c, v in self.v.items():
            t = [0.0]
            for x in v:
                t.append(t[-1] + x)
            self.s[c] = t
        self.v = None
        return self

    def win(self, col, lo, hi):
        lo, hi = max(lo - self.a, 0), min(hi - self.a, self.n - 1)
        return self.s[col][hi + 1] - self.s[col][lo] if hi >= lo else 0.0


class Group(Paid):
    """Some countries as one. of() adds and takes out only what changed: a replay asks for a slightly other group each week."""

    def __init__(self, a, n):
        super().__init__(a, n)
        self.sums().who = set()

    def of(self, ccs, who):
        more, less = ([ccs[c].s for c in sorted(v)] for v in (who - self.who, self.who - who))
        for k, t in self.s.items():
            t = map(sum, zip(t, *(s[k] for s in more)))
            self.s[k] = list(map(sub, t, map(sum, zip(*(s[k] for s in less)))) if less else t)
        self.who = who
        return self


def growth(p, t, H):
    """What the money of the first 7 days becomes by day H, step by step (7 → 14 → 30 …), each step from the newest 60
    install days that know it (up to 180 where the ads had a gap): one old window alone let a month with other users set
    today's answer. None: too few."""
    g = 1.0
    for a, b in zip(STEPS, STEPS[1:]):
        if b > H:
            break
        hi = t - FIN - b
        lo = next((hi - w for w in range(59, 180, 30) if p.win("sp", hi - w, hi) >= 200 and p.win(a, hi - w, hi) > 20), None)
        if lo is None:
            return None
        g *= p.win(b, lo, hi) / p.win(a, lo, hi)
    return g


def back(p, app, t, H):
    """The share of the ad cost that comes back by day H, for the newest 28 finished install days → (share, cost) or None."""
    e = t - FIN - 7
    sp = p.win("sp", e - 27, e)
    g = (growth(p, t, H) or growth(app, t, H)) if sp >= 100 else None
    return (p.win(7, e - 27, e) / sp * g, sp) if g else None


def verdict(p, app, t):
    """stop | half | raise | ok | None (not enough finished days) for one country on day t, and the share behind it."""
    h90, h180 = ([back(p, app, t - 7 * i, H) for i in range(WEEKS)] for H in (90, 180))
    if all(h180) and h180[0][1] >= MIN28 and max(x[0] for x in h180) < HALF:
        r = h180[0][0]
        return ("stop" if r < STOP else "half"), r, 180
    if all(h90) and h90[0][1] >= MIN28 and min(x[0] for x in h90) >= UP:
        return "raise", h90[0][0], 90
    if h180[0]:
        return "ok", h180[0][0], 180
    return ("ok", h90[0][0], 90) if h90[0] else (None, None, None)


def ahead(p, start, t, H=180, least=MIN28):
    """An app too young for a 180-day answer: its own growth so far (day 7 → 60, 30, 21 or 14) carried on to day H → the
    share, or None. Only finished days of installs since `start`, from ones that cost `least` US$ or more: a small first test
    spoke for an app that spends far more now, and a user more or less changed its line. The day-7 share is the higher of all
    of them and the newest 28: the first months alone said "stop" about two apps whose newer users brought twice as much."""
    e = t - FIN - 7
    if p.win("sp", start, e) < 100:
        return None
    d7 = max(p.win(7, lo, e) / p.win("sp", lo, e) for lo in (start, max(start, e - 27)) if p.win("sp", lo, e) >= 100)
    for a in (60, 30, 21, 14):
        hi = t - a - FIN
        s, r7, ra = (p.win(c, start, hi) for c in ("sp", 7, a))
        if hi - start >= 6 and s >= least and r7 > 0 and ra > 0:
            return ra / r7 * (H / a) ** (math.log(ra / r7) / math.log(a / 7)) * d7
    return None


def first_ads(p, last, usd=20):
    """The day the app's Google Ads really began: the first one with a running total over usd."""
    return next((p.a + i for i in range(min(p.n, last - p.a + 1)) if p.s["sp"][i + 1] > usd), None)


def ads_run(p, last, gap=90, usd=20):
    """The day the ads that run now began: a cost after gap days with almost none (an old app that starts ads again)."""
    s = None
    for d in range(p.a, min(p.a + p.n - 1, last) + 1):
        if p.win("sp", d, d) > 0 and (s is None or d - s > gap) and p.win("sp", d - gap, d - 1) < usd:
            s = d
    return s


def free(p, r, t, a7, o7, o180):
    """What the organic new users of the same 28 days bring by day 180, as a share of the ad cost: part of them comes with
    the ads and goes with them. a7, o7, o180 = the money of EVERY new user: by day 7 of those days, by day 7 and 180 of the
    older ones the growth is read from (growth's own window)."""
    e, hi = t - FIN - 7, t - FIN - 180
    sp, p7 = p.win("sp", e - 27, e), p.win(7, e - 27, e)
    b, c = o7 - p.win(7, hi - 89, hi), o180 - p.win(180, hi - 89, hi)
    g = c / b if b > 50 and c > b else r * sp / p7 if p7 > 0 else 1
    return max(0.0, a7 - p7) * g / sp if sp > 0 else 0.0


def still_on(p, last):
    """Do the ads run now? ≥ MIN7 in the last 7 known days and not already cut to almost nothing in the last 2."""
    w = p.win("sp", last - 6, last)
    return w >= MIN7 and p.win("sp", last - 1, last) / 2 >= .2 * p.win("sp", last - 34, last - 7) / 28


def running(ccs, t, last):
    """(the countries whose ads run on the weekly day t, those too new to judge). They run = in the 7 days before it at more
    than a fifth of the daily cost of the four weeks before: the money of a country whose ads already stopped says nothing
    about the ads that run. New = its last 7 days up to `last` cost over 5 × as much a day as the 28 install days judged on
    day t (just begun, or just grown): the older installs say nothing about it."""
    z, e, on, new = min(last, t - 1), t - FIN - 7, set(), set()
    for c, p in ccs.items():
        if p.win("sp", e - 27, e) < min(MIN28, .8 * p.win("sp", last - 6, last)):
            new.add(c)
        elif p.win("sp", z - 6, z) > .05 * p.win("sp", z - 34, z - 7):
            on.add(c)
    return on, new


def low(ccs, app, t, last):
    """Is the forecast low enough to stop every ad? Under SURE two weeks in a row, and under STOP every week since, with no
    country of its own size (MIN28) that pays back by its own forecast. One week alone jumps: on the past it was told 22 times
    and went away again 13 times; this way 14 and 5, right in 37 of 40 weeks (6 apps)."""
    G, n = Group(app.a, app.n), 0
    for x in range(t, t - 364, -7):
        z = last if x == t else x - 1
        s, on = ads_run(app, z) or first_ads(app, z), running(ccs, x, z)[0]
        r = ahead(G.of(ccs, on), s, x) if s is not None and z - s >= 59 and still_on(app, z) else None
        if r is None or r >= STOP or any(ccs[c].win("sp", x - FIN - 34, x - FIN - 7) >= MIN28 and (ahead(ccs[c], s, x, least=100) or 0) >= 1 for c in on):
            return False
        n = n + 1 if r < SURE else 0
        if n == 2:
            return True
    return False


def split(ccs, app, t, last, G=None):
    """Day t's answers → [(country, its sums, verdict)]: each country with enough cost to have its own, then all the others
    that run now, together ("+"; "*" when none has its own). A country too new to judge, and Google's cost without a country
    (under 2 %), are in none."""
    e = t - FIN - 7
    own = [(c, p, verdict(p, app, t)) for c, p in ccs.items() if p.win("sp", e - 27, e) >= MIN28]
    own = [x for x in own if x[2][0]]
    rest = (G or Group(app.a, app.n)).of(ccs, running(ccs, t, last)[0] - {c for c, _, _ in own})
    return own + [("+" if own else "*", rest, verdict(rest, app, t))]


def weak(S):
    """split()'s small countries while together they bring back less than they cost, else none: not offered one by one, for
    soon after they may be told to stop together."""
    _, p, (_, r, _) = S[-1]
    return p.who if r is not None and r < 1 else set()


def money(ccs, app, t, last, ext=0, ended=False):
    """The money part of one app. ccs = {country: Paid}, app = every country's sum, t = the weekly day the rule is read on,
    last = the newest day with a known cost. → {"st", "rows", "r180", "s7", "trial", "on", "new", "own", "rest", "weak"}; rows = [{"a",
    "c", "r", "h", "s7"}], c = a country, "+" = all the small ones together, "*" = every ad of the app; on = the countries whose
    ads run now (r180 is all of theirs), new = those too new to judge (the dearest first), own = the ones with an answer of
    their own, rest = the small ones, weak = weak(); h = the day the share is for (0 = 180 by a forecast: no four weeks of real numbers yet).
    st "cut" = every ad was just cut to a trickle: the new level is not judged yet."""
    s0 = first_ads(app, last)
    s7, (on, new), w = app.win("sp", last - 6, last), running(ccs, t, last), lambda c: ccs[c].win("sp", last - 6, last)
    test = s0 is not None and last - s0 < TRIAL + ext and not ended
    if test:                                            # (every country of a trial is new: its numbers are shown, nothing is advised)
        on, new = on | new, set()
    out = {"st": "noads", "rows": [], "r180": None, "h": None, "s7": s7, "trial": None, "on": sorted(on),
           "new": sorted((c for c in new if w(c) >= MIN7), key=lambda c: (-w(c), c)), "own": [], "rest": [], "weak": []}
    if s0 is None or s7 < MIN7:
        return out
    now = Group(app.a, app.n).of(ccs, on)
    s1 = ads_run(app, last) or s0
    run = last - s1 + 1
    w7 = now.win("sp", max(s0, t - FIN - 34), t - FIN - 7)
    r7 = now.win(7, max(s0, t - FIN - 34), t - FIN - 7) / w7 if w7 >= 100 else None
    far = back(now, app, t, 180)
    r180, h = (far[0], 180) if far else (ahead(now, s1, t, least=100 if test else MIN28), 0)      # (a trial's is only shown)
    out.update(r180=r180, h=h)
    if test:
        return dict(out, st="trial", trial={"day": last - s0 + 1, "of": TRIAL + ext, "r7": r7, "r180": r180, "s0": s0})
    if not on and not new:
        return dict(out, st="cut")
    if run <= 150 and not ended and r180 is None:
        return dict(out, st="wait")
    # (the forecast holds until the real number, once there and low too, is four weeks old: the rule below needs that many)
    if (not far or far[0] < STOP and not back(now, app, t - 7 * (WEEKS - 1), 180)) and low(ccs, app, t, last):
        return dict(out, st="stop", rows=[{"a": "stop", "c": "*", "r": r180, "h": 0, "s7": now.win("sp", last - 6, last)}])
    told = split(ccs, app, t, last)
    out["own"], out["rest"], out["weak"] = [c for c, _, _ in told[:-1] if c in on], sorted(told[-1][1].who), sorted(weak(told))
    for c, p, (a, r, hh) in told:
        w = p.win("sp", last - 6, last)
        if a in ("stop", "half", "raise") and w >= MIN7 and still_on(p, last):
            out["rows"].append({"a": a, "c": c, "r": r, "h": hh, "s7": w})
            if c == "+":                                # (which ones: the dearest first, and how many)
                small = sorted(((ccs[k].win("sp", last - 6, last), k) for k in out["rest"]), reverse=True)
                out["rows"][-1].update(top=[k for v, k in small[:6] if v >= 1], n=sum(v >= 1 for v, _ in small))
    out["rows"].sort(key=lambda x: (("stop", "half", "raise").index(x["a"]), x["c"] == "+", -x["s7"]))
    out["st"] = "mixed" if out["rows"] else "ok" if any(v[0] for c, _, v in told if c in on or c in "+*") else "wait"
    return out


def past(p, t):
    """What one country's ads of the last year brought by day 90 → (share, US$); finished days only, None: under US$ 200."""
    e = t - FIN - 90
    sp = p.win("sp", e - 363, e)
    return (p.win(90, e - 363, e) / sp, sp) if sp >= 200 else None


def newest(p, app, t):
    """The newest answer of its own in the last AGO days, as verdict's three: once its ads stop, or are few, the last week
    with enough of them still speaks."""
    return next((verdict(p, app, x) for x in range(t, t - AGO - 1, -7) if p.win("sp", x - FIN - 34, x - FIN - 7) >= MIN28), (None,) * 3)


def does_well(p, app, t):
    """past() when this country's own ads of the last year did as well as "raise" and nothing newer says less: neither its
    newest answer of its own, nor its newest US$ 100 of installs that past() cannot see yet (they come back by day 90 too).
    Else None. A proof only in an app that does as well: alone it was right in 15 of 26."""
    v, e = past(p, t), t - FIN - 7
    if v and v[0] >= UP and newest(p, app, t)[0] in (None, "raise"):
        lo = next((d for d in range(e - 27, e - 83, -1) if p.win("sp", d, e) >= 100), None)
        if lo is None or p.win(7, lo, e) / p.win("sp", lo, e) * (growth(p, t, 90) or growth(app, t, 90) or 0) >= 1:
            return v


def chance(ccs, app, t, last):
    """Where the app's own ads say more of them should pay (owner, 29 Dec 2026: "koi app sari hoi ane marketing hju no thatu
    hoi ya ubhi hoi to b batave aa app ma aa jgya pr potential chhe"). The app as a whole pays back like "raise", and the
    country's own ads do well, but few or none run there now: under MIN28 in 4 weeks, or at the pace of the last 2 days.
    → {"by": "ads", "r", "h": the app's newest answer, "cc": [{"c", "r", "w": US$ of the last 28 days}], those that brought
    the most first} (left() takes out those with a line); r None: ads of the last AGO days too short or too few for an
    answer; None: there were none."""
    if app.win("sp", t - AGO - FIN - 34, last) < MIN28:
        return None
    a, r, h = newest(app, app, t)
    top, new = [], running(ccs, t, last)[1]
    for c, p in ccs.items() if a == "raise" else ():
        w = p.win("sp", last - 27, last)
        many = w >= MIN28 and (still_on(p, last) or 14 * p.win("sp", last - 1, last) >= MIN28)
        if not many and not (c in new and p.win("sp", last - 6, last) >= MIN7) and (v := does_well(p, app, t)):
            top.append((-v[1] * (v[0] - 1), {"c": c, "r": v[0], "w": w}))
    return {"by": "ads", "r": r, "h": h, "cc": [x for _, x in sorted(top, key=lambda x: (x[0], x[1]["c"]))]}


def left(opp, said):
    """One country, one answer: chance() without the countries another line speaks of → its best PLACES, n = all of them."""
    cc = [x for x in opp["cc"] if x["c"] not in said]
    return dict(opp, cc=cc[:PLACES], n=len(cc))


def as_good(me, others):
    """An app without ads: is it as good as the owner's other apps, by its free users? me / others = {country: [free new users,
    their US$ by day 30, back on day 7, of how many (every new user: no file splits these two)]}, only countries with ≥ 200 on
    both sides, at this app's own weights →
    {"by": "free", "m": money, "q": return, both against theirs, "u": users, "cc": its good countries, the most users first,
    "n"} or None: under 1,000 such users. Only a hint: right for 4 of 5 apps, for 4 of the 15 others (29 Dec 2026)."""
    tot, cc = [0.0] * 5, {}
    for c, (n, m, q, k) in me.items():
        x = [sum(v) for v in zip(*(o[c] for o in others if c in o))]
        if min(n, k) >= 200 and x and min(x[0], x[3]) >= 200 and min(x[1], x[2]) > 0:
            v = (m, x[1] / x[0] * n, q, x[2] / x[3] * k, n)
            tot, cc[c] = list(map(sum, zip(tot, v))), (v[0] / v[1], v[2] / v[3], n)
    if tot[4] < 1000:
        return None
    ok = lambda m, q: m >= AS_GOOD[0] and q >= AS_GOOD[1]
    m, q = tot[0] / tot[1], tot[2] / tot[3]
    top = sorted((c for c, v in cc.items() if ok(m, q) and ok(*v[:2])), key=lambda c: (-cc[c][2], c))
    return {"by": "free", "m": m, "q": q, "u": int(tot[4]), "n": len(top), "cc": [dict(zip("cmqu", (c, *cc[c]))) for c in top[:PLACES]]}


def worth(mon, go):
    """Stop and halve only where the money does not come back even with the organic users that go with the ads (go = their
    share, learnt from the owner's own past; o = the share with them; not known = no advice to cut)."""
    rows = [dict(r, o=None if r.get("f") is None else r["r"] + go * r["f"]) for r in mon["rows"]]
    dark = any(r["a"] != "raise" and r["o"] is None for r in rows)
    rows = [r for r in rows if r["a"] == "raise" or r["o"] is not None and r["o"] < 1]
    return dict(mon, rows=rows, st=mon["st"] if rows or not mon["rows"] else "nodata" if dark else "ok",
                o=None if mon["r180"] is None or mon.get("f") is None else mon["r180"] + go * mon["f"])


def replay(ccs, app, t, weeks=52):
    """How right the money rule was on this app's own past: every line it would have given, once (the same line in the
    weeks after it is the same one), against what the next 28 days' installs really brought → {"stop": [right, all], …,
    "err": [how far each 180-day share was from the real one of its own installs]}."""
    out, told, G, no = {"stop": [0, 0], "half": [0, 0], "raise": [0, 0], "start": [0, 0], "err": []}, {}, Group(app.a, app.n), {}
    for w in range(weeks, 0, -1):
        x = t - 7 * w
        S = split(ccs, app, x, x - 1, G)
        for c, p, v in S:                           # no = {country: the last day it is not offered}, as finish() does it
            if v[0] in ("stop", "half", "raise") and still_on(p, x - 1):
                no.update({k: max(no.get(k, 0), x if v[0] == "raise" else x + AGO) for k in (p.who if c in "+*" else [c])})
        more = left(chance(ccs, app, x, x - 1) or {"cc": ()}, {c for c, d in no.items() if d >= x} | weak(S))
        for c, p, (a, r, h) in S + [(v["c"], ccs[v["c"]], ("start", v["r"], 90)) for v in more["cc"]]:
            e = x - FIN - 7
            if h == 180 and e + h + FIN <= t:
                real = p.win(h, e - 27, e)
                out["err"] += [abs(r * p.win("sp", e - 27, e) / real - 1)] if real > 0 else []
            if a not in ("stop", "half", "raise", "start") or x + 27 + h + FIN > t:
                continue
            sp, k = p.win("sp", x, x + 27), ("+" if c == "*" else c, a)
            new = x - told.get(k, -99) > 28
            if sp < 100:
                continue
            told[k] = x
            if new:
                out[a][1] += 1
                out[a][0] += (p.win(h, x, x + 27) >= sp) == (a in ("raise", "start"))
    return out


def acts(rows, end, usd=500, days=364):
    """What the owner's own changes did to one country's free users (new users not from ads), each time its ads stopped
    (28 days of ≥ usd, then 28 under a tenth of it) or grew (≥ 1.5 ×) in the last 12 months. rows = [(day, US$, free new
    users)] → [("stop" | "raise", change of free users a day)]. US$ nan = not known: no answer from the weeks around it."""
    if not rows:
        return []
    a = min(r[0] for r in rows)
    n = end - a + 1
    sp, fr = [0.0] * max(n, 0), [0.0] * max(n, 0)
    for d, x, f in rows:
        if d <= end:
            sp[d - a], fr[d - a] = x, f
    out, t = [], max(28, n - days)
    while t + 30 <= n:
        b, c = sum(sp[t - 28:t]), sum(sp[t + 2:t + 30])
        k = None
        if b >= usd:
            m = b / 28
            if c <= .1 * b and sp[t - 1] > .25 * m and sum(sp[t:t + 3]) / 3 < .25 * m:
                k = "stop"
            elif c >= 1.5 * b and sum(sp[t - 7:t]) / 7 <= 1.15 * m and sum(sp[t:t + 7]) / 7 >= 1.4 * m:
                k = "raise"
        if k:
            f0, f1 = sum(fr[t - 28:t]), sum(fr[t + 2:t + 30])
            if f0 >= 140:
                out.append((k, f1 / f0 - 1))
            t += 28
        t += 1
    return out


# ── the same kind of app ─────────────────────────────────────────────────────────────────────────────────────────────────
def peers(me, others):
    """This app's return days against the owner's other apps of its kind, in the same countries at this app's own weights. me /
    others = {measure: {country: (sum, new users)}} → rows [{"m", "me", "them", "rel", "cov", "n"}] (cov = the share of this
    app's new users those countries hold; a country counts with ≥ 200 new users on both sides)."""
    rows = []
    for m in ("d1", "d7", "d30"):
        mine, tot = me.get(m) or {}, sum(v[1] for v in (me.get(m) or {}).values())
        a = b = n = 0.0
        for c, (s, k) in mine.items():
            x = [z[m][c] for z in others if c in (z.get(m) or {})]
            xs, xn = sum(v[0] for v in x), sum(v[1] for v in x)
            if k >= 200 and xn >= 200:
                a, b, n = a + s, b + xs / xn * k, n + k
        if n >= 1000 and b > 0:
            rows.append({"m": m, "me": a / n, "them": b / n, "rel": a / b - 1, "cov": n / tot, "n": int(n)})
    return rows


def cost_back(app, rows, e, H):
    """What the Google Ads installs of the 28 days to e cost and what those same users earned by day 7 and by day H → {"n":
    installs, "sp", "r7", "r30" (H = 30): US$}, or None: under 1,000 installs, too few to compare. rows = the app's own ROI rows.
    Apps are held against each other by income ÷ sp (owner, 1 Jan 2027: "1000 user ma … ak ma 10000 rs and kharcha same 50% cover
    thai chhe and biji app ma 12000 aave chhe kharacha same 40%"): a user in the USA brings more than one in India, and costs
    more too, so income alone says only where the users are."""
    n = sum(r[2] or 0 for r in rows if len(r) > 3 and r[3] and e - 28 < o(r[0]) <= e)
    sp = app.win("sp", e - 27, e)
    return {"n": n, "sp": sp, **{"r%d" % d: app.win(d, e - 27, e) for d in (7, H)}} if n >= 1000 and sp > 0 else None


# ── the line and the checks ──────────────────────────────────────────────────────────────────────────────────────────────
ORDER = ("fix", "stop", "half", "raise", "start", "trial", "wait", "ok")


def parts(evs, mon, off=()):
    """The one line: first what is broken, then the money. off = kinds of line that were wrong too often (kept in the
    panel, not on the line). → (state, parts, US$ a week at stake)."""
    out, usd = [], 0.0
    for e in evs if "problem" not in off else ():
        if e["st"] == "bad" and not e.get("hide"):
            m = e["m"][0]
            out.append(dict({"a": "fix", "id": e["id"], "since": e["since"], "kind": e["kind"], "rel": e["rel"], "more": len(e["m"]) - 1},
                            **{t: m[f] for t, f in (("k", "k"), ("b", "b"), ("n", "a"), ("x", "x"), ("note", "note")) if f in m}))
            usd += 7 * e["lost"]
    for a in ("stop", "half", "raise"):
        r = [x for x in mon["rows"] if x["a"] == a and not x.get("hide")] if a not in off else []
        if r:
            lost = sum(x["s7"] * max(0, 1 - x["r"]) for x in r) if a != "raise" else None
            cc = None if r[0]["c"] == "*" else [x["c"] for x in r]
            out.append({"a": a, "cc": cc, "s7": sum(x["s7"] for x in r), "lost": lost})
            if not cc or "+" in cc:                     # (every country but these: said so when they are few)
                out[-1].update(but=[c for c in mon["own"] if c not in (cc or ())], new=mon["new"])
            usd += lost or 0
    w = mon.get("opp") or {}                            # (an app that is broken is repaired first)
    if w.get("cc") and not w.get("hide") and "start" not in off and not any(e["st"] == "bad" and not e.get("hide") for e in evs):
        cc = [x["c"] for x in w["cc"]]
        for p in out:                                   # ("stop: all countries except …" is not said of these)
            if p["a"] in ("stop", "half") and "but" in p:
                p["but"] += [c for c in cc if c not in p["but"]]
        out.append({"a": "start", "by": w["by"], "cc": cc})
    t = mon["trial"]
    if t:
        out.append({"a": "trial", "day": t["day"], "of": t["of"], "r7": t["r7"]})
    st = out[0]["a"] if out else "wait" if mon["st"] in ("wait", "cut") else "ok"
    return st, out, usd


def checks(have, evs, mon, peer):
    """Every check, in its fixed order: bad / watch from the events, nodata where its input is missing (have[id] False)."""
    st = {}
    for e in evs:
        if e["st"] in ("bad", "watch") and not e.get("hide"):
            for m in e["m"]:
                k = OF.get(m["k"], m["k"])
                st[k] = "bad" if "bad" in (e["st"], st.get(k)) else "watch"
            if e["kind"] == "update":
                st["update"] = "bad" if "bad" in (e["st"], st.get("update")) else "watch"
    if any(not r.get("hide") for r in mon["rows"]):
        st["money"] = "watch" if all(r["a"] == "raise" for r in mon["rows"]) else "bad"
    elif (mon.get("o") or 1) < 1:                       # (no line, but the cost does not come back)
        st["money"] = "watch"
    if any(r["rel"] <= -.20 for r in peer):
        st["peer"] = "watch"
    return [{"id": c, "st": st.get(c) or ("ok" if have.get(c) else "nodata")} for c in CHECKS]
