"""🔢 App-version-wise AdMob data — the fetch and its PRIVATE store (owner, 28 Nov 2026: AdMob data by app version, new
versions appearing by themselves, the FULL history from each account's first stored mediation day). The page files:
admob_iq/version_build.py.

Two mediation reports, each through the client's safe-fetch splitter (admob_client.VERSION_*):
  A  DATE, APP, AD_UNIT, AD_SOURCE, FORMAT, PLATFORM, APP_VERSION_NAME — per ad source
  B  the same without AD_SOURCE — the ad unit's own totals: the sources overlap (one ad unit request is offered to
     several), so an ad unit's requests / matched come from B, never from A summed over its sources
  metrics AD_REQUESTS, MATCHED_REQUESTS, IMPRESSIONS, CLICKS, ESTIMATED_EARNINGS (micros).
Every run, per account: the last REFRESH_DAYS report days (AdMob revises recent days), then up to VERSION_FILL_DAYS
(unset: FILL_DAYS) older days not stored yet, NEWEST first, back to the account's first stored mediation day — recent
months are usable first and a run gets only a little slower. The refresh is asked first: its busiest day sizes the
fill's requests (about PIECE_ROWS rows each, under the 100k cap). A report's day counts as stored only once its whole
request came back (no error, no truncation record) and its rows are on disk: a failed request is asked again next run,
a stored older day never again. One account's fetched rows are held at a time (merged into its apps' months, then
freed), and a run reads only the months its fetched days fall in.

data/version/state.json.gz   {"v": 1,
    "accounts": {account id: {"start": its first mediation day, "a": [[first, last], …], "b": […]}}  (each report's
                stored days, as runs of ISO days),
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
from collections import Counter
from datetime import date

from ..db import write_gz_stable
from .ga4_uninstall import file_key

DIR = "version"
STATE = "state.json.gz"
V = 1
REFRESH_DAYS = 4              # the newest report days asked again on every run
FILL_DAYS = 30                # older report days filled per run and account (VERSION_FILL_DAYS overrides)
PIECE_ROWS = 60_000           # a fill request's size in rows (AdMob's cap is 100k: room for a busier day)


class CapError(Exception):
    """A request the splitter could not make complete (a truncation record): its days are not stored."""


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
    day from which every day up to `to` is so, from = the oldest day any of them stored. (None, None, None) without one."""
    full, start = {}, {}
    for a in accts:
        st = state["accounts"].get(a) or {}
        if st.get("start"):
            full[a] = _days(st.get("a")) & _days(st.get("b"))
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
    rows, "b": rows}}) and its busiest day's rows. Raises on an AdMob error or a truncation record — nothing of the
    request is kept then."""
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
        buf.append((sd(key, key), row))
    if len(getattr(client, "truncations", None) or ()) > before:
        raise CapError()
    vi = 3 if k == "a" else 2
    for key, row in buf:
        by.setdefault(key, {"a": [], "b": []})[k].append(row)
        c["apps"].add(key[0])
        c["versions"].add((key[0], row[vi]))
    c[k] += len(buf)
    return max(Counter((key[1], row[0]) for key, row in buf).values(), default=0)


def _pull(client, want, refresh, memo, meta, c):
    """The account's wanted days of both reports → (by, the days each report came back for, the first error). The refresh
    days are one request; the older days go newest first in pieces of about PIECE_ROWS rows by the busiest day so far."""
    by, ok, err = {}, {"a": set(), "b": set()}, None
    for k in "ab":
        peak = 0
        for part in (sorted(want[k] & refresh), sorted(want[k] - refresh)):
            runs = []
            for d in reversed(part):                      # consecutive days, newest first
                if runs and runs[-1][0] == d + 1:
                    runs[-1][0] = d
                else:
                    runs.append([d, d])
            for lo, hi in runs:
                while hi >= lo:
                    s = max(lo, hi - max(1, PIECE_ROWS // peak) + 1) if peak else lo
                    try:
                        peak = max(peak, _ask(client, k, s, hi, memo, meta, by, c))
                        ok[k].update(range(s, hi + 1))
                    except Exception as e:
                        err = err or e
                        c["errors"] += 1
                    hi = s - 1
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
    state = load_state(data_dir)
    starts = mediation_starts(repo)
    n_fill = int((s or {}).get("version_fill_days") or 0)
    n_fill = n_fill if n_fill > 0 else FILL_DAYS          # (0, unset or a negative value: the module's chunk)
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
        refresh = set(range(max(s0, t - REFRESH_DAYS + 1), t + 1))
        missing = [d for d in range(t - REFRESH_DAYS, s0 - 1, -1) if d not in have["a"] or d not in have["b"]]
        want = {k: refresh | {d for d in missing[:n_fill] if d not in have[k]} for k in "ab"}
        c["accounts"] += 1
        memo, meta = {}, {"app": {}, "unit": {}, "src": {}}
        try:
            client = make_client(acct)
            calls = getattr(client, "calls", 0)
            by, ok, e1 = _pull(client, want, refresh, memo, meta, c)
            c["calls"] += getattr(client, "calls", 0) - calls
            bad, e2 = _merge(data_dir, state, aid, by, ok, meta)
        except Exception as e:
            err = err or e
            c["errors"] += 1
            continue
        err, c["errors"] = err or e1 or e2, c["errors"] + len(bad)
        for k in "ab":
            have[k] |= {d for d in ok[k] if date.fromordinal(d).isoformat()[:7] not in bad}
            st[k] = _runs(have[k])
        left = sum(1 for d in missing if d not in have["a"] or d not in have["b"])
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
