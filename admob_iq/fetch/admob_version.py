"""🔢 App-version-wise AdMob data — the fetch and its PRIVATE store (owner, 28 Nov 2026: AdMob data by app version, new
versions appearing by themselves, the FULL history from each account's first stored mediation day). The page files:
admob_iq/version_build.py.

Two mediation reports, each through the client's safe-fetch splitter (admob_client.VERSION_*):
  A  DATE, APP, AD_UNIT, AD_SOURCE, FORMAT, PLATFORM, APP_VERSION_NAME — per ad source
  B  the same without AD_SOURCE — the ad unit's own totals: the sources overlap (one ad unit request is offered to
     several), so an ad unit's requests / matched come from B, never from A summed over its sources
  metrics AD_REQUESTS, MATCHED_REQUESTS, IMPRESSIONS, CLICKS, ESTIMATED_EARNINGS (micros).
Every run, per account: the last REFRESH_DAYS report days (AdMob revises recent days), then up to VERSION_FILL_DAYS
(unset: FILL_DAYS; at most MAX_FILL_DAYS) older days not stored yet or due again, NEWEST first, back to the account's
first stored mediation day — recent months are usable first and a run gets only a little slower. The older days stop
for the run once its fill requests took VERSION_FILL_BUDGET_SEC (unset: FILL_BUDGET_SEC) seconds; the refresh never
stops. A stored day is due again once while "young": last fetched younger than SETTLED (the refresh's oldest day — a
run gap left it partial) it is asked as soon as it is out of the refresh, and until then it is a hole for coverage();
last fetched younger than its final age (s["rolling_days"]: the main history re-pulls that many days, so AdMob's
deductions after a day closes reach it) it is asked once more at that age. A day first fetched at its final age or
older is final at once. The refresh is asked first, sized by the account's busiest day of its last run; the busiest
day so far sizes every request (about PIECE_ROWS rows each, under the 100k cap). A report's day counts as stored only
once its whole request came back (no error; a truncation record leaves out only the day it names) and its rows are on
disk: a failed request is asked again next run, a final day never again. One account's fetched rows are held at a time
(merged into its apps' months, then freed), and a run reads only the months its fetched days fall in.

data/version/state.json.gz   {"v": 1,
    "accounts": {account id: {"start": its first mediation day, "a": [[first, last], …], "b": […]  (each report's
                stored days, as runs of ISO days), "p": {"a": runs, "b": runs}  (the stored days last fetched younger
                than SETTLED), "y": {"a": runs, "b": runs}  (… younger than their final age), "peak": {"a": rows,
                "b": rows}  (the last run's busiest day)}},
    "apps": {app id: {"acct": account id, "name": AdMob's name, "m": {YYYY-MM: {"h": the month file's hash,
             "ver": {version: [first day, last day, B requests]}}}}}}   (the page index is made from these alone)
data/version/<key>/<YYYY-MM>.json.gz   one app month (key = ga4_uninstall.file_key(app id)):
    {"v": 1, "app": app id, "month": "YYYY-MM",
     "units": [[ad unit id, name, format, platform], …], "sources": [[ad source id, name], …],
     "versions": [app version, …]    (natural order; "" = AdMob named none),
     "a": [[day of month, unit, source, version, requests, matched, impressions, clicks, earnings micros], …],
     "b": [[day of month, unit, version, requests, matched, impressions, clicks, earnings micros], …]}
    (unit / source / version = indexes into the lists; rows sorted; an all-zero row left out). Deterministic gzip, written
    only when its content changed: a month no fetched day falls in is never read or written again (no roll-off).
fetch() prints ONE counts-only line; a failed request (or a write) prints "version fetch skipped: <ErrorType>" (health.py:
the page's red banner) and the store keeps its last good copy of those days.
"""
import gzip
import hashlib
import itertools
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import date

from ..db import write_gz_stable
from .ga4_uninstall import file_key

DIR = "version"
STATE = "state.json.gz"
V = 1
REFRESH_DAYS = 4              # the newest report days asked again on every run
SETTLED = REFRESH_DAYS - 1    # a day last fetched younger than this (the refresh's oldest day) may be partial
FINAL_DAYS = 35               # a day's final age when the settings name none (s["rolling_days"])
FILL_DAYS = 30                # older report days filled per run and account (VERSION_FILL_DAYS overrides) …
MAX_FILL_DAYS = 90            # … up to this many
FILL_BUDGET_SEC = 150         # the fill requests' seconds per run, all accounts (VERSION_FILL_BUDGET_SEC overrides)
PIECE_ROWS = 60_000           # a request's size in rows (AdMob's cap is 100k: room for a busier day)


class CapError(Exception):
    """A day the splitter could not make complete (a truncation record): that day is not stored."""


def natural(v):
    """A version's sort key: digit runs as numbers ("1.10" after "1.9"), the text itself breaking a tie ("1.01"/"1.1")."""
    return tuple((0, int(x), "") if x.isdecimal() else (1, 0, x) for x in re.findall(r"\d+|\D+", v)), v


def _iso(o):
    return date.fromordinal(o).isoformat()


def _ord(s):
    return date.fromisoformat(s).toordinal()


def _runs(days):
    """Day ordinals → [[first, last], …] ISO runs, oldest first."""
    out = []
    for d in sorted(days):
        if out and out[-1][1] == d - 1:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [[_iso(a), _iso(b)] for a, b in out]


def _days(runs):
    """[[first, last], …] ISO runs → their day ordinals."""
    return {d for a, b in runs or () for d in range(_ord(a), _ord(b) + 1)}


def state_path(data_dir):
    return os.path.join(data_dir, DIR, STATE)


def month_path(data_dir, app_id, month):
    return os.path.join(data_dir, DIR, file_key(app_id), month + ".json.gz")


def read_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def load_state(data_dir):
    """The bookkeeping, or an empty one before the first run. An unreadable file raises (the store is left alone)."""
    p = state_path(data_dir)
    st = read_gz(p) if os.path.exists(p) else {}
    for k, v in (("v", V), ("accounts", {}), ("apps", {})):
        st.setdefault(k, v)
    return st


def impressions_reader(data_dir, state, app_ids):
    """The update-impact card's "Ads per user" row: fn(YYYY-MM) → {ISO day: {version: impressions}} — the apps' B rows
    summed over ad units (and the apps: one GA4 stream), on each day of that month every one of their accounts stored B
    for and not as possibly partial ("p"); a stored day without a row = {} (none shown). None when the store does not
    know the first app. An app the store does not know (no row ever) adds nothing; a month the state lists for an app but
    missing / unreadable on disk raises (the caller: those days unknown + its health line), never read as 0."""
    known = [a for a in app_ids if (state["apps"].get(a) or {}).get("acct")]
    if not app_ids or app_ids[0] not in known:
        return None
    ok = None
    for acct in {state["apps"][a]["acct"] for a in known}:
        st = state["accounts"].get(acct) or {}
        d = _days(st.get("b")) - _days((st.get("p") or {}).get("b"))
        ok = d if ok is None else ok & d

    def month(m):
        y, mo = int(m[:4]), int(m[5:7])
        out = {_iso(o): {} for o in ok if date.fromordinal(o).year == y and date.fromordinal(o).month == mo}
        for a in known:
            p = month_path(data_dir, a, m)
            if not out or m not in (state["apps"][a].get("m") or {}):
                continue
            body = read_gz(p)                         # a month the state lists but not on disk raises: its days unknown
            vers = body["versions"]
            for r in body["b"]:
                by = out.get("%s-%02d" % (m, r[0]))
                if by is not None:
                    by[vers[r[2]]] = by.get(vers[r[2]], 0) + r[5]
        return out
    return month


def _write(path, obj):
    """obj → path as deterministic gzip, only when its content changed → the content's hash (12 hex)."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    write_gz_stable(path, raw)
    return hashlib.sha1(raw).hexdigest()[:12]


def mediation_starts(repo):
    """{account id: its first stored mediation day} — where its version history begins."""
    out = {}
    for r in repo.fetch_mediation():
        a, d = r.get("account_id"), str(r.get("report_date") or "")[:10]
        if a and len(d) == 10 and (a not in out or d < out[a]):
            out[a] = d
    return out


def coverage(state, accts, today):
    """(from, to, complete_from) ISO days over the accounts `accts`: to = the newest day up to `today` that every one of
    them stored (both reports) — an account whose first day is later is not asked for it —, complete_from = the oldest
    day from which every day up to `to` is so, from = the oldest day any of them stored. A day out of the refresh that
    was last fetched while it could be partial ("p") is not counted until it is fetched again. (None, None, None)
    without one."""
    full, start = {}, {}
    for a in accts:
        st = state["accounts"].get(a) or {}
        if st.get("start"):
            p = st.get("p") or {}
            part = {d for d in _days(p.get("a")) | _days(p.get("b")) if today.toordinal() - d >= REFRESH_DAYS}
            full[a] = (_days(st.get("a")) & _days(st.get("b"))) - part
            start[a] = _ord(st["start"])
    if not any(full.values()):
        return None, None, None
    lo = min(start.values())

    def whole(d):
        return all(d in full[a] for a in full if start[a] <= d)
    to = next((d for d in range(today.toordinal(), lo - 1, -1) if whole(d)), None)
    if to is None:
        return None, None, None
    cf = to
    while cf > lo and whole(cf - 1):
        cf -= 1
    return _iso(min(min(f) for f in full.values() if f)), _iso(to), _iso(cf)


def _ask(client, k, lo, hi, memo, meta, by, c):
    """One request of report k ("a" / "b") for the days lo … hi (ordinals) → its rows into `by` ({(app, month): {"a":
    rows, "b": rows}}) → (its busiest day's rows, the days its truncation records name: their rows are left out, the
    request's other days kept). Raises on an AdMob error or a record without its day — nothing of the request is kept
    then."""
    sd = memo.setdefault
    buf, before = [], len(getattr(client, "truncations", None) or ())
    ask = client.mediation_version_report if k == "a" else client.mediation_version_unit_report
    for raw in ask(date.fromordinal(lo), date.fromordinal(hi)):
        d, app = raw.get("report_date"), raw.get("app_id")
        m = (int(raw.get("ad_requests") or 0), int(raw.get("matched_requests") or 0), int(raw.get("impressions") or 0),
             int(raw.get("clicks") or 0), int(raw.get("estimated_earnings_micros") or 0))
        if d is None or not app or not any(m) or not lo <= d.toordinal() <= hi:   # (a day it was not asked for would
            continue                                                                # stand beside that day's stored rows)
        ver = str(raw.get("app_version") or "")
        u = (raw.get("ad_unit_id") or "", raw.get("format") or "", raw.get("platform") or "")
        app, ver, u = sd(app, app), sd(ver, ver), sd(u, u)
        meta["app"][app] = raw.get("app_name") or app
        meta["unit"][u] = raw.get("unit_name") or u[0]
        if k == "a":
            src = raw.get("ad_source") or ""
            src = sd(src, src)
            meta["src"][src] = raw.get("source_name") or src
            row = (d.day, u, src, ver) + m
        else:
            row = (d.day, u, ver) + m
        key = (app, "%04d-%02d" % (d.year, d.month))
        buf.append((d.toordinal(), sd(key, key), row))
    cut = set()
    for x in (getattr(client, "truncations", None) or ())[before:]:   # an over-cap app-day: its whole day goes
        try:
            cut.add(_ord(str(x["date"])[:10]))
        except (KeyError, TypeError, ValueError):
            raise CapError() from None
    buf = [x for x in buf if x[0] not in cut]
    vi = 3 if k == "a" else 2
    for _o, key, row in buf:
        by.setdefault(key, {"a": [], "b": []})[k].append(row)
        c["apps"].add(key[0])
        c["versions"].add((key[0], row[vi]))
    c[k] += len(buf)
    return max(Counter(o for o, _key, _row in buf).values(), default=0), cut


def _pull(client, want, refresh, memo, meta, c, peaks, fill_sec):
    """The account's wanted days of both reports → (by, the days each report came back for, the first error). The refresh
    days first, then the older days newest first, in pieces of about PIECE_ROWS rows by the busiest day so far — at the
    start the last run's (peaks: {report: rows}, set to this run's). An older-days request starts only while the run's
    fill seconds last (fill_sec: [seconds left], shared by the accounts); the rest waits for the next run."""
    by, ok, err = {}, {"a": set(), "b": set()}, None
    for k in "ab":
        peak, seen = peaks.get(k, 0), 0
        for fill, part in ((False, sorted(want[k] & refresh)), (True, sorted(want[k] - refresh))):
            runs = []
            for d in reversed(part):                      # consecutive days, newest first
                if runs and runs[-1][0] == d + 1:
                    runs[-1][0] = d
                else:
                    runs.append([d, d])
            for lo, hi in runs:
                while hi >= lo and not (fill and fill_sec[0] <= 0):
                    s = max(lo, hi - max(1, PIECE_ROWS // peak) + 1) if peak else lo
                    t0 = time.monotonic()
                    try:
                        n, cut = _ask(client, k, s, hi, memo, meta, by, c)
                        peak, seen = max(peak, n), max(seen, n)
                        ok[k].update(set(range(s, hi + 1)) - cut)
                        if cut:                           # its day asked again next run, the health line said
                            err = err or CapError()
                            c["errors"] += 1
                    except Exception as e:
                        err = err or e
                        c["errors"] += 1
                    if fill:
                        fill_sec[0] -= time.monotonic() - t0
                    hi = s - 1
        if seen:
            peaks[k] = seen
    return by, ok, err


def merge_month(old, app, month, new, days, meta):
    """One app month with the fetched days' rows replaced: old = the stored body (or None), new = this run's rows of it
    ({"a": […], "b": […]}, days of month), days = the days each report came back for ({"a": {day of month}, "b": …});
    names: this run's over the stored ones. → the new body, or None when no row is left."""
    old = old or {}
    ou = [(x[0], x[2], x[3]) for x in old.get("units") or ()]
    names = {(x[0], x[2], x[3]): x[1] for x in old.get("units") or ()}
    osrc = [x[0] for x in old.get("sources") or ()]
    snames = {x[0]: x[1] for x in old.get("sources") or ()}
    ov = old.get("versions") or []
    a = [(r[0], ou[r[1]], osrc[r[2]], ov[r[3]]) + tuple(r[4:]) for r in old.get("a") or () if r[0] not in days["a"]]
    b = [(r[0], ou[r[1]], ov[r[2]]) + tuple(r[3:]) for r in old.get("b") or () if r[0] not in days["b"]]
    a += new["a"]
    b += new["b"]
    if not a and not b:
        return None
    units = sorted({r[1] for r in a} | {r[1] for r in b})
    srcs = sorted({r[2] for r in a})
    vers = sorted({r[3] for r in a} | {r[2] for r in b}, key=natural)
    ui, si, vi = ({x: i for i, x in enumerate(L)} for L in (units, srcs, vers))
    return {"v": V, "app": app, "month": month,
            "units": [[x[0], meta["unit"].get(x) or names.get(x) or x[0], x[1], x[2]] for x in units],
            "sources": [[x, meta["src"].get(x) or snames.get(x) or x] for x in srcs],
            "versions": vers,
            "a": sorted([r[0], ui[r[1]], si[r[2]], vi[r[3]]] + list(r[4:]) for r in a),
            "b": sorted([r[0], ui[r[1]], vi[r[2]]] + list(r[3:]) for r in b)}


def summary(body):
    """{version: [first day, last day, B requests]} of one month body (a version seen in A or B)."""
    out = {}
    for d, v, req in itertools.chain(((r[0], r[3], 0) for r in body["a"]), ((r[0], r[2], r[3]) for r in body["b"])):
        e = out.setdefault(v, [d, d, 0])
        e[0], e[1], e[2] = min(e[0], d), max(e[1], d), e[2] + req
    m = body["month"]
    return {body["versions"][v]: ["%s-%02d" % (m, e[0]), "%s-%02d" % (m, e[1]), e[2]] for v, e in out.items()}


def _merge(data_dir, state, aid, by, ok, meta):
    """The account's fetched rows into its apps' months — one app month read, merged and written at a time, its rows
    freed as it goes. → (the months a write failed in: their days stay unstored, the first error)."""
    okm = {}
    for k in "ab":
        for d in ok[k]:
            x = date.fromordinal(d)
            okm.setdefault("%04d-%02d" % (x.year, x.month), {"a": set(), "b": set()})[k].add(x.day)
    apps = state["apps"]
    bad, err = set(), None
    mine = {a for a, e in apps.items() if e.get("acct") == aid} | {key[0] for key in by}
    for app in sorted(mine):
        e = apps.setdefault(app, {"acct": aid, "name": "", "m": {}})
        e["acct"], e["name"] = aid, meta["app"].get(app) or e.get("name") or ""
        for m in sorted({mo for (a, mo) in by if a == app} | (set(e["m"]) & set(okm))):
            new = by.pop((app, m), None) or {"a": [], "b": []}
            path = month_path(data_dir, app, m)
            try:
                body = merge_month(read_gz(path) if os.path.exists(path) else None, app, m, new,
                                   okm.get(m) or {"a": set(), "b": set()}, meta)
                if body is None:
                    if os.path.exists(path):
                        os.remove(path)
                    e["m"].pop(m, None)
                else:
                    e["m"][m] = {"h": _write(path, body), "ver": summary(body)}
            except Exception as ex:
                bad.add(m)
                err = err or ex
        if not e["m"]:
            apps.pop(app)
    return bad, err


def fetch(accounts, repo, today, s, data_dir, make_client):
    """Refresh + fill every account's version history (module doc) → the counts. make_client(account) → its client."""
    s = s or {}
    state = load_state(data_dir)
    starts = mediation_starts(repo)
    n_fill = int(s.get("version_fill_days") or 0)
    n_fill = min(n_fill if n_fill > 0 else FILL_DAYS, MAX_FILL_DAYS)   # (0, unset or negative: the module's chunk)
    sec = int(s.get("version_fill_budget_sec") or 0)
    fill_sec = [sec if sec > 0 else FILL_BUDGET_SEC]
    ages = (("p", SETTLED), ("y", int(s.get("rolling_days") or FINAL_DAYS)))   # young: last fetched below that age
    t = today.toordinal()
    c = {"accounts": 0, "refresh": 0, "fill": 0, "a": 0, "b": 0, "apps": set(), "versions": set(), "calls": 0,
         "errors": 0, "left": 0}
    err = None
    for acct in accounts:
        aid = acct.get("account_id")
        if not aid or not starts.get(aid):
            continue
        st = state["accounts"].setdefault(aid, {"a": [], "b": []})
        st["start"] = starts[aid]
        s0 = _ord(st["start"])
        have = {k: _days(st.get(k)) for k in "ab"}
        young = {(y, k): _days((st.get(y) or {}).get(k)) for y, _f in ages for k in "ab"}

        def due(d, k):                                # report k's day d: not stored, or young and now at that age
            return d not in have[k] or any(t - d >= f and d in young[y, k] for y, f in ages)
        refresh = set(range(max(s0, t - REFRESH_DAYS + 1), t + 1))
        missing = [d for d in range(t - REFRESH_DAYS, s0 - 1, -1) if due(d, "a") or due(d, "b")]
        want = {k: refresh | {d for d in missing[:n_fill] if due(d, k)} for k in "ab"}
        c["accounts"] += 1
        memo, meta = {}, {"app": {}, "unit": {}, "src": {}}
        try:
            client = make_client(acct)
            calls = getattr(client, "calls", 0)
            by, ok, e1 = _pull(client, want, refresh, memo, meta, c, st.setdefault("peak", {}), fill_sec)
            c["calls"] += getattr(client, "calls", 0) - calls
            bad, e2 = _merge(data_dir, state, aid, by, ok, meta)
        except Exception as e:
            err = err or e
            c["errors"] += 1
            continue
        err, c["errors"] = err or e1 or e2, c["errors"] + len(bad)
        for k in "ab":
            got = {d for d in ok[k] if _iso(d)[:7] not in bad}
            have[k] |= got
            st[k] = _runs(have[k])
            for y, f in ages:                         # fetched now: young below that age, else past it for good
                young[y, k] = (young[y, k] - got) | {d for d in got if t - d < f}
                st.setdefault(y, {})[k] = _runs(young[y, k])
        left = sum(1 for d in missing if due(d, "a") or due(d, "b"))
        c["refresh"] += len(refresh & have["a"] & have["b"] & ok["a"] & ok["b"])
        c["fill"] += len(missing) - left
        c["left"] += left
    try:
        _write(state_path(data_dir), state)
    except Exception as e:                            # the month files stay: their days are asked again next run
        err = err or e
        c["errors"] += 1
    print("version fetch: %d account(s), %d+%d day(s) fetched (refresh+fill), rows A %d / B %d, %d app(s), "
          "%d version(s), %d call(s), %d error(s), %d day(s) of history left"
          % (c["accounts"], c["refresh"], c["fill"], c["a"], c["b"], len(c["apps"]), len(c["versions"]), c["calls"],
             c["errors"], c["left"]), file=sys.stderr)
    if err is not None:
        print("version fetch skipped: %s" % type(err).__name__, file=sys.stderr)
    return c
