"""🆕 First open — the app's OWN events beside the screens (owner, 18 Dec 2026, after comparing Firebase's Events report with
the page: "app ka event vala bhi chahiye vo bhi kar do"; "SplashActivity ye hame jo first time aate he user uska hi ginana
hota he").

The First open page counts GA4's own screen_view (fetch.ga4_firstopen: first_open → Splash screen → Home screen). Most apps
also log events of their own on those screens (Firebase's Events report: a splash, a language, a home "…_created" event),
and those can miss users the screens counted (one app, 1–17 Dec 2026: ~9 % of its new users). This store keeps them, for
NEW users only, on their install day — GA4's firstSessionDate — with the event from ANY of their sessions (18 Dec 2026, Raj:
"Haan, ginwa do": first-session-only sat ~7 % under Firebase's Events report; a user whose event came in a later session
counts too). One user, one install day: a period's days add up without counting anybody twice, and a user who came before
the period never counts (an app that logs its splash event on every launch still counts first-time users only):
  * which events: the app's own event names that read as a first-open step (pick_events: splash / home / language /
    permission / intro — no app or event name is fixed here), from the first-session users by event name over the last
    DISC_DAYS days, looked at again every EVENTS_DAYS days (a pick that changes: "events_changed");
  * the users: GA4's standard report (runReport — not a funnel: no sampling, not cut by the property's event retention),
    Total users (as Firebase's Events report) of first_open and of every picked event, two calls a chunk of install days
    (their events from the chunk's first day up to today): the day totals (firstSessionDate × eventName) and the countries
    (firstSessionDate × countryId × eventName — first_open, splash and home only: the By country board has no other step;
    GA4's "(not set)" is left out, the build's "Not named" = total − the countries);
  * every REFRESH_HOURS the last RECENT_DAYS install days again (a young day still grows: GA4's late events and the users'
    later sessions; after a break every day the last read left younger than that too: gu.refresh_from — a day is settled
    once read RECENT_DAYS − 1 days old); once, the install days from the First open store's own first day up to them,
    CHUNK_DAYS a chunk, oldest first, resumable (the First open store reaching further back later starts it again there).
Plain counts, not a funnel (no time limits): an event can count a user whose screen GA4 did not see, and the other way
round — the page says so. A day's record keeps the event names it was read with ("ev"), so a later pick never relabels it.
Store, private, kept for good: data/ga4_firstopen_ev/<key>.json.gz (+ state.json next to it)
    {"v", "app_id", "package", "property_id", "stream_id", "time_zone", "events": {kind: event name}, "events_at",
     "events_changed": [{"at", "from"}], "recent_at", "backfill": {"from", "next", "done"},
     "days": {install day: {"t": [first_open, splash, home, language, permission, intro] (users; null: not picked),
                  "c": {country: [first_open, splash, home]}, "ev": {kind: event name}, "at"}}}
Owner build only (GA4_FIRSTOPEN_EV, after the First open fetch: its store gives the apps and their first day). Per app and
run at most MAX_CALLS calls through the First open fetch's App (the property's quota floors, the run's clock). Never
raises; never prints (log_line: counts only).
"""
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import ga4_probe
from ..db import write_json_gz_stable
from . import ga4
from . import ga4_audience as gaud
from . import ga4_firstopen as gf
from . import ga4_uninstall as gu

DIR = "ga4_firstopen_ev"
STORE_V = 2                         # 2 (18 Dec 2026): install days, any session (1: first-session users by event day)
KINDS = ("first_open", "splash", "home", "language", "permission", "intro")   # a record's "t", in this order
CC_N = 3                            # per country: the first three (first_open, splash, home)
DISC_DAYS = 28
EVENTS_DAYS = 7
RECENT_DAYS = gf.RECENT_DAYS        # the First open fetch's own window (every not-final day and the one turning final)
REFRESH_HOURS = 6.0
CHUNK_DAYS = 31
MAX_CALLS = 16                      # per app per run: a whole backfill of ~5 months (10) + the events + the recent read
BUDGET_SEC = 90
RETRY_HOURS = 3.0
PAGE_ROWS = 100000                  # a country chunk in one page (≤ 31 days × ~250 countries × 3 events)
USERS = "totalUsers"                # Firebase's Events report counts every user who logged the event ("Total users")
_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")             # snake_case, camelCase, CAPS: digits split off
_STEP = {"splash": {"splash"}, "home": {"home", "main"}, "language": {"lang", "language", "languages"},
         "permission": {"permission", "permissions"}, "intro": {"intro", "onboard", "onboarding", "tutorial"}}
# a word that makes an event something else than a step screen opening: an ad on it, a button / choice on it, a later
# moment (seen on the 28 apps' events, 13 Oct 2026: native_lang_sp_req, permission_allowed, cad_call_allow_permission,
# AllFiles_Permission_Later_0, app_splash_open_ad_show, app_default_Screen_enter_from_splash, analytic_lang_done …)
_NOISE = {"native", "ad", "ads", "banner", "inter", "interstitial", "reward", "rewarded", "req", "request", "load", "loaded",
          "fail", "failed", "empty", "disable", "disabled", "allow", "allowed", "deny", "denied", "grant", "granted",
          "click", "clicked", "tap", "btn", "button", "dialog", "done", "later", "skip", "skipped", "timeout", "consent",
          "default", "from", "cad", "caller", "notification", "select", "selected", "save", "saved", "next", "back",
          "close", "closed", "exit", "error", "crash", "purchase", "premium", "rate", "share", "feedback"}
MIN_SHARE = 0.02                    # fewer than 2 in 100 of the window's new users: no step of their first visit
_CREATED = {"created", "create", "oncreate"}    # the usual name of "the screen opened" (app_<step>_created): a tie's choice
_AUTO = {"first_open", "screen_view", "session_start", "user_engagement", "app_remove", "app_update",
         "os_update", "app_clear_data", "app_exception", "dynamic_link_first_open", "firebase_campaign"}


# ── the app's own step events (generic) ─────────────────────────────────────────────────────────────────────────────
def words(name):
    return [w.lower() for w in _WORD.findall(name or "")]


def kind_of(name):
    """An event name → the first-open step it marks ('splash' / 'home' / 'language' / 'permission' / 'intro') or None:
    exactly one step's word among its words, no _NOISE word, not a Firebase / GA4 event of its own."""
    if not name or name in _AUTO or name.lower().startswith(("firebase_", "ga_", "google_")):
        return None
    w = set(words(name))
    if w & _NOISE:
        return None
    ks = [k for k, s in _STEP.items() if w & s]
    return ks[0] if len(ks) == 1 else None


def pick_events(disc):
    """disc = [[event name, first-session users], …] → {kind: event name}: per step the event that reads as it with the
    most users; a tie goes to a "…created" one, then to the first listed (a "created" name never beats more users: one
    app logs app_splash_1 for 96 % of its new users and app_splash_created_1 for almost none). An event fewer than
    MIN_SHARE of the window's first_open users logged is left out (18 Dec 2026, 29 apps: six such picks, 0–1.3 % each,
    e.g. app_permission2_created for 6 of 107,279; the real steps 3.7 % and up); no splash event, no events at all
    (every step is read from it)."""
    fo = max([n for name, n in disc or [] if name == "first_open" and isinstance(n, (int, float))] or [0])
    best = {}
    for name, n in disc or []:
        k = kind_of(name)
        if not k or not isinstance(n, (int, float)) or n <= 0 or n < MIN_SHARE * fo:
            continue
        rank = (n, bool(set(words(name)) & _CREATED))
        if k not in best or rank > best[k][0]:
            best[k] = (rank, name)
    return {k: v[1] for k, v in best.items()} if "splash" in best else {}


def discover(ga, today):
    rows = ga.report_all({"dateRanges": [{"startDate": (today - timedelta(days=DISC_DAYS)).isoformat(),
                                          "endDate": today.isoformat()}],
                          "dimensions": [{"name": "eventName"}], "metrics": [{"name": USERS}],
                          "orderBys": [{"metric": {"metricName": USERS}, "desc": True}]}, extra=gf.NEW_USERS)
    return [[r.get("eventName"), int(r.get(USERS) or 0)] for r in rows]


def _day(v):
    v = str(v or "")
    return "%s-%s-%s" % (v[:4], v[4:6], v[6:]) if len(v) == 8 and v.isdigit() else None


def installed_on(a, b):
    """GA4's own filter: the users whose FIRST session was on one of the days a … b (firstSessionDate: the property's
    days, as the report's dates)."""
    return [ga4._in_list("firstSessionDate", [(a + timedelta(days=i)).strftime("%Y%m%d") for i in range((b - a).days + 1)])]


def read_days(ga, events, a, b, now_iso, upto):
    """The users who first came on the days a … b (their install day) and logged first_open / each picked event in any
    session from then up to `upto` (today) → {install day: record} (only the days GA4 answered; on such a day a picked
    event with no row = 0, an event not picked = null)."""
    names = dict(events, first_open="first_open")
    have = [k for k in KINDS if names.get(k)]
    kind = {names[k]: k for k in have}
    new_on, lo, hi = installed_on(a, b), a.isoformat(), b.isoformat()
    body = {"dateRanges": [{"startDate": lo, "endDate": upto.isoformat()}],
            "dimensions": [{"name": "firstSessionDate"}, {"name": "eventName"}], "metrics": [{"name": USERS}]}
    tot = ga.report_all(body, events=[names[k] for k in have], extra=new_on)
    by_cc = ga.report_all(dict(body, dimensions=[{"name": "firstSessionDate"}, {"name": "countryId"},
                                                 {"name": "eventName"}]),
                          events=[names[k] for k in have if KINDS.index(k) < CC_N], extra=new_on, page_rows=PAGE_ROWS)
    days = {}
    for r in tot:
        d, k = _day(r.get("firstSessionDate")), kind.get(r.get("eventName"))
        if d and k and lo <= d <= hi:
            rec = days.setdefault(d, {"t": [0 if names.get(x) else None for x in KINDS], "c": {},
                                      "ev": dict(events), "at": now_iso})
            rec["t"][KINDS.index(k)] = int(r.get(USERS) or 0)
    for r in by_cc:
        d, k, cc = _day(r.get("firstSessionDate")), kind.get(r.get("eventName")), r.get("countryId")
        if d in days and k and cc not in ga4.NOT_SET:
            v = days[d]["c"].setdefault(cc, [0 if names.get(x) else None for x in KINDS[:CC_N]])
            v[KINDS.index(k)] = int(r.get(USERS) or 0)
    return days


def first_day(main, today):
    """The First open store's own first day (the page's history starts there), else the recent window's."""
    ds = [d for d in (main or {}).get("days") or {} if isinstance(d, str)]
    return gu._d(min(ds)) if ds else today - timedelta(days=RECENT_DAYS - 1)


def step_app(ga, store, main, today, now):
    """One app's run on its store → "fetched" (something read), "fresh" (nothing due) or "no_events". Raises Stop."""
    did, now_iso = False, gu._now_iso(now)
    if not store.get("events_at") or gu._hours_since(store.get("events_at"), now) >= EVENTS_DAYS * 24:
        ev = pick_events(discover(ga, today))
        if ev or not store.get("events"):                 # an empty re-pick (GA4 answered nothing / a thin week) keeps
            if store.get("events") and ev != store["events"]:   # the pick: an event the app stopped logging reads 0s
                store.setdefault("events_changed", []).append({"at": today.isoformat(), "from": store["events"]})
            store["events"] = ev
        store["events_at"], did = now_iso, True
    ev = store.get("events") or {}
    if not ev:
        return "no_events"
    days = store.setdefault("days", {})
    first, recent = first_day(main, today), today - timedelta(days=RECENT_DAYS - 1)
    bf = store.setdefault("backfill", {})
    if not bf.get("from") or first < gu._d(bf["from"]):      # (the First open store reached further back: from there)
        bf.update({"from": first.isoformat(), "next": first.isoformat(), "done": False})
    nxt = gu._d(bf["next"])
    if bf.get("done") and store.get("recent_at"):            # caught up: only what a break left unsettled before the window
        nxt = max(nxt, gu.refresh_from(store, recent, RECENT_DAYS))
    for a, b in gf._chunks(nxt, recent - timedelta(days=1), CHUNK_DAYS):
        days.update(read_days(ga, ev, a, b, now_iso, today))
        bf["next"] = (b + timedelta(days=1)).isoformat()
        did = True
    bf["done"] = True
    if gu._hours_since(store.get("recent_at"), now) >= REFRESH_HOURS:
        days.update(read_days(ga, ev, max(first, recent), today, now_iso, today))   # the newest read of a young day wins
        store["recent_at"] = now_iso
        did = True
    return "fetched" if did else "fresh"


# ── store and state ─────────────────────────────────────────────────────────────────────────────────────────────────
def store_path(data_dir, app_id):
    return os.path.join(data_dir, DIR, gu.file_key(app_id) + ".json.gz")


def load_store(path):
    s = gu.load_store(path)
    return s if isinstance(s, dict) and s.get("v") == STORE_V else None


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


COUNTS = ("selected", "with_ga4", "fetched", "fresh", "no_events", "failed", "deferred", "waiting", "calls", "tokens",
          "thresholded")


def refresh_all(cfg, data_dir, apps, now=None, clock=time.monotonic, budget=BUDGET_SEC):
    """Every selected app with a First open store (its screens picked) → {"counts", "apps": {app id: fetched|fresh|
    no_events|failed|deferred|waiting}}. The apps that waited longest first. Never raises; never prints."""
    now = now or datetime.now(timezone.utc)
    t0 = clock()
    counts = dict.fromkeys(COUNTS, 0)
    out = {"counts": counts, "apps": {}}
    try:
        state, ust = load_state(data_dir), gu.load_state(data_dir)
        routes = ust["routes"].get("by_package") or {}
        tokens, _ = ga4_probe.owner_tokens({"GA4_REFRESH_TOKENS": cfg.get("refresh_tokens") or "",
                                            "GA4_REFRESH_TOKEN": cfg.get("refresh_token") or ""})
        owner_rt, access, props, now_iso = dict(tokens), {}, {}, gu._now_iso(now)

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
            main = gf.load_store(gf.store_path(data_dir, aid))
            st_ = (main or {}).get("steps") or {}
            if not (main and main.get("days") and "splash" in st_ and "home" in st_
                    and (str(main.get("property_id")), str(main.get("stream_id")))
                    == (str(r["property_id"]), str(r["stream_id"]))):
                out["apps"][aid] = "waiting"            # no First open page for it (yet): nothing to stand beside
                continue
            st = state["fetch"].setdefault(aid, {})
            if st.get("fail") and gu._hours_since(st.get("last_try"), now) < RETRY_HOURS:
                out["apps"][aid] = "failed"
                continue
            todo.append((a, st, r, main))
        todo.sort(key=lambda t: (not t[1].get("deferred"), t[1].get("last_ok") or "", t[0]["app_id"]))
        for a, st, r, main in todo:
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
            tz = ust["tz"].get(pid) or main.get("time_zone") or "UTC"
            today = now.astimezone(ZoneInfo(tz)).date()
            path = store_path(data_dir, aid)
            store = load_store(path) or {"v": STORE_V}
            ga = gf.App(access[owner], pid, r["stream_id"], prop, over=over, max_calls=MAX_CALLS)
            try:
                res = step_app(ga, store, main, today, now)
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
                    store.update(v=STORE_V, app_id=aid, package=a["package"], property_id=pid, stream_id=r["stream_id"],
                                 time_zone=tz)
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    write_json_gz_stable(path, store)
                st["key"] = gu.file_key(aid)
                counts["calls"] += ga.calls
                counts["tokens"] += ga.tok
                counts["thresholded"] += bool(ga.thresholded)
        save_state(data_dir, state)
    except Exception as e:                              # a bug here must never cost the build
        out["error"] = type(e).__name__
    for v in out["apps"].values():
        if v in counts:
            counts[v] += 1
    return out


def log_line(status):
    """The build log's ONE line for this step — counts only (GA4's thresholded answers only while there are some)."""
    c = (status or {}).get("counts") or {}
    thr = gaud._int(c.get("thresholded"))
    return ("ga4 first open events: apps %d, with GA4 %d, fetched %d, fresh %d, no events %d, failed %d, deferred %d, "
            "waiting %d, calls %d, tokens %d%s%s" % tuple([gaud._int(c.get(k)) for k in (
                "selected", "with_ga4", "fetched", "fresh", "no_events", "failed", "deferred", "waiting", "calls",
                "tokens")] + [", thresholded %d" % thr if thr else "",
                              (", error " + status["error"]) if (status or {}).get("error") else ""]))
