"""GA4 "👥 Active users" tab — the build step, called from uninstall_build.run_uninstall (one store in memory at a time).

  * load_state / save_state: this tab's PRIVATE state, data/ga4_uninstall/active_state.json = {v, eval, episodes,
    closed, portfolio_edge}. Its own file, not a key inside state.json: gu.load_state keeps only the keys of
    _state_default(), so refresh_all / mark_notified would drop it every hour (every build a "first evaluation").
  * market_prepass: which recent weeks moved eCPM the same way on most GA4 apps (from the revenue input only).
  * app_step: engine.active.evaluate for one app right after the uninstall evaluation (its detail read, never changed)
    → writes active_<key>.json.gz (deterministic, rewritten only on change) → the summary row.
  * finish: at the very end of run_uninstall — the portfolio edge, the state, stale files, the portfolio's daily file
    (active_portfolio.json.gz: every app's own daily arrays + their day-by-day sums, lazy — the summary gets only a
    pointer), then dashboard["active"] LAST. On any failure dashboard["active"] is removed and ONE line is printed:
    "ga4 active skipped: <ExcName>". The daily file alone failing costs only that file ("portfolio": null and ONE line,
    "ga4 active portfolio skipped: <ExcName>").
  * mark_notified_active: after send_alerts, like uninstall_build.mark_notified, over this tab's episodes.

PRIVACY: nothing here prints except that one error-type line; the counts line is build_static's (log_line).
"""

import copy
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

from .db import write_gz_stable, write_json_gz_stable
from .engine import active as act
from .engine import impact as imp
from .fetch import ga4_uninstall as gu

STATE = "active_state.json"
PREFIX = "active_"
FILE_RE = re.compile(r"^active_[0-9a-f]{12}\.json\.gz$")
PORT_FILE = "active_portfolio.json.gz"          # the All-apps "📅 Daily" series (never matches FILE_RE)
CC_FILE = "active_cc_%s.json.gz"                # … and the Overview row's file of one country (country_step)
CC_RE = re.compile(r"^active_cc_[A-Z]{2}\.json\.gz$")
CC_SHORT, CC_FEW = 0.97, 5                      # under this share (and by that many users or more) a read is short


def _default():
    return {"v": 1, "eval": {}, "episodes": {}, "closed": [], "portfolio_edge": None}


def state_path(data_dir):
    return os.path.join(data_dir, gu.DIR, STATE)


def _ep_ok(e):
    return isinstance(e, dict) and isinstance(e.get("app_id"), str) and isinstance(e.get("family"), str) \
        and isinstance(e.get("last"), dict) and isinstance(e.get("dir"), str) and isinstance(e.get("id"), str)


def load_state(data_dir):
    """The private Active state; a default on a missing or broken file — never crashes. A malformed entry inside it
    (an episode / closed entry / app evaluation that is not what this code writes) is dropped, so the next save heals
    the file instead of breaking every run."""
    st = _default()
    try:
        with open(state_path(data_dir), encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            for k, v in raw.items():
                if k in st and (st[k] is None or isinstance(v, type(st[k]))):
                    st[k] = v
    except Exception:
        pass
    st["eval"] = {k: v for k, v in st["eval"].items() if isinstance(k, str) and isinstance(v, dict)}
    st["episodes"] = {k: v for k, v in st["episodes"].items() if isinstance(k, str) and _ep_ok(v)}
    st["closed"] = [e for e in st["closed"] if _ep_ok(e)]
    if st["portfolio_edge"] is not None and not isinstance(st["portfolio_edge"], str):
        st["portfolio_edge"] = None
    return st


def save_state(data_dir, st):
    """Sorted JSON, written only when it changed (like gu.save_state). → True when written."""
    path = state_path(data_dir)
    text = json.dumps(st, ensure_ascii=False, sort_keys=True, indent=1)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    return True


def cfg_from(s, ucfg=None):
    """The settings the engine reads."""
    return {"retention_changed": (s or {}).get("ga4_retention_changed"), "retcc": bool((s or {}).get("ga4_retcc")),
            "late_un": (ucfg or {}).get("late_days", 7)}


def market_prepass(revenue, apps, app_revenue):
    """Every GA4 app's AdMob revenue → engine.active.market, or None (on any failure: the rows carry no tag)."""
    try:
        if not revenue:
            return None
        revs = []
        for a in apps:
            if a.get("same_as"):
                continue
            r = app_revenue(revenue, a, apps)
            if r and r.get("days"):
                revs.append(r["days"])
        return act.market(revs, revenue.get("till") or max(max(d) for d in revs))
    except Exception:
        return None


def snapshot(st, aid):
    """This app's Active state as it was (restore_app puts it back when its step fails)."""
    return (json.dumps((st.get("eval") or {}).get(aid), sort_keys=True),
            copy.deepcopy({k: e for k, e in (st.get("episodes") or {}).items() if e.get("app_id") == aid}),
            copy.deepcopy([e for e in st.get("closed") or [] if e.get("app_id") == aid]))


def drop_app(st, aid):
    """Forget one app's Active state (its next evaluation is a first one: seeded, never a flood)."""
    st.setdefault("eval", {}).pop(aid, None)
    st["episodes"] = {k: e for k, e in (st.get("episodes") or {}).items()
                      if not (isinstance(e, dict) and e.get("app_id") == aid)}
    st["closed"] = [e for e in st.get("closed") or [] if not (isinstance(e, dict) and e.get("app_id") == aid)]


def restore_app(st, aid, snap):
    if snap is None:                                 # the snapshot itself failed: nothing to put back
        drop_app(st, aid)
        return
    ev, eps, closed = snap
    ev = json.loads(ev)
    if ev is None:
        st.setdefault("eval", {}).pop(aid, None)
    else:
        st.setdefault("eval", {})[aid] = ev
    st["episodes"] = dict({k: e for k, e in (st.get("episodes") or {}).items() if e.get("app_id") != aid}, **eps)
    st["closed"] = [e for e in st.get("closed") or [] if e.get("app_id") != aid] + closed


def _sig(obj):
    return hashlib.sha1(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                        .encode("utf-8")).hexdigest()[:12]


def app_step(store, a, udet, key, st, now_iso, rev, market, stale, outdated, cfg, out_dir):
    """One app: evaluate, write its lazy file, → its summary row (with its alerts under "_alerts", taken off by
    finish)."""
    detail, row = act.evaluate(store, a["app_id"], a["app_name"], st, now_iso, udet, key, rev, market, stale=stale,
                               outdated=outdated, late_un=cfg.get("late_un", 7), cfg=cfg)
    name = PREFIX + key + ".json.gz"
    write_json_gz_stable(os.path.join(out_dir, name), detail)
    row.update(file=name, sig=_sig(detail))
    try:                                             # its slice of the All-apps daily series (a failure costs only
        row["_port"] = act.portfolio_part(detail)    # that slice: the app is listed as missing there)
    except Exception:
        row["_port"] = False
    row["_alerts"] = detail["changes"]["open"]
    row["_ret_from"] = detail["edges"]["ret_from"] if detail["edges"]["ret_state"] == "found" else None
    try:                                             # the All-apps lists (SPEC_SIMPLIFY; shown only — a failure costs
        row["_info"], row["_closed"] = act.compact_info(detail), act.recent_closed(detail)   # them, never the app)
    except Exception:
        row["_info"], row["_closed"] = [], []
    return row


def error_row(a, key):
    """The row of an app whose Active step failed (its Active state as before): shown as an error card."""
    return {"app_id": a["app_id"], "app": a["app_name"], "key": key, "file": None, "sig": None, "status": "error",
            "data_till": None, "settled_till": None, "stale": False, "stage": None, "launch_day": None, "ready": False,
            "edges": None, "win": None, "m": {}, "ctx": None, "latest": None,
            "alerts": {"warning": 0, "watch": 0, "good": 0},
            "summary": {"kind": "error", "text": "Is app ka Active users hisaab abhi nahi ban paya — agle run me phir try hoga"}}


def consts(cfg):
    out = dict(act.CONSTS)
    if act.ALERT_POLICY:                             # the alert policy's own constants (only when it gates the alerts)
        out.update(policy=dict(act.POLICY_CONSTS))
    rc = act.retention_date(cfg.get("retention_changed"))
    out.update(retention_changed=rc.isoformat() if rc else None, impact=dict(imp.CONSTS))
    return out


def country_step(out_dir, data_dir, parts):
    """🌍 The Overview row by country (owner, 28 Dec 2026), from fetch.ga4_retcc's store → one lazy file a country,
    active_cc_<CC>.json.gz = {"v", "cc", "apps": [{app_id, start (its first day with a user from there), data_till, a1,
    new, d1, d7, d14, d30, d45, d60}]} with the 📅 Daily file's rules: one value a day from `start`, dN = that INSTALL
    day's users back on day N, 0 = nobody, null = not known (a day not read, or read while GA4 was still filling it; an
    install day without usable return data). No money in it: AdMob's own revenue by country is on the page already.
    Each app's slice (parts) gets d45 / d60 (every country: GA4's whole read) and "cc" = {country: users a day, its last
    30 days}. When GA4 names a country for under CC_SHORT of a day's returning users (its "(other)" row: the same share is
    missing in every country, measured) or answers the country read from a part of the users (F_SMP, the biggest app: GA4's
    own scaling is a few % off either way), that day's named users are scaled by whole ÷ named and so carry a fraction:
    the page marks them "≈". While an app's history is still being read (the newest days first) its slice says from which
    day it is here ("cc_from"), and its days before that are null in every country.
    → (the files written, one hash over them)."""
    from .fetch import ga4_retcc as rc
    files, add = {}, []
    for p in parts:
        (days, frm), t0, a1, d1 = rc.load_days(data_dir, p["key"]), act._d(p["start"]), p["a1"], p["d1"]
        half, recs = bool(frm and frm > p["start"]), []
        for i in range(min(len(a1), (act._d(p["data_till"]) - t0).days + 1)):
            r = days.get(act._iso(t0 + timedelta(days=i)))
            recs.append(r if r and a1[i] and rc.users(r) >= CC_SHORT * a1[i] else None)
        while recs and not recs[-1]:
            recs.pop()
        if not recs:
            continue
        n = len(recs)
        day0 = [r and 0 for r in recs]                                  # a day read: 0 until somebody is in it
        back0 = [[None if j >= len(d1) or d1[j] is None else day0[j + a] for j in range(n - a)] for a in rc.AGES]
        # users: {cc: {day: [active, new]}} · back: {cc: [(age's place, install day, users)]}
        whole, users, back = [b[:] for b in back0], {}, {}
        for i, r in enumerate(recs):
            for cc, v in (r["u"].items() if r else ()):
                users.setdefault(cc, {})[i] = v
            for k, a in enumerate(rc.AGES):
                j = i - a
                if not r or j < 0 or back0[k][j] is None:
                    continue
                named = sum(v[k] for v in r["c"].values())
                w = r["w"][k] or named                                  # (a whole 0 beside users of its countries: not read)
                whole[k][j] = w
                x = w / named if named and (r["f"] & rc.gcu.F_SMP or named < CC_SHORT * w and w - named >= CC_FEW) else 1
                if not named and w >= CC_FEW:                           # nobody named at all: no country has a number
                    back0[k][j] = None
                for cc, v in r["c"].items():
                    if v[k]:
                        back.setdefault(cc, []).append((k, j, v[k] if x == 1 else round(v[k] * x, 2)))
        cc_n = {}
        for cc in sorted(c for c in users if CC_RE.match(CC_FILE % c)):
            u, f = users[cc], min((i for i, v in users[cc].items() if v[0]), default=None)
            if f is None:
                continue
            f = 0 if half else f                                        # (null before frm: users are there, not read yet)
            a1c, new, bk = day0[f:], day0[f:], [b[f:] for b in back0]
            for i, v in u.items():
                if i >= f:
                    a1c[i - f], new[i - f] = v
            for k, j, v in back.get(cc, ()):
                if j >= f:
                    bk[k][j - f] = v
            files.setdefault(cc, []).append(json.dumps(dict(
                {"d%d" % a: bk[k] for k, a in enumerate(rc.AGES)}, app_id=p["app_id"], a1=a1c, new=new,
                start=act._iso(t0 + timedelta(days=f)), data_till=act._iso(t0 + timedelta(days=n - 1))),
                separators=(",", ":"), sort_keys=True))
            cc_n[cc] = round(sum(v or 0 for v in a1c[-30:]) / sum(v is not None for v in day0[-30:]), 1)
        add.append((p, dict({"d45": whole[4], "d60": whole[5], "cc": cc_n}, **({"cc_from": frm} if half else {}))))
    sig = hashlib.sha1()
    for cc, rows in sorted(files.items()):
        raw = ('{"apps":[%s],"cc":"%s","v":1}' % (",".join(rows), cc)).encode("utf-8")
        write_gz_stable(os.path.join(out_dir, CC_FILE % cc), raw)
        sig.update(raw)
    for p, d in add:
        p.update(d)
    return {CC_FILE % cc for cc in files}, sig.hexdigest()[:12]


def portfolio_step(out_dir, parts, data_dir=None):
    """The All-apps daily series → active_portfolio.json.gz (deterministic, rewritten only on change) → the pointer for
    dashboard["active"]["portfolio"] = {file, sig, from, to, days, apps, missing, settled_till}. parts = [(row, its
    slice: a dict, None = no day with active users, False = the slice failed)]. Never raises: on a failure the old file
    is removed (a stale series never ships), ONE error-type line is printed and the pointer is None."""
    keep, cc_sig = set(), None
    try:                                             # a failure here costs the country filter and Day 45 / 60, no more
        if data_dir:
            keep, cc_sig = country_step(out_dir, data_dir, [p for _, p in parts if p])
    except Exception as e:
        print("ga4 active countries skipped: %s" % type(e).__name__, file=sys.stderr)
    for f in os.listdir(out_dir):
        if CC_RE.match(f) and f not in keep:
            os.remove(os.path.join(out_dir, f))
    try:
        miss = [{"app_id": r.get("app_id"), "app": r.get("app"),
                 "why": "no_data" if p is None and r.get("status") == "ok" else "error"} for r, p in parts if not p]
        body = act.portfolio([p for _, p in parts if p], miss)
        if keep:
            body["cc_sig"] = cc_sig                  # in the pointer's sig too: new country files = a new address for all
        write_json_gz_stable(os.path.join(out_dir, PORT_FILE), body)
        return {"file": PORT_FILE, "sig": _sig(body), "from": body["from"], "to": body["to"],
                "days": len((body["total"] or {}).get("n") or []), "apps": len(body["apps"]), "missing": len(miss),
                "settled_till": body["settled_till"]}
    except Exception as e:
        try:
            os.remove(os.path.join(out_dir, PORT_FILE))
        except OSError:
            pass
        print("ga4 active portfolio skipped: %s" % type(e).__name__, file=sys.stderr)
        return None


def finish(dashboard, out_dir, rows, market, st, data_dir, no_ga4, cfg, status=None):
    """The end of the step: portfolio edge + state saved, stale files removed, the All-apps daily file, then
    dashboard["active"] LAST. Never raises: a failure removes dashboard["active"] and prints the error type only.
    info / closed (SPEC_SIMPLIFY): every app's compact info rows (engine compact_info: ≤ 5 per app, ≤ 90 days) and its
    alerts closed in the last 7 days (recent_closed), so the All-apps lists never depend on the opened per-app files."""
    try:
        parts = [(r, r.pop("_port", None)) for r in rows]
        alerts = act.sort_alerts([al for r in rows for al in r.pop("_alerts", [])])
        edges = sorted(r.pop("_ret_from") for r in rows if r.get("_ret_from"))
        info = [x for r in rows for x in r.pop("_info", None) or []]            # rows keep their app order
        closed = act.sort_closed([a for r in rows for a in r.pop("_closed", None) or []])
        for r in rows:
            r.pop("_alerts", None)
            r.pop("_ret_from", None)
            r.pop("_info", None)
            r.pop("_closed", None)
        st["portfolio_edge"] = edges[len(edges) // 2] if edges else st.get("portfolio_edge")
        save_state(data_dir, st)
        keep = {r["file"] for r in rows if r.get("file")}
        for f in os.listdir(out_dir):
            if FILE_RE.match(f) and f not in keep:
                try:
                    os.remove(os.path.join(out_dir, f))
                except OSError:
                    pass
        c = consts(cfg)
        ok = [r for r in rows if r["status"] == "ok"]
        cnt = {"apps": len(rows), "ready": sum(1 for r in ok if r["ready"]),
               "low": sum(1 for r in ok if not r["ready"]), "stale": sum(1 for r in ok if r["stale"]),
               "errors": len(rows) - len(ok),
               "ret": dict.fromkeys(("wait", "searching", "found", "whole", "unverified"), 0),
               "usage": dict.fromkeys(("wait", "ok", "partial"), 0),
               "revenue": dict.fromkeys(("ok", "partial", "none"), 0)}
        for r in ok:
            cnt["ret"][r["edges"]["ret_state"]] += 1
            cnt["usage"][r["edges"]["usage_state"]] += 1
            cnt["revenue"][r["edges"]["rev_state"]] += 1
        ac = {"warning": 0, "watch": 0, "good": 0}
        for al in alerts:
            if not al.get("linked"):                   # the same change as an open Update impact alert: counted
                ac[al["severity"]] = ac.get(al["severity"], 0) + 1   # there (the Alerts badge counts it once)
        till = sorted(r["data_till"] for r in ok)
        stl = sorted(r["settled_till"] for r in ok)
        if not rows:
            stt = "error"
        elif ok and all(r["stale"] for r in ok):
            stt = "stale"
        elif len(ok) < len(rows) or status == "partial":
            stt = "partial"
        else:
            stt = "ok"
        asset_v = hashlib.sha1(json.dumps({"sigs": sorted(r["sig"] or "" for r in rows), "consts": c},
                                          sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]
        out = {"v": 1, "status": stt, "asset_v": asset_v,
               "data_till_min": till[0] if till else None, "data_till_max": till[-1] if till else None,
               "settled_till_min": stl[0] if stl else None, "settled_till_max": stl[-1] if stl else None,
               "counts": cnt, "consts": c, "market": market or {"weeks": [], "latest": None},
               "alerts": alerts, "alert_counts": ac, "info": info, "closed": closed,
               "no_ga4": [{"app_id": n["app_id"], "app": n["app"], "text": n["text"]} for n in no_ga4 or []],
               "portfolio": portfolio_step(out_dir, parts, data_dir if cfg.get("retcc") else None), "apps": rows}
        dashboard["active"] = out
    except Exception as e:
        dashboard.pop("active", None)
        print("ga4 active skipped: %s" % type(e).__name__, file=sys.stderr)


def mark_notified_active(data_dir, summary, dry, now=None, ids=None):
    """After send_alerts: the Active alerts that were due and went out (`ids` = build_static.uninstall_delivered; None =
    all of them) are sent — or, in a dry run, counted as sent — and never sent again for the same episode."""
    due = {a["id"] for a in (summary or {}).get("alerts") or [] if a.get("notify")}
    ids = due if ids is None else due & set(ids)
    if not ids:
        return 0
    now_iso = gu._now_iso(now or datetime.now(timezone.utc))
    st = load_state(data_dir)
    n = 0
    for ep in st["episodes"].values():
        if ep.get("id") in ids and ep.get("notified_at") is None:
            ep["notified_at"], ep["notified_dry"] = now_iso, bool(dry)
            n += 1
    save_state(data_dir, st)
    return n


def log_line(summary):
    """The public build log's ONE Active line — counts only (no names, ids, packages or dates)."""
    c = summary["counts"]
    r = c["ret"]
    al = summary["alerts"]
    return ("ga4 active: apps %d, ready %d, low data %d, return data %d (edge found %d, searching %d, waiting %d, "
            "unverified %d), sessions data %d, revenue %d, open alerts %d (new %d), market-wide %s, errors %d"
            % (c["apps"], c["ready"], c["low"], r["found"] + r["whole"] + r["searching"] + r["unverified"],
               r["found"] + r["whole"], r["searching"], r["wait"], r["unverified"],
               c["usage"]["ok"] + c["usage"]["partial"], c["revenue"]["ok"] + c["revenue"]["partial"], len(al),
               sum(1 for a in al if a.get("notify")), "yes" if (summary.get("market") or {}).get("latest") else "no",
               c["errors"]))
