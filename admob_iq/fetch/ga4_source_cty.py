"""💰 Revenue by source × country — the fetch behind the 🌍 Countries tab's 💰 Source view (owner, 3 Nov 2026: Paid /
Notification / Organic / Other per country; "Countries + Devices"). GA4's Traffic acquisition by SESSION primary channel
group (as fetch.ga4_source), per app per day per country. Measured first (ga4_srcsplit_probe, 3 Nov 2026, 28 days):
date × countryId × channel ties to the read without the split, and country by country, on nearly every app — on the
biggest GA4 puts a part in one "(other)" row (country and channel "(other)", and no real day), kept as GA4 names it.

ONE read shape: runReport [a, b] date × countryId × sessionDefaultChannelGroup → sessions, totalRevenue (USD), pinned to
the app's Android stream (ga4.Ga4App), every row paged (nothing cut).

Store, kept for good, one file a month (a month GA4 no longer changes is written once and then left alone):
    data/ga4_source_cty/<key>.json.gz      {"v", "app_id", "package", "property_id", "stream_id", "time_zone",
                                            "recent_at", "final", "daily", "backfill": {"oldest", "done"}, "months": [YYYY-MM, …]}
    data/ga4_source_cty/<key>/<YYYY-MM>.json.gz   {"v", "days": {YYYY-MM-DD: {country: {channel: [sessions, revenue]}}}}
                                            ({} = GA4 has nothing that day; country as GA4 names it, "" → "(not set)")
Per app and run (at most MAX_CALLS calls; the property's quota floors as the Audience fetch's; the run's budget):
  * every REFRESH_HOURS the last RECENT_DAYS days (today … FINAL_LAG days back: GA4 still adds to them; the day turning
    FINAL_LAG old gets its final read here) — replaced whole; the days after the newest final one ("final") a longer
    outage left before them are read first, oldest first (never a hole, never a day left unfinished);
  * the backfill: CHUNK_DAYS at a time, newest first, from the day before the recent window back to the app's history
    start (the Uninstall store's). Days older than RECENT_DAYS are final in GA4 (their last read was FINAL_LAG days on).
GA4's folded "(other)" row comes with no real day: a range read whose rows hold one is read again one day at a time
(each day's own "(other)" row then kept on that day), and the app is read day by day from then on ("daily": True).
Switched by GA4_SOURCE_CTY. Never raises; never prints (log_line: counts only).
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import ga4_final
from .. import ga4_probe
from ..db import write_json_gz_stable
from . import ga4
from . import ga4_audience as gaud
from . import ga4_firstopen as gf
from . import ga4_source as gs
from . import ga4_uninstall as gu

DIR = "ga4_source_cty"
STORE_V = 1
CTY = "countryId"
METS = ("sessions", "totalRevenue")
FINAL_LAG = ga4_final.lag(4)        # a day's last read is made this many days after it (on day D + FINAL_LAG): final
#                                     from then on — GA4_FINAL_DAYS, at least 4 (this store's lag before the knob)
RECENT_DAYS = max(5, FINAL_LAG + 1) # today … FINAL_LAG days back: refreshed every REFRESH_HOURS (older days are final)
REFRESH_HOURS = 3.0
CHUNK_DAYS = 30                     # one backfill call: ≤ 30 days × ~230 countries × ~10 channels of rows
MAX_CALLS = 40                      # per app per run (the backfill goes on next run; a "daily" app: one call a day)
BUDGET_SEC = 150
RETRY_HOURS = 3.0
PAGE_ROWS = 100000


def body(a, b):
    return {"dateRanges": [gu._rng(a, b)], "dimensions": ga4._dim("date", CTY, gs.DIM), "metrics": ga4._dim(*METS),
            "currencyCode": "USD", "keepEmptyRows": False}


def read(ga, a, b):
    """[a, b] → ({YYYY-MM-DD: {country: {channel: [sessions, revenue]}}} with {} for every day GA4 named nothing, folded):
    folded = a row with no real day (GA4's "(other)") in a read of more than one day — left out; the caller reads the
    range again day by day. In a one-day read such a row is that day's."""
    rows = ga.report_all(body(a, b), page_rows=PAGE_ROWS)
    days, n, folded = {}, (b - a).days + 1, False
    for i in range(n):
        days[(a + timedelta(days=i)).isoformat()] = {}
    for r in rows:
        d = ga4._d(r.get("date"))
        if d is None:
            if a != b:
                folded = True
                continue
            d = a
        if not (a <= d <= b):
            continue
        cc = str(r.get(CTY) or "") or "(not set)"
        ch = str(r.get(gs.DIM) or "") or "(not set)"
        cur = days[d.isoformat()].setdefault(cc, {}).setdefault(ch, [0, 0])
        for i, m in enumerate(METS):
            cur[i] = gs._r4(cur[i] + float(r.get(m) or 0))
    return days, folded


def read_whole(ga, meta, a, b):
    """[a, b] with nothing left out: one read, or one a day when GA4 folded a part into a row with no day (the app is
    then read day by day for good: meta "daily")."""
    if not meta.get("daily") or a == b:
        got, folded = read(ga, a, b)
        if not folded:
            return got
        meta["daily"] = True
    out, d = {}, a
    while d <= b:
        out.update(read(ga, d, d)[0])
        d += timedelta(days=1)
    return out


# ── the store: its meta file and one file a month ─────────────────────────────────────────────────────────────────
def store_path(data_dir, app_id):
    return os.path.join(data_dir, DIR, gu.file_key(app_id) + ".json.gz")


def month_path(data_dir, app_id, month):
    return os.path.join(data_dir, DIR, gu.file_key(app_id), month + ".json.gz")


def load_store(path):
    s = gu.load_store(path)
    return s if isinstance(s, dict) and s.get("v") == STORE_V else None


def load_month(data_dir, app_id, month):
    """One month's days ({} when the file is missing or of another version)."""
    s = gu.load_store(month_path(data_dir, app_id, month))
    return (s.get("days") or {}) if isinstance(s, dict) and s.get("v") == STORE_V else {}


def load_days(data_dir, app_id, months=None):
    """Every stored day of an app → {YYYY-MM-DD: {country: {channel: [sessions, revenue]}}} (months: its meta's list)."""
    if months is None:
        meta = load_store(store_path(data_dir, app_id)) or {}
        months = meta.get("months") or []
    out = {}
    for m in months:
        out.update(load_month(data_dir, app_id, m))
    return out


def save_days(data_dir, app_id, got, meta):
    """Merge the days read into their month files (each touched month written once, only when it changed)."""
    by = {}
    for d, rec in got.items():
        by.setdefault(d[:7], {})[d] = rec
    for m, days in by.items():
        cur = load_month(data_dir, app_id, m)
        cur.update(days)                                # the newest read of a still-changing day wins
        path = month_path(data_dir, app_id, m)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_json_gz_stable(path, {"v": STORE_V, "days": cur})
    meta["months"] = sorted(set(meta.get("months") or []) | set(by))


def step_app(ga, meta, data_dir, app_id, today, hs, now):
    """One app's run → "fetched" (something read) or "fresh" (nothing due). Raises Stop (gf.Stop); every read is in the
    month files as soon as it is back (one chunk in memory at a time)."""
    did, now_iso = False, gu._now_iso(now)
    one = timedelta(days=1)
    recent = today - timedelta(days=RECENT_DAYS - 1)
    first = min(hs, recent) if hs else recent
    if gu._hours_since(meta.get("recent_at"), now) >= REFRESH_HOURS:
        fin = gu._d(meta["final"]) if meta.get("final") else None
        a = max(first, fin + one if fin else gu.refresh_from(meta, recent, RECENT_DAYS))
        while a < recent:                               # a longer outage: the days it left unread or not final first
            b = min(recent - one, a + timedelta(days=CHUNK_DAYS - 1))
            save_days(data_dir, app_id, read_whole(ga, meta, a, b), meta)
            meta["final"] = b.isoformat()
            a = b + one
        save_days(data_dir, app_id, read_whole(ga, meta, max(first, recent), today), meta)
        meta.update(recent_at=now_iso, final=recent.isoformat())
        did = True
    bf = meta.setdefault("backfill", {})
    while not bf.get("done"):
        top = (gu._d(bf["oldest"]) - timedelta(days=1)) if bf.get("oldest") else recent - timedelta(days=1)
        if top < first:
            bf["done"] = True
            break
        a = max(first, top - timedelta(days=CHUNK_DAYS - 1))
        save_days(data_dir, app_id, read_whole(ga, meta, a, top), meta)
        bf["oldest"] = a.isoformat()
        did = True
    return "fetched" if did else "fresh"


def load_state(data_dir):
    try:
        with open(os.path.join(data_dir, DIR, "state.json"), encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict) and isinstance(raw.get("fetch"), dict):
            return raw
    except (OSError, ValueError):
        pass
    return {"v": 1, "fetch": {}}


def save_state(data_dir, state):
    path = os.path.join(data_dir, DIR, "state.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps(state, ensure_ascii=False, sort_keys=True, indent=1)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


COUNTS = gs.COUNTS


def refresh_all(cfg, data_dir, apps, now=None, clock=time.monotonic, budget=BUDGET_SEC):
    """Every selected app (uninstall_build's list) → {"counts", "apps": {app id: fetched|fresh|failed|deferred|waiting}}.
    Properties one after another in the order their apps waited longest; never raises; never prints."""
    now = now or datetime.now(timezone.utc)
    t0 = clock()
    counts = dict.fromkeys(COUNTS, 0)
    out = {"counts": counts, "apps": {}}
    try:
        state = load_state(data_dir)
        ust = gu.load_state(data_dir)
        routes = ust["routes"].get("by_package") or {}
        tokens, _ = ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": cfg.get("refresh_tokens") or "",
                                            "GA4_REFRESH_TOKEN": cfg.get("refresh_token") or ""})
        owner_rt, access, props = dict(tokens), {}, {}
        now_iso = gu._now_iso(now)

        def over():
            return "budget" if clock() - t0 >= budget else None
        todo = []
        for a in apps:
            if a.get("same_as") or not a.get("package"):
                continue
            counts["selected"] += 1
            r = routes.get(a["package"])
            if not r:
                continue
            counts["with_ga4"] += 1
            aid = a["app_id"]
            um = gaud._uni_meta(ust, data_dir, aid, r)
            if not um:
                out["apps"][aid] = "waiting"
                continue
            st = state["fetch"].setdefault(aid, {})
            if st.get("fail") and gu._hours_since(st.get("last_try"), now) < RETRY_HOURS:
                out["apps"][aid] = "failed"
                continue
            todo.append((a, st, r, gu._d(um["history_start"])))
        todo.sort(key=lambda t: (not t[1].get("deferred"), t[1].get("last_ok") or "", t[0]["app_id"]))
        for a, st, r, hs in todo:
            aid, pid = a["app_id"], r["property_id"]
            prop = props.setdefault(pid, {"quota": None, "stop": None})
            if over() or prop["stop"]:
                st["deferred"] = True
                out["apps"][aid] = "deferred"
                continue
            owner = r.get("owner")
            if owner not in access:
                try:
                    access[owner] = (ga4.access_token(cfg["client_id"], cfg["client_secret"], owner_rt[owner])
                                     if owner in owner_rt else None)
                except Exception:
                    access[owner] = None
            if not access.get(owner):
                st.update(last_try=now_iso, fail="auth")
                out["apps"][aid] = "failed"
                continue
            tz = ust["tz"].get(pid) or "UTC"
            today = now.astimezone(ZoneInfo(tz)).date()
            path = store_path(data_dir, aid)
            meta = load_store(path) or {"v": STORE_V}
            ga = gf.App(access[owner], pid, r["stream_id"], prop, over=over, max_calls=MAX_CALLS)
            try:
                res = step_app(ga, meta, data_dir, aid, today, hs, now)
                st.pop("deferred", None)
                st.update(last_try=now_iso, fail=None)
                if res == "fetched":
                    st["last_ok"] = now_iso
                out["apps"][aid] = res
            except gf.Stop:
                st["deferred"] = True
                out["apps"][aid] = "deferred"
            except Exception as e:
                st.update(last_try=now_iso, fail=gu._fail_kind(e))
                out["apps"][aid] = "failed"
            finally:
                if ga.calls:
                    meta.update(v=STORE_V, app_id=aid, package=a["package"], property_id=pid, stream_id=r["stream_id"],
                                time_zone=tz)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    write_json_gz_stable(path, meta)
                st["key"] = gu.file_key(aid)
                counts["calls"] += ga.calls
                counts["tokens"] += ga.tok
        save_state(data_dir, state)
    except Exception as e:                              # a bug here must never cost the build
        out["error"] = type(e).__name__
    for v in out["apps"].values():
        if v in counts:
            counts[v] += 1
    return out


def log_line(status):
    """The build log's ONE line for this step — counts only."""
    c = (status or {}).get("counts") or {}
    return ("ga4 source by country: apps %d, with GA4 %d, fetched %d, fresh %d, failed %d, deferred %d, waiting %d, "
            "calls %d, tokens %d%s" % tuple([gaud._int(c.get(k)) for k in ("selected", "with_ga4", "fetched", "fresh",
                                                                            "failed", "deferred", "waiting", "calls",
                                                                            "tokens")]
                                            + [(", error " + status["error"]) if (status or {}).get("error") else ""]))
