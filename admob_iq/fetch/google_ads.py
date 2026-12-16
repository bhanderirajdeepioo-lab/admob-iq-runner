"""Google Ads (MCC) marketing-spend fetch for ROAS — app-campaign cost per app, per day.

Uses the Google Ads REST API (v17) with an OAuth refresh token (adwords scope) + a developer token.
Everything is OPTIONAL and best-effort: if the three GOOGLE_ADS_* secrets aren't set (or a call
fails), fetch_app_spend returns None and the ROAS screen just shows a setup hint. This is a SEPARATE
API from AdMob — it never touches or risks the AdMob reporting pull.

Join key: App campaigns carry campaign.app_campaign_setting.app_id = the app's STORE id (Play
package or App Store numeric) — the same store_id AdMob's accounts.apps.list returns — so spend
lines up against AdMob revenue per app. Spend is converted to USD (AdMob's currency) so ROAS is
apples-to-apples; the source currency + FX used are reported for transparency.
"""

import os
import sys

from . import connect_root

# Google Ads API version. Google sunsets each version ~1 year after release; after that EVERY call
# 404s (empty body). If ROAS suddenly starts 404-ing, bump this to a current version — see
# https://developers.google.com/google-ads/api/docs/release-notes
API_VERSION = "v24"                    # supported as of 2026 (v25 is newest); v17 was sunset → 404
_BASE = "https://googleads.googleapis.com/%s" % API_VERSION
# offline fallback rates (→USD) if the free FX endpoint is unreachable; only used when != USD
# Last-resort rates if BOTH frankfurter hosts are unreachable — kept close to live so a rare miss
# doesn't skew the dashboard (INR 0.0105 ≈ ₹95/USD, matching the live rate; refresh if it drifts).
_FX_FALLBACK = {"USD": 1.0, "INR": 0.0105, "EUR": 1.08, "GBP": 1.27, "AUD": 0.66,
                "CAD": 0.73, "JPY": 0.0065, "BRL": 0.18, "AED": 0.27, "SGD": 0.74}


def _norm_store(app_id):
    """Google Ads app_id → bare store id (strip whitespace and any 'N:' platform prefix)."""
    s = str(app_id or "").strip()
    if len(s) > 2 and s[1] == ":" and s[0].isdigit():
        s = s[2:]
    return s


def _access_token(client_id, client_secret, refresh_token, product="ads"):
    got = connect_root.access(product, refresh_token)       # the root build on Connect (connect_root); None: as before
    if got:
        return got[0]
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    creds = Credentials(token=None, refresh_token=refresh_token,
                        token_uri=os.getenv("GOOGLE_TOKEN_URI") or "https://oauth2.googleapis.com/token",
                        client_id=client_id, client_secret=client_secret)
    creds.refresh(Request())
    return creds.token


def _ads_err(r):
    """Pull the SPECIFIC Google Ads errorCode + message out of a failed response body (so the UI shows
    'authorizationError=USER_PERMISSION_DENIED — ...' instead of a truncated JSON blob). Falls back to raw text."""
    try:
        j = r.json()
        j = j[0] if isinstance(j, list) else j
        err = (j or {}).get("error") or {}
        for d in (err.get("details") or []):
            for ge in (d.get("errors") or []):
                ec = ge.get("errorCode") or {}
                name = "; ".join("%s=%s" % (k, v) for k, v in ec.items() if v) or "GoogleAdsError"
                return ("%s — %s" % (name, ge.get("message") or err.get("message") or ""))[:600]
        if err:
            return ("%s: %s" % (err.get("status") or err.get("code") or "?", err.get("message") or ""))[:600]
    except Exception:
        pass
    return (r.text or "")[:500]


def _search(customer_id, login_customer_id, dev_token, access_token, query):
    """POST googleAds:searchStream → flat list of result rows."""
    import requests
    access_token = connect_root.live(access_token)          # after an Ads fall-back: the GitHub token
    url = "%s/customers/%s/googleAds:searchStream" % (_BASE, customer_id)
    headers = {"Authorization": "Bearer %s" % access_token, "developer-token": dev_token,
               "login-customer-id": login_customer_id, "Content-Type": "application/json"}
    if not dev_token or connect_root.ours("ads", access_token):   # a partner build / a Connect token: none (LD9)
        del headers["developer-token"]
    r = requests.post(url, headers=headers, json={"query": query}, timeout=60)
    if r.status_code in (401, 429):                 # a Connect token refused (gone, the project's quota): GitHub now
        alt = connect_root.drop("ads", access_token)
        if alt:
            return _search(customer_id, login_customer_id, dev_token, alt, query)
    if not r.ok:                                    # surface the SPECIFIC Google Ads error (helps diagnose)
        raise RuntimeError("HTTP %s: %s" % (r.status_code, _ads_err(r)))
    out = []
    for batch in (r.json() or []):
        out.extend(batch.get("results") or [])
    return out


ACCOUNT_TZ = set()       # every account time zone NAME a roster read returned (this process): tz_check loads each one


def _child_accounts(login_customer_id, dev_token, access_token, managers=False):
    """Non-manager client accounts under the MCC (id + currency + descriptive name). The name lets
    the UI show which Google Ads account each campaign's spend comes from (user's rule: 1 account =
    1 app), so a campaign pointing at the wrong app's store id is easy to spot.
    Also the account's time zone ("tz", e.g. "Asia/Calcutta"): Google Ads report days (segments.date)
    are days in THAT zone. If Google ever refuses the query with time_zone, the roster is asked once
    more without it (and the accounts carry no "tz" key) — spend never depends on the new field. managers=True (D16's
    roster only) also lists each manager as {"id", "manager": True}, so a login another login lists is not read again."""
    q = ("SELECT customer_client.id, customer_client.currency_code, customer_client.descriptive_name, "
         "customer_client.manager%s FROM customer_client")
    try:
        rows, with_tz = _search(login_customer_id, login_customer_id, dev_token, access_token,
                                q % ", customer_client.time_zone"), True
    except Exception:
        rows, with_tz = _search(login_customer_id, login_customer_id, dev_token, access_token, q % ""), False
    out = []
    for row in rows:
        cc = row.get("customerClient") or {}
        if cc.get("manager"):
            if managers:
                out.append({"id": str(cc.get("id")), "manager": True})
            continue                                  # skip nested managers
        a = {"id": str(cc.get("id")), "currency": cc.get("currencyCode") or "USD",
             "name": cc.get("descriptiveName") or ""}
        if with_tz:
            a["tz"] = cc.get("timeZone") or None
            if a["tz"]:
                ACCOUNT_TZ.add(a["tz"])
        out.append(a)
    return out


# ── D16: a partner build with several Google Ads logins ───────────────────────────────────────────────

def ads_logins(s):
    """GOOGLE_ADS_LOGINS (the partner manifest: [{"login_customer_id", "refresh_token"}]) → [(login id, refresh
    token)]: the well-formed ones, each login id once, in order. A malformed list or entry is left out with a health
    line — the build then keeps its one login (GOOGLE_ADS_LOGIN_CUSTOMER_ID). Never prints a value."""
    return _logins_json(s.get("google_ads_logins") or "", "google ads logins")


def _logins_json(raw, what):
    """A manifest's login list (JSON [{"login_customer_id", "refresh_token"}]) → [(login id, refresh token)], as
    ads_logins says; `what` names its health line. Never prints a value."""
    import json
    import re
    try:
        got = json.loads(raw) if raw else []
        if not isinstance(got, list):
            raise ValueError("not a list")
    except ValueError as e:
        print("%s skipped: %s" % (what, type(e).__name__), file=sys.stderr)
        return []
    out, bad = [], 0
    for x in got:
        login = str(x.get("login_customer_id") or "").replace("-", "") if isinstance(x, dict) else ""
        rt = x.get("refresh_token") if isinstance(x, dict) else None
        if not (re.fullmatch(r"[0-9]{1,12}", login) and isinstance(rt, str) and rt):
            bad += 1
        elif all(login != o for o, _ in out):
            out.append((login, rt))
    if bad:
        print("%s skipped: ValueError" % what, file=sys.stderr)
    return out


# ── D26: the owner's Google Ads (MCC) in a partner build ──────────────────────────────────────────────────────────

OWNER_SEEN = set()   # this process: each owner login + each account its rosters listed, not a partner's own (site guard)
OWN_SEEN = set()     # this process: each account a partner's own login listed (never the site guard's)
_OWNER_CAMPS = {}    # (owner login, account, apps) → the account's campaign ids of those apps (asked once a process)
Q_OWNER_CAMPS = ("SELECT campaign.id, campaign.app_campaign_setting.app_id FROM campaign "
                 "WHERE campaign.app_campaign_setting.app_id != ''")


def owner_apps(s):
    """GOOGLE_ADS_OWNER_APPS (the manifest's ads_apps: the partner's Android packages) → frozenset."""
    return frozenset(p.strip() for p in str(s.get("google_ads_owner_apps") or "").split(",") if p.strip())


def owner_logins(s, own=None):
    """D26: GOOGLE_ADS_OWNER_LOGINS (the manifest's ads_owner: the owner's Google Ads lines, read only) → [(login id,
    refresh token)] in a partner build with apps; a login the partner's own lines give stays theirs (left out here).
    Every other build: []."""
    if not (s.get("partner_build") and owner_apps(s)):
        return []
    mine = {login for login, _ in (ads_logins(s) if own is None else own)}
    mine.add(str(s.get("google_ads_login_customer_id") or ""))
    return [x for x in _logins_json(s.get("google_ads_owner_logins") or "", "google ads owner logins")
            if x[0] not in mine]


def owner_on(s):
    """D26: this partner build reads the owner's Google Ads (its gates pass without a login of its own)."""
    return bool(owner_logins(s))


def owner_health(s):
    """D26: a partner build's lines about the owner's Google Ads (once, before the spend step): apps another company's
    AdMob lists too (the Worker left them out: whose campaigns they are can't be told), and no owner line this run
    because another company's apps could not be read (fail closed: the Worker cannot tell which are shared). Every
    other build: no line. (An owner account the spend cache read and this run did not: owner_hold's line.)"""
    if not s.get("partner_build"):
        return
    try:
        left = int(s.get("google_ads_owner_left") or 0)
    except ValueError:
        left = 0
    if left > 0:                       # the count in the line's name: the page's banner shows names only (health.py)
        print("google ads owner %d shared apps skipped: SharedApp" % left, file=sys.stderr)
    if str(s.get("google_ads_owner_unread") or "") == "1":
        print("google ads owner apps skipped: OtherAppsUnread", file=sys.stderr)


OWNER_HOLD_DAYS = 14   # D26: the most days a partner build holds the stores of an owner account it reads no more
ASKED = set()          # this process: every account the latest spend read asked (fetch_app_spend; owner_hold)
NAMES = {}             # this process: the name each of them has in Google Ads now


def owner_hold(s, cached, fresh, today, ok_till):
    """D26: the accounts the partner's spend cache read through the owner's Google Ads that this spend read did not ask
    (ASKED) — their owner line gone (disconnected, a dead token, no owner line this run), their login failing, the
    account out of the owner's MCC → (cached, fresh) for merge_spend. The cache's "owner_road" (merge_spend keeps it)
    holds each such account's first day not read ("gone") and, per store, the last day of an account let go ("kept").
    Held for OWNER_HOLD_DAYS from that first day, with the line "google ads owner mcc skipped: OwnerRoadHeld": they
    count as a login left out (D16 "seen") — merge_spend keeps their stores' days and campaigns (held_till: later days
    "not in yet") and their D0 waits, never a day fixed or a window cut without them (its number never drops to this
    read's part: only goes up, as below). Nothing read at all (no Google Ads
    of its own): an error, so merge_spend keeps the cache and no day counts as read; their stores' held_till goes into
    it (as merge_spend's own), so the read once the road is open again reaches back to it (refetch_from).
    Then the road counts as closed (plan: owner line gone → nothing): their campaigns leave the cache and the read goes
    in, but a let-go store's days up to its "kept" day only go up, in this read and every later one (merge_spend's
    keep_before rule, its D0 too; a read comes in the cache's own currency: spend_base): its history keeps the part
    the owner's account had in it. shortcut: a part billed in another currency comes converted at each read's rate,
    so on those days (and a held store's D0) a higher number from an FX move up stays for good (as keep_before's).
    Its later days and waiting D0 take what the read has and are fixed as any store's (a store both roads ran: the
    partner's own part; one only the owner ran: 0.0 where a cost day has no D0). An owner-only partner: no Google Ads
    (the setup hint); its cache file stays as the hold left it, so its road back reads from held_till and fixes the D0
    waiting there.
    The record keeps each account let go ("let"); one asked again whose campaigns come (its login works again, it is
    back in the MCC, or the partner's own login now reaches it) leaves it, and its stores' D0 is fixed once more (N2:
    the cache's d1_refix) — with its part again, never lower, no false drift (a login taken out comes back new to the
    cache: a read from the start + N2).
    shortcut: an account let go comes back over the usual window: its stores' days before it keep the numbers they
    had while it was let go (both without its part), so their D0 ROAS stays as it was; a read from the start if a
    partner ever needs those days.
    Every account the cache read through the owner joins OWNER_SEEN (the site guard), read this run or not, and its
    cached campaigns take the name it has now (NAMES; by _blank, as the partner's own login gives it raw): merge_spend
    keeps them for a store this read has no campaign of.
    Every other build, a cache without such campaigns or record, a failed read: (cached, fresh) as they are."""
    if not s.get("partner_build") or not isinstance(cached, dict):
        return cached, fresh
    camps = cached.get("campaigns") if isinstance(cached.get("campaigns"), dict) else {}
    road = {}                                            # an account read through the owner → its stores
    for sid, cc in camps.items():
        for c in _d0_list(cc):
            if isinstance(c, dict) and c.get("via") and c.get("account"):
                road.setdefault(str(c["account"]), set()).add(sid)
                c["account_name"] = _blank({"name": NAMES.get(str(c["account"])) or c.get("account_name") or ""})["name"]
    OWNER_SEEN.update(road)                              # the site guard looks for them too (a partner's own aside)
    if (fresh or {}).get("error"):
        return cached, fresh
    rec = cached.get("owner_road") if isinstance(cached.get("owner_road"), dict) else {}
    was, kept, let = ({k: v for k, v in rec[x].items() if _d0_date(v)} if isinstance(rec.get(x), dict) else {}
                      for x in ("gone", "kept", "let"))
    from datetime import timedelta
    cut = (today - timedelta(days=OWNER_HOLD_DAYS)).isoformat()
    gone = {a: was.get(a) or today.isoformat() for a in set(road) - ASKED}   # its first day not read
    shut = {a for a, d in gone.items() if d < cut}
    for a in shut:
        for sid in road[a]:
            kept[sid] = max(kept.get(sid, ""), gone[a])
    held = set(gone) - shut
    fc = fresh.get("campaigns") if isinstance(fresh, dict) and isinstance(fresh.get("campaigns"), dict) else {}
    bad = {str(a) for a in _d0_list((fresh or {}).get("failed"))}             # asked, but its campaigns did not come
    back = {a for a in let if a in ASKED and a not in bad}                   # a let-go account read again
    let = {**{a: d for a, d in let.items() if a not in back}, **{a: gone[a] for a in shut}}
    now = {k: v for k, v in (("gone", {a: gone[a] for a in sorted(held)}), ("kept", kept), ("let", let)) if v}
    if now != rec:
        cached = dict(cached, owner_road=now) if now else {k: v for k, v in cached.items() if k != "owner_road"}
    redo = {sid for sid, cc in fc.items() for c in _d0_list(cc)    # through any login (the partner's own too)
            if isinstance(c, dict) and str(c.get("account")) in back}
    if redo:                                            # N2 (_d0_refix takes the cache's d1_refix): its part again
        cached = dict(cached, d1_refix=sorted({x for x in _d0_list(cached.get("d1_refix")) if isinstance(x, str)} | redo))
    if shut:
        print("roas: the owner road closed for %d accounts (no read for over %d days): their campaigns leave the cache"
              % (len(shut), OWNER_HOLD_DAYS), file=sys.stderr)

        def open_only(cc):
            return [c for c in cc if not (isinstance(c, dict) and c.get("via") and str(c.get("account")) in shut)] \
                if isinstance(cc, list) else cc
        cached = dict(cached, campaigns={sid: v for sid, v in ((sid, open_only(cc)) for sid, cc in camps.items())
                                         if v != []})
    ccy = cached.get("currency_src") or "USD"
    wait = {sid: today.isoformat() for a in held for sid in road[a]}   # a held store's D0 waits at its higher number
    if (kept or wait) and isinstance(fresh, dict) and (fresh.get("currency_src") or ccy) == ccy:
        fresh = dict(fresh, **{k: _kept_up(cached.get(k), fresh[k], {**kept, **wait} if k == "convval_day1" else kept)
                               for k in ("daily", "installs", "convval", "convval_day1") if k in fresh})
    if not held:
        return cached, fresh
    print("google ads owner mcc skipped: OwnerRoadHeld", file=sys.stderr)
    if fresh is None:
        ht = cached.get("held_till") if isinstance(cached.get("held_till"), dict) else {}
        daily = cached.get("daily") if isinstance(cached.get("daily"), dict) else {}
        last = _d0_date(ok_till) or max((d for dd in daily.values() if isinstance(dd, dict) for d in dd if _d0_date(d)),
                                        default=today.isoformat())   # no record of a read (lost): the cache's last day
        return dict(cached, held_till={**ht, **{sid: ht.get(sid) or last for a in held for sid in road[a]}}), \
            {"error": "owner road closed this run"}
    if fresh.get("seen") is not None:                    # a login left out (D16): the accounts this read asked, as is
        return cached, fresh
    return cached, dict(fresh, seen=sorted(set().union(*_d0_owners(cached["campaigns"]).values()) - held))


def _kept_up(cd, fd, kept):
    """owner_hold: this read's {store: {date: value}} without each day up to its store's "kept" day that the cache holds
    higher (it only goes up: merge_spend's keep_before rule)."""
    if not isinstance(cd, dict) or not isinstance(fd, dict):
        return fd
    return {sid: {d: v for d, v in dd.items()
                  if not (isinstance(d, str) and d <= kept[sid] and isinstance(cd.get(sid), dict) and d in cd[sid]
                          and _lower(v, cd[sid][d]))} if sid in kept and isinstance(dd, dict) else dd
            for sid, dd in fd.items()}


def _owner_cache_path():
    return os.getenv("GADS_OWNER_CACHE") or os.path.join("data", "gads_owner.json")


def _owner_known(apps, day):
    """The partner's private cache (data/gads_owner.json: the data repo, never the site): which owner accounts ran the
    partner's apps when asked on `day`. Another day, other apps, none yet or unreadable → {} (every account is asked)."""
    import json
    try:
        with open(_owner_cache_path(), encoding="utf-8") as f:
            c = json.load(f)
        if c.get("day") == day and c.get("apps") == sorted(apps) and isinstance(c.get("has"), dict):
            return {str(k): bool(v) for k, v in c["has"].items()}
    except Exception:
        pass
    return {}


def _owner_keep(apps, day, known):
    import json
    p = _owner_cache_path()
    try:
        if os.path.dirname(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"day": day, "apps": sorted(apps), "has": dict(sorted(known.items()))}, f)
        os.replace(p + ".tmp", p)
    except Exception as e:     # every build then asks every account again: the daily limit's line
        print("google ads owner cache skipped: %s" % type(e).__name__, file=sys.stderr)


def _is_manager(it):
    return bool(it.get("manager") or (it.get("customerClient") or {}).get("manager"))


def _no_ids(text):
    """`text` with "…" for every Google Ads id in it: 10 digits, plain or grouped (123-456-7890, 123 456 7890 …)."""
    import re
    return re.sub(r"(?<![0-9])[0-9]{3}[\W_]{0,3}[0-9]{3}[\W_]{0,3}[0-9]{4}(?![0-9])", "…", text)


def _blank(it):
    """An owner account's roster item: the spend read's keeps the account's name, which the partner's page shows (owner,
    14 Dec 2026), without an id written in it (the site guard would fail the build); a raw customer_client row (the
    country and archive rosters, which need no name) loses it."""
    if "customerClient" in it:
        return dict(it, customerClient={k: v for k, v in (it["customerClient"] or {}).items() if k != "descriptiveName"})
    return dict(it, name=_no_ids(it["name"]).strip(" -_…")) if "name" in it else it


def _keep(d, keys):
    return {k: d[k] for k in keys if k in d}


class Owner:
    """D26: the owner's logins of a partner build (Routes asks them after the partner's own). Their rosters keep only the
    accounts with a campaign of the partner's apps (each by _blank); every row an owner login's query returns passes
    rows() — the partner's campaigns only, fail closed. A campaign's apps come from its account's own answer
    (Q_OWNER_CAMPS, once a process). Holds no token."""

    def __init__(self, apps, ids, day=None):
        from datetime import datetime, timedelta, timezone
        self.apps, self.ids = apps, ids     # the partner's packages; the owner login ids
        # the partner builds' Google Ads calls share one daily limit (Explorer: 2,880 a day): which owner accounts run
        # the partner's apps is asked once a day (an account new to a roster at once), kept in the partner's cache. The
        # day is the website's (IST): the first run after IST midnight asks again, before an IST account's D0 of the
        # day before is fixed (its end + D0_LAG_HOURS), so a campaign started that day still counts in it
        self.day = day or (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
        self.known = _owner_known(apps, self.day)      # "login/account" → it ran the partner's apps when asked today

    def camps_of(self, login, tok, cust, search):
        """The account's campaign ids of the partner's apps. A cancelled account (CUSTOMER_NOT_ENABLED) has none; any
        other error raises (the login is left out, as a failed one: its accounts are not taken for empty)."""
        k = (login, str(cust), self.apps)
        if k not in _OWNER_CAMPS:
            try:
                rows = search(str(cust), login, None, tok, Q_OWNER_CAMPS)
            except Exception as e:
                if not _not_enabled(e):
                    raise
                rows = []
            _OWNER_CAMPS[k] = frozenset(_campaign_id(c) for c in ((r.get("campaign") or {}) for r in rows or [])
                                        if _norm_store((c.get("appCampaignSetting") or {}).get("appId")) in self.apps)
        return _OWNER_CAMPS[k]

    def roster(self, login, tok, items, key, seen, search):
        """An owner login's roster → its managers (a login another lists is not read again) + the accounts not `seen`
        (a partner's own login lists it: theirs) with a campaign of the partner's apps, each by _blank; order kept. An
        account is asked once a day (the partner's cache: self.known); the answers so far are kept even when one fails."""
        OWNER_SEEN.add(login)
        ask = []
        for it in items:
            cid = str(key(it) or "")
            if cid and cid not in seen:
                OWNER_SEEN.add(cid)
                if not _is_manager(it) and login + "/" + cid not in self.known:
                    ask.append(cid)
        try:
            for cid, camps, e in _per_account(ask, lambda c: self.camps_of(login, tok, c, search), _spend_workers()):
                if e is not None:
                    raise e
                self.known[login + "/" + cid] = bool(camps)
        finally:
            if ask:
                _owner_keep(self.apps, self.day, self.known)
        return [it if _is_manager(it) else _blank(it) for it in items
                if _is_manager(it) or self.known.get(login + "/" + str(key(it) or ""))]   # one `seen` lists: Routes skips it

    def rows(self, login, tok, cust, rows, search):
        """Rows an owner login's query returned for `cust` → this partner's only: a campaign row by its app (else its
        campaign id), a change event by its campaign; roster rows without names; geo constants; the account's currency
        / time zone / status; conversion actions without names or apps. Anything else is left out."""
        out = []
        for row in rows or []:
            if "campaign" in row:
                c = row.get("campaign") or {}
                app = _norm_store((c.get("appCampaignSetting") or {}).get("appId"))
                if (app in self.apps) if app else (_campaign_id(c) in self.camps_of(login, tok, cust, search)):
                    out.append({k: v for k, v in row.items() if k != "customer"})
            elif "changeEvent" in row:
                camp = str((row.get("changeEvent") or {}).get("campaign") or "")
                if camp and camp.rsplit("/", 1)[-1] in self.camps_of(login, tok, cust, search):
                    out.append(row)
            elif "customerClient" in row:
                out.append(_blank(row))
            elif set(row) == {"geoTargetConstant"}:
                out.append(row)
            elif set(row) == {"customer"}:
                out.append({"customer": _keep(row["customer"] or {}, ("resourceName", "id", "currencyCode", "timeZone",
                                                                      "status"))})
            elif set(row) == {"conversionAction"}:
                out.append({"conversionAction": _keep(row["conversionAction"] or {}, ("resourceName", "id", "type",
                                                                                      "status", "category"))})
        return out


def owner_leaks(out_dir, roas):
    """D26 site guard → the site files (plain or .gz, read in pieces) that hold an id of the owner's this process saw
    (OWNER_SEEN: a login, an account its roster listed): any 10-digit run that is the id, or dashed. A partner's own
    account (its own login listed it, or a campaign it read carries it) is no leak. Names are not looked for: the page
    shows the name of the owner's account that runs the partner's app (roas; owner, 14 Dec 2026), no other account's
    name is kept (Owner.roster, rows). [] when none, or no owner login ran."""
    import gzip
    import re
    roas = roas or {}
    entries = list((roas.get("by_app") or {}).values()) + list(roas.get("unmatched_apps") or [])
    own = {str(c.get("account")) for e in entries for c in (e.get("campaigns") or []) if not c.get("via")}
    ids = {i.encode() for i in OWNER_SEEN - OWN_SEEN - own if re.fullmatch(r"[0-9]{10}", i)}   # a Google Ads id: 10 digits
    if not ids:
        return []
    # shortcut: one regex pass over every byte (measured 5 Dec: 1.6 s for a 4 MiB partner site, 509 s for a 0.7 GiB
    # root-size one), so a partner site past ~100 MiB adds minutes to its build; then look for the ids' bytes directly
    rx = re.compile(rb"(?<![0-9])(?:[0-9]{10}|[0-9]{3}-[0-9]{3}-[0-9]{4})(?![0-9])")
    bad = []
    for root, _dirs, files in os.walk(out_dir):
        for name in sorted(files):
            p = os.path.join(root, name)
            for op in ((gzip.open, open) if name.endswith(".gz") else (open,)):
                try:
                    with op(p, "rb") as f:
                        tail, hit = b"", False
                        while not hit:
                            b = f.read(1 << 22)
                            if not b:
                                break
                            hit = any(m.group(0).replace(b"-", b"") in ids for m in rx.finditer(tail + b))
                            tail = b[-16:]     # a match across two pieces is still seen
                    break
                except (OSError, EOFError):
                    hit = op is open       # an unreadable file counts as a leak: never deployed unread
            if hit:
                bad.append(os.path.relpath(p, out_dir))
    return bad


class Routes:
    """One build, several Google Ads logins (D16). Every roster is read through each login in order, and a customer is
    then asked through the first login that listed it — so an account under an MCC and also direct is asked, and its
    spend counted, once. A login an earlier one lists is not read (its roster lists nothing new). A login whose token
    or roster fails is left out with a health line ("google ads login skipped"); the others go on. Holds access
    tokens: nothing here prints one or puts one in a returned value."""

    def __init__(self, logins, token_fn, owner=None):
        self.logins, self.token_fn = logins, token_fn   # [(login id, refresh token)]; refresh token → access token
        self.by = {}            # customer id → (login id, access token)
        self.first = None       # (login id, access token) of the first login that answered
        self.skips = []         # (login id, "token" | "roster", error) per login left out
        self.owner = owner      # D26: Owner (the owner's logins, last in `logins`), else None
        self.raw = None         # the search wrap() was given (an owner roster asks its accounts through it)

    def is_owner(self, customer_id):
        """D26: the customer is asked through an owner login (its rows: the partner's only; its id: never on the page)."""
        return self.owner is not None and self.by.get(str(customer_id), (None,))[0] in self.owner.ids

    def roster(self, ask, key, fatal=lambda e: False):
        """ask(login id, access token) → that login's roster items; key(item) → the item's customer id. → every
        login's items in login order, an id already listed left out. An error fatal(e) holds true for (the step's stop,
        a quota error) ends it at once — no login is left out for it; raises the last error when no login answered.
        A login that failed but a later login's roster lists is not left out (its accounts were read through that one)."""
        out, last = [], None
        try:
            for login, rt in self.logins:
                if login in self.by:
                    continue
                stage = "token"
                try:
                    tok = self.token_fn(rt)
                    stage = "roster"
                    items = ask(login, tok) or []
                    if self.owner is not None and login in self.owner.ids:   # D26: the partner's accounts only
                        items = self.owner.roster(login, tok, items, key, self.by, self.raw or _search)
                except Exception as e:
                    if fatal(e):
                        raise
                    last = e
                    self.skips.append((login, stage, e))
                    continue
                self.first = self.first or (login, tok)
                for it in items:
                    cid = str(key(it) or "")
                    if cid and cid not in self.by:
                        self.by[cid] = (login, tok)
                        out.append(it)
                        if self.owner is None or login not in self.owner.ids:
                            OWN_SEEN.add(cid)
                self.by.setdefault(login, (login, tok))     # the login itself (an MCC is no roster account)
        finally:
            self.skips = [x for x in self.skips if x[0] not in self.by]
            for _, _, e in self.skips:
                print("google ads login skipped: %s" % type(e).__name__, file=sys.stderr)
        if self.first is None:
            raise last
        return out

    def wrap(self, search):
        """search(customer id, login id, dev token, access token, query, …) asked through the customer's own login; an
        owner login's rows are the partner's only (D26: Owner.rows)."""
        self.raw = search

        def routed(customer_id, login_customer_id, dev_token, access_token, *rest, **kw):
            login_customer_id, access_token = self.by.get(str(customer_id), (login_customer_id, access_token))
            rows = search(customer_id, login_customer_id, dev_token, access_token, *rest, **kw)
            if self.owner is not None and login_customer_id in self.owner.ids:
                rows = self.owner.rows(login_customer_id, access_token, str(customer_id), rows, search)
            return rows
        return routed


def routes_for(s):
    """Routes over the partner manifest's Google Ads logins when it named 2+, or (D26) the owner's logins came with the
    partner's apps — its own first (an account they list stays theirs, counted once), then the owner's; None for every
    other build (the root tenant, or a partner with one login), whose calls stay exactly as before. Tokens: the build's
    Ads client (an owner login's: the Worker mints it for this run only)."""
    logins = ads_logins(s)
    owner = owner_logins(s, logins)
    if len(logins) < 2 and not owner:
        return None
    cid = s.get("google_ads_client_id") or s.get("google_client_id")
    csec = s.get("google_ads_client_secret") or s.get("google_client_secret")
    OWNER_SEEN.update(login for login, _ in owner)   # the site guard looks for every owner login, its roster read or not
    return Routes(logins + owner, lambda rt: _access_token(cid, csec, rt),
                  owner=Owner(owner_apps(s), {login for login, _ in owner}) if owner else None)


def logins_new(s, cached):
    """True when this build has 2+ Google Ads logins (D16) and one is not in the spend cache's "logins" (the logins
    whose history the cache holds: fetch_app_spend) — or the cache has none (a one-login build wrote it): build_static
    then reads the spend from the first revenue day, so a login connected later brings its whole history; the login
    counts once all its accounts answered that read. Every other build: False (as before).
    shortcut: while such a login (or one of its accounts, or an account a store it shares waits for: d1_refix) keeps
    failing, every build reads from the start again (the same calls, bigger answers; its red line shows) — add a
    once-a-day gate if that ever weighs on the run time."""
    own = ads_logins(s)
    got = [login for login, _ in own + owner_logins(s, own)]        # D26: the owner's too (read through Routes)
    return (len(own) >= 2 or len(got) > len(own)) and not set(got) <= _cache_logins(cached)


def _cache_logins(cached):
    """The spend cache's "logins" as a set (an odd value — a hand edit — counts as none: never raises)."""
    v = cached.get("logins") if isinstance(cached, dict) else None
    return {x for x in v if isinstance(x, str)} if isinstance(v, list) else set()


def _campaign_id(camp):
    """campaign.id of a row's campaign (the selected id, else the id at the end of its resource name) → str or ""."""
    v = camp.get("id")
    if v in (None, ""):
        v = str(camp.get("resourceName") or "").rsplit("/", 1)[-1]
    return str(v or "")


def _app_spend_for(customer_id, login_customer_id, dev_token, access_token, start, end, search=None):
    """App-campaign cost rows for ONE account over [start,end]. Includes paused/removed campaigns
    (historical cost still counts); status is kept for display. `search` (default _search) is injectable."""
    q = ("SELECT campaign.id, campaign.name, campaign.status, "
         "campaign.app_campaign_setting.app_id, metrics.cost_micros, segments.date "
         "FROM campaign WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.app_campaign_setting.app_id != '' AND metrics.cost_micros > 0" % (start, end))
    out = []
    for row in (search or _search)(customer_id, login_customer_id, dev_token, access_token, q):
        camp = row.get("campaign") or {}
        sid = _norm_store(((camp.get("appCampaignSetting") or {}).get("appId")))
        if not sid:
            continue
        out.append({"store_id": sid, "campaign_id": str(camp.get("id")),
                    "name": camp.get("name"), "status": camp.get("status"),
                    "date": (row.get("segments") or {}).get("date"),
                    "cost_micros": int((row.get("metrics") or {}).get("costMicros") or 0)})
    return out


def _app_installs_for(customer_id, login_customer_id, dev_token, access_token, start, end, search=None):
    """App-campaign INSTALLS + CONVERSION VALUE for ONE account over [start,end], keyed to the SAME
    store id as spend. Deliberately a SEPARATE query from _app_spend_for so a metric/version problem
    here can never break the (proven) spend pull — the caller runs it best-effort. Installs are
    Google Ads campaign-attributed app installs (NOT the app's total install base). conversions_value
    is the value Google Ads tracks for those conversions (in the account's currency) — with a
    first-day (D0) tROAS setup this IS the first-day value, so value ÷ spend = the Google-Ads ROAS.
    campaign.id is selected too (rows are campaign × day either way — FROM campaign): the per-campaign store
    (fetch.gads_campaign_day) keeps it; the store sums here never read it."""
    q = ("SELECT campaign.id, campaign.app_campaign_setting.app_id, "
         "metrics.biddable_app_install_conversions, metrics.conversions_value, segments.date "
         "FROM campaign WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.app_campaign_setting.app_id != ''" % (start, end))
    out = []
    for row in (search or _search)(customer_id, login_customer_id, dev_token, access_token, q):
        camp = row.get("campaign") or {}
        sid = _norm_store(((camp.get("appCampaignSetting") or {}).get("appId")))
        if not sid:
            continue
        m = row.get("metrics") or {}
        out.append({"store_id": sid, "date": (row.get("segments") or {}).get("date"),
                    "installs": float(m.get("biddableAppInstallConversions") or 0),
                    "convval": float(m.get("conversionsValue") or 0), "campaign_id": _campaign_id(camp)})
    return out


def _app_convval_lag_for(customer_id, login_customer_id, dev_token, access_token, start, end, search=None):
    """DAY-1 conversion value per store/date: the value from conversions that happened WITHIN ONE DAY
    of the click (segments.conversion_lag_bucket = LESS_THAN_ONE_DAY) — Google Ads' D0 (the dashboard's
    "D0 rev"). Google keeps this lag breakdown for PAST dates too, so it's retroactive — it survives the
    later restatement of the full value, which is exactly the 'D0 vs matured' the UI wants (merge_spend
    fixes a date's number once it is complete: d0_final). Best-effort + SEPARATE query (a version/field
    problem here can never touch spend, installs, or the live convval). campaign.id: as in _app_installs_for."""
    q = ("SELECT campaign.id, campaign.app_campaign_setting.app_id, metrics.conversions_value, segments.date, "
         "segments.conversion_lag_bucket "
         "FROM campaign WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.app_campaign_setting.app_id != ''" % (start, end))
    out = []
    for row in (search or _search)(customer_id, login_customer_id, dev_token, access_token, q):
        seg = row.get("segments") or {}
        if str(seg.get("conversionLagBucket")) != "LESS_THAN_ONE_DAY":
            continue                                          # keep only the <1-day (day-1) bucket
        camp = row.get("campaign") or {}
        sid = _norm_store(((camp.get("appCampaignSetting") or {}).get("appId")))
        if not sid:
            continue
        out.append({"store_id": sid, "date": seg.get("date"),
                    "convval": float((row.get("metrics") or {}).get("conversionsValue") or 0),
                    "campaign_id": _campaign_id(camp)})
    return out


def _app_now_for(customer_id, login_customer_id, dev_token, access_token, start, end):
    """_app_spend_for + _app_installs_for in ONE request (fetch_recent_spend: 96 passes a day, the API counts requests)."""
    q = ("SELECT campaign.id, campaign.app_campaign_setting.app_id, metrics.cost_micros, "
         "metrics.biddable_app_install_conversions, metrics.conversions_value, segments.date "
         "FROM campaign WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.app_campaign_setting.app_id != ''" % (start, end))
    out = []
    for row in _search(customer_id, login_customer_id, dev_token, access_token, q):
        camp, m = row.get("campaign") or {}, row.get("metrics") or {}
        sid = _norm_store(((camp.get("appCampaignSetting") or {}).get("appId")))
        if sid:
            out.append({"store_id": sid, "campaign_id": _campaign_id(camp), "date": (row.get("segments") or {}).get("date"),
                        "cost_micros": int(m.get("costMicros") or 0),
                        "installs": float(m.get("biddableAppInstallConversions") or 0),
                        "convval": float(m.get("conversionsValue") or 0)})
    return out


def _app_hourly_spend_for(customer_id, login_customer_id, dev_token, access_token, start, end, search=None):
    """App-campaign COST by HOUR for ONE account over [start, end] → rows {store_id, campaign_id, date, hour,
    cost_micros} (account currency micros; date and hour in the ACCOUNT's time zone). The spend query plus
    segments.hour (fetch.gads_hourly; every filtered field selected). Read-only."""
    q = ("SELECT campaign.id, campaign.app_campaign_setting.app_id, segments.date, segments.hour, metrics.cost_micros "
         "FROM campaign WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.app_campaign_setting.app_id != '' AND metrics.cost_micros > 0" % (start, end))
    out = []
    for row in (search or _search)(customer_id, login_customer_id, dev_token, access_token, q):
        camp = row.get("campaign") or {}
        seg = row.get("segments") or {}
        sid = _norm_store((camp.get("appCampaignSetting") or {}).get("appId"))
        try:
            hour = int(seg.get("hour"))
        except (TypeError, ValueError):
            hour = -1
        if not sid or not 0 <= hour <= 23:
            continue
        out.append({"store_id": sid, "campaign_id": _campaign_id(camp), "date": str(seg.get("date") or ""),
                    "hour": hour, "cost_micros": int((row.get("metrics") or {}).get("costMicros") or 0)})
    return out


# ── cost and downloads BY COUNTRY (the Install value tab, GADS_GEO; fetch.gads_geo runs these) ────────────────────
# The exact queries the gads-geo-probe measured: geographic_view with LOCATION_OF_PRESENCE holds ~100% of the app
# campaigns' cost, and MULTI_CHANNEL is every app campaign. Every field a query filters on is also selected (Google
# refuses a WHERE on some fields the SELECT lacks). Read-only; `search` (default _search) is injectable for tests.

def _app_geo_spend_for(customer_id, login_customer_id, dev_token, access_token, start, end, search=None):
    """App-campaign COST by country for ONE account over [start, end] → rows {store_id, date, ccid, cost_micros}
    (account currency micros). store_id "" = a row without an app id (the caller drops and counts it); ccid None = a
    row without a country (the caller's "Other / unmapped")."""
    q = ("SELECT campaign.id, campaign.app_campaign_setting.app_id, campaign.advertising_channel_type, "
         "geographic_view.country_criterion_id, geographic_view.location_type, "
         "segments.date, metrics.cost_micros "
         "FROM geographic_view "
         "WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.advertising_channel_type = 'MULTI_CHANNEL' "
         "AND geographic_view.location_type = 'LOCATION_OF_PRESENCE' "
         "AND metrics.cost_micros > 0" % (start, end))
    out = []
    for row in (search or _search)(customer_id, login_customer_id, dev_token, access_token, q):
        camp = row.get("campaign") or {}
        gv = row.get("geographicView") or {}
        if camp.get("advertisingChannelType") not in (None, "MULTI_CHANNEL") \
                or gv.get("locationType") not in (None, "LOCATION_OF_PRESENCE"):
            continue                                            # what the WHERE already excludes (selected: checked)
        v = gv.get("countryCriterionId")
        try:
            ccid = str(int(v)) if v not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            ccid = None
        out.append({"store_id": _norm_store((camp.get("appCampaignSetting") or {}).get("appId")),
                    "date": str((row.get("segments") or {}).get("date") or ""), "ccid": ccid,
                    "cost_micros": int((row.get("metrics") or {}).get("costMicros") or 0)})
    return out


def _app_geo_installs_for(customer_id, login_customer_id, dev_token, access_token, start, end, search=None):
    """App-campaign DOWNLOAD conversions by country for ONE account over [start, end] → rows {store_id, date, ccid,
    dl}. A second query: conversion segments cannot share a request with cost. Same store id / ccid rules as
    _app_geo_spend_for."""
    q = ("SELECT campaign.app_campaign_setting.app_id, campaign.advertising_channel_type, "
         "geographic_view.country_criterion_id, geographic_view.location_type, "
         "segments.date, segments.conversion_action_category, metrics.conversions "
         "FROM geographic_view "
         "WHERE segments.date BETWEEN '%s' AND '%s' "
         "AND campaign.advertising_channel_type = 'MULTI_CHANNEL' "
         "AND geographic_view.location_type = 'LOCATION_OF_PRESENCE' "
         "AND segments.conversion_action_category = 'DOWNLOAD'" % (start, end))
    out = []
    for row in (search or _search)(customer_id, login_customer_id, dev_token, access_token, q):
        camp = row.get("campaign") or {}
        gv = row.get("geographicView") or {}
        if camp.get("advertisingChannelType") not in (None, "MULTI_CHANNEL") \
                or gv.get("locationType") not in (None, "LOCATION_OF_PRESENCE") \
                or (row.get("segments") or {}).get("conversionActionCategory") not in (None, "DOWNLOAD"):
            continue
        v = gv.get("countryCriterionId")
        try:
            ccid = str(int(v)) if v not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            ccid = None
        out.append({"store_id": _norm_store((camp.get("appCampaignSetting") or {}).get("appId")),
                    "date": str((row.get("segments") or {}).get("date") or ""), "ccid": ccid,
                    "dl": float((row.get("metrics") or {}).get("conversions") or 0)})
    return out


def _geo_iso(login_customer_id, dev_token, access_token, ids=None, search=None):
    """Country criterion id → ISO-2, always asked on the MCC → {ccid: {"cc": ISO-2 | None, "parent": ccid | None}}.
    ids None: the Country list (target_type 'Country'). ids [...]: those ids, ANY target type (a territory keeps its
    own ISO-2; a region without one names its parent) — one request for all of them, asked once more by resource name
    when Google refuses the id list (HTTP 400). Any other failure raises (the caller counts it)."""
    srch = search or _search
    mcc = login_customer_id

    def num(v):
        try:
            return str(int(str(v).rsplit("/", 1)[-1])) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None

    if ids is None:
        rows = srch(mcc, mcc, dev_token, access_token,
                    "SELECT geo_target_constant.id, geo_target_constant.country_code "
                    "FROM geo_target_constant WHERE geo_target_constant.target_type = 'Country'")
    else:
        want = sorted({n for n in (num(i) for i in ids) if n}, key=int)
        if not want:
            return {}
        sel = ("SELECT geo_target_constant.id, geo_target_constant.country_code, geo_target_constant.target_type, "
               "geo_target_constant.parent_geo_target, geo_target_constant.status "
               "FROM geo_target_constant WHERE ")
        try:
            rows = srch(mcc, mcc, dev_token, access_token, sel + "geo_target_constant.id IN (%s)" % ", ".join(want))
        except Exception as e:
            if not str(e).startswith("HTTP 400"):
                raise
            rows = srch(mcc, mcc, dev_token, access_token, sel + "geo_target_constant.resource_name IN (%s)"
                        % ", ".join("'geoTargetConstants/%s'" % i for i in want))
    out = {}
    for row in rows or []:
        g = row.get("geoTargetConstant") or {}
        gid = num(g.get("id")) or num(g.get("resourceName"))
        if not gid:
            continue
        cc = str(g.get("countryCode") or "").strip().upper()
        out[gid] = {"cc": cc if len(cc) == 2 and cc.isascii() and cc.isalpha() else None,
                    "parent": num(g.get("parentGeoTarget")) if ids is not None else None}
    return out


def _fx_cache_path():
    import os
    return os.getenv("FX_CACHE_PATH", os.path.join("data", "fx_cache.json"))


def _fx_load_cache():
    import json
    try:
        with open(_fx_cache_path(), encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _fx_save_cache(ccy, rate):
    """Persist the last GOOD rate so an offline build reuses it instead of a stale hardcoded constant.
    Lives in data/fx_cache.json, which the workflow commits each run → survives across builds."""
    import os, json, time
    try:
        c = _fx_load_cache()
        c[ccy] = float(rate); c["_ts_" + ccy] = int(time.time())
        p = _fx_cache_path(); d = os.path.dirname(p)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(c, f)
    except Exception:
        pass


def _fx_to_usd(ccy):
    if ccy == "USD" or not ccy:
        return 1.0
    try:
        import requests
        # frankfurter.app now 301-redirects to frankfurter.dev — hit the canonical .dev host DIRECTLY
        # (the redirect was intermittently failing on the runner → it fell back to the stale hardcoded
        # rate, so the WHOLE dashboard's USD⇄INR read ~12% off). Try .dev, then .app.
        for _url in ("https://api.frankfurter.dev/v1/latest?from=%s&to=USD" % ccy,
                     "https://api.frankfurter.app/latest?from=%s&to=USD" % ccy):
            try:
                r = requests.get(_url, timeout=10)
                rate = (r.json().get("rates") or {}).get("USD")
                if rate:
                    _fx_save_cache(ccy, rate)       # remember the last good rate for offline builds
                    return float(rate)
            except Exception:
                continue
    except Exception:
        pass
    # Both hosts unreachable → the LAST successfully-fetched rate (persisted, at most a few hours old),
    # and only if that's missing too, the hardcoded near-live constant. Never a silently-stale value.
    cached = _fx_load_cache().get(ccy)
    if cached:
        return float(cached)
    return _FX_FALLBACK.get(ccy, 1.0)


# Spend-cache schema version. v2 stores RAW source-currency micros (no FX baked in); the single hop
# to USD / display currency happens ONCE at build time against one rate. v1 baked the fetch-time FX
# into the stored numbers — when that fetch fell back to a stale INR rate but the display used the
# live rate, spend showed ~13% too high. A v1 cache is discarded on read so it re-backfills as v2.
SPEND_CACHE_V = 2


def _pick_base(rows, amount_key):
    """The currency carrying the most <amount_key> across rows — the single 'base' currency we store
    the raw series in (MCC accounts normally all bill in one currency, so this is that currency)."""
    from collections import defaultdict
    tot = defaultdict(float)
    for r in rows:
        tot[r.get("currency") or "USD"] += float(r.get(amount_key) or 0)
    return max(tot, key=tot.get) if tot else "USD"


def _aggregate(rows, fx_fn=_fx_to_usd, *, base=None):
    """Aggregate spend by store_id → {daily, campaigns} in the SOURCE currency as RAW micros — NO FX
    baked in. Accounts under one MCC normally bill in a single currency; a minority billed in another
    is converted into the majority ('base') currency here so the stored series is single-currency (`base`:
    the spend cache's own currency when it holds any — spend_base — so a read never relabels its days). The
    hop to USD (AdMob's base) and to the display currency then happens ONCE, at build time, against a
    single rate — so stored spend can't drift when the FX endpoint is briefly down (that drift was
    inflating INR spend ~13% whenever a fetch fell back to a stale rate while display used the live one)."""
    from collections import defaultdict
    base = base or _pick_base(rows, "cost_micros")
    fx = {}

    def to_base(micros, ccy):
        if not ccy or ccy == base:
            return int(micros or 0)
        for c in (ccy, base):
            if c not in fx:
                fx[c] = fx_fn(c)
        return int(round((micros or 0) * fx[ccy] / (fx[base] or 1.0)))   # ccy→USD→base

    daily = defaultdict(lambda: defaultdict(int))                 # store_id -> date -> base-currency micros
    camps = defaultdict(dict)                                     # store_id -> campaign_id -> agg
    for r in rows:
        v = to_base(r.get("cost_micros") or 0, r.get("currency") or "USD")
        sid = r["store_id"]
        daily[sid][str(r.get("date"))] += v
        c = camps[sid].setdefault(r["campaign_id"], {"name": None, "status": None, "cost": 0,
                                                     "acct": None, "acct_name": None})
        c["name"] = r.get("name") or c["name"]; c["status"] = r.get("status") or c["status"]
        c["acct"] = r.get("account") or c["acct"]; c["acct_name"] = r.get("account_name") or c["acct_name"]
        c["cost"] += v
        if r.get("via"):
            c["via"] = r["via"]                                   # D26: read through the owner's Google Ads
    return {
        "v": SPEND_CACHE_V,
        "daily": {sid: dict(dd) for sid, dd in daily.items()},
        "campaigns": {sid: [dict({"id": cid, "name": c["name"], "status": c["status"],
                                  "cost_micros": c["cost"], "account": c["acct"], "account_name": c["acct_name"]},
                                 **({"via": c["via"]} if c.get("via") else {}))
                            for cid, c in cc.items()]
                      for sid, cc in camps.items()},
        "currency_src": base, "fx": fx,
    }


def _aggregate_installs(rows):
    """Sum campaign-attributed installs by store_id -> date (counts, no currency)."""
    from collections import defaultdict
    daily = defaultdict(lambda: defaultdict(float))
    for r in rows:
        daily[r["store_id"]][str(r.get("date"))] += float(r.get("installs") or 0)
    return {sid: {d: round(v, 2) for d, v in dd.items()} for sid, dd in daily.items()}


def _aggregate_convval(rows, base=None, fx_fn=_fx_to_usd):
    """Sum Google Ads conversion VALUE by store_id -> date in the BASE currency as RAW value — NO FX
    baked in, matching how spend is stored. `base` should be the spend's base currency so value and
    spend share one unit (inferred from these rows if omitted). Converted to USD once at build time,
    so value ÷ USD-spend gives an apples-to-apples ROAS."""
    from collections import defaultdict
    if base is None:
        base = _pick_base(rows, "convval")
    fx = {}
    daily = defaultdict(lambda: defaultdict(float))
    for r in rows:
        ccy = r.get("currency") or "USD"
        val = float(r.get("convval") or 0)
        if ccy and ccy != base:
            for c in (ccy, base):
                if c not in fx:
                    fx[c] = fx_fn(c)
            val = val * fx[ccy] / (fx[base] or 1.0)                       # ccy→USD→base
        daily[r["store_id"]][str(r.get("date"))] += val
    return {sid: {d: round(v, 2) for d, v in dd.items()} for sid, dd in daily.items()}


def fetch_campaign_accounts(s, *, mode="live"):
    """Map campaign_id -> {account, account_name} for EVERY app campaign (paused/removed included), via a
    lightweight roster query (NO date/cost filter) per child account. Lets the build backfill the adwords
    account onto OLD cached campaigns stored before account-tagging existed — or paused ones with no recent
    spend, which the windowed spend fetch never re-tags (that's the '?' account label on some app rows).
    Best-effort: returns {} if not configured or on error, never raising."""
    if mode == "mock":
        return {}
    dev = s.get("google_ads_dev_token"); mcc = s.get("google_ads_login_customer_id")
    rt = s.get("google_ads_refresh_token")
    cid = s.get("google_ads_client_id") or s.get("google_client_id")
    csec = s.get("google_ads_client_secret") or s.get("google_client_secret")
    if not ((dev or s.get("partner_build")) and ((mcc and rt) or owner_on(s)) and cid and csec):
        return {}
    routes = routes_for(s)   # D16: a partner's 2+ Ads logins (D26: or the owner's), else None (as before)
    try:
        if routes is None:
            token = _access_token(cid, csec, rt)
            accounts = _child_accounts(mcc, dev, token) or []
        else:
            accounts = [a for a in routes.roster(lambda login, tok: _child_accounts(login, dev, tok, managers=True),
                                                 lambda a: a["id"]) if not a.get("manager")]
            mcc, token = routes.first
    except Exception as e:
        import sys; print(f"campaign roster auth/accounts skipped: {str(e)[:200]}", file=sys.stderr)
        return {}
    search = routes.wrap(_search) if routes else _search
    q = "SELECT campaign.id FROM campaign WHERE campaign.app_campaign_setting.app_id != ''"
    cmap = {}
    for a in accounts:
        try:
            for row in search(a["id"], mcc, dev, token, q):
                cid_ = str(((row.get("campaign") or {}).get("id")) or "")
                if cid_:
                    cmap[cid_] = {"account": a["id"], "account_name": a.get("name") or ""}
                    if routes is not None and routes.is_owner(a["id"]):
                        cmap[cid_]["via"] = "owner"            # D26: the page never shows the account's id (roas)
        except Exception as e:
            import sys; print(f"campaign roster skipped for {a.get('id')}: {str(e)[:160]}", file=sys.stderr)
    return cmap


def needs_campaign_accounts(spend):
    """Does any cached campaign of `spend` lack its account? Only those are what apply_campaign_accounts fills: with
    none, the roster queries (fetch_campaign_accounts) could change nothing, so the build does not ask them."""
    if not spend:
        return False
    return any(not c.get("account") for camps in (spend.get("campaigns") or {}).values() for c in camps)


def apply_campaign_accounts(spend, cmap):
    """Fill missing account/account_name on a spend dict's cached campaigns from the roster map (in place)."""
    if not spend or not cmap:
        return spend
    for _sid, camps in (spend.get("campaigns") or {}).items():
        for c in camps:
            if not c.get("account"):
                m = cmap.get(str(c.get("id")))
                if m:
                    c["account"] = m["account"]
                    c["account_name"] = c.get("account_name") or m["account_name"]
                    if m.get("via"):
                        c["via"] = m["via"]
    return spend


# The per-campaign × day rows the last live fetch_app_spend downloaded (spend, installs + value, day-1 value), kept
# aside — only while GADS_ARCHIVE is on — for the per-campaign store (fetch.gads_campaign_day), which take_rows()
# hands over once. The rows are the SAME list objects the store sums above are made of: nothing here changes them.
_TAKEN = {}


def take_rows():
    """→ the rows the last live fetch_app_spend kept aside ({} when none), then forgets them:
    {"start", "end", "accounts": [{id, currency, ...}], "spend": [...], "inst": [...], "d1": [...]}."""
    global _TAKEN
    out, _TAKEN = _TAKEN, {}
    return out


SPEND_WORKERS = 4      # accounts asked side by side per query (GADS_SPEND_WORKERS; 1 = one after another, as before)


def _spend_workers():
    import os
    try:
        n = int(os.getenv("GADS_SPEND_WORKERS") or SPEND_WORKERS)
    except ValueError:
        n = SPEND_WORKERS
    return max(1, n)


def _per_account(accounts, ask, workers):
    """ask(account) for every account → [(account, rows, None) | (account, None, exception)] in ACCOUNT order. With
    workers > 1 the requests go side by side (one per account at a time, like the geo / archive steps); the caller
    reads the list in order, so its rows, error list and log lines come out exactly as asked one after another."""
    def one(a):
        try:
            return a, ask(a), None
        except Exception as e:
            return a, None, e
    if workers <= 1 or len(accounts) <= 1:
        return [one(a) for a in accounts]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(workers, len(accounts))) as ex:
        return list(ex.map(one, accounts))


def _not_enabled(e):
    """HTTP 403 CUSTOMER_NOT_ENABLED: the whole account cannot answer (cancelled / not enabled) — any query to it."""
    s = str(e)
    return s.startswith("HTTP 403") and "CUSTOMER_NOT_ENABLED" in s


# ── D0 (the day-1 lag bucket above): when a click date's number is complete ──────────────────────────────────────────
# Click date X (the account's time zone): the last click of X has its 24 h until X+2 00:00 local (an hour later when
# summer time starts on X+1: _d0_moment), and Google Ads reports conversions some hours late (the owner's figure: 3-4 h)
# → X is final from then + D0_LAG_HOURS on. From then merge_spend keeps the number it read and never takes Google's
# later one (owner: "fix D0").
D0_LAG_HOURS = 4                 # GADS_D0_LAG_HOURS overrides
D0_NO_TZ = "Etc/GMT+12"          # an account without a time zone: UTC−12, the zone whose days end last (never early)


def _d0_lag_h():
    import os
    try:
        n = int(os.getenv("GADS_D0_LAG_HOURS") or D0_LAG_HOURS)
    except ValueError:
        n = D0_LAG_HOURS
    return max(0, n)


def _d0_zone(tz):
    """An account's time zone (IANA name) → tzinfo; none / unknown → D0_NO_TZ (the conservative one)."""
    from zoneinfo import ZoneInfo
    for name in (tz, D0_NO_TZ):
        try:
            if name:
                return ZoneInfo(str(name))
        except Exception:
            continue
    from datetime import timedelta, timezone
    return timezone(timedelta(hours=-12))


def _d0_moment(zones, x, lag, ended=()):
    """The UTC moment click date x (a date) is final in every zone of `zones` (tzinfos or zone names): its last click's
    24 h end at the later of (x+2 00:00 local) and (x+1 00:00 local) + 24 h — the second when x+1 is a 23-hour day
    (summer time starting) — and Google Ads reports `lag` hours late. ended: zones of accounts with no click left to
    wait for (d0_final) — there x only has to have ended (x+1 00:00 local) `lag` hours ago (a late cost row shows)."""
    from datetime import datetime, time, timedelta, timezone
    end = None
    for z in zones:
        z = _d0_zone(z) if isinstance(z, str) else z
        day1 = datetime.combine(x + timedelta(days=1), time(0), tzinfo=z).astimezone(timezone.utc)
        day2 = datetime.combine(x + timedelta(days=2), time(0), tzinfo=z).astimezone(timezone.utc)
        t = max(day2, day1 + timedelta(hours=24))
        end = t if end is None or t > end else end
    for z in ended:
        z = _d0_zone(z) if isinstance(z, str) else z
        t = datetime.combine(x + timedelta(days=1), time(0), tzinfo=z).astimezone(timezone.utc)
        end = t if end is None or t > end else end
    return end + timedelta(hours=lag)


def _iso_z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _d0_fin(z, now, lag):
    """The last click date whose 24 h D0 is final in zone z at `now`: (now − lag h, in z).date() − 2 days; a day earlier
    while a 23-hour day after it is not 24 h on yet."""
    from datetime import timedelta
    f = (now - timedelta(hours=lag)).astimezone(z).date() - timedelta(days=2)
    return f - timedelta(days=1) if _d0_moment([z], f, lag) > now else f


def _d0_cap(z, now, lag):
    """The last day in zone z that ended lag h before `now` (an ended zone's cap; the install day's end: d0_day)."""
    from datetime import timedelta
    f = (now - timedelta(hours=lag)).astimezone(z).date() - timedelta(days=1)
    return f - timedelta(days=1) if _d0_moment((), f, lag, [z]) > now else f


def _d0_zones(accounts, now, lag, last):
    """d0_final's rule for which accounts count → (zones: {name: tzinfo} of the accounts that still have clicks to wait
    for, ended: the zones of the accounts left out, when not in zones)."""
    every, zones, idle, seen = {}, {}, {}, []
    for a in accounts or [{}]:
        z = _d0_zone((a or {}).get("tz"))
        every[str(z)] = z
        if last is not None:
            d = str(last.get(str((a or {}).get("id"))) or "")
            seen += [(d, str(z), z)] if d else []
            if not d or d <= _d0_fin(z, now, lag).isoformat():
                idle[str(z)] = z        # no click after its own final day: nothing of it to wait for
                continue
        zones[str(z)] = z
    if not zones:                       # nobody to wait for: the accounts with the latest click day count
        top = max((d for d, _, _ in seen), default="")
        zones = {k: z for d, k, z in seen if d == top} or every
    return zones, {k: z for k, z in idle.items() if k not in zones}


def d0_final(accounts, now=None, lag_h=None, last=None):
    """The last click date whose D0 is complete in every account of `accounts` that still has clicks to wait for (each
    in its own a["tz"]; the latest moment wins) → {"final_till": ISO date, "next_fix_utc": the moment final_till moves
    on one day (ISO, UTC, "Z"), "lag_h", "zones": the zone names used, "ended": the zones of the accounts left out
    (when any; merge_spend works out the moment of any other date with them: _d0_moment)}.
    last: {account id: its last day with a click in the read (a cost row, or a conversion)} — an account whose last
    click day is already final in its own zone has no D0 left to wait for, so its zone holds nobody back (an account
    that stopped spending in a later zone would otherwise delay every app by hours); an account missing from `last`
    (no click in the read) waits for nothing either. Its zone ("ended") only caps the date at its own last day that
    ended lag h ago: "no cost row" stands for "no click" only once a late cost row would show. last None: every account
    counts. No account left: the accounts with the latest click day count (not every zone: the latest-ending one would
    hold the date back again, past the moment already promised); none with a click at all: every zone.
    now: a tz-aware datetime (default: the clock); lag_h: default GADS_D0_LAG_HOURS / D0_LAG_HOURS."""
    from datetime import datetime, timedelta, timezone
    lag = _d0_lag_h() if lag_h is None else max(0, int(lag_h))
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    zones, ended = _d0_zones(accounts, now, lag, last)
    final = min([_d0_fin(z, now, lag) for z in zones.values()] + [_d0_cap(z, now, lag) for z in ended.values()])
    at = _d0_moment(zones.values(), final + timedelta(days=1), lag, ended.values())
    out = {"final_till": final.isoformat(), "next_fix_utc": _iso_z(at), "lag_h": lag, "zones": sorted(zones)}
    if ended:
        out["ended"] = sorted(ended)
    return out


# ── the install-day ("Day") D0: Google Ads' SAME <1-day value as it stood the morning after the click date ────────────
# Click date X's Day moment = (X+1 00:00 in the account's time zone) + D0_LAG_HOURS: the revenue up to midnight of the
# install day + Google's reporting lag (the cohort table's D0). Each store at its OWN accounts' moment (fetch_app_spend:
# d1_day "stores") — a store in a later zone never holds another zone's morning read back, nor the other way round.
# Google keeps no history of that morning number, so merge_spend takes it ONCE, from a complete read at most
# D0_DAY_MAX_LATE_H after the moment (a later read holds later revenue: that store-day then gets no Day number), and
# never changes it.
D0_DAY_MAX_LATE_H = 3            # GADS_D0_DAY_MAX_LATE_H overrides


def _d0_day_late_h():
    import os
    try:
        n = int(os.getenv("GADS_D0_DAY_MAX_LATE_H") or D0_DAY_MAX_LATE_H)
    except ValueError:
        n = D0_DAY_MAX_LATE_H
    return max(0, n)


def _d0_tz_known(tz):
    """True when tz names a time zone (an account without one gets D0_NO_TZ: a guess)."""
    from zoneinfo import ZoneInfo
    try:
        return bool(tz) and ZoneInfo(str(tz)) is not None
    except Exception:
        return False


def d0_day(accounts, now=None, lag_h=None, last=None, late_h=None):
    """The Day moment of a read at `now` over d0_final's accounts that count (_d0_zones: the same "last" rule) →
    {"date": the latest click date X whose Day moment has passed in every one of those zones, "at": that moment (the
    latest zone's: the install day ends at its last midnight), "next": the moment of X+1 (ISO, UTC, "Z"), "ok": now −
    at ≤ late_h and every counted account's time zone known (a guessed zone's moment can be hours off: no Day number
    rather than one holding later revenue), "late_h"}. An ended zone (an account with no click left to wait for) does
    not move the moment: it has no click to read on X. fetch_app_spend asks it per store over the accounts that
    clicked the store on its date (_d0_day_stores: last None), and once over every asked account (the page's moment
    for a store with none).
    late_h: default GADS_D0_DAY_MAX_LATE_H / D0_DAY_MAX_LATE_H; now / lag_h: as d0_final."""
    from datetime import datetime, timedelta, timezone
    lag = _d0_lag_h() if lag_h is None else max(0, int(lag_h))
    late = _d0_day_late_h() if late_h is None else max(0, int(late_h))
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    zones = _d0_zones(accounts, now, lag, last)[0]
    x = min(_d0_cap(z, now, lag) for z in zones.values())      # the install day ended lag h ago in every counted zone
    at = _d0_moment((), x, lag, zones.values())                # (_d0_moment's "ended" rule: the install day's end)
    known = all(_d0_tz_known((a or {}).get("tz")) for a in accounts or [{}]
                if str(_d0_zone((a or {}).get("tz"))) in zones)
    return {"date": x.isoformat(), "at": _iso_z(at),
            "next": _iso_z(_d0_moment((), x + timedelta(days=1), lag, zones.values())),
            "ok": known and now - at <= timedelta(hours=late), "late_h": late}


def _d0_day_stores(accounts, own, now):
    """d0_day per store (own: {store: {account id: the dates with a row of the store in this read}}; accounts: the
    asked ones, with "tz") over the accounts that clicked THE STORE on its candidate date x0 (x0: the latest install
    day that ended lag h ago in any of its accounts' zones) — an account that left the store, clicks it only some
    days, or clicks only other stores does not move the store's moment (the d0_final "last" rule looks at every store
    of the account: its answer flips between two moments, and neither is on time); none on x0: the ones with its
    latest row → {store: {"date", "at", "next", "ok"}} — one d0_day per distinct set of accounts. (Known limit: a
    later-zone account that starts or resumes the store on X so late in its own day that its row is not in a read
    yet at the earlier zone's moment — Google's cost rows lag — misses that one date's part; its next dates are
    whole. The key is taken on x0, not on the date x d0_day gives: with zones 21 h or more apart an account further
    west that clicked x but not x0 is left out.)"""
    lag = _d0_lag_h()
    by_id, memo, out = {str((a or {}).get("id")): a for a in accounts or ()}, {}, {}
    for sid, ds in own.items():
        ids = sorted(i for i in ds if i in by_id)
        if not ids:
            continue
        x0 = max(_d0_cap(_d0_zone(by_id[i].get("tz")), now, lag) for i in ids).isoformat()
        top = max(max(ds[i], default="") for i in ids)
        key = tuple(i for i in ids if x0 in ds[i]) or tuple(i for i in ids if max(ds[i], default="") == top)
        if key not in memo:
            r = d0_day([by_id[i] for i in key], now)
            memo[key] = {k: r[k] for k in ("date", "at", "next", "ok")}
        out[sid] = dict(memo[key])
    return out


def _oauth_error(e):
    """fetch_app_spend's answer when no access token came (+ its health line; no id: the labels go public)."""
    print("google ads spend skipped: %s" % type(e).__name__, file=sys.stderr)
    msg = str(e)[:260]
    # 'unauthorized_client' ~always = the refresh token was minted with a different OAuth client
    extra = (" — ye refresh token kisi ALAG OAuth client se bana lagta hai. Ya to wahi client "
             "id/secret (jo AdMob use karta hai) se naya 'adwords'-scope token banao, ya us "
             "client ke id+secret GOOGLE_ADS_CLIENT_ID / GOOGLE_ADS_CLIENT_SECRET me daalo.") \
            if "unauthorized_client" in msg else ""
    return {"error": "OAuth fail — refresh token / client-id-secret check karo: %s%s" % (msg, extra)}


def fetch_app_spend(s, start, end, *, mode="live", now=None, base=None):
    """Return {daily:{store_id:{date:usd_micros}}, campaigns:{store_id:[...]}, currency_src, fx} or
    None when Google Ads isn't configured / a call fails. `s` is config.settings(). `base`: the spend cache's
    currency (spend_base) — this read's money comes in it (rows billed in another currency converted, as a minority
    one's), and a read with no row says it too: merge_spend never puts a cache's days under another currency's label.
    Also the D0 finality of this read (d0_final over the accounts asked for the day-1 query, at `now` — tz-aware,
    default the clock read before the day-1 queries): d1_final_till, d1_next_fix_utc, d1_lag_h, d1_zones, d1_ended
    (when any); d1_ok = every asked account answered the day-1 query, an account with no click in the window (no cost
    rows) aside (merge_spend fixes dates only from a complete read); d1_unread = the accounts that could not answer at
    all (a 403 on cost and day-1, not CUSTOMER_NOT_ENABLED; only when any) — merge_spend keeps their stores' dates
    unfixed (they may have clicks), while every other store is fixed. d1_day: the install-day D0 this read may take,
    at the same clock: d0_day over every asked account (date, at, next, ok, late_h), "read" (that clock, ISO UTC "Z")
    and "stores": {store: d0_day over the accounts that clicked it on its date (_d0_day_stores): date, at, next,
    ok}. A partner build with 2+ Ads logins (D16) adds "logins": {"all": the manifest's logins, "ok": the ones whose
    accounts all answered this read} (merge_spend keeps the cache's own + "ok": _logins_kept) and, when a login was
    left out, "seen" (the accounts it asked). ASKED: the accounts this read asked (D26 owner_hold; none when it
    returns before asking)."""
    global _TAKEN
    _TAKEN = {}
    ASKED.clear()
    if mode == "mock":
        return _mock_spend(start, end)
    dev = s.get("google_ads_dev_token"); mcc = s.get("google_ads_login_customer_id")
    rt = s.get("google_ads_refresh_token")
    # The Google Ads refresh token may belong to a DIFFERENT OAuth client than AdMob's. Prefer a
    # Google-Ads-specific client if given, else fall back to the AdMob client (GOOGLE_CLIENT_ID/SECRET).
    cid = s.get("google_ads_client_id") or s.get("google_client_id")
    csec = s.get("google_ads_client_secret") or s.get("google_client_secret")
    if not ((dev or s.get("partner_build")) and ((mcc and rt) or owner_on(s)) and cid and csec):
        return None                                              # not configured → UI shows setup hint
    routes = routes_for(s)   # D16: a partner's 2+ Ads logins (D26: or the owner's), else None (as before)
    try:
        token = _access_token(cid, csec, rt) if routes is None else None   # D16: each login's own, in routes.roster
    except Exception as e:
        return _oauth_error(e)
    try:
        if routes is None:
            accounts = _child_accounts(mcc, dev, token)
        else:
            accounts = [a for a in routes.roster(lambda login, tok: _child_accounts(login, dev, tok, managers=True),
                                                 lambda a: a["id"]) if not a.get("manager")]
            mcc, token = routes.first
            if not accounts and routes.is_owner(mcc):   # D26: none of this partner's apps in the owner's Google Ads
                if not routes.skips:
                    return None                         # and no login of its own: as with no Google Ads
                raise routes.skips[0][2]                # its own login failed: that login's answer, as before
        accounts = accounts or [{"id": mcc, "currency": "USD", "name": ""}]
    except Exception as e:
        if routes is not None and all(stage == "token" for _, stage, _ in routes.skips):
            return _hide(s, _oauth_error(e))     # every login's token failed: the one login's answer
        print("google ads spend skipped: %s" % type(e).__name__, file=sys.stderr)
        em = str(e)[:450]
        low = em.lower()
        if "404" in em:
            hint = " — API version purana (API_VERSION bump) ya galat MCC id."
        elif "permission_denied" in low or "not have permission" in low or "user_permission" in low:
            hint = (" — jis Google account se token banaya wo is MCC ka user nahi hai, YA MCC id galat. "
                    "MCC-access wale account se token banao, ya GOOGLE_ADS_LOGIN_CUSTOMER_ID (10-digit, bina dash) sahi karo.")
        elif "developer_token" in low:
            hint = " — developer token ka level/approval issue (Google Ads → API Center)."
        else:
            hint = ""
        return _hide(s, {"error": "MCC accounts nahi mile (dev token approval / MCC id / access): %s%s" % (em, hint)})
    ASKED.update(str(a["id"]) for a in accounts)
    NAMES.update((str(a["id"]), a.get("name")) for a in accounts)
    # Each of the three queries goes to the accounts side by side (_per_account); the answers are taken in account
    # order, so every row, error and log line is in the same order as when asked one account after another.
    workers = _spend_workers()
    rs = routes.wrap(_search) if routes is not None else None   # D16: each account through its own login
    # D16: a login left out for anything but a cancelled account (403 CUSTOMER_NOT_ENABLED: its accounts are gone) may
    # come back — "seen" = the accounts this read asked, so merge_spend holds the cache's other accounts' stores like a
    # failed account's (never a silent $0 or a D0 fixed without them). "logins" (done below): the logins whose history
    # the cache holds — a login new to it counts once all its accounts answered (else its older days never come)
    extra, out_ids = {}, set()
    if routes is not None:
        out_ids = {login for login, _, e in routes.skips if not _not_enabled(e)}
        if out_ids:
            extra["seen"] = sorted({str(a["id"]) for a in accounts})

    def logins_done(bad):
        mine = {}                                # login → the accounts asked through it
        for a in accounts:
            mine.setdefault(routes.by.get(str(a["id"]), (None,))[0], set()).add(str(a["id"]))
        return {"all": sorted(login for login, _ in routes.logins),
                "ok": sorted(login for login, _ in routes.logins
                             if login not in out_ids and not mine.get(login, set()) & bad),
                "by": {login: sorted(mine.get(login, ())) for login, _ in routes.logins}}   # merge_spend's _d0_refix
    # failed: the accounts that could not answer cost or installs (not-enabled ones aside: they have no spend; an
    # account with no cost in the window aside for installs: nothing to miss). Their stores keep the cache and their
    # last whole day (merge_spend held_till: later days "not in yet"), and the health banner names the read ("google
    # ads spend" / "google ads installs") — never a silent $0 for their new days
    rows, errs, gone, idle, denied, last, failed = [], [], set(), set(), set(), {}, set()
    for i, (a, got, e) in enumerate(_per_account(
            accounts, lambda a: _app_spend_for(a["id"], mcc, dev, token, start, end, search=rs), workers)):
        if e is not None:
            errs.append(str(e)[:220])
            if _not_enabled(e):
                gone.add(i)                  # a not-enabled account answers 403 to installs / day-1 too: not asked
            else:
                if not failed:
                    print("google ads spend skipped: %s" % type(e).__name__, file=sys.stderr)
                failed.add(a["id"])
                last[a["id"]] = "9999-12-31"   # its clicks are unknown: its zone counts for D0 finality (d0_final)
                if str(e).startswith("HTTP 403"):
                    denied.add(a["id"])      # any other 403 (e.g. USER_PERMISSION_DENIED): it cannot answer at all
            continue
        if not got:
            idle.add(a["id"])                # no app-campaign cost in the window = no click, so no D0 to miss either
        else:
            last[a["id"]] = max(str(r.get("date") or "") for r in got)   # its last day with a click (d0_final)
        via = routes is not None and routes.is_owner(a["id"])   # D26: read through the owner's Google Ads
        for r in got:
            r["currency"] = a["currency"]; r["account"] = a["id"]; r["account_name"] = a.get("name") or ""
            if via:
                r["via"] = "owner"
            rows.append(r)
    if not rows and errs:
        return _hide(s, {"error": "Spend query fail (%d/%d accounts): %s" % (len(errs), len(accounts), errs[0])})
    if not rows:
        if routes is not None:
            extra["logins"] = logins_done(set())     # every asked account answered (no row: no cost to miss)
        return dict({"v": SPEND_CACHE_V, "daily": {}, "campaigns": {}, "installs": {}, "convval": {},
                     "convval_day1": {}, "currency_src": base or "USD", "fx": {},
                     "note": "connected — is window me koi app-campaign spend nahi mila"}, **extra)
    agg = _aggregate(rows, base=base)
    agg.update(extra)
    # Installs + conversion value: best-effort + SEPARATE from spend, so a problem here can never
    # break the spend/ROAS numbers above.
    # The accounts that answered the spend query 403 CUSTOMER_NOT_ENABLED are not asked again (the whole account
    # cannot answer: no rows either way — as gads_campaign_day._ask does).
    asked = [a for i, a in enumerate(accounts) if i not in gone]
    if gone:
        print("roas: installs + day-1 not asked for %d not-enabled accounts" % len(gone), file=sys.stderr)
    inst_rows = []
    for a, got, e in _per_account(asked, lambda a: _app_installs_for(a["id"], mcc, dev, token, start, end, search=rs),
                                  workers):
        if e is not None:
            print("roas: installs/convval skipped for %s: %s" % (a.get("id"), e), file=sys.stderr)
            if a["id"] not in idle:          # no cost in the window: no click, no install to miss
                print("google ads installs skipped: %s" % type(e).__name__, file=sys.stderr)
                failed.add(a["id"])
            continue
        for r in got:
            r["currency"] = a["currency"]; r["account"] = a["id"]; inst_rows.append(r)
    agg["installs"] = _aggregate_installs(inst_rows)
    agg["convval"] = _aggregate_convval(inst_rows, base=agg["currency_src"])   # same base as spend
    # Day-1 conversion value (retroactive, via conversion-lag bucket) — best-effort + separate, so a
    # field/version problem here can never break spend/installs/convval above.
    from datetime import datetime, timezone
    read_at = now or datetime.now(timezone.utc)  # finality's clock: before the D0 numbers are read, never after them
    d1_rows, d1_ok, unread, d1_bad = [], True, [], set()
    for a, got, e in _per_account(asked, lambda a: _app_convval_lag_for(a["id"], mcc, dev, token, start, end,
                                                                       search=rs), workers):
        if e is not None:
            # an incomplete D0 read never fixes a date (merge_spend) — unless this account has no D0 this read could
            # miss (idle above: no click in the window), else one such account would block the fixing of every app
            # for good. An account that cannot answer at all (a 403 on cost too) may have clicks: only ITS stores
            # wait (d1_unread → merge_spend), every other store is fixed
            if a["id"] in denied:
                unread.append(a["id"])
            elif a["id"] not in idle:
                d1_ok = False
                d1_bad.add(a["id"])
            print("roas: day-1 convval skipped for %s: %s" % (a.get("id"), e), file=sys.stderr)
            if a["id"] not in idle:
                print("google ads day-1 skipped: %s" % type(e).__name__, file=sys.stderr)
            continue
        for r in got:
            r["currency"] = a["currency"]; r["account"] = a["id"]; d1_rows.append(r)
    agg["convval_day1"] = _aggregate_convval(d1_rows, base=agg["currency_src"])
    for r in inst_rows + d1_rows:   # a conversion on a click date is a click there too, cost row or not (yet)
        d = str(r.get("date") or "")
        if d and (r.get("installs") or r.get("convval")) and d > last.get(r["account"], ""):
            last[r["account"]] = d
    # D0 finality of this read: the dates complete in the own time zone of every asked account that still has clicks
    # to wait for (merge_spend fixes them)
    agg.update({"d1_" + k: v for k, v in d0_final(asked, read_at, last=last).items()})
    # the install-day ("Day") D0 this read may take (merge_spend), at the same clock: each store at the Day moment of
    # the accounts that clicked it on its date (a row of it in this read: cost, installs or day-1), + the read's time
    own = {}                                     # {store: {account: the dates with a row of that store}}
    for r in rows + inst_rows + d1_rows:
        own.setdefault(r["store_id"], {}).setdefault(str(r["account"]), set()).add(str(r.get("date") or ""))
    agg["d1_day"] = dict(d0_day(asked, read_at, last=last), read=_iso_z(read_at.astimezone(timezone.utc)),
                         stores=_d0_day_stores(asked, own, read_at))
    agg["d1_ok"] = d1_ok
    if unread:
        agg["d1_unread"] = unread
    if failed:
        agg["failed"] = sorted(failed)
    if routes is not None:
        agg["logins"] = logins_done(failed | set(unread) | d1_bad)
    if s.get("gads_archive"):                    # the per-campaign store's input (never part of the returned cache)
        _TAKEN = {"start": str(start), "end": str(end), "accounts": [dict(a) for a in accounts],
                  "spend": rows, "inst": inst_rows, "d1": d1_rows}
    return agg


def fetch_recent_spend(s, cached, today):
    """A numbers pass's read (build_static quick; admob_iq.numbers_pass): cost, installs, conversion value and D0 of today and the two
    days before it, over the full build's spend cache → the cache with those days' numbers (merge_spend's rule: a read only
    updates or adds). Asked: the accounts whose stores had cost in the last 7 days. All else stays the full build's, which
    reads 90 days of every account: older days, campaigns, a D0 that is fixed (d1_fixed_till).
    A store is the pass's when all its accounts answered, else as the full build read it, all four numbers: never a part of the
    money, never a D0 beside a newer cost. An account whose cost does not come (asked twice; a cancelled one has no rows) raises,
    unless the full build could not read it either (held_till); a D0 alone that does not come is the full build's own line.
    None: no Google Ads here.
    shortcut: the 29 accounts with the most cost (59 requests a pass, ~5,700 a day beside the full builds' ~8,600, of a Basic
    token's 15,000), the others' stores wait for the full build: from 30 busy accounts on ask Google for Standard access."""
    from datetime import timedelta
    dev, mcc, rt = (s.get("google_ads_" + k) for k in ("dev_token", "login_customer_id", "refresh_token"))
    cid = s.get("google_ads_client_id") or s.get("google_client_id")
    csec = s.get("google_ads_client_secret") or s.get("google_client_secret")
    if not (dev and mcc and rt and cid and csec):
        return None
    if not cached:
        raise RuntimeError("no spend cache yet")
    day = lambda n: (today - timedelta(days=n)).isoformat()
    owners = _d0_owners(cached.get("campaigns"))
    busy = {}                                               # account → the cost of its stores in the last 7 days
    for sid, dd in cached["daily"].items():
        cost = sum(v for d, v in dd.items() if d >= day(7))
        for a in owners.get(sid, ()) if cost else ():
            busy[a] = busy.get(a, 0) + cost
    asked = sorted(busy, key=busy.get)[-29:]
    token = _access_token(cid, csec, rt)

    def twice(f, a):
        for again in (True, False):
            try:
                return f(a["id"], mcc, dev, token, day(2), day(0))
            except Exception as e:
                if _not_enabled(e) or not again:
                    raise

    def ask(a):
        now = twice(_app_now_for, a)
        try:
            return now, twice(_app_convval_lag_for, a)
        except Exception as e:
            return now, e
    rows, d1, failed, old = [], [], set(), set(busy) - set(asked)
    for a, got, e in _per_account([a for a in _child_accounts(mcc, dev, token) if a["id"] in asked], ask, _spend_workers()):
        if e is not None:
            if not _not_enabled(e):
                failed.add(a["id"])
                print("google ads now: %s: %s" % (a["id"], e), file=sys.stderr)
        elif isinstance(got[1], Exception):
            old.add(a["id"])
            print("google ads day-1 skipped: %s" % type(got[1]).__name__, file=sys.stderr)
        else:
            for out, part in zip((rows, d1), got):
                out.extend(dict(r, currency=a["currency"], account=a["id"]) for r in part)
    held = {sid for sid, acc in owners.items() if acc & (failed | old)}
    if any(owners[sid] & failed for sid in held - set(cached.get("held_till") or ())):
        raise RuntimeError("%d accounts did not answer" % len(failed))
    base, fixed = cached.get("currency_src") or "USD", cached.get("d1_fixed_till") or ""
    conv = [r for r in rows if r["installs"] or r["convval"]]          # (rows the separate installs request would have)
    out = dict(cached)
    for key, fresh in (("daily", _aggregate([r for r in rows if r["cost_micros"]], base=base)["daily"]),
                       ("installs", _aggregate_installs(conv)), ("convval", _aggregate_convval(conv, base=base)),
                       ("convval_day1", _aggregate_convval(d1, base=base))):
        out[key] = {sid: dict(dd) for sid, dd in (cached.get(key) or {}).items()}
        for sid, dd in fresh.items():
            if sid not in held:
                out[key].setdefault(sid, {}).update((d, v) for d, v in dd.items() if key != "convval_day1" or d > fixed)
    return out


def _hide(s, out):
    """D26: an error a partner page shows, with no 10-digit id in it when the build read the owner's Google Ads."""
    if owner_on(s) and out.get("error"):
        out["error"] = _no_ids(out["error"])
    return out


def refetch_from(cached, start):
    """The re-read's first day: `start`, or a held store's own last whole day when that is older (merge_spend
    held_till) — so once the store's accounts answer again the read covers every day the hold left partial."""
    ht = (cached or {}).get("held_till")
    return min([start] + [v for v in (ht.values() if isinstance(ht, dict) else ()) if isinstance(v, str) and v])


def merge_spend(cached, fresh, refetch_start, ok_till=None, keep_before=None):
    """Incremental spend cache. Google Ads restates spend/conversions for a while (~60 days), so we
    only ever re-pull a recent window and keep the SETTLED older history from the cache. `fresh`
    covers [refetch_start, today] and is OVERLAID onto the cached history per store/date — it only
    updates or adds, never erases. So Google Ads restatements are captured, old data isn't re-fetched
    hourly, and a run whose fresh fetch is late/incomplete can't wipe a store's recent spend.

    - fresh is None      → Google Ads not configured: no ROAS (never serve stale cache).
    - fresh has 'error'  → transient failure: keep the settled history we already have.
    - cached is None     → first run / full backfill: just use fresh.
    - fresh has 'failed' → accounts that could not answer: their stores ("held") keep the cached days and campaigns
                           (this read only adds the days the cache lacks: the answering accounts' part) and their last
                           whole day, held_till {store: day} — ok_till, the last day a read went through before this
                           one, or the date the store was first held at; a store whose accounts all answer leaves it.
    - fresh has 'seen'   → (D16) a Google Ads login was left out: the cache's campaign accounts not in it count as
                           failed, and as unread for the D0 (their stores wait). 'logins' → the cache's list of the
                           logins whose history it holds (_logins_kept), for build_static (logins_new). N2: a store
                           whose D0 was fixed without a new login's account (_d0_refix) has it fixed once more by this
                           read when it can fix the store (the read from the start); else it waits in d1_refix and no
                           new login counts yet, so the next build reads from the start again. With no new login (D26:
                           an owner account back after its let-go, owner_hold) it waits for the next usual-window read.
    - keep_before        → (D16) the read from the start for a new login (build_static logins_new) — a day before it
                           (the usual window's start) only goes up in daily / installs / convval: an account that no
                           longer answers (cancelled, unlinked, a login taken out) keeps its part of the older days.
                           Only when this read's currency_src is the cache's (two currencies' numbers do not compare:
                           a read whose base flipped takes its own numbers, as before; so does N2's re-fix).
                           shortcut: an FX move on a minority currency's older days keeps the higher number then.

    convval_day1 (Google Ads' D0) is the one exception: a click date's D0 is FIXED once complete (owner: the number
    never changes after that). d1_fixed_till = the last fixed date: it moves on only with a complete read (fresh
    d1_ok) to that read's d1_final_till (fetch_app_spend / d0_final). Per store-day (_merge_d0): a date fixed before
    this read keeps the cached number; any other date takes this read's number (the cached one if this read lacks it)
    and is fixed by this read only when final for it — a complete read, the date ≤ this read's own d1_final_till, and
    none of the store's accounts unread (d1_unread: a 403 on every query; the store's accounts from its campaigns,
    and the ones it already waits for until a complete read shows them read). A store-day ≤ d1_fixed_till this read
    cannot fix — with a D0 number or only with cost — stays live in d1_open ({store: {"days", "wait"}}) until a read
    that can. A store-day with cost that a complete read covered (≥ refetch_start) but brought no D0 for is fixed at
    0.0 the same way (no value within 24 h: a late one never slips in afterwards). d1_incomplete: true when the latest
    read could fix nothing (incomplete, or a failed fetch: the page then does not promise "the next refresh"). An odd
    D0 value or field in the cache counts as absent (never raises). d1_next_fix_utc: the moment
    d1_fixed_till + 1 is final, d1_fix_at: {date: that moment} for the dates not fixed yet (_d0_next_fix, _d0_fix_at:
    this read's zones and lag). d1_drift: how far Google's CURRENT number of the latest 30 fixed dates this read also
    has is from the fixed one, all stores together ({"days", "from", "to", "pct"}; the measured size of what fixing
    leaves out; a complete read only and no waiting store, else the cached one). The log is counts only.

    convval_d0day (the install-day "Day" D0, RAW like convval_day1) + d1_day_read ({date: the first read that took
    it}) + d1_day_next + d1_day_at (each store's next Day moment): taken once per store-day at its own accounts'
    morning, never changed or dropped afterwards (_merge_d0day); copied forward on every path (a failed fetch keeps
    the cache whole, an odd Day value dropped: _d0day_clean). Only when there is something: a cache without them
    merges as before."""
    if fresh is None:
        return None
    if fresh.get("error"):
        cached = _d0day_clean(cached)                    # the page reads the Day keys: an odd one counts as absent
        if cached and cached.get("d1_fixed_till"):
            return dict(cached, d1_incomplete=True)      # nothing read: the page must not promise "next refresh"
        return cached or fresh
    if not cached:
        whole = fresh.get("d1_ok") and "seen" not in fresh  # D16: a login left out: the stores it shares are unknown
        fixed = _d0_date(fresh.get("d1_final_till")) if whole else None
        d1 = fresh.get("convval_day1")                   # this read's own D0 (the Day number is taken from it)
        fresh["convval_day1"], still, n, _ = _merge_d0(
            {}, fresh.get("convval_day1") or {}, None, fixed, fixed, spend=fresh.get("daily"), lo=refetch_start,
            unread=fresh.get("d1_unread"), owners=_d0_owners(fresh.get("campaigns")))
        fresh["d1_fixed_till"] = fixed
        day, took = _merge_d0day(None, fresh, d1, fresh.get("daily"), still)
        for k, v in (("d1_open", still), ("d1_next_fix_utc", _d0_next_fix(None, fresh, fixed)),
                     ("d1_fix_at", _d0_fix_at(None, fresh, fixed, still)),
                     ("d1_incomplete", not whole)) + tuple(day.items()):
            if v:
                fresh[k] = v
            else:
                fresh.pop(k, None)
        fresh.pop("d1_day", None)                        # this read's own moments: merged above, never cached
        fresh.pop("seen", None)
        if "logins" in fresh:
            fresh["logins"] = _logins_kept(None, fresh)
        _d0_log(fresh, fixed, n, still, took)
        return fresh
    out = {"v": SPEND_CACHE_V,
           "currency_src": fresh.get("currency_src") or cached.get("currency_src", "USD"),
           "fx": fresh.get("fx") or cached.get("fx", {}), "note": fresh.get("note")}
    same = out["currency_src"] == (cached.get("currency_src") or "USD")   # D16: only then do two numbers compare
    cc = cached.get("campaigns") or {}
    fc = fresh.get("campaigns") or {}
    # a store of an account this read could not ask (fresh "failed") keeps its cached days: this read has only the
    # other accounts' part of it, which would replace the whole number; its days after held_till are "not in yet"
    # (value_build.app_spend, cpi_build._spend) — every other store goes on
    failed = {str(a) for a in fresh.get("failed") or ()}
    unread = list(fresh.get("d1_unread") or ())
    if fresh.get("seen") is not None:                   # D16: a login left out — the cache's accounts it did not ask
        unseen = set().union(*_d0_owners(cc).values()) - {str(a) for a in fresh["seen"]}
        failed |= unseen                                # are held, and their stores' D0 waits, like a failed account's
        unread += sorted(unseen)
    held = {sid for sid, acc in _d0_owners(cc, fc).items() if acc & failed} if failed else set()
    was = cached.get("held_till") if isinstance(cached.get("held_till"), dict) else {}
    ht = {sid: was.get(sid) or ok_till for sid in held if was.get(sid) or ok_till}
    if ht:
        out["held_till"] = ht
    for key in ("daily", "installs", "convval"):
        cd = cached.get(key) or {}
        fd = fresh.get(key) or {}
        merged = {}
        for sid in set(cd) | set(fd):
            # NON-destructive: keep the whole cached history, then overlay the fresh window (update/add).
            # A run whose fresh fetch is late/missing a store (Google Ads reports recent spend with a lag)
            # therefore can NEVER wipe that store's recent spend — which is what caused spend to flip in/out.
            m = dict(cd.get(sid) or {})
            fs = fd.get(sid) or {}
            if keep_before and same:                # D16: an older day only goes up (keep_before above)
                fs = {d: v for d, v in fs.items() if not (d < keep_before and d in m and _lower(v, m[d]))}
            m.update(fs if sid not in held else {d: v for d, v in fs.items() if d not in m})
            if m:
                merged[sid] = m
        out[key] = merged
    old = _d0_date(cached.get("d1_fixed_till"))        # None: a cache written before D0 was fixed
    fin = _d0_date(fresh.get("d1_final_till")) if fresh.get("d1_ok") else None    # what this read can fix
    fixed = max((x for x in (old, fin) if x), default=None)
    cv1 = cached.get("convval_day1") if isinstance(cached.get("convval_day1"), dict) else {}
    again = {sid for sid in _d0_refix(cached, fresh, cc, fc)     # N2: a new login's shared stores' D0 (D26: an owner
             if old and any(d <= old for d in _d0_vals(cv1.get(sid)))}   # account read again, with or without "logins")
    out["convval_day1"], still, n_fixed, drift = _merge_d0(
        cached.get("convval_day1") or {}, fresh.get("convval_day1") or {}, old, fixed, fin, spend=out["daily"],
        lo=refetch_start, opened=cached.get("d1_open"), unread=unread, owners=_d0_owners(cc, fc), again=again - held,
        floor=same)
    # not this read: a held store (an account's cost / installs did not come) or one it cannot fix
    left = sorted(sid for sid in again if sid in held or not fin or (still.get(sid) or {}).get("wait"))
    if again:
        print("roas: D0 fixed once more for %d stores (a new Google Ads login's accounts, or an owner account back)%s"
              % (len(again) - len(left), " · %d wait" % len(left) if left else ""), file=sys.stderr)
    out["d1_fixed_till"] = fixed
    for k, v in (("d1_open", still or None), ("d1_next_fix_utc", _d0_next_fix(cached, fresh, fixed)),
                 ("d1_fix_at", _d0_fix_at(cached, fresh, fixed, still)),
                 ("d1_lag_h", fresh["d1_lag_h"] if fresh.get("d1_lag_h") is not None else cached.get("d1_lag_h")),
                 ("d1_drift", drift or cached.get("d1_drift")),
                 ("d1_incomplete", None if fresh.get("d1_ok") else True)):
        if v is not None:
            out[k] = v
    day, took = _merge_d0day(cached, fresh, fresh.get("convval_day1"), out["daily"], still)
    out.update((k, v) for k, v in day.items() if v)
    _d0_log(fresh, fixed, n_fixed, still, took)
    out["campaigns"] = {sid: ((cc.get(sid) if sid in held else None) or fc.get(sid) or cc.get(sid) or [])
                        for sid in set(cc) | set(fc)}   # a held store keeps the failed account's campaigns: it stays held
    if isinstance(cached.get("owner_road"), dict) and cached["owner_road"]:   # D26: owner_hold's record (a partner's)
        out["owner_road"] = cached["owner_road"]
    if "logins" in fresh:                               # D16: the logins whose history the cache holds
        out["logins"] = _logins_kept(cached, fresh, left)
    if left:
        out["d1_refix"] = left                          # N2: the next read that can fixes them
    return out


def spend_base(cached):
    """The currency a spend cache's numbers are in (its currency_src) when it holds any day, else None (a read then
    takes its own majority one): fetch_app_spend's `base`."""
    daily = cached.get("daily") if isinstance(cached, dict) else None
    if isinstance(daily, dict) and any(isinstance(dd, dict) and dd for dd in daily.values()):
        return cached.get("currency_src") or None
    return None


def _lower(v, was):
    """True when v and was are both numbers and v is below was (merge_spend keep_before; anything else: v goes in)."""
    def num(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    return num(v) and num(was) and v < was


def _logins_kept(cached, fresh, left=()):
    """D16: the spend cache's "logins" after this read — the logins whose history it holds: the cache's own that the
    manifest still names (one left out this read keeps its place: merge_spend holds its stores), + each one whose
    accounts all answered this read (fetch_app_spend "logins": {"all", "ok"}). A login new to the cache counts only
    then: else build_static's one read from the start would leave its older days out for good. None counts while a
    store waits to have its D0 fixed once more (left: _d0_refix) — that needs the read from the start again."""
    got = fresh.get("logins") if isinstance(fresh.get("logins"), dict) else {}
    kept = _cache_logins(cached) & set(got.get("all") or ())
    return sorted(kept if left else kept | set(got.get("ok") or ()))


def _d0_refix(cached, fresh, cc, fc):
    """N2 (D16, the owner's yes of 4 Dec): the stores whose fixed D0 this read fixes once more, with every
    account's part — the cache's d1_refix (not done yet) + each store of this read's campaigns (fc) that an account
    owns which came with a Google Ads login new to the cache (fresh "logins": "all" minus the cache's; "by": each
    login's accounts) and which no cached campaign (cc) names: its D0 was fixed without that account. While no login
    is new: the cache's d1_refix only (D26: owner_hold puts there the stores of an owner account read again after its
    let-go); a login taken out of the manifest: its stores keep their D0, as before D16.
    shortcut: a store still in d1_refix when its new login is taken out is fixed once more by the next read that can
    too (never lower: its late events go in once; before D26 it was dropped) — keep why each store is there if that
    ever matters.
    shortcut: an account the cache once had, whose campaigns there all gave way to another account's (merge_spend
    keeps a store's latest campaigns), counts as new too when a new login brings it: its stores' D0 is fixed once more
    at Google's number now when higher (their late events) — keep every account the cache has seen if that ever
    matters. Dates the read from the start does not reach (no revenue start: ROAS_BACKFILL_DAYS) keep their number."""
    got = fresh.get("logins") if isinstance(fresh.get("logins"), dict) else {}
    new = set(got.get("all") or ()) - _cache_logins(cached)
    was = {sid for sid in _d0_list(cached.get("d1_refix")) if isinstance(sid, str)}
    if not new:
        return was
    by = got.get("by") if isinstance(got.get("by"), dict) else {}
    acc = {str(a) for login in new for a in _d0_list(by.get(login))} - set().union(*_d0_owners(cc).values())
    return was | {sid for sid, own in _d0_owners(fc).items() if own & acc}


D0_DRIFT_DATES = 30              # the latest fixed dates the measured drift (d1_drift) is taken over
D0_FIX_AT_DAYS = 45              # the most dates d1_fix_at lists (the latest; the page steps a day from next_fix_utc)


def _d0_date(x):
    """x when it is an ISO date ("YYYY-MM-DD"), else None (an odd cache value never raises)."""
    from datetime import date
    try:
        return x if isinstance(x, str) and date.fromisoformat(x).isoformat() == x else None
    except ValueError:
        return None


def _d0_list(x):
    return x if isinstance(x, (list, tuple)) else ()


def _d0_vals(dd):
    """{date: value} with finite numbers only: a corrupt / hand-edited value (None, text, NaN) counts as absent."""
    import math
    if not isinstance(dd, dict):
        return {}
    return {d: v for d, v in dd.items()
            if isinstance(d, str) and isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}


def _d0_owners(*camps):
    """{store: {account ids}} from campaign maps ({store: [{"account": id, ...}]}: the cache's and this read's)."""
    out = {}
    for cm in camps:
        for sid, lst in (cm.items() if isinstance(cm, dict) else ()):
            for c in _d0_list(lst):
                a = (c or {}).get("account") if isinstance(c, dict) else None
                if a:
                    out.setdefault(sid, set()).add(str(a))
    return out


def _merge_d0(cd, fd, old, fixed, fin, spend=None, lo=None, opened=None, unread=(), owners=None, again=(),
              floor=True):
    """merge_spend's convval_day1 rule. cd / fd: {store: {date: value}} of the cache / this read; old: the last date
    fixed before this read (None = none), fixed: after it; fin: this read's own d1_final_till when it is complete, else
    None (it fixes nothing). opened: the cache's d1_open, {store: {"days": [store-days ≤ old not fixed yet], "wait":
    [accounts]}}; unread: this read's d1_unread; owners: {store: {accounts}} (_d0_owners).
    A store-day ≤ old the cache holds and d1_open does not list is fixed: kept (Google's number now is only measured,
    as drift). Any other one takes this read's number (else keeps the cached one), and this read fixes it when it can
    for that store: d ≤ fin and none of the store's accounts (owners + the ones it already waits for) unread — else,
    when d ≤ fixed, it stays live in the new d1_open (with the unread accounts as "wait"). A store's "wait" ends only
    with a complete read that does not list the account as unread (it answered the day-1 query, or it has no click in
    the window); an incomplete read keeps it. A complete read also fixes at 0.0 every store-day ≤ fin with cost in
    `spend` ({store: {date: micros}}) from `lo` on (the read's first date) and no D0, for a store it can fix: this read
    covered it and Google had none within 24 h. Such a store-day this read cannot fix (no D0 yet) is live in d1_open
    too — the page never calls a date fixed while its number can still move. Below lo nothing was read, so an absent
    day stays absent. A value or field of an odd type (a corrupt / hand-edited cache) counts as absent: never raises.
    again: stores fixed once more (N2, _d0_refix) — when this read can fix the store, each date fixed before takes this
    read's number when higher (both accounts' parts; never lower: an account it cannot ask keeps its part), no drift.
    shortcut: such an account's store then keeps its old number without the new account's part (as before N2) — exact
    needs each account's own D0 in the read. floor=False (this read's currency is not the cache's: the two numbers do
    not compare): such a date takes this read's number.
    → (merged, d1_open, store-days fixed by this read, drift | None — measured only from a complete read and never on
    a waiting store: a store missing an account's part would read as a false drop)."""
    cd, fd = (x if isinstance(x, dict) else {} for x in (cd, fd))
    opened, spend = (x if isinstance(x, dict) else {} for x in (opened, spend))
    owners, again = owners or {}, set(again or ())
    unread = {str(a) for a in unread} if isinstance(unread, (list, tuple, set)) else set()
    merged, still, n, pairs = {}, {}, 0, []
    for sid in set(cd) | set(fd) | set(opened) | set(spend):
        c, f, e = _d0_vals(cd.get(sid)), _d0_vals(fd.get(sid)), opened.get(sid)
        e = e if isinstance(e, dict) else {}
        live = {d for d in _d0_list(e.get("days")) if _d0_date(d)}
        prev = {str(a) for a in _d0_list(e.get("wait"))}
        # an incomplete read (fin None) does not show the waited-for accounts answered: their wait stays
        wait = sorted(((set(owners.get(sid) or ()) | prev) & unread) | (set() if fin else prev))
        can = None if wait else fin                  # this read fixes this store's dates up to `can`
        redo = bool(can) and sid in again            # N2: fixed once more, with every account's part

        def done(d):                                 # fixed before this read
            return bool(old) and d <= old and d in c and d not in live
        m = dict(c)
        for d, v in f.items():
            if done(d):
                if redo:                             # never below the number fixed before: an account this read
                    m[d] = max(c[d], v) if floor else v   # cannot ask (cancelled, unlinked) keeps its part
                elif fin and not wait:
                    pairs.append((d, c[d], v))       # fixed: kept; Google's number now is only measured (drift)
                continue
            m[d] = v
        cost = {d for d, v in _d0_vals(spend.get(sid)).items() if v and (not lo or d >= str(lo))}
        if can:
            for d in cost:
                if d <= can and d not in m:
                    m[d] = 0.0
        days = []
        for d in set(m) | live | cost:
            if not fixed or d > fixed or done(d):
                continue
            if can and d <= can:
                if d in m:
                    n += 1                           # fixed by this read (an open day below lo it cannot see: let go)
            else:
                days.append(d)                       # ≤ d1_fixed_till, not final for this store yet: live
        if m:
            merged[sid] = m
        if days or wait:
            still[sid] = {"days": sorted(days), "wait": wait}
    days = sorted({d for d, _, _ in pairs})[-D0_DRIFT_DATES:]
    keep = set(days)
    was = sum(v for d, v, _ in pairs if d in keep)
    now = sum(v for d, _, v in pairs if d in keep)
    drift = {"days": len(days), "from": days[0], "to": days[-1], "pct": round((now / was - 1) * 100, 2)} \
        if days and was > 0 else None
    return merged, still, n, drift


def _d0_next_fix(cached, fresh, fixed):
    """The merged cache's d1_next_fix_utc: the moment `fixed` + 1 is final, for this read's zones and lag (d1_zones,
    d1_ended, d1_lag_h: d0_final's rule exactly). A read without its zones: its own moment (for ITS d1_final_till + 1)
    moved by whole days to `fixed` + 1; a read without one either: the cache's (such a read moves nothing). Nothing
    fixed → None."""
    from datetime import date, datetime, timedelta
    if not fixed:
        return None
    zones, lag = fresh.get("d1_zones"), fresh.get("d1_lag_h")
    try:
        if zones and lag is not None:
            return _iso_z(_d0_moment(zones, date.fromisoformat(fixed) + timedelta(days=1), int(lag),
                                      _d0_list(fresh.get("d1_ended"))))
        at, fin = fresh.get("d1_next_fix_utc"), fresh.get("d1_final_till")
        if at and fin:
            t = datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ")
            t -= timedelta(days=(date.fromisoformat(fin) - date.fromisoformat(fixed)).days)
            return t.strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        pass
    return (cached or {}).get("d1_next_fix_utc") if (cached or {}).get("d1_fixed_till") == fixed else None


def _d0_fix_at(cached, fresh, fixed, still):
    """{date: the UTC moment its D0 is final} for the dates not fixed yet — fixed + 1 (or the earliest date still open,
    d1_open) up to 4 days after this read's final_till, at most D0_FIX_AT_DAYS, the latest — with this read's zones and
    lag: the page's "⏳ filling" tooltip, exact across a summer-time change. A read without its zones: the cache's when
    `fixed` did not move; nothing fixed → None."""
    from datetime import date, timedelta
    zones, lag, fin = fresh.get("d1_zones"), fresh.get("d1_lag_h"), fresh.get("d1_final_till")
    if not fixed:
        return None
    if not (zones and lag is not None and fin):
        return (cached or {}).get("d1_fix_at") if (cached or {}).get("d1_fixed_till") == fixed else None
    try:
        last = date.fromisoformat(max(fixed, fin)) + timedelta(days=4)
        first = min([date.fromisoformat(fixed) + timedelta(days=1)]
                    + [date.fromisoformat(d) for e in (still or {}).values() for d in e.get("days") or ()])
        first = max(first, last - timedelta(days=D0_FIX_AT_DAYS - 1))
        return {(first + timedelta(days=i)).isoformat():
                _iso_z(_d0_moment(zones, first + timedelta(days=i), int(lag), _d0_list(fresh.get("d1_ended"))))
                for i in range((last - first).days + 1)}
    except (TypeError, ValueError):
        return None


# merge_spend's install-day keys
D0_DAY_KEYS = ("convval_d0day", "d1_day_read", "d1_day_next", "d1_day_at", "d1_day_gap")


def _d0day_clean(cached):
    """The cache with its install-day keys as _merge_d0day reads them (an odd value or field dropped), for a failed
    fetch that hands the cache back to the page; the cache itself when they already are (or it has none)."""
    if not isinstance(cached, dict) or not any(k in cached for k in D0_DAY_KEYS):
        return cached
    day = _merge_d0day(cached, {}, None, None, None)[0]
    out = dict({k: v for k, v in cached.items() if k not in D0_DAY_KEYS}, **{k: v for k, v in day.items() if v})
    return cached if out == cached else out


def _merge_d0day(cached, fresh, d1, daily, still):
    """merge_spend's install-day ("Day") D0. cached / fresh: the cache (None on a first run) and this read (its
    "d1_day": fetch_app_spend); d1: this read's own convval_day1 (RAW); daily: the merged spend; still: the new d1_open
    (_merge_d0). The cache's numbers come first and are never changed or dropped (an odd value or field counts as
    absent: never raises). This read takes, for each store d1_day "stores" has (the Day moment of the accounts that own
    it), that store's click date X when the read is complete (d1_ok), on time for the store (its "ok": at most late_h
    after its moment) and the store has no Day number of X yet: its D0 of X in this read, else 0.0 when it has cost on
    X (no value within the install day) — but no number for a store waiting for an unread account (d1_open "wait": it
    would miss that account's part), nor at all on a first run with an unread account or a login left out (D16 "seen")
    (no cache campaigns: the stores it shares are unknown; an account unread since the cache began stays unknown on the
    next runs too, and its part of a shared store is then missed, as in the D0 fix — blocking instead would stop every
    Day number while it is denied).
    A store-day not taken yet may still be taken by a later read on time for it; after that never.
    → ({"convval_d0day", "d1_day_read": {X: the first read that took X for any store}, "d1_day_next": {"date": X+1,
    "at": its Day moment, "late_h"} over every asked account (the page's fallback), "d1_day_at": {store: {"date",
    "at"}: its next Day moment} (the page's per-app moment), "d1_day_gap": {X: why no store took X} (the cache's, kept
    as is: a date written there by hand once its morning was lost — "tz": the build machine could not load the
    accounts' time zone; the page names that cause instead of a missed read)} — this read's, else the cache's —,
    [(X, stores taken)])."""
    from datetime import date, timedelta
    cached = cached if isinstance(cached, dict) else {}
    cv = cached.get("convval_d0day")
    vals = {sid: dict(v) for sid, v in ((sid, _d0_vals(dd)) for sid, dd in (cv.items() if isinstance(cv, dict) else ()))
            if v}
    rd = cached.get("d1_day_read")
    read = {d: t for d, t in (rd.items() if isinstance(rd, dict) else ()) if _d0_date(d) and isinstance(t, str)}
    nxt = cached.get("d1_day_next") if isinstance(cached.get("d1_day_next"), dict) else None
    ca = cached.get("d1_day_at")
    at = {sid: e for sid, e in (ca.items() if isinstance(ca, dict) else ())
          if isinstance(e, dict) and _d0_date(e.get("date")) and isinstance(e.get("at"), str)}
    cg = cached.get("d1_day_gap")
    gap = {d: r for d, r in (cg.items() if isinstance(cg, dict) else ()) if _d0_date(d) and isinstance(r, str) and r}
    day = fresh.get("d1_day") if isinstance(fresh.get("d1_day"), dict) else {}
    late = day.get("late_h") if isinstance(day.get("late_h"), int) and not isinstance(day.get("late_h"), bool) else None

    def after(x):                                # the date after an ISO date
        return (date.fromisoformat(x) + timedelta(days=1)).isoformat()
    if _d0_date(day.get("date")) and isinstance(day.get("next"), str):
        nxt = {"date": after(day["date"]), "at": day["next"]}
        if late is not None:
            nxt["late_h"] = late
    stores = day.get("stores") if isinstance(day.get("stores"), dict) else {}
    take = fresh.get("d1_ok") and (cached or not (fresh.get("d1_unread") or "seen" in fresh))  # first run: none unread
    d1, daily, still = (v if isinstance(v, dict) else {} for v in (d1, daily, still))
    took = {}
    for sid in sorted(stores):
        e = stores[sid] if isinstance(stores[sid], dict) else {}
        x = _d0_date(e.get("date"))
        if not x:
            continue
        if isinstance(e.get("next"), str):
            at[sid] = {"date": after(x), "at": e["next"]}
        if not take or e.get("ok") is not True or x in vals.get(sid, {}) or (still.get(sid) or {}).get("wait"):
            continue                             # incomplete, late, taken already, or waiting for an unread account
        v = _d0_vals(d1.get(sid)).get(x)
        if v is None:
            if not _d0_vals(daily.get(sid)).get(x):
                continue                         # no D0 row and no cost on X: nothing to take (yet)
            v = 0.0
        vals.setdefault(sid, {})[x] = v
        read.setdefault(x, str(day.get("read") or e.get("at") or ""))
        took[x] = took.get(x, 0) + 1
    return ({"convval_d0day": vals, "d1_day_read": read, "d1_day_next": nxt, "d1_day_at": at, "d1_day_gap": gap},
            sorted(took.items()))


def _d0_log(fresh, fixed, n, still=None, day=()):
    """The public runner's line: dates and counts only (no amount, no percentage, no app / store / account). day: the
    install-day dates this run took and their store counts (_merge_d0day), when any."""
    why = "" if fresh.get("d1_ok") else " (day-1 read incomplete: not moved)"
    k = sum(len(e.get("days") or ()) for e in (still or {}).values())
    more = " · %d store-days still open" % k if k else ""
    more += "".join(" · Day %s captured: %d stores" % t for t in day or ())
    print("roas: D0 fixed till %s · %d store-days fixed this run%s%s" % (fixed or "none", n, more, why),
          file=sys.stderr)


def resolve_store_ids(accounts, data_dir, catalog, *, client_id, client_secret, currency,
                      make_client, mode):
    """{app_id: store_id} for the ROAS join, cached in data/app_store_ids.json. Lists apps only for
    app_ids not yet resolved (needs admob.readonly; a report-only token yields no store id for that
    account's apps → those apps simply can't be matched to Google Ads spend). Best-effort."""
    import json, os, time
    cache_path = os.path.join(data_dir, "app_store_ids.json")
    cache = {}
    try:
        if os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as f:
                cache = json.load(f) or {}
    except Exception:
        cache = {}
    by_id = cache.setdefault("by_id", {})                # app_id -> store_id ("" = tried, none yet)
    # A blank ("") means we asked once and AdMob had no store listing linked THEN. That can change
    # later (the user links/verifies the Play listing), so blanks must be RE-ASKED — otherwise the
    # app can never match Google Ads spend and shows "organic" forever (real case: Arrow Escape).
    # Throttled so we don't re-list apps every 30-min run when nothing has changed.
    _now = int(time.time())
    _blank_retry_after = int(os.getenv("STORE_ID_BLANK_RETRY_SEC", "21600"))      # 6h
    _due = (_now - int(cache.get("_blank_retry_ts") or 0)) >= _blank_retry_after
    absent = [c.get("app_id") for c in (catalog or [])
              if c.get("app_id") and c.get("app_id") not in by_id]
    blanks = [c.get("app_id") for c in (catalog or [])
              if c.get("app_id") and c.get("app_id") in by_id and not by_id[c.get("app_id")]]
    retry_blanks = blanks if _due else []
    missing = absent + retry_blanks
    if missing:
        store = {}
        for a in accounts:
            try:
                client = make_client(a, mode, client_id, client_secret, currency)
                for app in (client.list_apps() or []):
                    if app.get("app_id"):
                        store[app["app_id"]] = app.get("store_id")
            except Exception as e:
                print("store-ids: list_apps failed for %s: %s" % (a.get("account_id"), e), file=sys.stderr)
        for a in missing:
            _new = store.get(a) or ""
            if _new and not by_id.get(a):
                print("store-ids: resolved %s -> %s (was blank)" % (a, _new), file=sys.stderr)
            by_id[a] = _new
        if retry_blanks:
            cache["_blank_retry_ts"] = _now                 # throttle the next blank re-ask
        try:
            os.makedirs(data_dir, exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(cache, f)
        except Exception as e:
            print("store-ids: cache write failed: %s" % e, file=sys.stderr)
    return {a: s for a, s in by_id.items() if s}


def _mock_spend(start, end):
    """Deterministic demo spend keyed by mock store ids (com.mock.<x>) so the join + ROAS + UI can
    be exercised offline. Includes a PAUSED campaign to prove status handling."""
    from datetime import datetime, timedelta
    d0 = datetime.strptime(str(start), "%Y-%m-%d").date()
    d1 = datetime.strptime(str(end), "%Y-%m-%d").date()
    daily, camps, installs, convval = {}, {}, {}, {}
    for i, sid in enumerate(["com.mock.1", "com.mock.2", "com.mock.3"]):
        dd, ins, cv, day = {}, {}, {}, d0
        while day <= d1:
            dd[day.isoformat()] = (500 + i * 350) * 1_000_000        # $500–1200/day
            ins[day.isoformat()] = 50 + i * 20                       # demo installs/day
            cv[day.isoformat()] = round((500 + i * 350) * 1.3, 2)    # demo conv value ≈ 1.3× spend
            day += timedelta(days=1)
        daily[sid] = dd
        installs[sid] = ins
        convval[sid] = cv
        tot = sum(dd.values())
        camps[sid] = [{"id": "c%d" % i, "name": "App install %d" % (i + 1), "status": "ENABLED",
                       "cost_micros": tot},
                      {"id": "c%dp" % i, "name": "Old campaign %d" % (i + 1), "status": "PAUSED",
                       "cost_micros": 0}]
    return {"v": SPEND_CACHE_V, "daily": daily, "campaigns": camps, "installs": installs,
            "convval": convval, "currency_src": "USD", "fx": {"USD": 1.0}}
