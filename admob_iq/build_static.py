"""Daily static-site build — the WHOLE 'backend' for the free, no-code host.

One command:  python -m admob_iq.build_static

It (1) pulls AdMob for every account, (2) runs the full analysis engine,
(3) writes  site/dashboard.json  and copies the dashboard UI into  site/, and
(4) sends Telegram + Email alerts. History lives in flat JSON files (FileRepo),
so there is NO always-on server and NO database. A once-a-day schedule
(GitHub Actions or a hosting control-panel cron) runs this; the static  site/
folder is what gets served (Cloudflare Pages / BunnyCDN / your own hosting).

Accounts come from the ADMOB_ACCOUNTS_JSON secret if set (nothing committed),
else config/accounts.yaml, else a built-in mock so the very first deploy still
shows a working demo instead of crashing.
"""

import calendar
import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timezone, timedelta

from . import stage_clock as _sc          # first package import: its clock times the imports below (measure only)
from .config import settings, load_accounts
from .db import FileRepo
from .fetch import fetcher
from .fetch.coverage import verify_coverage, verify_entity_spans
from .api.dataservice import build_from_db, build_dashboard, empty_dashboard
from .alerting import notify as notifier
from . import deploy_guard, numbers_pass
# the _headers primitives live in deploy_guard (it needs them and must not import this module); same names here
from .deploy_guard import HEADERS_MAX_RULES, headers_cover, headers_rule_count      # noqa: F401

_ICON = {"critical": "🔴", "warning": "🟠", "watch": "🟡", "good": "🎉"}


def _shipgz(out_dir, name, obj):
    """Write `obj` as a GZIPPED JSON file (name + '.gz') and delete any stale uncompressed copy — a
    big lazy asset then stays under Cloudflare's 25MB/file cap WITHOUT trimming any data (JSON gzips
    ~10x). The frontend fetches the .gz and inflates it in the browser (DecompressionStream)."""
    import gzip
    with gzip.open(os.path.join(out_dir, name + ".gz"), "wt", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    try:
        os.remove(os.path.join(out_dir, name))
    except OSError:
        pass


def _spend_to_usd(spend, rate):
    """Scale a RAW source-currency spend cache (v2) into USD (AdMob's base) with a single `rate`
    (source→USD). installs are counts (untouched); daily / convval / campaign costs scale by `rate`.
    The display USD⇄INR toggle is derived from this SAME rate, so INR spend round-trips to the exact
    rupee Google Ads reports — no fetch-time-vs-display-time FX drift. Every other key (the D0 dates,
    lag and drift percentage: d1_fixed_till & co.) rides along unchanged."""
    if not isinstance(spend, dict) or spend.get("error") or not rate:
        return spend
    out = dict(spend)
    out["daily"] = {sid: {d: int(round(v * rate)) for d, v in dd.items()}
                    for sid, dd in (spend.get("daily") or {}).items()}
    out["convval"] = {sid: {d: round(v * rate, 2) for d, v in dd.items()}
                      for sid, dd in (spend.get("convval") or {}).items()}
    out["convval_day1"] = {sid: {d: round(v * rate, 2) for d, v in dd.items()}
                           for sid, dd in (spend.get("convval_day1") or {}).items()}
    if "convval_d0day" in spend:           # the install-day ("Day") D0 (merge_spend): the same ONE rate as convval_day1
        out["convval_d0day"] = {sid: {d: round(v * rate, 2) for d, v in dd.items()}
                                for sid, dd in (spend.get("convval_d0day") or {}).items()}
    out["campaigns"] = {sid: [{**c, "cost_micros": int(round((c.get("cost_micros") or 0) * rate))}
                             for c in lst]
                        for sid, lst in (spend.get("campaigns") or {}).items()}
    return out


def _spend_daily_dated(spend, data_dir, dashboard=None):
    """The dashboard's $ view of Google Ads spend (owner-approved; the Marketing ROAS tab, Overview, the app page and the
    hub all read it): each day's RAW rupee spend at its month's one rate (dashboard["fx_month"], the page's own table),
    else at THAT day's own INR→USD rate, with the ROI section's own lookup (value_build._load_fx + engine.value._fx_fn: a
    weekend / holiday takes the previous business day, a day before the series its first rate).
    → {store id: {day: USD micros}}, or None when there is nothing dated to give: spend not billed in INR (a USD account;
    any other currency, since the page explains the rule in rupees only) or no dated rate yet. Every screen then keeps
    ONE rate for every day, as before. `spend` is only read; "daily" (one rate) is not touched."""
    if not isinstance(spend, dict) or spend.get("error"):
        return None
    ccy = spend.get("currency_src")
    if ccy != "INR":                       # the payload's currency_src (build_roas) must say INR for the page to explain it
        return None
    from .engine import value as val
    from .value_build import _load_fx
    f, mode = val._fx_fn(_load_fx(data_dir, dashboard, ccy), ccy)
    if mode != "dated":
        return None
    return {sid: {d: int(round(v * f(date.fromisoformat(d)))) for d, v in dd.items()}
            for sid, dd in (spend.get("daily") or {}).items()}


def _first_day(dashboard):
    """The first AdMob placements day on the dashboard (each placement's daily rows are sorted), or None. Never raises
    (it runs inside the ROAS step, which a raise would cost whole)."""
    try:
        return min((str(p["daily"][0][0])[:10] for p in dashboard.get("placements") or [] if p.get("daily")),
                   default=None)
    except Exception:
        return None


def _fx_month_step(dashboard, data_dir, first, today, fetch):
    """💱 dashboard["fx_month"]: one $→₹ rate per month (value_build.fx_month_table: manual > finance > sheet > auto),
    after the finance site's month rates are read when `fetch` (live builds: value_build.fetch_fx_finance; a failed read
    keeps its last good copy). No month with a rate: no key (the dashboard as before). Health lines, one each at most:
    "fx finance skipped: <type>" (that read), "fx month skipped: <type>" (no table), "fx month skipped: DataWarning" (an
    invalid month or rate left out), "fx rate check skipped: DataWarning" (a manual / finance / sheet rate in use more
    than 5% off its month's ECB mean — kept, but worth a look). Never raises."""
    from .value_build import fetch_fx_finance, fx_month_table
    bad = odd = 0
    if fetch:
        try:
            bad += fetch_fx_finance(data_dir)
        except Exception as e:
            print(f"fx finance skipped: {type(e).__name__}", file=sys.stderr)
    try:
        tab, b, odd = fx_month_table(data_dir, first, today)
        bad += b
        if tab["r"]:
            dashboard["fx_month"] = tab
    except Exception as e:
        print(f"fx month skipped: {type(e).__name__}", file=sys.stderr)
    if bad:
        print("fx month skipped: DataWarning", file=sys.stderr)
    if odd:
        print("fx rate check skipped: DataWarning", file=sys.stderr)


def _fx_month_off(spend, dated, tab):
    """The output check: the dated $ spend days whose $ × their month's rate is not the rupees billed (±₹1) — every one
    a day the page's ₹ and $ would tell apart (0: all agree) → that count; any → ONE health line "fx spend check
    skipped: DataWarning" (its own step: never folded into the invalid-input line of _fx_month_step)."""
    r, raw = (tab or {}).get("r") or {}, (spend or {}).get("daily") or {}
    n = sum(1 for sid, dd in (dated or {}).items() for d, v in dd.items()
            if abs(v * r.get(d[:7], 0) - (raw.get(sid) or {}).get(d, 0)) > 1e6)
    if n:
        print("fx spend check skipped: DataWarning", file=sys.stderr)
    return n


@_sc.timed("gads_geo")
def _gads_geo_step(s, data_dir, spend, today):
    """The ROAS step, right after the spend cache is written: Google Ads cost by country for the Install value tab
    (fetch.gads_geo; SPEC_CD_GEO §G.7), only when GADS_GEO is on. Its own try — a failure costs only the geo cache's
    update (spend, ROAS and every other output are unchanged). `spend` is only read. One counts-only line either way."""
    if not s.get("gads_geo"):
        return
    try:
        from .fetch.gads_geo import geo_step
        _days = _gads_geo_days(s, data_dir, spend)              # GADS_ARCHIVE: the same chunks by day (or None)
        with _sc.stage("gads_geo_weekly"):
            print(geo_step(s, data_dir, spend, today, days=_days) if _days is not None
                  else geo_step(s, data_dir, spend, today), file=sys.stderr)
        if _days is not None:
            try:
                from .fetch.gads_geo_day import day_step
                with _sc.stage("gads_geo_day"):
                    print(day_step(s, data_dir, spend, today, _days), file=sys.stderr)
            except Exception as _de:
                print(f"gads geo days skipped: {type(_de).__name__}", file=sys.stderr)
    except Exception as _ge:
        print(f"gads geo skipped: {type(_ge).__name__}", file=sys.stderr)


def _gads_geo_days(s, data_dir, spend):
    """GADS_ARCHIVE on: the open country × day store (fetch.gads_geo_day) the geo chunks also write to, else None. Its own
    try: a failure here leaves the geo step exactly as without it."""
    if not s.get("gads_archive"):
        return None
    try:
        from .fetch.gads_geo_day import open_store
        return open_store(data_dir, spend)
    except Exception as _oe:
        print(f"gads geo days skipped: {type(_oe).__name__}", file=sys.stderr)
        return None


@_sc.timed("gads_archive")
def _gads_archive_step(s, data_dir, spend, today):
    """The ROAS step, after the geo step: the Google Ads archive (fetch.gads_archive — settings + change history, rows per
    campaign × day, spend by hour; private data/ only, nothing shown), only when GADS_ARCHIVE is on. Its own try — a
    failure costs only the archive's update (spend, ROAS and every other output are unchanged). `spend` is only read.
    Counts-only lines."""
    if not s.get("gads_archive"):
        return
    try:
        from .fetch.gads_archive import archive_step
        for _ln in archive_step(s, data_dir, spend, today):
            print(_ln, file=sys.stderr)
    except Exception as _ae:
        print(f"gads archive skipped: {type(_ae).__name__}", file=sys.stderr)


@_sc.timed("gads_inst")
def _gads_inst_step(s, data_dir, spend, today):
    """The ROAS step, after the archive: Google Play's install count and Google Ads' first opens per app × day × country
    for the First open tab (fetch.gads_inst_day; private data/ only), only when GADS_INST is on. Its own try — a failure
    costs only that store's update. `spend` is only read. One counts-only line."""
    if not s.get("gads_inst"):
        return
    try:
        from .fetch.gads_inst_day import step
        print(step(s, data_dir, spend, today), file=sys.stderr)
    except Exception as _ie:
        print(f"gads inst skipped: {type(_ie).__name__}", file=sys.stderr)


def data_quality(repo, totals):
    """Post-fetch integrity check: confirm the stored data has no truncation holes.
    Runs verify_coverage over each report's OWN span (excluding the newest, partial day so a
    normal thin 'today' isn't flagged) and reports any slice the safe-fetch layer couldn't
    split. Attached to the dashboard so a gap is visible, never silent."""
    import sys
    from datetime import date as _date

    def _span_check(rows, label, entity_key=None):
        dates = sorted({str(r.get("report_date"))[:10] for r in rows if r.get("report_date")})
        if len(dates) < 2:
            return {"report": label, "ok": True, "note": "too little data to check"}
        lo = _date.fromisoformat(dates[0])
        hi = _date.fromisoformat(dates[-2])           # drop the newest (possibly partial) day
        rep = verify_coverage([r for r in rows if str(r.get("report_date"))[:10] <= dates[-2]], lo, hi)
        rep["report"] = label
        if entity_key:
            sp = verify_entity_spans(rows, entity_key=entity_key)
            rep["clipped_suspects"] = sp["clipped_suspects"][:10]
        for f in rep.get("flags", []):
            print(f"data-quality [{label}]: {f}", file=sys.stderr)
        return rep

    dq = {"truncations": totals.get("truncations", []), "reports": []}
    try:
        dq["reports"].append(_span_check(list(repo.fetch_network()), "network"))
    except Exception as e:
        print(f"data-quality network check skipped: {e}", file=sys.stderr)
    try:
        dq["reports"].append(_span_check(list(repo.fetch_country()), "country", entity_key="country"))
    except Exception as e:
        print(f"data-quality country check skipped: {e}", file=sys.stderr)
    try:                                             # ad-unit totals (requests / matched source of truth)
        mu = list(getattr(repo, "fetch_mediation_unit", list)())
        if mu:
            dq["reports"].append(_span_check(mu, "mediation_unit"))
    except Exception as e:
        print(f"data-quality mediation_unit check skipped: {e}", file=sys.stderr)
    dq["ok"] = not dq["truncations"] and all(r.get("ok", True) for r in dq["reports"])
    if dq["truncations"]:
        print(f"data-quality: {len(dq['truncations'])} UNSPLITTABLE truncation(s) — data incomplete!",
              file=sys.stderr)
    return dq


def _tz_label(tz: str) -> str:
    """Friendly label for the reporting timezone, shown in the UI so the user knows
    which clock the numbers are on (and why they match their AdMob app)."""
    t = (tz or "").lower()
    if "kolkata" in t or "calcutta" in t:
        return "India Standard Time (IST)"
    if "los_angeles" in t:
        return "US Pacific Time (PT)"
    if t in ("utc", "etc/utc"):
        return "UTC"
    return tz or "—"


def resolve_accounts():
    """Secret (JSON) > accounts.yaml > mock. Keeps secrets out of the repo."""
    raw = os.getenv("ADMOB_ACCOUNTS_JSON", "").strip()
    if raw:
        data = json.loads(raw)
        return data if isinstance(data, list) else data.get("accounts", [])
    return load_accounts()


def alert_lines(dashboard):
    """One notification line per alert item. Handles BOTH shapes: grouped alerts (one
    placement with a `metrics` list — the current build_from_db output) and the older
    flat per-metric item (a single `message`). Never KeyErrors on a missing field."""
    lines = []
    for a in dashboard.get("alerts", {}).get("items", []):
        icon = _ICON.get(a.get("severity"), "•")
        geo = a.get("country") or "all countries"
        place = a.get("place", "?")
        mets = a.get("metrics")
        desc = "; ".join(m.get("message", "") for m in mets) if mets else a.get("message", "")
        lost = a.get("lost")
        losttxt = f' (~${lost}/day)' if lost else ''
        sev = str(a.get("severity", "")).upper()
        lines.append(f'{icon} [{sev}] {place} — {desc}{losttxt} · {geo}')
    return lines


TG_MAX = 4000       # Telegram rejects a message over 4,096 characters (HTTP 400): a longer list goes out in parts


def _tg_parts(items):
    """[(ids, line)] → [(text, ids)], each text ≤ TG_MAX characters of whole lines (one over-long line is
    cut into pieces rather than dropped)."""
    parts, cur, ids = [], "", []
    for i, line in items:
        pieces = [line[k:k + TG_MAX] for k in range(0, len(line), TG_MAX)] or [""]
        for piece in pieces:
            if cur and len(cur) + 1 + len(piece) > TG_MAX:
                parts.append((cur, ids))
                cur, ids = "", []
            cur = cur + "\n" + piece if cur else piece
            ids = ids + [x for x in i if x not in ids]
    if cur:
        parts.append((cur, ids))
    return parts


def _urgent(line):
    return "[CRITICAL]" in line or "[WARNING]" in line or line.startswith("🎉")


def _split_tail(a, s):
    """" · <the change's split in one line>" for a GA4 alert (SPEC_SPLIT S8: installs se … · real … (total …)) — "" when it
    has none, for an update's verdict (its rows carry theirs), or with SPLIT off. The message itself never changes."""
    if not s.get("split", True):
        return ""
    try:
        from .engine import attrib
        t = attrib.alert_line(a)
    except Exception:
        return ""
    return " · " + t if t else ""


def notify_status(s):
    """The Alerts screen's Telegram / Email lines: is each channel really sending? Booleans only — never a token, chat id or
    address. A channel sends only with NOTIFY_DRY_RUN off AND its setup in place (send_telegram / send_email skip otherwise)."""
    live = not s.get("notify_dry_run", True)
    smtp = s.get("smtp") or {}
    return {"dry_run": not live,
            "telegram": bool(live and s.get("telegram_token") and s.get("telegram_chat")),
            "email": bool(live and smtp.get("host") and smtp.get("to"))}


def _admob_lines(dashboard):
    """[(key, line)] of the AdMob cards, then the approved-range breaches. The key is the alert: a card's ad unit, a
    breach's unit + metric + side — then its severity, last (_covered). A card's start date is NOT in it: it is shown
    only and moves between builds (AdMob back-fills, the first metric of its severity changes)."""
    items = dashboard.get("alerts", {}).get("items", [])
    out = [("a|%s|%s" % (a.get("id") or a.get("place"), a.get("severity")), line)
           for a, line in zip(items, alert_lines(dashboard))]
    # out-of-range (approved-range breach) alerts — separate list, folded into the digest
    for a in dashboard.get("range_alerts", []):
        icon = _ICON.get(a.get("severity"), "•")
        sev = str(a.get("severity", "")).upper()
        geo = a.get("country") or "all countries"
        out.append(("r|%s|%s|%s|%s" % (a.get("id"), a.get("metric"), a.get("dir"), a.get("severity")),
                    f'{icon} [{sev}] {a.get("place", "?")} — {a.get("message", "")} · approved-range breach · {geo}'))
    return out


def send_alerts(dashboard, s, data_dir=None, now=None):
    """Telegram gets the urgent ones live; email gets the full daily digest.
    dry_run (the default until creds are set) just formats — nothing leaks.
    A GA4 uninstall alert is sent ONCE, so its results carry `uninstall_ids` (see uninstall_delivered);
    its urgent lines go in their OWN Telegram message(s), so a long AdMob list can never sink them.
    With `data_dir`, an urgent AdMob / approved-range line goes to Telegram ONCE too (data/telegram_state.json, kept
    by _telegram_step after): its results carry `admob_keys`."""
    pairs = _admob_lines(dashboard)
    lines = [line for _, line in pairs]
    # GA4 uninstall alerts: only the ones not sent yet — each episode goes out ONCE (mark_notified after)
    uni = []
    for a in (dashboard.get("uninstall") or {}).get("alerts", []):
        if not a.get("notify"):
            continue
        icon = _ICON.get(a.get("severity"), "•")
        sev = str(a.get("severity", "")).upper()
        what = {"impact": "update impact (GA4)", "impact_late": "late update impact (GA4)"}.get(a.get("family"),
                                                                                               "uninstall (GA4)")
        uni.append((a.get("id"), f'{icon} [{sev}] {a.get("message", "")}{_split_tail(a, s)} · {what}'))
    # GA4 Active users alerts: the same rule (sent ONCE — mark_notified_active after), the same channels
    for a in (dashboard.get("active") or {}).get("alerts", []):
        if not a.get("notify"):
            continue
        icon = _ICON.get(a.get("severity"), "•")
        sev = str(a.get("severity", "")).upper()
        uni.append((a.get("id"), f'{icon} [{sev}] {a.get("message", "")}{_split_tail(a, s)} · active users (GA4)'))
    # GA4 Install value alerts: the same rule (sent ONCE — mark_notified_value after), the same channels
    for a in (dashboard.get("value") or {}).get("alerts", []):
        if not a.get("notify"):
            continue
        icon = _ICON.get(a.get("severity"), "•")
        sev = str(a.get("severity", "")).upper()
        uni.append((a.get("id"), f'{icon} [{sev}] {a.get("message", "")}{_split_tail(a, s)} · install value (GA4 + Ads)'))
    # CPI vs eCPM alarms: the same rule (each notice sent ONCE — mark_notified_cpi after; ≤ 1 per app per 7 days)
    for a in (dashboard.get("cpi") or {}).get("alerts", []):
        if not a.get("notify"):
            continue
        icon = _ICON.get(a.get("severity"), "•")
        sev = str(a.get("severity", "")).upper()
        uni.append((a.get("id"), f'{icon} [{sev}] {a.get("message", "")} · ads cost vs earning (Google Ads + AdMob)'))
    if not lines and not uni:
        return []
    dry = s["notify_dry_run"]
    results = []
    sent = _tg_sent(_tg_state(data_dir), now or datetime.now(timezone.utc)) if data_dir else {}
    urgent = [((k,), l) for k, l in pairs if _urgent(l) and not _covered(k, sent)]
    for text, keys in _tg_parts(urgent):
        try:
            r = notifier.send_telegram(text, s["telegram_token"], s["telegram_chat"], dry)
        except Exception as e:                     # network error: not sent → it goes again next run
            r = {"channel": "telegram", "status": "error", "error": type(e).__name__}
        results.append(dict(r, admob_keys=keys))
    u_urgent = [((i,), l) for i, l in uni if _urgent(l)]
    for text, ids in _tg_parts(u_urgent):
        try:
            r = notifier.send_telegram(text, s["telegram_token"], s["telegram_chat"], dry)
        except Exception as e:                     # network error: not sent → it stays due for the next run
            r = {"channel": "telegram", "status": "error", "error": type(e).__name__}
        results.append(dict(r, uninstall_ids=ids))
    r = notifier.send_email("AdMob IQ — daily alerts", "\n".join(lines + [l for _, l in uni]), s["smtp"], dry)
    # the digest is the channel of a watch — and of an urgent one while no Telegram bot is set up
    tg_off = not s.get("telegram_token")
    results.append(dict(r, uninstall_ids=[i for i, l in uni if tg_off or not _urgent(l)]) if uni else r)
    return results


def uninstall_delivered(results, s):
    """The uninstall alert ids whose channel took them: a dry run counts as sent (switching NOTIFY_DRY_RUN
    off never dumps a backlog); otherwise Telegram answered 2xx or the email went out. A failed / refused
    send (e.g. HTTP 400 / 429, no bot token or SMTP host yet) is NOT sent — the alert stays due."""
    got = set()
    for r in results or []:
        ids = r.get("uninstall_ids") or []
        if r.get("dry_run"):
            ok = bool(s["notify_dry_run"])
        elif r.get("channel") == "telegram":
            ok = isinstance(r.get("status"), int) and 200 <= r["status"] < 300
        else:
            ok = r.get("status") == "sent"
        if ok:
            got.update(ids)
    return got


# ── Telegram: AdMob alerts once, the live revenue summary, a failed call on the next build's banner ────────────────
TG_STATE = "telegram_state.json"   # private data/ only: sent AdMob alert keys, today's live message id, the last failure
TG_FORGET_DAYS = 3                 # an AdMob / range alert gone this long is over: its return goes out again
_CUR_SIGN = {"USD": "$", "INR": "₹", "EUR": "€", "GBP": "£"}


def _tg_state(data_dir):
    try:
        with open(os.path.join(data_dir, TG_STATE), encoding="utf-8") as f:
            st = json.load(f)
        if isinstance(st, dict) and st.get("v") == 1:
            return st
    except (OSError, ValueError):
        pass
    return {"v": 1}


def _tg_sent(st, now):
    """The AdMob / range alert keys already sent and seen within TG_FORGET_DAYS ({key: last seen})."""
    cut = (now - timedelta(days=TG_FORGET_DAYS)).isoformat(timespec="seconds")
    return {k: v for k, v in (st.get("sent") or {}).items() if isinstance(v, str) and v >= cut}


_SEV_RANK = {"critical": 0, "warning": 1}


def _covered(k, sent):
    """The sent key that already covers alert key `k`: itself, or the same alert at a WORSE severity (critical covers
    warning: an easing alert is not news; worse is). None: not sent."""
    if k in sent:
        return k
    head, _, sev = k.rpartition("|")
    return next((f"{head}|{w}" for w, r in _SEV_RANK.items() if r < _SEV_RANK.get(sev, 9) and f"{head}|{w}" in sent),
                None)


def _tg_ok(r, s):
    """A Telegram call that counts as delivered: 2xx, an edit of the text the message already shows, or a dry run
    (counted as sent: switching NOTIFY_DRY_RUN off never dumps a backlog)."""
    if r.get("dry_run"):
        return bool(s["notify_dry_run"])
    return bool(r.get("same")) or (isinstance(r.get("status"), int) and 200 <= r["status"] < 300)


def _money(v, cur):
    sign = _CUR_SIGN.get(cur)
    return f"{sign}{v:,.2f}" if sign else f"{v:,.2f} {cur}"


def _chg(now, base):
    """"▲ 5.2%" / "▼ 3.1%": now vs base; "" without a base above 0."""
    if not base or base <= 0:
        return ""
    d = (now - base) / base * 100
    return f'{"▲" if d >= 0 else "▼"} {abs(d):.1f}%'


def _intra_at(pts, mm):
    """The eCPM Today tile's at() (frontend ecIntra): a day's [earnings micros, impressions] so far at minute `mm` of its
    points [minute, earnings micros, impressions] — that point, between two points ≤ 3 h apart, or the last point up to
    90 min before; None otherwise."""
    a = b = None
    for p in pts:
        if p[0] <= mm:
            a = p
        else:
            b = p
            break
    if a and a[0] == mm:
        return a[1], a[2]
    if a and b and b[0] - a[0] <= 180:
        f = (mm - a[0]) / (b[0] - a[0])
        return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f
    return (a[1], a[2]) if a and mm - a[0] <= 90 else None


def live_text(dashboard, top=5):
    """The Telegram live revenue summary (owner, 9 Dec 2026: "app live ye sab aa sake uspe" → "Live revenue summary"):
    today so far vs yesterday at the same time, eCPM, yesterday's full day and the top apps — the eCPM Today tile's own
    numbers (dashboard["ecpm_intraday"], read its way), in the report currency. None while today has no point."""
    X = dashboard.get("ecpm_intraday") or {}
    t = X.get("t") or []
    if not t or X.get("today") != dashboard.get("today_date"):
        return None
    cur = dashboard.get("currency") or "USD"
    m, e, i = t[-1][:3]
    ya = _intra_at(X.get("y") or [], m)
    lab = dashboard.get("report_tz_label") or ""
    zone = lab[lab.rfind("(") + 1:-1] if lab.endswith(")") and "(" in lab else (dashboard.get("report_tz") or "")
    h = (m // 60) % 24
    day = datetime.strptime(X["today"], "%Y-%m-%d")
    out = [f'📊 Live revenue · {day:%a} {day.day} {day:%b} · updated {(h % 12) or 12}:{m % 60:02d} '
           f'{"AM" if h < 12 else "PM"} {zone}'.rstrip()]
    c = _chg(e, ya[0]) if ya else ""
    out.append(f"Today so far: {_money(e / 1e6, cur)}"
               + (f" ({c} vs {_money(ya[0] / 1e6, cur)} at this time yesterday)" if c else ""))
    if i:
        yec = ya[0] / (ya[1] * 1000) if ya and ya[1] else None
        out.append(f"eCPM: {_money(e / (i * 1000), cur)}"
                   + (f" (yesterday at this time {_money(yec, cur)})" if yec is not None else ""))
    yk = (dashboard.get("kpis_by_range") or {}).get("yesterday") or {}
    if yk.get("to") == X.get("yday") and yk.get("revenue") is not None:
        out.append(f'Yesterday full day: {_money(yk["revenue"], cur)}')
    rows = []
    for name, a in (X.get("apps") or {}).items():
        p = next((p for p in a.get("t") or [] if p[0] == m), None)
        if p and p[1] > 0:
            rows.append((p[1], name, _intra_at(a.get("y") or [], m)))
    rows.sort(key=lambda r: (-r[0], r[1]))
    if rows:
        out += ["", "Top apps today:"]
        for n, (ea, name, yb) in enumerate(rows[:top], 1):
            c = _chg(ea, yb[0]) if yb else ""
            out.append(f"{n}. {name}: {_money(ea / 1e6, cur)}" + (f" ({c})" if c else ""))
    return "\n".join(out)


def _live_summary(dashboard, st, s):
    """The live summary's Telegram call: today's message edited; a new silent one (its id kept in `st`) on a new day, or
    when Telegram says the old one is gone. None: nothing to show yet."""
    day, tok, chat = dashboard.get("today_date"), s["telegram_token"], s["telegram_chat"]
    lv = st.get("live") or {}
    try:
        text = live_text(dashboard)                # (inside: a bad data shape is a kept failure, never lost marks)
        if not text:
            return None
        if lv.get("day") == day and lv.get("mid"):
            r = notifier.edit_telegram(text, lv["mid"], tok, chat)
            if _tg_ok(r, s) or r.get("status") != 400:
                return r                           # edited — or failed for now (5xx / 429): no second message
        r = notifier.send_telegram(text, tok, chat, False, silent=True)
        if r.get("message_id"):
            st["live"] = {"day": day, "mid": r["message_id"]}
        return r
    except Exception as e:
        return {"channel": "telegram", "status": "error", "error": type(e).__name__}


def _telegram_step(dashboard, data_dir, s, results, now=None):
    """After send_alerts, into the private data/telegram_state.json: (1) the urgent AdMob / range lines Telegram took
    (a dry run: counted as sent) are not sent again while their alert stays — one gone TG_FORGET_DAYS is over; (2) the
    live revenue summary (Telegram set up and NOTIFY_DRY_RUN off): one silent message a day, edited at every build;
    (3) a failed Telegram call is kept for the NEXT build's health banner (this step runs after the page's is made).
    Failure-isolated; the public log gets the error type only."""
    try:
        now = now or datetime.now(timezone.utc)
        iso = now.isoformat(timespec="seconds")
        st = _tg_state(data_dir)
        sent = _tg_sent(st, now)
        took = {k for r in results or [] if "admob_keys" in r and _tg_ok(r, s) for k in r["admob_keys"]}
        for k, line in _admob_lines(dashboard):
            if _urgent(line):
                if k in took:
                    sent[k] = iso
                c = _covered(k, sent)
                if c:
                    sent[c] = iso                  # last seen while sent: the alert is still on
        st["sent"] = sent
        live = not s["notify_dry_run"] and s.get("telegram_token") and s.get("telegram_chat")
        calls = [r for r in results or [] if r.get("channel") == "telegram" and not r.get("dry_run")]
        if live:
            r = _live_summary(dashboard, st, s)
            calls += [r] if r else []
        bad = [r for r in calls if not _tg_ok(r, s)]
        if bad:
            st["fail"] = {"at": iso, "err": bad[0].get("error") or "HTTP%s" % bad[0].get("status")}
        elif calls or not live:
            st.pop("fail", None)
        os.makedirs(data_dir, exist_ok=True)
        p = os.path.join(data_dir, TG_STATE)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(st, f, separators=(",", ":"))
        os.replace(p + ".tmp", p)
    except Exception as e:
        print(f"telegram skipped: {type(e).__name__}", file=sys.stderr)


def _telegram_fault_line(data_dir, s):
    """The last build's failed Telegram call → this build's health line (the Telegram step runs after the banner)."""
    try:
        f = None if s["notify_dry_run"] else _tg_state(data_dir).get("fail")
        if f:
            print(f"telegram skipped: {f.get('err') or 'error'}", file=sys.stderr)
    except Exception:
        pass


def admob_revenue(rows, tz, currency, today, tz_by_account=None):
    """The network report's rows → the update-impact ARPDAU input {tz, currency, till, apps: {AdMob app id: {day:
    [earnings micros, impressions]}}, tz_by_app}: every app's revenue per AdMob day, up to yesterday (today − 1: today
    is still filling). Exact AdMob numbers, nothing sampled. Each account's report is in THAT account's reporting
    timezone (make_client: its own when not configured): tz_by_account {account id: timezone} names it, and every app
    of an account whose timezone is not `tz` is listed in tz_by_app (so its days are never read as `tz` days)."""
    till = (today - timedelta(days=1)).isoformat()
    apps, tz_app = {}, {}
    for r in rows:
        aid, d = r.get("app_id"), str(r.get("report_date") or "")[:10]
        if not aid or not d or d > till:
            continue
        cur = apps.setdefault(aid, {}).setdefault(d, [0, 0])
        cur[0] += int(r.get("estimated_earnings_micros") or 0)
        cur[1] += int(r.get("impressions") or 0)
        t = (tz_by_account or {}).get(r.get("account_id"))
        if t and t != tz:
            tz_app[aid] = t
    return {"tz": tz, "currency": currency, "till": till,
            "apps": {a: dict(sorted(v.items())) for a, v in sorted(apps.items())},
            "tz_by_app": dict(sorted(tz_app.items()))}


CTY_KEEP = 70      # days of the AdMob country report the forecast's "why" split reads (the last 14 vs the 8 weeks before)


def admob_country(rows, till, keep=CTY_KEEP):
    """The country report's rows → {AdMob app id: {day: {country: [earnings micros, impressions]}}} for the newest
    `keep` days up to `till` (in memory only — the 🔮 forecast's revenue split: users × ads per user × country mix ×
    each country's eCPM)."""
    lo = (date.fromisoformat(till) - timedelta(days=keep - 1)).isoformat()
    out = {}
    for r in rows:
        aid, d, cc = r.get("app_id"), str(r.get("report_date") or "")[:10], r.get("country")
        if not aid or not cc or not d or d < lo or d > till:
            continue
        cur = out.setdefault(aid, {}).setdefault(d, {}).setdefault(cc, [0, 0])
        cur[0] += int(r.get("estimated_earnings_micros") or 0)
        cur[1] += int(r.get("impressions") or 0)
    return out


def admob_country_months(rows, till):
    """The country report's rows (every ad source: the mediation report) → every month up to `till`, never trimmed —
    {"m": {AdMob app id: {YYYY-MM: {country: earnings micros}}}, "d": {AdMob app id: {YYYY-MM: day mask}}} (bit i = day
    i + 1 of the month had a row of the app). The 📈 ROI country filter's AdMob side of each country's AdMob ÷ GA4 match
    per activity month (roi_build: × (1 − deduction) there, as the app's own k); "d" tells a month the report covers
    whole from one it does not (its start, a stalled account). In memory only; admob_country (70 days) is unchanged."""
    out, cov = {}, {}
    for r in rows:
        aid, d, cc = r.get("app_id"), str(r.get("report_date") or "")[:10], r.get("country")
        if not aid or not cc or len(d) != 10 or d > till:
            continue
        m = out.setdefault(aid, {}).setdefault(d[:7], {})
        m[cc] = m.get(cc, 0) + int(r.get("estimated_earnings_micros") or 0)
        try:
            bit = 1 << (int(d[8:10]) - 1)
        except ValueError:
            continue
        c = cov.setdefault(aid, {})
        c[d[:7]] = c.get(d[:7], 0) | bit
    return {"m": out, "d": cov}


_MON = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")


def admob_unit_country_months(acm):
    """The ad-unit × country monthly history (adunit_country_monthly: the mediation report — every ad source, as the
    country report — pulled over each account's whole history by its own one-time backfill, so it holds months the
    country report never read: that report's deep backfill ran once, for the accounts of its first run) →
    {"w": {AdMob app id: {YYYY-MM: {country: earnings micros}}} — the months it holds WHOLE for the app id (one of its
    (ad unit, country) cells had a row on every day: the rollup's "days"), "p": {AdMob app id: [YYYY-MM, …]} — the
    months it holds rows of but not whole (a first month, a day with no row, an ad unit switched mid-month: never
    taken whole for the app, roi_build._admob_hist)}. A cell it cannot read (a month key that is no month, a value
    that is no number) is left out, never the rest; rollup cells none of which names an app (its shape changed) raise
    LookupError — said by the caller, never a silent stop. Countries as the rollup keeps them ("All": no country, as
    in the country report). New objects only, nothing of the rollup kept (it is released after the baseline report,
    before the ROI step reads this). Small: apps × months × countries."""
    from .db import ACM_FIELDS
    ei, di = ACM_FIELDS.index("estimated_earnings_micros"), ACM_FIELDS.index("days")
    units, money, most, seen, used = (acm or {}).get("units") or {}, {}, {}, 0, 0
    for uid, by_cc in ((acm or {}).get("data") or {}).items():
        if not isinstance(by_cc, dict):
            continue
        meta = units.get(uid)
        aid = meta[0] if isinstance(meta, (list, tuple)) and meta and isinstance(meta[0], str) and meta[0] else None
        for cc, by_m in by_cc.items():
            if not (isinstance(cc, str) and cc) or not isinstance(by_m, dict):
                continue
            for M, arr in by_m.items():
                seen += 1
                if aid is None or not (isinstance(M, str) and _MON.fullmatch(M)):
                    continue
                try:
                    e, n = int(arr[ei] or 0), int(arr[di] or 0)
                except (TypeError, ValueError, IndexError, KeyError, OverflowError):
                    continue
                used += 1
                by = money.setdefault(aid, {}).setdefault(M, {})
                by[cc] = by.get(cc, 0) + e
                mx = most.setdefault(aid, {})
                mx[M] = max(mx.get(M, 0), n)
    if seen and not used:
        raise LookupError("no rollup cell names an app and a month")
    w, p = {}, {}
    for aid, by_m in money.items():
        for M, by in by_m.items():
            if most[aid][M] >= calendar.monthrange(int(M[:4]), int(M[5:]))[1]:
                w.setdefault(aid, {})[M] = by
            else:
                p.setdefault(aid, []).append(M)
    return {"w": w, "p": {aid: sorted(ms) for aid, ms in p.items()}}


def attach_country_history(cm, hist, till):
    """admob_country_months' {"m", "d"} + the ad-unit × country history (admob_unit_country_months), in place: "h" =
    {AdMob app id: {YYYY-MM: {country: micros}}} its whole months, "hp" = {AdMob app id: [YYYY-MM, …]} the months it
    holds rows of but not whole — finished months only (before the report's last day's month: the current month
    is always the report's), and a month the app id's own country report holds whole is left out of "h" (the ROI
    build reads the report there, every id's whole report makes the app's whole). "m" / "d" are never touched: the ROI
    build (roi_build._admob_hist) decides per APP which months the history stands in for, on the report's own day
    masks — so a month taken from the history never makes a neighbour of it look whole. `hist` is consumed: its
    month dicts move into "h" (no copy) and it is emptied, so the months left out are freed before the ROI step.
    → months put in "h"."""
    from .roi_build import _admob_whole
    lim, d = str(till or "")[:7], cm.get("d") or {}
    h, hp, n = {}, {}, 0
    if lim:
        for aid, by_m in ((hist or {}).get("w") or {}).items():
            mask = d.get(aid) or {}
            for M, ccs in by_m.items():
                if M < lim and ccs and not (mask.get(M) and _admob_whole(mask, M)):
                    h.setdefault(aid, {})[M] = ccs
                    n += 1
        for aid, ms in ((hist or {}).get("p") or {}).items():
            ms = [M for M in ms if M < lim]
            if ms:
                hp[aid] = ms
    if isinstance(hist, dict):
        hist.clear()
    cm["h"], cm["hp"] = h, hp
    return n


@_sc.timed("account_tzs")
def account_tzs(accounts, s, report_tz, mode, has_creds):
    """{account id: its reporting timezone} — the timezone each account's AdMob report rows are in: the configured
    reporting_tz, else (live) the account's own (account_meta, one small read each), else report_tz (as the rest of the
    dashboard assumes). Never raises."""
    out = {}
    for a in accounts or []:
        tz = a.get("reporting_tz") or ""
        if not tz and mode == "live" and has_creds and a.get("refresh_token"):
            try:
                from .fetch.admob_client import AdMobClient
                tz = (AdMobClient(a["account_id"], s["google_client_id"], s["google_client_secret"],
                                  a.get("refresh_token")).account_meta().get("reporting_tz") or "")
            except Exception as e:
                print(f"account timezone for revenue skipped: {type(e).__name__}", file=sys.stderr)
        out[a.get("account_id")] = tz or report_tz
    return out


def _uninstall_step(dashboard, data_dir, out_dir, s, revenue=None, now=None):
    """GA4 Uninstall tab (admob_iq.uninstall_build) → the site file names it wrote. OPTIONAL: on ANY failure
    the dashboard is left exactly as the AdMob build made it, and the log gets the error TYPE only (GA4
    error texts can carry property / stream ids, and this log is public). revenue = admob_revenue (the update-impact
    card's ARPDAU). now: the build's clock (None: the real one — tests and the fixture pin it)."""
    if s.get("partner_build") and s.get("ga4_owner_unread") == "1":   # D31: the Worker left the owner's GA4 out (another
        print("ga4 owner apps skipped: OtherAppsUnread", file=sys.stderr)   # company's apps not known this run): a line
    try:
        from .uninstall_build import run_uninstall
        files = run_uninstall(dashboard, data_dir, out_dir, s, now=now, revenue=revenue) or []
    except Exception as e:
        dashboard.pop("uninstall", None)
        dashboard.pop("active", None)              # (an Active alert must never stay due without its summary)
        dashboard.pop("value", None)               # (nor an Install value one)
        print(f"ga4 uninstall skipped: {type(e).__name__}", file=sys.stderr)
        return []
    if dashboard.get("active"):                    # the Active users tab's ONE public line — counts only
        try:
            from .active_build import log_line
            print(log_line(dashboard["active"]), file=sys.stderr)
        except Exception as e:
            print(f"ga4 active log skipped: {type(e).__name__}", file=sys.stderr)
    if dashboard.get("value"):                     # the Install value tab's ONE public line — counts only
        try:
            from .value_build import log_line as value_log_line
            print(value_log_line(dashboard["value"]), file=sys.stderr)
        except Exception as e:
            print(f"ga4 value log skipped: {type(e).__name__}", file=sys.stderr)
    return files


def _impact_any_tail(out_dir):
    """📦 Compare any date (impact_any_build, run inside the Uninstall step): its ONE public line — counts only, when it
    ran — and its _headers pattern while any of its files is on the site (never served from a stale cache)."""
    try:
        from .impact_any_build import FILE_RE, INDEX, pop_line
        line = pop_line()
        if line:
            print(line, file=sys.stderr)
        names = os.listdir(out_dir) if os.path.isdir(out_dir) else []
        return ["/impact_any_*"] if any(FILE_RE.match(n) or n == INDEX for n in names) else []
    except Exception as e:
        print(f"impact any log skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("uninstall_studio")
def _studio_step(dashboard, data_dir, out_dir, s):
    """🧭 Uninstall Studio (admob_iq.uninstall_studio_build): the Uninstall tab's All-apps view — ONE lazy file from the
    files the Uninstall step wrote this build, its pointer dashboard["uninstall"]["studio"] and ONE counts-only line →
    its _headers paths. OPTIONAL (UNINSTALL_STUDIO, default on) and failure-isolated: switched off (its file removed,
    nothing printed) or failing (the error TYPE only), every other output is exactly as without it."""
    try:
        from . import uninstall_studio_build as usb
        if not usb.enabled(s):
            usb.off(out_dir)
            return []
        files = usb.run(dashboard, out_dir, os.path.join(os.path.dirname(data_dir) or ".", "config"), s)
        line = usb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return ["/" + f for f in files]
    except Exception as e:
        try:
            dashboard["uninstall"].pop("studio", None)
        except Exception:
            pass
        print(f"uninstall studio skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("value_studio")
def _value_studio_step(dashboard, data_dir, out_dir, s):
    """💸 Install value Studio (admob_iq.value_studio_build): the Install value tab's All-apps view — ONE lazy file from
    the files the value step wrote this build, its pointer dashboard["value"]["studio"] and ONE counts-only line → its
    _headers paths. OPTIONAL (VALUE_STUDIO, default on) and failure-isolated: switched off (its file removed, nothing
    printed) or failing (the error TYPE only), every other output is exactly as without it."""
    try:
        from . import value_studio_build as vsb
        if not vsb.enabled(s):
            vsb.off(out_dir)
            return []
        files = vsb.run(dashboard, out_dir, os.path.join(os.path.dirname(data_dir) or ".", "config"), s)
        line = vsb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return ["/" + f for f in files]
    except Exception as e:
        try:
            dashboard["value"].pop("studio", None)
        except Exception:
            pass
        print(f"value studio skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("active_studio")
def _active_studio_step(dashboard, data_dir, out_dir, s):
    """🧭 Active users Studio (admob_iq.active_studio_build): the Active users tab's All-apps view — ONE lazy file from
    the files the Uninstall step (Active users inside it) wrote this build, its pointer dashboard["active"]["studio"] and
    ONE counts-only line → its _headers paths. OPTIONAL (ACTIVE_STUDIO, default on) and failure-isolated: switched off
    (its file removed, nothing printed) or failing (the error TYPE only), every other output is exactly as without it."""
    try:
        from . import active_studio_build as asb
        if not asb.enabled(s):
            asb.off(out_dir)
            return []
        files = asb.run(dashboard, out_dir, os.path.join(os.path.dirname(data_dir) or ".", "config"), s)
        line = asb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return ["/" + f for f in files]
    except Exception as e:
        try:
            dashboard["active"].pop("studio", None)
        except Exception:
            pass
        print(f"active studio skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("audience_tab")
def _audience_step(dashboard, data_dir, out_dir, s):
    """👥 Audience tab (admob_iq.audience_build): who still has each app, who opens it, who went quiet and for how many
    months — ONE lazy file from what the Uninstall step (Active users inside it) wrote this build + the GA4 Audience
    stores, its pointer dashboard["audience"] and ONE counts-only line → its _headers path (one splat rule). OPTIONAL
    (AUDIENCE_TAB, default on) and failure-isolated: switched off (its file removed, nothing printed) or failing (the
    error TYPE only), every other output is exactly as without it."""
    try:
        from . import audience_build as aub
        if not aub.enabled(s):
            aub.off(out_dir)
            return []
        paths = aub.run(dashboard, data_dir, out_dir, s)
        line = aub.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        try:
            dashboard.pop("audience", None)
        except Exception:
            pass
        print(f"audience skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("firstopen_tab")
def _firstopen_step(dashboard, data_dir, out_dir, s, names=None):
    """🆕 First open tab (admob_iq.firstopen_build): one lazy file from the private funnel stores, its pointer and ONE
    counts-only line → its _headers path (one splat rule). Switched off (FIRSTOPEN_TAB=false) or failing: the file
    removed, nothing else changes."""
    try:
        from . import firstopen_build as fob
        if not fob.enabled(s):
            fob.off(out_dir)
            return []
        paths = fob.run(dashboard, data_dir, out_dir, s, names=names)
        line = fob.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        dashboard.pop("firstopen", None)
        print(f"first open skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("nvr_tab")
def _nvr_step(dashboard, data_dir, out_dir, s):
    """📈 eCPM · first session vs returning (admob_iq.nvr_build, a section of the eCPM tab's app page): its lazy files from
    the private GA4 stores, its pointer and ONE counts-only line → its _headers path (one splat rule). Switched off
    (NVR_TAB=false) or failing: its files removed, nothing else changes."""
    try:
        from . import nvr_build as nvb
        if not nvb.enabled(s):
            nvb.off(out_dir)
            return []
        paths = nvb.run(dashboard, data_dir, out_dir, s)
        line = nvb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        dashboard.pop("nvr", None)
        print(f"nvr skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("scr_tab")
def _screens_step(dashboard, data_dir, out_dir, s):
    """🖼️ Screens tab (admob_iq.screens_build: per app, per Activity — visits, ad impressions, the status word, the cause
    and the developer report): its lazy files from the private GA4 screens store + this dashboard's AdMob ad units
    (placements, apps_catalog, latest_complete, report_tz; data/app_store_ids.json read there), its pointer and ONE
    counts-only line → its _headers path (one splat rule). Switched off (SCREENS_TAB=false) or failing: its files removed,
    nothing else changes."""
    try:
        from . import screens_build as scb
        if not scb.enabled(s):
            scb.off(out_dir)
            return []
        paths = scb.run(dashboard, data_dir, out_dir, s)
        line = scb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        dashboard.pop("scr", None)
        print(f"scr skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("cpi_tab")
def _cpi_step(dashboard, data_dir, out_dir, s):
    """📉 CPI vs eCPM tab (admob_iq.cpi_build: Google Ads CPI vs AdMob eCPM and Google's D0 ROAS, one line per app, the
    alarm engine replayed on every app, campaign and country): its lazy files from this build's ROAS block, AdMob rows
    and Google Ads stores + the GA4 / ROI site files above, its pointer (with the alerts, sent once) and ONE counts-only
    line → its _headers path (one splat rule). Switched off (CPI_TAB=false) or failing: its files removed, nothing else
    changes."""
    try:
        from . import cpi_build as cpb
        if not cpb.enabled(s):
            cpb.off(out_dir)
            return []
        paths = cpb.run(dashboard, data_dir, out_dir, s)
        line = cpb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        dashboard.pop("cpi", None)
        print(f"cpi skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("be_tab")
def _be_step(dashboard, data_dir, out_dir, s):
    """⚖️ Breakeven tab of the CPI vs eCPM screen (admob_iq.be_build: per app × country a breakeven benchmark learned
    from the app's own past install days, every judged install day answered): its lazy files from this build's
    roi_<key> files and country packs (one app at a time) + the private GA4 first-session stores, its daily caches in
    data/be_tab, its pointer and ONE counts-only line → its _headers path (one splat rule). Switched off (BE_TAB=false)
    or failing: its files removed, nothing else changes."""
    try:
        from . import be_build as beb
        if not beb.enabled(s):
            beb.off(out_dir)
            return []
        paths = beb.run(dashboard, data_dir, out_dir, s)
        line = beb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        dashboard.pop("be", None)
        print(f"be skipped: {type(e).__name__}", file=sys.stderr)
        return []


@_sc.timed("check_tab")
def _check_step(dashboard, data_dir, out_dir, s, med=None):
    """🔎 Check now (admob_iq.check_build): one app's whole check and its one line, for every app, from what the steps above
    wrote this build (med = the Mediation page's contents): its lazy files, its ledger in data/check and ONE counts-only line
    → its _headers path (one splat rule). Switched off (CHECK_TAB=false), a partner's build, or failing: its files removed,
    nothing else changes."""
    from . import check_build as cb
    try:
        if not cb.enabled(s):
            cb.off(out_dir)
            return []
        paths = cb.run(dashboard, data_dir, out_dir, s, med=med)
        line = cb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        print(f"check skipped: {type(e).__name__}", file=sys.stderr)
        cb.off(out_dir)                             # (never last build's answers as this one's)
        return []


@_sc.timed("source_tab")
def _source_step(dashboard, data_dir, out_dir, s):
    """💰 Revenue by source (admob_iq.source_build, a section of the Install value tab): its lazy files from the private
    GA4 session-channel stores, its pointer and ONE counts-only line → its _headers path (one splat rule). Switched off
    (SOURCE_TAB=false) or failing: its files removed, nothing else changes."""
    try:
        from . import source_build as sb
        if not sb.enabled(s):
            sb.off(out_dir)
            return []
        paths = sb.run(dashboard, data_dir, out_dir, s)
        line = sb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(paths)
    except Exception as e:
        dashboard.pop("source", None)
        print(f"source skipped: {type(e).__name__}", file=sys.stderr)
        return []


def _version_fetch_step(accounts, repo, today, s, data_dir, mode):
    """🔢 App-version-wise AdMob data (fetch.admob_version): the last 4 report days + a chunk of the history, newest first,
    into the private data/version/. OPTIONAL (VERSION_FETCH, default on) and failure-isolated: a failure keeps the last
    good store and prints its health line; nothing in the build reads the store before _version_files_step."""
    if not s.get("version_fetch", True):
        return
    try:
        from .fetch import admob_version as av
        from .fetch.fetcher import make_client
        av.fetch(accounts, repo, today, s, data_dir, lambda a: make_client(
            a, mode, s["google_client_id"], s["google_client_secret"], s["report_currency"]))
    except Exception as e:
        print(f"version fetch skipped: {type(e).__name__}", file=sys.stderr)


def _version_files_step(dashboard, data_dir, out_dir, s, accounts, hidden, today):
    """🔢 Its page files + dashboard["ver"] (version_build) from the store, hidden apps left out → its _headers path (one
    splat rule while any of its files is on the site). Off (VERSION_FETCH=false): its files removed, no pointer.
    Failure-isolated: the pointer removed, the error TYPE printed."""
    try:
        from . import version_build as vb
        if s.get("version_fetch", True):
            vb.run(dashboard, data_dir, out_dir, today, accounts, hidden)
        else:
            vb.off(out_dir)
            dashboard.pop("ver", None)
        return vb.paths(out_dir)
    except Exception as e:
        dashboard.pop("ver", None)
        print(f"version files skipped: {type(e).__name__}", file=sys.stderr)
        return ["/ver_*"] if os.path.isdir(out_dir) and any(n.startswith("ver_") for n in os.listdir(out_dir)) else []


def _roi_paths(dashboard):
    """📈 ROI (admob_iq.roi_build, written inside the uninstall step): its ONE counts-only line and its _headers path
    (one splat rule) when it wrote its files."""
    try:
        from . import roi_build as rb
        line = rb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return list(rb.HEADER_PATHS) if dashboard.get("roi") else []
    except Exception:
        return []


def _intraday_step(dashboard, data_dir, report_tz, now):
    from . import intraday_build as ib
    ib.step(dashboard, data_dir, report_tz, now)
    line = ib.pop_line()
    if line:
        print(line, file=sys.stderr)


def _review_step(dashboard, data_dir, out_dir, now=None):
    """Daily App Review (admob_iq.review): freezes today's cards once (after REVIEW_READY_IST), publishes every day's
    snapshot to site/review/ and writes site/review/index.json → the _headers patterns it needs. OPTIONAL: off unless
    REVIEW_ENABLED; on ANY failure every other output stays exactly as built and the log gets the error TYPE only."""
    if (os.getenv("REVIEW_ENABLED") or "").strip().lower() not in ("1", "true", "yes", "on"):
        return []
    try:
        from .review import run_review
        return run_review(dashboard, data_dir, out_dir, now=now) or []
    except Exception as e:
        print(f"review skipped: {type(e).__name__}", file=sys.stderr)
        return []


def _review_studio_step(dashboard, data_dir, out_dir, s, ran=True, now=None):
    """🗂 Review Studio (admob_iq.review_studio_build): the Review tab's Studio — ONE lazy file per review day, built
    once from that day's FROZEN cards (+ the site files the review step read) and kept; the open day's and EVERY past
    day's (as built that day, never trimmed) published with their pointers in site/review/index.json, and ONE
    counts-only line → its _headers patterns (the review step's "/review/*" covers it).
    OPTIONAL (REVIEW_STUDIO, default on) and failure-isolated: switched off (its files and pointer removed, nothing
    printed), without this build's review step (ran=False: nothing touched) or failing (the error TYPE only), every
    other output is exactly as without it."""
    try:
        from . import review_studio_build as rsb
        if not rsb.enabled(s):
            rsb.off(out_dir)
            return []
        if not ran:
            return []
        files = rsb.run(dashboard, data_dir, out_dir, s, now=now)
        line = rsb.pop_line()
        if line:
            print(line, file=sys.stderr)
        return files
    except Exception as e:
        print(f"Review Studio skipped: {type(e).__name__}", file=sys.stderr)
        return []


def _uninstall_with_revenue(dashboard, repo, data_dir, out_dir, s, report_tz, today, tz_by_account=None,
                            acm_cm=None):
    """The uninstall step with the exact AdMob revenue per app per day (the update-impact card's ARPDAU) from the
    network report already in `repo` — no extra report call (tz_by_account: account_tzs; acm_cm: the ad-unit × country
    history's whole months, admob_unit_country_months — made at baseline_report, where the rollup is loaded anyway).
    A revenue failure only costs that one row."""
    # every reader below takes the history's own rows, never the app-name wrapper's (_DisambiguatedRepo copies each
    # row of a renamed app on every fetch, and adcfg.Source would hold those copies through the whole ROI step): none
    # of them reads "app_name" or changes a row, so their numbers are the same either way
    # (tests/test_build_static_memory.py)
    raw = repo._r if isinstance(repo, _DisambiguatedRepo) else repo
    with _sc.stage("ga4_revenue_prep"):                 # the AdMob revenue inputs (no report call)
        try:
            revenue = admob_revenue(raw.fetch_network(), report_tz, s["report_currency"], today, tz_by_account)
        except Exception as e:
            revenue = None
            print(f"ga4 uninstall revenue skipped: {type(e).__name__}", file=sys.stderr)
        if revenue is not None and s.get("ga4_active", True):
            try:                                       # every mediation source (Active users' other-network share; the
                                                       # Install value tab's money truth — with Active off it falls back
                                                       # to the network report and says so: scale.src "network")
                every = mediation_revenue(raw.fetch_mediation(), revenue["till"])
                if every:
                    revenue["all_apps"] = every
            except Exception as e:
                print(f"ga4 active mediation skipped: {type(e).__name__}", file=sys.stderr)
        if revenue is not None:
            try:                                       # the 🔮 forecast's "why" split (country mix × country eCPM)
                revenue["country"] = admob_country(raw.fetch_country(), revenue["till"])
            except Exception as e:
                print(f"ga4 forecast country skipped: {type(e).__name__}", file=sys.stderr)
            try:                                       # 📈 ROI's country filter: every month (each country's AdMob ÷ GA4)
                revenue["country_m"] = admob_country_months(raw.fetch_country(), revenue["till"])
            except Exception as e:
                print(f"roi country months skipped: {type(e).__name__}", file=sys.stderr)
            if acm_cm and revenue.get("country_m") is not None:
                try:                                   # … + the ad-unit × country history's months (the same money:
                    attach_country_history(revenue["country_m"], acm_cm, revenue["till"])  # the ROI build takes
                except Exception as e:                 # them where the country report is not whole)
                    print(f"roi country history skipped: {type(e).__name__}", file=sys.stderr)
            try:                                       # 📅 the forecast's eCPM calendar: each past season's week / event
                from .engine import fc_calendar        # effects, like for like per ad unit (the unit report already read)
                till = date.fromisoformat(str(revenue["till"])[:10])
                revenue["cal"] = fc_calendar.seasons(getattr(raw, "fetch_mediation_unit", list)(), till)
                revenue["cal"]["hol"] = fc_calendar.holidays(raw.fetch_country(), till)   # (measured, page only)
                revenue["cal"]["wk"] = fc_calendar.trigger_days(getattr(raw, "fetch_mediation_unit", list)(),
                                                                (till - timedelta(days=140)).isoformat(), till.isoformat())
            except Exception as e:
                print(f"forecast calendar skipped: {type(e).__name__}", file=sys.stderr)
            try:                                       # ⚙️ the ad setting changes: the unit + country reports already
                from .engine import adcfg              # read (indexed once, never copied; per app inside the ROI step)
                revenue["adsrc"] = adcfg.Source(getattr(raw, "fetch_mediation_unit", list)(), raw.fetch_country(),
                                                revenue["till"])
            except Exception as e:
                print(f"ad settings skipped: {type(e).__name__}", file=sys.stderr)
    if isinstance(acm_cm, dict):
        acm_cm.clear()                                 # (moved into country_m, or not used: freed before the ROI step)
    return _uninstall_step(dashboard, data_dir, out_dir, s, revenue=revenue)


def mediation_revenue(rows, till):
    """The mediation report's rows (every ad source, AdMob Network included) → {AdMob app id: {day: [earnings micros,
    impressions]}} up to `till` — what the app earned from ALL networks (the Active users tab shows the share the
    network report misses). No extra report call."""
    apps = {}
    for r in rows or []:
        aid, d = r.get("app_id"), str(r.get("report_date") or "")[:10]
        if not aid or not d or d > till:
            continue
        cur = apps.setdefault(aid, {}).setdefault(d, [0, 0])
        cur[0] += int(r.get("estimated_earnings_micros") or 0)
        cur[1] += int(r.get("impressions") or 0)
    return {a: dict(sorted(v.items())) for a, v in sorted(apps.items())}


def headers_text(uni_files, dashboard, extra=()):
    """The site's _headers (Cloudflare): noindex everywhere, no referrer, and every data file — the GA4 tabs' lazy
    per-app files included — never served from a stale cache. extra: more no-store patterns (the Review tab's
    "/review/*"), placed just before the /index.html rule."""
    return ("/*\n  X-Robots-Tag: noindex, nofollow, noarchive, nosnippet\n"
            "  Referrer-Policy: no-referrer\n"            # never leak the URL to sites you click through to
            # never framed by another site: the Review tab's buttons (reviewed / undo / admin decisions) must not be
            # clickable under a clickjacking overlay while the viewer's Access session is live
            "  X-Frame-Options: DENY\n"
            "  Content-Security-Policy: frame-ancestors 'none'\n\n"
            "/dashboard.json.gz\n  Cache-Control: no-store\n\n"
            "/dashboard_*\n  Cache-Control: no-store\n\n"
            "/sec/*\n  Cache-Control: no-store\n\n"
            "/baseline.json\n  Cache-Control: no-store\n\n"
            "/baseline_geo.json.gz\n  Cache-Control: no-store\n\n"
            "/adunit_country_daily.json.gz\n  Cache-Control: no-store\n\n"
            "/cty_*\n  Cache-Control: no-store\n\n"
            "/baseline_daily.json.gz\n  Cache-Control: no-store\n\n"
            "/baseline_daily_old.json.gz\n  Cache-Control: no-store\n\n"
            "/selected_apps.json\n  Cache-Control: no-store\n\n"
            "/account_names.json\n  Cache-Control: no-store\n\n"
            "/app_names.json\n  Cache-Control: no-store\n\n"
            "/uninstall.json.gz\n  Cache-Control: no-store\n\n"
            + "".join(f"{p}\n  Cache-Control: no-store\n\n" for p in _nostore_rules(
                [n for n in uni_files if n != "uninstall.json.gz"] + _active_files(dashboard) + _value_files(dashboard)))
            + "".join(f"{p}\n  Cache-Control: no-store\n\n" for p in extra)
            + "/index.html\n  Cache-Control: no-cache\n")


# Cloudflare reads at most 100 rules from _headers and REJECTS the whole deploy past that — one rule per app per
# GA4 tab (3 tabs × every app) crossed it on 2 Oct and stopped every deploy. So the per-app lazy files share ONE
# splat rule per tab ("/active_*" …): same no-store, a fixed rule count however many apps there are.
# deploy_guard (run on the finished site, end of build()) is the general net for any other feature that adds a rule per file.
_PER_APP_RULES = (("uninstall_c_", "/uninstall_c_*"), ("active_", "/active_*"), ("value_", "/value_*"))


def _nostore_rules(names):
    """Site file names → their no-store rules, in order, each once: a per-app lazy file ("<prefix><12-hex key>.json.gz")
    becomes its tab's splat rule; any other file keeps its own exact rule."""
    out = []
    for n in names:
        rule = "/" + n
        for pre, pat in _PER_APP_RULES:
            if re.fullmatch(re.escape(pre) + r"[0-9a-f]{12}\.json\.gz", n):
                rule = pat
                break
        if rule not in out:
            out.append(rule)
    return out


def _active_files(dashboard):
    """The Active users tab's lazy files — per app, then the All-apps daily series (for _headers: never served from a
    stale cache)."""
    act = dashboard.get("active") or {}
    port = act.get("portfolio")
    return ([r["file"] for r in act.get("apps", []) if r.get("file")]
            + ([port["file"]] if isinstance(port, dict) and port.get("file") else []))


def _value_files(dashboard):
    """The Install value tab's lazy per-app files (for _headers: never served from a stale cache)."""
    return [r["file"] for r in (dashboard.get("value") or {}).get("apps", []) if r.get("file")]


def _uninstall_mark_sent(dashboard, data_dir, s, results=None):
    """After send_alerts: record which uninstall / Active users alerts went out (`results` = send_alerts' — only those
    whose channel took them), so each one is sent ONCE and a failed send is tried again next run. The two are marked
    independently: one failing never keeps the other's alerts due."""
    if dashboard.get("uninstall"):
        try:
            from .uninstall_build import mark_notified
            ids = None if results is None else uninstall_delivered(results, s)
            mark_notified(data_dir, dashboard["uninstall"], dry=s["notify_dry_run"], ids=ids)
        except Exception as e:
            print(f"ga4 uninstall notify-mark skipped: {type(e).__name__}", file=sys.stderr)
    if dashboard.get("active"):
        try:
            from .active_build import mark_notified_active
            ids = None if results is None else uninstall_delivered(results, s)
            mark_notified_active(data_dir, dashboard["active"], dry=s["notify_dry_run"], ids=ids)
        except Exception as e:
            print(f"ga4 active notify-mark skipped: {type(e).__name__}", file=sys.stderr)
    if dashboard.get("value"):
        try:
            from .value_build import mark_notified_value
            ids = None if results is None else uninstall_delivered(results, s)
            mark_notified_value(data_dir, dashboard["value"], dry=s["notify_dry_run"], ids=ids)
        except Exception as e:
            print(f"ga4 value notify-mark skipped: {type(e).__name__}", file=sys.stderr)
    if dashboard.get("cpi"):
        try:
            from .cpi_build import mark_notified_cpi
            ids = None if results is None else uninstall_delivered(results, s)
            mark_notified_cpi(data_dir, dashboard["cpi"], dry=s["notify_dry_run"], ids=ids)
        except Exception as e:
            print(f"cpi notify-mark skipped: {type(e).__name__}", file=sys.stderr)


class _AppFilteredRepo:
    """Read-only wrapper that hides every row/unit whose app_id was UNSELECTED by the user, so the
    built dashboard + baseline exclude those apps EVERYWHERE (KPIs, placements, movers, countries,
    deductions, recommendations, health…) — consistently, from one choke point. Stored data is
    untouched (flush() uses the real repo), and the apps catalog/picker still lists every app. Any
    method not overridden passes straight through to the wrapped repo."""

    def __init__(self, repo, hidden_ids):
        self._r = repo
        self._h = set(hidden_ids or ())

    def __getattr__(self, name):
        return getattr(self._r, name)

    def _flat(self, rows):
        return [r for r in rows if r.get("app_id") not in self._h]

    def fetch_network(self):
        return self._flat(self._r.fetch_network())

    def fetch_mediation(self):
        return self._flat(self._r.fetch_mediation())

    def fetch_mediation_unit(self):
        return self._flat(getattr(self._r, "fetch_mediation_unit", list)())

    def fetch_country(self):
        return self._flat(self._r.fetch_country())

    def fetch_placement_country(self):
        return self._flat(self._r.fetch_placement_country())

    def fetch_snapshots(self):
        return self._flat(self._r.fetch_snapshots())

    def _nested(self, nested):
        # ad-unit×country structures are keyed by ad_unit_id; units[uid][0] is the app_id.
        if not isinstance(nested, dict) or "units" not in nested:
            return nested
        units = nested.get("units", {})
        keep = {u for u, m in units.items() if (m or [None])[0] not in self._h}
        return {**nested,
                "units": {u: m for u, m in units.items() if u in keep},
                "data": {u: d for u, d in (nested.get("data") or {}).items() if u in keep}}

    def fetch_adunit_country_monthly(self):
        return self._nested(self._r.fetch_adunit_country_monthly())

    def fetch_adunit_country_daily(self):
        return self._nested(self._r.fetch_adunit_country_daily())


class _DisambiguatedRepo:
    """Read-only wrapper that decides the app NAME every view shows.

    Two jobs, in this order:
      1. the user's OWN name for an app (config/app_names.json, typed via the pencil next to the
         app title on the dashboard) replaces whatever AdMob reports;
      2. AdMob then still allows two different apps to carry the SAME display name, so an alert, a
         mover or a deduction row is impossible to trace back to the right app. Where a name is
         still shared by more than one app_id we append the owning account ("<name> · pub-1234…").

    Done here, at one choke point, so EVERY view (KPIs, alerts, movers, mediation, deductions,
    baseline, ROAS, apps catalog) shows the same name — and, unlike renaming the app inside AdMob,
    it also fixes ALL historical rows instead of splitting an app's history in two. Names that are
    already unique and uncustomised are left exactly as they are.
    """

    SEP = " · "

    def __init__(self, repo, account_names=None, app_names=None):
        self._r = repo
        self._names = account_names or {}                # pub-id -> friendly account name
        self._custom = app_names or {}                   # app_id -> the name the user typed
        self._map = {}                                   # app_id -> final display name
        self._orig = {}                                  # AdMob's own name -> {final names}
        try:
            rows = repo.fetch_network()
            self._map = self._build_map(rows, self._names, self._custom)
            for r in rows:                               # so config written against AdMob's name
                aid, nm = r.get("app_id"), r.get("app_name")   # can follow the rename — see
                if aid and nm:                                 # rename_candidates. EVERY app that
                    self._orig.setdefault(nm, set()).add(self._map.get(aid) or nm)   # shared that
                                                               # name is a candidate, renamed or not
            if self._map:
                n_c = sum(1 for a in self._map if a in self._custom)
                print("app names: %d renamed (%d custom, %d duplicate-name tags)"
                      % (len(self._map), n_c, len(self._map) - n_c), file=sys.stderr)
        except Exception as e:
            print(f"app-name disambiguation skipped: {e}", file=sys.stderr)

    def rename_candidates(self, name):
        """Final display name(s) for the app AdMob calls `name` — [name] if nothing renamed it.
        Config keyed by the raw AdMob name (the ROAS store-id aliases) resolves through this, so a
        rename can't silently drop that app's spend into 'unmatched'."""
        return sorted(self._orig.get(name) or [name])

    @staticmethod
    def _account_of(app_id, account_id):
        acc = str(account_id or "")
        if not acc:                                      # fall back to the pub- prefix of the app id
            m = re.match(r"ca-app-(pub-\d+)~", str(app_id or ""))
            acc = m.group(1) if m else ""
        return acc

    @classmethod
    def _build_map(cls, rows, names=None, custom=None):
        names, custom = names or {}, custom or {}
        by_name, seen = {}, set()                        # effective name -> {app_id: account_id}
        for r in rows:
            aid, nm = r.get("app_id"), r.get("app_name")
            if aid and nm:
                seen.add(aid)
                eff = custom.get(aid) or nm              # the user's own name wins over AdMob's
                by_name.setdefault(eff, {}).setdefault(aid, cls._account_of(aid, r.get("account_id")))
        # every custom name applies, clash or not; ids no longer in the data are simply ignored
        out = {aid: nm for aid, nm in custom.items() if aid in seen and nm}
        for nm, apps in by_name.items():
            if len(apps) < 2:
                continue                                 # already unique — leave it alone
            # prefer the human account name from config/account_names.json; fall back to the pub id
            short = {aid: (names.get(acc) or (acc[:8] + "…" if len(acc) > 9 else acc))
                     for aid, acc in apps.items()}
            if len(set(short.values())) < len(apps):     # shortened accounts clash — use them in full
                short = dict(apps)
            if len(set(short.values())) < len(apps):     # same name AND same account — use the app id
                short = {aid: str(aid).split("~")[-1][-6:] for aid in apps}
            for aid, tag in short.items():
                if tag:
                    out[aid] = nm + cls.SEP + tag
        return out

    def __getattr__(self, name):
        return getattr(self._r, name)

    def _rows(self, rows):
        if not self._map:
            return rows
        return [({**r, "app_name": self._map[r["app_id"]]}
                 if r.get("app_id") in self._map and r.get("app_name") else r) for r in rows]

    def fetch_network(self):
        return self._rows(self._r.fetch_network())

    def fetch_mediation(self):
        return self._rows(self._r.fetch_mediation())

    def fetch_mediation_unit(self):
        return self._rows(getattr(self._r, "fetch_mediation_unit", list)())

    def fetch_country(self):
        return self._rows(self._r.fetch_country())

    def fetch_placement_country(self):
        return self._rows(self._r.fetch_placement_country())

    def fetch_snapshots(self):
        return self._rows(self._r.fetch_snapshots())

    def _nested(self, nested):
        # units[uid] = [app_id, unit_name, app_name, currency]
        if not self._map or not isinstance(nested, dict) or "units" not in nested:
            return nested
        units = {}
        for u, meta in (nested.get("units") or {}).items():
            nn = self._map.get((meta or [None])[0])
            if nn and isinstance(meta, (list, tuple)) and len(meta) > 2:
                meta = list(meta)
                meta[2] = nn
            units[u] = meta
        return {**nested, "units": units}

    def fetch_adunit_country_monthly(self):
        return self._nested(self._r.fetch_adunit_country_monthly())

    def fetch_adunit_country_daily(self):
        return self._nested(self._r.fetch_adunit_country_daily())


def _account_names(data_dir):
    """Friendly labels for AdMob accounts, from config/account_names.json — e.g.
    {"pub-1234567890123456": "Main Studio"}. Used to tag apps whose display name is shared by more
    than one app, so the tag reads "Gallery · Main Studio" instead of "Gallery · pub-1234…".
    Optional: any account missing here just falls back to its shortened publisher id."""
    path = os.path.join(os.path.dirname(data_dir) or ".", "config", "account_names.json")
    try:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                raw = json.load(f) or {}
            out = {str(k).strip(): str(v).strip() for k, v in raw.items() if str(v or "").strip()}
            if out:
                print("account names: %d label(s) loaded" % len(out), file=sys.stderr)
            return out
    except Exception as e:
        print(f"account names skipped: {e}", file=sys.stderr)
    return {}


def _app_names(data_dir):
    """The user's OWN names for apps, from config/app_names.json — {app_id: "Gallery (Main)"}.
    Written by the pencil next to the app title on the dashboard's App Report screen.

    Keyed by app_id, never by name, so the name can be edited again later and so every historical
    row follows it. Applied BEFORE duplicate-name tagging, so a renamed app only keeps a "· account"
    tag if the NEW name still collides with another app."""
    path = os.path.join(os.path.dirname(data_dir) or ".", "config", "app_names.json")
    try:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                raw = json.load(f) or {}
            out = {str(k).strip(): str(v).strip()[:80] for k, v in raw.items()
                   if str(k or "").strip() and str(v or "").strip()}
            if out:
                print("custom app names: %d loaded" % len(out), file=sys.stderr)
            return out
    except Exception as e:
        print(f"custom app names skipped: {e}", file=sys.stderr)
    return {}


def _new_apps():
    """D17b: the partner job's 🆕 apps (env PARTNER_NEW_APPS, from its manifest: found after their account's first
    listing, not ticked yet) → {app_id: {"account_id", "name"}}: kept off every built view, listed unticked in the
    picker. Not set (the root build) → {}."""
    raw = os.environ.get("PARTNER_NEW_APPS")
    if not raw:
        return {}
    try:
        return {a["app_id"]: {"account_id": a["account_id"], "name": str(a.get("name") or a["app_id"])[:80]}
                for a in json.loads(raw) if isinstance(a.get("app_id"), str) and isinstance(a.get("account_id"), str)}
    except Exception as e:
        print(f"new apps skipped: {type(e).__name__}", file=sys.stderr)
        return {}


def _hidden_app_ids(repo, data_dir, new=()):
    """The set of app_ids to EXCLUDE from every built view. An UNSELECTED app in a decided account,
    OR any app of a brand-NEW account (not in config/known_accounts.json) — the latter defaults to
    hidden so a freshly-added account can't auto-bloat the build; the user opts its apps in — OR a
    🆕 app (`new`, D17b) until it is ticked. Empty when nothing is configured (no selection, no
    known-accounts file, no 🆕 app)."""
    new = set(new)
    try:
        from .engine.app_select import load_selection, app_visible, load_known_accounts
        cfg = os.path.join(os.path.dirname(data_dir) or ".", "config")
        sel = load_selection(os.path.join(cfg, "selected_apps.json"))
        known = load_known_accounts(os.path.join(cfg, "known_accounts.json"))
        if not (sel.get("accounts") or {}) and known is None:
            return new
        return new | {r["app_id"] for r in repo.fetch_network()
                      if r.get("app_id") and not app_visible(sel, r.get("account_id"), r.get("app_id"), known)}
    except Exception as e:
        print(f"hidden-app filter skipped: {e}", file=sys.stderr)
        return new


def _backfill_missing_accounts_ac(accounts, repo, today, *, mode, client_id, client_secret,
                                  currency, max_lookback=1300, data_dir="data"):
    """One-time, PER APP: every VISIBLE app that has NO monthly (acm) baseline yet gets its full
    ad-unit×country history pulled and rolled up, so it appears in the Baseline. Detection is at the
    APP level (not the account), so NOTHING is missed — a freshly-added account, a brand-new app in
    an account that's already partly covered, or an app the user just un-hid are ALL caught. An app
    already in acm is skipped, so covered history is never re-pulled (idempotent, minimal AdMob load).

    'Visible' = a DECIDED account's selected app_ids (hidden apps are never fetched nor stored); an
    UNDECIDED account (no pick yet) contributes every app it has — a brand-new undecided account is
    pulled whole in one pass (so even an app with no recent traffic is captured), and a new app that
    later appears in an already-covered undecided account is caught from the network report. A DECIDED
    account with zero apps selected is skipped. Never crashes the build (best-effort)."""
    import re
    from collections import defaultdict
    from datetime import timedelta
    from .fetch.fetcher import make_client, build_ac_row
    from .fetch.admob_client import _app_filter
    from .engine.app_select import load_selection, selected_ids
    from .engine.rollup import RollupAccumulator
    try:
        acm = repo.fetch_adunit_country_monthly()
    except Exception:
        return 0

    def _acct(app_id):
        m = re.search(r"ca-app-pub-(\d+)", str(app_id) or "")
        return "pub-" + m.group(1) if m else None

    have_apps = {(m or [None])[0] for m in (acm.get("units") or {}).values()}
    have_apps.discard(None)                        # app_ids that ALREADY have baseline history
    have_accts = {_acct(x) for x in have_apps}     # accounts with ANY baseline so far
    have_accts.discard(None)

    # Each account's real apps, from THIS run's network pull — lets us enumerate an undecided
    # account's visible apps (a decided account uses its explicit pick instead).
    apps_by_acct = defaultdict(set)
    try:
        for r in repo.fetch_network():
            if r.get("account_id") and r.get("app_id"):
                apps_by_acct[r["account_id"]].add(r["app_id"])
    except Exception:
        pass

    sel = load_selection(os.path.join(os.path.dirname(data_dir) or ".", "config", "selected_apps.json"))

    # Split the work: whole-account pulls (brand-new undecided accounts) and per-app scoped pulls
    # (decided accounts' picked apps + new apps in already-covered accounts).
    todo_full, todo_apps = [], []                  # [account], [(account, [missing_app_ids])]
    for a in accounts:
        aid = a.get("account_id")
        if not aid:
            continue
        keep = selected_ids(sel, aid)              # None = undecided, set() = decided-but-none
        if keep is None:
            if aid not in have_accts:
                todo_full.append(a)                # new undecided account → pull every app in one pass
            else:
                want = sorted(apps_by_acct.get(aid, set()) - have_apps)   # only newly-appeared apps
                if want:
                    todo_apps.append((a, want))
        elif not keep:
            print(f"baseline backfill: {aid} has 0 apps selected → skipping", file=sys.stderr)
            continue
        else:
            want = sorted(app for app in keep if app not in have_apps)    # selected apps missing baseline
            if want:
                todo_apps.append((a, want))
    if not todo_full and not todo_apps:
        return 0

    acc = RollupAccumulator(today)

    def _pull(client, cs0, flt):
        cs = cs0
        while cs <= today:
            ce = min(cs + timedelta(days=29), today)
            for raw in client.adunit_country_report(cs, ce, dim_filters=flt):
                acc.add(build_ac_row(raw))
            cs = ce + timedelta(days=1)

    for a in todo_full:                            # whole brand-new undecided account (all apps)
        aid = a["account_id"]
        try:
            client = make_client(a, mode, client_id, client_secret, currency)
            ds = client.data_start(today, max_lookback=max_lookback)
            cs0 = ds or (today - timedelta(days=max_lookback))
            print(f"NEW-account baseline backfill: {aid} from {cs0} — all apps", file=sys.stderr)
            _pull(client, cs0, None)
        except Exception as e:
            print(f"new-account backfill failed for {aid}: {e}", file=sys.stderr)

    for a, want in todo_apps:                       # specific apps missing baseline (scoped per app)
        aid = a["account_id"]
        try:
            client = make_client(a, mode, client_id, client_secret, currency)
            print(f"NEW-app baseline backfill: {aid} — {len(want)} app(s) missing baseline", file=sys.stderr)
            for app_id in want:
                flt = [_app_filter(app_id)]
                ds = client.data_start(today, max_lookback=max_lookback, dim_filters=flt)
                if ds is None:                      # app has never earned yet → nothing to roll up
                    print(f"  {app_id}: no data yet → skip", file=sys.stderr)
                    continue
                print(f"  {app_id} from {ds}", file=sys.stderr)
                _pull(client, ds, flt)
        except Exception as e:
            print(f"new-app backfill failed for {aid}: {e}", file=sys.stderr)

    rollups, _ = acc.finish(window_start=None)     # full history → every COMPLETE month rolls up
    if rollups:
        repo.merge_adunit_country_monthly(rollups)
    return len(rollups)


def _backfill_network_selected_apps(accounts, repo, today, *, mode, client_id, client_secret,
                                    currency, max_lookback, data_dir):
    """One-time-per-APP deep NETWORK (revenue) history pull for the user's SELECTED (ticked) apps, so
    every ticked app's ALL-TIME revenue is complete — not just run_once's recent rolling window (which
    is why a newly-added account's apps showed only ~recent revenue vs AdMob's all-time total).

    Detection is at the APP level and IDEMPOTENT: an app whose full history was already pulled is listed
    in data/network_bf_apps.json and skipped, so covered apps are never re-pulled AND ticking a NEW app
    later auto-pulls its full history on the very next build. Scope mirrors the ad-unit×country backfill:
    a DECIDED account contributes only its ticked app_ids (un-ticked apps are never fetched); an UNDECIDED
    account (no pick yet) contributes every app it currently has. Probe finds each app's real start, so an
    app up to `max_lookback` days old is fully captured with no fixed day-count. Best-effort; never crashes."""
    import json as _json
    from datetime import timedelta
    from collections import defaultdict
    from .fetch.fetcher import make_client, build_network_row, build_mediation_row, pull_mediation_unit
    from .fetch.admob_client import _app_filter
    from .engine.app_select import load_selection, selected_ids

    # v2 tracker: the v1 pull backfilled only the network report; the revenue source of truth is
    # mediation, so bump the filename to force a one-time re-pull that also fetches mediation. A
    # fresh (absent) v2 name means no other build re-creates it mid-flight → no marker-delete race.
    done_path = os.path.join(data_dir, "network_bf_apps_v2.json")
    try:
        done = set(_json.load(open(done_path)))
    except Exception:
        done = set()

    apps_by_acct = defaultdict(set)            # apps currently present in the network data, per account
    try:
        for r in repo.fetch_network():
            if r.get("account_id") and r.get("app_id"):
                apps_by_acct[r["account_id"]].add(r["app_id"])
    except Exception:
        pass

    sel = load_selection(os.path.join(os.path.dirname(data_dir) or ".", "config", "selected_apps.json"))

    todo = []                                   # (account, app_id) still needing a deep revenue pull
    for a in accounts:
        aid = a.get("account_id")
        if not aid:
            continue
        keep = selected_ids(sel, aid)           # None = undecided, set() = decided-but-none, set = picks
        if keep is None:
            apps = apps_by_acct.get(aid, set())         # undecided → every app it has
        elif not keep:
            continue                                    # decided with zero picks → fetch nothing
        else:
            apps = keep                                 # decided → only the ticked apps
        for app_id in sorted(apps):
            if app_id not in done:
                todo.append((a, app_id))
    if not todo:
        return 0

    n, newly = 0, set()
    for a, app_id in todo:
        aid = a["account_id"]
        try:
            client = make_client(a, mode, client_id, client_secret, currency)
            flt = [_app_filter(app_id)]
            ds = client.data_start(today, max_lookback=max_lookback, dim_filters=flt)
            if ds is None:                              # app never earned → nothing to pull, mark done
                newly.add(app_id)
                continue
            print(f"revenue backfill: {aid} {app_id} from {ds}", file=sys.stderr)
            for raw in client.network_report(ds, today, dim_filters=flt):
                repo.upsert_network(build_network_row(raw))
                n += 1
            # Mediation is the REVENUE source of truth (all ad sources) that build_from_db /
            # the dashboard app table read — so it MUST be backfilled per app too, else the app's
            # all-time revenue stays shallow even when network is deep.
            for raw in client.mediation_report(ds, today, dim_filters=flt):
                repo.upsert_mediation(build_mediation_row(raw))
            # ...and the ad-unit totals (no AD_SOURCE): the app's requests / matched requests for its
            # whole history, so a newly ticked app's match / show rate is right from its first day
            pull_mediation_unit(client, repo, ds, today, dim_filters=flt)
            newly.add(app_id)
        except Exception as e:
            print(f"network backfill failed for {aid}/{app_id}: {e}", file=sys.stderr)
    # Persist the pulled revenue BEFORE marking apps done, so an interrupted run just retries (never
    # records an app as done without its data on disk).
    if newly:
        try:
            repo.flush()
            _json.dump(sorted(done | newly), open(done_path, "w"))
        except Exception as e:
            print(f"network_bf_apps save failed: {e}", file=sys.stderr)
    return n


# ── One-time history backfill of the ad-unit mediation report (no AD_SOURCE) ──────────────────────────────
# That report is the source of truth for an ad unit's requests / matched requests (match and show rate).
# run_once pulls its recent window every run; this fills the WHOLE stored history once — chunked and
# resumable, so no run can time out or truncate:
#   * per account it runs from the account's earliest stored network / mediation day (the dashboard's
#     own history start) up to yesterday, newest chunk first, MU_CHUNK_DAYS days per request (each
#     request still rides the safe-fetch splitter, so the 100k-row cap can never cut it short);
#   * progress lives in data/mediation_unit_bf.json, saved only AFTER repo.flush() — an interrupted run
#     just redoes its chunks; a failed chunk stops that account for this run and is retried next run;
#   * a run stops starting chunks after MU_BACKFILL_BUDGET_SEC (default 20 min) and the next run goes on;
#   * when every account reaches its start, data/.mediation_unit_backfilled is written and this step
#     never runs again. An account (or app) that shows up later is pulled whole by the per-app backfill.
MU_STATE_FILE = "mediation_unit_bf.json"
MU_MARKER = ".mediation_unit_backfilled"
MU_CHUNK_DAYS = 30


def _mu_history_starts(repo):
    """{account_id: earliest stored report day (network or mediation)} — where the dashboard's own
    history begins, so the ad-unit report covers exactly the days the dashboard shows."""
    out = {}
    for fetch in (repo.fetch_network, repo.fetch_mediation):
        for r in fetch():
            a, d = r.get("account_id"), str(r.get("report_date") or "")[:10]
            if a and len(d) == 10 and d != "None" and (a not in out or d < out[a]):
                out[a] = d
    return out


def _backfill_mediation_unit_history(accounts, repo, today, *, mode, client_id, client_secret, currency,
                                     data_dir, budget_sec=None, clock=None):
    """Advance the one-time ad-unit mediation history backfill by as many chunks as the time budget allows.
    Returns (state, done, info): the caller persists them with _save_mu_backfill AFTER repo.flush(), so a
    chunk is only ever recorded as done once its rows are on disk. info = counts only (chunks, rows,
    truncations). Never raises for one account's failure."""
    import json as _json
    import time
    from .fetch.fetcher import make_client, pull_mediation_unit
    if os.path.exists(os.path.join(data_dir, MU_MARKER)):
        return None, True, {"chunks": 0, "rows": 0, "truncations": []}
    clock = clock or time.monotonic
    if budget_sec is None:
        budget_sec = float(os.getenv("MU_BACKFILL_BUDGET_SEC", "1200") or "1200")
    try:
        with open(os.path.join(data_dir, MU_STATE_FILE), encoding="utf-8") as f:
            state = _json.load(f) or {}
    except Exception:
        state = {}
    st = state.setdefault("accounts", {})
    state["v"] = 1
    by_id = {a.get("account_id"): a for a in accounts if a.get("account_id")}
    if not st:                                     # first run: one entry per account with stored history
        yday = (today - timedelta(days=1)).isoformat()
        for aid, start in sorted(_mu_history_starts(repo).items()):
            if aid in by_id:
                st[aid] = {"start": start, "next_end": yday}
    info = {"chunks": 0, "rows": 0, "truncations": []}
    t0 = clock()
    for aid in sorted(st):
        e = st[aid]
        if e.get("done"):
            continue
        if aid not in by_id:                       # no longer configured → nothing to pull with
            e["done"], e["note"] = True, "account not configured"
            continue
        if e["next_end"] < e["start"]:
            e["done"] = True
            continue
        try:
            client = make_client(by_id[aid], mode, client_id, client_secret, currency)
        except Exception as ex:
            print(f"mediation ad-unit backfill: client failed for {aid}: {type(ex).__name__}", file=sys.stderr)
            continue
        start = date.fromisoformat(e["start"])
        while not e.get("done"):
            if clock() - t0 >= budget_sec:
                break
            ce = date.fromisoformat(e["next_end"])
            cs = max(start, ce - timedelta(days=MU_CHUNK_DAYS - 1))
            try:
                info["rows"] += pull_mediation_unit(client, repo, cs, ce)
            except Exception as ex:                # keep next_end: this chunk is retried next run
                print(f"mediation ad-unit backfill: chunk {cs}..{ce} failed for {aid}: "
                      f"{type(ex).__name__}: {ex}", file=sys.stderr)
                break
            info["chunks"] += 1
            e["next_end"] = (cs - timedelta(days=1)).isoformat()
            if cs <= start:
                e["done"] = True
        info["truncations"].extend(getattr(client, "truncations", []) or [])
        if clock() - t0 >= budget_sec:
            break
    done = bool(st) and all(e.get("done") for e in st.values())
    if not st:                                     # no stored history at all → nothing to backfill
        done = True
    left = sum(1 for e in st.values() if not e.get("done"))
    print(f"mediation ad-unit history backfill: {info['chunks']} chunk(s), {info['rows']} rows this run; "
          f"{len(st) - left}/{len(st)} account(s) complete", file=sys.stderr)
    return state, done, info


def _save_mu_backfill(data_dir, state, done):
    """Persist the backfill progress (and, when complete, the marker). Call AFTER repo.flush()."""
    if state is None:
        return
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, MU_STATE_FILE)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, sort_keys=True, indent=1)
    os.replace(path + ".tmp", path)
    if done:
        with open(os.path.join(data_dir, MU_MARKER), "w", encoding="utf-8") as f:
            f.write("mediation ad-unit report backfilled over the whole stored history\n")


@_sc.timed("site_snapshot")
def _guard_snapshot(out_dir):
    """The site this build STARTS from (the workflow pulls the live site into site/ first) → a copy beside it, so a file
    that comes out over Cloudflare's 25 MiB cap can fall back to its previous good copy. Never raises."""
    try:
        return deploy_guard.snapshot(out_dir)
    except Exception as e:
        print(f"deploy guard snapshot skipped: {type(e).__name__}", file=sys.stderr)
        return None


def _owner_guard_step(out_dir, roas):
    """D26 (C-P15): a partner build that read the owner's Google Ads holds no id of the owner's in any site file (a
    login, an account its roster listed — a partner's own account aside) — else the build fails, so the partner's site
    stays the last good one. Both lines go to the build's private log (partner.yml keeps it off the public one); the
    owner's page shows "⚠️ Update failed" on the partner's row and where it stopped ("Ruka: Final checks": stage_clock
    keeps the stage of a crash, partner.yml reports it)."""
    from .fetch.google_ads import owner_leaks
    bad = owner_leaks(out_dir, roas)
    if bad:
        print("owner mcc guard skipped: LeakFound", file=sys.stderr)
        print("owner mcc guard: an owner id in " + ", ".join(bad[:10]), file=sys.stderr)
        raise RuntimeError("owner mcc guard: an owner id on the site")


def _deploy_guard_step(out_dir, prev_dir):
    """Cloudflare deploy guard (admob_iq/deploy_guard.py) on the FINISHED site: _headers over 100 rules rewritten into the
    fewest splat rules, an oversize file back to its previous copy (or left out, never trimmed), file count / names /
    _redirects checked → ONE counts-only log line + deploy_guard.json next to the site. Failure-isolated: it never
    breaks the build and never blocks the push (the workflow turns the report into counts-only ::warning:: lines)."""
    try:
        return deploy_guard.run(out_dir, prev_dir=prev_dir)
    except Exception as e:
        print(f"deploy guard skipped: {type(e).__name__}", file=sys.stderr)
        try:                                       # a report from an older run would claim a check that did not happen
            os.remove(os.path.join(os.path.dirname(os.path.abspath(out_dir)), deploy_guard.REPORT_NAME))
        except OSError:
            pass
        return None
    finally:
        deploy_guard.discard(prev_dir)


def _daily_prep(frepo):
    """The Mediation and Deductions daily files' contents (live builds), computed right after build_from_db while the
    whole history is still loaded: the same functions on the same rows as at their own steps (nothing writes the
    history after repo_flush, and no step in between changes a mediation, network or snapshot row), so the snapshot
    history can be freed for the rest of the build. → {step: (contents, None) or (None, its "… skipped:" line)}: the
    file is written — or the line printed — at its own step, where the health banner has always read it."""
    pre = {}
    with _sc.stage("mediation_daily"):
        try:
            from .api.dataservice import build_mediation_daily
            pre["mediation_daily"] = (build_mediation_daily(frepo), None)
        except Exception as e:
            pre["mediation_daily"] = (None, f"mediation daily ship skipped: {e}")
    with _sc.stage("mediation_units"):
        try:
            from .api.dataservice import build_mediation_units, mediation_units_summary
            mu = build_mediation_units(frepo)
            pre["mediation_units"] = (mu, None)
            pre["bqu_sum"] = mediation_units_summary(mu)   # the page's N/M per app (dashboard["bqu_sum"]); fails with it
        except Exception as e:
            pre["mediation_units"] = (None, f"mediation units skipped: {type(e).__name__}")
            from . import health                       # now: before the page's red banner is attached (its line is
            health.fault("mediation units", e)         # printed at its own step, after it)
    with _sc.stage("deductions_daily"):
        try:
            from .api.dataservice import build_deductions_daily
            pre["deductions_daily"] = (build_deductions_daily(frepo), None)
        except Exception as e:
            pre["deductions_daily"] = (None, f"deductions daily ship skipped: {e}")
    return pre


CTY_FROM, CTY_RE = 45, re.compile(r"^cty_[A-Z]{2}\.json\.gz$")


def _country_files(dashboard, rows, out_dir):
    """🌍 The Overview's Revenue in one country (owner, 29 Dec 2026: "kuchh to kam pad raha he"): the page's countries_daily holds each
    app's top 50 countries, so a small country's total misses the apps it is further down in. The rest → one lazy file a country,
    cty_<CC>.json.gz = {"v", "to", "apps": [{app, rows: [[day, earnings micros]]}]}, up to "to" = the last complete day =
    dashboard["cty_to"] (without this key there are no files and the page says which apps are missing). They start at rank CTY_FROM + 1:
    a country that leaves the top 50 at a numbers pass, before the next full build, is in its file already (the page's own rows come first)."""
    from .api.dataservice import _clean_id
    from .db import write_json_gz_stable
    dashboard.pop("cty_to", None)
    to, out = str(dashboard.get("latest_complete") or ""), {}
    top = {app: set(list(by)[:CTY_FROM]) for app, by in (dashboard.get("countries_daily") or {}).items()}
    for r in rows:
        d, cc, e = str(r.get("report_date") or ""), str(r.get("country") or ""), r.get("estimated_earnings_micros") or 0
        app = r.get("app_name") or _clean_id(r.get("app_id"))
        if e and "" < d <= to:
            apps = out.setdefault("cty_%s.json.gz" % cc, {})             # (a country all in the top 50: a file without apps)
            if cc not in top.get(app, ()):
                days = apps.setdefault(app, {})
                days[d] = days.get(d, 0) + e
    for f in {f for f in os.listdir(out_dir) if CTY_RE.match(f)} - set(out):
        os.remove(os.path.join(out_dir, f))
    for f, apps in out.items():
        if CTY_RE.match(f):
            write_json_gz_stable(os.path.join(out_dir, f), {"v": 1, "to": to, "apps": [
                {"app": a, "rows": [[d, days[d]] for d in sorted(days)]} for a, days in sorted(apps.items())]})
    dashboard["cty_to"] = to


def _baseline_daily(out_dir, repo, keep_ids):
    """baseline_daily.json.gz (+ _old): each placement's own days, of the ad units in keep_ids."""
    try:
        from .api.dataservice import _revenue_rows
        from .engine.baseline_report import build_daily_series, split_daily_series
        daily = build_daily_series(_revenue_rows(repo), keep_ids=keep_ids)
        recent, old = split_daily_series(daily)
        # Per-ad-unit DAILY series — grows with backfill depth, so ship GZIPPED (25MB-safe, lossless).
        _shipgz(out_dir, "baseline_daily.json",
               {"units": recent, "old": "baseline_daily_old.json.gz" if old else None})
        if old:
            _shipgz(out_dir, "baseline_daily_old.json", {"units": old})
        else:                                   # nothing older than the span this build: drop any stale file
            for _n in ("baseline_daily_old.json", "baseline_daily_old.json.gz"):
                try:
                    os.remove(os.path.join(out_dir, _n))
                except OSError:
                    pass
    except Exception as e:
        print(f"daily series skipped: {e}", file=sys.stderr)


def _day_files(out_dir, dashboard, daily_files):
    """_daily_prep's answers → mediation_daily.json, the bqu_* files and deductions_daily.json, or their "… skipped:" lines."""
    _sc.step("mediation_daily")
    med_daily, skipped = daily_files.pop("mediation_daily")
    if skipped:
        print(skipped, file=sys.stderr)
    else:
        try:
            if med_daily.get("by_app"):
                with open(os.path.join(out_dir, "mediation_daily.json"), "w", encoding="utf-8") as f:
                    json.dump(med_daily, f, ensure_ascii=False, separators=(",", ":"))
        except Exception as e:
            print(f"mediation daily ship skipped: {e}", file=sys.stderr)

    _sc.step("mediation_units")
    # 📡 Bid requests by ad unit × source × day, one file per app (the pointer is in dashboard["bqu"]); a file of an
    # app no longer shipped goes
    mu, skipped = daily_files.pop("mediation_units")
    if skipped:
        print(skipped, file=sys.stderr)
    else:
        keep = set()
        try:
            from .db import write_json_gz_stable
            for app, body in mu.items():
                fn = (dashboard.get("bqu") or {}).get(app)
                if fn:
                    write_json_gz_stable(os.path.join(out_dir, fn), body)
                    keep.add(fn)
            for fn in os.listdir(out_dir):
                if fn.startswith("bqu_") and fn.endswith(".json.gz") and fn not in keep:
                    os.remove(os.path.join(out_dir, fn))
        except Exception as e:                     # a file the pointer names but this build did not write is the
            print(f"mediation units skipped: {type(e).__name__}", file=sys.stderr)   # last build's: never served
            for fn in set((dashboard.get("bqu") or {}).values()) - keep:           # as this one's ("load nahi
                try:                                                               # hua" on the page instead)
                    os.remove(os.path.join(out_dir, fn))
                except OSError:
                    pass

    _sc.step("deductions_daily")
    # Per-unit estimate DECAY (deductions) — 'pehle itna, ab itna' — from the already-stored
    # snapshots (zero new fetch). Lazy file; the Deductions screen windows it to any period.
    ded_daily, skipped = daily_files.pop("deductions_daily")
    if skipped:
        print(skipped, file=sys.stderr)
    else:
        try:
            if ded_daily.get("data"):
                with open(os.path.join(out_dir, "deductions_daily.json"), "w", encoding="utf-8") as f:
                    json.dump(ded_daily, f, ensure_ascii=False, separators=(",", ":"))
        except Exception as e:
            print(f"deductions daily ship skipped: {e}", file=sys.stderr)


def _quick_out(dashboard, repo, frepo, daily_files, totals, out_dir, data_dir, report_tz, live, s, accounts, hidden, today):
    """The end of a numbers pass (admob_iq.numbers_pass): its day files and blocks → out_dir. The ad units of the placement chart are the
    live file's own (the baseline report picks them)."""
    import gzip
    import shutil
    from . import tz_check
    _sc.step("dashboard_write")
    os.makedirs(out_dir, exist_ok=True)
    ids = set()
    for n in ("baseline_daily.json.gz", "baseline_daily_old.json.gz"):
        if os.path.exists(os.path.join(live, n)):
            with gzip.open(os.path.join(live, n), "rt", encoding="utf-8") as f:
                ids |= set(json.load(f)["units"])
    if ids:
        _baseline_daily(out_dir, repo, ids)
    _day_files(out_dir, dashboard, daily_files)
    _shipgz(out_dir, "adunit_country_daily.json", frepo.fetch_adunit_country_daily())
    # 🔢 by app version: all files (an app's index names its months' content: never an index and a month of two builds), the live
    # ones brought up to date as in a full build: a month the store lost stays
    for n in os.listdir(live):
        if n.startswith("ver_"):
            shutil.copyfile(os.path.join(live, n), os.path.join(out_dir, n))
    _version_files_step(dashboard, data_dir, out_dir, s, accounts, hidden, today)
    tz_check.run(dashboard, report_tz, None, data_dir)
    numbers_pass.stamp(dashboard, totals, out_dir, data_dir)


def build(out_dir="site", data_dir="data", today=None, mode=None, quick=None):
    """The whole site — or, with `quick` (the live site's folder), one numbers pass (admob_iq.numbers_pass): the same steps and
    windows up to the AdMob and Google Ads numbers, without the history fills and the baseline (ad unit × country: two days, not
    45), then out; nothing below that point (GA4, the tabs, whatever comes next) can make those numbers old again."""
    _sc.step("setup")  # ⏱ the top-level stages, each up to the next (measure only: stage_clock)
    guard_prev = None if quick else _guard_snapshot(out_dir)
    numbers_pass.check_fresh(os.getenv("NUMBERS_MARK"))
    s = settings()
    accounts = resolve_accounts()
    mode = mode or s["fetch_mode"]

    # Never crash a fresh, unconfigured deploy: fall back to the demo dataset if
    # live creds aren't in place yet.
    has_creds = bool(s["google_client_id"]) and any(a.get("refresh_token") for a in accounts)
    if mode == "live" and not has_creds:
        if s["partner_build"]:
            raise SystemExit("partner build: no accounts")   # a partner dashboard never shows demo data
        mode = "mock"
    if mode == "live":
        from .fetch import connect_root
        connect_root.start(s, accounts)   # the root build on Connect, per product (owner, 16 Dec 2026); a partner build: nothing

    # Reporting timezone: an explicit REPORT_TIMEZONE env wins; otherwise read the
    # ACCOUNT's own reporting timezone from the AdMob API so "today"/"yesterday" and
    # every range match the AdMob app the user sees; otherwise fall back to Pacific.
    report_tz = s.get("report_tz") or ""
    if not report_tz and mode == "live" and has_creds:
        try:
            from .fetch.admob_client import AdMobClient
            a0 = accounts[0]
            report_tz = (AdMobClient(a0["account_id"], s["google_client_id"],
                                     s["google_client_secret"], a0.get("refresh_token"))
                         .account_meta().get("reporting_tz") or "")
            if report_tz:
                print(f"using account reporting timezone: {report_tz}", file=sys.stderr)
        except Exception as e:
            print(f"could not read account timezone ({e}); falling back to Pacific", file=sys.stderr)
            # house form (type only: the message can hold account ids) so health puts the Pacific fallback on the banner
            print(f"account timezone skipped: {type(e).__name__}", file=sys.stderr)
    report_tz = report_tz or "America/Los_Angeles"

    if today is None:
        # "today" in the REPORT timezone, not the CI runner's UTC (avoids an
        # off-by-one where the newest day looks empty).
        try:
            from zoneinfo import ZoneInfo
            today = datetime.now(ZoneInfo(report_tz)).date()
        except Exception:
            today = datetime.now(timezone.utc).date()

    repo = FileRepo(data_dir)
    repo.init_schema()
    # One-time DEEP history backfill: the first run that finds no marker pulls a big window
    # (BACKFILL_DAYS) so 90d / All time / custom show the real depth; then it drops a marker
    # so every later run is the cheap 35-day refresh. AdMob keeps older finished days and
    # FileRepo never deletes them, so the deep history persists across the hourly runs.
    base_rolling = s["rolling_days"]                       # normal 35-day refresh
    _cap = int(os.getenv("AC_MAX_LOOKBACK_DAYS", "1300"))  # probe cap (~3.5yr; storage-safe)
    marker = os.path.join(data_dir, ".backfilled")
    # First run for this data dir → pull the FULL history. run_once now probes each account's real
    # data start (dynamic auto-detect), so it captures however far back the data goes — NO fixed
    # day-count. BACKFILL_DAYS stays only as a fallback window if that per-account probe ever fails.
    did_backfill = mode == "live" and not os.path.exists(marker)
    rolling = (int(os.getenv("BACKFILL_DAYS", "0") or "0") or _cap) if did_backfill else base_rolling
    if did_backfill:
        print("one-time FULL-HISTORY backfill (auto-detect each account's start)", file=sys.stderr)
    # Country report gets its OWN one-time deep backfill (separate marker), because the first
    # attempt's single 365-day request hit the 100k cap and AdMob truncated it — dropping older
    # rows for some geos (e.g. US had 37 days while IN had 292). The chunked pull (60-day pieces,
    # each safely under the cap) fills every geo. A distinct-date count can't detect this (the
    # union already spans a year), so gate on a dedicated marker, not on span.
    country_marker = os.path.join(data_dir, ".country_backfilled")
    do_country_backfill = mode == "live" and not os.path.exists(country_marker)
    country_days = (int(os.getenv("BACKFILL_DAYS", "0") or "0") or _cap) if do_country_backfill else rolling
    if do_country_backfill:
        print(f"country deep backfill (chunked): pulling {country_days} days", file=sys.stderr)
    # Ad-unit × country baseline: on the FIRST run for this data dir (marker absent) it pulls the
    # account's WHOLE history automatically — run_once probes each account's real start date, so a
    # brand-new app or a 3-year-old one is both fully captured with no day-count to guess. After
    # that, a ~45-day window each run (current month daily + the just-finished month to roll up).
    # No dependency on the user's backfill number, so this can never be under-set again.
    ac_marker = os.path.join(data_dir, ".ac_backfilled")
    do_ac_backfill = mode == "live" and not os.path.exists(ac_marker)
    ac_max_lookback = int(os.getenv("AC_MAX_LOOKBACK_DAYS", "1300"))   # cap the probe (~3.5yr; storage-safe)
    adunit_country_days = ac_max_lookback if do_ac_backfill else max(45, base_rolling)
    if quick:
        if mode != "live" or did_backfill or do_country_backfill or do_ac_backfill:
            raise SystemExit("numbers pass: no live data with its whole history here")
        adunit_country_days = None
    if do_ac_backfill:
        print(f"ad-unit×country FULL-HISTORY backfill (auto-detect start, ≤{ac_max_lookback}d)", file=sys.stderr)
    _sc.step("admob_fetch")
    read_at = datetime.now(timezone.utc)
    totals = fetcher.run_once(accounts, repo, today=today, mode=mode,
                              rolling_days=rolling, country_days=country_days,
                              adunit_country_days=adunit_country_days,
                              ac_full_history=do_ac_backfill,
                              full_history=did_backfill,
                              client_id=s["google_client_id"],
                              client_secret=s["google_client_secret"],
                              currency=s["report_currency"])
    read_at += (datetime.now(timezone.utc) - read_at) / 2       # (one account after the other: today's totals are from the middle of it)
    if quick:
        totals["country_errors"] = totals.get("country_errors", 0) + fetcher.recent_adunit_country(
            accounts, repo, today, lambda a: fetcher.make_client(a, mode, s["google_client_id"], s["google_client_secret"],
                                                                 s["report_currency"]))
    # Any account still missing its monthly baseline history (e.g. added after the global backfill)
    # gets a one-time per-account full-history pull so it appears in the Baseline. Idempotent.
    if mode == "live" and has_creds and not quick:
        _sc.step("admob_backfill_accounts")
        try:
            _backfill_missing_accounts_ac(accounts, repo, today, mode=mode,
                                          client_id=s["google_client_id"], client_secret=s["google_client_secret"],
                                          currency=s["report_currency"], max_lookback=ac_max_lookback,
                                          data_dir=data_dir)
        except Exception as e:
            print(f"new-account baseline backfill skipped: {e}", file=sys.stderr)
        # Deep REVENUE (network) history for each SELECTED app that doesn't have it yet — so a ticked
        # app's all-time total matches AdMob, and ticking a new app later auto-pulls its full history.
        _sc.step("admob_backfill_apps")
        try:
            _backfill_network_selected_apps(accounts, repo, today, mode=mode,
                                            client_id=s["google_client_id"], client_secret=s["google_client_secret"],
                                            currency=s["report_currency"], max_lookback=ac_max_lookback,
                                            data_dir=data_dir)
        except Exception as e:
            print(f"per-app revenue backfill skipped: {e}", file=sys.stderr)
    # One-time (chunked, resumable) history of the ad-unit mediation report — the ad unit's own requests /
    # matched requests. Progress is saved only after the flush below; a failure costs only this step.
    mu_bf = None
    if mode == "live" and has_creds and not quick:
        _sc.step("admob_backfill_mu")
        try:
            mu_bf = _backfill_mediation_unit_history(
                accounts, repo, today, mode=mode, client_id=s["google_client_id"],
                client_secret=s["google_client_secret"], currency=s["report_currency"], data_dir=data_dir)
            totals.setdefault("truncations", []).extend(mu_bf[2].get("truncations") or [])
        except Exception as e:
            mu_bf = None
            print(f"mediation ad-unit history backfill skipped: {type(e).__name__}: {e}", file=sys.stderr)
    _sc.step("repo_flush")
    if not quick:
        repo.flush()      # persist the refreshed history to disk (committed by CI)
    if mu_bf is not None:
        try:
            _save_mu_backfill(data_dir, mu_bf[0], mu_bf[1])
        except Exception as e:
            print(f"mediation ad-unit backfill state save skipped: {type(e).__name__}", file=sys.stderr)
    if did_backfill and repo.has_data():           # mark done only after a successful deep pull
        os.makedirs(data_dir, exist_ok=True)
        with open(marker, "w", encoding="utf-8") as f:
            f.write(f"backfilled {rolling} days\n")
    if do_country_backfill and repo.has_data():    # chunked country deep pull ran → don't repeat
        os.makedirs(data_dir, exist_ok=True)
        with open(country_marker, "w", encoding="utf-8") as f:
            f.write(f"country backfilled {country_days} days (chunked)\n")
    if do_ac_backfill and repo.has_data():         # all-time ad-unit×country baseline pulled → don't repeat
        os.makedirs(data_dir, exist_ok=True)
        with open(ac_marker, "w", encoding="utf-8") as f:
            f.write(f"adunit_country backfilled {adunit_country_days} days\n")
    if mode == "live" and has_creds:               # 🔢 by app version (its own store; the history above is not touched)
        _sc.step("version_fetch")
        _version_fetch_step(accounts, repo, today, s, data_dir, mode)

    _sc.step("dashboard_build")
    baseline_payload = None
    hidden = set()                                         # the hidden-app filter's app ids (also the version files')
    new_apps = _new_apps()                                 # D17b: the partner's 🆕 apps (hidden + listed unticked)
    acm_cm = None                                          # (live) the ad-unit × country history's whole months (ROI)
    daily_files = None                                     # (live) the Mediation / Deductions daily files: _daily_prep
    if repo.has_data():
        # Hide the user's UNSELECTED apps from EVERY built view (one choke point) — the real repo
        # still holds the data; the picker/catalog below still lists every app.
        # Make duplicate app names unique BEFORE anything is built, so every view (and the apps
        # catalog below) reads the same unambiguous name — including historical rows.
        repo = _DisambiguatedRepo(repo, _account_names(data_dir), _app_names(data_dir))
        hidden = _hidden_app_ids(repo, data_dir, new_apps)
        frepo = _AppFilteredRepo(repo, hidden) if hidden else repo
        dashboard = build_from_db(frepo, today=today)   # real data (today = the live/partial day)
        # 🧠 Memory: the two daily files are computed now (written at their own steps below), then the history tables
        # nothing reads any more are freed for the rest of the build (FileRepo.release; a late read would re-read the
        # file): the snapshots (their last readers: build_from_db and the two daily files) and placement × country
        # (build_from_db only). The monthly rollup goes after the baseline report, its only reader.
        if mode == "live":
            daily_files = _daily_prep(frepo)
            mu = (daily_files.get("mediation_units") or (None, None))[0]
            if mu:                                     # 📡 the page's pointer: app name → its ad units file (step below)
                from .fetch.ga4_uninstall import file_key
                dashboard["bqu"] = {app: "bqu_%s.json.gz" % file_key(app) for app in mu}
                dashboard["bqu_sum"] = daily_files["bqu_sum"]   # + each unit's days with requests (the list's N/M)
        repo.release("snap")
        repo.release("pc")
        if mode == "live" and not quick:
            try:
                with _sc.stage("country_files"):
                    _country_files(dashboard, frepo.fetch_country(), out_dir)
            except Exception as e:
                print(f"country files skipped: {type(e).__name__}", file=sys.stderr)
        # Build the ad-unit×country baseline report (standard ranges + market eCPM trend), but ship
        # it as a SEPARATE baseline.json the UI lazy-loads only when the Baseline tab opens — so it
        # never weighs down the always-fetched dashboard.json. Focus on placements active in the
        # last ~4 months; full history stays in storage for drill-down.
        _sc.step("baseline_report")
        try:
            acm = {} if quick else frepo.fetch_adunit_country_monthly()
            if acm.get("data"):
                from .engine.baseline_report import build_baseline
                from .engine.approvals import load_approved, apply_approvals, range_alerts
                active_since = (today - timedelta(days=120)).strftime("%Y-%m")
                baseline_payload = build_baseline(
                    acm, frepo.fetch_adunit_country_daily(), active_since=active_since)
                # layer approved ranges (git-persisted) so movement is judged vs the APPROVED range
                approved = load_approved(os.path.join(os.path.dirname(data_dir) or ".", "config",
                                                      "approved_ranges.json"))
                apply_approvals(baseline_payload, approved)
                # out-of-range alerts (approved ranges breached) — separate list for Alerts tab + notify
                dashboard["range_alerts"] = range_alerts(baseline_payload)
                dashboard["has_baseline"] = True
        except Exception as e:
            print(f"baseline report skipped: {e}", file=sys.stderr)
        acm = None                                      # (this view shares the rollup's inner dicts: freed with it)
        try:                                            # 📈 ROI's country filter: the months of the ad-unit × country
            acm_cm = None if quick else admob_unit_country_months(   # history the country report never read whole — made now,
                (repo._r if isinstance(repo, _DisambiguatedRepo) else repo).fetch_adunit_country_monthly())  # while
        except Exception as e:                          # the rollup is loaded (never read again after its release)
            acm_cm = None
            print(f"roi country history skipped: {type(e).__name__}", file=sys.stderr)
        repo.release("acm")
    elif mode == "mock":
        dashboard = build_dashboard()                   # rich demo preview (no creds yet)
    else:
        dashboard = empty_dashboard(len(accounts))      # live but 0 rows → honest empty state, never fake demo
    if mode == "mock":
        dashboard["is_demo"] = True                     # sample data (no real creds) → always flagged
    # Which clock the numbers are on — so the UI can label it and the user knows why
    # the dashboard now matches their AdMob app.
    dashboard["report_tz"] = report_tz
    dashboard["report_tz_label"] = _tz_label(report_tz)
    dashboard["notify"] = notify_status(s)              # Alerts screen: Telegram / Email On or Off (read-only)
    # Freshness stamp (UTC) so the UI can show "last updated X min ago".
    dashboard["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    _sc.step("data_quality")
    # Data-integrity summary: proves the pull has no truncation holes (or names any it found).
    if repo.has_data() and not quick:
        dashboard["data_quality"] = data_quality(repo, totals)

    _sc.step("apps_catalog")
    # Apps catalog for the picker: every app each account has (from the network report already in
    # hand — no extra fetch), with revenue, plus its current selected state. The dashboard renders
    # this as per-account checkboxes; unselected apps are hidden client-side (Phase A).
    if repo.has_data():
        try:
            from .engine.app_select import load_selection, account_decided, app_visible, load_known_accounts
            _cfg = os.path.join(os.path.dirname(data_dir) or ".", "config")
            _sel = load_selection(os.path.join(_cfg, "selected_apps.json"))
            _known = load_known_accounts(os.path.join(_cfg, "known_accounts.json"))
            dashboard["known_accounts"] = sorted(_known) if _known is not None else None  # frontend opt-in gate
            _cat = {}
            for r in repo.fetch_network():
                pid = r.get("app_id")
                if not pid:
                    continue
                aid = r.get("account_id")
                e = _cat.setdefault((aid, pid), {"rev": 0, "name": None})
                e["rev"] += (r.get("estimated_earnings_micros") or 0)
                e["name"] = r.get("app_name") or e["name"]
            catalog = [{"account_id": k[0], "app_id": k[1], "app_name": v["name"] or k[1],
                        "rev": round(v["rev"] / 1e6, 2),
                        "selected": app_visible(_sel, k[0], k[1], _known) and k[1] not in new_apps,
                        "account_decided": account_decided(_sel, k[0]),
                        **({"new": True} if k[1] in new_apps else {})}
                       for k, v in _cat.items()]
            # D17b: a 🆕 app with no traffic yet is listed too (unticked, by its AdMob name)
            _seen = {k[1] for k in _cat}
            catalog += [{"account_id": a["account_id"], "app_id": pid, "app_name": a["name"], "rev": 0.0, "selected": False,
                         "account_decided": account_decided(_sel, a["account_id"]), "new": True}
                        for pid, a in sorted(new_apps.items()) if pid not in _seen]
            catalog.sort(key=lambda x: (x["account_id"] or "", -x["rev"]))
            dashboard["apps_catalog"] = catalog
        except Exception as e:
            print(f"apps catalog skipped: {e}", file=sys.stderr)

    # Play Store package per app_id (from the resolved store-id cache) so the UI can turn every app
    # NAME into a Play Store link. Small map; shipped for the apps in the catalog only.
    try:
        _sp = os.path.join(data_dir, "app_store_ids.json")        # a company's first build: the google_ads step below writes it
        _sid = json.load(open(_sp, encoding="utf-8")).get("by_id", {}) if os.path.exists(_sp) else {}
        _ids = {c["app_id"] for c in (dashboard.get("apps_catalog") or []) if c.get("app_id")}
        dashboard["app_store_ids"] = {aid: pkg for aid, pkg in _sid.items() if aid in _ids and pkg}
    except Exception as e:
        print(f"app_store_ids map skipped: {e}", file=sys.stderr)
        dashboard["app_store_ids"] = {}

    _sc.step("app_icons")
    team_names = None          # {package: {t, dev, at}} for the team files (None: firstopen_build reads the cache)
    # Real store icons per app (Play / App Store), resolved once & cached in data/app_icons.json —
    # a metadata lookup, SEPARATE from the reporting quota and zero ongoing load. Best-effort: any
    # app we can't resolve just keeps its letter-avatar in the UI.
    if mode == "live" and has_creds:
        try:
            from .fetch.app_icons import resolve_app_icons
            from .fetch.fetcher import make_client
            icons = resolve_app_icons(accounts, data_dir, dashboard.get("apps_catalog"),
                                      client_id=s["google_client_id"], client_secret=s["google_client_secret"],
                                      currency=s["report_currency"], make_client=make_client, mode=mode)
            if icons:
                nm = {c["app_name"]: icons[c["app_id"]] for c in (dashboard.get("apps_catalog") or [])
                      if c.get("app_id") in icons and c.get("app_name")}     # UI checks name then app_id
                dashboard["app_icons"] = {**icons, **nm}
                print(f"app icons: {len(icons)} apps resolved", file=sys.stderr)
        except Exception as e:
            print(f"app icons skipped: {e}", file=sys.stderr)
        # second chance by app_id: an app whose first icon try found no store listing (cached "" for good) but whose
        # store id resolved later (app_store_ids) gets its icon from that listing. Isolated; the log is counts only.
        try:
            from .fetch.app_icons import fill_icons_from_store_ids, fill_counts_line
            dashboard["app_icons"], _ic = fill_icons_from_store_ids(
                dashboard.get("app_icons") or {}, dashboard.get("apps_catalog"), dashboard.get("app_store_ids") or {}, data_dir)
            print(fill_counts_line(_ic), file=sys.stderr)
        except Exception as e:
            print(f"app icons from store ids skipped: {type(e).__name__}", file=sys.stderr)
        if not s.get("partner_build"):                  # Play title + developer for the team files (owner build only)
            try:
                from .fetch.app_icons import fill_store_names, store_names_line
                from .fetch import ga4_firstopen as _gfo
                _fd, _fo = os.path.join(data_dir, _gfo.DIR), set()     # the First open apps' own packages, read first (some
                for _f in sorted(os.listdir(_fd)) if os.path.isdir(_fd) else ():   # have none in app_store_ids)
                    _p = (_gfo.load_store(os.path.join(_fd, _f)) or {}).get("package") if _f.endswith(".json.gz") else None
                    if _p:
                        _fo.add(str(_p))
                team_names, _sn = fill_store_names(data_dir, set((dashboard.get("app_store_ids") or {}).values()) | _fo,
                                                   first=_fo)
                print(store_names_line(_sn), file=sys.stderr)
            except Exception as e:
                print(f"team names skipped: DataWarning ({type(e).__name__})", file=sys.stderr)   # amber: the cache is used

    _sc.step("google_ads")
    # ROAS: Google Ads (MCC) marketing spend vs AdMob revenue, per app. OPTIONAL — only runs if the
    # GOOGLE_ADS_* secrets are set; otherwise the ROAS screen shows a setup hint. Separate API, so it
    # never touches the AdMob pull. Spend is fetched over a rolling window and converted to USD.
    roas_inr_usd = None   # exact INR→USD rate used to convert spend, so the display toggle matches it
    if mode == "live" and has_creds and repo.has_data():
        try:
            from .fetch.google_ads import (fetch_app_spend, fetch_recent_spend, resolve_store_ids, merge_spend, refetch_from,
                                           fetch_campaign_accounts, apply_campaign_accounts,
                                           needs_campaign_accounts, _fx_to_usd, SPEND_CACHE_V, logins_new,
                                           owner_health, owner_hold, spend_base)
            from .fetch.fetcher import make_client
            from .engine.roas import build_roas
            # Incremental spend cache: Google Ads restates spend for ~60 days, so re-pull only a recent
            # window (60-day adjustment + ~1 buffer month) each run and keep the settled older history
            # from the cache. First run (no cache) does a one-time full backfill of the whole history.
            cache_path = os.path.join(data_dir, "roas_spend_cache.json")
            cached_spend = None
            try:
                if os.path.exists(cache_path):
                    with open(cache_path, encoding="utf-8") as _cf:
                        cached_spend = json.load(_cf) or None
            except Exception as _ce:
                print(f"roas cache read skipped: {_ce}", file=sys.stderr)
            if cached_spend and cached_spend.get("v") != SPEND_CACHE_V:
                # Pre-v2 cache baked fetch-time FX into the stored spend (caused INR to read ~13% high
                # when a fetch fell back to a stale rate). Discard it → one-time raw (v2) re-backfill.
                print(f"roas cache v{cached_spend.get('v')} != v{SPEND_CACHE_V} — discarding, will re-backfill raw",
                      file=sys.stderr)
                cached_spend = None
            refetch_days = int(os.getenv("ROAS_REFETCH_DAYS", "90"))      # re-pulled every run (adjust + buffer)
            # Earliest AdMob revenue date — spend should cover from here (spend before it has no revenue
            # to sit against). Dynamic, so if the revenue history is later extended further back (e.g. an
            # app's network gets backfilled to 2023), the spend follows.
            try:
                _nd = [str(r.get("report_date")) for r in repo.fetch_network() if r.get("report_date")]
                _earliest = min(_nd) if _nd else None
            except Exception:
                _earliest = None
            if cached_spend:
                # If the revenue now reaches FURTHER back than the cached spend covers (network was
                # backfilled deeper AFTER the spend was first cached), re-pull spend from that new earliest
                # ONCE to fill the gap — else the app's all-time spend/ROAS stays undercounted. Otherwise
                # the cheap recent-window refetch.
                try:
                    _cd = [d for dd in (cached_spend.get("daily") or {}).values() for d in dd]
                    _cache_earliest = min(_cd) if _cd else None
                except Exception:
                    _cache_earliest = None
                if _earliest and _cache_earliest and _earliest < _cache_earliest:
                    refetch_start = _earliest
                    print(f"spend re-backfill: revenue reaches {_earliest} < cached spend start {_cache_earliest} — filling the gap", file=sys.stderr)
                elif logins_new(s, cached_spend):       # D16: a partner's Google Ads login new to the cache: its history
                    # shortcut: the country / install-day steps (gads_geo, gads_geo_day, gads_inst_day) do not ask days
                    # they already hold again, so a login connected later has only their recent weeks there (as an
                    # account new under an MCC has today); give them a re-walk if a partner needs that history
                    refetch_start = _earliest or (today - timedelta(days=int(os.getenv("ROAS_BACKFILL_DAYS", "550")))).isoformat()
                    print(f"spend re-backfill: a Google Ads login new to the cache — reading from {refetch_start}", file=sys.stderr)
                else:
                    refetch_start = (today - timedelta(days=refetch_days)).isoformat()
            else:
                # First-run backfill: from the earliest revenue date (dynamic). Falls back to ROAS_BACKFILL_DAYS.
                refetch_start = _earliest or (today - timedelta(days=int(os.getenv("ROAS_BACKFILL_DAYS", "550")))).isoformat()
            # D16: a read from the start for a new login — the days before the usual window only go up (merge_spend
            # keep_before: an account that no longer answers keeps its part of them). Every other build: None
            _keep_before = (today - timedelta(days=refetch_days)).isoformat() \
                if cached_spend and logins_new(s, cached_spend) else None
            # back to a held store's last whole day. shortcut: an account that never answers again makes every read a
            # day longer each day; cap it at ROAS_BACKFILL_DAYS if a hold ever lasts months (the banner shows it)
            refetch_start = refetch_from(cached_spend, refetch_start)
            owner_health(s)                   # D26: a partner's lines on the owner's Google Ads (every other build: none)
            with _sc.stage("gads_spend"):
                if quick:
                    try:
                        fresh_spend = fetch_recent_spend(s, cached_spend, today)
                    except Exception as _qe:        # as in a full build: the cache's spend, and the line the banner knows
                        print(f"google ads spend skipped: {type(_qe).__name__}", file=sys.stderr)
                        fresh_spend = cached_spend
                else:
                    fresh_spend = fetch_app_spend(s, refetch_start, today.isoformat(), mode="live",
                                                  base=spend_base(cached_spend))   # in the cache's own currency
            try:                                                # the last day a read went through, as recorded
                from .cpi_build import spend_ok_till
                prev_ok = spend_ok_till(data_dir, {})
            except Exception as _oe:                            # (its own try: never the whole Google Ads step)
                prev_ok = None
                print(f"spend ok_till skipped: {type(_oe).__name__}", file=sys.stderr)
            # D26: an owner account the cache read and this read did not ask: its stores held, or let go after
            # OWNER_HOLD_DAYS (every other build: both as they are)
            cached_spend, fresh_spend = owner_hold(s, cached_spend, fresh_spend, today, prev_ok)
            if quick:
                spend = fresh_spend                         # (already over the whole cache)
            else:
                spend = merge_spend(cached_spend, fresh_spend, refetch_start, ok_till=prev_ok, keep_before=_keep_before)
            # Backfill the adwords account onto OLD/paused campaigns the windowed spend fetch didn't
            # re-tag (they showed a '?' account). A cheap roster query maps campaign→account for all —
            # asked only when a cached campaign has no account (else it could fill nothing: every fresh
            # row is tagged by fetch_app_spend, so the roster's ~1 call per account is skipped).
            try:
                with _sc.stage("gads_campaign_accounts"):
                    _cmap = fetch_campaign_accounts(s, mode="live") if not quick and needs_campaign_accounts(spend) else {}
                apply_campaign_accounts(spend, _cmap)
            except Exception as _ce2:
                print(f"campaign account backfill skipped: {_ce2}", file=sys.stderr)
            # (day-1 conversion value now comes RETROACTIVELY from Google's conversion-lag bucket in
            # fetch_app_spend — no forward-only snapshot needed. It is Google Ads' D0: merge_spend fixes each
            # date's number once complete, d1_fixed_till & co. ride along in the cache.)
            cache_written = False
            if spend is not None and not spend.get("error"):
                try:
                    os.makedirs(data_dir, exist_ok=True)
                    with open(cache_path, "w", encoding="utf-8") as _cf:
                        json.dump(spend, _cf)
                    cache_written = True
                except Exception as _ce:
                    print(f"roas cache write skipped: {_ce}", file=sys.stderr)
            # the last day a spend fetch went through, on EVERY build (Install value, CPI vs eCPM: a stale cache's
            # later days are "not in yet", never $0) — recorded only once the cache holding those days is written (a
            # store of an account that could not answer keeps its own last whole day: merge_spend held_till)
            if cache_written and isinstance(fresh_spend, dict) and not fresh_spend.get("error"):
                try:
                    from .value_build import record_spend_fetch
                    s["roas_spend_ok_till"] = record_spend_fetch(data_dir, today)
                except Exception as _se:
                    print(f"value spend date skipped: {type(_se).__name__}", file=sys.stderr)
            if not quick:
                _gads_geo_step(s, data_dir, spend, today)      # GADS_GEO only; its own try, reads `spend` only
                _gads_archive_step(s, data_dir, spend, today)  # GADS_ARCHIVE only; its own try, reads `spend` only
                _gads_inst_step(s, data_dir, spend, today)     # GADS_INST only; its own try, reads `spend` only
            with _sc.stage("gads_store_ids"):
                store_ids = resolve_store_ids(accounts, data_dir, dashboard.get("apps_catalog"),
                                              client_id=s["google_client_id"], client_secret=s["google_client_secret"],
                                              currency=s["report_currency"], make_client=make_client, mode="live")
            _ids = {c["app_id"] for c in (dashboard.get("apps_catalog") or []) if c.get("app_id")}   # the Play-link map above ran before
            dashboard["app_store_ids"] = {**(dashboard.get("app_store_ids") or {}),                  # this step: apps it resolved now (a
                                          **{a: p for a, p in (store_ids or {}).items() if a in _ids and p}}   # first build, a new app) join it
            # manual store-id -> app-name aliases for apps whose AdMob store listing isn't linked
            roas_aliases = {}
            for _ap in ("config/roas_app_aliases.json",):
                if os.path.exists(_ap):
                    try:
                        with open(_ap, encoding="utf-8") as _f:
                            roas_aliases = json.load(_f) or {}
                    except Exception as _e:
                        print(f"roas aliases skipped: {_e}", file=sys.stderr)
            # an alias points at the app's AdMob name; if that app has since been renamed (custom
            # name, or a duplicate-name tag) the alias must follow it, otherwise this app's ENTIRE
            # marketing spend silently falls back to 'unmatched'.
            _rc = getattr(repo, "rename_candidates", None)
            if _rc and roas_aliases:
                roas_aliases = {sid: _rc(nm) for sid, nm in roas_aliases.items() if sid and nm}
            # The cache holds RAW source-currency spend (v2). Convert it to USD (AdMob's base) here with
            # ONE rate, and derive the USD⇄INR display toggle from that SAME rate below — so INR spend
            # shown on the dashboard round-trips to the exact rupee Google Ads reports.
            base_ccy = (spend or {}).get("currency_src") or "INR"
            base_usd = _fx_to_usd(base_ccy)
            if base_ccy == "INR":
                roas_inr_usd = base_usd
            spend_usd = _spend_to_usd(spend, base_usd)
            _sd = [d for dd in ((spend or {}).get("daily") or {}).values() for d in dd]
            fx_first = min([x for x in (_first_day(dashboard), min(_sd) if _sd else None) if x], default=None)
            if base_ccy != "USD":
                try:                               # the Install value tab, ROI and this tab's $ view: each day's spend at
                    from .value_build import update_fx_series      # its month's rate (a dated series from the first
                    with _sc.stage("fx_series"):                    # AdMob / spend day, one range call a day at most)
                        update_fx_series(data_dir, base_ccy, fx_first, today)
                except Exception as _fe:
                    print(f"fx series skipped: {type(_fe).__name__}", file=sys.stderr)
            with _sc.stage("fx_series"):           # 💱 one $→₹ rate per month: the page and every dated number below
                _fx_month_step(dashboard, data_dir, fx_first, today, fetch=not (quick or s["partner_build"]))
            try:                                   # every screen's $ view: each day at its month's rate (None: one rate)
                spend_dated = _spend_daily_dated(spend, data_dir, dashboard)
            except Exception as _de:
                spend_dated = None
                print(f"roas dated fx skipped: {type(_de).__name__}", file=sys.stderr)
            fx_rule = "month" if (dashboard.get("fx_month") or {}).get("r") else "dated"
            if spend_dated and fx_rule == "month":
                _fx_month_off(spend, spend_dated, dashboard["fx_month"])     # a $ spend day × its month rate ≠ the bill
            with _sc.stage("roas_build"):
                dashboard["roas"] = build_roas(spend_usd, store_ids, dashboard.get("apps_catalog"), roas_aliases,
                                               daily_dated=spend_dated, spend_fx=fx_rule)
            if s.get("ga4_value"):
                try:                               # the Install value tab gives each app exactly the Google Ads spend
                    from .engine.roas import store_owner          # this tab does (the same store id → app map)
                    s["roas_store_owner"] = store_owner(store_ids, dashboard.get("apps_catalog"), roas_aliases)
                except Exception as _oe:
                    print(f"value spend map skipped: {type(_oe).__name__}", file=sys.stderr)
            if spend is not None:
                print(f"roas: spend for {len(dashboard['roas'].get('by_app', {}))} apps "
                      f"({base_ccy}→USD @ {base_usd}; $ view {fx_rule if spend_dated else 'one rate'})",
                      file=sys.stderr)
            # Icon fallback via Google Ads: apps whose AdMob store listing is blank (so the main icon
            # pass found nothing) often DO have a Play package via their Google Ads campaigns (roas
            # by_app store_id). Resolve those icons from that package. Separate cache so it retries
            # independently of the main app_icons '' markers.
            try:
                from .fetch.app_icons import resolve_icon
                icons = dict(dashboard.get("app_icons") or {})
                name_to_id = {}
                for c in sorted(dashboard.get("apps_catalog") or [], key=lambda x: -(x.get("rev") or 0)):
                    nm = c.get("app_name")
                    if nm and nm not in name_to_id:
                        name_to_id[nm] = c.get("app_id")
                ricon_path = os.path.join(data_dir, "roas_app_icons.json")
                ricache = {}
                try:
                    if os.path.exists(ricon_path):
                        with open(ricon_path, encoding="utf-8") as _rf:
                            ricache = json.load(_rf) or {}
                except Exception:
                    ricache = {}
                changed = False
                for app_name, e in (dashboard["roas"].get("by_app") or {}).items():
                    aid = name_to_id.get(app_name); sid = e.get("store_id")
                    if not aid or not sid or icons.get(aid):
                        continue                                   # already has an icon, or nothing to resolve from
                    if sid not in ricache:
                        ricache[sid] = resolve_icon(sid, "ANDROID") or ""   # Play package → og:image
                        changed = True
                    if ricache.get(sid):
                        icons[aid] = ricache[sid]
                if changed:
                    try:
                        with open(ricon_path, "w", encoding="utf-8") as _rf:
                            json.dump(ricache, _rf)
                    except Exception as _re:
                        print(f"roas icon cache write skipped: {_re}", file=sys.stderr)
                dashboard["app_icons"] = icons
            except Exception as _ie:
                print(f"roas icon fill skipped: {_ie}", file=sys.stderr)
        except Exception as e:
            print(f"roas build skipped: {e}", file=sys.stderr)

    _sc.step("usd_inr")
    # USD→INR rate for the dashboard's currency toggle. Use the EXACT rate the spend was converted
    # with (roas_inr_usd) when available, so INR spend round-trips to the precise rupee Google Ads
    # shows. Fall back to a fresh lookup only when ROAS didn't run (no creds / no data).
    try:
        from .fetch.google_ads import _fx_to_usd
        _inr_usd = roas_inr_usd or _fx_to_usd("INR")
        dashboard["usd_inr"] = round(1.0 / _inr_usd, 4) if _inr_usd else None
    except Exception as _e:
        print(f"usd_inr derive skipped: {_e}", file=sys.stderr)
        dashboard["usd_inr"] = None
    if "fx_month" not in dashboard:        # 💱 the ROAS step did not make it (not run / stopped early): cached rates only
        _fx_month_step(dashboard, data_dir, _first_day(dashboard), today, fetch=False)

    if quick:
        _intraday_step(dashboard, data_dir, report_tz, read_at)
        return _quick_out(dashboard, repo, frepo, daily_files, totals, out_dir, data_dir, report_tz, quick, s, accounts, hidden, today)

    _sc.step("ga4")
    # GA4 Uninstall tab: fetch what is due (≤ once/~20h per app), evaluate, write its lazy assets and only
    # then add the small dashboard["uninstall"] summary. OPTIONAL — without GA4 secrets (or on any failure)
    # the AdMob dashboard builds exactly as before.
    uni_files, any_paths, acct_tz = [], [], {}
    if mode == "live" and has_creds and repo.has_data():
        acct_tz = account_tzs(accounts, s, report_tz, mode, has_creds)
        uni_files = _uninstall_with_revenue(dashboard, repo, data_dir, out_dir, s, report_tz, today, acct_tz,
                                            acm_cm=acm_cm)
        any_paths = _impact_any_tail(out_dir)
    acm_cm = None
    _sc.step("tabs")
    # 🧭 Uninstall Studio (the Uninstall tab's All-apps view): one lazy file from what the Uninstall step just wrote —
    # OPTIONAL (UNINSTALL_STUDIO) and failure-isolated; without this build's Uninstall data it leaves no file behind
    studio_paths = _studio_step(dashboard, data_dir, out_dir, s)
    # 🧭 Active users Studio (the Active users tab's All-apps view): one lazy file from what the same step wrote —
    # OPTIONAL (ACTIVE_STUDIO) and failure-isolated; without this build's Active users data it leaves no file behind
    as_paths = _active_studio_step(dashboard, data_dir, out_dir, s)
    # 💸 Install value Studio (the Install value tab's All-apps view): one lazy file from what the value step just wrote —
    # OPTIONAL (VALUE_STUDIO) and failure-isolated; without this build's Install value data it leaves no file behind
    vstudio_paths = _value_studio_step(dashboard, data_dir, out_dir, s)
    # 👥 Audience tab (who still has each app, who went quiet and for how many months): one lazy file from what the
    # same step wrote + the GA4 Audience stores — OPTIONAL (AUDIENCE_TAB) and failure-isolated; without this build's
    # Active users data it leaves no file behind
    aud_paths = _audience_step(dashboard, data_dir, out_dir, s)
    aud_paths = aud_paths + _firstopen_step(dashboard, data_dir, out_dir, s, team_names) + _roi_paths(dashboard)
    # 💰 Revenue by source (a section of the Install value tab): its lazy files from the private GA4 session-channel
    # stores — OPTIONAL (SOURCE_TAB) and failure-isolated; without a store it leaves no file behind
    aud_paths = aud_paths + _source_step(dashboard, data_dir, out_dir, s)
    aud_paths = aud_paths + _nvr_step(dashboard, data_dir, out_dir, s)
    # 🖼️ Screens tab (per app, per Activity: visits vs ad impressions, status, cause, developer report): its lazy files
    # from the private GA4 screens store + the AdMob ad units above — OPTIONAL (SCREENS_TAB) and failure-isolated;
    # without a store it leaves no file behind
    aud_paths = aud_paths + _screens_step(dashboard, data_dir, out_dir, s)
    # 📉 CPI vs eCPM tab (per app: Google Ads CPI, AdMob eCPM and D0 ROAS now vs normal, since when, money lost; the
    # alarm engine on every app, campaign and country): its lazy files from this build's ROAS block + the files above —
    # OPTIONAL (CPI_TAB) and failure-isolated; without Google Ads data it leaves no file behind
    aud_paths = aud_paths + _cpi_step(dashboard, data_dir, out_dir, s)
    # ⚖️ Breakeven tab (CPI vs eCPM: per app × country the breakeven benchmark, every judged install day answered): its
    # lazy files from the ROI files above (one app at a time) + the GA4 first-session stores, its daily fit and
    # calibration cached in data/be_tab — OPTIONAL (BE_TAB) and failure-isolated; without ROI files it leaves no file
    aud_paths = aud_paths + _be_step(dashboard, data_dir, out_dir, s)

    _sc.step("version_files")
    # 🔢 by app version: per app a month file a month + an index from the private data/version/ store (fetched above),
    # its pointer dashboard["ver"] — OPTIONAL (VERSION_FETCH) and failure-isolated; hidden apps never get a file
    aud_paths = aud_paths + _version_files_step(dashboard, data_dir, out_dir, s, accounts, hidden, today)
    # 🔎 Check now: what is wrong with each app, since when and what to do, from everything the steps above wrote — OPTIONAL
    # (CHECK_TAB) and failure-isolated; owner only
    aud_paths = aud_paths + _check_step(dashboard, data_dir, out_dir, s, ((daily_files or {}).get("mediation_daily") or (None,))[0])

    _sc.step("intraday")
    # 📈 eCPM "same time yesterday": this build's point of today's totals so far (data/ecpm_intraday.json) — never for
    # the sample data, failure-isolated, counts-only line
    _intraday_step(dashboard, data_dir, report_tz, read_at)
    # every time zone name the data uses must load here (tz_check): a name this machine lacks puts a red banner on the
    # page (dashboard["build_faults"]) and a counts-only warning in the public log, instead of a silent guess
    from . import tz_check
    tz_check.run(dashboard, report_tz, acct_tz, data_dir, os.getenv("ZONE_CHECK_OUT") or None)
    # every step that failed so far this build ("<step> skipped: <ErrorType>", read off stderr by health.watch) → the
    # page's red banner: a part of the dashboard that stops updating is never silent (the steps after this point: the
    # public log only)
    from . import health
    _telegram_fault_line(data_dir, s)                   # the last build's failed Telegram call (sent after this point)
    health.attach(dashboard)

    _sc.step("dashboard_write")
    os.makedirs(out_dir, exist_ok=True)
    # dashboard.json is the primary payload and GROWS with history depth (placements + countries_daily),
    # so it can cross Cloudflare's 25MB/file cap after a deep backfill. Ship it GZIPPED (lossless, full
    # data — JSON gzips ~10x). The frontend's loadDashboardData() inflates the .gz (fetchGzJson).
    _shipgz(out_dir, "dashboard.json", dashboard)
    # partner copy, written ADDITIONALLY (the owner page and every runner reader keep the whole file above): the shared
    # core + one part per section in sec/, and the AdMob account list the Worker's data lock reads
    from . import sections
    sections.write(out_dir, dashboard, _shipgz)
    if not s["partner_build"]:              # D26: the root build's apps list (owner-only; the Worker's shared-app check)
        sections.write_apps(out_dir, dashboard, required=mode == "live")
        from . import dash_split            # the page's quick copy: the newest days every time, the older ones once per device
        dash_split.write(out_dir, _shipgz)
        if "dashboard split" in health.FAULTS:   # it failed after the banner was made: the banner again (a phone's slow start is never silent)
            health.attach(dashboard)
            _shipgz(out_dir, "dashboard.json", dashboard)
    # Separate, lazy-loaded baseline payload (kept OUT of dashboard.json to keep first load light).
    # Two tiers: baseline.json (summaries + app-level country view) loads when the tab opens;
    # baseline_geo.json (per-ad-unit ALL countries) loads only on the first ad-unit drill.
    if baseline_payload is not None:
        _sc.step("baseline_write")
        from .engine.baseline_report import compact_geo
        # Per-placement DAILY series for the placement-page chart, from the already-fetched reports (no
        # extra AdMob calls): the same unit-day rows as the ad-unit table — revenue from the mediation
        # report (every source), requests / matched from the ad-unit mediation report (no AD_SOURCE).
        # Third lazy tier: baseline_daily.json loads only on drill. NEVER trimmed (the owner: "no trim" —
        # a placement's "All time" / Custom reaches its true first stored day). A placement's FIRST-LOAD
        # window stays the recent DAILY_SPAN_DAYS days (same size as before); anything older ships in its
        # own lazy file, baseline_daily_old.json.gz, fetched only when a chosen range reaches before it —
        # the same split as uninstall_studio_old.json.gz.
        _baseline_daily(out_dir, repo, {u["id"] for u in baseline_payload.get("units", [])})
        try:                                            # 💱 ₹ companions of the revenue totals (each month at its rate)
            from .engine.baseline_report import add_inr
            from .value_build import fx_month_rate
            add_inr(baseline_payload, fx_month_rate(dashboard.get("fx_month")))
        except Exception as e:
            print(f"baseline fx skipped: {type(e).__name__}", file=sys.stderr)
        geo = compact_geo(baseline_payload.pop("unit_geo", {}))
        with open(os.path.join(out_dir, "baseline.json"), "w", encoding="utf-8") as f:
            json.dump(baseline_payload, f, ensure_ascii=False, separators=(",", ":"))
        # baseline_geo (per-ad-unit ALL countries) can exceed Cloudflare's 25MB/file cap. Ship it
        # GZIPPED — lossless, FULL data, NOTHING trimmed (JSON gzips ~10x). Frontend inflates the .gz.
        _shipgz(out_dir, "baseline_geo.json", geo)
        # Ad-unit × country DAILY (current month) — ALREADY fetched for the baseline, so NO extra
        # AdMob call. Shipped (lazy, hidden apps excluded via frepo) so the per-placement country
        # table can window to the SELECTED period; older windows fall back to the lifetime mix.
        try:
            acd = frepo.fetch_adunit_country_daily()
            if acd and acd.get("units"):
                _shipgz(out_dir, "adunit_country_daily.json", acd)   # gzipped (lossless, full data)
        except Exception as e:
            print(f"acd ship skipped: {e}", file=sys.stderr)

    # Daily-by-source mediation (date × app × ad_source) — ALREADY fetched daily-by-source
    # (upsert_mediation), so NO extra AdMob call. Shipped as its own lazy file (hidden apps
    # excluded via frepo) so the Mediation screen can window to the SELECTED period.
    # (Both daily files were computed at dashboard_build — _daily_prep — and are written, or their
    # "… skipped:" line printed, here as always.)
    if mode == "live" and repo.has_data():
        _day_files(out_dir, dashboard, daily_files)

    _sc.step("static_files")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ui = os.path.join(root, "frontend", "index.html")
    if os.path.exists(ui):
        shutil.copyfile(ui, os.path.join(out_dir, "index.html"))
    # PWA assets: app icon (HELSY) + manifest. iOS/Android need a REAL file URL for the home-screen
    # icon (data-URIs are ignored there), so these ship as static files alongside index.html.
    for _asset in ("manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png"):
        _ap = os.path.join(root, "frontend", _asset)
        if os.path.exists(_ap):
            shutil.copyfile(_ap, os.path.join(out_dir, _asset))

    # Serve the current approved ranges so the dashboard can show + edit them (it commits changes
    # back to config/approved_ranges.json via the GitHub API using the user's token).
    appr_src = os.path.join(os.path.dirname(data_dir) or ".", "config", "approved_ranges.json")
    with open(os.path.join(out_dir, "approved_ranges.json"), "w", encoding="utf-8") as f:
        f.write(open(appr_src, encoding="utf-8").read() if os.path.exists(appr_src) else '{"placements":{}}')

    # Serve the app selection (which apps the user kept) so the dashboard can show + edit it; the UI
    # commits changes back to config/selected_apps.json via the GitHub API (same as approvals).
    sel_src = os.path.join(os.path.dirname(data_dir) or ".", "config", "selected_apps.json")
    with open(os.path.join(out_dir, "selected_apps.json"), "w", encoding="utf-8") as f:
        f.write(open(sel_src, encoding="utf-8").read() if os.path.exists(sel_src) else '{"accounts":{}}')

    # Serve the friendly account names so the Accounts & Apps screen can show + edit them; the UI
    # commits changes back to config/account_names.json via the GitHub API (same as the two above).
    an_src = os.path.join(os.path.dirname(data_dir) or ".", "config", "account_names.json")
    with open(os.path.join(out_dir, "account_names.json"), "w", encoding="utf-8") as f:
        f.write(open(an_src, encoding="utf-8").read() if os.path.exists(an_src) else "{}")

    # Serve the user's own app names so the pencil on the App Report screen starts from what is
    # actually applied; the UI commits changes back to config/app_names.json (same as the above).
    apn_src = os.path.join(os.path.dirname(data_dir) or ".", "config", "app_names.json")
    with open(os.path.join(out_dir, "app_names.json"), "w", encoding="utf-8") as f:
        f.write(open(apn_src, encoding="utf-8").read() if os.path.exists(apn_src) else "{}")

    _sc.step("review")
    # Daily App Review (Review tab): today's cards frozen once + every day's snapshot published under site/review/.
    # OPTIONAL (REVIEW_ENABLED) and failure-isolated: nothing above or below changes when it is off or fails.
    review_paths = _review_step(dashboard, data_dir, out_dir) if (mode == "live" and repo.has_data()) else []
    _sc.step("review_studio")
    # 🗂 Review Studio (the Review tab's Studio): one lazy file for the open review day, frozen with its cards — OPTIONAL
    # (REVIEW_STUDIO) and failure-isolated; it runs only after this build's review step wrote site/review/index.json
    rstudio_paths = _review_studio_step(dashboard, data_dir, out_dir, s, ran=bool(review_paths))

    _sc.step("headers")
    # Keep the dashboard out of every search index. It is served from a public static host, so the
    # ONLY thing standing between the URL and the open internet is that nobody knows it — a crawler
    # that finds it once would put revenue figures into search results permanently. Both belt and
    # braces: robots.txt for well-behaved crawlers, X-Robots-Tag (below) for the ones that ignore it
    # and for anything already fetched.
    with open(os.path.join(out_dir, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("User-agent: *\nDisallow: /\n")

    # Cloudflare cache policy (_headers is read by Cloudflare's static-asset host).
    # dashboard.json changes hourly, so it must NEVER be served from a stale cache
    # — no-store forces every request to fetch the freshest file from origin.
    with open(os.path.join(out_dir, "_headers"), "w", encoding="utf-8") as f:
        f.write(headers_text(uni_files, dashboard, extra=list(review_paths) + [p for p in rstudio_paths if p not in review_paths]
                             + aud_paths + any_paths + vstudio_paths + as_paths + studio_paths))

    _sc.step("alerts")
    alerts = send_alerts(dashboard, s, data_dir)
    _uninstall_mark_sent(dashboard, data_dir, s, alerts)
    _telegram_step(dashboard, data_dir, s, alerts)       # AdMob alerts once · the live revenue summary · failures kept
    # the site is final: Cloudflare must never be able to reject it (limits checked, _headers / oversize files fixed)
    _sc.step("deploy_guard")
    _deploy_guard_step(out_dir, guard_prev)
    _owner_guard_step(out_dir, dashboard.get("roas"))
    _sc.step("teardown")  # the build's own objects are freed as it returns
    return {"mode": mode, "fetch": totals, "alerts_sent": len(alerts),
            "out": out_dir, "revenue": dashboard["kpis"]["revenue"]}


def main():
    # ⏱ The stage clock (admob_iq/stage_clock.py) only measures: data/build_profile.json.gz in the PRIVATE data dir,
    # written in the finally, so a build that crashes still leaves what it measured. It never fails the build.
    _sc.begin(imports=True)
    # 🩺 every "<step> skipped: <ErrorType>" line this build prints counts as a failed step (admob_iq/health.py): the
    # dashboard's red banner and the public log's health line — a step that fails on every build is never silent
    from . import health
    health.watch()
    data_dir, ok = "data", False
    try:
        result = build(data_dir=data_dir)
        ok = True
    finally:
        _sc.finish(data_dir, ok=ok)
        health.write_public(os.getenv("HEALTH_OUT") or None)
    print("build complete:", result)


if __name__ == "__main__":
    main()
